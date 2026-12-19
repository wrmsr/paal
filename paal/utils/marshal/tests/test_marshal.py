import collections
import collections.abc as cabc
import concurrent.futures
import datetime
import decimal
import enum
import fractions
import subprocess
import sys
import threading
import typing as ta
import uuid

import pytest

from ... import dataclasses as dc
from ... import marshal as msh
from ... import reflect as rfl
from ...abstract import Abstract
from ...maybes import Maybe
from ...maybes import just
from ...maybes import nothing
from ...tests import futanns


T = ta.TypeVar('T')
K = ta.TypeVar('K')
V = ta.TypeVar('V')

UserId = ta.NewType('UserId', int)
AdminId = ta.NewType('AdminId', UserId)

type SimpleList = list[int]
type PairOf[X] = tuple[X, X]
type RecMap = dict[str, RecMap | None]


class Color(enum.Enum):
    RED = 1
    GREEN = 2


@dc.dataclass(frozen=True)
class TreeNode:
    val: int
    children: tuple[TreeNode, ...] = ()


@msh.set_polymorphic(type_tagging=msh.FieldTypeTagging('kind'), suffix_stripping='required', naming='snake')
class Expr(Abstract):
    pass


@dc.dataclass(frozen=True)
class LitExpr(Expr):
    value: int


@dc.dataclass(frozen=True)
class AddExpr(Expr):
    left: Expr
    right: Expr


##


def test_primitives_bytes_and_options() -> None:
    assert msh.marshal(1, int) == 1
    assert msh.unmarshal(1, int) == 1
    assert msh.marshal(True, bool) is True
    assert msh.unmarshal(False, bool) is False
    assert msh.marshal(1.5, float) == 1.5
    assert msh.unmarshal(2, float) == 2.0
    assert msh.marshal('abc', str) == 'abc'
    assert msh.unmarshal(None, None) is None

    # bool must not pass as int, int must not pass as bool.
    with pytest.raises(TypeError):
        msh.unmarshal(True, int)
    with pytest.raises(TypeError):
        msh.unmarshal(1, bool)

    # bytes / bytearray default to base64, raw_bytes option passes through.
    raw = b'hello\x00world'
    b64 = msh.marshal(raw, bytes)
    assert isinstance(b64, str)
    assert msh.unmarshal(b64, bytes) == raw
    assert msh.unmarshal(b64, bytearray) == bytearray(raw)

    raw_opts = msh.MarshalOptions(raw_bytes=True)
    assert msh.marshal(raw, bytes, options=raw_opts) == raw
    assert msh.unmarshal(raw, bytes, options=raw_opts) == raw
    assert msh.unmarshal(bytearray(raw), bytearray, options=raw_opts) == bytearray(raw)


def test_singular_stdlib_types() -> None:
    # Enum NAME (default) and VALUE modes
    assert msh.marshal(Color.RED, Color) == 'RED'
    assert msh.unmarshal('GREEN', Color) is Color.GREEN

    m_val = msh.new_marshaling(
        first_marshaler_factories=(msh.EnumMarshalerFactory(msh.EnumMode.VALUE),),
        first_unmarshaler_factories=(msh.EnumUnmarshalerFactory(msh.EnumMode.VALUE),),
    )
    assert m_val.marshal(Color.RED, Color) == 1
    assert m_val.unmarshal(2, Color) is Color.GREEN

    # datetime / date / time
    dt = datetime.datetime(2026, 5, 1, 12, 30, 45, tzinfo=datetime.UTC)
    assert msh.unmarshal(msh.marshal(dt, datetime.datetime), datetime.datetime) == dt
    d = datetime.date(2026, 5, 1)
    assert msh.unmarshal(msh.marshal(d, datetime.date), datetime.date) == d
    t = datetime.time(12, 30, 45)
    assert msh.unmarshal(msh.marshal(t, datetime.time), datetime.time) == t
    with pytest.raises(TypeError):
        msh.marshal(dt, datetime.date)

    # Decimal / Fraction / UUID
    dec = decimal.Decimal('123.450')
    assert msh.marshal(dec, decimal.Decimal) == '123.450'
    assert msh.unmarshal('123.450', decimal.Decimal) == dec

    frac = fractions.Fraction(3, 7)
    assert msh.marshal(frac, fractions.Fraction) == '3/7'
    assert msh.unmarshal('3/7', fractions.Fraction) == frac

    u = uuid.UUID('12345678-1234-5678-1234-567812345678')
    assert msh.marshal(u, uuid.UUID) == '12345678-1234-5678-1234-567812345678'
    assert msh.unmarshal('12345678-1234-5678-1234-567812345678', uuid.UUID) == u


def test_composites_aliases_newtypes_unions_containers() -> None:
    # NewType + chained NewType + Annotated
    assert msh.unmarshal(msh.marshal(UserId(5), UserId), UserId) == 5
    assert msh.unmarshal(msh.marshal(AdminId(UserId(9)), AdminId), AdminId) == 9
    assert msh.unmarshal(msh.marshal(42, ta.Annotated[int, 'meta']), ta.Annotated[int, 'meta']) == 42

    # PEP 695 aliases including recursive RecMap
    assert msh.unmarshal(msh.marshal([1, 2, 3], SimpleList), SimpleList) == [1, 2, 3]
    assert msh.unmarshal(msh.marshal((1, 2), PairOf[int]), PairOf[int]) == (1, 2)
    rmap: RecMap = {'a': None, 'b': {'c': None, 'd': {}}}
    assert msh.marshal(rmap, RecMap) == rmap
    assert msh.unmarshal(rmap, RecMap) == rmap

    # Any passes arbitrary JSON-shaped values through; primitive + single non-primitive union works;
    # union of multiple non-primitives without polymorphism raises UnhandledTypeError.
    jval: ta.Any = {'a': [1, True, None, 2.5, 'x', {'nested': [3]}]}
    assert msh.marshal(jval, ta.Any) == jval
    assert msh.unmarshal(jval, ta.Any) == jval
    assert msh.unmarshal(msh.marshal(1, int | list[int]), int | list[int]) == 1
    assert msh.unmarshal(msh.marshal([1, 2], int | list[int]), int | list[int]) == [1, 2]
    with pytest.raises(msh.UnhandledTypeError):
        msh.marshal([1], list[int] | dict[str, int])

    # Optional and Maybe
    assert msh.marshal(None, int | None) is None
    assert msh.unmarshal(None, int | None) is None
    assert msh.unmarshal(7, int | None) == 7

    assert msh.marshal(just(5), Maybe[int]) == [5]
    assert msh.marshal(nothing(), Maybe[int]) == []
    assert msh.unmarshal([5], Maybe[int]) == just(5)
    assert msh.unmarshal([], Maybe[int]) == nothing()

    # Literals and Literal unions
    assert msh.unmarshal(msh.marshal('a', ta.Literal['a', 'b']), ta.Literal['a', 'b']) == 'a'
    with pytest.raises(ValueError, match='not in allowed literals'):
        msh.unmarshal('c', ta.Literal['a', 'b'])
    with pytest.raises(TypeError):
        msh.unmarshal(True, ta.Literal[1])

    lit_u = ta.Literal['auto'] | int
    assert msh.unmarshal(msh.marshal('auto', lit_u), lit_u) == 'auto'
    assert msh.unmarshal(msh.marshal(10, lit_u), lit_u) == 10
    with pytest.raises(ValueError, match='not in allowed literals'):
        msh.unmarshal('bad', lit_u)

    # Primitive unions (including non-primitive member)
    @dc.dataclass(frozen=True)
    class Pt:
        x: int

    pu = str | Pt
    assert msh.unmarshal(msh.marshal('hi', pu), pu) == 'hi'
    assert msh.unmarshal(msh.marshal(Pt(3), pu), pu) == Pt(3)

    dec_u = int | decimal.Decimal
    assert msh.unmarshal(msh.marshal(4, dec_u), dec_u) == 4
    assert msh.unmarshal(msh.marshal(decimal.Decimal('1.25'), dec_u), dec_u) == decimal.Decimal('1.25')

    # Tuples (fixed, empty, variadic)
    assert msh.marshal((1, 'a'), tuple[int, str]) == [1, 'a']
    assert msh.unmarshal([1, 'a'], tuple[int, str]) == (1, 'a')
    assert msh.unmarshal([], tuple[()]) == ()
    assert msh.unmarshal([1, 2, 3], tuple[int, ...]) == (1, 2, 3)
    with pytest.raises(ValueError, match='Expected tuple of length'):
        msh.unmarshal([1], tuple[int, str])

    # Mappings (including Python 3.15 frozendict) & Iterables + MarshalOptions
    assert msh.unmarshal({'a': 1}, frozendict[str, int]) == frozendict({'a': 1})
    assert isinstance(msh.unmarshal({'a': 1}, frozendict[str, int]), frozendict)

    opts = msh.MarshalOptions(sequence_ctor=tuple, mapping_ctor=frozendict, set_ctor=frozenset)
    res_seq = msh.unmarshal([1, 2], cabc.Sequence[int], options=opts)
    assert res_seq == (1, 2) and type(res_seq) is tuple
    res_map = msh.unmarshal({'k': 3}, cabc.Mapping[str, int], options=opts)
    assert res_map == frozendict({'k': 3}) and type(res_map) is frozendict
    res_set = msh.unmarshal([1, 2], cabc.Set[int], options=opts)
    assert res_set == frozenset({1, 2}) and type(res_set) is frozenset

    with pytest.raises(TypeError):
        msh.unmarshal('abc', list[str])


def test_dataclasses_generics_options_and_namedtuples() -> None:
    # Recursive dataclass
    tree = TreeNode(1, (TreeNode(2), TreeNode(3, (TreeNode(4),))))
    raw_tree = msh.marshal(tree, TreeNode)
    assert raw_tree == {'val': 1, 'children': [{'val': 2, 'children': []}, {'val': 3, 'children': [{'val': 4, 'children': []}]}]}  # noqa: E501
    assert msh.unmarshal(raw_tree, TreeNode) == tree

    # Future annotations dataclass & NamedTuple
    fp = futanns.FutPoint(x=3, y='hi')
    assert msh.unmarshal(msh.marshal(fp), futanns.FutPoint) == fp
    fnt = futanns.FutNt(a=1, b='z')
    assert msh.unmarshal(msh.marshal(fnt), futanns.FutNt) == fnt

    UntypedNt = collections.namedtuple('UntypedNt', ['u', 'v'])  # noqa: PYI024
    unt = UntypedNt(10, 'ok')
    assert msh.unmarshal(msh.marshal(unt, UntypedNt), UntypedNt) == unt

    # Generic dataclass inheritance + parameterized alias
    @dc.dataclass(frozen=True)
    class Grand(ta.Generic[K, V]):
        mapping: dict[K, V]

    @dc.dataclass(frozen=True)
    class Parent(Grand[T, list[T]], ta.Generic[T]):
        head: T

    @dc.dataclass(frozen=True)
    class Child(Parent[int]):
        label: str

    ch = Child(mapping={1: [10, 20]}, head=1, label='ok')
    raw_ch = msh.marshal(ch, Child)
    assert raw_ch == {'mapping': {1: [10, 20]}, 'head': 1, 'label': 'ok'}
    assert msh.unmarshal(raw_ch, Child) == ch

    # Direct parameterized generic alias
    p_str = Parent[str](mapping={'a': ['x', 'y']}, head='a')
    assert msh.unmarshal(msh.marshal(p_str, Parent[str]), Parent[str]) == p_str

    # init=False field is skipped cleanly by default
    @dc.dataclass(frozen=True)
    class WithCached:
        x: int
        doubled: int = dc.field(init=False)

        def __post_init__(self) -> None:
            object.__setattr__(self, 'doubled', self.x * 2)

    wc = WithCached(5)
    assert msh.marshal(wc) == {'x': 5}
    assert msh.unmarshal({'x': 5}, WithCached) == wc

    # Rich object & field options: naming, alts, omit_if, default (even unhashable), embed, specials, unwrap
    @dc.dataclass(frozen=True)
    class Inner:
        a: int
        b: str

    @msh.update_object_options(
        field_naming='lower_camel',
        unknown_field='extras',
        source_field='raw_src',
    )
    @msh.update_field_options('my_flag', alts=('flag_old',))
    @dc.dataclass(frozen=True)
    class RichObj:
        my_flag: bool
        opt_note: str | None = dc.field(default=None) | msh.dc_field_options(omit_if=lambda v: v is None)
        tags: list[str] = dc.field(default_factory=list) | msh.dc_field_options(default=just(['dfl']))
        nested: Inner = dc.field(default_factory=lambda: Inner(1, 's')) | msh.dc_field_options(embed=True)
        secret: str = dc.field(default='shh') | msh.dc_field_options(no_marshal=True, no_unmarshal=True)
        extras: dict[str, ta.Any] = dc.field(default_factory=dict)
        raw_src: ta.Any = dc.field(default=None, compare=False)

    ro = RichObj(my_flag=True, nested=Inner(7, 'q'), extras={'extraKey': 99})
    raw_ro = msh.marshal(ro, RichObj)
    assert raw_ro == {'myFlag': True, 'tags': [], 'nested_a': 7, 'nested_b': 'q', 'extraKey': 99}
    u_ro = msh.unmarshal({'flag_old': True, 'nested_a': 7, 'nested_b': 'q', 'extraKey': 99}, RichObj)
    assert u_ro.my_flag is True
    assert u_ro.tags == ['dfl']
    assert u_ro.nested == Inner(7, 'q')
    assert u_ro.extras == {'extraKey': 99}
    assert u_ro.raw_src == {'flag_old': True, 'nested_a': 7, 'nested_b': 'q', 'extraKey': 99}

    # unwrap_if_single_field
    @msh.update_object_options(unwrap_if_single_field=True)
    @dc.dataclass(frozen=True)
    class Boxed:
        value: int

    assert msh.marshal(Boxed(11), Boxed) == 11
    assert msh.unmarshal(11, Boxed) == Boxed(11)

    # set_marshal_via / set_unmarshal_via
    @msh.set_marshal_via(msh.FuncMarshaler(lambda _ctx, o: f'C:{o.n}'))
    @msh.set_unmarshal_via(msh.FuncUnmarshaler(lambda _ctx, v: CustomVia(int(str(v).removeprefix('C:')))))
    @dc.dataclass(frozen=True)
    class CustomVia:
        n: int

    assert msh.marshal(CustomVia(12), CustomVia) == 'C:12'
    assert msh.unmarshal('C:12', CustomVia) == CustomVia(12)


def test_polymorphism_explicit_opt_in_and_variants() -> None:
    # Plain Abstract class without @set_polymorphic MUST NOT auto-discover subclasses!
    class PlainAbstract(Abstract):
        pass

    @dc.dataclass(frozen=True)
    class PlainSub(PlainAbstract):
        x: int

    with pytest.raises(msh.UnhandledTypeError):
        msh.marshal(PlainSub(1), PlainAbstract)

    # Recursive polymorphic AST with FieldTypeTagging + suffix_stripping + naming
    expr: Expr = AddExpr(LitExpr(1), AddExpr(LitExpr(2), LitExpr(3)))
    raw_expr = msh.marshal(expr, Expr)
    assert raw_expr == {
        'kind': 'add',
        'left': {'kind': 'lit', 'value': 1},
        'right': {
            'kind': 'add',
            'left': {'kind': 'lit', 'value': 2},
            'right': {'kind': 'lit', 'value': 3},
        },
    }
    assert msh.unmarshal(raw_expr, Expr) == expr

    # WrapperTypeTagging + union of subtypes + DisjointPolymorphism
    @msh.set_polymorphic(type_tagging='wrapper', suffix_stripping='if_all', naming='snake')
    class Animal(Abstract):
        pass

    @dc.dataclass(frozen=True)
    class DogAnimal(Animal):
        bark: str

    @dc.dataclass(frozen=True)
    class CatAnimal(Animal):
        meow: str

    @msh.set_polymorphic(type_tagging='wrapper', naming='snake')
    class Vehicle(Abstract):
        pass

    @dc.dataclass(frozen=True)
    class Bike(Vehicle):
        gears: int

    assert msh.marshal(DogAnimal('woof'), Animal) == {'dog': {'bark': 'woof'}}
    assert msh.unmarshal({'cat': {'meow': 'nya'}}, Animal) == CatAnimal('nya')

    # Single-root union subset
    assert msh.unmarshal(msh.marshal(DogAnimal('hi'), DogAnimal | CatAnimal), DogAnimal | CatAnimal) == DogAnimal('hi')

    # Disjoint multi-root union
    mixed_ty = Animal | Bike
    assert msh.marshal(DogAnimal('w'), mixed_ty) == {'dog': {'bark': 'w'}}
    assert msh.marshal(Bike(21), mixed_ty) == {'bike': {'gears': 21}}
    assert msh.unmarshal({'bike': {'gears': 21}}, mixed_ty) == Bike(21)
    assert msh.unmarshal({'dog': {'bark': 'w'}}, mixed_ty) == DogAnimal('w')
    with pytest.raises(msh.PolymorphismTagError):
        msh.unmarshal({'unknown': {}}, mixed_ty)


def test_isolated_marshaling_footprint_invalidation_and_reflect_override() -> None:
    @msh.set_polymorphic(source='configs')
    class Plugin(Abstract):
        pass

    @dc.dataclass(frozen=True)
    class PlugA(Plugin):
        a: int

    @dc.dataclass(frozen=True)
    class PlugB(Plugin):
        b: str

    @dc.dataclass(frozen=True)
    class Unrelated:
        my_field: int

    # Two isolated marshaling instances with independent registries
    m1 = msh.new_marshaling()
    m2 = msh.new_marshaling()

    m1.config_registry.update(None, msh.CasingNaming('camel'))
    m2.config_registry.update(None, msh.CasingNaming('kebab'))

    assert m1.marshal(Unrelated(1), Unrelated) == {'MyField': 1}
    assert m2.marshal(Unrelated(1), Unrelated) == {'my-field': 1}

    # Footprint-keyed invalidation: late SubtypeConfig invalidates Plugin handler without clearing Unrelated!
    m1.config_registry.update(Plugin, msh.SubtypeConfig(PlugA, tag='pa', alts=('pa_old',)))
    assert m1.marshal(PlugA(1), Plugin) == {'pa': {'A': 1}}
    assert m1.unmarshal({'pa_old': {'A': 2}}, Plugin) == PlugA(2)

    with pytest.raises(msh.PolymorphismSubtypeError):
        m1.marshal(PlugB('x'), Plugin)

    # Register PlugB late -> Plugin handler automatically invalidates and rebuilds!
    m1.config_registry.update(Plugin, msh.SubtypeConfig(PlugB, tag='pb'))
    assert m1.marshal(PlugB('x'), Plugin) == {'pb': {'B': 'x'}}
    assert m1.unmarshal({'pb': {'B': 'y'}}, Plugin) == PlugB('y')

    # m2 still doesn't see m1's configs.
    with pytest.raises(msh.PolymorphismSubtypeError):
        m2.marshal(PlugA(1), Plugin)

    # LazyInit + seal() + copy()
    ran: list[int] = []

    def _lazy_init(reg: msh.ConfigRegistry) -> None:
        ran.append(1)
        reg.update(None, msh.CasingNaming('upper_snake'))

    cr = msh.ConfigRegistry()
    cr.update(None, msh.LazyInit(_lazy_init))
    m_lazy = msh.new_marshaling(config_registry=cr)
    assert ran == []
    assert m_lazy.marshal(Unrelated(3), Unrelated) == {'MY_FIELD': 3}
    assert ran == [1]

    cr.seal()
    assert cr.is_sealed()
    with pytest.raises(msh.ConfigRegistrySealedError):
        cr.update(None, msh.CasingNaming('snake'), mode='override')
    cr_copy = cr.copy()
    assert not cr_copy.is_sealed()
    cr_copy.update(None, msh.CasingNaming('snake'), mode='override')

    # ReflectOverride + flush()
    class AbstractTarget:
        pass

    @dc.dataclass(frozen=True)
    class ConcreteTarget:
        v: int

    m_ovr = msh.new_marshaling()
    m_ovr.config_registry.update(AbstractTarget, msh.ReflectOverride(ConcreteTarget))
    assert m_ovr.unmarshal({'v': 7}, AbstractTarget) == ConcreteTarget(7)
    m_ovr.get_runtime().flush()
    assert m_ovr.unmarshal({'v': 8}, AbstractTarget) == ConcreteTarget(8)

    # Forbidden, Const, Nop, Multi, and Filtered factories
    m_forb = msh.new_marshaling(
        first_marshaler_factories=(
            msh.MultiMarshalerFactory((
                msh.FilteredMarshalerFactory(
                    lambda _ctx, spec: isinstance(spec, rfl.Type) and rfl.get_runtime_object_or_none(spec) is int,
                    msh.TypeMapMarshalerFactory({int: msh.FORBIDDEN_MARSHALER_UNMARSHALER}),
                ),
                msh.TypeMapMarshalerFactory({
                    float: msh.ConstMarshalerUnmarshaler(99),
                    str: msh.NOP_MARSHALER_UNMARSHALER,
                }),
            )),
        ),
        first_unmarshaler_factories=(
            msh.MultiUnmarshalerFactory((
                msh.FilteredUnmarshalerFactory(
                    lambda _ctx, spec: isinstance(spec, rfl.Type) and rfl.get_runtime_object_or_none(spec) is int,
                    msh.TypeMapUnmarshalerFactory({int: msh.FORBIDDEN_MARSHALER_UNMARSHALER}),
                ),
                msh.TypeMapUnmarshalerFactory({
                    float: msh.ConstMarshalerUnmarshaler(99.0),
                    str: msh.NOP_MARSHALER_UNMARSHALER,
                }),
            )),
        ),
    )
    with pytest.raises(msh.ForbiddenTypeError):
        m_forb.marshal(1, int)
    with pytest.raises(msh.ForbiddenTypeError):
        m_forb.unmarshal(1, int)
    assert m_forb.marshal(1.5, float) == 99
    assert m_forb.unmarshal('anything', float) == 99.0
    assert m_forb.marshal('raw', str) == 'raw'
    assert m_forb.unmarshal('raw', str) == 'raw'


def test_lazy_imports_stay_lazy() -> None:
    code = (
        'import sys\n'
        'from paal.utils import dataclasses as dc\n'
        'from paal.utils import marshal as msh\n'
        '@dc.dataclass(frozen=True)\n'
        'class Cfg:\n'
        '    n: int = 1\n'
        '    s: str = "hi"\n'
        'assert msh.unmarshal({"n": 2, "s": "ok"}, Cfg) == Cfg(2, "ok")\n'
        'mods = ("base64", "datetime", "decimal", "fractions", "uuid", "paal.utils.manifests")\n'
        'loaded = [m for m in mods if m in sys.modules]\n'
        'assert not loaded, f"unexpectedly loaded: {loaded}"\n'
    )
    res = subprocess.run([sys.executable, '-c', code], check=False, capture_output=True, text=True)
    assert res.returncode == 0, res.stderr


def test_concurrent_free_threaded_marshaling() -> None:
    @dc.dataclass(frozen=True)
    class Item:
        idx: int
        expr: Expr
        tree: TreeNode
        rmap: RecMap
        data: ta.Any

    m = msh.new_marshaling()
    barrier = threading.Barrier(8)

    def worker(tid: int) -> bool:
        barrier.wait()
        for i in range(15):
            obj = Item(
                idx=tid * 100 + i,
                expr=AddExpr(LitExpr(tid), LitExpr(i)),
                tree=TreeNode(tid, (TreeNode(i),)),
                rmap={'k': {'sub': None}},
                data={'tid': tid, 'seq': [i, True, None, 's']},
            )
            raw = m.marshal(obj, Item)
            rt = m.unmarshal(raw, Item)
            if rt != obj:
                return False
        return True

    with concurrent.futures.ThreadPoolExecutor(max_workers=8) as ex:
        assert all(ex.map(worker, range(8)))
