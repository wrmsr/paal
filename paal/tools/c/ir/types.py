"""Typed scalar and aggregate representations for `paal.tools.c`'s mid-level C-IR."""
from ....utils import dataclasses as dc
from ....utils.abstract import Abstract
from ....utils.enum import Enum


##


class ScalarKind(Enum):
    VOID = 'void'
    I8 = 'i8'
    U8 = 'u8'
    I16 = 'i16'
    U16 = 'u16'
    I32 = 'i32'
    U32 = 'u32'
    I64 = 'i64'
    U64 = 'u64'
    F32 = 'f32'
    F64 = 'f64'
    PTR = 'ptr'


class IrType(Abstract):
    @property
    def is_scalar(self) -> bool:
        return isinstance(self, ScalarType)

    @property
    def is_agg(self) -> bool:
        return isinstance(self, AggType)

    def format(self) -> str:
        raise NotImplementedError


@dc.dataclass(frozen=True, slots=True)
class ScalarType(IrType):
    kind: ScalarKind

    @property
    def is_void(self) -> bool:
        return self.kind is ScalarKind.VOID

    @property
    def is_int(self) -> bool:
        return self.kind in (
            ScalarKind.I8,
            ScalarKind.U8,
            ScalarKind.I16,
            ScalarKind.U16,
            ScalarKind.I32,
            ScalarKind.U32,
            ScalarKind.I64,
            ScalarKind.U64,
        )

    @property
    def is_signed(self) -> bool:
        return self.kind in (ScalarKind.I8, ScalarKind.I16, ScalarKind.I32, ScalarKind.I64)

    @property
    def is_float(self) -> bool:
        return self.kind in (ScalarKind.F32, ScalarKind.F64)

    @property
    def is_ptr(self) -> bool:
        return self.kind is ScalarKind.PTR

    @property
    def byte_size(self) -> int:
        k = self.kind
        if k is ScalarKind.VOID:
            return 0
        if k in (ScalarKind.I8, ScalarKind.U8):
            return 1
        if k in (ScalarKind.I16, ScalarKind.U16):
            return 2
        if k in (ScalarKind.I32, ScalarKind.U32, ScalarKind.F32):
            return 4
        return 8

    @property
    def bit_width(self) -> int:
        return self.byte_size * 8

    def format(self) -> str:
        return self.kind.value


@dc.dataclass(frozen=True, slots=True)
class AggType(IrType):
    """Named aggregate type corresponding to a C struct/union layout."""

    name: str
    size: int
    align: int

    def format(self) -> str:
        return f'%{self.name}'


##


IR_VOID = ScalarType(ScalarKind.VOID)
IR_I8 = ScalarType(ScalarKind.I8)
IR_U8 = ScalarType(ScalarKind.U8)
IR_I16 = ScalarType(ScalarKind.I16)
IR_U16 = ScalarType(ScalarKind.U16)
IR_I32 = ScalarType(ScalarKind.I32)
IR_U32 = ScalarType(ScalarKind.U32)
IR_I64 = ScalarType(ScalarKind.I64)
IR_U64 = ScalarType(ScalarKind.U64)
IR_F32 = ScalarType(ScalarKind.F32)
IR_F64 = ScalarType(ScalarKind.F64)
IR_PTR = ScalarType(ScalarKind.PTR)
