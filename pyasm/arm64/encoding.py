"""
arm64 instruction encoding: walk the spec table forward. Form selection is by mnemonic plus operand matching, in
table order; the encoded result is the 4 little-endian instruction bytes plus any relocation (at offset 0, spanning
the word) a symbolic operand produced.
"""
import typing as ta

from ..errors import EncodingError
from ..relocations import Relocation
from .instructions import Arm64Instruction
from .specs import ARM64_SPECS_BY_MNEMONIC
from .specs import Arm64InstructionSpec


##


class EncodedArm64Instruction(ta.NamedTuple):
    data: bytes
    relocations: tuple[Relocation, ...]


def _try_encode(spec: Arm64InstructionSpec, inst: Arm64Instruction) -> EncodedArm64Instruction | None:
    if len(spec.operands) != len(inst.operands):
        return None
    for f, v in zip(spec.operands, inst.operands):
        if not f.matches(v):
            return None

    word = spec.bits
    relocations: list[Relocation] = []
    for f, v in zip(spec.operands, inst.operands):
        eo = f.encode(v)
        word |= eo.bits
        if eo.relocation is not None:
            relocations.append(eo.relocation)

    if len(relocations) > 1:
        raise EncodingError(f'instruction produced multiple relocations: {inst!r}')
    return EncodedArm64Instruction(word.to_bytes(4, 'little'), tuple(relocations))


def encode_arm64_instruction(inst: Arm64Instruction) -> EncodedArm64Instruction:
    specs = ARM64_SPECS_BY_MNEMONIC.get(inst.mnemonic)
    if specs is None:
        raise EncodingError(f'unknown arm64 mnemonic: {inst.mnemonic!r}')

    for spec in specs:
        if (enc := _try_encode(spec, inst)) is not None:
            return enc

    raise EncodingError(
        f'no encodable form of {inst.mnemonic!r} for operands {inst.operands!r} '
        f'({len(specs)} forms considered)',
    )
