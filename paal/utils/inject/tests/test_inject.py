import concurrent.futures
import functools
import gc
import threading
import time
import typing as ta
import weakref

import pytest

from ... import inject as inj
from ...tests import futanns


T = ta.TypeVar('T')

UserId = ta.NewType('UserId', int)


##


def test_basic_bindings_and_providers() -> None:
    class A:
        def __init__(self, x: int) -> None:
            super().__init__()
            self.x = x

    class B:
        def __init__(self, a: A, s: str) -> None:
            super().__init__()
            self.a = a
            self.s = s

    def make_str(x: int) -> str:
        return f'v={x}'

    i = inj.create_injector(
        inj.bind(42),
        inj.bind(A),
        inj.bind(B),
        inj.bind(make_str),
    )

    b = i[B]
    assert isinstance(b, B)
    assert b.a.x == 42
    assert b.s == 'v=42'

    # Self-injection of Injector
    assert i[inj.Injector] is i
    assert i.try_provide(float).present is False
    assert i.try_provide(int).must() == 42

    # LinkProvider + ConstProvider + inject()
    i2 = inj.create_injector(
        inj.bind(int, to_const=7),
        inj.bind(UserId, to_key=int),
    )
    assert i2.provide(UserId) == 7
    assert i2.inject(lambda: 123) == 123

    def add_uid(uid: UserId) -> int:
        return uid + 10

    assert i2.inject(add_uid) == 17


def test_keys_tags_annotated_and_injectinspect() -> None:
    class Box(ta.Generic[T]):
        def __init__(self, v: T) -> None:
            super().__init__()
            self.v = v

    class Pair:
        def __init__(
                self,
                a: ta.Annotated[int, inj.Tag('a')],
                b: int,
        ) -> None:
            super().__init__()
            self.a = a
            self.b = b

    inj.tag(Pair, b='b')

    @inj.tags(x='a', y='b')
    def combine(x: int, y: int) -> str:
        return f'{x}:{y}'

    class CustomNewInit:
        def __new__(cls, *args: ta.Any, **kwargs: ta.Any) -> ta.Self:
            _ = (args, kwargs)
            return super().__new__(cls)

        def __init__(self, x: int) -> None:
            super().__init__()
            self.x = x

    i = inj.create_injector(
        inj.bind(int, tag='a', to_const=1),
        inj.bind(int, tag='b', to_const=2),
        inj.bind(int, to_const=99),
        inj.bind(str, to_const='hi'),
        inj.bind(list[int], to_const=[1, 2]),
        inj.bind(list[str], to_const=['a']),
        inj.bind(int | str, to_const='union_val'),
        inj.bind(Box[int], to_ctor=Box[int]),
        inj.bind(Box[str], to_ctor=Box[str]),
        inj.bind(Pair),
        inj.bind(combine, tag='comb'),
        inj.bind(CustomNewInit),
        inj.bind(futanns.Foo),
        inj.bind(futanns.Bar),
    )

    p = i[Pair]
    assert (p.a, p.b) == (1, 2)
    assert i.provide(inj.as_key(str, tag='comb')) == '1:2'
    assert i.provide(list[int]) == [1, 2]
    assert i.provide(list[str]) == ['a']
    assert i.provide(str | int) == 'union_val'
    assert i.provide(Box[int]).v == 99
    assert i.provide(Box[str]).v == 'hi'
    assert i[CustomNewInit].x == 99
    assert isinstance(i[futanns.Bar].foo, futanns.Foo)

    # functools.partial + KwargsTarget + target decorator
    def mul(a: int, b: int) -> int:
        return a * b

    pfn = functools.partial(mul, 3)
    assert i.inject(inj.build_kwargs_target(pfn).override(b=inj.as_key(int, tag='b'))) == 6

    @inj.target(x=inj.as_key(int, tag='a'), y=inj.as_key(int, tag='b'))
    def sub(x: int, y: int) -> int:
        return x - y

    assert i.inject(sub) == -1


def test_bind_as_fn_and_optional_defaults() -> None:
    @inj.bind_as_fn
    class MyCallable:
        def __call__(self, x: int) -> str:
            return f'c={x}'

    def use_opt(x: int | None = None, y: str = 'def') -> tuple[int | None, str]:
        return (x, y)

    i = inj.create_injector(
        inj.bind(int, to_const=5),
        inj.bind(MyCallable()),
    )
    assert i[str] == 'c=5'
    assert i.inject(use_opt) == (5, 'c=5')

    i_empty = inj.create_injector()
    assert i_empty.inject(use_opt) == (None, 'def')

    # Bound optional whose own dependency is missing must raise UnboundKeyError, not use default.
    def make_str(f: float) -> str:
        return str(f)

    i_broken = inj.create_injector(inj.bind(make_str))
    with pytest.raises(inj.UnboundKeyError) as ei:
        i_broken.inject(use_opt)
    assert ei.value.key == inj.as_key(float)
    assert list(ei.value.chain.keys) == [inj.as_key(str), inj.as_key(float)]  # type: ignore[union-attr]


def test_singleton_and_request_memoization() -> None:
    count = 0

    class Leaf:
        def __init__(self) -> None:
            super().__init__()
            nonlocal count
            count += 1
            self.n = count

    class Left:
        def __init__(self, leaf: Leaf) -> None:
            super().__init__()
            self.leaf = leaf

    class Right:
        def __init__(self, leaf: Leaf) -> None:
            super().__init__()
            self.leaf = leaf

    class Top:
        def __init__(self, left: Left, right: Right) -> None:
            super().__init__()
            self.left = left
            self.right = right

    # Unscoped: shared within one request, fresh across requests.
    i_unscoped = inj.create_injector(
        inj.bind(Leaf),
        inj.bind(Left),
        inj.bind(Right),
        inj.bind(Top),
    )
    t1 = i_unscoped[Top]
    assert t1.left.leaf is t1.right.leaf
    t2 = i_unscoped[Top]
    assert t2.left.leaf is t2.right.leaf
    assert t1.left.leaf is not t2.left.leaf

    # Singleton: shared across all requests.
    i_single = inj.create_injector(
        inj.bind(Leaf, singleton=True),
        inj.bind(Left),
        inj.bind(Right),
        inj.bind(Top),
    )
    s1 = i_single[Top]
    s2 = i_single[Top]
    assert s1.left.leaf is s2.left.leaf


def test_eager_priority_and_dead_injector() -> None:
    order: list[str] = []

    def make_a() -> int:
        order.append('a')
        return 1

    def make_b() -> str:
        order.append('b')
        return 'b'

    def make_c() -> float:
        order.append('c')
        return 3.0

    i = inj.create_injector(
        inj.bind(int, to_fn=make_a, singleton=True, eager=10),
        inj.bind(str, to_fn=make_b, singleton=True, eager=-5),
        inj.bind(float, to_fn=make_c, singleton=True, eager=True),
    )
    assert order == ['b', 'c', 'a']
    assert (i[int], i[str], i[float]) == (1, 'b', 3.0)

    # Unbound eager fails at collection/creation time.
    with pytest.raises(inj.UnboundKeyError):
        inj.create_injector(inj.Eager(inj.as_key(int)))

    # Failing eager raises original error and permanently kills injector.
    class BoomError(RuntimeError):
        pass

    holder: list[inj.Injector] = []

    def boom(injector: inj.Injector) -> int:
        holder.append(injector)
        raise BoomError('init failed')

    with pytest.raises(BoomError):
        inj.create_injector(inj.bind(int, to_fn=boom, singleton=True, eager=True))

    assert len(holder) == 1
    with pytest.raises(inj.DeadInjectorError) as dei:
        holder[0].provide(int)
    assert isinstance(dei.value.__cause__, BoomError)


def test_overrides() -> None:
    base = inj.as_elements(
        inj.bind(int, to_const=1),
        inj.bind(str, to_const='orig'),
        inj.set_binder[int]().bind(int),
    )

    ov = inj.override(
        base,
        inj.bind(str, to_const='overridden'),
        inj.bind(float, to_const=2.5),
    )
    i = inj.create_injector(ov)
    assert i[int] == 1
    assert i[str] == 'overridden'
    assert i[float] == 2.5
    assert i.provide(ta.AbstractSet[int]) == {1}

    # Overrider rewriter + overriding a set multi-binding wholesale
    rewriter = inj.overrider(
        inj.bind(int, tag='x', to_const=99),
        inj.set_binder[int]().bind(inj.as_key(int, tag='x')),
    )
    i2 = inj.create_injector(rewriter(inj.as_elements(ov)))
    assert i2.provide(ta.AbstractSet[int]) == {99}


def test_private_and_expose_and_gc() -> None:
    class Secret:
        def __init__(self, x: int) -> None:
            super().__init__()
            self.x = x

    class Public:
        def __init__(self, secret: Secret, prefix: str) -> None:
            super().__init__()
            self.secret = secret
            self.prefix = prefix

    eager_ran: list[int] = []

    def init_hook(s: Secret) -> float:
        eager_ran.append(s.x)
        return float(s.x)

    i = inj.create_injector(
        inj.bind(str, to_const='outer'),
        inj.private(
            inj.bind(int, to_const=7),
            inj.bind(Secret, singleton=True),
            inj.bind(Public, singleton=True, expose=True),
            inj.bind(float, to_fn=init_hook, singleton=True, eager=True),
        ),
        inj.private(
            inj.bind(int, to_const=100),
            inj.private(
                inj.bind(int, tag='inner', to_const=23),
                inj.bind(
                    int,
                    tag='sum',
                    to_fn=inj.KwargsTarget.of(
                        lambda a, b: a + b,
                        a=int,
                        b=inj.as_key(int, tag='inner'),
                    ),
                    expose=True,
                ),
            ),
            inj.expose(inj.as_key(int, tag='sum')),
        ),
    )

    assert eager_ran == [7]
    pub = i[Public]
    assert pub.secret.x == 7
    assert pub.prefix == 'outer'
    assert i[Public] is pub
    assert i.try_provide(Secret).present is False
    assert i.try_provide(int).present is False
    assert i.provide(inj.as_key(int, tag='sum')) == 123

    # GC verification: injector + private child must not cycle!
    wr = weakref.ref(i)
    del pub
    del i
    gc.collect()
    assert wr() is None


def test_multis_and_helpers() -> None:
    i = inj.create_injector(
        inj.bind(int, tag='a', to_const=1),
        inj.bind(int, tag='b', to_const=2),
        inj.set_binder[int]().bind(inj.as_key(int, tag='a'), inj.as_key(int, tag='b')),
        inj.bind_set_entry_const(ta.AbstractSet[int], 3),
        inj.map_binder[str, int]().bind('one', inj.as_key(int, tag='a')).bind('two', inj.as_key(int, tag='b')),
        inj.bind_map_entry_const(ta.Mapping[str, int], 'three', 3),
    )

    assert i.provide(ta.AbstractSet[int]) == {1, 2, 3}
    assert i.provide(ta.Mapping[str, int]) == {'one': 1, 'two': 2, 'three': 3}

    # Duplicate distinct map key raises DuplicateMapKeyError
    with pytest.raises(inj.DuplicateMapKeyError) as ei:
        inj.create_injector(
            inj.bind(int, tag='a', to_const=1),
            inj.bind(int, tag='b', to_const=2),
            inj.map_binder[str, int]().bind('k', inj.as_key(int, tag='a')).bind('k', inj.as_key(int, tag='b')),
        )
    assert ei.value.map_key == 'k'

    # ItemsBinderHelper
    class Items(tuple[str, ...]):
        __slots__ = ()

    def make_item(x: int) -> str:
        return f'n={x}'

    helper = inj.items_binder_helper[str](Items)
    i_items = inj.create_injector(
        inj.bind(int, to_const=42),
        helper.bind_items_provider(singleton=True),
        helper.bind_item_consts('a', 'b'),
        helper.bind_item(to_fn=make_item),
        helper.bind_item(to_fn=inj.KwargsTarget.of(lambda x: f'num={x}', x=int)),
    )
    items = i_items[Items]
    assert isinstance(items, Items)
    assert set(items) == {'a', 'b', 'n=42', 'num=42'}


def test_late_circular_dep_and_gc() -> None:
    class A:
        def __init__(self, b: B) -> None:
            super().__init__()
            self.b = b

    class B:
        def __init__(self, get_a: inj.Late[A]) -> None:
            super().__init__()
            self.get_a = get_a

    i = inj.create_injector(
        inj.bind(A, singleton=True),
        inj.bind(B, singleton=True),
        inj.bind_late(A),
    )

    a = i[A]
    assert isinstance(a.b, B)
    assert a.b.get_a() is a

    # Custom outer wrapper + GC dead injector check
    class LateBox:
        def __init__(self, fn: ta.Callable[[], A]) -> None:
            super().__init__()
            self.fn = fn

    i2 = inj.create_injector(
        inj.bind(A, singleton=True),
        inj.bind(B, singleton=True),
        inj.bind_late(A),
        inj.bind_late(A, LateBox),
    )
    box = i2[LateBox]
    assert isinstance(box.fn(), A)

    wr = weakref.ref(i2)
    del i2
    gc.collect()
    assert wr() is None
    with pytest.raises(inj.DeadInjectorError):
        box.fn()


def test_errors_conflicts_cycles_and_parent() -> None:
    # Unhashable const conflict vs identical deduplication
    i_dup = inj.create_injector(
        inj.bind(list, to_const=[1, 2]),
        inj.bind(list, to_const=[1, 2]),
    )
    assert i_dup[list] == [1, 2]

    with pytest.raises(inj.ConflictingKeyError):
        inj.create_injector(
            inj.bind(list, to_const=[1, 2]),
            inj.bind(list, to_const=[3, 4]),
        )

    # Multi-hop cycle chain
    def make_int(s: str) -> int:
        return len(s)

    def make_str(f: float) -> str:
        return str(f)

    def make_float(n: int) -> float:
        return float(n)

    i_cyc = inj.create_injector(
        inj.bind(make_int),
        inj.bind(make_str),
        inj.bind(make_float),
    )
    with pytest.raises(inj.CyclicDependencyError) as cei:
        i_cyc[int]
    assert cei.value.key == inj.as_key(int)
    assert cei.value.chain is not None
    assert list(cei.value.chain.keys) == [inj.as_key(int), inj.as_key(str), inj.as_key(float), inj.as_key(int)]
    assert 'Cyclic dependency' in str(cei.value)

    # Parent + child injectors + CollectedElements reuse
    ce = inj.collect_elements(inj.as_elements(inj.bind(int, to_const=10)))
    parent = inj.create_injector(ce)
    child = inj.create_injector(inj.bind(str, to_fn=inj.KwargsTarget.of(lambda x: f'p={x}', x=int)), parent=parent)
    assert child[str] == 'p=10'
    assert child[int] == 10


def test_concurrent_free_threaded_singletons_and_isolation() -> None:
    # 1. Singleton once-only construction under 8-thread contention
    calls = 0
    calls_lock = threading.Lock()
    barrier = threading.Barrier(8)

    class Heavy:
        def __init__(self) -> None:
            super().__init__()
            nonlocal calls
            time.sleep(0.02)
            with calls_lock:
                calls += 1

    class UnscopedLeaf:
        pass

    class UnscopedLeft:
        def __init__(self, leaf: UnscopedLeaf) -> None:
            super().__init__()
            self.leaf = leaf

    class UnscopedRight:
        def __init__(self, leaf: UnscopedLeaf) -> None:
            super().__init__()
            self.leaf = leaf

    class UnscopedTop:
        def __init__(self, a: UnscopedLeft, b: UnscopedRight) -> None:
            super().__init__()
            self.a = a
            self.b = b

    ce = inj.collect_elements(inj.as_elements(
        inj.bind(Heavy, singleton=True),
        inj.bind(UnscopedLeaf),
        inj.bind(UnscopedLeft),
        inj.bind(UnscopedRight),
        inj.bind(UnscopedTop),
    ))
    i = inj.create_injector(ce)

    def worker(_: int) -> tuple[Heavy, UnscopedTop]:
        barrier.wait()
        h = i[Heavy]
        t = i[UnscopedTop]
        assert t.a.leaf is t.b.leaf
        return (h, t)

    with concurrent.futures.ThreadPoolExecutor(max_workers=8) as ex:
        results = list(ex.map(worker, range(8)))

    assert calls == 1
    first_h = results[0][0]
    assert all(h is first_h for h, _ in results)
    # Every thread got its own isolated unscoped Top/Leaf instances.
    assert len({id(t.a.leaf) for _, t in results}) == 8

    # 2. Failed singleton construction allows waiting thread to retry and succeed
    attempts = 0
    attempts_lock = threading.Lock()
    retry_barrier = threading.Barrier(2)

    class Flaky:
        def __init__(self) -> None:
            super().__init__()
            nonlocal attempts
            with attempts_lock:
                attempts += 1
                cur = attempts
            if cur == 1:
                time.sleep(0.02)
                raise ValueError('first fails')

    i_flaky = inj.create_injector(inj.bind(Flaky, singleton=True))

    def flaky_worker(_: int) -> Flaky | str:
        retry_barrier.wait()
        try:
            return i_flaky[Flaky]
        except ValueError:
            return 'failed'

    with concurrent.futures.ThreadPoolExecutor(max_workers=2) as ex:
        fres = list(ex.map(flaky_worker, range(2)))
    assert sum(isinstance(x, Flaky) for x in fres) == 1
    assert sum(x == 'failed' for x in fres) == 1
    assert isinstance(i_flaky[Flaky], Flaky)

    # 3. Cross-thread singleton deadlock cycle is detected cleanly with CyclicDependencyError
    a_entered = threading.Event()
    b_entered = threading.Event()

    class CycA:
        def __init__(self, injector: inj.Injector) -> None:
            super().__init__()
            a_entered.set()
            b_entered.wait(timeout=5.0)
            injector.provide(CycB)

    class CycB:
        def __init__(self, injector: inj.Injector) -> None:
            super().__init__()
            b_entered.set()
            a_entered.wait(timeout=5.0)
            injector.provide(CycA)

    i_deadlock = inj.create_injector(
        inj.bind(CycA, singleton=True),
        inj.bind(CycB, singleton=True),
    )

    def dl_worker(idx: int) -> Exception | None:
        try:
            i_deadlock.provide(CycA if idx == 0 else CycB)
            return None
        except Exception as e:  # noqa: BLE001
            return e

    with concurrent.futures.ThreadPoolExecutor(max_workers=2) as ex:
        dl_res = list(ex.map(dl_worker, range(2)))

    assert any(isinstance(e, inj.CyclicDependencyError) for e in dl_res)
