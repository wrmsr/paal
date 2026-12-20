# ruff: noqa: SLF001
import io
import math
import typing as ta

from .. import dataclasses as dc
from .errors import ReflectionError
from .errors import ReflectionRuntimeError
from .errors import ReflectionTypeError
from .symbols import TypeAlias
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
from .types import TypeVarId
from .types import TypeVarLikeType
from .types import TypeVarTupleType
from .types import TypeVarType
from .types import UnboundType
from .types import UninhabitedType
from .types import UnionType
from .types import UnpackType
from .visitors import DefaultTypeVisitor
lazy from . import substitute as _substitute


TypeKey = ta.NewType('TypeKey', object)

type StandardTypeKeyPolicy = ta.Literal[
    'default',
    'alpha',
    'structural',
    'alpha_structural',
]


##


@ta.final
@dc.dataclass(frozen=True, kw_only=True, slots=True)
class TypeKeyPolicy:
    alpha: bool = False
    structural: bool = False

    exclude_annotated_metadata: bool = False

    discard_alias_identity: bool = False
    discard_newtype_identity: bool = False
    discard_forward_ref_identity: bool = False


TYPE_KEY: ta.Final = TypeKeyPolicy()

ALPHA_TYPE_KEY: ta.Final = dc.replace(
    TYPE_KEY,
    alpha=True,
)

STRUCTURAL_TYPE_KEY: ta.Final = TypeKeyPolicy(
    structural=True,

    exclude_annotated_metadata=True,

    discard_alias_identity=True,
    discard_forward_ref_identity=True,
)

ALPHA_STRUCTURAL_TYPE_KEY: ta.Final = dc.replace(
    STRUCTURAL_TYPE_KEY,
    alpha=True,
)


_STANDARD_TYPE_KEY_POLICIES: ta.Final[ta.Mapping[StandardTypeKeyPolicy, TypeKeyPolicy]] = {
    'default': TYPE_KEY,
    'alpha': ALPHA_TYPE_KEY,
    'structural': STRUCTURAL_TYPE_KEY,
    'alpha_structural': ALPHA_STRUCTURAL_TYPE_KEY,
}


def get_type_key_policy(policy: StandardTypeKeyPolicy | TypeKeyPolicy | None) -> TypeKeyPolicy:
    if policy is None:
        return TYPE_KEY
    if isinstance(policy, TypeKeyPolicy):
        return policy
    return _STANDARD_TYPE_KEY_POLICIES[policy]


_DEFAULT_TYPE_KEY_POLICY_DISPLAY: ta.Final = 'Specified type key'

_TYPE_KEY_POLICY_DISPLAY: ta.Final[ta.Mapping[TypeKeyPolicy, str]] = {
    TYPE_KEY: 'Type key',
    ALPHA_TYPE_KEY: 'Alpha type key',
    STRUCTURAL_TYPE_KEY: 'Structural type key',
    ALPHA_STRUCTURAL_TYPE_KEY: 'Alpha structural type key',
}


def type_key_policy_display(policy: TypeKeyPolicy) -> str:
    return _TYPE_KEY_POLICY_DISPLAY.get(policy, _DEFAULT_TYPE_KEY_POLICY_DISPLAY)


def make_type_key_not_implemented_exception(
        typ: Type,
        policy: TypeKeyPolicy | StandardTypeKeyPolicy | None = None,
) -> ReflectionTypeError:
    return ReflectionTypeError(
        f'{type_key_policy_display(get_type_key_policy(policy))} is not implemented for type: {typ!r}',
    )


##


def _is_hashable(obj: object) -> bool:
    try:
        hash(obj)
    except TypeError:
        return False
    return True


def _literal_scalar_text(value: object) -> str | None:
    if value is None:
        return 'None:'
    if isinstance(value, bool):
        return f'bool:{value!r}'
    if type(value) is int:
        return f'int:{value!r}'
    if type(value) is float:
        return 'float:nan' if math.isnan(value) else f'float:{value!r}'
    if type(value) is str:
        return f'str:{value!r}'
    if type(value) is bytes:
        return f'bytes:{value!r}'
    return None


_LITERAL_SORT_PREFIXES: ta.Final[tuple[tuple[str, int], ...]] = tuple(
    (f'Literal[{tag}:', idx)
    for idx, tag in enumerate(('None', 'bool', 'int', 'float', 'str', 'bytes'))
)


def _fragment_sort_text(fragment: _TypeKeyFragment) -> str:
    text = fragment.text
    for prefix, index in _LITERAL_SORT_PREFIXES:
        if text.startswith(prefix):
            return f'Literal[{index}:{text}'
    return text


@ta.final
class _TypeKeyFragment:
    __slots__ = (
        'text',
        'refs',
        'union_items',
    )

    def __init__(
            self,
            text: str,
            refs: tuple[object, ...] = (),
            *,
            union_items: tuple[_TypeKeyFragment, ...] | None = None,
    ) -> None:
        super().__init__()

        self.text = text
        self.refs = refs
        self.union_items = union_items

    def finish(self) -> TypeKey:
        if not self.refs:
            return TypeKey(self.text)
        return TypeKey((self.text, *self.refs))


@ta.final
class _StringFragmentWriter:
    __slots__ = (
        '_buf',
        '_refs',
        '_needs_sep',
    )

    def __init__(self) -> None:
        super().__init__()

        self._buf = io.StringIO()
        self._refs: list[object] = []
        self._needs_sep: list[bool] = []

    def _sep(self) -> None:
        if self._needs_sep:
            if self._needs_sep[-1]:
                self._buf.write(',')
            else:
                self._needs_sep[-1] = True

    def begin(self, tag: str) -> None:
        self._sep()
        self._buf.write(tag)
        self._buf.write('[')
        self._needs_sep.append(False)

    def end(self) -> None:
        if not self._needs_sep:
            raise ReflectionRuntimeError('Type key writer stack underflow')
        self._buf.write(']')
        self._needs_sep.pop()

    def atom(self, value: str) -> None:
        self._sep()
        self._buf.write(value)

    def string(self, value: str) -> None:
        self.atom(repr(value))

    def fragment(self, fragment: _TypeKeyFragment) -> None:
        self._sep()
        self._buf.write(fragment.text)
        self._refs.extend(fragment.refs)

    def ref(self, obj: object) -> bool:
        if not _is_hashable(obj):
            return False
        self._sep()
        self._buf.write('$')
        self._refs.append(obj)
        return True

    def finish(
            self,
            *,
            union_items: tuple[_TypeKeyFragment, ...] | None = None,
    ) -> _TypeKeyFragment:
        if self._needs_sep:
            raise ReflectionRuntimeError('Type key writer stack is not empty')
        return _TypeKeyFragment(
            self._buf.getvalue(),
            tuple(self._refs),
            union_items=union_items,
        )


##


_ANY_FRAGMENT: ta.Final = _TypeKeyFragment('Any')
_NEVER_FRAGMENT: ta.Final = _TypeKeyFragment('Never')
_NONE_FRAGMENT: ta.Final = _TypeKeyFragment('None')


def _alias_target(typ: TypeAliasType) -> Type | None:
    if typ.alias is None:
        return None
    if not typ.args:
        return typ.alias._target
    if len(typ.args) != len(typ.alias._alias_tvars):
        return None
    return _substitute.substitute_type(typ.alias._target, dict(zip(typ.alias._alias_tvars, typ.args)))


##


class _CollectRecursiveAliasTypesVisitor(DefaultTypeVisitor[None]):
    __slots__ = (
        'collected',
        'seen_aliases',
        'seen_types',
    )

    def __init__(self) -> None:
        super().__init__()

        self.collected: list[TypeAliasType] = []
        self.seen_aliases: set[TypeAlias] = set()
        self.seen_types: set[int] = set()

    def collect(self, typ: Type) -> None:
        type_id = id(typ)
        if type_id in self.seen_types:
            return
        self.seen_types.add(type_id)
        typ.accept(self)

    def collect_many(self, typs: ta.Iterable[Type]) -> None:
        for typ in typs:
            self.collect(typ)

    def visit_type(self, typ: Type) -> None:
        pass

    def visit_annotated_type(self, typ: AnnotatedType) -> None:
        self.collect(typ.item)

    def visit_type_alias_type(self, typ: TypeAliasType) -> None:
        if typ.alias is not None and typ.is_recursive and typ.alias not in self.seen_aliases:
            self.seen_aliases.add(typ.alias)
            self.collected.append(typ)
        self.collect_many(typ.args)

    def visit_type_type(self, typ: TypeType) -> None:
        self.collect(typ.item)

    def visit_unpack_type(self, typ: UnpackType) -> None:
        self.collect(typ.type)

    def visit_type_var(self, typ: TypeVarType) -> None:
        self.collect_many(typ.values)
        self.collect(typ.upper_bound)
        self.collect(typ.default)

    def visit_param_spec(self, typ: ParamSpecType) -> None:
        self.collect(typ.upper_bound)
        self.collect(typ.default)

    def visit_type_var_tuple(self, typ: TypeVarTupleType) -> None:
        self.collect(typ.upper_bound)
        self.collect(typ.default)
        self.collect(typ.tuple_fallback)

    def visit_unbound_type(self, typ: UnboundType) -> None:
        self.collect_many(typ.args)

    def visit_instance(self, typ: Instance) -> None:
        self.collect_many(typ.args)

    def visit_callable_type(self, typ: CallableType) -> None:
        self.collect_many(typ.arg_types)
        self.collect(typ.ret_type)
        self.collect(typ.fallback)
        self.collect_many(typ.variables)

    def visit_tuple_type(self, typ: TupleType) -> None:
        self.collect_many(typ.items)
        self.collect(typ.partial_fallback)

    def visit_literal_type(self, typ: LiteralType) -> None:
        self.collect(typ.fallback)

    def visit_union_type(self, typ: UnionType) -> None:
        self.collect_many(typ.items)


##


def _same_literal_value(left: object, right: object) -> bool:
    if type(left) is not type(right):
        return False
    if isinstance(left, float) and isinstance(right, float) and math.isnan(left) and math.isnan(right):
        return True
    return left == right


class _StructuralComparer:
    """Coinductive structural type equivalence for canonicalizing unrolled recursive aliases."""

    def __init__(self, policy: TypeKeyPolicy) -> None:
        super().__init__()

        self._policy = policy
        self._left_to_right: dict[tuple[str, int], tuple[str, int]] = {}
        self._right_to_left: dict[tuple[str, int], tuple[str, int]] = {}
        self._assumed_alias_pairs: set[tuple[TypeAlias, TypeAlias]] = set()

    def _unwrap(self, typ: Type) -> Type:
        while True:
            if isinstance(typ, AnnotatedType) and self._policy.exclude_annotated_metadata:
                typ = typ.item
                continue
            if (
                    isinstance(typ, Instance) and
                    self._policy.discard_newtype_identity and
                    typ.type._newtype_supertype is not None
            ):
                typ = typ.type._newtype_supertype
                continue
            return typ

    def same(self, left: Type, right: Type) -> bool:
        if left is right:
            return True

        left = self._unwrap(left)
        right = self._unwrap(right)

        if left is right:
            return True

        if isinstance(left, TypeAliasType) or isinstance(right, TypeAliasType):
            return self._same_expanded_aliases(left, right)

        if type(left) is not type(right):
            return False

        if isinstance(left, AnnotatedType):
            if not isinstance(right, AnnotatedType):
                return False
            return left.metadata == right.metadata and self.same(left.item, right.item)

        if isinstance(left, (TypeVarType, ParamSpecType, TypeVarTupleType)):
            if not isinstance(right, (TypeVarType, ParamSpecType, TypeVarTupleType)):
                return False
            return self._same_type_var_id(left.id, right.id)

        if isinstance(left, UnboundType):
            if not isinstance(right, UnboundType):
                return False
            if left.name != right.name:
                return False
            if not self._policy.discard_forward_ref_identity and left.runtime_object != right.runtime_object:
                return False
            return self._same_type_lists(left.args, right.args)

        if isinstance(left, UnpackType):
            if not isinstance(right, UnpackType):
                return False
            return self.same(left.type, right.type)

        if isinstance(left, (AnyType, UninhabitedType, NoneType)):
            return True

        if isinstance(left, Instance):
            if not isinstance(right, Instance):
                return False
            return (
                left.type._fullname == right.type._fullname and
                self._same_type_lists(left.args, right.args)
            )

        if isinstance(left, CallableType):
            if not isinstance(right, CallableType):
                return False
            return (
                left.arg_kinds == right.arg_kinds and
                left.arg_names == right.arg_names and
                left.is_ellipsis_args == right.is_ellipsis_args and
                self._same_type_lists(left.arg_types, right.arg_types) and
                self.same(left.ret_type, right.ret_type) and
                self._same_type_lists(left.variables, right.variables) and
                self.same(left.fallback, right.fallback)
            )

        if isinstance(left, TupleType):
            if not isinstance(right, TupleType):
                return False
            return (
                self._same_type_lists(left.items, right.items) and
                self.same(left.partial_fallback, right.partial_fallback)
            )

        if isinstance(left, LiteralType):
            if not isinstance(right, LiteralType):
                return False
            return _same_literal_value(left.value, right.value) and self.same(left.fallback, right.fallback)

        if isinstance(left, UnionType):
            if not isinstance(right, UnionType):
                return False
            return self._same_union_items(left.items, right.items)

        if isinstance(left, TypeType):
            if not isinstance(right, TypeType):
                return False
            return self.same(left.item, right.item)

        raise ReflectionTypeError(left)

    def _same_expanded_aliases(self, left: Type, right: Type) -> bool:
        left_alias_type: TypeAliasType | None = left if isinstance(left, TypeAliasType) else None
        left_alias = left_alias_type.alias if left_alias_type is not None else None
        right_alias_type: TypeAliasType | None = right if isinstance(right, TypeAliasType) else None
        right_alias = right_alias_type.alias if right_alias_type is not None else None

        if left_alias_type is not None and left_alias is None:
            raise ReflectionTypeError(left)
        if right_alias_type is not None and right_alias is None:
            raise ReflectionTypeError(right)

        pair: tuple[TypeAlias, TypeAlias] | None = None
        if (
                left_alias_type is not None and
                left_alias is not None and
                right_alias_type is not None and
                right_alias is not None and
                (left_alias_type.is_recursive or right_alias_type.is_recursive)
        ):
            if not self._same_type_lists(left_alias_type.args, right_alias_type.args):
                return False
            pair = (left_alias, right_alias)
            if pair in self._assumed_alias_pairs:
                return True
            self._assumed_alias_pairs.add(pair)

        try:
            if isinstance(left, TypeAliasType):
                left_target = _alias_target(left)
                if left_target is None:
                    raise ReflectionTypeError(left)
                left = left_target
            if isinstance(right, TypeAliasType):
                right_target = _alias_target(right)
                if right_target is None:
                    raise ReflectionTypeError(right)
                right = right_target
            return self.same(left, right)
        finally:
            if pair is not None:
                self._assumed_alias_pairs.remove(pair)

    def _same_type_var_id(self, left: TypeVarId, right: TypeVarId) -> bool:
        left_key = (left.namespace, left.raw_id)
        right_key = (right.namespace, right.raw_id)

        if not self._policy.alpha:
            return left_key == right_key

        if (mapped_right := self._left_to_right.get(left_key)) is not None:
            return mapped_right == right_key
        if (mapped_left := self._right_to_left.get(right_key)) is not None:
            return mapped_left == left_key

        self._left_to_right[left_key] = right_key
        self._right_to_left[right_key] = left_key
        return True

    def _same_type_lists(self, left: ta.Sequence[Type], right: ta.Sequence[Type]) -> bool:
        return len(left) == len(right) and all(self.same(l, r) for l, r in zip(left, right))

    def _flatten_union(self, items: ta.Sequence[Type]) -> list[Type]:
        out: list[Type] = []
        for item in items:
            u = self._unwrap(item)
            if isinstance(u, TypeAliasType) and not u.is_recursive:
                target = _alias_target(u)
                if target is not None:
                    u = self._unwrap(target)
            if isinstance(u, UnionType):
                out.extend(self._flatten_union(u.items))
            else:
                out.append(u)
        return out

    def _dedup_union_items(self, items: list[Type]) -> list[Type]:
        if len(items) <= 1:
            return items
        out: list[Type] = []
        exact_policy = dc.replace(self._policy, alpha=False) if self._policy.alpha else self._policy
        for item in items:
            if not any(_StructuralComparer(exact_policy).same(item, existing) for existing in out):
                out.append(item)
        return out

    def _same_union_items(self, left: ta.Sequence[Type], right: ta.Sequence[Type]) -> bool:
        left_items = self._dedup_union_items(self._flatten_union(left))
        right_items = self._dedup_union_items(self._flatten_union(right))

        if len(left_items) != len(right_items):
            return False

        matched = [False] * len(right_items)
        for left_item in left_items:
            found = False
            for idx, right_item in enumerate(right_items):
                if matched[idx]:
                    continue
                if self._policy.alpha:
                    l2r = dict(self._left_to_right)
                    r2l = dict(self._right_to_left)
                    if self.same(left_item, right_item):
                        matched[idx] = True
                        found = True
                        break
                    self._left_to_right = l2r
                    self._right_to_left = r2l
                elif self.same(left_item, right_item):
                    matched[idx] = True
                    found = True
                    break
            if not found:
                return False

        return True


##


class _TypeKeyBuilder(DefaultTypeVisitor[_TypeKeyFragment | None]):
    def __init__(self, policy: TypeKeyPolicy) -> None:
        super().__init__()

        self._policy = policy
        self._alias_stack: list[TypeAlias] = []
        self._type_var_keys: dict[tuple[str, int], int] = {}
        self._next_type_var_key = 0

    def key(self, typ: Type) -> TypeKey | None:
        frag = self._key(typ)
        if frag is None:
            return None
        return frag.finish()

    def _key(self, typ: Type) -> _TypeKeyFragment | None:
        if isinstance(typ, AnnotatedType) and self._policy.exclude_annotated_metadata:
            return self._key(typ.item)

        if self._policy.structural and self._policy.discard_alias_identity:
            if not isinstance(typ, TypeAliasType) and not self._alias_stack:
                alias_key = self._recursive_alias_canonical_key(typ)
                if alias_key is not None:
                    return alias_key

        return typ.accept(self)

    def _key_list(self, typs: ta.Sequence[Type]) -> tuple[_TypeKeyFragment, ...] | None:
        keys: list[_TypeKeyFragment] = []
        for typ in typs:
            frag = self._key(typ)
            if frag is None:
                return None
            keys.append(frag)
        return tuple(keys)

    def visit_type(self, typ: Type) -> _TypeKeyFragment | None:
        return None

    def visit_any(self, typ: AnyType) -> _TypeKeyFragment | None:
        return _ANY_FRAGMENT

    def visit_uninhabited_type(self, typ: UninhabitedType) -> _TypeKeyFragment | None:
        return _NEVER_FRAGMENT

    def visit_none_type(self, typ: NoneType) -> _TypeKeyFragment | None:
        return _NONE_FRAGMENT

    def visit_annotated_type(self, typ: AnnotatedType) -> _TypeKeyFragment | None:
        item_key = self._key(typ.item)
        if item_key is None or not _is_hashable(typ.metadata):
            return None
        w = _StringFragmentWriter()
        w.begin('Annotated')
        w.fragment(item_key)
        if not w.ref(typ.metadata):
            return None
        w.end()
        return w.finish()

    def _type_var_like_key(self, tag: str, typ: TypeVarLikeType) -> _TypeKeyFragment:
        id_key = (typ.id.namespace, typ.id.raw_id)
        if self._policy.alpha:
            try:
                index = self._type_var_keys[id_key]
            except KeyError:
                index = self._next_type_var_key
                self._next_type_var_key += 1
                self._type_var_keys[id_key] = index
            return _TypeKeyFragment(f'Alpha{tag}[{index}]')

        w = _StringFragmentWriter()
        w.begin(tag)
        w.atom(str(typ.id.raw_id))
        if typ.id.namespace:
            w.atom('namespace')
            w.string(typ.id.namespace)
        w.end()
        return w.finish()

    def visit_type_var(self, typ: TypeVarType) -> _TypeKeyFragment | None:
        return self._type_var_like_key('TypeVar', typ)

    def visit_param_spec(self, typ: ParamSpecType) -> _TypeKeyFragment | None:
        return self._type_var_like_key('ParamSpec', typ)

    def visit_type_var_tuple(self, typ: TypeVarTupleType) -> _TypeKeyFragment | None:
        return self._type_var_like_key('TypeVarTuple', typ)

    def visit_unbound_type(self, typ: UnboundType) -> _TypeKeyFragment | None:
        arg_keys = self._key_list(typ.args)
        if arg_keys is None:
            return None
        identity = None if self._policy.discard_forward_ref_identity else typ.runtime_object
        w = _StringFragmentWriter()
        w.begin('Unbound')
        w.string(typ.name)
        if identity is not None:
            if not w.ref(identity):
                return None
        for arg_key in arg_keys:
            w.fragment(arg_key)
        w.end()
        return w.finish()

    def visit_unpack_type(self, typ: UnpackType) -> _TypeKeyFragment | None:
        item_key = self._key(typ.type)
        if item_key is None:
            return None
        w = _StringFragmentWriter()
        w.begin('Unpack')
        w.fragment(item_key)
        w.end()
        return w.finish()

    def visit_type_type(self, typ: TypeType) -> _TypeKeyFragment | None:
        item_key = self._key(typ.item)
        if item_key is None:
            return None
        w = _StringFragmentWriter()
        w.begin('Type')
        w.fragment(item_key)
        w.end()
        return w.finish()

    def visit_instance(self, typ: Instance) -> _TypeKeyFragment | None:
        if self._policy.discard_newtype_identity and typ.type._newtype_supertype is not None:
            return self._key(typ.type._newtype_supertype)

        arg_keys = self._key_list(typ.args)
        if arg_keys is None:
            return None

        w = _StringFragmentWriter()
        w.begin('Instance')
        w.string(typ.type._fullname)
        for arg_key in arg_keys:
            w.fragment(arg_key)
        w.end()
        return w.finish()

    def visit_tuple_type(self, typ: TupleType) -> _TypeKeyFragment | None:
        item_keys = self._key_list(typ.items)
        fallback_key = self._key(typ.partial_fallback)
        if item_keys is None or fallback_key is None:
            return None

        w = _StringFragmentWriter()
        w.begin('Tuple')
        for item_key in item_keys:
            w.fragment(item_key)
        w.begin('fallback')
        w.fragment(fallback_key)
        w.end()
        w.end()
        return w.finish()

    def visit_callable_type(self, typ: CallableType) -> _TypeKeyFragment | None:
        arg_keys = self._key_list(typ.arg_types)
        ret_key = self._key(typ.ret_type)
        fallback_key = self._key(typ.fallback)
        variable_keys = self._key_list(typ.variables)
        if arg_keys is None or ret_key is None or fallback_key is None or variable_keys is None:
            return None

        w = _StringFragmentWriter()
        w.begin('Callable')
        for arg_key in arg_keys:
            w.fragment(arg_key)
        w.begin('kinds')
        for kind in typ.arg_kinds:
            w.atom(kind.name)
        w.end()
        w.begin('names')
        for name in typ.arg_names:
            w.atom('None' if name is None else repr(name))
        w.end()
        w.begin('return')
        w.fragment(ret_key)
        w.end()
        w.begin('fallback')
        w.fragment(fallback_key)
        w.end()
        if variable_keys:
            w.begin('vars')
            for variable_key in variable_keys:
                w.fragment(variable_key)
            w.end()
        if typ.is_ellipsis_args:
            w.atom('ellipsis')
        w.end()
        return w.finish()

    def visit_literal_type(self, typ: LiteralType) -> _TypeKeyFragment | None:
        fallback_key = self._key(typ.fallback)
        if fallback_key is None:
            return None

        w = _StringFragmentWriter()
        w.begin('Literal')
        scalar_text = _literal_scalar_text(typ.value)
        if scalar_text is None:
            if not w.ref(typ.value):
                return None
        else:
            w.atom(scalar_text)
        w.fragment(fallback_key)
        w.end()
        return w.finish()

    def visit_union_type(self, typ: UnionType) -> _TypeKeyFragment | None:
        raw_items = self._key_list(typ.items)
        if raw_items is None:
            return None

        flat: list[_TypeKeyFragment] = []
        for item in raw_items:
            if item.union_items is not None:
                flat.extend(item.union_items)
            else:
                flat.append(item)

        string_by_text: dict[str, _TypeKeyFragment] = {}
        opaque_by_key: dict[TypeKey, _TypeKeyFragment] = {}
        for frag in flat:
            if not frag.refs:
                if frag.text not in string_by_text:
                    string_by_text[frag.text] = frag
            else:
                fk = frag.finish()
                if fk not in opaque_by_key:
                    opaque_by_key[fk] = frag

        total = len(string_by_text) + len(opaque_by_key)
        if total == 1:
            if string_by_text:
                return next(iter(string_by_text.values()))
            return next(iter(opaque_by_key.values()))

        sorted_strings = sorted(string_by_text.values(), key=_fragment_sort_text)
        opaque_keys = frozenset(opaque_by_key)

        w = _StringFragmentWriter()
        w.begin('Union')
        for frag in sorted_strings:
            w.fragment(frag)
        if opaque_keys:
            w.begin('Opaque')
            if not w.ref(opaque_keys):
                return None
            w.end()
        w.end()
        return w.finish(union_items=(*sorted_strings, *opaque_by_key.values()))

    def visit_type_alias_type(self, typ: TypeAliasType) -> _TypeKeyFragment | None:
        return self._type_alias_key(typ)

    def _type_alias_key(self, typ: TypeAliasType) -> _TypeKeyFragment | None:
        if typ.alias is None:
            return None

        arg_keys = self._key_list(typ.args)
        if arg_keys is None:
            return None

        if typ.alias in self._alias_stack:
            w = _StringFragmentWriter()
            w.begin('AliasRef')
            w.atom(str(self._alias_stack.index(typ.alias)))
            for arg_key in arg_keys:
                w.fragment(arg_key)
            w.end()
            return w.finish()

        is_recursive = typ.is_recursive

        if self._policy.discard_alias_identity and not is_recursive:
            target = _alias_target(typ)
            if target is None:
                return None
            return self._key(target)

        self._alias_stack.append(typ.alias)
        try:
            target = _alias_target(typ)
            if target is None:
                return None
            target_key = self._key(target)
        finally:
            self._alias_stack.pop()

        if target_key is None:
            return None

        if is_recursive:
            w = _StringFragmentWriter()
            w.begin('RecursiveAlias')
            if arg_keys:
                w.begin('args')
                for arg_key in arg_keys:
                    w.fragment(arg_key)
                w.end()
            w.begin('target')
            w.fragment(target_key)
            w.end()
            w.end()
            return w.finish()

        w = _StringFragmentWriter()
        w.begin('Alias')
        w.string(typ.alias._fullname)
        if typ.alias._runtime_object is not None:
            if not w.ref(typ.alias._runtime_object):
                return None
        if arg_keys:
            w.begin('args')
            for arg_key in arg_keys:
                w.fragment(arg_key)
            w.end()
        w.begin('target')
        w.fragment(target_key)
        w.end()
        w.end()
        return w.finish()

    def _recursive_alias_canonical_key(self, typ: Type) -> _TypeKeyFragment | None:
        visitor = _CollectRecursiveAliasTypesVisitor()
        visitor.collect(typ)
        for alias_type in visitor.collected:
            target = _alias_target(alias_type)
            if target is None:
                return None
            try:
                is_match = _StructuralComparer(self._policy).same(typ, target)
            except ReflectionError:
                is_match = False
            if is_match:
                return self._type_alias_key(alias_type)
        return None


##


def type_key_or_none(
        typ: Type,
        policy: TypeKeyPolicy | StandardTypeKeyPolicy | None = None,
) -> TypeKey | None:
    return _TypeKeyBuilder(get_type_key_policy(policy)).key(typ)


def type_key(
        typ: Type,
        policy: TypeKeyPolicy | StandardTypeKeyPolicy | None = None,
) -> TypeKey:
    return typ.type_key(policy)


def is_same_type(
        left: Type,
        right: Type,
        policy: TypeKeyPolicy | StandardTypeKeyPolicy | None = None,
) -> bool:
    if left is right:
        return True
    lk = left.type_key_or_none(policy)
    rk = right.type_key_or_none(policy)
    if lk is None or rk is None:
        return False
    return lk == rk
