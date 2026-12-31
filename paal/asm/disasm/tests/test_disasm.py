"""
Disassembler validation: decode-then-re-encode round-trips over every instruction the qbe corpus produces (no forensic
fallbacks - everything must decode), a structural cross-check of our decoded mnemonics against capstone, and listing/CLI
smoke tests.
"""
import os.path
import subprocess

import pytest

from ...arch.amd64.encoding import encode_amd64_instruction
from ...arch.arm64.encoding import encode_arm64_instruction
from ...arches import Arch
from ...objfmts.elf.writing import ElfWriter
from ...sections import SectionKind
from ...tests.tools.corpus import corpus_files
from ...tests.tools.corpus import qbe_assemble
from ...tests.tools.corpus import read_ssa
from ...tests.tools.probes import find_tool
from ...text.parsing import assemble_text
from ..listings import disassemble_listing
from ..objects import disassemble_object
from ..sweeps import disassemble


_ENCODERS: frozendict = frozendict({Arch.AMD64: encode_amd64_instruction, Arch.ARM64: encode_arm64_instruction})


def _corpus_text_data(arch, target, path):
    text = qbe_assemble(path, target)
    return assemble_text(text, arch).section(SectionKind.TEXT).data


@pytest.mark.parametrize(('arch', 'target'), [(Arch.AMD64, 'amd64_sysv'), (Arch.ARM64, 'arm64')])
def test_corpus_decode_round_trips(arch, target):
    if find_tool('llvm-mc') is None:
        pytest.skip('needs qbe')
    encode = _ENCODERS[arch]
    total = 0
    for path in corpus_files():
        if os.path.basename(path) == 'tls.ssa':
            continue
        first = read_ssa(path).splitlines()[0]
        if 'skip' in first and target in first:
            continue
        data = _corpus_text_data(arch, target, path)
        # every instruction must decode (no forensic fallback) and round-trip *semantically*: re-encoding the decoded
        # instruction and decoding that again yields the same instruction. (Byte-identity would over-constrain - the
        # corpus mixes encoding forms the canonical encoder normalizes: rel8 vs rel32 branches, multi-byte nop lengths.)
        for di in disassemble(arch, data):
            reencoded = encode(di.instruction).data
            again = disassemble(arch, reencoded)
            assert len(again) == 1 and again[0].instruction == di.instruction, \
                f'{os.path.basename(path)}@{di.address:#x}: {di.text!r} did not round-trip'
            total += 1
    assert total > 1000


def test_amd64_listing_smoke():
    from ...arch.amd64.assembler import Amd64Assembler  # noqa: PLC0415
    a = Amd64Assembler()
    a.emit('movl', a.EDI, a.EAX)
    a.emit('addl', a.ESI, a.EAX)
    a.ret()
    listing = disassemble_listing(Arch.AMD64, a.finish().data)
    assert 'movl %edi, %eax' in listing
    assert 'addl %esi, %eax' in listing
    assert 'ret' in listing


def test_object_dump_amd64():
    if find_tool('llvm-mc') is None:
        pytest.skip('needs qbe')
    text = qbe_assemble(next(p for p in corpus_files() if os.path.basename(p) == 'abi1.ssa'), 'amd64_sysv')
    blob = ElfWriter(Arch.AMD64).write(assemble_text(text, Arch.AMD64))
    out = disassemble_object(blob)
    assert 'alpha:' in out
    assert 'test:' in out
    assert 'callq alpha' in out  # call target symbolized


def test_cstool_cross_check_amd64():
    cstool = find_tool('cstool')
    if cstool is None or find_tool('llvm-mc') is None:
        pytest.skip('cstool / qbe needed')
    data = _corpus_text_data(Arch.AMD64, 'amd64_sysv',
                             next(p for p in corpus_files() if os.path.basename(p) == 'queen.ssa'))
    # capstone and we must agree on instruction boundaries (same instruction count); multi-byte nops both render
    # as some nop, so normalize those out
    ours = [m for di in disassemble(Arch.AMD64, data) if (m := di.mnemonic) not in ('nop', 'nopl', 'nopw')]

    proc = subprocess.run([cstool, 'x64', data.hex()], capture_output=True, check=True, timeout=60)  # noqa: S603
    cap = []
    for line in proc.stdout.decode().splitlines():
        mn = _capstone_mnemonic(line)
        if mn and mn != 'nop':
            cap.append(mn)
    assert len(ours) == len(cap), f'instruction count differs: ours={len(ours)} capstone={len(cap)}'


def _capstone_mnemonic(line: str) -> str | None:
    # a cstool line is `<offset>  <hex bytes...>  <mnemonic> <operands>`; the mnemonic is the first non-hex token
    parts = line.split()
    if len(parts) < 2:
        return None
    for p in parts[1:]:
        if not all(c in '0123456789abcdefABCDEF' for c in p):
            return p
    return None
