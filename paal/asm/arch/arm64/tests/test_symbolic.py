"""
Symbolic-operand (relocation-bearing) encodings, validated in llvm-mc's -filetype=obj mode: our instruction words
must equal the section bytes llvm-mc produces for the same text (reloc-targeted fields zeroed identically), for both
the ELF and Mach-O dialects.
"""
import pytest

from ....dialects import AsmDialect
from ....relocations import SymbolRef
from ....relocations import SymbolRefModifier
from ....tests.tools.llvmmc import assemble_object
from ....tests.tools.llvmmc import object_section_bytes
from ..encoding import encode_arm64_instruction
from ..instructions import Arm64Instruction
from ..lite.fields import Arm64RelocationKind
from ..operands import Arm64MemOffset
from ..printing import format_arm64_instruction
from ..registers import Arm64Registers as R  # noqa: N817


def _ref(name, modifier, addend=0):
    return SymbolRef(name, addend, modifier)


def _symbolic_corpus():
    m = SymbolRefModifier
    k = Arm64RelocationKind
    return [
        # (instruction, expected relocation kind, expected addend)
        (Arm64Instruction('bl', (_ref('ext_fn', m.PLAIN),)), k.CALL26, 0),
        (Arm64Instruction('bl', (_ref('ext_fn', m.PLAIN, 4),)), k.CALL26, 4),
        (Arm64Instruction('b', (_ref('ext_fn', m.PLAIN),)), k.JUMP26, 0),
        (Arm64Instruction('adrp', (R.X0, _ref('glob', m.PAGE))), k.ADR_PAGE21, 0),
        (Arm64Instruction('adrp', (R.X3, _ref('glob', m.PAGE, 16))), k.ADR_PAGE21, 16),
        (Arm64Instruction('add', (R.X0, R.X0, _ref('glob', m.PAGEOFF))), k.ADD_LO12, 0),
        (Arm64Instruction('add', (R.X1, R.X1, _ref('glob', m.PAGEOFF, 16))), k.ADD_LO12, 16),
        (Arm64Instruction('adrp', (R.X2, _ref('glob', m.GOT_PAGE))), k.GOT_PAGE21, 0),
        (Arm64Instruction('ldr', (R.X2, Arm64MemOffset(R.X2, _ref('glob', m.GOT_PAGEOFF)))), k.GOT_LO12, 0),
        (Arm64Instruction('ldr', (R.X4, Arm64MemOffset(R.X4, _ref('glob', m.PAGEOFF)))), k.LDST64_LO12, 0),
        (Arm64Instruction('ldr', (R.W4, Arm64MemOffset(R.X4, _ref('glob', m.PAGEOFF)))), k.LDST32_LO12, 0),
        (Arm64Instruction('ldrb', (R.W4, Arm64MemOffset(R.X4, _ref('glob', m.PAGEOFF)))), k.LDST8_LO12, 0),
        (Arm64Instruction('strh', (R.W4, Arm64MemOffset(R.X4, _ref('glob', m.PAGEOFF)))), k.LDST16_LO12, 0),
        (Arm64Instruction('str', (R.D4, Arm64MemOffset(R.X4, _ref('glob', m.PAGEOFF)))), k.LDST64_LO12, 0),
    ]


@pytest.mark.parametrize(('dialect', 'triple', 'section'), [
    (AsmDialect.ELF, 'aarch64-linux-gnu', '.text'),
    (AsmDialect.MACHO, 'arm64-apple-macosx11.0.0', '__text'),
])
def test_symbolic_encodings_match_llvm_objects(dialect, triple, section):
    corpus = _symbolic_corpus()
    if dialect is AsmDialect.MACHO:
        # ELF-only spellings aside, mach-o cannot express addends on GOT references (none in the corpus do),
        # and page+addend works via ADDEND relocs - llvm handles all of these.
        corpus = [(i, k, a) for (i, k, a) in corpus]

    ours = []
    lines = []
    for inst, exp_kind, exp_addend in corpus:
        enc = encode_arm64_instruction(inst)
        assert len(enc.relocations) == 1, inst
        r = enc.relocations[0]
        assert r.kind is exp_kind, f'{inst!r}: got {r.kind}, expected {exp_kind}'
        assert r.addend == exp_addend
        assert r.offset == 0
        ours.append(enc.data)
        lines.append(format_arm64_instruction(inst, dialect=dialect))

    text = '.text\n' + '\n'.join(lines) + '\n'
    obj = assemble_object(triple, text)
    ref = object_section_bytes(obj, section)

    assert len(ref) == 4 * len(corpus), f'section size mismatch: {len(ref)} != {4 * len(corpus)}\n{text}'
    mismatches = [
        f'{lines[i]!r}: ours={ours[i].hex()} llvm={ref[i * 4:(i + 1) * 4].hex()}'
        for i in range(len(corpus))
        if ours[i] != ref[i * 4:(i + 1) * 4]
    ]
    assert not mismatches, '\n'.join(mismatches)
