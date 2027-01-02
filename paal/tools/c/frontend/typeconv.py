"""Conversion from C11 `CType`s to mid-level C-IR `IrType`s and `IrTypeDef` records."""

from ....asm.arches import Arch
from ..errors import LowerError
from ..ir import IR_F32
from ..ir import IR_F64
from ..ir import IR_I8
from ..ir import IR_I16
from ..ir import IR_I32
from ..ir import IR_I64
from ..ir import IR_PTR
from ..ir import IR_U8
from ..ir import IR_U16
from ..ir import IR_U32
from ..ir import IR_U64
from ..ir import IR_VOID
from ..ir import AggType
from ..ir import IrType
from ..ir import IrTypeDef
from ..ir import IrTypeField
from ..ir import ScalarType
from ..types import ArrayType
from ..types import CType
from ..types import EnumType
from ..types import FloatKind
from ..types import FloatType
from ..types import FuncType
from ..types import IntType
from ..types import LayoutCalculator
from ..types import PtrType
from ..types import RecordRefType
from ..types import RecordRegistry
from ..types import VoidType


##


class TypeConverter:
    """Maps `CType`s to `IrType`s and collects ABI-accurate `IrTypeDef`s for structs/unions."""

    def __init__(self, *, layout: LayoutCalculator, records: RecordRegistry) -> None:
        super().__init__()

        self._layout = layout
        self._records = records
        self._typedefs: dict[int, IrTypeDef] = {}
        self._typedef_order: list[int] = []

    def typedefs(self) -> tuple[IrTypeDef, ...]:
        return tuple(self._typedefs[rid] for rid in self._typedef_order)

    def to_ir_scalar(self, ty: CType) -> ScalarType:
        ir = self.to_ir_type(ty)

        if not isinstance(ir, ScalarType):
            raise LowerError(f'expected scalar IR type, got {ir!r} (from {ty!r})')

        return ir

    def to_ir_type(self, ty: CType) -> IrType:
        if isinstance(ty, VoidType):
            return IR_VOID

        if isinstance(ty, IntType):
            return self._int_to_ir(ty)

        if isinstance(ty, EnumType):
            return self._int_to_ir(ty.underlying)

        if isinstance(ty, FloatType):
            if ty.kind is FloatKind.FLOAT:
                return IR_F32

            if ty.kind is FloatKind.LONG_DOUBLE and self._layout.target.long_double_size != 8:
                raise LowerError(
                    f'long double ({self._layout.target.long_double_size}-byte ABI) is not supported '
                    f'on target {self._layout.target.name!r}',
                )

            return IR_F64

        if isinstance(ty, (PtrType, ArrayType, FuncType)):
            return IR_PTR

        if isinstance(ty, RecordRefType):
            td = self.ensure_typedef(ty.record_id)
            return AggType(td.name, td.size, td.align)

        raise LowerError(f'cannot lower C type to IR: {ty!r}')

    def _int_to_ir(self, ty: IntType) -> ScalarType:
        sz = self._layout.int_size(ty)

        if sz == 1:
            return IR_I8 if ty.signed else IR_U8

        if sz == 2:
            return IR_I16 if ty.signed else IR_U16

        if sz == 4:
            return IR_I32 if ty.signed else IR_U32

        if sz == 8:
            return IR_I64 if ty.signed else IR_U64

        raise LowerError(f'{sz * 8}-bit integer type (__int128) is not supported')

    def ensure_typedef(self, record_id: int) -> IrTypeDef:
        cached = self._typedefs.get(record_id)
        if cached is not None:
            return cached

        self._validate_byval_record(record_id)
        rdef = self._records.get(record_id)
        rlayout = self._layout.record_layout(record_id)
        safe_tag = rdef.tag or 'anon'
        name = f'T_{safe_tag}_{record_id}'

        if self._layout.target.arch is Arch.ARM64:
            abi_fields = self._abi_fields_arm64(record_id, rlayout.size)
        else:
            abi_fields = self._abi_fields_amd64(record_id, rlayout.size, rlayout.align)

        if rdef.is_union:
            td = IrTypeDef(
                name=name,
                align=rlayout.align,
                size=rlayout.size,
                fields=(IrTypeField(IR_U8, rlayout.size),) if rlayout.size > 0 else (),
                variants=(abi_fields,) if abi_fields else (),
                is_union=True,
            )
        else:
            td = IrTypeDef(
                name=name,
                align=rlayout.align,
                size=rlayout.size,
                fields=abi_fields,
                is_union=False,
            )

        self._typedefs[record_id] = td
        self._typedef_order.append(record_id)
        return td

    def _validate_byval_record(self, record_id: int) -> None:
        """
        Fail closed when a by-value aggregate contains unsupported scalar types (`__int128`, non-8B `long double`).
        """

        def check_ty(ty: CType) -> None:
            if isinstance(ty, IntType):
                self._int_to_ir(ty)
            elif isinstance(ty, FloatType):
                if ty.kind is FloatKind.LONG_DOUBLE and self._layout.target.long_double_size != 8:
                    raise LowerError(
                        f'long double ({self._layout.target.long_double_size}-byte ABI) is not supported '
                        f'on target {self._layout.target.name!r}',
                    )
            elif isinstance(ty, ArrayType):
                if ty.length is not None and ty.length > 0:
                    check_ty(ty.elem)
            elif isinstance(ty, RecordRefType):
                self._validate_byval_record(ty.record_id)

        rlayout = self._layout.record_layout(record_id)
        for fl in rlayout.fields:
            if fl.bit_width is None or fl.bit_width > 0:
                check_ty(fl.ty)

    def classify_sysv_amd64_record(self, record_id: int) -> tuple[str, ...]:
        """
        Return the SysV AMD64 eightbyte classes (`'INTEGER'`/`'SSE'`) for `record_id`, or `()` if passed in MEMORY.
        """

        rlayout = self._layout.record_layout(record_id)
        sz = rlayout.size
        if sz <= 0 or sz > 16:
            return ()

        cls = ['NO_CLASS', 'NO_CLASS']
        if not self._classify_record_sysv_amd64(record_id, 0, cls):
            return ()

        c0, c1 = cls
        if c0 == 'NO_CLASS':
            return ()
        if c1 == 'NO_CLASS':
            return (c0,)
        return (c0, c1)

    def classify_arm64_record_hfa(self, record_id: int) -> tuple[FloatKind, int] | None:
        """Return `(FloatKind, count)` if `record_id` is a 1..4-element AAPCS64 HFA, else `None`."""

        rlayout = self._layout.record_layout(record_id)
        sz = rlayout.size
        if sz <= 0 or sz > 32:
            return None

        hfa = self._classify_record_arm64_hfa(record_id)
        if hfa is None or hfa[0] is None or not (1 <= hfa[1] <= 4):
            return None
        elem_sz = 4 if hfa[0] is FloatKind.FLOAT else 8
        if hfa[1] * elem_sz != sz:
            return None
        return (hfa[0], hfa[1])

    def _abi_fields_amd64(self, record_id: int, sz: int, align: int) -> tuple[IrTypeField, ...]:
        """
        Synthesize canonical SysV AMD64 ABI-equivalent QBE fields (exact eightbyte classes, no padding corruption).
        """

        if sz <= 0 or sz > 16:
            return ()

        cls = ['NO_CLASS', 'NO_CLASS']
        if not self._classify_record_sysv_amd64(record_id, 0, cls):
            return ()

        c0, c1 = cls
        if c0 == 'NO_CLASS':
            return ()

        if c1 == 'NO_CLASS':
            if c0 == 'INTEGER':
                return (IrTypeField(IR_U8, min(sz, 8)),)
            if sz <= 4:
                return (IrTypeField(IR_F32, 1),)
            if sz == 8:
                return (IrTypeField(IR_F64, 1),) if align >= 8 else (IrTypeField(IR_F32, 2),)
            return (IrTypeField(IR_F64, 1),)

        if c0 == 'INTEGER' and c1 == 'INTEGER':
            return (IrTypeField(IR_U8, sz),)

        if c0 == 'SSE' and c1 == 'SSE':
            if sz == 12:
                return (IrTypeField(IR_F32, 3),)
            if sz == 16 and align <= 4:
                return (IrTypeField(IR_F32, 4),)
            return (IrTypeField(IR_F64, 2),)

        if c0 == 'INTEGER' and c1 == 'SSE':
            if sz == 12:
                return (IrTypeField(IR_U32, 2), IrTypeField(IR_F32, 1))
            if sz == 16 and align <= 4:
                return (IrTypeField(IR_U32, 2), IrTypeField(IR_F32, 2))
            return (IrTypeField(IR_U64, 1), IrTypeField(IR_F64, 1))

        # c0 == 'SSE' and c1 == 'INTEGER'
        if sz == 12:
            return (IrTypeField(IR_F32, 2), IrTypeField(IR_U32, 1))
        if sz == 16 and align <= 4:
            return (IrTypeField(IR_F32, 2), IrTypeField(IR_U32, 2))
        if sz == 16:
            return (IrTypeField(IR_F64, 1), IrTypeField(IR_U64, 1))
        return (IrTypeField(IR_F32, 2), IrTypeField(IR_U8, sz - 8))

    def _classify_sysv_amd64(self, ty: CType, base_off: int, cls: list[str]) -> bool:
        """SysV AMD64 psABI 3.2.3 eightbyte classifier; returns False when any unaligned field forces MEMORY."""

        if isinstance(ty, (IntType, EnumType, PtrType)):
            nat_align = self._layout.align_of(ty)
            if (base_off % nat_align) != 0:
                return False
            sz = self._layout.size_of(ty)
            if sz > 0:
                for ci in range(base_off // 8, (base_off + sz - 1) // 8 + 1):
                    cls[ci] = 'INTEGER'
            return True

        if isinstance(ty, FloatType):
            if ty.kind is FloatKind.LONG_DOUBLE and self._layout.target.long_double_size != 8:
                raise LowerError(
                    f'long double ({self._layout.target.long_double_size}-byte ABI) is not supported '
                    f'on target {self._layout.target.name!r}',
                )
            nat_align = self._layout.align_of(ty)
            if (base_off % nat_align) != 0:
                return False
            ci = base_off // 8
            if cls[ci] == 'NO_CLASS':
                cls[ci] = 'SSE'
            return True

        if isinstance(ty, ArrayType):
            if ty.length is None or ty.length == 0:
                return True
            esz = self._layout.size_of(ty.elem)
            return all(self._classify_sysv_amd64(ty.elem, base_off + i * esz, cls) for i in range(ty.length))

        if isinstance(ty, RecordRefType):
            return self._classify_record_sysv_amd64(ty.record_id, base_off, cls)

        return False

    def _classify_record_sysv_amd64(self, record_id: int, base_off: int, cls: list[str]) -> bool:
        rlayout = self._layout.record_layout(record_id)
        for fl in rlayout.fields:
            if fl.bit_width is not None:
                if fl.bit_width == 0:
                    continue
                bit_start = (base_off + fl.offset) * 8 + (fl.bit_offset or 0)
                first_b = bit_start // 8
                last_b = (bit_start + fl.bit_width - 1) // 8
                for ci in range(first_b // 8, last_b // 8 + 1):
                    cls[ci] = 'INTEGER'
            else:
                if not self._classify_sysv_amd64(fl.ty, base_off + fl.offset, cls):
                    return False
        return True

    def _abi_fields_arm64(self, record_id: int, sz: int) -> tuple[IrTypeField, ...]:
        """Synthesize canonical AAPCS64 ABI-equivalent QBE fields (HFA detection + <=16B GPR composites)."""

        if sz <= 0 or sz > 32:
            return ()

        hfa = self._classify_record_arm64_hfa(record_id)
        if hfa is not None and hfa[0] is not None and 1 <= hfa[1] <= 4:
            base, count = hfa
            elem_sz = 4 if base is FloatKind.FLOAT else 8
            if count * elem_sz == sz:
                return (IrTypeField(IR_F32 if base is FloatKind.FLOAT else IR_F64, count),)

        if sz <= 16:
            return (IrTypeField(IR_U8, sz),)
        return ()

    def _classify_arm64_hfa(self, ty: CType) -> tuple[FloatKind | None, int] | None:
        """Return `(base_float_kind, elem_count)` if `ty` is an AAPCS64 HFA (or empty), else `None`."""

        if isinstance(ty, FloatType):
            if ty.kind is FloatKind.FLOAT:
                return (FloatKind.FLOAT, 1)
            if ty.kind is FloatKind.DOUBLE or self._layout.target.long_double_size == 8:
                return (FloatKind.DOUBLE, 1)
            return None

        if isinstance(ty, ArrayType):
            if ty.length is None or ty.length == 0:
                return (None, 0)
            sub = self._classify_arm64_hfa(ty.elem)
            if sub is None:
                return None
            return (sub[0], sub[1] * ty.length)

        if isinstance(ty, RecordRefType):
            return self._classify_record_arm64_hfa(ty.record_id)

        return None

    def _classify_record_arm64_hfa(self, record_id: int) -> tuple[FloatKind | None, int] | None:
        rdef = self._records.get(record_id)
        rlayout = self._layout.record_layout(record_id)
        if rlayout.size == 0:
            return (None, 0)

        base: FloatKind | None = None
        if rdef.is_union:
            max_sz = 0
            max_cnt = 0
            for fl in rlayout.fields:
                if fl.bit_width is not None:
                    if fl.bit_width == 0:
                        continue
                    return None
                if isinstance(fl.ty, ArrayType) and fl.ty.length is None:
                    continue
                fsize = self._layout.size_of(fl.ty)
                sub = self._classify_arm64_hfa(fl.ty)
                if sub is None:
                    return None
                if sub[0] is not None:
                    if base is None:
                        base = sub[0]
                    elif base is not sub[0]:
                        return None
                if fsize > max_sz:
                    max_sz = fsize
                    max_cnt = sub[1]
            if base is None or max_sz != rlayout.size:
                return None
            return (base, max_cnt)

        cursor = 0
        total_cnt = 0
        for fl in rlayout.fields:
            if fl.bit_width is not None:
                if fl.bit_width == 0:
                    continue
                return None
            if isinstance(fl.ty, ArrayType) and fl.ty.length is None:
                continue
            if fl.offset != cursor:
                return None
            fsize = self._layout.size_of(fl.ty)
            sub = self._classify_arm64_hfa(fl.ty)
            if sub is None:
                return None
            if sub[0] is not None:
                if base is None:
                    base = sub[0]
                elif base is not sub[0]:
                    return None
            total_cnt += sub[1]
            cursor += fsize
        if cursor != rlayout.size:
            return None
        return (base, total_cnt)
