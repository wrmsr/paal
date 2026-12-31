"""
The arm64 fluent assembler. `emit(...)` encodes one instruction into the buffer; the named methods are thin conveniences
over it. Branch instructions targeting a fragment-local Label are fixed-width, so they are emitted as buffer patches
that resolve the 4-byte word once the label offset is known. The register constants are reachable as attributes
(``asm.X29``) via the Arm64Registers mixin.
"""
import struct
import typing as ta

from ....utils import check
from ...assembling import AssemblerBase
from ...buffers import LabelResolver
from ...buffers import PatchEncoder
from ...errors import EncodingError
from ...labels import Label
from .encoding import encode_arm64
from .fields import BranchField
from .fields import RegField
from .immediates import match_movn
from .immediates import match_movz
from .operands import Arm64Condition
from .operands import Arm64MemPostIndex
from .operands import Arm64MemPreIndex
from .operands import Arm64Operand
from .operands import Arm64ShiftedImmediate
from .registers import Arm64Register
from .registers import Arm64RegisterKind
from .registers import Arm64Registers
from .specs import ARM64_SPECS_BY_MNEMONIC


##


_PACK_U32 = struct.Struct('<I').pack

# the branch/pc-relative mnemonics whose final operand is a (label) target
_BRANCH_TARGET_LAST: ta.AbstractSet[str] = frozenset([
    'adr',
    'b',
    'bl',
    'cbz',
    'cbnz',
    'tbz',
    'tbnz',
    'ldr',
    *(f'b.{c.name.lower()}' for c in Arm64Condition),
])


def _build_branch_tables() -> tuple[
    ta.Mapping[str, tuple[int, int, int, int]],
    ta.Mapping[tuple[str, Arm64RegisterKind], tuple[int, int, int, int, int]],
    ta.Mapping[str, tuple[int, int, int]],
]:
    branch0: dict[str, tuple[int, int, int, int]] = {}
    branch1: dict[tuple[str, Arm64RegisterKind], tuple[int, int, int, int, int]] = {}
    fallback: dict[str, tuple[int, int, int]] = {}
    for mn in _BRANCH_TARGET_LAST:
        for spec in ARM64_SPECS_BY_MNEMONIC[mn]:
            ops = spec.operands
            if not ops or type(ops[-1]) is not BranchField:
                continue
            bf = ops[-1]
            lim = 1 << (bf.bits + 1)
            mask = (1 << bf.bits) - 1
            shift = bf.shift
            if len(ops) == 1:
                branch0[mn] = (spec.bits, lim, mask, shift)
            elif len(ops) == 2 and type(ops[0]) is RegField:
                rf = ops[0]
                entry = (spec.bits, rf.shift, lim, mask, shift)
                branch1.setdefault((mn, rf.base), entry)
                if rf.alt31 is not None:
                    branch1.setdefault((mn, rf.alt31), entry)
            else:
                fallback[mn] = (lim, mask, shift)
    return frozendict(branch0), frozendict(branch1), frozendict(fallback)


_BRANCH0, _BRANCH1, _BRANCH_FALLBACK = _build_branch_tables()


@ta.final
class _Arm64BranchPatch:
    """Fixed-width arm64 PC-relative patch: base word encoded once, only delta OR'd in at finish time."""

    __slots__ = ('_base_word', '_lim', '_mask', '_shift', '_target', '_mnemonic')

    def __init__(
            self,
            base_word: int,
            lim: int,
            mask: int,
            shift: int,
            target: Label,
            mnemonic: str,
    ) -> None:
        self._base_word = base_word
        self._lim = lim
        self._mask = mask
        self._shift = shift
        self._target = target
        self._mnemonic = mnemonic

    def __call__(self, offset: int, resolve: LabelResolver) -> bytes:
        delta = resolve(self._target) - offset
        if (delta & 3) != 0 or not (-self._lim <= delta < self._lim):
            raise EncodingError(f'no encodable form of {self._mnemonic!r} for branch displacement {delta}')
        return _PACK_U32(self._base_word | (((delta >> 2) & self._mask) << self._shift))


@ta.final
class _Arm64AdrPatch:
    """Fixed-width arm64 PC-relative byte-offset patch for `adr Xd, label`."""

    __slots__ = ('_base_word', '_target')

    def __init__(self, rd_index: int, target: Label) -> None:
        self._base_word = 0x10000000 | rd_index
        self._target = target

    def __call__(self, offset: int, resolve: LabelResolver) -> bytes:
        delta = resolve(self._target) - offset
        if not (-0x100000 <= delta < 0x100000):
            raise EncodingError(f"no encodable form of 'adr' for PC-relative displacement {delta}")
        imm = delta & 0x1fffff
        return _PACK_U32(self._base_word | ((imm & 0b11) << 29) | ((imm >> 2) << 5))


def make_arm64_branch_patch(
        mnemonic: str,
        head: ta.Sequence[Arm64Operand],
        target: Label,
) -> PatchEncoder:
    """Pre-encode an arm64 label-targeted branch or literal load into a direct word-patching callback."""

    nh = len(head)
    if mnemonic == 'adr' and nh == 1:
        o0 = head[0]
        if type(o0) is Arm64Register and o0.kind is Arm64RegisterKind.X:
            return _Arm64AdrPatch(o0.index, target)
    if nh == 0:
        if (info0 := _BRANCH0.get(mnemonic)) is not None:
            base_word, lim, mask, shift = info0
            return _Arm64BranchPatch(base_word, lim, mask, shift, target, mnemonic)
    elif nh == 1:
        o0 = head[0]
        if type(o0) is Arm64Register and (info1 := _BRANCH1.get((mnemonic, o0.kind))) is not None:
            base_bits, rshift, lim, mask, shift = info1
            return _Arm64BranchPatch(base_bits | (o0.index << rshift), lim, mask, shift, target, mnemonic)
    if (fb := _BRANCH_FALLBACK.get(mnemonic)) is not None:
        base_bytes = encode_arm64(mnemonic, (*head, 0))[0]
        base_word = int.from_bytes(base_bytes, 'little')
        lim, mask, shift = fb
        return _Arm64BranchPatch(base_word, lim, mask, shift, target, mnemonic)
    # Invalid operand combination for a label branch: fail closed via encode_arm64
    encode_arm64(mnemonic, (*head, 0))
    raise EncodingError(f'unsupported arm64 label branch: {mnemonic!r}')


class Arm64Assembler(AssemblerBase, Arm64Registers):
    def emit(self, mnemonic: str, *operands: Arm64Operand) -> None:
        # a branch to a fragment-local label is patched once the label resolves
        if operands and isinstance(operands[-1], Label) and mnemonic in _BRANCH_TARGET_LAST:
            self._emit_label_branch(mnemonic, operands)
            return
        self.put_bytes(*encode_arm64(mnemonic, operands))

    def _emit_label_branch(self, mnemonic: str, operands: tuple[Arm64Operand, ...]) -> None:
        target = ta.cast(Label, operands[-1])
        self.buffer.put_patch(4, make_arm64_branch_patch(mnemonic, operands[:-1], target))

    @staticmethod
    def _alignment_filler(size: int) -> bytes:
        check.arg(size % 4 == 0, 'arm64 code alignment must be a multiple of 4')
        return b'\x1f\x20\x03\xd5' * (size // 4)  # nop

    # convenience: materialize an arbitrary value into a register (single instruction where possible)

    def mov_imm(self, rd: Arm64Register, value: int) -> None:
        check.arg(rd.kind in (Arm64RegisterKind.X, Arm64RegisterKind.W))
        width = 64 if rd.kind is Arm64RegisterKind.X else 32
        masked = value & ((1 << width) - 1)

        if match_movz(masked, width=width) is not None or match_movn(masked, width=width) is not None:
            self.emit('mov', rd, masked)
            return

        # movz the low chunk, then movk the remaining nonzero chunks
        self.emit('movz', rd, Arm64ShiftedImmediate(masked & 0xffff, 0))
        for shift in range(16, width, 16):
            chunk = (masked >> shift) & 0xffff
            if chunk:
                self.emit('movk', rd, Arm64ShiftedImmediate(chunk, shift))

    # a curated set of common named methods (everything else goes through emit)

    def ret(self, rn: Arm64Register | None = None) -> None:
        self.emit('ret') if rn is None else self.emit('ret', rn)

    def nop(self) -> None:
        self.emit('nop')

    def add(self, rd: Arm64Register, rn: Arm64Register, op: Arm64Operand) -> None:
        self.emit('add', rd, rn, op)

    def sub(self, rd: Arm64Register, rn: Arm64Register, op: Arm64Operand) -> None:
        self.emit('sub', rd, rn, op)

    def mov(self, rd: Arm64Register, src: Arm64Operand) -> None:
        if isinstance(src, int):
            self.mov_imm(rd, src)
        else:
            self.emit('mov', rd, src)

    def ldr(self, rt: Arm64Register, addr: Arm64Operand) -> None:
        self.emit('ldr', rt, addr)

    def str_(self, rt: Arm64Register, addr: Arm64Operand) -> None:
        self.emit('str', rt, addr)

    def stp(self, rt: Arm64Register, rt2: Arm64Register, addr: Arm64Operand) -> None:
        self.emit('stp', rt, rt2, addr)

    def ldp(self, rt: Arm64Register, rt2: Arm64Register, addr: Arm64Operand) -> None:
        self.emit('ldp', rt, rt2, addr)

    def bl(self, target: Arm64Operand) -> None:
        self.emit('bl', target)

    def blr(self, rn: Arm64Register) -> None:
        self.emit('blr', rn)

    def b(self, target: Arm64Operand) -> None:
        self.emit('b', target)

    def cbz(self, rt: Arm64Register, target: Arm64Operand) -> None:
        self.emit('cbz', rt, target)

    def cbnz(self, rt: Arm64Register, target: Arm64Operand) -> None:
        self.emit('cbnz', rt, target)

    @staticmethod
    def pre(base: Arm64Register, offset: int) -> Arm64MemPreIndex:
        return Arm64MemPreIndex(base, offset)

    @staticmethod
    def post(base: Arm64Register, offset: int) -> Arm64MemPostIndex:
        return Arm64MemPostIndex(base, offset)
