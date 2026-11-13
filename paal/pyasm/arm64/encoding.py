"""
arm64 instruction encoding: walk the spec table forward. Form selection is by mnemonic plus operand matching, in table
order; the encoded result is the 4 little-endian instruction bytes plus any relocation (at offset 0, spanning the word)
a symbolic operand produced.

The encoder walks the table through `_FORMS`: each spec as its fixed bits and its fields' bound methods, the specs of a
mnemonic grouped by operand count. An encoding is a plain `(data, relocations)` pair until it is asked for as an
EncodedArm64Instruction: instances of classes are what costs here, and one is encoded for every instruction assembled.
"""
import typing as ta

from ..errors import EncodingError
from ..relocations import Relocation
from .fields import EncodedOperand
from .instructions import Arm64Instruction
from .operands import Arm64Operand
from .specs import ARM64_SPECS_BY_MNEMONIC


##


class EncodedArm64Instruction(ta.NamedTuple):
    data: bytes
    relocations: tuple[Relocation, ...]


##


class _Form(ta.NamedTuple):
    bits: int
    matchers: tuple[ta.Callable[[ta.Any], bool], ...]            # each operand field's `matches`
    encoders: tuple[ta.Callable[[ta.Any], EncodedOperand], ...]  # each operand field's `encode`


def _build_forms() -> ta.Mapping[str, tuple[tuple[_Form, ...], ...]]:
    # by mnemonic, then by operand count: the forms to try, in table order
    out: dict[str, tuple[tuple[_Form, ...], ...]] = {}
    for mnemonic, specs in ARM64_SPECS_BY_MNEMONIC.items():
        forms = [
            _Form(spec.bits, tuple(f.matches for f in spec.operands), tuple(f.encode for f in spec.operands))
            for spec in specs
        ]
        out[mnemonic] = tuple(
            tuple(f for f in forms if len(f.matchers) == n)
            for n in range(max(len(f.matchers) for f in forms) + 1)
        )
    return out


_FORMS: ta.Mapping[str, tuple[tuple[_Form, ...], ...]] = _build_forms()


def encode_arm64(
        mnemonic: str,
        operands: ta.Sequence[Arm64Operand] = (),
) -> tuple[bytes, tuple[Relocation, ...]]:
    """An instruction's bytes and relocations, from its mnemonic and operands: what an EncodedArm64Instruction holds."""

    by_count = _FORMS.get(mnemonic)
    if by_count is None:
        raise EncodingError(f'unknown arm64 mnemonic: {mnemonic!r}')

    n = len(operands)
    if n < len(by_count):
        for word, matchers, encoders in by_count[n]:
            for matches, v in zip(matchers, operands):
                if not matches(v):
                    break
            else:
                relocations: tuple[Relocation, ...] = ()
                for encode, v in zip(encoders, operands):
                    bits, relocation = encode(v)
                    word |= bits
                    if relocation is not None:
                        relocations += (relocation,)
                if len(relocations) > 1:
                    inst = Arm64Instruction(mnemonic, tuple(operands))
                    raise EncodingError(f'instruction produced multiple relocations: {inst!r}')
                return word.to_bytes(4, 'little'), relocations

    raise EncodingError(
        f'no encodable form of {mnemonic!r} for operands {operands!r} '
        f'({len(ARM64_SPECS_BY_MNEMONIC[mnemonic])} forms considered)',
    )


def encode_arm64_instruction(inst: Arm64Instruction) -> EncodedArm64Instruction:
    return EncodedArm64Instruction(*encode_arm64(inst.mnemonic, inst.operands))
