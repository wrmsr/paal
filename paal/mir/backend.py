"""
MIR -> machine code. For now this drives the existing text-in/text-out pyqbe stack in-process and assembles its output
with pyasm's text frontend, yielding one self-contained .text with no relocations (the baseline calls everything through
compile-time-constant absolute addresses, so there are no symbol references to resolve).

This whole module is the temporary bridge: per the plan, pyqbe will gain an IR builder + direct pyasm path and the text
round-trips here will go away. Arch is a parameter (arm64 today, amd64 a flip) - there is no per-arch code here.
"""
# ruff: noqa: SLF001  -- this module deliberately reaches into pyqbe's module-globals; the temporary text bridge
import io
import os
import sys
import threading

from ..pyasm.arches import Arch
from ..pyasm.sections import SectionKind
from ..pyasm.text.parsing import assemble_text
from ..pyqbe import emit as _qbe_emit
from ..pyqbe import main as _qbe_main
from ..pyqbe import parse as _qbe_parse
from ..pyqbe import util as _qbe_util
from ..pyqbe.amd64 import targ as _amd64_targ
from ..pyqbe.arm64 import targ as _arm64_targ
from ..utils import check
from .nodes import Function
from .render import render_function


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
        return _qbe_to_asm_locked(il, arch, comments)


def _qbe_to_asm_locked(il: str, arch: str, comments: bool) -> str:
    _qbe_util.set_target(_PYQBE_TARGETS[arch]())
    _qbe_emit._stash.clear()  # a compile that raised before its emitfin must not leak constants into this one
    _qbe_parse._pending_comments.clear()
    out = io.StringIO()
    prev = _qbe_main._outf
    prev_ssa_input = _qbe_util.options['ssa_input']
    prev_comments = _qbe_util.options['comments']
    prev_textonly = _qbe_util.options['textonly']
    _qbe_main._outf = out
    _qbe_main._dbg = False
    # paal's IL is SSA by construction (FunctionBuilder never reuses a temp), so let pyqbe skip phi insertion for it.
    _qbe_util.options['ssa_input'] = True
    _qbe_util.options['comments'] = comments
    _qbe_util.options['textonly'] = True  # the jitted code is text only: no float constant in a data section
    try:
        _qbe_parse.parse(io.StringIO(il), '<paal-mir>', _qbe_main._dbgfile, _qbe_main._data, _qbe_main._func)
        check.not_none(_qbe_util.T.emitfin)(out)
    finally:
        _qbe_main._outf = prev
        _qbe_util.options['ssa_input'] = prev_ssa_input
        _qbe_util.options['comments'] = prev_comments
        _qbe_util.options['textonly'] = prev_textonly
    return out.getvalue()


PAAL_DUMP_IL = (1 << 0)
PAAL_DUMP_ASM = (1 << 1)


def comments_enabled() -> bool:
    """
    PAAL_COMMENTS=1: annotate the emitted IL and asm (docs/47) - a function header, each bytecode instruction's offset,
    name and source line, the names of the addresses called. A diagnostics switch only: comments never change the code
    (they never enter pyqbe's IR; test_comments checks the machine code is byte-identical either way).
    """

    return os.environ.get('PAAL_COMMENTS', '') not in ('', '0')


def assemble(
        fn: Function,
        arch: str = 'arm64',
        *,
        dump_level: int | None = None,
) -> bytes:
    """A MIR Function to self-contained machine code bytes (one .text, no relocations) for `arch`."""

    if dump_level is None:
        try:
            dump_level = int(os.environ['PAAL_DUMP'])
        except (KeyError, ValueError):
            dump_level = 0

    il = render_function(fn)
    if dump_level & PAAL_DUMP_IL:
        print(il, file=sys.stderr)

    asm = qbe_to_asm(il, arch, comments=bool(fn.meta.get('comments')))
    if dump_level & PAAL_DUMP_ASM:
        print(asm, file=sys.stderr)

    text = assemble_text(asm, _PYASM_ARCHES[arch]).section(SectionKind.TEXT)
    if text.relocations:
        raise RuntimeError(f'jitted code unexpectedly has relocations: {list(text.relocations)!r}')

    return text.data
