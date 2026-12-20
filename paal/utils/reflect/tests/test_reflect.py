# ruff: noqa: UP007 UP045
import annotationlib
import collections.abc as cabc
import concurrent.futures
import enum
import threading
import types
import typing as ta

import pytest

from ... import reflect as rfl


T = ta.TypeVar('T')
U = ta.TypeVar('U')
K = ta.TypeVar('K')
V = ta.TypeVar('V')
T_co = ta.TypeVar('T_co', covariant=True)
T_contra = ta.TypeVar('T_contra', contravariant=True)
P = ta.ParamSpec('P')
Ts = ta.TypeVarTuple('Ts')


class Color(enum.Enum):
    RED = 1
    GREEN = 2


UserId = ta.NewType('UserId', int)
AdminId = ta.NewType('AdminId', UserId)

type SimpleAlias = list[int]
type GenericAlias[X] = dict[str, list[X]]
type VariadicAlias[X, *Xs] = tuple[X, *Xs]
type JsonValue = None | bool | int | float | str | list[JsonValue] | dict[str, JsonValue]
type MutA = int | list[MutB]
type MutB = str | list[MutA]


##


def test_primitives_and_knowns() -> None:
    m = rfl.MirrorImpl()

    assert isinstance(m.reflect_type(ta.Any), rfl.AnyType)
    assert m.reflect_type(ta.Any).runtime_object is ta.Any
    assert isinstance(m.reflect_type(ta.Never), rfl.UninhabitedType)
    assert isinstance(m.reflect_type(ta.NoReturn), rfl.UninhabitedType)
    assert isinstance(m.reflect_type(None), rfl.NoneType)
    assert isinstance(m.reflect_type(type(None)), rfl.NoneType)
    assert m.reflect_type(None).runtime_type is type(None)

    r_int = m.reflect_type(int)
    assert isinstance(r_int, rfl.Instance)
    assert r_int.type.fullname == 'builtins.int'
    assert r_int.runtime_type is int

    r_list = m.reflect_type(list[int])
    assert isinstance(r_list, rfl.Instance)
    assert r_list.type.fullname == 'builtins.list'
    assert len(r_list.args) == 1
    assert rfl.is_same_type(r_list.args[0], r_int)

    # Unsubscripted generic fills omitted args with Any.
    r_raw_list = m.reflect_type(list)
    assert isinstance(r_raw_list, rfl.Instance)
    assert len(r_raw_list.args) == 1
    assert isinstance(r_raw_list.args[0], rfl.AnyType)

    # Python 3.15 builtins.frozendict and bytearray.
    r_fd = m.reflect_type(frozendict[str, int])
    assert isinstance(r_fd, rfl.Instance)
    assert r_fd.type.fullname == 'builtins.frozendict'
    mapping_args = rfl.get_base_args(r_fd, m.get_type_info(cabc.Mapping))
    assert mapping_args is not None
    assert [rfl.type_str(a) for a in mapping_args] == ['builtins.str', 'builtins.int']

    r_ba = m.reflect_type(bytearray)
    assert isinstance(r_ba, rfl.Instance)
    seq_args = rfl.get_base_args(r_ba, m.get_type_info(cabc.Sequence))
    assert seq_args is not None
    assert [rfl.type_str(a) for a in seq_args] == ['builtins.int']

    assert m.can_reflect_type(int)
    assert m.can_reflect_type(list[int])
    assert m.can_reflect_type(None)
    assert m.can_reflect_type(ta.Any)
    assert m.can_reflect_type(UserId)
    assert not m.can_reflect_type(123)


def test_tuples_unions_optionals_literals_callables_annotated() -> None:
    m = rfl.MirrorImpl()

    # Fixed vs variadic tuples
    t_fixed = m.reflect_type(tuple[int, str])
    assert isinstance(t_fixed, rfl.TupleType)
    assert [rfl.type_str(x) for x in t_fixed.items] == ['builtins.int', 'builtins.str']

    t_empty = m.reflect_type(tuple[()])
    assert isinstance(t_empty, rfl.TupleType)
    assert t_empty.items == ()
    assert str(t_empty) == 'tuple[()]'

    t_var = m.reflect_type(tuple[int, ...])
    assert isinstance(t_var, rfl.Instance)
    assert t_var.type.fullname == 'builtins.tuple'
    assert [rfl.type_str(x) for x in t_var.args] == ['builtins.int']
    assert not rfl.is_same_type(t_fixed, t_var)

    # Unions and optionals
    u = m.reflect_type(int | str | None)
    assert isinstance(u, rfl.UnionType)
    assert u.is_optional
    assert rfl.is_optional(u)
    stripped = rfl.strip_optional(u)
    assert isinstance(stripped, rfl.UnionType)
    assert not rfl.is_optional(stripped)

    opt = m.reflect_type(ta.Optional[int])
    assert rfl.is_optional(opt)
    assert rfl.is_same_type(rfl.strip_optional(opt), m.reflect_type(int))

    # Literals including Enum, bool vs int, None
    lit_one = m.reflect_type(ta.Literal[1])
    lit_true = m.reflect_type(ta.Literal[True])
    assert isinstance(lit_one, rfl.LiteralType)
    assert isinstance(lit_true, rfl.LiteralType)
    assert not rfl.is_same_type(lit_one, lit_true)

    lit_multi = m.reflect_type(ta.Literal['a', 'b', 3, None])
    assert rfl.get_literal_values(lit_multi) == ['a', 'b', 3, None]

    lit_enum = m.reflect_type(ta.Literal[Color.RED])
    assert isinstance(lit_enum, rfl.LiteralType)
    assert lit_enum.value == 'RED'
    assert lit_enum.fallback.type.is_enum
    assert lit_enum.fallback.type.enum_members == ('RED', 'GREEN')
    assert rfl.to_runtime_annotation(lit_enum) == ta.Literal[Color.RED]

    # Callables
    c_pos = m.reflect_type(ta.Callable[[int, str], bool])
    assert isinstance(c_pos, rfl.CallableType)
    assert not c_pos.is_ellipsis_args
    assert len(c_pos.arg_types) == 2
    assert rfl.to_runtime_annotation(c_pos) == cabc.Callable[[int, str], bool]

    c_ell = m.reflect_type(ta.Callable[..., int])
    assert isinstance(c_ell, rfl.CallableType)
    assert c_ell.is_ellipsis_args
    assert rfl.to_runtime_annotation(c_ell) == cabc.Callable[..., int]

    c_ps = m.reflect_type(ta.Callable[P, int])
    assert isinstance(c_ps, rfl.CallableType)
    assert rfl.to_runtime_annotation(c_ps) == cabc.Callable[P, int]

    c_cat = m.reflect_type(ta.Callable[ta.Concatenate[str, P], int])
    assert isinstance(c_cat, rfl.CallableType)
    assert rfl.to_runtime_annotation(c_cat) == cabc.Callable[ta.Concatenate[str, P], int]

    # Annotated, ClassVar, Final, type[T]
    ann_hashable = m.reflect_type(ta.Annotated[int, 'meta'])
    assert isinstance(ann_hashable, rfl.AnnotatedType)
    assert ann_hashable.metadata == ('meta',)
    assert rfl.is_same_type(rfl.get_proper_type(ann_hashable), m.reflect_type(int))
    assert ann_hashable.type_key() == ann_hashable.type_key()

    ann = m.reflect_type(ta.Annotated[int, 'meta', {'unhashable': 1}])
    assert isinstance(ann, rfl.AnnotatedType)
    assert ann.metadata == ('meta', {'unhashable': 1})
    assert rfl.is_same_type(rfl.get_proper_type(ann), m.reflect_type(int))
    assert ann.type_key_or_none() is None
    assert ann.type_key('structural') == m.reflect_type(int).type_key('structural')

    assert rfl.is_same_type(m.reflect_type(ta.ClassVar[int]), m.reflect_type(int))
    assert rfl.is_same_type(m.reflect_type(ta.Final[str]), m.reflect_type(str))

    tt = m.reflect_type(type[int])
    assert isinstance(tt, rfl.TypeType)
    assert rfl.to_runtime_annotation(tt) == type[int]


def test_newtypes_and_type_aliases() -> None:
    m = rfl.MirrorImpl()

    r_uid = m.reflect_type(UserId)
    r_aid = m.reflect_type(AdminId)
    assert isinstance(r_uid, rfl.Instance)
    assert isinstance(r_aid, rfl.Instance)
    assert r_uid.type.new_type_supertype is not None
    assert rfl.is_same_type(r_uid.type.new_type_supertype, m.reflect_type(int))
    assert r_aid.type.new_type_supertype is not None
    assert rfl.is_same_type(r_aid.type.new_type_supertype, r_uid)
    assert not rfl.is_same_type(r_uid, m.reflect_type(int))
    assert not rfl.is_same_type(r_uid, r_aid)
    assert rfl.get_runtime_object(r_uid) is UserId
    assert rfl.get_runtime_type_or_none(r_uid) is None

    # Simple and generic PEP 695 aliases
    r_simple = m.reflect_type(SimpleAlias)
    assert isinstance(r_simple, rfl.TypeAliasType)
    assert not r_simple.is_recursive
    assert rfl.is_same_type(rfl.get_proper_type(r_simple), m.reflect_type(list[int]))
    assert rfl.to_runtime_annotation(r_simple, type_alias_policy='expand') == list[int]
    assert rfl.to_runtime_annotation(r_simple, type_alias_policy='preserve') is SimpleAlias

    r_gen = m.reflect_type(GenericAlias[int])
    assert isinstance(r_gen, rfl.TypeAliasType)
    assert rfl.is_same_type(rfl.get_proper_type(r_gen), m.reflect_type(dict[str, list[int]]))
    assert rfl.to_runtime_annotation(r_gen, type_alias_policy='expand') == dict[str, list[int]]
    assert rfl.to_runtime_annotation(r_gen, type_alias_policy='preserve') == GenericAlias[int]

    r_var = m.reflect_type(VariadicAlias[str, int, bool])
    assert isinstance(r_var, rfl.TypeAliasType)
    assert rfl.is_same_type(rfl.get_proper_type(r_var), m.reflect_type(tuple[str, int, bool]))

    # Recursive and mutually recursive aliases
    r_json = m.reflect_type(JsonValue)
    assert isinstance(r_json, rfl.TypeAliasType)
    assert r_json.is_recursive
    assert r_json.type_key() == m.reflect_type(JsonValue).type_key()
    assert rfl.to_runtime_annotation(r_json) is JsonValue
    with pytest.raises(rfl.RecursiveTypeReflectionError):
        rfl.get_proper_type(r_json)

    r_mut_a = m.reflect_type(MutA)
    assert isinstance(r_mut_a, rfl.TypeAliasType)
    assert r_mut_a.is_recursive
    assert len(rfl.collect_aliases(r_mut_a)) >= 2

    # Distinct local aliases with the same name must get distinct TypeKeys.
    def make_alias(t: type) -> ta.Any:
        type LocalAlias = list[t]  # type: ignore[valid-type]
        return LocalAlias

    a1 = make_alias(int)
    a2 = make_alias(str)
    assert not rfl.is_same_type(m.reflect_type(a1), m.reflect_type(a2))


def test_generic_mro_and_substitution() -> None:
    m = rfl.MirrorImpl()

    class Grand(ta.Generic[K, V]):
        pass

    class Parent(Grand[T, list[T]], ta.Generic[T]):
        pass

    class Child(Parent[int]):
        pass

    class ParamChild(Parent[U], ta.Generic[U]):
        pass

    r_child = m.reflect_type(Child)
    assert isinstance(r_child, rfl.Instance)

    grand_info = m.get_type_info(Grand)
    parent_info = m.get_type_info(Parent)

    mro = rfl.get_mro(r_child)
    assert r_child.mro.by_info[grand_info].instance.type is grand_info
    assert [rfl.type_str(a) for a in mro.by_info[grand_info].args] == ['builtins.int', 'builtins.list[builtins.int]']
    assert [rfl.type_str(a) for a in mro.by_info[parent_info].args] == ['builtins.int']

    # Simulate generic_replaced_field_annotations: a field on Grand annotated as `dict[K, V | None]`
    raw_field = m.reflect_type(dict[K, V | None])  # type: ignore[valid-type]
    assert rfl.has_type_vars(raw_field)
    replaced = mro.by_info[grand_info].substitute_type(raw_field)
    assert not rfl.has_type_vars(replaced)
    assert rfl.is_same_type(replaced, m.reflect_type(dict[int, list[int] | None]))

    # Parameterized subclass: ParamChild[str]
    r_pchild = m.reflect_type(ParamChild[str])
    assert isinstance(r_pchild, rfl.Instance)
    pmro = rfl.get_mro(r_pchild)
    assert [rfl.type_str(a) for a in pmro.by_info[grand_info].args] == ['builtins.str', 'builtins.list[builtins.str]']
    replaced2 = pmro.by_info[grand_info].substitute_type(raw_field)
    assert rfl.is_same_type(replaced2, m.reflect_type(dict[str, list[str] | None]))

    # Union flattening during substitution: T | None with T -> int | str
    r_t_opt = m.reflect_type(T | None)
    r_t = m.reflect_type(T)
    sub_u = rfl.substitute_type(r_t_opt, {r_t: m.reflect_type(int | str)})
    assert isinstance(sub_u, rfl.UnionType)
    assert len(sub_u.items) == 3
    assert rfl.is_same_type(sub_u, m.reflect_type(int | str | None))

    # typeof with __orig_class__
    inst = ParamChild[int]()
    assert rfl.is_same_type(rfl.typeof(inst, mirror=m), m.reflect_type(ParamChild[int]))


def test_visitors_translator_and_queries() -> None:
    m = rfl.MirrorImpl()

    class IntToStrTranslator(rfl.TypeTranslator):
        def visit_instance(self, typ: rfl.Instance) -> rfl.Type:
            if typ.type.fullname == 'builtins.int':
                return m.reflect_type(str)
            return super().visit_instance(typ)

    orig = m.reflect_type(dict[int, list[int | bool]])
    translated = orig.accept(IntToStrTranslator())
    assert rfl.is_same_type(translated, m.reflect_type(dict[str, list[str | bool]]))

    class ContainsBoolQuery(rfl.BoolTypeQuery):
        def __init__(self) -> None:
            super().__init__(rfl.BoolTypeQueryMode.ANY)

        def visit_instance(self, typ: rfl.Instance) -> bool:
            if typ.type.fullname == 'builtins.bool':
                return True
            return super().visit_instance(typ)

    q = ContainsBoolQuery()
    assert orig.accept(q) is True
    q.reset()
    assert m.reflect_type(dict[int, list[str]]).accept(q) is False


def test_forward_refs_substitutor_and_freeze() -> None:
    # Default policy is 'unbound'
    m_unbound = rfl.MirrorImpl()
    ub = m_unbound.reflect_type('MissingType')
    assert isinstance(ub, rfl.UnboundType)
    assert ub.name == 'MissingType'
    assert str(ub) == 'MissingType?'

    # Policy 'raise'
    m_raise = rfl.MirrorImpl(unresolved_forward_ref_policy='raise')
    with pytest.raises(rfl.UnreflectableTypeError):
        m_raise.reflect_type(annotationlib.ForwardRef('MissingType'))

    # Custom resolver
    def resolver(frr: rfl.ForwardRefResolution) -> object:
        if frr.name == 'MyInt':
            return int
        return frr.resolve()

    m_res = rfl.MirrorImpl(forward_ref_resolver=resolver, unresolved_forward_ref_policy='raise')
    fref = annotationlib.ForwardRef('MyInt')
    assert rfl.is_same_type(m_res.reflect_type(list[fref]), m_res.reflect_type(list[int]))  # type: ignore[valid-type]

    # Recursive forward ref guard
    def bad_resolver(frr: rfl.ForwardRefResolution) -> object:
        return frr.name

    m_bad = rfl.MirrorImpl(forward_ref_resolver=bad_resolver, unresolved_forward_ref_policy='unbound')
    with pytest.raises(rfl.UnreflectableTypeError):
        m_bad.reflect_type('Loop')

    # Substitutor (must apply at every level and not loop on self-return)
    class Old:
        pass

    class New:
        pass

    def sub(obj: object) -> object | None:
        if obj is Old:
            return New
        return None

    m_sub = rfl.MirrorImpl(type_reflect_substitutor=sub)
    assert rfl.is_same_type(m_sub.reflect_type(list[Old]), m_sub.reflect_type(list[New]))

    # Freeze + frozen parent chaining
    parent = rfl.MirrorImpl()
    parent.reflect_type(Old)
    parent.freeze()
    assert parent.is_frozen
    # Reflecting a composition of already-known symbols succeeds statelessly.
    assert rfl.is_same_type(parent.reflect_type(list[Old]), parent.reflect_type(list[Old]))
    with pytest.raises(rfl.FrozenMirrorReflectionError):
        parent.reflect_type(New)

    child = rfl.MirrorImpl(parent=parent)
    assert child.reflect_type(Old).type_key() == parent.reflect_type(Old).type_key()
    assert isinstance(child.reflect_type(New), rfl.Instance)


def test_type_keys_canonical_and_cross_mirror() -> None:
    m1 = rfl.MirrorImpl()
    m2 = rfl.MirrorImpl()

    assert m1.reflect_type(int | str).type_key() == m2.reflect_type(str | int).type_key()
    assert m1.reflect_type(dict[str, list[int]]).type_key() == m2.reflect_type(dict[str, list[int]]).type_key()
    assert m1.reflect_type(ta.Literal[1, 'a']).type_key() == m2.reflect_type(ta.Literal['a', 1]).type_key()
    assert m1.reflect_type(ta.Literal[1]).type_key() != m2.reflect_type(ta.Literal[True]).type_key()


def test_type_vars_bounds_constraints_defaults() -> None:
    m = rfl.MirrorImpl()

    TB = ta.TypeVar('TB', bound=int)  # noqa: N806
    TC = ta.TypeVar('TC', int, str)  # noqa: N806
    TD = ta.TypeVar('TD', default=str)  # noqa: N806

    r_bound = m.reflect_type(TB)
    assert isinstance(r_bound, rfl.TypeVarType)
    assert r_bound.variance is rfl.VarianceKind.IN
    assert rfl.is_same_type(r_bound.upper_bound, m.reflect_type(int))

    r_co = m.reflect_type(T_co)
    assert isinstance(r_co, rfl.TypeVarType)
    assert r_co.variance is rfl.VarianceKind.CO

    r_contra = m.reflect_type(T_contra)
    assert isinstance(r_contra, rfl.TypeVarType)
    assert r_contra.variance is rfl.VarianceKind.CONTRA

    r_constr = m.reflect_type(TC)
    assert isinstance(r_constr, rfl.TypeVarType)
    assert len(r_constr.values) == 2

    r_def = m.reflect_type(TD)
    assert isinstance(r_def, rfl.TypeVarType)
    assert rfl.is_same_type(r_def.default, m.reflect_type(str))

    assert rfl.to_runtime_annotation(r_bound) is TB
    assert rfl.to_runtime_annotation(r_bound, type_var_resolver=lambda _: float) is float

    assert rfl.reflect_type(int).type_key() == rfl.global_mirror().reflect_type(int).type_key()
    assert rfl.get_type_info(int).runtime_object is int
    assert rfl.can_reflect_type(list[str])


def test_concurrent_free_threaded_mirror() -> None:
    m = rfl.MirrorImpl()

    class Base(ta.Generic[T]):
        pass

    shared_classes = [
        types.new_class(f'Shared_{i}', (Base[int],))
        for i in range(32)
    ]

    barrier = threading.Barrier(8)

    def worker(tid: int) -> list[rfl.TypeKey]:
        barrier.wait()
        out: list[rfl.TypeKey] = []
        local_cls = types.new_class(f'Local_{tid}', (Base[str],))
        for _ in range(3):
            for cls in shared_classes:
                rt = m.reflect_type(cls)
                assert isinstance(rt, rfl.Instance)
                base_args = rfl.get_base_args(rt, m.get_type_info(Base))
                assert base_args is not None
                assert len(base_args) == 1
                assert rfl.type_str(base_args[0]) == 'builtins.int'
                out.append(rt.type_key())
            lrt = m.reflect_type(list[local_cls])  # type: ignore[valid-type]
            assert isinstance(lrt, rfl.Instance)
            assert isinstance(m.reflect_type(JsonValue), rfl.TypeAliasType)
            assert m.reflect_type(GenericAlias[int]).type_key() == m.reflect_type(GenericAlias[int]).type_key()
        return out

    with concurrent.futures.ThreadPoolExecutor(max_workers=8) as ex:
        results = list(ex.map(worker, range(8)))

    for r in results[1:]:
        assert r == results[0]
