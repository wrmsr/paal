"""
arm64 instruction encoding: pick the first spec table form whose fields match the operands, pack the 32-bit instruction
word (little-endian), and emit any relocation (at offset 0, spanning the word) a symbolic operand produced.

`Arm64EncodingTable` lazily compiles each mnemonic's spec table into an exact-operand-kind dispatch index: `RegField`
operands are packed directly by `(operand_index, shift)` while value-constrained operands run a single-pass
match-and-encode function. Cache population respects the injectable `CacheWarmer` policy so ephemeral scratch threads
defer permanent table writes.
"""
import itertools
import struct
import threading
import typing as ta

from ...errors import EncodingError
from ...errors import UnsupportedFeatureError
from ...relocations import Relocation
from ...relocations import SymbolRef
from ...relocations import SymbolRefModifier
from ...warming import CacheWarmer
from ...warming import get_cache_warmer
from .fields import AddSubImmField
from .fields import AdrField
from .fields import AdrpField
from .fields import Arm64OperandField
from .fields import BarrierField
from .fields import BitHighField
from .fields import BranchField
from .fields import BtiField
from .fields import CondField
from .fields import DupRegField
from .fields import EncodedOperand
from .fields import ImmField
from .fields import LogicalImmField
from .fields import MemBaseField
from .fields import MemPairField
from .fields import MemSImm9Field
from .fields import MemUImm12Field
from .fields import MovImmField
from .fields import MovWideAliasField
from .fields import RegField
from .fields import RegShiftField
from .fields import ShiftAmountField
from .fields import SysRegField
from .fields import VecElemField
from .fields import VecModImmField
from .fields import VecRegListField
from .fields import VecRShiftField
from .immediates import encode_logical_immediate
from .immediates import movz_chunk
from .instructions import Arm64Instruction
from .lite.fields import Arm64RelocationKind
from .operands import Arm64Barrier
from .operands import Arm64BtiKind
from .operands import Arm64Condition
from .operands import Arm64MemOffset
from .operands import Arm64Operand
from .operands import Arm64RegShift
from .operands import Arm64ShiftedImmediate
from .operands import Arm64SysReg
from .operands import Arm64VecElem
from .operands import Arm64VecElemKind
from .operands import Arm64VecRegList
from .registers import Arm64Register
from .registers import Arm64RegisterKind
from .specs import ARM64_SPECS_BY_MNEMONIC
from .specs import Arm64InstructionSpec


##


class EncodedArm64Instruction(ta.NamedTuple):
    data: bytes
    relocations: tuple[Relocation, ...]


##


_PACK_U32 = struct.Struct('<I').pack

_KX = Arm64RegisterKind.X
_KSP = Arm64RegisterKind.SP

_LDST_LO12_BY_SCALE: ta.Mapping[int, Arm64RelocationKind] = frozendict({
    1: Arm64RelocationKind.LDST8_LO12,
    2: Arm64RelocationKind.LDST16_LO12,
    4: Arm64RelocationKind.LDST32_LO12,
    8: Arm64RelocationKind.LDST64_LO12,
    16: Arm64RelocationKind.LDST128_LO12,
})

# A single-pass match+encode function for a non-register operand:
#   - returns `int` (word bits, no relocation) on match
#   - returns `(int, Relocation)` when a symbolic operand produces a relocation
#   - returns `None` when the operand value does not match this form
_ExtraEnc: ta.TypeAlias = ta.Callable[[ta.Any], int | tuple[int, Relocation] | None]

# (base_word, reg_shifts, extras) where reg_shifts is ((op_idx, shift), ...) and extras is ((op_idx, enc_fn), ...)
_Candidate: ta.TypeAlias = tuple[
    int,
    tuple[tuple[int, int], ...],
    tuple[tuple[int, _ExtraEnc], ...],
]

_KindKey: ta.TypeAlias = tuple[ta.Any, ...]
_Index: ta.TypeAlias = ta.Mapping[_KindKey, tuple[_Candidate, ...]]


class _Form(ta.NamedTuple):
    bits: int
    matchers: tuple[ta.Callable[[ta.Any], bool], ...]            # each operand field's `matches`
    encoders: tuple[ta.Callable[[ta.Any], EncodedOperand], ...]  # each operand field's `encode`


def _enc_barrier(v: Arm64Barrier) -> int:
    return v.value << 8


def _enc_bti(v: Arm64BtiKind) -> int:
    return v.value << 6


def _enc_sysreg(v: Arm64SysReg) -> int:
    return v.value << 5


def _enc_bit_high(v: int) -> int | None:
    if 32 <= v < 64:
        return (v - 32) << 19
    return None


def _enc_addsub_int(v: int) -> int | None:
    if 0 <= v <= 0xfff:
        return v << 10
    if (v & 0xfff) == 0 and 0 <= (v >> 12) <= 0xfff:
        return ((v >> 12) << 10) | (1 << 22)
    return None


def _enc_addsub_shifted(v: Arm64ShiftedImmediate) -> int | None:
    if v.value <= 0xfff:
        if v.shift == 0:
            return v.value << 10
        if v.shift == 12:
            return (v.value << 10) | (1 << 22)
    return None


def _enc_addsub_sym(v: SymbolRef) -> tuple[int, Relocation] | None:
    mod = v.modifier
    if mod is SymbolRefModifier.PAGEOFF:
        return 0, Relocation(0, Arm64RelocationKind.ADD_LO12, v.name, v.addend)
    if mod is SymbolRefModifier.TPREL_HI12:
        return 1 << 22, Relocation(0, Arm64RelocationKind.TLSLE_ADD_TPREL_HI12, v.name, v.addend)
    if mod is SymbolRefModifier.TPREL_LO12_NC:
        return 0, Relocation(0, Arm64RelocationKind.TLSLE_ADD_TPREL_LO12_NC, v.name, v.addend)
    return None


def _enc_adr_int(v: int) -> int | None:
    if -0x100000 <= v < 0x100000:
        imm = v & 0x1fffff
        return ((imm & 0b11) << 29) | ((imm >> 2) << 5)
    return None


def _enc_adrp_int(v: int) -> int | None:
    if (v & 0xfff) == 0 and -0x1_0000_0000 <= v < 0x1_0000_0000:
        imm = (v >> 12) & 0x1fffff
        return ((imm & 0b11) << 29) | ((imm >> 2) << 5)
    return None


def _enc_adrp_sym(v: SymbolRef) -> tuple[int, Relocation] | None:
    mod = v.modifier
    if mod is SymbolRefModifier.PAGE:
        return 0, Relocation(0, Arm64RelocationKind.ADR_PAGE21, v.name, v.addend)
    if mod is SymbolRefModifier.GOT_PAGE:
        if v.addend:
            raise UnsupportedFeatureError('GOT page references cannot carry addends')
        return 0, Relocation(0, Arm64RelocationKind.GOT_PAGE21, v.name, 0)
    if mod is SymbolRefModifier.GOTTPREL_PAGE:
        if v.addend:
            raise UnsupportedFeatureError('GOTTPREL page references cannot carry addends')
        return 0, Relocation(0, Arm64RelocationKind.TLSIE_ADR_GOTTPREL_PAGE21, v.name, 0)
    if mod is SymbolRefModifier.TLVP_PAGE:
        if v.addend:
            raise UnsupportedFeatureError('TLVP page references cannot carry addends')
        return 0, Relocation(0, Arm64RelocationKind.TLVP_LOAD_PAGE21, v.name, 0)
    return None


def _enc_mem_base(v: Arm64MemOffset) -> int | None:
    bk = v.base.kind
    if (bk is _KX or bk is _KSP) and type(v.offset) is int and v.offset == 0:
        return v.base.index << 5
    return None


def _enc_movimm_int(v: int) -> int | None:
    if 0 <= v <= 0xffff:
        return v << 5
    return None


def _make_imm_enc(shift: int, hi: int) -> _ExtraEnc:
    def _enc(v: int) -> int | None:
        if 0 <= v < hi:
            return v << shift
        return None
    return _enc


def _make_movimm_shifted_enc(width: int) -> _ExtraEnc:
    def _enc(v: Arm64ShiftedImmediate) -> int | None:
        if v.value <= 0xffff and (v.shift & 15) == 0 and v.shift < width:
            return (v.value << 5) | ((v.shift >> 4) << 21)
        return None
    return _enc


def _make_movwide_enc(width: int, negated: bool) -> _ExtraEnc:
    lo = -(1 << (width - 1))
    hi = 1 << width
    mask = hi - 1

    def _enc(v: int) -> int | None:
        if not (lo <= v < hi):
            return None
        masked = v & mask
        if negated:
            masked ^= mask
        chunk = movz_chunk(masked, width=width)
        if chunk is None:
            return None
        return (chunk[0] << 5) | ((chunk[1] >> 4) << 21)
    return _enc


def _make_logimm_enc(width: int) -> _ExtraEnc:
    lo = -(1 << (width - 1))
    hi = 1 << width
    mask = hi - 1

    def _enc(v: int) -> int | None:
        if not (lo <= v < hi):
            return None
        field = encode_logical_immediate(v & mask, width=width)
        if field is None:
            return None
        return field << 10
    return _enc


def _make_shift_enc(width: int) -> _ExtraEnc:
    w_minus_1 = width - 1

    def _enc(v: int) -> int | None:
        if 0 < v < width:
            return ((-v % width) << 16) | ((w_minus_1 - v) << 10)
        return None
    return _enc


def _make_vec_rshift_enc(width: int) -> _ExtraEnc:
    mask = width - 1

    def _enc(v: int) -> int | None:
        if 1 <= v <= width:
            return ((width - v) & mask) << 16
        return None
    return _enc


def _enc_vec_modimm_int(v: int) -> int | None:
    if 0 <= v <= 0xff:
        return (((v >> 5) & 0x7) << 16) | ((v & 0x1f) << 5)
    return None


def _make_vec_modimm_shifted_enc(shifts: int) -> _ExtraEnc:
    def _enc(v: Arm64ShiftedImmediate) -> int | None:
        if 0 <= v.value <= 0xff and (v.shift & 7) == 0 and (v.shift >> 3) < shifts:
            imm8 = v.value
            return (((imm8 >> 5) & 0x7) << 16) | ((imm8 & 0x1f) << 5) | ((v.shift >> 3) << 13)
        return None
    return _enc


def _make_veclist_enc(shift: int, count: int, kind: Arm64RegisterKind) -> _ExtraEnc:
    def _enc(v: Arm64VecRegList) -> int | None:
        if v.count == count and v.kind is kind and 0 <= v.start < 32:
            return v.start << shift
        return None
    return _enc


def _make_branch_int_enc(bits: int, shift: int) -> _ExtraEnc:
    lim = 1 << (bits + 1)
    mask = (1 << bits) - 1

    def _enc(v: int) -> int | None:
        if (v & 3) == 0 and -lim <= v < lim:
            return ((v >> 2) & mask) << shift
        return None
    return _enc


def _make_branch_sym_enc(symbol_kind: Arm64RelocationKind) -> _ExtraEnc:
    def _enc(v: SymbolRef) -> tuple[int, Relocation] | None:
        if v.modifier is SymbolRefModifier.PLAIN:
            return 0, Relocation(0, symbol_kind, v.name, v.addend)
        return None
    return _enc


def _make_mem_uimm12_enc(scale: int) -> _ExtraEnc:
    scale_shift = scale.bit_length() - 1
    scale_mask = scale - 1
    ldst_kind = _LDST_LO12_BY_SCALE[scale]
    allow_got = scale == 8

    def _enc(v: Arm64MemOffset) -> int | tuple[int, Relocation] | None:
        bk = v.base.kind
        if bk is not _KX and bk is not _KSP:
            return None

        off = v.offset
        if type(off) is int:
            if (off & scale_mask) != 0:
                return None
            scaled = off >> scale_shift
            if 0 <= scaled <= 0xfff:
                return (v.base.index << 5) | (scaled << 10)
            return None

        if type(off) is SymbolRef:
            mod = off.modifier
            if mod is SymbolRefModifier.PAGEOFF:
                return v.base.index << 5, Relocation(0, ldst_kind, off.name, off.addend)
            if mod is SymbolRefModifier.GOT_PAGEOFF and allow_got:
                if off.addend:
                    raise UnsupportedFeatureError('GOT page-offset references cannot carry addends')
                return v.base.index << 5, Relocation(0, Arm64RelocationKind.GOT_LO12, off.name, 0)
            if mod is SymbolRefModifier.GOTTPREL_LO12 and allow_got:
                if off.addend:
                    raise UnsupportedFeatureError('GOTTPREL page-offset references cannot carry addends')
                return v.base.index << 5, Relocation(0, Arm64RelocationKind.TLSIE_LD64_GOTTPREL_LO12_NC, off.name, 0)
            if mod is SymbolRefModifier.TLVP_PAGEOFF and allow_got:
                if off.addend:
                    raise UnsupportedFeatureError('TLVP page-offset references cannot carry addends')
                return v.base.index << 5, Relocation(0, Arm64RelocationKind.TLVP_LOAD_PAGEOFF12, off.name, 0)

        return None

    return _enc


def _make_mem_pair_enc(scale: int) -> _ExtraEnc:
    scale_shift = scale.bit_length() - 1
    scale_mask = scale - 1

    def _enc(v: ta.Any) -> int | None:
        bk = v.base.kind
        if bk is not _KX and bk is not _KSP:
            return None

        off = v.offset
        if type(off) is int and (off & scale_mask) == 0:
            scaled = off >> scale_shift
            if -64 <= scaled < 64:
                return (v.base.index << 5) | ((scaled & 0x7f) << 15)

        return None

    return _enc


def _enc_mem_simm9(v: ta.Any) -> int | None:
    bk = v.base.kind
    if bk is not _KX and bk is not _KSP:
        return None

    off = v.offset
    if type(off) is int and -256 <= off < 256:
        return (v.base.index << 5) | ((off & 0x1ff) << 12)

    return None


def _make_cond_enc(shift: int, invert: bool) -> _ExtraEnc:
    if invert:
        def _enc_inv(v: Arm64Condition) -> int | None:
            val = v.value
            if val < 14:
                return (val ^ 1) << shift
            return None
        return _enc_inv

    def _enc(v: Arm64Condition) -> int:
        return v.value << shift

    return _enc


def _make_dupreg_enc(shift1: int, shift2: int) -> _ExtraEnc:
    def _enc(v: Arm64Register) -> int:
        idx = v.index
        return (idx << shift1) | (idx << shift2)

    return _enc


def _make_vecelem_enc(reg_shift: int, lane_shift: int, lane_bits: int, elem: Arm64VecElemKind) -> _ExtraEnc:
    max_lanes = 1 << lane_bits

    def _enc(v: Arm64VecElem) -> int | None:
        if v.elem is elem and 0 <= v.lane < max_lanes:
            return (v.index << reg_shift) | (v.lane << lane_shift)
        return None

    return _enc


def _field_kinds(f: Arm64OperandField) -> ta.Mapping[ta.Any, tuple[int | None, _ExtraEnc | None]] | None:
    ft = type(f)

    if ft is RegField:
        rf = ta.cast(RegField, f)
        out: dict[ta.Any, tuple[int | None, _ExtraEnc | None]] = {rf.base: (rf.shift, None)}
        if rf.alt31 is not None:
            out[rf.alt31] = (rf.shift, None)
        return out

    if ft is DupRegField:
        df = ta.cast(DupRegField, f)
        enc_dup = _make_dupreg_enc(df.shift1, df.shift2)
        out = {df.base: (None, enc_dup)}
        if df.alt31 is not None:
            out[df.alt31] = (None, enc_dup)
        return out

    if ft is VecElemField:
        vf = ta.cast(VecElemField, f)
        return {Arm64VecElem: (None, _make_vecelem_enc(vf.reg_shift, vf.lane_shift, vf.lane_bits, vf.elem))}

    if ft is VecRegListField:
        vlf = ta.cast(VecRegListField, f)
        return {Arm64VecRegList: (None, _make_veclist_enc(vlf.shift, vlf.count, vlf.kind))}

    if ft is MemUImm12Field:
        return {Arm64MemOffset: (None, _make_mem_uimm12_enc(ta.cast(MemUImm12Field, f).scale))}

    if ft is AddSubImmField:
        return {
            int: (None, _enc_addsub_int),
            Arm64ShiftedImmediate: (None, _enc_addsub_shifted),
            SymbolRef: (None, _enc_addsub_sym),
        }

    if ft is BranchField:
        bf = ta.cast(BranchField, f)
        out = {int: (None, _make_branch_int_enc(bf.bits, bf.shift))}
        if bf.symbol_kind is not None:
            out[SymbolRef] = (None, _make_branch_sym_enc(bf.symbol_kind))
        return out

    if ft is MovWideAliasField:
        mw = ta.cast(MovWideAliasField, f)
        return {int: (None, _make_movwide_enc(mw.width, mw.negated))}

    if ft is LogicalImmField:
        return {int: (None, _make_logimm_enc(ta.cast(LogicalImmField, f).width))}

    if ft is MovImmField:
        return {
            int: (None, _enc_movimm_int),
            Arm64ShiftedImmediate: (None, _make_movimm_shifted_enc(ta.cast(MovImmField, f).width)),
        }

    if ft is MemPairField:
        mp = ta.cast(MemPairField, f)
        return {mp.mode: (None, _make_mem_pair_enc(mp.scale))}

    if ft is MemSImm9Field:
        ms = ta.cast(MemSImm9Field, f)
        return {ms.mode: (None, _enc_mem_simm9)}

    if ft is MemBaseField:
        return {Arm64MemOffset: (None, _enc_mem_base)}

    if ft is ImmField:
        imf = ta.cast(ImmField, f)
        hi = imf.limit if imf.limit is not None else (1 << imf.bits)
        return {int: (None, _make_imm_enc(imf.shift, hi))}

    if ft is ShiftAmountField:
        return {int: (None, _make_shift_enc(ta.cast(ShiftAmountField, f).width))}

    if ft is VecRShiftField:
        return {int: (None, _make_vec_rshift_enc(ta.cast(VecRShiftField, f).width))}

    if ft is VecModImmField:
        shifts = ta.cast(VecModImmField, f).shifts
        return {
            int: (None, _enc_vec_modimm_int),
            Arm64ShiftedImmediate: (None, _make_vec_modimm_shifted_enc(shifts)),
        }

    if ft is RegShiftField:
        return {Arm64RegShift: (None, ta.cast(RegShiftField, f).bits)}

    if ft is BitHighField:
        return {int: (None, _enc_bit_high)}

    if ft is CondField:
        cf = ta.cast(CondField, f)
        return {Arm64Condition: (None, _make_cond_enc(cf.shift, cf.invert))}

    if ft is AdrField:
        return {
            int: (None, _enc_adr_int),
        }

    if ft is AdrpField:
        return {
            int: (None, _enc_adrp_int),
            SymbolRef: (None, _enc_adrp_sym),
        }

    if ft is BarrierField:
        return {Arm64Barrier: (None, _enc_barrier)}

    if ft is BtiField:
        return {Arm64BtiKind: (None, _enc_bti)}

    if ft is SysRegField:
        return {Arm64SysReg: (None, _enc_sysreg)}

    return None


def _build_index_for(specs: ta.Sequence[Arm64InstructionSpec]) -> _Index:
    index: dict[_KindKey, list[_Candidate]] = {}
    for spec in specs:
        fkinds = [_field_kinds(f) for f in spec.operands]
        if any(k is None for k in fkinds):
            return {}

        for combo in itertools.product(*(ta.cast('ta.Mapping', k).items() for k in fkinds)):
            key: list[ta.Any] = []
            reg_shifts: list[tuple[int, int]] = []
            extras: list[tuple[int, _ExtraEnc]] = []
            for idx, (kind, (rshift, enc)) in enumerate(combo):
                key.append(kind)
                if rshift is not None:
                    reg_shifts.append((idx, rshift))
                elif enc is not None:
                    extras.append((idx, enc))

            index.setdefault(tuple(key), []).append((spec.bits, tuple(reg_shifts), tuple(extras)))

    return {k: tuple(v) for k, v in index.items()}


def _build_forms_for(mnemonic: str) -> tuple[tuple[_Form, ...], ...]:
    specs = ARM64_SPECS_BY_MNEMONIC[mnemonic]
    forms = [
        _Form(
            spec.bits,
            tuple(f.matches for f in spec.operands),
            tuple(f.encode for f in spec.operands),
        )
        for spec in specs
    ]
    return tuple(
        tuple(f for f in forms if len(f.matchers) == n)
        for n in range(max((len(f.matchers) for f in forms), default=0) + 1)
    )


def _pack_regs(word: int, reg_shifts: tuple[tuple[int, int], ...], operands: ta.Sequence[ta.Any]) -> int:
    nr = len(reg_shifts)

    if nr == 1:
        i0, s0 = reg_shifts[0]
        return word | (operands[i0].index << s0)

    if nr == 2:
        (i0, s0), (i1, s1) = reg_shifts
        return word | (operands[i0].index << s0) | (operands[i1].index << s1)

    if nr == 3:
        (i0, s0), (i1, s1), (i2, s2) = reg_shifts
        return word | (operands[i0].index << s0) | (operands[i1].index << s1) | (operands[i2].index << s2)

    if nr == 0:
        return word

    for idx, shift in reg_shifts:
        word |= operands[idx].index << shift

    return word


class Arm64EncodingTable:
    """Thread-safe lazy dispatch table for arm64 instruction encoding."""

    __slots__ = (
        '_forms',
        '_indexes',
        '_lock',
        '_warmer',
    )

    def __init__(self, *, warmer: CacheWarmer | None = None) -> None:
        super().__init__()

        self._warmer = warmer
        self._lock = threading.Lock()
        self._forms: dict[str, tuple[tuple[_Form, ...], ...]] = {}
        self._indexes: dict[str, _Index] = {}

    def _active_warmer(self) -> CacheWarmer:
        return self._warmer if self._warmer is not None else get_cache_warmer()

    def warm_index(self, mnemonic: str) -> None:
        if mnemonic in self._indexes:
            return
        with self._lock:
            if mnemonic in self._indexes:
                return
            specs = ARM64_SPECS_BY_MNEMONIC.get(mnemonic)
            if specs is None:
                return
            self._indexes[mnemonic] = _build_index_for(specs)

    def _ensure_index(self, mnemonic: str) -> _Index | None:
        if (idx := self._indexes.get(mnemonic)) is not None:
            return idx
        warmer = self._active_warmer()
        if warmer.should_defer():
            specs = ARM64_SPECS_BY_MNEMONIC.get(mnemonic)
            idx = _build_index_for(specs) if specs is not None else None
            if idx is not None:
                warmer.defer(self.warm_index, mnemonic)
            return idx
        self.warm_index(mnemonic)
        return self._indexes.get(mnemonic)

    def warm_forms(self, mnemonic: str) -> None:
        if mnemonic in self._forms:
            return
        with self._lock:
            if mnemonic in self._forms:
                return
            self._forms[mnemonic] = _build_forms_for(mnemonic)

    def _ensure_forms(self, mnemonic: str) -> tuple[tuple[_Form, ...], ...]:
        if (by_count := self._forms.get(mnemonic)) is not None:
            return by_count
        warmer = self._active_warmer()
        if warmer.should_defer():
            by_count = _build_forms_for(mnemonic)
            warmer.defer(self.warm_forms, mnemonic)
            return by_count
        self.warm_forms(mnemonic)
        return self._forms[mnemonic]

    def encode(
            self,
            mnemonic: str,
            operands: ta.Sequence[Arm64Operand] = (),
    ) -> tuple[bytes, tuple[Relocation, ...]]:
        index = self._indexes.get(mnemonic)
        if index is None:
            index = self._ensure_index(mnemonic)
            if index is None:
                raise EncodingError(f'unknown arm64 mnemonic: {mnemonic!r}')

        n = len(operands)

        if n == 2:
            o0, o1 = operands
            k0 = o0.kind if type(o0) is Arm64Register else type(o0)
            k1 = o1.kind if type(o1) is Arm64Register else type(o1)
            candidates = index.get((k0, k1))

        elif n == 3:
            o0, o1, o2 = operands
            k0 = o0.kind if type(o0) is Arm64Register else type(o0)
            k1 = o1.kind if type(o1) is Arm64Register else type(o1)
            k2 = o2.kind if type(o2) is Arm64Register else type(o2)
            candidates = index.get((k0, k1, k2))

        elif n == 1:
            o0 = operands[0]
            k0 = o0.kind if type(o0) is Arm64Register else type(o0)
            candidates = index.get((k0,))

        elif n == 0:
            candidates = index.get(())

        elif n == 4:
            o0, o1, o2, o3 = operands
            k0 = o0.kind if type(o0) is Arm64Register else type(o0)
            k1 = o1.kind if type(o1) is Arm64Register else type(o1)
            k2 = o2.kind if type(o2) is Arm64Register else type(o2)
            k3 = o3.kind if type(o3) is Arm64Register else type(o3)
            candidates = index.get((k0, k1, k2, k3))

        else:
            candidates = index.get(tuple(
                op.kind if type(op) is Arm64Register else type(op) for op in operands
            ))

        if candidates is not None:
            for base_word, reg_shifts, extras in candidates:
                ne = len(extras)

                if ne == 0:
                    return _PACK_U32(_pack_regs(base_word, reg_shifts, operands)), ()

                if ne == 1:
                    ei, efn = extras[0]
                    res = efn(operands[ei])
                    if res is None:
                        continue
                    if isinstance(res, int):
                        return _PACK_U32(_pack_regs(base_word | res, reg_shifts, operands)), ()
                    bits, reloc = res
                    return _PACK_U32(_pack_regs(base_word | bits, reg_shifts, operands)), (reloc,)

                word = base_word
                relocations: tuple[Relocation, ...] = ()

                for ei, efn in extras:
                    res = efn(operands[ei])
                    if res is None:
                        break
                    if isinstance(res, int):
                        word |= res
                    else:
                        word |= res[0]
                        relocations += (res[1],)

                else:
                    if len(relocations) > 1:
                        inst = Arm64Instruction(mnemonic, tuple(operands))
                        raise EncodingError(f'instruction produced multiple relocations: {inst!r}')

                    return _PACK_U32(_pack_regs(word, reg_shifts, operands)), relocations

        else:
            by_count = self._ensure_forms(mnemonic)

            if n < len(by_count):
                for word, matchers, encoders in by_count[n]:
                    for matches, v in zip(matchers, operands):
                        if not matches(v):
                            break

                    else:
                        relocations = ()

                        for encode, v in zip(encoders, operands):
                            bits, relocation = encode(v)
                            word |= bits
                            if relocation is not None:
                                relocations += (relocation,)

                        if len(relocations) > 1:
                            inst = Arm64Instruction(mnemonic, tuple(operands))
                            raise EncodingError(f'instruction produced multiple relocations: {inst!r}')

                        return _PACK_U32(word), relocations

        raise EncodingError(
            f'no encodable form of {mnemonic!r} for operands {operands!r} '
            f'({len(ARM64_SPECS_BY_MNEMONIC[mnemonic])} forms considered)',
        )


_DEFAULT_TABLE = Arm64EncodingTable()

encode_arm64 = _DEFAULT_TABLE.encode


def encode_arm64_instruction(inst: Arm64Instruction) -> EncodedArm64Instruction:
    return EncodedArm64Instruction(*encode_arm64(inst.mnemonic, inst.operands))
