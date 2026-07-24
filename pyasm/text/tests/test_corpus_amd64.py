"""
The v1 milestone gate: for every qbe corpus file, run pyqbe (subprocess) to get the amd64-sysv assembly text, parse
it with the pyasm text frontend into a Module, and validate two ways:

 - structural: our object's section bytes match llvm-mc's object for the same text (the assembler oracle);
 - execution: for files with an embedded C driver, link our object with the driver via gcc and clang and run it,
   comparing stdout/exit to the embedded expectation - exactly tools/test.sh, with no system assembler in the loop.

Files pyqbe marks `# skip ... amd64_sysv` (the TLS file) are skipped, as test.sh does.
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
from ...tests.tools.corpus import pyqbe_assemble
from ...tests.tools.corpus import read_ssa
from ...tests.tools.corpus import target_skipped
from ...tests.tools.llvmmc import assemble_object
from ...tests.tools.probes import find_tool
from ..parsing import assemble_text


TARGET = 'amd64_sysv'
TRIPLE = 'x86_64-linux-gnu'
_SECTIONS = ('.text', '.data', '.rodata', '.bss')

# files using features pyasm deliberately does not support (TLS is punted in v1); flagged visibly rather than passed
_EXPECTED_UNSUPPORTED = frozenset(['tls.ssa'])


def _ids(paths):
    return [os.path.basename(p) for p in paths]


@pytest.mark.parametrize('path', corpus_files(), ids=_ids(corpus_files()))
def test_object_matches_llvm(path):
    if find_tool('llvm-mc') is None:
        pytest.skip('llvm-mc not available')
    if os.path.basename(path) in _EXPECTED_UNSUPPORTED:
        pytest.skip('uses TLS, deliberately unsupported in pyasm v1')
    text = pyqbe_assemble(path, TARGET)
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

    text = pyqbe_assemble(path, TARGET)
    obj = ElfWriter(Arch.AMD64).write(assemble_text(text, Arch.AMD64))
    res = link_and_run(compiler, obj, driver, argv=('a', 'b', 'c'))

    if expected:
        assert res.stdout.decode('utf-8', 'replace') == expected, f'stdout mismatch (exit {res.returncode})'
    else:
        assert res.returncode == 0, f'nonzero exit {res.returncode}: {res.stderr.decode("utf-8", "replace")}'
