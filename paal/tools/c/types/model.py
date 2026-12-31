"""Immutable C11 type model for `paal.tools.c`."""
import enum
import typing as ta

from ....utils import dataclasses as dc
from ....utils.abstract import Abstract
from ....utils.enum import Enum


##


class IntRank(enum.IntEnum):
    BOOL = 0
    CHAR = 1
    SHORT = 2
    INT = 3
    LONG = 4
    LONGLONG = 5
    INT128 = 6


class FloatKind(Enum):
    FLOAT = 'float'
    DOUBLE = 'double'
    LONG_DOUBLE = 'long_double'


class CType(Abstract):
    """Base class for all canonical C types."""


@dc.dataclass(frozen=True, slots=True)
class VoidType(CType):
    is_const: bool = False
    is_volatile: bool = False


@dc.dataclass(frozen=True, slots=True)
class IntType(CType):
    rank: IntRank
    signed: bool
    is_const: bool = False
    is_atomic: bool = False
    is_volatile: bool = False
    is_plain_char: bool = False

    @property
    def is_bool(self) -> bool:
        return self.rank is IntRank.BOOL


@dc.dataclass(frozen=True, slots=True)
class FloatType(CType):
    kind: FloatKind
    is_const: bool = False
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
    is_const: bool = False
    is_atomic: bool = False
    is_volatile: bool = False


@dc.dataclass(frozen=True, slots=True)
class RecordDef:
    record_id: int
    tag: str | None
    is_union: bool
    fields: tuple[FieldDecl, ...] | None = None  # None while incomplete / forward-declared
    align_override: int | None = None
    is_packed: bool = False
    pack_align: int | None = None

    @property
    def is_complete(self) -> bool:
        return self.fields is not None


@dc.dataclass(frozen=True, slots=True)
class EnumType(CType):
    tag: str | None
    underlying: IntType
    is_const: bool = False
    is_atomic: bool = False
    is_volatile: bool = False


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
C_I128 = IntType(IntRank.INT128, True)
C_U128 = IntType(IntRank.INT128, False)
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
            pack_align: int | None = None,
    ) -> RecordDef:
        prev = self._defs[record_id]
        updated = RecordDef(
            record_id=prev.record_id,
            tag=prev.tag,
            is_union=prev.is_union,
            fields=tuple(fields),
            align_override=align_override,
            is_packed=is_packed,
            pack_align=pack_align,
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


def is_const_type(ty: CType) -> bool:
    if isinstance(ty, (VoidType, IntType, FloatType, PtrType, RecordRefType, EnumType)):
        return ty.is_const
    return False


def is_atomic_type(ty: CType) -> bool:
    if isinstance(ty, (IntType, FloatType, PtrType, RecordRefType, EnumType)):
        return ty.is_atomic
    return False


def is_volatile_type(ty: CType) -> bool:
    if isinstance(ty, (VoidType, IntType, FloatType, PtrType, RecordRefType, EnumType)):
        return ty.is_volatile
    return False


def make_const(ty: CType) -> CType:
    if isinstance(ty, (VoidType, IntType, FloatType, PtrType, RecordRefType, EnumType)):
        return dc.replace(ty, is_const=True)
    if isinstance(ty, ArrayType):
        return ArrayType(make_const(ty.elem), ty.length)
    return ty


def make_atomic(ty: CType) -> CType:
    if isinstance(ty, (IntType, FloatType, PtrType, RecordRefType, EnumType)):
        return dc.replace(ty, is_atomic=True)
    return ty


def make_volatile(ty: CType) -> CType:
    if isinstance(ty, (VoidType, IntType, FloatType, PtrType, RecordRefType, EnumType)):
        return dc.replace(ty, is_volatile=True)
    if isinstance(ty, ArrayType):
        return ArrayType(make_volatile(ty.elem), ty.length)
    return ty


def strip_atomic(ty: CType) -> CType:
    if isinstance(ty, VoidType) and ty.is_volatile:
        return dc.replace(ty, is_volatile=False)
    if isinstance(ty, (IntType, FloatType, PtrType, RecordRefType, EnumType)) and (ty.is_atomic or ty.is_volatile):
        return dc.replace(ty, is_atomic=False, is_volatile=False)
    return ty


def strip_quals(ty: CType) -> CType:
    """Strip top-level `const`, `volatile`, and `_Atomic` qualifiers (C11 lvalue conversion / C23 `typeof_unqual`)."""

    if isinstance(ty, VoidType) and (ty.is_const or ty.is_volatile):
        return VoidType()
    if (
        isinstance(ty, (IntType, FloatType, PtrType, RecordRefType, EnumType))
        and (ty.is_const or ty.is_atomic or ty.is_volatile)
    ):
        return dc.replace(ty, is_const=False, is_atomic=False, is_volatile=False)
    return ty


def types_compatible(
        a: CType,
        b: CType,
        *,
        enum_compat_with_underlying: bool = True,
) -> bool:
    """C11 6.2.7 type compatibility check (for `_Generic` and `__builtin_types_compatible_p`)."""

    if (
        is_const_type(a) != is_const_type(b) or
        is_volatile_type(a) != is_volatile_type(b) or
        is_atomic_type(a) != is_atomic_type(b)
    ):
        return False

    ua = strip_quals(a)
    ub = strip_quals(b)

    if isinstance(ua, VoidType) and isinstance(ub, VoidType):
        return True

    if isinstance(ua, IntType) and isinstance(ub, IntType):
        return ua.rank is ub.rank and ua.signed == ub.signed and ua.is_plain_char == ub.is_plain_char

    if isinstance(ua, EnumType) and isinstance(ub, EnumType):
        return ua.tag == ub.tag and ua.underlying == ub.underlying

    if enum_compat_with_underlying:
        if isinstance(ua, EnumType) and isinstance(ub, IntType):
            return types_compatible(ua.underlying, ub, enum_compat_with_underlying=False)

        if isinstance(ua, IntType) and isinstance(ub, EnumType):
            return types_compatible(ua, ub.underlying, enum_compat_with_underlying=False)

    if isinstance(ua, FloatType) and isinstance(ub, FloatType):
        return ua.kind is ub.kind

    if isinstance(ua, PtrType) and isinstance(ub, PtrType):
        return types_compatible(ua.pointee, ub.pointee, enum_compat_with_underlying=enum_compat_with_underlying)

    if isinstance(ua, ArrayType) and isinstance(ub, ArrayType):
        if not types_compatible(ua.elem, ub.elem, enum_compat_with_underlying=enum_compat_with_underlying):
            return False

        return ua.length is None or ub.length is None or ua.length == ub.length

    if isinstance(ua, RecordRefType) and isinstance(ub, RecordRefType):
        return ua.record_id == ub.record_id

    if isinstance(ua, FuncType) and isinstance(ub, FuncType):
        if not types_compatible(ua.ret, ub.ret, enum_compat_with_underlying=enum_compat_with_underlying):
            return False

        if ua.unprototyped or ub.unprototyped:
            return True

        if ua.vararg != ub.vararg or len(ua.params) != len(ub.params):
            return False

        return all(
            types_compatible(
                strip_quals(pa.ty),
                strip_quals(pb.ty),
                enum_compat_with_underlying=enum_compat_with_underlying,
            )
            for pa, pb in zip(ua.params, ub.params)
        )

    return False
