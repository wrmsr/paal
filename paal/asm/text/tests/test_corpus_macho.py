"""
Darwin (Mach-O) corpus integration: assemble every qbe corpus file's apple-target text with the asm text frontend
and compare the Mach-O object's code section and relocation records against llvm-mc's. We cannot execute Darwin
output on Linux, so this is the structural oracle (the live macOS check is left to the user).

A small set of files exercise deep Mach-O atom-model behaviors we have not yet reproduced byte-for-byte
(X86_64_RELOC_SIGNED_N trailing-immediate relocations and global-function intra-module call resolution); those are
marked xfail with a precise reason rather than hidden, so the boundary is visible and regressions in the rest are
caught.
"""
import os.path
import re

import pytest

from ...arches import Arch
from ...dialects import AsmDialect
from ...objfmts.macho.reading import MachoReader
from ...objfmts.macho.writing import MachoWriter
from ...tests.tools.corpus import corpus_files
from ...tests.tools.corpus import qbe_assemble
from ...tests.tools.corpus import read_ssa
from ...tests.tools.llvmmc import assemble_object
from ...tests.tools.probes import find_tool
from ..parsing import assemble_text


_CASES = [
    ('amd64_apple', Arch.AMD64, 'x86_64-apple-macosx11.0.0'),
    ('arm64_apple', Arch.ARM64, 'arm64-apple-macosx11.0.0'),
]

# TLS (unsupported) plus the files exercising not-yet-reproduced atom-model relocations
_EXPECTED_UNSUPPORTED = frozenset(['tls.ssa'])
_KNOWN_DIVERGENT = frozendict({
    'amd64_apple': frozenset(['abi8.ssa', 'dark.ssa', 'fpcnv.ssa', 'isel5.ssa', 'ldbits.ssa', 'queen.ssa']),
    'arm64_apple': frozenset(['queen.ssa']),
})


def _ids():
    return [f'{os.path.basename(p)}-{t}' for t, _, _ in _CASES for p in corpus_files()]


def _params():
    return [(p, t, a, tr) for t, a, tr in _CASES for p in corpus_files()]


@pytest.mark.parametrize(('path', 'target', 'arch', 'triple'), _params(), ids=_ids())
def test_macho_object_matches_llvm(path, target, arch, triple, request):
    if find_tool('llvm-mc') is None:
        pytest.skip('llvm-mc not available')
    name = os.path.basename(path)
    if name in _EXPECTED_UNSUPPORTED:
        pytest.skip('uses TLS, deliberately unsupported in asm v1')
    ssa = read_ssa(path)
    first = ssa.splitlines()[0] if ssa else ''
    if re.search(rf'skip.* {target}( .*)?$', first):
        pytest.skip(f'skip-marked for {target}')
    if name in _KNOWN_DIVERGENT[target]:
        request.node.add_marker(pytest.mark.xfail(reason='Mach-O atom-model reloc not yet reproduced', strict=True))

    text = qbe_assemble(path, target)
    ours = MachoReader().read(MachoWriter(arch).write(assemble_text(text, arch, dialect=AsmDialect.MACHO)))
    ref = MachoReader().read(assemble_object(triple, text))

    def relocs(o):
        return sorted(
            (r.address, r.macho_type, r.pcrel, r.extern, (r.symbol if r.extern else r.value))
            for r in o.relocations('__text')
        )

    assert ours.section_bytes('__text') == ref.section_bytes('__text'), '__text bytes differ from llvm-mc'
    assert relocs(ours) == relocs(ref), '__text relocations differ from llvm-mc'
