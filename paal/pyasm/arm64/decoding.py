"""
arm64 instruction decoding: walk the same spec table backward. Specs are tried in decode order (alias priority, then
fixed-bit specificity), so preferred-disassembly aliases win exactly as in reference disassemblers. Anything matching no
spec raises - pyasm only decodes what it can positively identify.
"""
from ..._utils import check
from ..errors import DecodingError
from .instructions import Arm64Instruction
from .specs import ARM64_DECODE_ORDER


##


def decode_arm64_word(word: int) -> Arm64Instruction:
    check.arg(0 <= word <= 0xffffffff)

    for spec in ARM64_DECODE_ORDER:
        if (word & spec.mask) != spec.bits:
            continue
        if spec.decode_when is not None and not spec.decode_when(word):
            continue
        return Arm64Instruction(spec.mnemonic, tuple(f.decode(word) for f in spec.operands))

    raise DecodingError(f'unsupported arm64 instruction word: {word:#010x}')


def decode_arm64_instruction(data: bytes) -> Arm64Instruction:
    if len(data) != 4:
        raise DecodingError(f'arm64 instructions are exactly 4 bytes, got {len(data)}')
    return decode_arm64_word(int.from_bytes(data, 'little'))
