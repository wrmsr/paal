# ruff: noqa: UP006 UP007 UP036 UP037 UP045
import abc
import collections
import datetime
import decimal
import enum
import json
import sys
import typing as ta
import uuid

import pytest

from .. import dataclasses as dc
from .. import marshal as msh
from . import futanns


##


_DEBUG_PRINT = lambda *a: None  # noqa
# _DEBUG_PRINT = print


def _assert_marshal(a):
    if isinstance(a, tuple):
        v, ty = a
    else:
        v, ty = a, type(a)

    _DEBUG_PRINT((v, ty))

    m = msh.marshal_obj(v, ty)
    _DEBUG_PRINT(m)

    s = json.dumps(m)
    _DEBUG_PRINT(m)

    x = json.loads(s)
    _DEBUG_PRINT(x)

    u = msh.unmarshal_obj(x, ty)
    _DEBUG_PRINT(u)

    assert u == v
    _DEBUG_PRINT()


##


def test_marshal_simple():
    for a in [
        5,
        5.,
        'abc',
        b'abc',
        bytearray(b'abc'),
    ]:
        _assert_marshal(a)


def test_marshal_collections():
    for a in [
        [1, '2'],
        {1, 2},
        {'a': {'b': 3}},
    ]:
        _assert_marshal(a)


def test_marshal_datetimes():
    for a in [
        datetime.date.today(),  # noqa
        datetime.datetime.now(),  # noqa
        datetime.datetime.now().time(),  # noqa
    ]:
        _assert_marshal(a)


def test_marshal_generics():
    for a in [
        ({1: 2}, ta.Dict[int, int]),
        (1, ta.Optional[int]),
        (None, ta.Optional[int]),
    ]:
        _assert_marshal(a)


##


@dc.dataclass
class Foo:
    i: int = 42
    dt: datetime.datetime = dc.field(default_factory=datetime.datetime.now)


@dc.dataclass
class Bar:
    l: ta.List[Foo]
    d: ta.Dict[str, Foo]
    i: int = 24


def test_marshal_dataclasses():
    for a in [
        Foo(),
        Bar([Foo(), Foo(i=11)], {'barf': Foo(i=-1)}),
    ]:
        _assert_marshal(a)


def test_strictness():
    u: Foo = msh.unmarshal_obj(dict(i=24), Foo)
    assert isinstance(u, Foo)
    assert u.i == 24

    with pytest.raises(KeyError):  # noqa
        msh.unmarshal_obj(dict(i=24, j=25), Foo)

    m = msh.FieldsObjMarshaler(
        Foo,
        msh.get_obj_marshaler(Foo).fs,  # type: ignore
        non_strict=True,
    )

    u = m.unmarshal(
        dict(i=24, j=25),
        msh.ObjMarshalContext(
            options=msh.ObjMarshalOptions(),
            manager=msh.OBJ_MARSHALER_MANAGER,
        ),
    )
    assert isinstance(u, Foo)
    assert u.i == 24


def test_name_overrides():
    @dc.dataclass
    class Junk:
        a: str
        b: str = dc.field(metadata={msh.OBJ_MARSHALER_FIELD_KEY: 'b!'})
        c: str = dc.field(default='default c', metadata={msh.OBJ_MARSHALER_FIELD_KEY: None})

    j = Junk('a', 'b', 'c')
    m = msh.marshal_obj(j)
    assert m == {'a': 'a', 'b!': 'b'}

    u: Junk = msh.unmarshal_obj(m, Junk)
    assert u == Junk('a', 'b', 'default c')


def test_omit_if_none():
    @dc.dataclass
    class Junk:
        a: str
        b: ta.Optional[str]
        c: ta.Optional[str] = dc.field(metadata={msh.OBJ_MARSHALER_OMIT_IF_NONE: True})

    assert msh.marshal_obj(Junk('a', 'b', 'c')) == {'a': 'a', 'b': 'b', 'c': 'c'}
    assert msh.marshal_obj(Junk('a', None, None)) == {'a': 'a', 'b': None}


##


class Poly(abc.ABC):  # noqa
    pass


@dc.dataclass
class PolyA(Poly):
    a: str


@dc.dataclass
class PolyB(PolyA):
    b: str


@dc.dataclass
class PolyC(Poly):
    c: str


@dc.dataclass
class PolyD(PolyA, abc.ABC):
    d: str


@dc.dataclass
class PolyE(PolyD):
    e: str


@dc.dataclass
class PolyF(PolyD):
    f: str


#


class Node(abc.ABC):  # noqa
    pass


@dc.dataclass
class ValueNode(Node):
    v: ta.Any


@dc.dataclass
class OpNode(Node):
    op: str
    args: ta.List[Node]


def test_polymorphic():
    for a in [
        PolyA('a'),
        (PolyA('a'), Poly),

        (ValueNode(5), Node),
        (OpNode('+', [OpNode('*', [ValueNode(2), ValueNode(3)]), ValueNode(5)]), Node),
    ]:
        _assert_marshal(a)


##


class FooEnum(enum.Enum):
    X = enum.auto()
    Y = enum.auto()
    Z = enum.auto()


def test_enum():
    for st in [
        FooEnum.X,
    ]:
        _assert_marshal(st)


##


class FooNamedTuple(ta.NamedTuple):
    x: int


def test_namedtuple():
    _assert_marshal((FooNamedTuple(420), FooNamedTuple))


##


FooLiteral = ta.Literal['a', 'b', 'c']
OptFooLiteral = ta.Literal['a', 'b', 'c', None]


def test_literal():
    _assert_marshal(('b', FooLiteral))
    _assert_marshal(('b', OptFooLiteral))
    _assert_marshal((None, OptFooLiteral))


##


@dc.dataclass(frozen=True)
class NewCiManifest:
    @dc.dataclass(frozen=True)
    class Route:
        paths: ta.Sequence[str]

        content_type: str
        content_length: int

        @dc.dataclass(frozen=True)
        class Target(abc.ABC):  # noqa
            pass

        @dc.dataclass(frozen=True)
        class BytesTarget(Target):
            data: bytes

        @dc.dataclass(frozen=True)
        class CacheKeyTarget(Target):
            key: str

        target: Target

    routes: ta.Sequence[Route]


def test_inner_class_poly():
    manifest = NewCiManifest(
        routes=[
            NewCiManifest.Route(
                paths=['a', 'b'],
                content_type='text/plain',
                content_length=4,
                target=NewCiManifest.Route.BytesTarget(b'abcd'),
            ),
            NewCiManifest.Route(
                paths=['c', 'd'],
                content_type='text/plain',
                content_length=4,
                target=NewCiManifest.Route.CacheKeyTarget('efgh'),
            ),
        ],
    )

    m = msh.marshal_obj(manifest)

    x = {
        'routes': [
            {
                'content_length': 4,
                'content_type': 'text/plain',
                'paths': ['a', 'b'],
                'target': {'bytes': {'data': 'YWJjZA=='}},
            },
            {
                'content_length': 4,
                'content_type': 'text/plain',
                'paths': ['c', 'd'],
                'target': {'cache_key': {'key': 'efgh'}},
            },
        ],
    }

    assert m == x


##


def test_unions():
    _assert_marshal((420, ta.Union[int, str]))
    _assert_marshal(('420', ta.Union[int, str]))

    if sys.version_info >= (3, 10):
        _assert_marshal((420, int | str))
        _assert_marshal(('420', int | str))

    #

    _assert_marshal((420, ta.Union[int, str, None]))
    _assert_marshal(('420', ta.Union[int, str, None]))
    _assert_marshal((None, ta.Union[int, str, None]))

    _assert_marshal((420, ta.Optional[ta.Union[int, str]]))
    _assert_marshal(('420', ta.Optional[ta.Union[int, str]]))
    _assert_marshal((None, ta.Optional[ta.Union[int, str]]))

    if sys.version_info >= (3, 10):
        _assert_marshal((420, int | str | None))
        _assert_marshal(('420', int | str | None))
        _assert_marshal((None, int | str | None))

    #

    _assert_marshal((('abc',), ta.Optional[ta.Sequence[str]]))
    _assert_marshal((('a', 'b', 'c'), ta.Optional[ta.Sequence[str]]))
    _assert_marshal((None, ta.Optional[ta.Sequence[str]]))

    if sys.version_info >= (3, 10):
        _assert_marshal((('abc',), ta.Sequence[str] | None))
        _assert_marshal((('a', 'b', 'c'), ta.Sequence[str] | None))
        _assert_marshal((None, ta.Sequence[str] | None))

    #

    _assert_marshal(('abc', ta.Union[str, ta.Sequence[str]]))
    _assert_marshal((('abc',), ta.Union[str, ta.Sequence[str]]))
    _assert_marshal((('a', 'b', 'c'), ta.Union[str, ta.Sequence[str]]))

    if sys.version_info >= (3, 10):
        _assert_marshal(('abc', str | ta.Sequence[str]))
        _assert_marshal((('abc',), str | ta.Sequence[str]))
        _assert_marshal((('a', 'b', 'c'), str | ta.Sequence[str]))

    #

    _assert_marshal(('abc', ta.Union[str, ta.Sequence[str], None]))
    _assert_marshal((('abc',), ta.Union[str, ta.Sequence[str], None]))
    _assert_marshal((('a', 'b', 'c'), ta.Union[str, ta.Sequence[str], None]))
    _assert_marshal((None, ta.Union[str, ta.Sequence[str], None]))

    if sys.version_info >= (3, 10):
        _assert_marshal(('abc', str | ta.Sequence[str]))
        _assert_marshal((('abc',), str | ta.Sequence[str]))
        _assert_marshal((('a', 'b', 'c'), str | ta.Sequence[str]))
        _assert_marshal((None, str | ta.Sequence[str] | None))


##


@dc.dataclass
class NonInitFieldDc:
    x: int
    y: int = dc.field(default=0, init=False)


@dc.dataclass
class SimpleDc:
    x: int


UntypedNt = collections.namedtuple('UntypedNt', 'x y')  # noqa


class TypedNt(ta.NamedTuple):
    x: int
    y: str


def test_non_init_fields_roundtrip():
    # init=False fields are excluded from both directions - unmarshal passes every key as a ctor kwarg.
    o = NonInitFieldDc(1)
    m = msh.marshal_obj(o)
    assert m == {'x': 1}
    u: NonInitFieldDc = msh.unmarshal_obj(m, NonInitFieldDc)
    assert u == o


def test_marshaler_cache_keyed_by_kwargs():
    # strict first, then non-strict
    mgr = msh.ObjMarshalerManagerImpl()
    mgr.get_obj_marshaler(SimpleDc)
    ns = mgr.get_obj_marshaler(SimpleDc, non_strict_fields=True)
    assert ns.unmarshal({'x': 1, 'zzz': 2}, mgr.make_context(None)) == SimpleDc(1)

    # non-strict first, then strict
    mgr = msh.ObjMarshalerManagerImpl()
    mgr.get_obj_marshaler(SimpleDc, non_strict_fields=True)
    st = mgr.get_obj_marshaler(SimpleDc)
    with pytest.raises(KeyError):
        st.unmarshal({'x': 1, 'zzz': 2}, mgr.make_context(None))


def test_untyped_namedtuple():
    o = UntypedNt(1, 'a')
    m = msh.marshal_obj(o)
    assert m == {'x': 1, 'y': 'a'}
    u: UntypedNt = msh.unmarshal_obj(m, UntypedNt)
    assert u == o


def test_typed_namedtuple():
    o = TypedNt(1, 'a')
    m = msh.marshal_obj(o)
    assert m == {'x': 1, 'y': 'a'}
    u: TypedNt = msh.unmarshal_obj(m, TypedNt)
    assert u == o


##


@dc.dataclass
class RecursiveNode:
    v: int
    child: ta.Optional['RecursiveNode'] = None


def test_recursive_dataclass():
    o = RecursiveNode(1, RecursiveNode(2))
    m = msh.marshal_obj(o)
    assert m == {'v': 1, 'child': {'v': 2, 'child': None}}
    u: RecursiveNode = msh.unmarshal_obj(m, RecursiveNode)
    assert u == o


def test_future_annotations_dataclass():
    for o in [
        futanns.FutPoint(1, 'a'),
        futanns.FutPoint(2),
    ]:
        m = msh.marshal_obj(o)
        u: futanns.FutPoint = msh.unmarshal_obj(m, futanns.FutPoint)
        assert u == o


def test_future_annotations_namedtuple():
    o = futanns.FutNt(1, 'b')
    m = msh.marshal_obj(o)
    assert m == {'a': 1, 'b': 'b'}
    u: futanns.FutNt = msh.unmarshal_obj(m, futanns.FutNt)
    assert u == o


##


def test_non_primitive_member_roundtrip():
    # The non-primitive member is tried first on unmarshal - a value parseable as it unmarshals as it, so its
    # instances round-trip even though their wire form is one of the union's primitive types.
    for v, ty in [
        (decimal.Decimal('1.5'), ta.Union[str, decimal.Decimal]),
        ('hello', ta.Union[str, decimal.Decimal]),
        (uuid.UUID('12345678-1234-5678-1234-567812345678'), ta.Union[str, uuid.UUID]),
        (3, ta.Union[int, decimal.Decimal]),
        (2.5, ta.Union[float, int]),
    ]:
        m = msh.marshal_obj(v, ty)
        u: ta.Any = msh.unmarshal_obj(m, ty)
        assert u == v
        assert type(u) is type(v)
