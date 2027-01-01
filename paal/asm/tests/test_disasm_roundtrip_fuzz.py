"""
Zero-dependency, Darwin-safe random-bytes AMD64 + ARM64 disassembler & re-encoder round-trip fuzzer.

Fuzzes both `decode_amd64_instruction` (including REX/0x0F/0x0F38/0x0F3A/VEX2/VEX3/AVX2 prefixes and tricky
ModRM/SIB bytes for `%rsp`/`%r12`/`%rbp`/`%r13`/`%rip`) and `decode_arm64_word` (including NEON and wide moves)
across thousands of random inputs, verifying:
  1. Zero unhandled exceptions (only `AsmError` on invalid/unallocated encodings).
  2. Every decoded instruction formats cleanly and re-encodes back to an equivalent instruction (round-trip closure).
"""
import random
import struct

from ..arch.amd64.decoding import decode_amd64_instruction
from ..arch.amd64.encoding import encode_amd64_instruction
from ..arch.amd64.printing import format_amd64_instruction
from ..arch.arm64.decoding import decode_arm64_word
from ..arch.arm64.encoding import encode_arm64_instruction
from ..arch.arm64.printing import format_arm64_instruction
from ..arches import Arch
from ..disasm.sweeps import disassemble
from ..lite.errors import AsmError


##


def test_amd64_random_bytes_decode_roundtrip_fuzz() -> None:
    rng = random.Random(49501)
    prefixes = (
        b'', b'\x66', b'\xf2', b'\xf3', b'\x48', b'\x49', b'\x4c', b'\x4d',
        b'\x41', b'\x44', b'\x66\x48', b'\xf2\x48', b'\xf3\x48', b'\xf0\x48',
    )
    op_heads = (b'', b'\x0f', b'\x0f\x38', b'\x0f\x3a', b'\xc5', b'\xc4')
    tricky_modrm = (0x04, 0x05, 0x44, 0x45, 0x84, 0x85, 0x0c, 0x0d, 0x4c, 0x4d, 0x8c, 0x8d, 0xc0, 0xc4, 0xff)
    tricky_sib = (0x24, 0x25, 0x20, 0x64, 0xa4, 0xe4, 0x04, 0x05)

    decoded = 0
    for i in range(3000):
        mode = i & 3
        if mode == 0:
            raw = rng.randbytes(rng.randint(1, 15))
        elif mode == 1:
            raw = rng.choice(prefixes) + rng.choice(op_heads) + rng.randbytes(rng.randint(1, 10))
        elif mode == 2:
            raw = (
                rng.choice(prefixes)
                + rng.choice((b'', b'\x0f'))
                + bytes((rng.randrange(256), rng.choice(tricky_modrm), rng.choice(tricky_sib)))
                + rng.randbytes(rng.randint(0, 8))
            )
        else:
            raw = rng.randbytes(rng.randint(1, 24))
            try:
                disassemble(Arch.AMD64, raw)
            except AsmError:
                pass
            continue

        try:
            res = decode_amd64_instruction(raw)
        except AsmError:
            continue

        decoded += 1
        inst = res.inst
        txt = format_amd64_instruction(inst)
        enc = encode_amd64_instruction(inst)
        assert not enc.relocations
        inst2 = decode_amd64_instruction(enc.data).inst
        is_xchg_canon = (
            inst.mnemonic.startswith('xchg')
            and (
                (inst2.mnemonic == 'nop' and len(inst.operands) == 2 and inst.operands[0] == inst.operands[1])
                or (inst2.mnemonic == inst.mnemonic and inst2.operands == inst.operands[::-1])
            )
        )
        assert inst2 == inst or format_amd64_instruction(inst2) == txt or is_xchg_canon, (
            f'raw={raw[:res.length].hex()} -> {txt!r} -> {enc.data.hex()} -> {format_amd64_instruction(inst2)!r}'
        )

    assert decoded > 200


def test_arm64_random_words_decode_roundtrip_fuzz() -> None:
    rng = random.Random(49502)
    decoded = 0
    for i in range(3000):
        if (i & 3) == 3:
            raw = rng.randbytes(rng.randint(1, 24))
            try:
                disassemble(Arch.ARM64, raw)
            except AsmError:
                pass
            continue

        word = rng.getrandbits(32)
        try:
            inst = decode_arm64_word(word)
        except AsmError:
            continue

        decoded += 1
        txt = format_arm64_instruction(inst)
        enc = encode_arm64_instruction(inst)
        assert not enc.relocations
        inst2 = decode_arm64_word(struct.unpack('<I', enc.data)[0])
        assert inst2 == inst or format_arm64_instruction(inst2) == txt, (
            f'word=0x{word:08x} -> {txt!r} -> {enc.data.hex()} -> {format_arm64_instruction(inst2)!r}'
        )

    assert decoded > 200
