"""Target-dependent C11 ABI type layout calculator and arithmetic conversion rules."""
import typing as ta

from ....asm.arches import Arch
from ....utils import dataclasses as dc
from ..errors import TypeCheckError
from ..targets import TargetOs
from ..targets import TargetSpec
from .model import C_DOUBLE
from .model import C_FLOAT
from .model import C_INT
from .model import C_LDOUBLE
from .model import C_UINT
from .model import ArrayType
from .model import CType
from .model import EnumType
from .model import FloatKind
from .model import FloatType
from .model import FuncType
from .model import IntRank
from .model import IntType
from .model import PtrType
from .model import RecordDef
from .model import RecordRefType
from .model import RecordRegistry
from .model import VoidType
from .model import as_int_type
from .model import strip_quals


##


def align_up(offset: int, align: int) -> int:
    if align <= 1:
        return offset
    return (offset + align - 1) & ~(align - 1)


@dc.dataclass(frozen=True, slots=True)
class FieldLayout:
    name: str | None
    ty: CType
    offset: int
    bit_offset: int | None = None
    bit_width: int | None = None
    bit_storage_bytes: int | None = None


def _bitfield_storage(
        bit_pos: int,
        bit_width: int,
        f_size: int,
        is_packed: bool,
) -> tuple[int, int, int]:
    """Return `(byte_offset, bit_offset, storage_bytes)` for a non-zero bitfield at `bit_pos`."""

    first_byte = bit_pos // 8
    last_byte = (bit_pos + bit_width - 1) // 8
    span_bytes = last_byte - first_byte + 1
    if is_packed:
        for sz in (1, 2, 4, 8):
            if sz >= span_bytes:
                return first_byte, bit_pos % 8, sz
        return first_byte, bit_pos % 8, 8

    for sz in (1, 2, 4, 8):
        if sz > f_size:
            break
        u_bits = sz * 8
        if (bit_pos // u_bits) == ((bit_pos + bit_width - 1) // u_bits):
            return (bit_pos // u_bits) * sz, bit_pos % u_bits, sz
    u_bits = f_size * 8
    return (bit_pos // u_bits) * f_size, bit_pos % u_bits, f_size


@dc.dataclass(frozen=True, slots=True)
class RecordLayout:
    record_id: int
    size: int
    align: int
    fields: tuple[FieldLayout, ...]
    by_name: ta.Mapping[str, FieldLayout]


class LayoutCalculator:
    """Computes ABI sizes, alignments, struct/union field offsets, and C arithmetic promotions."""

    def __init__(self, target: TargetSpec, records: RecordRegistry) -> None:
        super().__init__()

        self._target = target
        self._records = records
        self._cache: dict[int, RecordLayout] = {}
        self._in_progress: set[int] = set()

    @property
    def target(self) -> TargetSpec:
        return self._target

    @property
    def records(self) -> RecordRegistry:
        return self._records

    def char_type(self) -> IntType:
        return IntType(IntRank.CHAR, self._target.char_signed, is_plain_char=True)

    def size_t(self) -> IntType:
        return IntType(IntRank.LONG, False)

    def ptrdiff_t(self) -> IntType:
        return IntType(IntRank.LONG, True)

    def int_size(self, ty: IntType) -> int:
        r = ty.rank

        if r is IntRank.BOOL or r is IntRank.CHAR:
            return 1

        if r is IntRank.SHORT:
            return self._target.short_size

        if r is IntRank.INT:
            return self._target.int_size

        if r is IntRank.LONG:
            return self._target.long_size

        if r is IntRank.INT128:
            return 16

        return self._target.long_long_size

    def int_align(self, ty: IntType) -> int:
        r = ty.rank

        if r is IntRank.BOOL or r is IntRank.CHAR:
            return 1

        if r is IntRank.SHORT:
            return self._target.short_align

        if r is IntRank.INT:
            return self._target.int_align

        if r is IntRank.LONG:
            return self._target.long_align

        if r is IntRank.INT128:
            return 16

        return self._target.long_long_align

    def size_of(self, ty: CType) -> int:
        if isinstance(ty, VoidType):
            # GNU extension allows sizeof(void) == 1 in some contexts; fail closed unless explicitly handled.
            return 1

        if isinstance(ty, IntType):
            return self.int_size(ty)

        if isinstance(ty, EnumType):
            return self.int_size(ty.underlying)

        if isinstance(ty, FloatType):
            if ty.kind is FloatKind.FLOAT:
                return self._target.float_size

            if ty.kind is FloatKind.DOUBLE:
                return self._target.double_size

            return self._target.long_double_size

        if isinstance(ty, PtrType):
            return self._target.ptr_size

        if isinstance(ty, ArrayType):
            if ty.length is None:
                raise TypeCheckError('sizeof applied to incomplete array type')

            total = ty.length * self.size_of(ty.elem)
            if total > 0x7FFFFFFFFFFFFFFF:
                raise TypeCheckError(f'array size ({total} bytes) exceeds maximum object size')
            return total

        if isinstance(ty, RecordRefType):
            return self.record_layout(ty.record_id).size

        if isinstance(ty, FuncType):
            raise TypeCheckError('sizeof applied to function type')

        raise TypeCheckError(f'cannot compute sizeof for {ty!r}')

    def align_of(self, ty: CType) -> int:
        if isinstance(ty, VoidType):
            return 1

        if isinstance(ty, IntType):
            return self.int_align(ty)

        if isinstance(ty, EnumType):
            return self.int_align(ty.underlying)

        if isinstance(ty, FloatType):
            if ty.kind is FloatKind.FLOAT:
                return self._target.float_align

            if ty.kind is FloatKind.DOUBLE:
                return self._target.double_align

            return self._target.long_double_align

        if isinstance(ty, PtrType):
            return self._target.ptr_align

        if isinstance(ty, ArrayType):
            return self.align_of(ty.elem)

        if isinstance(ty, RecordRefType):
            return self.record_layout(ty.record_id).align

        if isinstance(ty, FuncType):
            return self._target.ptr_align

        raise TypeCheckError(f'cannot compute alignof for {ty!r}')

    def object_align_of(self, ty: CType) -> int:
        """
        Alignment of a standalone variable or object of type `ty`.

        Includes the SysV AMD64 psABI §3.1.2 rule that array variables of at least 16 bytes (and VLAs) are
        at least 16-byte aligned, without altering `alignof(T)` inside structs.
        """

        align = self.align_of(ty)
        if self._target.arch is Arch.AMD64 and isinstance(ty, ArrayType):
            if ty.length is None or self.size_of(ty) >= 16:
                align = max(align, 16)
        return align

    def record_layout(self, record_id: int) -> RecordLayout:
        cached = self._cache.get(record_id)
        if cached is not None:
            return cached

        rdef = self._records.get(record_id)
        if not rdef.is_complete or rdef.fields is None:
            raise TypeCheckError(f'incomplete record type: {rdef.tag or "<anonymous>"}')

        if record_id in self._in_progress:
            raise TypeCheckError(f'recursive record type: {rdef.tag or "<anonymous>"}')

        self._in_progress.add(record_id)
        try:
            layout = self._compute_record_layout(rdef)
        finally:
            self._in_progress.discard(record_id)
        self._cache[record_id] = layout
        return layout

    def _compute_record_layout(self, rdef: RecordDef) -> RecordLayout:
        fields = rdef.fields or ()
        layouts: list[FieldLayout] = []
        by_name: dict[str, FieldLayout] = {}

        max_align = 1
        packed = rdef.is_packed
        pack_align = rdef.pack_align
        is_aapcs64_elf = self._target.arch is Arch.ARM64 and self._target.os is not TargetOs.DARWIN

        if rdef.is_union:
            max_size = 0
            for f in fields:
                nat_align = self.align_of(f.ty)
                base_align = 1 if (packed or f.is_packed) else nat_align
                f_align = max(base_align, f.align_override) if f.align_override is not None else base_align
                if pack_align is not None:
                    f_align = min(f_align, pack_align)
                f_size = 0 if (isinstance(f.ty, ArrayType) and f.ty.length is None) else self.size_of(f.ty)
                if f.bit_width is None or (f.bit_width > 0 and (f.name is not None or is_aapcs64_elf)):
                    max_align = max(max_align, f_align)
                elif f.bit_width == 0 and is_aapcs64_elf:
                    max_align = max(max_align, nat_align)
                max_size = max(max_size, f_size)
                fl = FieldLayout(
                    f.name,
                    f.ty,
                    0,
                    bit_offset=0 if f.bit_width is not None else None,
                    bit_width=f.bit_width,
                )
                layouts.append(fl)
                self._register_field_names(by_name, fl)
            if rdef.align_override is not None:
                max_align = max(max_align, rdef.align_override)
            total_size = align_up(max_size, max_align)
            return RecordLayout(rdef.record_id, total_size, max_align, tuple(layouts), by_name)

        bit_pos = 0

        for idx, f in enumerate(fields):
            is_flex = isinstance(f.ty, ArrayType) and f.ty.length is None and idx == len(fields) - 1
            f_packed = packed or f.is_packed
            nat_align = self.align_of(f.ty)
            base_align = 1 if f_packed else nat_align
            f_align = max(base_align, f.align_override) if f.align_override is not None else base_align
            if pack_align is not None:
                f_align = min(f_align, pack_align)
            f_size = 0 if is_flex else self.size_of(f.ty)

            if f.bit_width is not None:
                if f.bit_width == 0:
                    # Zero-width bitfield aligns to the next natural storage unit boundary (even when packed).
                    # On ELF AAPCS64 (not Apple Darwin), it also contributes natural alignment to the container.
                    bit_pos = align_up(bit_pos, nat_align * 8)
                    if is_aapcs64_elf:
                        max_align = max(max_align, nat_align)
                    continue
                if f.name is not None or is_aapcs64_elf:
                    max_align = max(max_align, f_align)
                bf_packed = f_packed or (pack_align is not None and f_size > pack_align)
                if not bf_packed:
                    align_bits = f_align * 8
                    unit_bits = f_size * 8
                    if f.align_override is not None:
                        bit_pos = align_up(bit_pos, align_bits)
                    elif (bit_pos // unit_bits) != ((bit_pos + f.bit_width - 1) // unit_bits):
                        bit_pos = align_up(bit_pos, align_bits)
                byte_off, boff, stor_bytes = _bitfield_storage(bit_pos, f.bit_width, f_size, bf_packed)
                fl = FieldLayout(
                    f.name,
                    f.ty,
                    byte_off,
                    bit_offset=boff,
                    bit_width=f.bit_width,
                    bit_storage_bytes=stor_bytes if stor_bytes != f_size else None,
                )
                bit_pos += f.bit_width
                layouts.append(fl)
                self._register_field_names(by_name, fl)
                continue

            max_align = max(max_align, f_align)
            offset = align_up((bit_pos + 7) // 8, f_align)
            fl = FieldLayout(f.name, f.ty, offset)
            layouts.append(fl)
            self._register_field_names(by_name, fl)
            bit_pos = (offset + f_size) * 8

        offset = (bit_pos + 7) // 8
        if rdef.align_override is not None:
            max_align = max(max_align, rdef.align_override)
        total_size = align_up(offset, max_align)
        return RecordLayout(rdef.record_id, total_size, max_align, tuple(layouts), by_name)

    def _register_field_names(self, by_name: dict[str, FieldLayout], fl: FieldLayout) -> None:
        if fl.name is not None:
            by_name[fl.name] = fl
            return
        # C11 anonymous struct/union promotes inner members into the enclosing record namespace.
        if isinstance(fl.ty, RecordRefType):
            sub = self.record_layout(fl.ty.record_id)
            for sub_name, sub_fl in sub.by_name.items():
                by_name[sub_name] = FieldLayout(
                    name=sub_name,
                    ty=sub_fl.ty,
                    offset=fl.offset + sub_fl.offset,
                    bit_offset=sub_fl.bit_offset,
                    bit_width=sub_fl.bit_width,
                    bit_storage_bytes=sub_fl.bit_storage_bytes,
                )

    # C11 integer promotions and usual arithmetic conversions.

    def promote_int(self, ty: CType, *, bit_width: int | None = None) -> IntType:
        it = as_int_type(strip_quals(ty))
        if it is None:
            raise TypeCheckError(f'expected integer type for promotion, got {ty!r}')
        if bit_width is not None:
            # C11 §6.3.1.1 ¶2: a bit-field whose values all fit in `int` promotes to `int`;
            # otherwise an unsigned int-width bit-field promotes to `unsigned int`.
            int_bits = self.int_size(C_INT) * 8
            if it.signed and bit_width <= int_bits:
                return C_INT
            if not it.signed and bit_width < int_bits:
                return C_INT
            if not it.signed and bit_width == int_bits and it.rank <= IntRank.INT:
                return C_UINT
        if it.rank < IntRank.INT:
            return C_INT
        return it

    def usual_arith_type(
            self,
            lhs: CType,
            rhs: CType,
            *,
            lhs_bit_width: int | None = None,
            rhs_bit_width: int | None = None,
    ) -> CType:
        lhs = strip_quals(lhs)
        rhs = strip_quals(rhs)
        if isinstance(lhs, FloatType) or isinstance(rhs, FloatType):
            if lhs == C_LDOUBLE or rhs == C_LDOUBLE:
                return C_LDOUBLE
            if lhs == C_DOUBLE or rhs == C_DOUBLE:
                return C_DOUBLE
            return C_FLOAT

        li = self.promote_int(lhs, bit_width=lhs_bit_width)
        ri = self.promote_int(rhs, bit_width=rhs_bit_width)
        if li == ri:
            return li
        if li.signed == ri.signed:
            return li if li.rank > ri.rank else ri
        unsigned_t, signed_t = (li, ri) if not li.signed else (ri, li)
        if unsigned_t.rank >= signed_t.rank:
            return unsigned_t
        if self.int_size(signed_t) > self.int_size(unsigned_t):
            return signed_t
        return IntType(signed_t.rank, False)

    def default_vararg_promote(self, ty: CType, *, bit_width: int | None = None) -> CType:
        if isinstance(ty, FloatType) and ty.kind is FloatKind.FLOAT:
            return C_DOUBLE
        if as_int_type(ty) is not None:
            return self.promote_int(ty, bit_width=bit_width)
        return ty

    def is_signed_int(self, ty: CType) -> bool:
        it = as_int_type(ty)
        return it.signed if it is not None else False

    def is_unsigned_int(self, ty: CType) -> bool:
        it = as_int_type(ty)
        return (not it.signed) if it is not None else False

    def int_min_max(self, ty: IntType) -> tuple[int, int]:
        bits = self.int_size(ty) * 8
        if ty.is_bool:
            return 0, 1
        if ty.signed:
            return -(1 << (bits - 1)), (1 << (bits - 1)) - 1
        return 0, (1 << bits) - 1
