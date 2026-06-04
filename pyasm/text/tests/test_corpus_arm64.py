"""
arm64 corpus integration: assemble every qbe corpus file's arm64 text (via pyqbe subprocess) with the pyasm text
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
from ...tests.tools.corpus import pyqbe_assemble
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
        pytest.skip('uses TLS, deliberately unsupported in pyasm v1')
    if _skip_marked(read_ssa(path)):
        pytest.skip(f'skip-marked for {TARGET}')

    text = pyqbe_assemble(path, TARGET)
    ours = ElfReader().read(ElfWriter(Arch.ARM64).write(assemble_text(text, Arch.ARM64)))
    ref = ElfReader().read(assemble_object(TRIPLE, text))

    for sec in _SECTIONS:
        ob = ours.section_bytes(sec) if any(s.name == sec for s in ours.sections) else None
        rb = ref.section_bytes(sec) if any(s.name == sec for s in ref.sections) else None
        assert ob == rb, f'{sec} bytes differ from llvm-mc'
