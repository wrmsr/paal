"""
MIR -> machine code. For now this drives the existing text-in/text-out pyqbe stack in-process and assembles its output
with pyasm's text frontend, yielding one self-contained .text with no relocations (the baseline calls everything through
compile-time-constant absolute addresses, so there are no symbol references to resolve).

This whole module is the temporary bridge: per the plan, pyqbe will gain an IR builder + direct pyasm path and the text
round-trips here will go away. Arch is a parameter (arm64 today, amd64 a flip) - there is no per-arch code here.
"""
# ruff: noqa: SLF001  -- this module deliberately reaches into pyqbe's module-globals; the temporary text bridge
import io

from ..pyasm.arches import Arch
from ..pyasm.sections import SectionKind
from ..pyasm.text.parsing import assemble_text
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


def qbe_to_asm(il: str, arch: str) -> str:
    """Drive pyqbe (text in, asm text out) in-process. Not reentrant - mutates pyqbe's module-global output sink."""

    _qbe_util.set_target(_PYQBE_TARGETS[arch]())
    out = io.StringIO()
    prev = _qbe_main._outf
    prev_ssa_input = _qbe_util.options['ssa_input']
    _qbe_main._outf = out
    _qbe_main._dbg = False
    # paal's IL is SSA by construction (FunctionBuilder never reuses a temp), so let pyqbe skip phi insertion for it.
    _qbe_util.options['ssa_input'] = True
    try:
        _qbe_parse.parse(io.StringIO(il), '<paal-mir>', _qbe_main._dbgfile, _qbe_main._data, _qbe_main._func)
        check.not_none(_qbe_util.T.emitfin)(out)
    finally:
        _qbe_main._outf = prev
        _qbe_util.options['ssa_input'] = prev_ssa_input
    return out.getvalue()


def assemble(fn: Function, arch: str = 'arm64') -> bytes:
    """A MIR Function to self-contained machine code bytes (one .text, no relocations) for `arch`."""

    asm = qbe_to_asm(render_function(fn), arch)
    text = assemble_text(asm, _PYASM_ARCHES[arch]).section(SectionKind.TEXT)
    if text.relocations:
        raise RuntimeError(f'jitted code unexpectedly has relocations: {list(text.relocations)!r}')
    return text.data
