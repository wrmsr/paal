# ruff: noqa: SLF001
import abc
import typing as ta

from .. import dataclasses as dc
from ..abstract import Abstract
from .errors import ReflectionTypeError
from .errors import ReflectionValueError
from .symbols import ArgKind
from .symbols import TypeAlias
from .symbols import TypeInfo
from .symbols import VarianceKind
lazy from . import keys as _keys
lazy from . import mro as _mro
lazy from . import strconv as _strconv
lazy from . import typeops as _typeops


if ta.TYPE_CHECKING:
    from .keys import StandardTypeKeyPolicy
    from .keys import TypeKey
    from .keys import TypeKeyPolicy
    from .mro import Mro
    from .visitors import TypeVisitor


T = ta.TypeVar('T')

type LiteralValue = bool | int | float | str | bytes | None

_LITERAL_VALUE_TYPES: ta.Final[tuple[type, ...]] = (
    bool,
    int,
    float,
    str,
    bytes,
    type(None),
)

_UNSET_KEY: ta.Final = object()


##


def is_literal_value(value: object) -> bool:
    return value is None or type(value) in _LITERAL_VALUE_TYPES


##


@ta.final
@dc.dataclass(frozen=True, slots=True)
@dc.class_options(no_gc=True, unboxed='auto')
class TypeVarId:
    raw_id: int
    namespace: str = ''

    def __repr__(self) -> str:
        if self.namespace:
            return f'{self.namespace}:{self.raw_id}'
        return str(self.raw_id)


##


@dc.dataclass(frozen=True, init=False, eq=False, repr=False, match_args=False, slots=True)
class Type(Abstract):
    """Nominal reflection type hierarchy."""

    _type_key: ta.Any = dc.field(default=_UNSET_KEY, init=False, repr=False, compare=False)
    _type_key_cache: dict[StandardTypeKeyPolicy, TypeKey | None] | None = dc.field(
        default=None,
        init=False,
        repr=False,
        compare=False,
    )

    def __str__(self) -> str:
        return _strconv.type_str(self)

    def __repr__(self) -> str:
        return _strconv.type_str(self)

    @abc.abstractmethod
    def accept(self, visitor: TypeVisitor[T]) -> T:
        raise NotImplementedError

    #

    @property
    def runtime_object(self) -> object | None:
        return None

    def runtime_object_or_raise(self) -> object:
        if (rto := self.runtime_object) is None:
            raise ReflectionTypeError(f'No runtime object available for {self!r}')
        return rto

    @property
    def runtime_type(self) -> type | None:
        if not isinstance(rto := self.runtime_object, type):
            return None
        return rto

    def runtime_type_or_raise(self) -> type:
        if (rto := self.runtime_type) is None:
            raise ReflectionTypeError(f'No runtime type available for {self!r}')
        return rto

    #

    def type_key_or_none(
            self,
            policy: TypeKeyPolicy | StandardTypeKeyPolicy | None = None,
    ) -> TypeKey | None:
        if policy is None or policy == 'default':
            cached = self._type_key
            if cached is not _UNSET_KEY:
                return cached
            tk = _keys.type_key_or_none(self)
            object.__setattr__(self, '_type_key', tk)
            return tk

        if isinstance(policy, str):
            cache = self._type_key_cache
            if cache is not None:
                try:
                    return cache[policy]
                except KeyError:
                    pass
            tk = _keys.type_key_or_none(self, policy)
            if cache is None:
                cache = {policy: tk}
                object.__setattr__(self, '_type_key_cache', cache)
            else:
                cache[policy] = tk
            return tk

        return _keys.type_key_or_none(self, policy)

    def type_key(
            self,
            policy: TypeKeyPolicy | StandardTypeKeyPolicy | None = None,
    ) -> TypeKey:
        key = self.type_key_or_none(policy)
        if key is None:
            raise _keys.make_type_key_not_implemented_exception(self, policy)
        return key


@ta.final
@dc.dataclass(frozen=True, eq=False, repr=False, slots=True)
class TypeAliasType(Type):
    alias: TypeAlias | None
    args: tuple[Type, ...] = ()

    @property
    def is_recursive(self) -> bool:
        if self.alias is None:
            return False

        if self.alias._is_recursive is None:
            self.alias._is_recursive = _typeops.is_recursive_alias(self.alias)

        return self.alias._is_recursive

    @property
    def runtime_object(self) -> object | None:
        if (alias := self.alias) is None:
            return None
        return alias._runtime_object

    def accept(self, visitor: TypeVisitor[T]) -> T:
        return visitor.visit_type_alias_type(self)


@ta.final
@dc.dataclass(frozen=True, eq=False, repr=False, slots=True)
class AnnotatedType(Type):
    item: Type
    metadata: tuple[object, ...]

    def __post_init__(self) -> None:
        if not self.metadata:
            raise ReflectionValueError('AnnotatedType metadata must be non-empty')

    def accept(self, visitor: TypeVisitor[T]) -> T:
        return visitor.visit_annotated_type(self)


##


@dc.dataclass(frozen=True, init=False, eq=False, repr=False, match_args=False, slots=True)
class ProperType(Type, Abstract):
    pass


@dc.dataclass(frozen=True, init=False, eq=False, repr=False, match_args=False, slots=True)
class TypeVarLikeType(ProperType, Abstract):
    name: str
    fullname: str
    id: TypeVarId
    upper_bound: Type
    default: Type

    _: dc.KW_ONLY

    runtime_object: object | None = None


@ta.final
@dc.dataclass(frozen=True, eq=False, repr=False, slots=True)
class TypeVarType(TypeVarLikeType):
    values: tuple[Type, ...] = ()
    variance: VarianceKind = VarianceKind.IN

    def accept(self, visitor: TypeVisitor[T]) -> T:
        return visitor.visit_type_var(self)


@ta.final
@dc.dataclass(frozen=True, eq=False, repr=False, slots=True)
class ParamSpecType(TypeVarLikeType):
    def accept(self, visitor: TypeVisitor[T]) -> T:
        return visitor.visit_param_spec(self)


@ta.final
@dc.dataclass(frozen=True, eq=False, repr=False, slots=True)
class TypeVarTupleType(TypeVarLikeType):
    tuple_fallback: Type

    def accept(self, visitor: TypeVisitor[T]) -> T:
        return visitor.visit_type_var_tuple(self)


##


@ta.final
@dc.dataclass(frozen=True, eq=False, repr=False, slots=True)
class UnboundType(ProperType):
    name: str
    args: tuple[Type, ...] = ()

    _: dc.KW_ONLY

    runtime_object: object | None = None

    def accept(self, visitor: TypeVisitor[T]) -> T:
        return visitor.visit_unbound_type(self)


@ta.final
@dc.dataclass(frozen=True, eq=False, repr=False, slots=True)
class UnpackType(ProperType):
    type: Type

    def accept(self, visitor: TypeVisitor[T]) -> T:
        return visitor.visit_unpack_type(self)


##


@ta.final
@dc.dataclass(frozen=True, eq=False, repr=False, slots=True)
class AnyType(ProperType):
    @property
    def runtime_object(self) -> object | None:
        return ta.Any

    def accept(self, visitor: TypeVisitor[T]) -> T:
        return visitor.visit_any(self)


_ANY_TYPE: ta.Final = AnyType()


def any_type() -> AnyType:
    return _ANY_TYPE


@ta.final
@dc.dataclass(frozen=True, eq=False, repr=False, slots=True)
class UninhabitedType(ProperType):
    def accept(self, visitor: TypeVisitor[T]) -> T:
        return visitor.visit_uninhabited_type(self)


_UNINHABITED_TYPE: ta.Final = UninhabitedType()


def uninhabited_type() -> UninhabitedType:
    return _UNINHABITED_TYPE


@ta.final
@dc.dataclass(frozen=True, eq=False, repr=False, slots=True)
class NoneType(ProperType):
    @property
    def runtime_object(self) -> object | None:
        return type(None)

    def accept(self, visitor: TypeVisitor[T]) -> T:
        return visitor.visit_none_type(self)


_NONE_TYPE: ta.Final = NoneType()


def none_type() -> NoneType:
    return _NONE_TYPE


##


@ta.final
@dc.dataclass(frozen=True, eq=False, repr=False, slots=True)
class Instance(ProperType):
    type: TypeInfo
    args: tuple[Type, ...] = ()

    _mro: Mro | None = dc.field(default=None, init=False, repr=False, compare=False)

    @property
    def runtime_object(self) -> object | None:
        return self.type._runtime_object

    @property
    def mro(self) -> Mro:
        if (cached := self._mro) is not None:
            return cached
        res = _mro.get_mro(self)
        object.__setattr__(self, '_mro', res)
        return res

    def accept(self, visitor: TypeVisitor[T]) -> T:
        return visitor.visit_instance(self)


@ta.final
@dc.dataclass(frozen=True, eq=False, repr=False, slots=True)
class CallableType(ProperType):
    arg_types: tuple[Type, ...]
    arg_kinds: tuple[ArgKind, ...]
    arg_names: tuple[str | None, ...]
    ret_type: Type
    fallback: Instance

    _: dc.KW_ONLY

    variables: tuple[TypeVarLikeType, ...] = ()
    is_ellipsis_args: bool = False

    def __post_init__(self) -> None:
        if not (len(self.arg_types) == len(self.arg_kinds) == len(self.arg_names)):
            raise ReflectionValueError('CallableType arg_types, arg_kinds, and arg_names must have the same length')

    def accept(self, visitor: TypeVisitor[T]) -> T:
        return visitor.visit_callable_type(self)


@ta.final
@dc.dataclass(frozen=True, eq=False, repr=False, slots=True)
class TupleType(ProperType):
    items: tuple[Type, ...]
    partial_fallback: Instance

    def accept(self, visitor: TypeVisitor[T]) -> T:
        return visitor.visit_tuple_type(self)


@ta.final
@dc.dataclass(frozen=True, eq=False, repr=False, slots=True)
class LiteralType(ProperType):
    value: LiteralValue
    fallback: Instance

    def accept(self, visitor: TypeVisitor[T]) -> T:
        return visitor.visit_literal_type(self)


@ta.final
@dc.dataclass(frozen=True, eq=False, repr=False, slots=True)
class UnionType(ProperType):
    items: tuple[Type, ...]

    def __post_init__(self) -> None:
        if not self.items:
            raise ReflectionValueError('UnionType requires at least one item')

    @property
    def is_optional(self) -> bool:
        return any(isinstance(item, NoneType) for item in self.items)

    def strip_optional(self) -> Type:
        if not self.is_optional:
            return self
        rest = [item for item in self.items if not isinstance(item, NoneType)]
        if len(rest) == 1:
            return rest[0]
        return _typeops.make_union(rest)

    def accept(self, visitor: TypeVisitor[T]) -> T:
        return visitor.visit_union_type(self)


@ta.final
@dc.dataclass(frozen=True, eq=False, repr=False, slots=True)
class TypeType(ProperType):
    item: Type

    def accept(self, visitor: TypeVisitor[T]) -> T:
        return visitor.visit_type_type(self)
