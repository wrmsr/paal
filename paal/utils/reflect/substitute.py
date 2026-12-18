# ruff: noqa: SLF001
import typing as ta

from .errors import ReflectionTypeError
from .typeops import make_union
from .types import CallableType
from .types import Instance
from .types import ParamSpecType
from .types import ProperType
from .types import TupleType
from .types import Type
from .types import TypeVarId
from .types import TypeVarLikeType
from .types import TypeVarTupleType
from .types import TypeVarType
from .types import UnionType
from .types import UnpackType
from .visitors import TypeTranslator


type SubstitutionKey = TypeVarId | TypeVarLikeType
type SubstitutionMap = ta.Mapping[SubstitutionKey, Type]
type SubstitutionInputMap = ta.Mapping[ta.Any, ta.Any]


##


class ExpandTypeVisitor(TypeTranslator):
    __slots__ = ('env',)

    def __init__(self, env: SubstitutionMap) -> None:
        super().__init__()

        self.env = env

    def _lookup(self, typ: TypeVarLikeType) -> Type | None:
        try:
            return self.env[typ]
        except KeyError:
            pass

        try:
            return self.env[typ._id]
        except KeyError:
            pass

        return None

    def visit_type_var(self, typ: TypeVarType) -> Type:
        if (replacement := self._lookup(typ)) is not None:
            return replacement
        return typ

    def visit_param_spec(self, typ: ParamSpecType) -> Type:
        if (replacement := self._lookup(typ)) is not None:
            return replacement
        return typ

    def visit_type_var_tuple(self, typ: TypeVarTupleType) -> Type:
        if (replacement := self._lookup(typ)) is not None:
            return replacement
        return typ

    def visit_tuple_type(self, typ: TupleType) -> Type:
        partial_fallback = typ._partial_fallback.accept(self)
        if not isinstance(partial_fallback, Instance):
            raise ReflectionTypeError(partial_fallback)

        items: list[Type] = []
        for item in typ._items:
            expanded = item.accept(self)

            if isinstance(item, TypeVarTupleType) and isinstance(expanded, TupleType):
                items.extend(expanded._items)
                continue

            if (
                    isinstance(item, UnpackType) and
                    isinstance(expanded, UnpackType) and
                    isinstance(expanded._type, TupleType)
            ):
                items.extend(expanded._type._items)
                continue

            items.append(expanded)

        return TupleType(items, partial_fallback)

    def visit_union_type(self, typ: UnionType) -> Type:
        return make_union(self.translate_types(typ._items))


##


def _validate_replacements(replacements: SubstitutionInputMap) -> SubstitutionMap:
    validated: dict[SubstitutionKey, Type] = {}
    for key, value in replacements.items():
        if not isinstance(key, (TypeVarId, TypeVarLikeType)):
            raise ReflectionTypeError(f'Unsupported substitution key: {key!r}')
        if not isinstance(value, Type):
            raise ReflectionTypeError(f'Unsupported substitution value: {value!r}')
        validated[key] = value
    return validated


@ta.overload
def substitute_type(typ: CallableType, replacements: SubstitutionInputMap) -> CallableType: ...


@ta.overload
def substitute_type(typ: ProperType, replacements: SubstitutionInputMap) -> ProperType: ...


@ta.overload
def substitute_type(typ: Type, replacements: SubstitutionInputMap) -> Type: ...


def substitute_type(typ: Type, replacements: SubstitutionInputMap) -> Type:
    env = _validate_replacements(replacements)
    if not env:
        return typ
    expanded = typ.accept(ExpandTypeVisitor(env))
    if isinstance(typ, CallableType) and not isinstance(expanded, CallableType):
        raise ReflectionTypeError(expanded)
    return expanded


def substitute_types(typs: ta.Sequence[Type], replacements: SubstitutionInputMap) -> list[Type]:
    env = _validate_replacements(replacements)
    if not env:
        return list(typs)
    visitor = ExpandTypeVisitor(env)
    return [typ.accept(visitor) for typ in typs]
