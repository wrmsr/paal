# ruff: noqa: UP037
import typing as ta  # noqa

import pytest

from .. import contextual as cxl
from .. import dataclasses as dc
from .. import inject as inj
from ..typing import AnyFunc


T = ta.TypeVar('T')


##


def test_inject():
    ifn_n = 0

    def ifn() -> int:
        nonlocal ifn_n
        ifn_n += 1
        return ifn_n

    sfn_n = 0

    def sfn() -> str:
        nonlocal sfn_n
        sfn_n += 1
        return str(sfn_n)

    bs = inj.as_bindings(
        inj.bind(420.),
        inj.bind(ifn),
        inj.bind(sfn, singleton=True),
    )

    i = inj.create_injector(bs)
    assert i.provide(float) == 420.
    assert i.provide(int) == 1
    assert i.provide(int) == 2
    assert i.provide(str) == '1'
    assert i.provide(str) == '1'

    def barf(x: int) -> int:
        return x + 1

    assert i.inject(barf) == 4
    assert i.inject(barf) == 5


def test_inject2():
    i = inj.create_injector(inj.bind(420))
    assert i.provide(int) == 420


def test_dataclasses():
    @dc.dataclass(frozen=True)
    class Foo:
        i: int
        s: str

    foo = inj.create_injector(
        inj.bind(420),
        inj.bind(lambda: 'howdy', key=str),
        inj.bind(Foo),
    ).provide(Foo)
    print(foo)


##


def test_override():
    b0 = inj.as_bindings(inj.bind(420), inj.bind('abc'))
    i0 = inj.create_injector(b0)
    assert i0.provide(int) == 420
    assert i0.provide(str) == 'abc'
    b1 = inj.override(b0, inj.bind(421))
    i1 = inj.create_injector(b1)
    assert i1.provide(int) == 421
    assert i1.provide(str) == 'abc'


def test_override_array():
    # Overriding an array key replaces all of its base bindings with the override exactly once.
    b0 = inj.as_bindings(
        inj.bind(1, array=True),
        inj.bind(2, array=True),
    )
    i0 = inj.create_injector(b0)
    assert i0.provide(inj.array(int)) == [1, 2]

    b1 = inj.override(b0, inj.bind(3, array=True))
    i1 = inj.create_injector(b1)
    assert i1.provide(inj.array(int)) == [3]


##


def test_arrays():
    bs = inj.as_bindings(
        inj.bind(420, array=True),
        inj.bind(421, array=True),
    )
    i = inj.create_injector(bs)
    p = i.provide(inj.array(int))
    print(p)


def test_bind_array_type():
    Ints = ta.NewType('Ints', ta.Sequence[int])  # noqa

    bs = inj.as_bindings(
        inj.bind(420, array=True),
        inj.bind(421, array=True),
        inj.bind_array_type(int, Ints),
    )
    i = inj.create_injector(bs)
    p = i.provide(Ints)
    assert set(p) == {420, 421}


def test_empty_array():
    Ints = ta.NewType('Ints', ta.Sequence[int])  # noqa

    bs = inj.as_bindings(
        inj.bind_array(int),
        inj.bind_array_type(int, Ints),
    )
    i = inj.create_injector(bs)
    p = i.provide(Ints)
    assert len(p) == 0


def test_listener_array():
    on_foos: list = []

    class FooListener:
        def on_foo(self):
            on_foos.append(self)

    FooListeners = ta.NewType('FooListeners', ta.Sequence[FooListener])  # noqa

    class A(FooListener):
        pass

    class B(FooListener):
        pass

    class Fooer:
        def __init__(self, listeners: FooListeners) -> None:
            super().__init__()
            self._listeners = listeners

        def foo(self):
            for l in self._listeners:
                l.on_foo()

    i = inj.create_injector(
        inj.bind(Fooer, singleton=True),
        inj.bind_array_type(FooListener, FooListeners),

        inj.bind(A, singleton=True),
        inj.bind(FooListener, array=True, to_key=A),

        inj.bind(B()),
        inj.bind(FooListener, array=True, to_key=B),
    )

    fooer = i[Fooer]
    fooer.foo()
    assert len(on_foos) == 2
    for cls in [A, B]:
        assert any(isinstance(o, cls) for o in on_foos)


##


class _Factories:
    @dc.dataclass(frozen=True)
    class Foo:
        x: int

    @dc.dataclass(frozen=True)
    class Bar:
        y: int
        foo: '_Factories.Foo'


def test_factories():
    BarFactory = ta.NewType('BarFactory', AnyFunc[_Factories.Bar])  # noqa

    foo = _Factories.Foo(420)

    injector = inj.create_injector(
        inj.bind_factory(_Factories.Bar, AnyFunc, BarFactory),
        inj.bind(foo),
    )

    assert injector[_Factories.Foo] is foo

    bar_factory = injector[BarFactory]

    for i in range(2):
        bar: _Factories.Bar = bar_factory.fn(i)
        assert isinstance(bar, _Factories.Bar)
        assert bar.y == i
        assert bar.foo is foo


##


class _Inspect:
    class A:
        pass

    @dc.dataclass(frozen=True)
    class B:
        a: '_Inspect.A'


def test_build_injection_kwargs_target():
    kwt = inj.build_kwargs_target(_Inspect.B)
    [kw] = kwt.kwargs
    assert kw.name == 'a'
    assert kw.key.cls_ is _Inspect.A
    assert not kw.has_default


# def test_unwrap():
#     def f(i: int, s: str) -> list:
#         return [i, s]
#
#     #
#
#     def ikw(n: str, cls: type, d: bool = False) -> InjectionKwarg:
#         return InjectionKwarg(name=n, key=InjectorKey(cls_=cls), has_default=d)
#     #
#
#     kwt = build_injection_kwargs_target(f)
#     assert kwt.kwargs == [ikw('i', int), ikw('s', str)]
#
#     #
#
#     for p, ekw in [
#         (functools.partial(f, 0), [ikw('s', str)]),
#         (functools.partial(f, 0, ''), []),
#         (functools.partial(f, s=''), [ikw('i', int), ikw('s', str, True)]),
#     ]:
#         kwt = build_injection_kwargs_target(p)
#         assert kwt.kwargs == ekw

# def test_ikw():
#     def f(x: int, y: str) -> None:
#         pass
#
#     class C:
#         def __init__(self, x: int, y: str) -> None:
#             pass
#
#     class G(ta.Generic[T]):
#         def __init__(self, x: int, y: str) -> None:
#             pass
#
#     #
#
#     def ikw(n: str, cls: type, d: bool = False) -> InjectionKwarg:
#         return InjectionKwarg(name=n, key=InjectorKey(cls_=cls), has_default=d)
#
#     for o in [f, C, G]:
#         kwt = build_injection_kwargs_target(o)
#         assert kwt.kwargs == [ikw('x', int), ikw('y', str)]
#
#         kwt = build_injection_kwargs_target(functools.partial(o))
#         assert kwt.kwargs == [ikw('x', int), ikw('y', str)]
#
#         kwt = build_injection_kwargs_target(functools.partial(o, 0))
#         assert kwt.kwargs == [ikw('y', str)]
#
#         kwt = build_injection_kwargs_target(functools.partial(o, 0, 1))
#         assert kwt.kwargs == []
#
#         kwt = build_injection_kwargs_target(functools.partial(o, x=0))
#         assert kwt.kwargs == [ikw('x', int, True), ikw('y', str)]
#
#         kwt = build_injection_kwargs_target(functools.partial(o, y=0))
#         assert kwt.kwargs == [ikw('x', int), ikw('y', str, True)]
#
#         kwt = build_injection_kwargs_target(functools.partial(o, x=0, y=0))
#         assert kwt.kwargs == [ikw('x', int, True), ikw('y', str, True)]


##


class _Recursion:
    @dc.dataclass(frozen=True)
    class Foo:
        bar: '_Recursion.Bar'

    @dc.dataclass(frozen=True)
    class Bar:
        foo: '_Recursion.Foo'


def test_recursion():
    i = inj.create_injector(
        inj.bind(_Recursion.Foo),
        inj.bind(_Recursion.Bar),
    )
    with pytest.raises(inj.CyclicDependencyKeyError):
        i.provide(_Recursion.Foo)


##


def test_eager():
    c = 0

    def foo() -> int:
        nonlocal c
        c += 1
        return 0

    injector = inj.create_injector(
        inj.bind(foo, eager=True),
    )
    assert c == 1
    assert injector.provide(int) == 0


##


def test_scopes():
    class Ss(inj.ExclusiveScope):
        pass
    i = inj.create_injector(
        inj.bind_scope(Ss),
        inj.bind(420, in_=Ss),
        inj.bind_scope_seed(float, Ss),
    )
    with i[Ss].enter({
        inj.as_key(float): 4.2,
    }):
        assert i[int] == 420
        assert i[float] == 4.2


def test_seedless_scopes():
    class Ss(inj.ExclusiveScope):
        pass
    i = inj.create_injector(
        inj.bind_scope(Ss),
        inj.bind(420, in_=Ss),
    )
    for _ in range(2):
        with i[Ss].enter({}):
            assert i[int] == 420

    class Cs(inj.ContextvarScope):
        pass
    i2 = inj.create_injector(
        inj.bind_scope(Cs),
        inj.bind('x', in_=Cs),
    )
    with i2[Cs].enter({}):
        assert i2[str] == 'x'


def test_cv_scopes():
    class Ss(inj.ContextvarScope):
        pass
    i = inj.create_injector(
        inj.bind_scope(Ss),
        inj.bind(420, in_=Ss),
        inj.bind_scope_seed(float, Ss),
    )
    with i[Ss].enter({
        inj.as_key(float): 4.2,
    }):
        assert i[int] == 420
        assert i[float] == 4.2


##


def test_contextual():
    @cxl.wrap()
    def foo(i: int, f: float = cxl.param()) -> str:
        return f'{i=} {f=}'

    with pytest.raises(cxl.UnboundError):
        _ = inj.create_injector(
            inj.bind(foo),
            inj.bind(420),
        )[str]

    s = inj.create_injector(
        inj.bind(foo),
        inj.bind(420),
        inj.bind(4.2),
    )[str]
    assert s == 'i=420 f=4.2'

    with cxl.bind({float: 2.1}):
        s = inj.create_injector(
            inj.bind(foo),
            inj.bind(420),
        )[str]
    assert s == 'i=420 f=2.1'
