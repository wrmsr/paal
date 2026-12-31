"""Conversion from C11 `CType`s to mid-level C-IR `IrType`s and `IrTypeDef` records."""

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

        rdef = self._records.get(record_id)
        rlayout = self._layout.record_layout(record_id)
        safe_tag = rdef.tag or 'anon'
        name = f'T_{safe_tag}_{record_id}'

        if rdef.is_union:
            # Emit real QBE union variants for register-eligible (<= 32B, non-packed) unions so SysV amd64 & AAPCS64
            # classify by-value union parameters/returns (like CPython's `_PyStackRef`) into registers identically to
            # GCC/Clang instead of falling back to QBE opaque ("dark") memory-only passing.
            variants: list[tuple[IrTypeField, ...]] = []
            if (
                not rdef.is_packed and
                0 < rlayout.size <= 32 and
                rlayout.fields and
                all(self._layout.align_of(fl.ty) <= rlayout.align for fl in rlayout.fields)
            ):
                for fl in rlayout.fields:
                    vfields: list[IrTypeField] = []
                    if fl.bit_width is not None:
                        fsz = self._layout.size_of(fl.ty)
                        if fsz > 0:
                            vfields.append(IrTypeField(IR_U8, fsz))
                    else:
                        self._append_type_fields(vfields, fl.ty)
                    if vfields:
                        variants.append(tuple(vfields))

            td = IrTypeDef(
                name=name,
                align=rlayout.align,
                size=rlayout.size,
                fields=(IrTypeField(IR_U8, rlayout.size),) if rlayout.size > 0 else (),
                variants=tuple(variants),
                is_union=True,
            )
            self._typedefs[record_id] = td
            self._typedef_order.append(record_id)
            return td

        # Emit field list matching exact offsets (inserting padding bytes where needed so QBE ABI matches C).
        fields: list[IrTypeField] = []
        cursor = 0

        for fl in rlayout.fields:
            if fl.bit_width is not None:
                # Flatten bitfields conservatively into raw bytes so offsets always match.
                fields = [IrTypeField(IR_U8, rlayout.size)] if rlayout.size > 0 else []
                cursor = rlayout.size
                break

            if fl.offset > cursor:
                fields.append(IrTypeField(IR_U8, fl.offset - cursor))
                cursor = fl.offset

            elif fl.offset < cursor:
                continue

            fsize = self._layout.size_of(fl.ty)
            nat_align = self._layout.align_of(fl.ty)
            if nat_align > rlayout.align or (fl.offset % nat_align) != 0:
                # Packed / `#pragma pack(N)` field under-aligned relative to its natural alignment: emit raw bytes so
                # QBE's aggregate layout never inflates field offset or overall struct alignment/size.
                if fsize > 0:
                    fields.append(IrTypeField(IR_U8, fsize))
            else:
                self._append_type_fields(fields, fl.ty)
            cursor += fsize

        if cursor < rlayout.size:
            fields.append(IrTypeField(IR_U8, rlayout.size - cursor))

        td = IrTypeDef(
            name=name,
            align=rlayout.align,
            size=rlayout.size,
            fields=tuple(fields),
            is_union=False,
        )
        self._typedefs[record_id] = td
        self._typedef_order.append(record_id)
        return td

    def _append_type_fields(self, out: list[IrTypeField], ty: CType) -> None:
        if isinstance(ty, ArrayType):
            if ty.length is None or ty.length == 0:
                return

            if isinstance(ty.elem, ArrayType):
                total = self._layout.size_of(ty)
                elem: CType = ty.elem
                while isinstance(elem, ArrayType):
                    elem = elem.elem
                elem_sz = self._layout.size_of(elem)
                count = total // elem_sz if elem_sz > 0 else 0
                if count > 0:
                    out.append(IrTypeField(self.to_ir_type(elem), count))
                return

            out.append(IrTypeField(self.to_ir_type(ty.elem), ty.length))
            return

        out.append(IrTypeField(self.to_ir_type(ty), 1))
