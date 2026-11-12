"""
The pyasm emitters (asmemit.py, amd64/asmemit.py, arm64/asmemit.py) against the asm text: over the whole corpus, for
each target that has one, a compile assembled by the pyasm emitter links to the same image as the same compile written
as asm text and read by pyasm's text frontend - code, data and constants, every symbol at the same address.

The two modules are not identical, by design: the text frontend resolves a call to a same-section local function in
place where the emitter leaves a relocation, and it makes a symbol of every label. Linking makes them comparable.
pyasm's in-memory linker cannot apply GOT relocations; those are left unapplied on both sides, and must be the same on
both.
"""
import io
import os.path

import pytest

from ...pyasm.arches import Arch
from ...pyasm.dialects import AsmDialect
from ...pyasm.errors import RelocationError
from ...pyasm.errors import UnsupportedFeatureError
from ...pyasm.linking import Amd64Linker
from ...pyasm.linking import Arm64Linker
from ...pyasm.linking import Linker
from ...pyasm.linking import link_module
from ...pyasm.relocations import Relocation
from ...pyasm.text.parsing import assemble_text
from .. import util
from ..amd64 import targ as amd64_targ
from ..amd64.asmemit import _Amd64SysvAsmEmitfn
from ..amd64.emit import _E
from ..amd64.emit import _Amd64SysvEmitfn
from ..amd64.types import RBP
from ..arm64 import targ as arm64_targ
from ..asmemit import AsmOut
from ..check import nn
from ..driver import Driver
from ..ops import O
from ..types import CBITS
from ..types import CON
from ..types import KL
from ..types import SLOT
from ..types import Con
from ..types import Fn
from ..types import Ins
from ..types import R
from ..util import Context
from . import harness


_TARGETS = {
    'arm64': (arm64_targ.t_arm64, Arch.ARM64, AsmDialect.ELF),
    'arm64_apple': (arm64_targ.t_arm64_apple, Arch.ARM64, AsmDialect.MACHO),
    'amd64_sysv': (amd64_targ.t_amd64_sysv, Arch.AMD64, AsmDialect.ELF),
    'amd64_apple': (amd64_targ.t_amd64_apple, Arch.AMD64, AsmDialect.MACHO),
}

# thread-local storage: pyasm supports none of it, so both ways refuse these
_TLS = frozenset(['tls.ssa'])


def _ctx(target):
    ctx = Context()
    util.set_target(ctx, _TARGETS[target][0]())
    return ctx


def _by_text(text, target):
    _, arch, dialect = _TARGETS[target]
    ctx = _ctx(target)
    out = io.StringIO()
    Driver(ctx, out).parse(io.StringIO(text), '-')
    nn(ctx.T.emitfin)(ctx, out)
    return assemble_text(out.getvalue(), arch, dialect=dialect)


def _by_pyasm(text, target):
    ctx = _ctx(target)
    out = AsmOut(_TARGETS[target][1])
    Driver(ctx, None, asm=out).parse(io.StringIO(text), '-')
    return out.finish(ctx)


class _RecordingLinker(Linker):
    """pyasm's linker for the arch, recording (not failing on) the relocations it cannot apply."""

    def __init__(self, arch):
        super().__init__()

        self._inner = Amd64Linker() if arch is Arch.AMD64 else Arm64Linker()
        self.unapplied: list[Relocation] = []

    def apply(self, buf, reloc, *, symbol_addr, field_addr):
        try:
            self._inner.apply(buf, reloc, symbol_addr=symbol_addr, field_addr=field_addr)
        except RelocationError:
            self.unapplied.append(reloc)


def _link(module, arch, externs):
    linker = _RecordingLinker(arch)
    image = link_module(
        linker,
        module,
        base=0x400000,
        extra_symbols={n: 0x800000 + 16 * i for i, n in enumerate(externs)},
    )
    return image, linker.unapplied


@pytest.mark.parametrize('target', sorted(_TARGETS))
def test_the_pyasm_emitter_links_to_what_the_text_does(any_ssa_file, target):
    with open(any_ssa_file) as f:
        text = f.read()
    if harness.target_skipped(text, target):
        pytest.skip(f'skip-marked for {target}')
    if os.path.basename(any_ssa_file) in _TLS:
        with pytest.raises(UnsupportedFeatureError):
            _by_pyasm(text, target)
        return

    by_text = _by_text(text, target)
    by_pyasm = _by_pyasm(text, target)

    arch = _TARGETS[target][1]
    externs = sorted(set(by_text.undefined_symbol_names()) | set(by_pyasm.undefined_symbol_names()))
    want, want_unapplied = _link(by_text, arch, externs)
    got, got_unapplied = _link(by_pyasm, arch, externs)
    assert got.data == want.data
    assert got_unapplied == want_unapplied
    for name, addr in got.symbols.items():
        assert want.symbols.get(name) == addr, name


def test_a_64_bit_constant_stored_to_a_slot():
    # `movl $N, slot` then `movl $N>>32, 4+slot`: the form pyasm's text frontend once could not read
    ctx = _ctx('amd64_sysv')
    fn = Fn()
    fn.con = [Con(type=CBITS, bits=0xDEADDEAD), Con(type=CBITS, bits=0), Con(type=CBITS, bits=-81985529216486895)]
    fn.slot = 4

    def ins():
        return Ins(O.copy, KL, SLOT(2), [CON(2), R])

    f = io.StringIO()
    e = _E(f, fn)
    e.fp = RBP
    _Amd64SysvEmitfn(ctx)._emitins(ins(), e)
    assert f.getvalue() == (
        '\tmovl $-81985529216486895, -8(%rbp)\n'
        '\tmovl $-81985529216486895>>32, 4+-8(%rbp)\n'
    )

    out = AsmOut(Arch.AMD64)
    e = _E(io.StringIO(), fn)
    e.fp = RBP
    _Amd64SysvAsmEmitfn(ctx, out)._emitins(ins(), e)

    want = bytes.fromhex('c745f811325476c745fc98badcfe')  # (llvm-mc's and gas's)
    assert out.assembler.finish().data == want
    assert assemble_text('.text\n' + f.getvalue(), Arch.AMD64).sections[0].data == want
