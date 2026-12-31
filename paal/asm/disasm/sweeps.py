"""
Linear-sweep disassembly: walk a byte range decoding one instruction at a time via the per-arch decoder, producing
addressed records. Decode failures are surfaced explicitly - by default they raise (fail closed); in forensic mode the
offending bytes are emitted as a raw data record rather than pretending to decode.
"""
import typing as ta

from ...utils import check
from ...utils import dataclasses as dc
from ..arch.amd64.decoding import decode_amd64_instruction
from ..arch.amd64.printing import format_amd64_instruction
from ..arch.arm64.decoding import decode_arm64_instruction
from ..arch.arm64.printing import format_arm64_instruction
from ..arches import Arch
from ..dialects import AsmDialect
from ..errors import DecodingError


##


@dc.dataclass(frozen=True, slots=True)
@dc.class_options(no_gc=True)
class DecodedInstruction:
    address: int
    data: bytes
    instruction: ta.Any        # the per-arch Instruction, or None for an undecodable (forensic) record
    text: str
    branch_target: int | None = None  # absolute target of a pc-relative branch with a literal displacement

    @property
    def is_data(self) -> bool:
        return self.instruction is None

    @property
    def mnemonic(self) -> str | None:
        return None if self.instruction is None else self.instruction.mnemonic


_AMD64_BRANCHES: ta.AbstractSet[str] = frozenset([
    'jmp',
    'callq',
    *(f'j{p}' for p in (
        'o',
        'no',
        'b',
        'ae',
        'e',
        'ne',
        'be',
        'a',
        's',
        'ns',
        'p',
        'np',
        'l',
        'ge',
        'le',
        'g',
    )),
])

_ARM64_BRANCH_PREFIXES = (
    'b',
    'bl',
    'cbz',
    'cbnz',
    'tbz',
    'tbnz',
)


def _amd64_branch_target(inst: ta.Any, address: int, length: int) -> int | None:
    if inst.mnemonic in _AMD64_BRANCHES and inst.operands and isinstance(inst.operands[-1], int):
        return address + length + inst.operands[-1]
    return None


def _arm64_branch_target(inst: ta.Any, address: int, length: int) -> int | None:
    mn = inst.mnemonic
    if (mn in ('b', 'bl', 'cbz', 'cbnz', 'tbz', 'tbnz') or mn.startswith('b.')) \
            and inst.operands and isinstance(inst.operands[-1], int):
        return address + inst.operands[-1]
    return None


@dc.dataclass(frozen=True, slots=True)
@dc.class_options(no_gc=True, unboxed='auto')
class _ArchDisasm:
    decode_at: ta.Callable[[bytes, int], tuple[ta.Any, int]]
    format: ta.Callable[..., str]
    min_step: int
    branch_target: ta.Callable[[ta.Any, int, int], int | None]


def _amd64_decode_at(data: bytes, pos: int) -> tuple[ta.Any, int]:
    dec = decode_amd64_instruction(data, pos)
    return dec.inst, dec.length


def _arm64_decode_at(data: bytes, pos: int) -> tuple[ta.Any, int]:
    return decode_arm64_instruction(data[pos:pos + 4]), 4


_ARCHES: ta.Mapping[Arch, _ArchDisasm] = frozendict({
    Arch.AMD64: _ArchDisasm(_amd64_decode_at, format_amd64_instruction, 1, _amd64_branch_target),
    Arch.ARM64: _ArchDisasm(_arm64_decode_at, format_arm64_instruction, 4, _arm64_branch_target),
})


def disassemble(
        arch: Arch,
        data: bytes,
        *,
        base_address: int = 0,
        dialect: AsmDialect = AsmDialect.ELF,
        forensic: bool = False,
) -> list[DecodedInstruction]:
    ad = _ARCHES[arch]
    out: list[DecodedInstruction] = []
    pos = 0
    while pos < len(data):
        try:
            inst, length = ad.decode_at(data, pos)
        except DecodingError:
            if not forensic:
                raise
            length = min(ad.min_step, len(data) - pos)
            raw = data[pos:pos + length]
            out.append(DecodedInstruction(base_address + pos, raw, None, _data_directive(raw)))
            pos += length
            continue
        check.state(length > 0)
        raw = data[pos:pos + length]
        address = base_address + pos
        target = ad.branch_target(inst, address, length)
        out.append(DecodedInstruction(address, raw, inst, ad.format(inst, dialect=dialect), target))
        pos += length
    return out


def _data_directive(raw: bytes) -> str:
    return '.byte ' + ', '.join(f'0x{b:02x}' for b in raw)
