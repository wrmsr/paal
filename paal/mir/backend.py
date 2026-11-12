"""
MIR -> machine code. This drives pyqbe in-process and assembles its asm text with pyasm's text frontend, yielding one
self-contained .text with no relocations (the baseline calls everything through compile-time-constant absolute
addresses, so there are no symbol references to resolve).

pyqbe takes the function one of two ways that build the same thing (docs/56): as IL records straight to its Builder
(`records_to_asm`, the default in-process), or as IL text through its parser (`qbe_to_asm`: what a worker is sent, and
what `via_text` or the `il_text` diagnostic ask for). The asm between pyqbe and pyasm is text either way. Arch is a
parameter (arm64 today, amd64 a flip) - there is no per-arch code here.
"""
# ruff: noqa: SLF001  -- this module deliberately reaches into pyqbe's module-globals; the temporary text bridge
import io
import sys
import threading
import typing as ta

from .. import diag
from ..pyasm.arches import Arch
from ..pyqbe import driver as _qbe_driver
from ..pyqbe import il as _qbe_il
from ..pyqbe import util as _qbe_util
from ..pyqbe.amd64 import targ as _amd64_targ
from ..pyqbe.arm64 import targ as _arm64_targ
from ..utils import check
from .nodes import Function
from .render import render_function
from .render import render_records
from .textstage import assemble_asm
from .textstage import current_text_stage
from .textstage import run_text_stage_in_process


##


_PYQBE_TARGETS = {
    'arm64': _arm64_targ.t_arm64,
    'amd64': _amd64_targ.t_amd64_sysv,
}

_PYASM_ARCHES = {
    'arm64': Arch.ARM64,
    'amd64': Arch.AMD64,
}


# pyqbe is a transliteration of qbe and keeps its module-global state (the target, the output sink, the parser's tables,
# the float-constant stash): one compile at a time per process. The JIT thread is normally the only caller, so this is
# uncontended; it makes a compile from any other thread (a test, a tool) safe instead of silently corrupting both.
_QBE_LOCK = threading.Lock()


def qbe_to_asm(il: str, arch: str, *, comments: bool = False) -> str:
    """
    Drive pyqbe (text in, asm text out) in-process, serialized: pyqbe's state is module-global. `comments` carries the
    IL's comments into the asm beside their blocks' labels (pyqbe's opt-in extension; the code is unchanged).
    """

    with _QBE_LOCK:
        return _qbe_to_asm_locked(arch, comments, lambda drv: drv.parse(io.StringIO(il), '<paal-mir>'))


def records_to_asm(records: ta.Iterable[_qbe_il.Record], arch: str, *, comments: bool = False) -> str:
    """`qbe_to_asm` without the IL text: pyqbe IL records (`render_records`) straight to pyqbe's Builder (docs/56)."""

    with _QBE_LOCK:
        return _qbe_to_asm_locked(arch, comments, lambda drv: drv.build(records, '<paal-mir>'))


def _qbe_to_asm_locked(arch: str, comments: bool, feed: ta.Callable[[_qbe_driver.Driver], None]) -> str:
    ctx = _qbe_util.Context()
    out = io.StringIO()
    drv = _qbe_driver.Driver(ctx, out)
    _qbe_util.set_target(ctx, _PYQBE_TARGETS[arch]())
    # paal's IL is SSA by construction (FunctionBuilder never reuses a temp), so let pyqbe skip phi insertion for it.
    ctx.options['ssa_input'] = True
    ctx.options['comments'] = comments
    ctx.options['textonly'] = True  # the jitted code is text only: no float constant in a data section
    feed(drv)
    check.not_none(ctx.T.emitfin)(ctx, out)
    return out.getvalue()


PAAL_DUMP_IL = (1 << 0)
PAAL_DUMP_ASM = (1 << 1)


def comments_enabled() -> bool:
    """
    The comments diagnostic (docs/47, `paal.diag`): annotate the emitted IL and asm - a function header, each bytecode
    instruction's offset, name and source line, the names of the addresses called. A diagnostics switch only: comments
    never change the code (they never enter pyqbe's IR; test_comments checks the machine code is byte-identical either
    way).
    """

    return diag.get().comments


def assemble(
        fn: Function,
        arch: str = 'arm64',
        *,
        dump_level: int | None = None,
        via_text: bool = False,
) -> bytes:
    """
    A MIR Function to self-contained machine code bytes (one .text, no relocations) for `arch`. In-process, pyqbe is
    handed the function as IL records; `via_text` (or the `il_text` diagnostic) sends it through the IL text and pyqbe's
    parser instead, as a worker always is. The code is the same either way (docs/56).
    """

    d = diag.get()
    if dump_level is None:
        dump_level = (PAAL_DUMP_IL if d.dump_il else 0) | (PAAL_DUMP_ASM if d.dump_asm else 0)

    want_asm = bool(dump_level & PAAL_DUMP_ASM)
    comments = bool(fn.meta.get('comments'))
    stage = current_text_stage()
    if stage is None and not (via_text or d.il_text):
        records = render_records(fn)
        if dump_level & PAAL_DUMP_IL:
            # (what pyqbe was given: the parser reads this text back to the same records)
            print(_qbe_il.render(records), file=sys.stderr)
        res = assemble_asm(records_to_asm(records, arch, comments=comments), arch, want_asm=want_asm)
    else:
        il = render_function(fn)
        if dump_level & PAAL_DUMP_IL:
            print(il, file=sys.stderr)
        # the text stage: in-process, or this compile thread's worker subprocess (docs/54) - the same text either way
        if stage is None:
            res = run_text_stage_in_process(il, arch, comments=comments, want_asm=want_asm)
        else:
            res = stage.run(il, arch, comments=comments, want_asm=want_asm)
    if want_asm:
        print(res.asm, file=sys.stderr)
    return res.data
