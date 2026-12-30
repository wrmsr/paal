"""Immutable C11 type model for `x.c`."""
import enum
import typing as ta

from paal.utils import dataclasses as dc
from paal.utils.abstract import Abstract
from paal.utils.enum import Enum


##


class IntRank(enum.IntEnum):
    BOOL = 0
    CHAR = 1
    SHORT = 2
    INT = 3
    LONG = 4
    LONGLONG = 5


class FloatKind(Enum):
    FLOAT = 'float'
    DOUBLE = 'double'
    LONG_DOUBLE = 'long_double'


class CType(Abstract):
    """Base class for all canonical C types."""


@dc.dataclass(frozen=True, slots=True)
class VoidType(CType):
    pass


@dc.dataclass(frozen=True, slots=True)
class IntType(CType):
    rank: IntRank
    signed: bool
    is_atomic: bool = False
    is_volatile: bool = False

    @property
    def is_bool(self) -> bool:
        return self.rank is IntRank.BOOL


@dc.dataclass(frozen=True, slots=True)
class FloatType(CType):
    kind: FloatKind
    is_atomic: bool = False
    is_volatile: bool = False


@dc.dataclass(frozen=True, slots=True)
class PtrType(CType):
    pointee: CType
    is_const: bool = False
    is_atomic: bool = False
    is_volatile: bool = False


@dc.dataclass(frozen=True, slots=True)
class ArrayType(CType):
    elem: CType
    length: int | None = None


@dc.dataclass(frozen=True, slots=True)
class FuncParamType:
    name: str | None
    ty: CType


@dc.dataclass(frozen=True, slots=True)
class FuncType(CType):
    ret: CType
    params: tuple[FuncParamType, ...] = ()
    vararg: bool = False
    unprototyped: bool = False


@dc.dataclass(frozen=True, slots=True)
class FieldDecl:
    name: str | None
    ty: CType
    bit_width: int | None = None
    align_override: int | None = None
    is_packed: bool = False


@dc.dataclass(frozen=True, slots=True)
class RecordRefType(CType):
    """Reference to a struct or union definition stored in `RecordRegistry` (handles self-referential types cleanly)."""

    record_id: int
    tag: str | None
    is_union: bool


@dc.dataclass(frozen=True, slots=True)
class RecordDef:
    record_id: int
    tag: str | None
    is_union: bool
    fields: tuple[FieldDecl, ...] | None = None  # None while incomplete / forward-declared
    align_override: int | None = None
    is_packed: bool = False

    @property
    def is_complete(self) -> bool:
        return self.fields is not None


@dc.dataclass(frozen=True, slots=True)
class EnumType(CType):
    tag: str | None
    underlying: IntType


##
# Canonical primitive singletons.

C_VOID = VoidType()
C_BOOL = IntType(IntRank.BOOL, False)
C_SCHAR = IntType(IntRank.CHAR, True)
C_UCHAR = IntType(IntRank.CHAR, False)
C_SHORT = IntType(IntRank.SHORT, True)
C_USHORT = IntType(IntRank.SHORT, False)
C_INT = IntType(IntRank.INT, True)
C_UINT = IntType(IntRank.INT, False)
C_LONG = IntType(IntRank.LONG, True)
C_ULONG = IntType(IntRank.LONG, False)
C_LLONG = IntType(IntRank.LONGLONG, True)
C_ULLONG = IntType(IntRank.LONGLONG, False)
C_FLOAT = FloatType(FloatKind.FLOAT)
C_DOUBLE = FloatType(FloatKind.DOUBLE)
C_LDOUBLE = FloatType(FloatKind.LONG_DOUBLE)
C_VOID_PTR = PtrType(C_VOID)


##


class RecordRegistry:
    """Mutable registry mapping `record_id` -> `RecordDef` during translation-unit type resolution."""

    def __init__(self) -> None:
        super().__init__()

        self._defs: list[RecordDef] = []

    def declare(self, tag: str | None, *, is_union: bool) -> RecordRefType:
        rid = len(self._defs)
        self._defs.append(RecordDef(rid, tag, is_union, fields=None))
        return RecordRefType(rid, tag, is_union)

    def define(
            self,
            record_id: int,
            fields: ta.Sequence[FieldDecl],
            *,
            align_override: int | None = None,
            is_packed: bool = False,
    ) -> RecordDef:
        prev = self._defs[record_id]
        updated = RecordDef(
            record_id=prev.record_id,
            tag=prev.tag,
            is_union=prev.is_union,
            fields=tuple(fields),
            align_override=align_override,
            is_packed=is_packed,
        )
        self._defs[record_id] = updated
        return updated

    def get(self, record_id: int) -> RecordDef:
        return self._defs[record_id]

    def all_defs(self) -> ta.Sequence[RecordDef]:
        return tuple(self._defs)


##
# Type classification helpers.


def is_integer_type(ty: CType) -> bool:
    return isinstance(ty, (IntType, EnumType))


def as_int_type(ty: CType) -> IntType | None:
    if isinstance(ty, IntType):
        return ty
    if isinstance(ty, EnumType):
        return ty.underlying
    return None


def is_float_type(ty: CType) -> bool:
    return isinstance(ty, FloatType)


def is_arithmetic_type(ty: CType) -> bool:
    return is_integer_type(ty) or is_float_type(ty)


def is_scalar_type(ty: CType) -> bool:
    return is_arithmetic_type(ty) or isinstance(ty, PtrType)


def decay_type(ty: CType) -> CType:
    """C array-to-pointer and function-to-pointer decay."""

    if isinstance(ty, ArrayType):
        return PtrType(ty.elem)
    if isinstance(ty, FuncType):
        return PtrType(ty)
    return ty


def is_atomic_type(ty: CType) -> bool:
    if isinstance(ty, (IntType, FloatType, PtrType)):
        return ty.is_atomic
    return False


def is_volatile_type(ty: CType) -> bool:
    if isinstance(ty, (IntType, FloatType, PtrType)):
        return ty.is_volatile
    return False


def make_atomic(ty: CType) -> CType:
    if isinstance(ty, IntType):
        return IntType(ty.rank, ty.signed, is_atomic=True, is_volatile=ty.is_volatile)
    if isinstance(ty, FloatType):
        return FloatType(ty.kind, is_atomic=True, is_volatile=ty.is_volatile)
    if isinstance(ty, PtrType):
        return PtrType(ty.pointee, is_const=ty.is_const, is_atomic=True, is_volatile=ty.is_volatile)
    return ty


def make_volatile(ty: CType) -> CType:
    if isinstance(ty, IntType):
        return IntType(ty.rank, ty.signed, is_atomic=ty.is_atomic, is_volatile=True)
    if isinstance(ty, FloatType):
        return FloatType(ty.kind, is_atomic=ty.is_atomic, is_volatile=True)
    if isinstance(ty, PtrType):
        return PtrType(ty.pointee, is_const=ty.is_const, is_atomic=ty.is_atomic, is_volatile=True)
    return ty


def strip_atomic(ty: CType) -> CType:
    if isinstance(ty, IntType) and (ty.is_atomic or ty.is_volatile):
        return IntType(ty.rank, ty.signed, is_atomic=False, is_volatile=False)
    if isinstance(ty, FloatType) and (ty.is_atomic or ty.is_volatile):
        return FloatType(ty.kind, is_atomic=False, is_volatile=False)
    if isinstance(ty, PtrType) and (ty.is_atomic or ty.is_volatile):
        return PtrType(ty.pointee, is_const=ty.is_const, is_atomic=False, is_volatile=False)
    return ty
