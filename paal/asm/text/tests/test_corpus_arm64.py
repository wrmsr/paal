"""
arm64 corpus integration: assemble every qbe corpus file's arm64 text (via qbe subprocess) with the asm text
frontend and compare the resulting object's section bytes against llvm-mc's. A no-libc subset additionally links
with the cross linker and runs under qemu (compute-only programs whose driver/output we can reproduce without libc
are limited, so the executable proof here is the structural-plus-qemu smoke from the assembler tests; this module
focuses on the structural corpus match).
"""
import os.path
import re

import pytest

from ...arches import Arch
from ...objfmts.elf.reading import ElfReader
from ...objfmts.elf.writing import ElfWriter
from ...tests.tools.corpus import corpus_files
from ...tests.tools.corpus import qbe_assemble
from ...tests.tools.corpus import read_ssa
from ...tests.tools.llvmmc import assemble_object
from ...tests.tools.probes import find_tool
from ..parsing import assemble_text


TARGET = 'arm64'
TRIPLE = 'aarch64-linux-gnu'
_SECTIONS = ('.text', '.data', '.rodata', '.bss')
_EXPECTED_UNSUPPORTED = frozenset(['tls.ssa'])


def _ids(paths):
    return [os.path.basename(p) for p in paths]


def _skip_marked(text: str) -> bool:
    first = text.splitlines()[0] if text else ''
    return re.search(rf'skip.* {TARGET}( .*)?$', first) is not None


@pytest.mark.parametrize('path', corpus_files(), ids=_ids(corpus_files()))
def test_object_matches_llvm(path):
    if find_tool('llvm-mc') is None:
        pytest.skip('llvm-mc not available')
    if os.path.basename(path) in _EXPECTED_UNSUPPORTED:
        pytest.skip('uses TLS, deliberately unsupported in asm v1')
    if _skip_marked(read_ssa(path)):
        pytest.skip(f'skip-marked for {TARGET}')

    text = qbe_assemble(path, TARGET)
    ours = ElfReader().read(ElfWriter(Arch.ARM64).write(assemble_text(text, Arch.ARM64)))
    ref = ElfReader().read(assemble_object(TRIPLE, text))

    for sec in _SECTIONS:
        ob = ours.section_bytes(sec) if any(s.name == sec for s in ours.sections) else None
        rb = ref.section_bytes(sec) if any(s.name == sec for s in ref.sections) else None
        assert ob == rb, f'{sec} bytes differ from llvm-mc'


def test_bti_text_assembly_roundtrip() -> None:
    """All four arm64 `bti` forms (`bti`, `bti c`, `bti j`, `bti jc`) must assemble and decode identically."""

    from ...arch.arm64.decoding import decode_arm64_instruction
    from ...arch.arm64.encoding import encode_arm64_instruction
    from ...arch.arm64.instructions import Arm64Instruction
    from ...arch.arm64.operands import Arm64BtiKind
    from ...sections import SectionKind

    mod = assemble_text('.text\nbti\nbti c\nbti j\nbti jc\n', Arch.ARM64)
    got = next(bytes(s.data) for s in mod.sections if s.kind is SectionKind.TEXT)
    want = b''.join(
        encode_arm64_instruction(Arm64Instruction('bti', (k,))).data
        for k in (Arm64BtiKind.NONE, Arm64BtiKind.C, Arm64BtiKind.J, Arm64BtiKind.JC)
    )
    assert got == want
    for i, k in enumerate((Arm64BtiKind.NONE, Arm64BtiKind.C, Arm64BtiKind.J, Arm64BtiKind.JC)):
        assert decode_arm64_instruction(got[i * 4:(i + 1) * 4]) == Arm64Instruction('bti', (k,))


def test_arm64_adr_label_and_4byte_word_label_diff() -> None:
    """On arm64, `adr xN, label` patches cleanly, `.word` is 4 bytes (not 2), and label diffs resolve."""

    import struct

    from ...sections import SectionKind

    asm = (
        '.text\n'
        '.L0:\n'
        '\tadr x16, .Ljt\n'
        '\tret\n'
        '.L1:\n'
        '\tret\n'
        '.Ljt:\n'
        '\t.word .L0 - .Ljt\n'
        '\t.word .L1 - .Ljt\n'
        '\t.word 0x11223344\n'
        '\t.hword 0x5566\n'
    )
    mod = assemble_text(asm, Arch.ARM64)
    sec = next(s for s in mod.sections if s.kind is SectionKind.TEXT)
    assert len(sec.relocations) == 0
    # 3 instructions (12B) + 3 x 4B .word + 1 x 2B .hword = 26 bytes.
    assert len(sec.data) == 26
    d0, d1, w0, h0 = struct.unpack('<iiIH', bytes(sec.data[12:]))
    assert (d0, d1, w0, h0) == (-12, -4, 0x11223344, 0x5566)

    if find_tool('llvm-mc') is not None:
        ours = ElfReader().read(ElfWriter(Arch.ARM64).write(mod))
        ref = ElfReader().read(assemble_object(TRIPLE, asm))
        assert ours.section_bytes('.text') == ref.section_bytes('.text')
