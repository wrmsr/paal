# ruff: noqa: SLF001
import annotationlib
import collections.abc as cabc
import concurrent.futures
import enum
import threading
import typing as ta

import pytest

from ... import dataclasses as dc
from ... import reflect as rfl
from ..keys import ALPHA_STRUCTURAL_TYPE_KEY
from ..keys import ALPHA_TYPE_KEY
from ..keys import STRUCTURAL_TYPE_KEY
from ..keys import TYPE_KEY
from ..keys import TypeKey
from ..keys import TypeKeyPolicy
from ..keys import get_type_key_policy
from ..keys import is_same_type
from ..keys import make_type_key_not_implemented_exception
from ..keys import type_key
from ..keys import type_key_or_none
from ..keys import type_key_policy_display


##


class Color(enum.Enum):
    RED = 1
    BLUE = 2


UserId = ta.NewType('UserId', int)
AdminId = ta.NewType('AdminId', UserId)
AccountId = ta.NewType('AccountId', int)
Mode = ta.NewType('Mode', ta.Literal['a', 'b'])  # type: ignore[valid-newtype]
OtherMode = ta.NewType('OtherMode', ta.Literal['a', 'b'])  # type: ignore[valid-newtype]

type SimpleIntList = list[int]
type OtherIntList = list[int]
type NumUnion = int | float
type RecursiveList = list[RecursiveList]
type Jsonish = None | bool | int | str | list[Jsonish] | dict[str, Jsonish]
type MutLeft = list[MutRight]
type MutRight = dict[str, MutLeft]


def _make_info(fullname: str) -> rfl.TypeInfo:
    return rfl.TypeInfo(fullname.rsplit('.', 1)[-1], fullname)


def _make_instance(info: rfl.TypeInfo, args: ta.Sequence[rfl.Type] = ()) -> rfl.Instance:
    return rfl.Instance(info, tuple(args))


def _make_tvar(name: str, raw_id: int, namespace: str = '') -> rfl.TypeVarType:
    obj_type = _make_instance(_make_info('builtins.object'))
    return rfl.TypeVarType(
        name,
        name,
        rfl.TypeVarId(raw_id, namespace),
        obj_type,
        rfl.any_type(),
    )


##


def test_no_tuple_type_key_api_exists() -> None:
    assert not hasattr(rfl, 'TupleTypeKey')
    assert not hasattr(rfl, 'tuple_type_key')
    assert not hasattr(rfl, 'tuple_type_key_or_none')


def test_readable_string_keys_for_all_supported_nodes() -> None:
    int_t = _make_instance(_make_info('builtins.int'))
    str_t = _make_instance(_make_info('builtins.str'))
    bool_t = _make_instance(_make_info('builtins.bool'))
    float_t = _make_instance(_make_info('builtins.float'))
    bytes_t = _make_instance(_make_info('builtins.bytes'))
    none_info_t = _make_instance(_make_info('builtins.NoneType'))
    tuple_fb = _make_instance(_make_info('builtins.tuple'), (rfl.any_type(),))
    callable_fb = _make_instance(_make_info('collections.abc.Callable'), (rfl.any_type(),))
    obj_t = _make_instance(_make_info('builtins.object'))

    p_spec = rfl.ParamSpecType('P', 'P', rfl.TypeVarId(2), obj_t, rfl.any_type())
    tvt = rfl.TypeVarTupleType('Ts', 'Ts', rfl.TypeVarId(3), obj_t, rfl.any_type(), tuple_fb)
    scoped_tv = _make_tvar('T', 4, namespace='scope')
    marker = object()

    cases: list[tuple[rfl.Type, object]] = [
        (rfl.any_type(), 'Any'),
        (rfl.uninhabited_type(), 'Never'),
        (rfl.none_type(), 'None'),
        (int_t, "Instance['builtins.int']"),
        (_make_instance(_make_info('builtins.list'), (int_t,)), "Instance['builtins.list',Instance['builtins.int']]"),
        (rfl.AnnotatedType(int_t, ('cfg',)), ("Annotated[Instance['builtins.int'],$]", ('cfg',))),
        (_make_tvar('T', 1), 'TypeVar[1]'),
        (scoped_tv, "TypeVar[4,namespace,'scope']"),
        (p_spec, 'ParamSpec[2]'),
        (tvt, 'TypeVarTuple[3]'),
        (rfl.UnboundType('Box', (int_t,)), "Unbound['Box',Instance['builtins.int']]"),
        (
            rfl.UnboundType('Box', (int_t,), runtime_object=marker),
            ("Unbound['Box',$,Instance['builtins.int']]", marker),
        ),
        (rfl.UnpackType(tuple_fb), "Unpack[Instance['builtins.tuple',Any]]"),
        (rfl.TypeType(int_t), "Type[Instance['builtins.int']]"),
        (
            rfl.TupleType((), tuple_fb),
            "Tuple[fallback[Instance['builtins.tuple',Any]]]",
        ),
        (
            rfl.TupleType((int_t, str_t), tuple_fb),
            "Tuple[Instance['builtins.int'],Instance['builtins.str'],fallback[Instance['builtins.tuple',Any]]]",
        ),
        (
            rfl.LiteralType(None, none_info_t),
            "Literal[None:,Instance['builtins.NoneType']]",
        ),
        (
            rfl.LiteralType(True, bool_t),
            "Literal[bool:True,Instance['builtins.bool']]",
        ),
        (
            rfl.LiteralType(42, int_t),
            "Literal[int:42,Instance['builtins.int']]",
        ),
        (
            rfl.LiteralType(1.5, float_t),
            "Literal[float:1.5,Instance['builtins.float']]",
        ),
        (
            rfl.LiteralType(float('nan'), float_t),
            "Literal[float:nan,Instance['builtins.float']]",
        ),
        (
            rfl.LiteralType('x', str_t),
            "Literal[str:'x',Instance['builtins.str']]",
        ),
        (
            rfl.LiteralType(b'ab', bytes_t),
            "Literal[bytes:b'ab',Instance['builtins.bytes']]",
        ),
        (
            rfl.UnionType((str_t, int_t)),
            "Union[Instance['builtins.int'],Instance['builtins.str']]",
        ),
        (
            rfl.CallableType((int_t,), (rfl.ArgKind.POS,), (None,), str_t, callable_fb),
            (
                "Callable[Instance['builtins.int'],kinds[POS],names[None],"
                "return[Instance['builtins.str']],"
                "fallback[Instance['collections.abc.Callable',Any]]]"
            ),
        ),
        (
            rfl.CallableType(
                (int_t,),
                (rfl.ArgKind.NAMED,),
                ('x',),
                str_t,
                callable_fb,
                variables=(p_spec,),
                is_ellipsis_args=True,
            ),
            (
                "Callable[Instance['builtins.int'],kinds[NAMED],names['x'],"
                "return[Instance['builtins.str']],"
                "fallback[Instance['collections.abc.Callable',Any]],"
                'vars[ParamSpec[2]],ellipsis]'
            ),
        ),
    ]

    for typ, expected in cases:
        assert type_key(typ) == expected


def test_reflected_common_combinations_and_cross_mirror() -> None:
    m1 = rfl.MirrorImpl()
    m2 = rfl.MirrorImpl()

    assert type_key(m1.reflect_type(list[int])) == "Instance['builtins.list',Instance['builtins.int']]"
    assert type_key(m1.reflect_type(dict[str, int])) == (
        "Instance['builtins.dict',Instance['builtins.str'],Instance['builtins.int']]"
    )
    assert type_key(m1.reflect_type(cabc.Mapping[str, cabc.Sequence[int]])) == (
        "Instance['collections.abc.Mapping',Instance['builtins.str'],"
        "Instance['collections.abc.Sequence',Instance['builtins.int']]]"
    )
    assert type_key(m1.reflect_type(ta.Literal['x', 'y'])) == (
        "Union[Literal[str:'x',Instance['builtins.str']],Literal[str:'y',Instance['builtins.str']]]"
    )
    assert type_key(m1.reflect_type(ta.Annotated[int, 'cfg'])) == (
        "Annotated[Instance['builtins.int'],$]",
        ('cfg',),
    )

    assert type_key(m1.reflect_type(int | str)) == type_key(m2.reflect_type(str | int))
    assert type_key(m1.reflect_type(SimpleIntList)) == type_key(m2.reflect_type(SimpleIntList))
    assert type_key(m1.reflect_type(SimpleIntList)) != type_key(m1.reflect_type(OtherIntList))
    assert type_key(m1.reflect_type(ta.Literal[Color.RED])) != type_key(m1.reflect_type(ta.Literal['RED']))


def test_union_sorting_deduplication_flattening_and_collapse() -> None:
    bool_t = _make_instance(_make_info('builtins.bool'))
    int_t = _make_instance(_make_info('builtins.int'))
    float_t = _make_instance(_make_info('builtins.float'))
    str_t = _make_instance(_make_info('builtins.str'))
    bytes_t = _make_instance(_make_info('builtins.bytes'))
    none_info_t = _make_instance(_make_info('builtins.NoneType'))

    # Explicit scalar literal kind order: None < bool < int < float < str < bytes
    lit_union = rfl.UnionType((
        rfl.LiteralType(b'ab', bytes_t),
        rfl.LiteralType('x', str_t),
        rfl.LiteralType(1.5, float_t),
        rfl.LiteralType(2, int_t),
        rfl.LiteralType(1, int_t),
        rfl.LiteralType(True, bool_t),
        rfl.LiteralType(None, none_info_t),
    ))
    assert type_key(lit_union) == (
        "Union[Literal[None:,Instance['builtins.NoneType']],"
        "Literal[bool:True,Instance['builtins.bool']],"
        "Literal[int:1,Instance['builtins.int']],"
        "Literal[int:2,Instance['builtins.int']],"
        "Literal[float:1.5,Instance['builtins.float']],"
        "Literal[str:'x',Instance['builtins.str']],"
        "Literal[bytes:b'ab',Instance['builtins.bytes']]]"
    )

    # Literal[None] != NoneType; Literal[True] != Literal[1]; Literal[nan] == Literal[nan]
    assert type_key(rfl.LiteralType(None, none_info_t)) != type_key(rfl.none_type())
    assert type_key(rfl.LiteralType(True, bool_t)) != type_key(rfl.LiteralType(1, int_t))
    assert type_key(rfl.LiteralType(float('nan'), float_t)) == type_key(rfl.LiteralType(float('nan'), float_t))

    # Deduplication & 1-element collapse
    assert type_key(rfl.UnionType((int_t,))) == type_key(int_t)
    assert type_key(rfl.UnionType((int_t, int_t))) == type_key(int_t)
    assert type_key(rfl.UnionType((str_t, int_t, str_t, int_t))) == type_key(rfl.UnionType((int_t, str_t)))

    # Nested union flattening + dedup
    nested = rfl.UnionType((rfl.UnionType((str_t, int_t)), bool_t, int_t))
    flat = rfl.UnionType((bool_t, int_t, str_t))
    assert type_key(nested) == type_key(flat)

    # Alias expanding to a union flattens & deduplicates under discard_alias_identity=True
    m = rfl.MirrorImpl()
    assert type_key(m.reflect_type(NumUnion | str | int), 'structural') == (
        type_key(m.reflect_type(int | float | str), 'structural')
    )

    # Stripping Annotated metadata collapses duplicate union members to a single type
    dup_ann = rfl.UnionType((
        rfl.AnnotatedType(int_t, ('a',)),
        rfl.AnnotatedType(int_t, ('b',)),
    ))
    assert type_key(dup_ann, TypeKeyPolicy(exclude_annotated_metadata=True)) == type_key(int_t)

    # Discarding NewType identity collapses union with supertype
    uid_t = m.reflect_type(UserId)
    assert type_key(rfl.UnionType((uid_t, m.reflect_type(int))), TypeKeyPolicy(discard_newtype_identity=True)) == (
        type_key(m.reflect_type(int))
    )


def test_opaque_refs_buckets_dedup_and_composition() -> None:
    @dc.dataclass(frozen=True, slots=True)
    class Token:
        value: int

    int_t = _make_instance(_make_info('builtins.int'))
    str_t = _make_instance(_make_info('builtins.str'))
    tuple_t = _make_instance(_make_info('builtins.tuple'))
    frozenset_t = _make_instance(_make_info('builtins.frozenset'))
    tuple_fb = _make_instance(_make_info('builtins.tuple'), (rfl.any_type(),))

    # Value equality on opaque refs
    assert type_key(rfl.AnnotatedType(int_t, (Token(1),))) == type_key(rfl.AnnotatedType(int_t, (Token(1),)))
    assert type_key(rfl.AnnotatedType(int_t, (Token(1),))) != type_key(rfl.AnnotatedType(int_t, (Token(2),)))

    # Multi-ref positional composition in TupleType
    pair_ab = rfl.TupleType((rfl.AnnotatedType(int_t, ('a',)), rfl.AnnotatedType(str_t, ('b',))), tuple_fb)
    pair_ba = rfl.TupleType((rfl.AnnotatedType(int_t, ('b',)), rfl.AnnotatedType(str_t, ('a',))), tuple_fb)
    assert type_key(pair_ab) == (
        (
            "Tuple[Annotated[Instance['builtins.int'],$],Annotated[Instance['builtins.str'],$],"
            "fallback[Instance['builtins.tuple',Any]]]"
        ),
        ('a',),
        ('b',),
    )
    assert type_key(pair_ab) != type_key(pair_ba)

    # Order-insensitive opaque union bucket
    left = rfl.UnionType((
        rfl.AnnotatedType(tuple_t, ((1.5,),)),
        rfl.AnnotatedType(tuple_t, ((2.5,),)),
    ))
    right = rfl.UnionType((
        rfl.AnnotatedType(tuple_t, ((2.5,),)),
        rfl.AnnotatedType(tuple_t, ((1.5,),)),
    ))
    expected_bucket = frozenset({
        ("Annotated[Instance['builtins.tuple'],$]", ((1.5,),)),
        ("Annotated[Instance['builtins.tuple'],$]", ((2.5,),)),
    })
    assert type_key(left) == type_key(right) == ('Union[Opaque[$]]', expected_bucket)

    # Deduplicating identical opaque members collapses to the single member
    dup_opaque = rfl.UnionType((
        rfl.AnnotatedType(tuple_t, ((1.5,),)),
        rfl.AnnotatedType(tuple_t, ((1.5,),)),
    ))
    assert type_key(dup_opaque) == type_key(rfl.AnnotatedType(tuple_t, ((1.5,),)))

    # Mixed stringable + opaque union buckets only opaque members
    mixed = rfl.UnionType((
        rfl.AnnotatedType(tuple_t, ((1.5,),)),
        rfl.LiteralType(1, int_t),
        rfl.none_type(),
    ))
    assert type_key(mixed) == (
        "Union[Literal[int:1,Instance['builtins.int']],None,Opaque[$]]",
        frozenset({("Annotated[Instance['builtins.tuple'],$]", ((1.5,),))}),
    )

    # Nested unions containing opaque members flatten into a single Opaque bucket
    nested_opaque = rfl.UnionType((
        rfl.UnionType((rfl.AnnotatedType(tuple_t, ((1.5,),)), str_t)),
        rfl.UnionType((rfl.AnnotatedType(tuple_t, ((2.5,),)), int_t, rfl.AnnotatedType(tuple_t, ((1.5,),)))),
    ))
    assert type_key(nested_opaque) == (
        "Union[Instance['builtins.int'],Instance['builtins.str'],Opaque[$]]",
        expected_bucket,
    )

    # Opaque union bucket cannot collide with Annotated[frozenset, ...]
    annotated_fset = rfl.AnnotatedType(frozenset_t, (expected_bucket,))
    assert type_key(left) != type_key(annotated_fset)

    # Unhashable metadata fails closed by default, succeeds when excluded
    unhashable = rfl.AnnotatedType(int_t, ([1],))
    assert type_key_or_none(unhashable) is None
    with pytest.raises(rfl.ReflectionTypeError, match='Type key is not implemented'):
        type_key(unhashable)
    assert type_key(unhashable, 'structural') == "Instance['builtins.int']"
    assert type_key(unhashable, 'alpha_structural') == "Instance['builtins.int']"


def test_alpha_equivalence_and_policy_knobs() -> None:
    pair_info = _make_info('Pair')
    callable_fb = _make_instance(_make_info('collections.abc.Callable'), (rfl.any_type(),))
    obj_t = _make_instance(_make_info('builtins.object'))
    tuple_fb = _make_instance(_make_info('builtins.tuple'), (rfl.any_type(),))

    t1 = _make_tvar('T', 1)
    u2 = _make_tvar('U', 2)
    v3 = _make_tvar('V', 3)

    assert type_key(t1) == type_key(_make_tvar('Other', 1))
    assert type_key(t1) != type_key(u2)
    assert type_key(t1, 'alpha') == type_key(u2, 'alpha') == 'AlphaTypeVar[0]'

    # Repeated positions preserved under alpha
    assert type_key(_make_instance(pair_info, (t1, t1)), 'alpha') == (
        type_key(_make_instance(pair_info, (u2, u2)), 'alpha')
    )
    assert type_key(_make_instance(pair_info, (t1, t1)), 'alpha') != (
        type_key(_make_instance(pair_info, (u2, v3)), 'alpha')
    )

    # ParamSpec & TypeVarTuple alpha canonicalization
    p1 = rfl.ParamSpecType('P', 'P', rfl.TypeVarId(1), obj_t, rfl.any_type())
    p2 = rfl.ParamSpecType('Q', 'Q', rfl.TypeVarId(2), obj_t, rfl.any_type())
    assert type_key(p1, 'alpha') == type_key(p2, 'alpha') == 'AlphaParamSpec[0]'

    ts1 = rfl.TypeVarTupleType('Ts', 'Ts', rfl.TypeVarId(1), obj_t, rfl.any_type(), tuple_fb)
    ts2 = rfl.TypeVarTupleType('Us', 'Us', rfl.TypeVarId(2), obj_t, rfl.any_type(), tuple_fb)
    assert type_key(ts1, 'alpha') == type_key(ts2, 'alpha') == 'AlphaTypeVarTuple[0]'

    # Callable alpha equivalence
    c1 = rfl.CallableType((t1,), (rfl.ArgKind.POS,), (None,), t1, callable_fb)
    c2 = rfl.CallableType((u2,), (rfl.ArgKind.POS,), (None,), u2, callable_fb)
    c3 = rfl.CallableType((u2,), (rfl.ArgKind.POS,), (None,), v3, callable_fb)
    assert type_key(c1, 'alpha') == type_key(c2, 'alpha')
    assert type_key(c1, 'alpha') != type_key(c3, 'alpha')

    # Policy display and resolution
    assert get_type_key_policy(None) == TYPE_KEY
    assert get_type_key_policy('alpha') == ALPHA_TYPE_KEY
    assert get_type_key_policy('structural') == STRUCTURAL_TYPE_KEY
    assert get_type_key_policy('alpha_structural') == ALPHA_STRUCTURAL_TYPE_KEY
    assert type_key_policy_display(TYPE_KEY) == 'Type key'
    assert type_key_policy_display(ALPHA_TYPE_KEY) == 'Alpha type key'
    assert type_key_policy_display(STRUCTURAL_TYPE_KEY) == 'Structural type key'
    assert type_key_policy_display(ALPHA_STRUCTURAL_TYPE_KEY) == 'Alpha structural type key'
    custom = TypeKeyPolicy(discard_newtype_identity=True)
    assert type_key_policy_display(custom) == 'Specified type key'
    assert 'Specified type key' in str(make_type_key_not_implemented_exception(rfl.any_type(), custom))

    # NewType identity knob (direct, chained, literal-backed)
    m = rfl.MirrorImpl()
    uid_t = m.reflect_type(UserId)
    aid_t = m.reflect_type(AdminId)
    acc_t = m.reflect_type(AccountId)
    int_t = m.reflect_type(int)
    mode_t = m.reflect_type(Mode)
    other_mode_t = m.reflect_type(OtherMode)
    lit_ab = m.reflect_type(ta.Literal['a', 'b'])

    assert type_key(uid_t) != type_key(int_t)
    assert type_key(uid_t) != type_key(acc_t)
    assert type_key(uid_t, 'structural') != type_key(int_t, 'structural')
    assert type_key(uid_t, custom) == type_key(int_t)
    assert type_key(aid_t, custom) == type_key(int_t)
    assert type_key(acc_t, custom) == type_key(int_t)
    assert type_key(mode_t, custom) == type_key(lit_ab)
    assert type_key(other_mode_t, custom) == type_key(lit_ab)

    # Forward-ref identity knob
    fref1 = annotationlib.ForwardRef('Missing')
    fref2 = annotationlib.ForwardRef('Missing')
    fref_other = annotationlib.ForwardRef('Missing', module='other')
    ub1 = rfl.UnboundType('Missing', runtime_object=fref1)
    ub2 = rfl.UnboundType('Missing', runtime_object=fref2)
    ub_other = rfl.UnboundType('Missing', runtime_object=fref_other)
    ub_none = rfl.UnboundType('Missing')

    assert type_key(ub1) == ("Unbound['Missing',$]", fref1)
    assert type_key(ub1) == type_key(ub2)
    assert type_key(ub1) != type_key(ub_other)
    assert type_key(ub1, 'structural') == "Unbound['Missing']"
    assert type_key(ub1, 'structural') == type_key(ub_other, 'structural') == type_key(ub_none)

    # Composing knobs independently
    alias = rfl.TypeAlias('UserAlias', uid_t, runtime_object=object())
    wrapped = rfl.AnnotatedType(rfl.TypeAliasType(alias), ('cfg',))
    combo = TypeKeyPolicy(
        exclude_annotated_metadata=False,
        discard_alias_identity=True,
        discard_newtype_identity=True,
    )
    assert type_key(wrapped, combo) == ("Annotated[Instance['builtins.int'],$]", ('cfg',))
    assert type_key(wrapped, combo) != type_key(wrapped, dc.replace(combo, exclude_annotated_metadata=True))
    assert type_key(wrapped, combo) != type_key(wrapped, dc.replace(combo, discard_alias_identity=False))
    assert type_key(wrapped, combo) != type_key(wrapped, dc.replace(combo, discard_newtype_identity=False))
    assert is_same_type(wrapped, int_t, dc.replace(combo, exclude_annotated_metadata=True))


def test_recursive_and_mutually_recursive_aliases() -> None:
    list_info = _make_info('builtins.list')
    dict_info = _make_info('builtins.dict')
    tuple_info = _make_info('builtins.tuple')
    int_t = _make_instance(_make_info('builtins.int'))
    str_t = _make_instance(_make_info('builtins.str'))

    # Direct recursive alias
    direct = rfl.TypeAlias('Direct', rfl.any_type())
    direct_t = rfl.TypeAliasType(direct)
    direct._target = direct_t
    assert type_key(direct_t) == 'RecursiveAlias[target[AliasRef[0]]]'

    # Reflected recursive alias
    m = rfl.MirrorImpl()
    assert type_key(m.reflect_type(RecursiveList)) == (
        "RecursiveAlias[target[Instance['builtins.list',AliasRef[0]]]]"
    )

    # Recursive aliases ignore names when structurally identical
    left_a = rfl.TypeAlias('LeftA', rfl.any_type())
    left_b = rfl.TypeAlias('LeftB', rfl.any_type())
    right_a = rfl.TypeAlias('RightA', rfl.any_type())
    right_b = rfl.TypeAlias('RightB', rfl.any_type())
    left_a_t = rfl.TypeAliasType(left_a)
    left_b_t = rfl.TypeAliasType(left_b)
    right_a_t = rfl.TypeAliasType(right_a)
    right_b_t = rfl.TypeAliasType(right_b)
    left_a._target = _make_instance(list_info, (left_b_t,))
    left_b._target = _make_instance(dict_info, (str_t, left_a_t))
    right_a._target = _make_instance(list_info, (right_b_t,))
    right_b._target = _make_instance(dict_info, (str_t, right_a_t))

    assert type_key(left_a_t) == type_key(right_a_t)
    assert type_key(left_b_t) == type_key(right_b_t)
    assert type_key(left_a_t) != type_key(left_b_t)
    assert type_key(m.reflect_type(MutLeft)) == type_key(left_a_t)

    # Parameterized recursive alias substitutes backref args
    tv = _make_tvar('T', 1)
    param_alias = rfl.TypeAlias('ParamNode', rfl.any_type(), alias_tvars=(tv,))
    param_alias._target = _make_instance(list_info, (rfl.TypeAliasType(param_alias, (tv,)),))
    int_pa = rfl.TypeAliasType(param_alias, (int_t,))
    str_pa = rfl.TypeAliasType(param_alias, (str_t,))
    assert type_key(int_pa) == (
        "RecursiveAlias[args[Instance['builtins.int']],"
        "target[Instance['builtins.list',AliasRef[0,Instance['builtins.int']]]]]"
    )
    assert type_key(int_pa) != type_key(str_pa)

    # Alpha equivalence across parameterized recursive aliases
    tv_u = _make_tvar('U', 2)
    other_param = rfl.TypeAlias('OtherNode', rfl.any_type(), alias_tvars=(tv_u,))
    other_param._target = _make_instance(list_info, (rfl.TypeAliasType(other_param, (tv_u,)),))
    assert type_key(rfl.TypeAliasType(param_alias, (tv,))) != type_key(rfl.TypeAliasType(other_param, (tv_u,)))
    assert type_key(rfl.TypeAliasType(param_alias, (tv,)), 'alpha') == (
        type_key(rfl.TypeAliasType(other_param, (tv_u,)), 'alpha')
    )

    # Structural canonicalization of unrolled recursive aliases (1 and 2 unrollings, nested, dupes)
    node = rfl.TypeAlias('Node', rfl.any_type())
    node_t = rfl.TypeAliasType(node)
    one_unroll = rfl.UnionType((int_t, _make_instance(list_info, (node_t,))))
    two_unroll = rfl.UnionType((int_t, _make_instance(list_info, (one_unroll,))))
    dup_unroll = rfl.UnionType((int_t, int_t, _make_instance(list_info, (node_t,))))
    node._target = one_unroll

    assert type_key(node_t, 'structural') == type_key(one_unroll, 'structural')
    assert type_key(node_t, 'structural') == type_key(two_unroll, 'structural')
    assert type_key(node_t, 'structural') == type_key(dup_unroll, 'structural')
    assert type_key(_make_instance(tuple_info, (node_t,)), 'structural') == (
        type_key(_make_instance(tuple_info, (two_unroll,)), 'structural')
    )

    # Preserving alias identity disables unrolled canonicalization
    preserve_alias = TypeKeyPolicy(
        structural=True,
        exclude_annotated_metadata=True,
        discard_alias_identity=False,
    )
    assert type_key(node_t, preserve_alias) != type_key(one_unroll, preserve_alias)

    # Alpha-structural with reordered union and repeated type vars
    l_tv = _make_tvar('T', 10)
    r_tv = _make_tvar('U', 20)
    l_rec = rfl.TypeAlias('LRec', rfl.any_type(), alias_tvars=(l_tv,))
    r_rec = rfl.TypeAlias('RRec', rfl.any_type(), alias_tvars=(r_tv,))
    l_rec_t = rfl.TypeAliasType(l_rec, (l_tv,))
    r_rec_t = rfl.TypeAliasType(r_rec, (r_tv,))
    l_rec._target = rfl.UnionType((l_tv, _make_instance(list_info, (l_rec_t,))))
    r_rec._target = rfl.UnionType((_make_instance(list_info, (r_rec_t,)), r_tv))
    assert type_key(l_rec_t, 'structural') != type_key(r_rec_t, 'structural')
    assert type_key(l_rec_t, 'alpha_structural') == type_key(r_rec_t, 'alpha_structural')
    assert type_key(l_rec_t, 'alpha_structural') == type_key(r_rec.target, 'alpha_structural')

    # JSON-like reflected recursive alias
    r_json = m.reflect_type(Jsonish)
    assert isinstance(r_json, rfl.TypeAliasType)
    assert r_json.alias is not None
    assert type_key(r_json, 'structural') == type_key(r_json.alias.target, 'structural')

    # Fail closed on unfixed alias or bad arg count
    assert type_key_or_none(rfl.TypeAliasType(None)) is None
    bad_args = rfl.TypeAliasType(param_alias, (int_t, str_t))
    assert type_key_or_none(bad_args) is None
    assert type_key_or_none(bad_args, 'structural') is None
    with pytest.raises(rfl.ReflectionTypeError, match='not implemented'):
        type_key(bad_args, 'structural')


def test_type_key_caching_and_free_threaded_safety() -> None:
    m = rfl.MirrorImpl()
    typ = m.reflect_type(dict[str, list[int | None]])

    # Default policy caches in _type_key slot without allocating _type_key_cache dict
    k_default = typ.type_key()
    assert typ._type_key == k_default
    assert typ._type_key_cache is None

    # Standard policies populate _type_key_cache lazily and remain thread-safe
    barrier = threading.Barrier(8)

    def worker(_: int) -> tuple[TypeKey, TypeKey, TypeKey, TypeKey]:
        barrier.wait()
        return (
            typ.type_key('default'),
            typ.type_key('alpha'),
            typ.type_key('structural'),
            typ.type_key('alpha_structural'),
        )

    with concurrent.futures.ThreadPoolExecutor(max_workers=8) as ex:
        results = list(ex.map(worker, range(8)))

    assert all(r == results[0] for r in results)
    cache = getattr(typ, '_type_key_cache')
    assert cache is not None
    assert set(cache) == {'alpha', 'structural', 'alpha_structural'}
