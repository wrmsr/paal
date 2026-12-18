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
    from .keys import TypeKey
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


@dc.dataclass(frozen=True, slots=True)
class TypeVarId:
    raw_id: int
    namespace: str = ''

    def __repr__(self) -> str:
        if self.namespace:
            return f'{self.namespace}:{self.raw_id}'
        return str(self.raw_id)


##


class Type(Abstract):
    """Nominal reflection type hierarchy."""

    __slots__ = (
        '_type_key',
    )

    def __init__(self) -> None:
        super().__init__()

        self._type_key: ta.Any = _UNSET_KEY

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

    def type_key_or_none(self) -> TypeKey | None:
        cached = self._type_key
        if cached is not _UNSET_KEY:
            return cached
        tk = _keys.type_key_or_none(self)
        self._type_key = tk
        return tk

    def type_key(self) -> TypeKey:
        key = self.type_key_or_none()
        if key is None:
            raise ReflectionTypeError(f'Type key is not available for type: {self!r}')
        return key


@ta.final
class TypeAliasType(Type):
    __slots__ = (
        '_alias',
        '_args',
    )

    __match_args__: ta.Final = (
        'alias',
        'args',
    )

    def __init__(
            self,
            alias: TypeAlias | None,
            args: ta.Sequence[Type],
    ) -> None:
        super().__init__()

        self._alias = alias
        self._args = tuple(args)

    @property
    def alias(self) -> TypeAlias | None:
        return self._alias

    @property
    def args(self) -> tuple[Type, ...]:
        return self._args

    @property
    def is_recursive(self) -> bool:
        if self._alias is None:
            return False

        if self._alias._is_recursive is None:
            self._alias._is_recursive = _typeops.is_recursive_alias(self._alias)

        return self._alias._is_recursive

    @property
    def runtime_object(self) -> object | None:
        if (alias := self._alias) is None:
            return None
        return alias._runtime_object

    def accept(self, visitor: TypeVisitor[T]) -> T:
        return visitor.visit_type_alias_type(self)


@ta.final
class AnnotatedType(Type):
    __slots__ = (
        '_item',
        '_metadata',
    )

    __match_args__: ta.Final = (
        'item',
        'metadata',
    )

    def __init__(
            self,
            item: Type,
            metadata: tuple[object, ...],
    ) -> None:
        super().__init__()

        if not metadata:
            raise ReflectionValueError('AnnotatedType metadata must be non-empty')

        self._item = item
        self._metadata = metadata

    @property
    def item(self) -> Type:
        return self._item

    @property
    def metadata(self) -> tuple[object, ...]:
        return self._metadata

    def accept(self, visitor: TypeVisitor[T]) -> T:
        return visitor.visit_annotated_type(self)


##


class ProperType(Type, Abstract):
    __slots__ = ()


class TypeVarLikeType(ProperType, Abstract):
    __slots__ = (
        '_name',
        '_fullname',
        '_id',
        '_upper_bound',
        '_default',
        '_runtime_object',
    )

    def __init__(
            self,
            name: str,
            fullname: str,
            id: TypeVarId,  # noqa: A002
            upper_bound: Type,
            default: Type,
            *,
            runtime_object: object | None = None,
    ) -> None:
        super().__init__()

        self._name = name
        self._fullname = fullname
        self._id = id
        self._upper_bound = upper_bound
        self._default = default
        self._runtime_object = runtime_object

    @property
    def name(self) -> str:
        return self._name

    @property
    def fullname(self) -> str:
        return self._fullname

    @property
    def id(self) -> TypeVarId:
        return self._id

    @property
    def upper_bound(self) -> Type:
        return self._upper_bound

    @property
    def default(self) -> Type:
        return self._default

    @property
    def runtime_object(self) -> object | None:
        return self._runtime_object


@ta.final
class TypeVarType(TypeVarLikeType):
    __slots__ = (
        '_values',
        '_variance',
    )

    def __init__(
            self,
            name: str,
            fullname: str,
            id: TypeVarId,  # noqa: A002
            values: ta.Sequence[Type],
            upper_bound: Type,
            default: Type,
            variance: VarianceKind = VarianceKind.IN,
            *,
            runtime_object: object | None = None,
    ) -> None:
        super().__init__(
            name,
            fullname,
            id,
            upper_bound,
            default,
            runtime_object=runtime_object,
        )

        self._values = tuple(values)
        self._variance = variance

    @property
    def values(self) -> tuple[Type, ...]:
        return self._values

    @property
    def variance(self) -> VarianceKind:
        return self._variance

    def accept(self, visitor: TypeVisitor[T]) -> T:
        return visitor.visit_type_var(self)


@ta.final
class ParamSpecType(TypeVarLikeType):
    __slots__ = ()

    def accept(self, visitor: TypeVisitor[T]) -> T:
        return visitor.visit_param_spec(self)


@ta.final
class TypeVarTupleType(TypeVarLikeType):
    __slots__ = (
        '_tuple_fallback',
    )

    def __init__(
            self,
            name: str,
            fullname: str,
            id: TypeVarId,  # noqa: A002
            upper_bound: Type,
            default: Type,
            tuple_fallback: Type,
            *,
            runtime_object: object | None = None,
    ) -> None:
        super().__init__(
            name,
            fullname,
            id,
            upper_bound,
            default,
            runtime_object=runtime_object,
        )

        self._tuple_fallback = tuple_fallback

    @property
    def tuple_fallback(self) -> Type:
        return self._tuple_fallback

    def accept(self, visitor: TypeVisitor[T]) -> T:
        return visitor.visit_type_var_tuple(self)


##


@ta.final
class UnboundType(ProperType):
    __slots__ = (
        '_name',
        '_args',
        '_runtime_object',
    )

    __match_args__: ta.Final = (
        'name',
        'args',
    )

    def __init__(
            self,
            name: str,
            args: ta.Sequence[Type] | None = None,
            *,
            runtime_object: object | None = None,
    ) -> None:
        super().__init__()

        self._name = name
        self._args = () if args is None else tuple(args)
        self._runtime_object = runtime_object

    @property
    def name(self) -> str:
        return self._name

    @property
    def args(self) -> tuple[Type, ...]:
        return self._args

    @property
    def runtime_object(self) -> object | None:
        return self._runtime_object

    def accept(self, visitor: TypeVisitor[T]) -> T:
        return visitor.visit_unbound_type(self)


@ta.final
class UnpackType(ProperType):
    __slots__ = (
        '_type',
    )

    __match_args__: ta.Final = (
        'type',
    )

    def __init__(self, typ: Type) -> None:
        super().__init__()

        self._type = typ

    @property
    def type(self) -> Type:
        return self._type

    def accept(self, visitor: TypeVisitor[T]) -> T:
        return visitor.visit_unpack_type(self)


##


@ta.final
class AnyType(ProperType):
    __slots__ = ()

    @property
    def runtime_object(self) -> object | None:
        return ta.Any

    def accept(self, visitor: TypeVisitor[T]) -> T:
        return visitor.visit_any(self)


_ANY_TYPE: ta.Final = AnyType()


def any_type() -> AnyType:
    return _ANY_TYPE


@ta.final
class UninhabitedType(ProperType):
    __slots__ = ()

    def accept(self, visitor: TypeVisitor[T]) -> T:
        return visitor.visit_uninhabited_type(self)


_UNINHABITED_TYPE: ta.Final = UninhabitedType()


def uninhabited_type() -> UninhabitedType:
    return _UNINHABITED_TYPE


@ta.final
class NoneType(ProperType):
    __slots__ = ()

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
class Instance(ProperType):
    __slots__ = (
        '_type',
        '_args',
        '_mro',
    )

    __match_args__: ta.Final = (
        'type',
        'args',
    )

    def __init__(
            self,
            typ: TypeInfo,
            args: ta.Sequence[Type] = (),
    ) -> None:
        super().__init__()

        self._type = typ
        self._args = tuple(args)
        self._mro: Mro | None = None

    @property
    def type(self) -> TypeInfo:
        return self._type

    @property
    def args(self) -> tuple[Type, ...]:
        return self._args

    @property
    def runtime_object(self) -> object | None:
        return self._type._runtime_object

    @property
    def mro(self) -> Mro:
        if (cached := self._mro) is not None:
            return cached
        res = _mro.get_mro(self)
        self._mro = res
        return res

    def accept(self, visitor: TypeVisitor[T]) -> T:
        return visitor.visit_instance(self)


@ta.final
class CallableType(ProperType):
    __slots__ = (
        '_arg_types',
        '_arg_kinds',
        '_arg_names',
        '_ret_type',
        '_fallback',
        '_variables',
        '_is_ellipsis_args',
    )

    __match_args__: ta.Final = (
        'arg_types',
        'ret_type',
    )

    def __init__(
            self,
            arg_types: ta.Sequence[Type],
            arg_kinds: ta.Sequence[ArgKind],
            arg_names: ta.Sequence[str | None],
            ret_type: Type,
            fallback: Instance,
            *,
            variables: ta.Sequence[TypeVarLikeType] = (),
            is_ellipsis_args: bool = False,
    ) -> None:
        super().__init__()

        if not (len(arg_types) == len(arg_kinds) == len(arg_names)):
            raise ReflectionValueError('CallableType arg_types, arg_kinds, and arg_names must have the same length')

        self._arg_types = tuple(arg_types)
        self._arg_kinds = tuple(arg_kinds)
        self._arg_names = tuple(arg_names)
        self._ret_type = ret_type
        self._fallback = fallback
        self._variables = tuple(variables)
        self._is_ellipsis_args = is_ellipsis_args

    @property
    def arg_types(self) -> tuple[Type, ...]:
        return self._arg_types

    @property
    def arg_kinds(self) -> tuple[ArgKind, ...]:
        return self._arg_kinds

    @property
    def arg_names(self) -> tuple[str | None, ...]:
        return self._arg_names

    @property
    def ret_type(self) -> Type:
        return self._ret_type

    @property
    def fallback(self) -> Instance:
        return self._fallback

    @property
    def variables(self) -> tuple[TypeVarLikeType, ...]:
        return self._variables

    @property
    def is_ellipsis_args(self) -> bool:
        return self._is_ellipsis_args

    def accept(self, visitor: TypeVisitor[T]) -> T:
        return visitor.visit_callable_type(self)


@ta.final
class TupleType(ProperType):
    __slots__ = (
        '_items',
        '_partial_fallback',
    )

    __match_args__: ta.Final = (
        'items',
    )

    def __init__(
            self,
            items: ta.Sequence[Type],
            partial_fallback: Instance,
    ) -> None:
        super().__init__()

        self._items = tuple(items)
        self._partial_fallback = partial_fallback

    @property
    def items(self) -> tuple[Type, ...]:
        return self._items

    @property
    def partial_fallback(self) -> Instance:
        return self._partial_fallback

    def accept(self, visitor: TypeVisitor[T]) -> T:
        return visitor.visit_tuple_type(self)


@ta.final
class LiteralType(ProperType):
    __slots__ = (
        '_value',
        '_fallback',
    )

    __match_args__: ta.Final = (
        'value',
    )

    def __init__(
            self,
            value: LiteralValue,
            fallback: Instance,
    ) -> None:
        super().__init__()

        self._value = value
        self._fallback = fallback

    @property
    def value(self) -> LiteralValue:
        return self._value

    @property
    def fallback(self) -> Instance:
        return self._fallback

    def accept(self, visitor: TypeVisitor[T]) -> T:
        return visitor.visit_literal_type(self)


@ta.final
class UnionType(ProperType):
    __slots__ = (
        '_items',
    )

    __match_args__: ta.Final = (
        'items',
    )

    def __init__(self, items: ta.Sequence[Type]) -> None:
        super().__init__()

        if not items:
            raise ReflectionValueError('UnionType requires at least one item')
        self._items = tuple(items)

    @property
    def items(self) -> tuple[Type, ...]:
        return self._items

    @property
    def is_optional(self) -> bool:
        return any(isinstance(item, NoneType) for item in self._items)

    def strip_optional(self) -> Type:
        if not self.is_optional:
            return self
        rest = [item for item in self._items if not isinstance(item, NoneType)]
        if len(rest) == 1:
            return rest[0]
        return _typeops.make_union(rest)

    def accept(self, visitor: TypeVisitor[T]) -> T:
        return visitor.visit_union_type(self)


@ta.final
class TypeType(ProperType):
    __slots__ = (
        '_item',
    )

    __match_args__: ta.Final = (
        'item',
    )

    def __init__(self, item: Type) -> None:
        super().__init__()

        self._item = item

    @property
    def item(self) -> Type:
        return self._item

    def accept(self, visitor: TypeVisitor[T]) -> T:
        return visitor.visit_type_type(self)
