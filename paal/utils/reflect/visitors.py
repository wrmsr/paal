# ruff: noqa: SLF001
import abc
import enum
import typing as ta

from ..abstract import Abstract
from .errors import ReflectionTypeError
from .errors import ReflectionValueError
from .types import AnnotatedType
from .types import AnyType
from .types import CallableType
from .types import Instance
from .types import LiteralType
from .types import NoneType
from .types import ParamSpecType
from .types import ProperType
from .types import TupleType
from .types import Type
from .types import TypeAliasType
from .types import TypeType
from .types import TypeVarLikeType
from .types import TypeVarTupleType
from .types import TypeVarType
from .types import UnboundType
from .types import UninhabitedType
from .types import UnionType
from .types import UnpackType


T = ta.TypeVar('T')


##


class TypeVisitor(Abstract, ta.Generic[T]):
    @abc.abstractmethod
    def visit_type_alias_type(self, typ: TypeAliasType) -> T:
        raise NotImplementedError

    @abc.abstractmethod
    def visit_annotated_type(self, typ: AnnotatedType) -> T:
        raise NotImplementedError

    @abc.abstractmethod
    def visit_type_var(self, typ: TypeVarType) -> T:
        raise NotImplementedError

    @abc.abstractmethod
    def visit_param_spec(self, typ: ParamSpecType) -> T:
        raise NotImplementedError

    @abc.abstractmethod
    def visit_type_var_tuple(self, typ: TypeVarTupleType) -> T:
        raise NotImplementedError

    @abc.abstractmethod
    def visit_unbound_type(self, typ: UnboundType) -> T:
        raise NotImplementedError

    @abc.abstractmethod
    def visit_unpack_type(self, typ: UnpackType) -> T:
        raise NotImplementedError

    @abc.abstractmethod
    def visit_any(self, typ: AnyType) -> T:
        raise NotImplementedError

    @abc.abstractmethod
    def visit_uninhabited_type(self, typ: UninhabitedType) -> T:
        raise NotImplementedError

    @abc.abstractmethod
    def visit_none_type(self, typ: NoneType) -> T:
        raise NotImplementedError

    @abc.abstractmethod
    def visit_instance(self, typ: Instance) -> T:
        raise NotImplementedError

    @abc.abstractmethod
    def visit_callable_type(self, typ: CallableType) -> T:
        raise NotImplementedError

    @abc.abstractmethod
    def visit_tuple_type(self, typ: TupleType) -> T:
        raise NotImplementedError

    @abc.abstractmethod
    def visit_literal_type(self, typ: LiteralType) -> T:
        raise NotImplementedError

    @abc.abstractmethod
    def visit_union_type(self, typ: UnionType) -> T:
        raise NotImplementedError

    @abc.abstractmethod
    def visit_type_type(self, typ: TypeType) -> T:
        raise NotImplementedError


##


class DefaultTypeVisitor(TypeVisitor[T], Abstract):
    @abc.abstractmethod
    def visit_type(self, typ: Type) -> T:
        raise NotImplementedError

    def visit_proper_type(self, typ: ProperType) -> T:
        return self.visit_type(typ)

    def visit_type_var_like_type(self, typ: TypeVarLikeType) -> T:
        return self.visit_proper_type(typ)

    @ta.override
    def visit_type_alias_type(self, typ: TypeAliasType) -> T:
        return self.visit_type(typ)

    @ta.override
    def visit_annotated_type(self, typ: AnnotatedType) -> T:
        return self.visit_type(typ)

    @ta.override
    def visit_type_var(self, typ: TypeVarType) -> T:
        return self.visit_type_var_like_type(typ)

    @ta.override
    def visit_param_spec(self, typ: ParamSpecType) -> T:
        return self.visit_type_var_like_type(typ)

    @ta.override
    def visit_type_var_tuple(self, typ: TypeVarTupleType) -> T:
        return self.visit_type_var_like_type(typ)

    @ta.override
    def visit_unbound_type(self, typ: UnboundType) -> T:
        return self.visit_proper_type(typ)

    @ta.override
    def visit_unpack_type(self, typ: UnpackType) -> T:
        return self.visit_proper_type(typ)

    @ta.override
    def visit_any(self, typ: AnyType) -> T:
        return self.visit_proper_type(typ)

    @ta.override
    def visit_uninhabited_type(self, typ: UninhabitedType) -> T:
        return self.visit_proper_type(typ)

    @ta.override
    def visit_none_type(self, typ: NoneType) -> T:
        return self.visit_proper_type(typ)

    @ta.override
    def visit_instance(self, typ: Instance) -> T:
        return self.visit_proper_type(typ)

    @ta.override
    def visit_callable_type(self, typ: CallableType) -> T:
        return self.visit_proper_type(typ)

    @ta.override
    def visit_tuple_type(self, typ: TupleType) -> T:
        return self.visit_proper_type(typ)

    @ta.override
    def visit_literal_type(self, typ: LiteralType) -> T:
        return self.visit_proper_type(typ)

    @ta.override
    def visit_union_type(self, typ: UnionType) -> T:
        return self.visit_proper_type(typ)

    @ta.override
    def visit_type_type(self, typ: TypeType) -> T:
        return self.visit_proper_type(typ)


##


class TypeTranslator(TypeVisitor[Type]):
    def translate_types(self, typs: ta.Sequence[Type]) -> list[Type]:
        return [typ.accept(self) for typ in typs]

    def visit_type_alias_type(self, typ: TypeAliasType) -> Type:
        return TypeAliasType(
            typ._alias,
            self.translate_types(typ._args),
        )

    def visit_annotated_type(self, typ: AnnotatedType) -> Type:
        return AnnotatedType(
            typ._item.accept(self),
            typ._metadata,
        )

    def visit_type_var(self, typ: TypeVarType) -> Type:
        return typ

    def visit_param_spec(self, typ: ParamSpecType) -> Type:
        return typ

    def visit_type_var_tuple(self, typ: TypeVarTupleType) -> Type:
        return typ

    def visit_unbound_type(self, typ: UnboundType) -> Type:
        return UnboundType(
            typ._name,
            self.translate_types(typ._args),
            runtime_object=typ._runtime_object,
        )

    def visit_unpack_type(self, typ: UnpackType) -> Type:
        return UnpackType(typ._type.accept(self))

    def visit_any(self, typ: AnyType) -> Type:
        return typ

    def visit_uninhabited_type(self, typ: UninhabitedType) -> Type:
        return typ

    def visit_none_type(self, typ: NoneType) -> Type:
        return typ

    def visit_instance(self, typ: Instance) -> Type:
        return Instance(
            typ._type,
            self.translate_types(typ._args),
        )

    def visit_callable_type(self, typ: CallableType) -> Type:
        fallback = typ._fallback.accept(self)
        if not isinstance(fallback, Instance):
            raise ReflectionTypeError(fallback)
        return CallableType(
            self.translate_types(typ._arg_types),
            typ._arg_kinds,
            typ._arg_names,
            typ._ret_type.accept(self),
            fallback,
            variables=typ._variables,
            is_ellipsis_args=typ._is_ellipsis_args,
        )

    def visit_tuple_type(self, typ: TupleType) -> Type:
        partial_fallback = typ._partial_fallback.accept(self)
        if not isinstance(partial_fallback, Instance):
            raise ReflectionTypeError(partial_fallback)
        return TupleType(
            self.translate_types(typ._items),
            partial_fallback,
        )

    def visit_literal_type(self, typ: LiteralType) -> Type:
        fallback = typ._fallback.accept(self)
        if not isinstance(fallback, Instance):
            raise ReflectionTypeError(fallback)
        return LiteralType(
            typ._value,
            fallback,
        )

    def visit_union_type(self, typ: UnionType) -> Type:
        return UnionType(self.translate_types(typ._items))

    def visit_type_type(self, typ: TypeType) -> Type:
        return TypeType(typ._item.accept(self))


##


class TypeQuery(TypeVisitor[T], Abstract):
    __slots__ = (
        'seen_aliases',
        'skip_alias_target',
    )

    def __init__(self) -> None:
        super().__init__()

        self.seen_aliases: set[TypeAliasType] | None = None
        self.skip_alias_target = False

    @abc.abstractmethod
    def strategy(self, items: ta.Sequence[T]) -> T:
        raise NotImplementedError

    def query_types(self, typs: ta.Iterable[Type]) -> T:
        return self.strategy([typ.accept(self) for typ in typs])

    def visit_type_alias_type(self, typ: TypeAliasType) -> T:
        if self.skip_alias_target or typ._alias is None:
            return self.query_types(typ._args)

        if self.seen_aliases is None:
            self.seen_aliases = set()
        elif typ in self.seen_aliases:
            return self.strategy([])

        self.seen_aliases.add(typ)
        return self.query_types([*typ._args, typ._alias._target])

    def visit_annotated_type(self, typ: AnnotatedType) -> T:
        return typ._item.accept(self)

    def visit_type_var(self, typ: TypeVarType) -> T:
        return self.query_types([typ._upper_bound, typ._default, *typ._values])

    def visit_param_spec(self, typ: ParamSpecType) -> T:
        return self.query_types([typ._upper_bound, typ._default])

    def visit_type_var_tuple(self, typ: TypeVarTupleType) -> T:
        return self.query_types([typ._upper_bound, typ._default, typ._tuple_fallback])

    def visit_unbound_type(self, typ: UnboundType) -> T:
        return self.query_types(typ._args)

    def visit_unpack_type(self, typ: UnpackType) -> T:
        return typ._type.accept(self)

    def visit_any(self, typ: AnyType) -> T:
        return self.strategy([])

    def visit_uninhabited_type(self, typ: UninhabitedType) -> T:
        return self.strategy([])

    def visit_none_type(self, typ: NoneType) -> T:
        return self.strategy([])

    def visit_instance(self, typ: Instance) -> T:
        return self.query_types(typ._args)

    def visit_callable_type(self, typ: CallableType) -> T:
        return self.query_types([*typ._arg_types, typ._ret_type])

    def visit_tuple_type(self, typ: TupleType) -> T:
        return self.query_types([*typ._items, typ._partial_fallback])

    def visit_literal_type(self, typ: LiteralType) -> T:
        return typ._fallback.accept(self)

    def visit_union_type(self, typ: UnionType) -> T:
        return self.query_types(typ._items)

    def visit_type_type(self, typ: TypeType) -> T:
        return typ._item.accept(self)


class BoolTypeQueryMode(enum.Enum):
    ANY = 'any'
    ALL = 'all'


class BoolTypeQuery(TypeQuery[bool]):
    __slots__ = (
        'mode',
        'default',
    )

    def __init__(self, mode: BoolTypeQueryMode) -> None:
        super().__init__()

        if mode is BoolTypeQueryMode.ANY:
            self.default = False
        elif mode is BoolTypeQueryMode.ALL:
            self.default = True
        else:
            raise ReflectionValueError(mode)

        self.mode = mode

    def reset(self) -> None:
        self.seen_aliases = None

    def strategy(self, items: ta.Sequence[bool]) -> bool:
        if not items:
            return self.default
        if self.mode is BoolTypeQueryMode.ANY:
            return any(items)
        return all(items)
