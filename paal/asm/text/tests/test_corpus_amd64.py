"""
The v1 milestone gate: for every qbe corpus file, run qbe (subprocess) to get the amd64-sysv assembly text, parse
it with the asm text frontend into a Module, and validate two ways:

 - structural: our object's section bytes match llvm-mc's object for the same text (the assembler oracle);
 - execution: for files with an embedded C driver, link our object with the driver via gcc and clang and run it,
   comparing stdout/exit to the embedded expectation - exactly tools/test.sh, with no system assembler in the loop.

Files qbe marks `# skip ... amd64_sysv` (the TLS file) are skipped, as test.sh does.
"""
import os.path
import platform
import sys

import pytest

from ...arches import Arch
from ...objfmts.elf.reading import ElfReader
from ...objfmts.elf.writing import ElfWriter
from ...tests.tools.cc import link_and_run
from ...tests.tools.corpus import corpus_files
from ...tests.tools.corpus import extract_section
from ...tests.tools.corpus import qbe_assemble
from ...tests.tools.corpus import read_ssa
from ...tests.tools.corpus import target_skipped
from ...tests.tools.llvmmc import assemble_object
from ...tests.tools.probes import find_tool
from ..parsing import assemble_text


TARGET = 'amd64_sysv'
TRIPLE = 'x86_64-linux-gnu'
_SECTIONS = ('.text', '.data', '.rodata', '.bss')

# files using features asm deliberately does not support (TLS is punted in v1); flagged visibly rather than passed
_EXPECTED_UNSUPPORTED = frozenset(['tls.ssa'])


def _ids(paths):
    return [os.path.basename(p) for p in paths]


@pytest.mark.parametrize('path', corpus_files(), ids=_ids(corpus_files()))
def test_object_matches_llvm(path):
    if find_tool('llvm-mc') is None:
        pytest.skip('llvm-mc not available')
    if os.path.basename(path) in _EXPECTED_UNSUPPORTED:
        pytest.skip('uses TLS, deliberately unsupported in asm v1')
    text = qbe_assemble(path, TARGET)
    if target_skipped(read_ssa(path), TARGET):
        pytest.skip('skip-marked for amd64_sysv')

    ours = ElfReader().read(ElfWriter(Arch.AMD64).write(assemble_text(text, Arch.AMD64)))
    ref = ElfReader().read(assemble_object(TRIPLE, text))

    for sec in _SECTIONS:
        ob = ours.section_bytes(sec) if _has(ours, sec) else None
        rb = ref.section_bytes(sec) if _has(ref, sec) else None
        assert ob == rb, f'{sec} bytes differ from llvm-mc'


def _has(obj, name):
    return any(s.name == name for s in obj.sections)


_EXEC_FILES = [p for p in corpus_files() if 'driver' in read_ssa(p)]


@pytest.mark.parametrize('compiler', ['gcc', 'clang'])
@pytest.mark.parametrize('path', _EXEC_FILES, ids=_ids(_EXEC_FILES))
def test_link_and_run(path, compiler):
    if not (getattr(sys, 'platform') == 'linux' and platform.machine() == 'x86_64'):
        pytest.skip('linking + running amd64-sysv ELF objects requires a native x86-64 linux host')
    if find_tool(compiler) is None:
        pytest.skip(f'{compiler} not available')
    ssa = read_ssa(path)
    if target_skipped(ssa, TARGET):
        pytest.skip('skip-marked for amd64_sysv')

    driver = extract_section('driver', ssa)
    expected = extract_section('output', ssa)
    if not driver:
        pytest.skip('no embedded driver')

    text = qbe_assemble(path, TARGET)
    obj = ElfWriter(Arch.AMD64).write(assemble_text(text, Arch.AMD64))
    res = link_and_run(compiler, obj, driver, argv=('a', 'b', 'c'))

    if expected:
        assert res.stdout.decode('utf-8', 'replace') == expected, f'stdout mismatch (exit {res.returncode})'
    else:
        assert res.returncode == 0, f'nonzero exit {res.returncode}: {res.stderr.decode("utf-8", "replace")}'


def test_suffixed_and_bare_cmov_roundtrip() -> None:
    """Suffixed `cmov<cc>{w,l,q}` must assemble identically to bare `cmov<cc>` without double-suffixing."""

    from ...sections import SectionKind

    bare = assemble_text(
        '.text\ncmove %eax, %ecx\ncmovl %rax, %rcx\ncmovnge %ecx, %r10d\ncmovnl %ax, %dx\n',
        Arch.AMD64,
    )
    suffixed = assemble_text(
        '.text\ncmovel %eax, %ecx\ncmovlq %rax, %rcx\ncmovngel %ecx, %r10d\ncmovnlw %ax, %dx\n',
        Arch.AMD64,
    )
    b0 = next(bytes(s.data) for s in bare.sections if s.kind is SectionKind.TEXT)
    b1 = next(bytes(s.data) for s in suffixed.sections if s.kind is SectionKind.TEXT)
    assert b0 == b1 and len(b0) > 0


def test_label_difference_data_items_and_word_width() -> None:
    """Same-section label differences (`.long .La - .Lb`) assemble cleanly and `.word` is 2 bytes on amd64."""

    import struct

    from ...sections import SectionKind

    asm = (
        '.text\n'
        '.L0:\n'
        '\tnop\n'
        '\tnop\n'
        '.L1:\n'
        '\tret\n'
        '.Ljt:\n'
        '\t.long .L0 - .Ljt\n'
        '\t.long .L1 - .Ljt\n'
        '\t.long .L1 - .L0 + 5\n'
        '\t.word 0x1234\n'
        '\t.short 0x5678\n'
    )
    mod = assemble_text(asm, Arch.AMD64)
    sec = next(s for s in mod.sections if s.kind is SectionKind.TEXT)
    assert len(sec.relocations) == 0
    # 2 nops (2B) + ret (1B) = .Ljt at offset 3; then 3 x 4B longs + 2 x 2B words = 19 bytes total.
    assert len(sec.data) == 19
    d0, d1, d2, w0, w1 = struct.unpack('<iiiHH', bytes(sec.data[3:]))
    assert (d0, d1, d2, w0, w1) == (-3, -1, 7, 0x1234, 0x5678)

    if find_tool('llvm-mc') is not None:
        ours = ElfReader().read(ElfWriter(Arch.AMD64).write(mod))
        ref = ElfReader().read(assemble_object(TRIPLE, asm))
        assert ours.section_bytes('.text') == ref.section_bytes('.text')


def test_bare_call_and_jmp_branch_aliases() -> None:
    """Unsuffixed `call` and indirect `call *%rax`/`jmp *%rcx` match GAS/`llvm-mc`."""

    from ...sections import SectionKind

    asm = (
        '.text\n'
        'fn:\n'
        '\tcall .Lloc\n'
        '\tcall ext_sym\n'
        '\tcall *%rax\n'
        '\tjmp *%rcx\n'
        '\tjmpq *%rdx\n'
        '\tjmp .Lloc\n'
        '\tjmp ext_sym\n'
        '.Lloc:\n'
        '\tret\n'
    )
    mod = assemble_text(asm, Arch.AMD64)
    sec = next(s for s in mod.sections if s.kind is SectionKind.TEXT)
    assert len(sec.data) > 0
    if find_tool('llvm-mc') is not None:
        ours = ElfReader().read(ElfWriter(Arch.AMD64).write(mod))
        ref = ElfReader().read(assemble_object(TRIPLE, asm))
        assert ours.section_bytes('.text') == ref.section_bytes('.text')


def test_malformed_and_oversized_directives_fail_closed() -> None:
    """Negative, non-power-of-two, or huge directives fail closed with AsmParseError."""

    import pytest

    from ...errors import AsmParseError

    for bad in (
        '.text\n.align 0\n',
        '.text\n.align -8\n',
        '.text\n.align 3\n',
        '.text\n.align 999999999\n',
        '.text\n.p2align -1\n',
        '.text\n.p2align 100\n',
        '.text\n.zero -5\n',
        '.text\n.zero 999999999999\n',
        '.text\n.space 999999999999\n',
        '.text\n.fill -1, 1, 0\n',
        '.text\n.fill 999999999999, 1, 0\n',
        '.text\n.fill 4, 16, 0\n',
        '.text\n.comm x, -1, 4\n',
        '.text\n.comm x, 8, 3\n',
    ):
        with pytest.raises(AsmParseError):
            assemble_text(bad, Arch.AMD64)
