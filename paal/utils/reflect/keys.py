# ruff: noqa: SLF001
import math
import typing as ta

from ..objects import Identity
from .errors import ReflectionTypeError
from .types import AnnotatedType
from .types import AnyType
from .types import CallableType
from .types import Instance
from .types import LiteralType
from .types import NoneType
from .types import ParamSpecType
from .types import TupleType
from .types import Type
from .types import TypeAliasType
from .types import TypeType
from .types import TypeVarTupleType
from .types import TypeVarType
from .types import UnboundType
from .types import UninhabitedType
from .types import UnionType
from .types import UnpackType
from .visitors import TypeVisitor


TypeKey = ta.NewType('TypeKey', object)


##


def _metadata_key(item: object) -> object:
    try:
        hash(item)
    except TypeError:
        return Identity(item)
    return (type(item), item)


class _TypeKeyVisitor(TypeVisitor[object | None]):
    def _seq_keys(self, typs: ta.Sequence[Type]) -> tuple[object, ...] | None:
        out: list[object] = []
        for typ in typs:
            k = typ.accept(self)
            if k is None:
                return None
            out.append(k)
        return tuple(out)

    def visit_type_alias_type(self, typ: TypeAliasType) -> object | None:
        if typ._alias is None:
            return None
        if (args := self._seq_keys(typ._args)) is None:
            return None
        return ('alias', typ._alias._fullname, args)

    def visit_annotated_type(self, typ: AnnotatedType) -> object | None:
        if (item := typ._item.accept(self)) is None:
            return None
        return ('annotated', item, tuple(_metadata_key(m) for m in typ._metadata))

    def visit_type_var(self, typ: TypeVarType) -> object | None:
        return ('tvar', typ._id.namespace, typ._id.raw_id)

    def visit_param_spec(self, typ: ParamSpecType) -> object | None:
        return ('pspec', typ._id.namespace, typ._id.raw_id)

    def visit_type_var_tuple(self, typ: TypeVarTupleType) -> object | None:
        return ('tvtuple', typ._id.namespace, typ._id.raw_id)

    def visit_unbound_type(self, typ: UnboundType) -> object | None:
        if (args := self._seq_keys(typ._args)) is None:
            return None
        rto = Identity(typ._runtime_object) if typ._runtime_object is not None else None
        return ('unbound', typ._name, args, rto)

    def visit_unpack_type(self, typ: UnpackType) -> object | None:
        if (inner := typ._type.accept(self)) is None:
            return None
        return ('unpack', inner)

    def visit_any(self, typ: AnyType) -> object | None:
        return ('any',)

    def visit_uninhabited_type(self, typ: UninhabitedType) -> object | None:
        return ('never',)

    def visit_none_type(self, typ: NoneType) -> object | None:
        return ('none',)

    def visit_instance(self, typ: Instance) -> object | None:
        if (args := self._seq_keys(typ._args)) is None:
            return None
        return ('instance', typ._type._fullname, args)

    def visit_callable_type(self, typ: CallableType) -> object | None:
        if (ret := typ._ret_type.accept(self)) is None:
            return None
        if typ._is_ellipsis_args:
            return ('callable', '...', ret)
        if (args := self._seq_keys(typ._arg_types)) is None:
            return None
        return ('callable', args, typ._arg_kinds, typ._arg_names, ret)

    def visit_tuple_type(self, typ: TupleType) -> object | None:
        if (items := self._seq_keys(typ._items)) is None:
            return None
        return ('tuple', items)

    def visit_literal_type(self, typ: LiteralType) -> object | None:
        val: object = typ._value
        if isinstance(val, float) and math.isnan(val):
            val = ('nan',)
        return ('literal', typ._fallback._type._fullname, type(typ._value), val)

    def visit_union_type(self, typ: UnionType) -> object | None:
        keys: set[object] = set()
        for item in typ._items:
            k = item.accept(self)
            if k is None:
                return None
            if isinstance(k, tuple) and len(k) == 2 and k[0] == 'union' and isinstance(k[1], frozenset):
                keys.update(k[1])
            else:
                keys.add(k)
        if len(keys) == 1:
            return next(iter(keys))
        return ('union', frozenset(keys))

    def visit_type_type(self, typ: TypeType) -> object | None:
        if (item := typ._item.accept(self)) is None:
            return None
        return ('type', item)


_TYPE_KEY_VISITOR: ta.Final = _TypeKeyVisitor()


##


def type_key_or_none(typ: Type) -> TypeKey | None:
    key = typ.accept(_TYPE_KEY_VISITOR)
    if key is None:
        return None
    return TypeKey(key)


def type_key(typ: Type) -> TypeKey:
    key = typ.type_key_or_none()
    if key is None:
        raise ReflectionTypeError(f'Type key is not available for type: {typ!r}')
    return key


def is_same_type(left: Type, right: Type) -> bool:
    if left is right:
        return True
    lk = left.type_key_or_none()
    rk = right.type_key_or_none()
    if lk is None or rk is None:
        return False
    return lk == rk
