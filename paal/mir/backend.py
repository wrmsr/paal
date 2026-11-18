"""
MIR -> machine code: pyqbe compiles the function and pyasm assembles it, in-process, yielding one self-contained .text
with no relocations (the baseline calls everything through compile-time-constant absolute addresses, so there are no
symbol references to resolve).

Between paal and pyqbe, and between pyqbe and pyasm, there is a text way and a direct way, each pair giving the same
code. pyqbe takes the IL as records straight to its Builder (docs/56) or as text through its parser; it hands pyasm the
code through its asm emitters, which drive pyasm's assemblers directly (docs/57), or as asm text through pyasm's text
frontend. The normal in-process path is records and the asm emitters - no text at all (`records_to_code`). A worker is
sent IL text (`qbe_to_code`); the asm text is written when it is wanted - a dump - or asked for (`via_text`, or the
`il_text` / `asm_text` diagnostics), through `records_to_asm` and `qbe_to_asm`. Arch is a parameter (arm64 today, amd64
a flip) - there is no per-arch code here.
"""
import io
import sys
import typing as ta

from .. import diag
from ..pyasm.arches import Arch
from ..pyasm.modules import Module
from ..pyqbe import driver as _qbe_driver
from ..pyqbe import il as _qbe_il
from ..pyqbe import util as _qbe_util
from ..pyqbe.amd64 import targ as _amd64_targ
from ..pyqbe.arm64 import targ as _arm64_targ
from ..pyqbe.asmemit import AsmOut
from ..utils import check
from .nodes import Function
from .render import render_function
from .render import render_records
from .textstage import TextStageResult
from .textstage import assemble_asm
from .textstage import current_text_stage
from .textstage import module_code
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


def preload(arch: str) -> None:
    """
    What a compile for `arch` would import on first use, imported now - by whoever starts the compile threads: a
    compile thread imports nothing (the import system is Python code of the standard library, paal.isolation).
    """

    _PYQBE_TARGETS[arch]()


_PATH = '<paal-mir>'

_Feed: ta.TypeAlias = ta.Callable[[_qbe_driver.Driver], None]


def qbe_to_asm(il: str, arch: str, *, comments: bool = False) -> str:
    """
    Drive pyqbe (text in, asm text out) in-process, with compiler state owned by its Context. `comments` carries the
    IL's comments into the asm beside their blocks' labels (pyqbe's opt-in extension; the code is unchanged).
    """

    return _qbe_to_asm(arch, comments, lambda drv: drv.parse(io.StringIO(il), _PATH))


def records_to_asm(records: ta.Iterable[_qbe_il.Record], arch: str, *, comments: bool = False) -> str:
    """`qbe_to_asm` without the IL text: pyqbe IL records (`render_records`) straight to pyqbe's Builder (docs/56)."""

    return _qbe_to_asm(arch, comments, lambda drv: drv.build(records, _PATH))


def qbe_to_code(il: str, arch: str) -> bytes:
    """IL text in, machine code out, with no asm text: pyqbe assembles with pyasm itself (its asm emitters, docs/57)."""

    return module_code(_qbe_to_module(arch, lambda drv: drv.parse(io.StringIO(il), _PATH)))


def records_to_code(records: ta.Iterable[_qbe_il.Record], arch: str) -> bytes:
    """IL records in, machine code out: no text anywhere (docs/56, docs/57) - the normal path."""

    return module_code(_qbe_to_module(arch, lambda drv: drv.build(records, _PATH)))


def _context(arch: str, comments: bool) -> _qbe_util.Context:
    ctx = _qbe_util.Context()
    _qbe_util.set_target(ctx, _PYQBE_TARGETS[arch]())
    # paal's IL is SSA by construction (FunctionBuilder never reuses a temp), so let pyqbe skip phi insertion for it.
    ctx.options['ssa_input'] = True
    ctx.options['comments'] = comments
    ctx.options['textonly'] = True  # the jitted code is text only: no float constant in a data section
    return ctx


def _qbe_to_asm(arch: str, comments: bool, feed: _Feed) -> str:
    ctx = _context(arch, comments)
    out = io.StringIO()
    feed(_qbe_driver.Driver(ctx, out))
    check.not_none(ctx.T.emitfin)(ctx, out)
    return out.getvalue()


def _qbe_to_module(arch: str, feed: _Feed) -> Module:
    ctx = _context(arch, False)  # (comments are text only)
    out = AsmOut(_PYASM_ARCHES[arch])
    feed(_qbe_driver.Driver(ctx, None, asm=out))
    return out.finish(ctx)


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
    handed the function as IL records and assembles it with pyasm itself; `via_text` sends it through both texts instead
    - the IL text and pyqbe's parser, the asm text and pyasm's text frontend - as the `il_text` and `asm_text`
    diagnostics do one each. A worker is always sent the IL text, and a dump of the asm goes through the asm text. The
    code is the same every way (docs/56, docs/57).
    """

    d = diag.get()
    if dump_level is None:
        dump_level = (PAAL_DUMP_IL if d.dump_il else 0) | (PAAL_DUMP_ASM if d.dump_asm else 0)

    want_asm = bool(dump_level & PAAL_DUMP_ASM)
    asm_text = want_asm or via_text or d.asm_text
    comments = bool(fn.meta.get('comments'))
    stage = current_text_stage()
    if stage is None and not (via_text or d.il_text):
        records = render_records(fn)
        if dump_level & PAAL_DUMP_IL:
            # (what pyqbe was given: the parser reads this text back to the same records)
            print(_qbe_il.render(records), file=sys.stderr)
        if asm_text:
            res = assemble_asm(records_to_asm(records, arch, comments=comments), arch, want_asm=True)
        else:
            res = TextStageResult(records_to_code(records, arch), None)
    else:
        il = render_function(fn)
        if dump_level & PAAL_DUMP_IL:
            print(il, file=sys.stderr)
        # the text stage: in-process, or this compile thread's worker subprocess (docs/54) - the same text either way
        if stage is None:
            res = run_text_stage_in_process(il, arch, comments=comments, want_asm=asm_text)
        else:
            res = stage.run(il, arch, comments=comments, want_asm=asm_text)
    if want_asm:
        print(res.asm, file=sys.stderr)
    return res.data
