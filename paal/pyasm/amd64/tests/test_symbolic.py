"""
amd64 symbolic-operand (relocation-bearing) encodings - branches, rip-relative symbol references, GOT loads -
validated by comparing our instruction bytes against llvm-mc's -filetype=obj section bytes for the same text, and
checking that our emitted relocation kinds and addends are what we expect.
"""
from ...relocations import SymbolRef
from ...relocations import SymbolRefModifier
from ...tests.tools.llvmmc import assemble_object
from ...tests.tools.llvmmc import object_section_bytes
from ..encoding import encode_amd64_instruction
from ..instructions import Amd64Instruction
from ..operands import rip
from ..printing import format_amd64_instruction
from ..registers import Amd64Registers as R  # noqa: N817
from ..relocationkinds import Amd64RelocationKind as K  # noqa: N817


def _ref(name, modifier=SymbolRefModifier.PLAIN, addend=0):
    return SymbolRef(name, addend, modifier)


def _corpus():
    return [
        (Amd64Instruction('callq', (_ref('fn'),)), K.PC32, -4),
        (Amd64Instruction('callq', (_ref('fn', SymbolRefModifier.PLT),)), K.PLT32, -4),
        (Amd64Instruction('jmp', (_ref('fn'),)), K.PC32, -4),
        (Amd64Instruction('je', (_ref('lbl'),)), K.PC32, -4),
        (Amd64Instruction('jne', (_ref('lbl'),)), K.PC32, -4),
        (Amd64Instruction('movq', (rip(_ref('g')), R.RAX)), K.PC32, -4),
        (Amd64Instruction('movl', (rip(_ref('g')), R.EAX)), K.PC32, -4),
        (Amd64Instruction('leaq', (rip(_ref('g')), R.RDI)), K.PC32, -4),
        (Amd64Instruction('movq', (rip(_ref('g', SymbolRefModifier.GOTPCREL)), R.RAX)), K.GOTPCREL, -4),
        # rip-relative with a trailing immediate: the addend accounts for the immediate bytes
        (Amd64Instruction('movl', (5, rip(_ref('g')))), K.PC32, -8),
        (Amd64Instruction('movq', (rip(_ref('g', addend=16)), R.RAX)), K.PC32, 12),  # 16 - 4
    ]


def test_relocation_kinds_and_addends():
    for inst, kind, addend in _corpus():
        enc = encode_amd64_instruction(inst)
        assert len(enc.relocations) == 1, inst
        r = enc.relocations[0]
        assert r.kind is kind, f'{inst!r}: {r.kind} != {kind}'
        assert r.addend == addend, f'{inst!r}: addend {r.addend} != {addend}'


def test_symbolic_bytes_match_llvm():
    corpus = _corpus()
    lines = [format_amd64_instruction(i) for i, _, _ in corpus]
    text = '.text\n' + '\n'.join(lines) + '\n'
    obj = assemble_object('x86_64-linux-gnu', text)
    ref = object_section_bytes(obj, '.text')

    ours = b''.join(encode_amd64_instruction(i).data for i, _, _ in corpus)
    assert ours == ref, (
        'amd64 symbolic byte mismatch:\n' +
        '\n'.join(f'  {l!r}: ours={encode_amd64_instruction(i).data.hex()}'
                  for (i, _, _), l in zip(corpus, lines))
    )
