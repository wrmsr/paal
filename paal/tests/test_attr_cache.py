"""
Instance-value attribute cache (docs/39). Under install(specialize=True), an attribute-form LOAD_ATTR whose receiver
stayed one ordinary (managed-dict) class tiers up to CPython's own LOAD_ATTR_INSTANCE_VALUE shape: guard the type's
version tag, the instance's inline values still valid, the value slot set; then take a new reference with the
free-threaded try-incref. Every miss falls back to the generic getattr.

Each case here is a way for a guard to have to fail - and the result must be exactly the interpreter's.
"""
import threading
import time

import pytest

from .. import get_compiled_metadata
from ..testing import jit_session
from ..testing import native_backend


##


def _tier_up(fn, *args) -> dict:  # noqa: ANN001, ANN002
    deadline = time.monotonic() + 60.0
    while time.monotonic() < deadline:
        for _ in range(10):
            fn(*args)
        md = get_compiled_metadata(fn)
        if md is not None and md.get('kind') == 'optimized':
            return dict(md)
        time.sleep(0.01)
    raise AssertionError(f'{fn.__name__} never tiered up: {get_compiled_metadata(fn)}')


def _make():  # noqa: ANN202
    class Point:
        def __init__(self, x, y):  # noqa: ANN001
            self.x = x
            self.y = y

    def read(p):  # noqa: ANN001, ANN202
        return p.x, p.y

    return Point, read


@pytest.fixture(autouse=True)
def _native():  # noqa: ANN202
    if not native_backend():
        pytest.skip('no native backend for this arch')


def _jit():  # noqa: ANN202
    # installed in each test body, not a fixture (see testing.jit_session)
    return jit_session(threshold=1, specialize=True)


def test_hits_read_the_instance_values() -> None:
    with _jit():
        point, read = _make()
        big = 10 ** 30  # a non-immortal, non-deferred value: the owner-thread incref path
        md = _tier_up(read, point(1, big))
        assert len(md.get('attr_cache') or {}) == 2
        for i in range(100):
            assert read(point(i, big + i)) == (i, big + i)


def test_misses_fall_back_to_the_interpreters_answer() -> None:
    with _jit():
        point, read = _make()
        _tier_up(read, point(1, 2))

        sub = type('Sub', (point,), {})  # another type (different version): miss

        assert read(sub(3, 4)) == (3, 4)

        class Other:
            x = 'class-x'

            def __init__(self) -> None:
                self.y = 'inst-y'

        assert read(Other()) == ('class-x', 'inst-y')

        p = point(5, 6)
        del p.x  # the value slot is now NULL: miss, and the generic path raises the interpreter's error
        with pytest.raises(AttributeError):
            read(p)

        q = point(7, 8)
        q.__dict__['x'] = 70  # a write through the materialized dict
        assert read(q) == (70, 8)

        r = point(9, 10)
        r.__dict__ = {'x': 'dx', 'y': 'dy'}  # a replacement dict: the inline values are no longer valid
        assert read(r) == ('dx', 'dy')

        assert read(point(11, 12)) == (11, 12)  # and plain instances still hit afterwards


def test_a_class_descriptor_added_later_takes_over() -> None:
    with _jit():
        point, read = _make()
        _tier_up(read, point(1, 2))
        p = point(3, 4)
        assert read(p) == (3, 4)
        point.x = property(lambda self: 'from-property')  # a data descriptor now shadows the instance value
        assert read(p) == ('from-property', 4)
        del point.x
        assert read(p) == (3, 4)


def test_values_owned_by_another_thread() -> None:
    with _jit():
        # objects (and their attribute values) created on another thread are not owned by this one: the try-incref takes
        # the shared path through C
        point, read = _make()
        _tier_up(read, point(1, 2))
        made: list = []
        t = threading.Thread(target=lambda: made.extend(point(10 ** 30 + i, [i]) for i in range(200)))
        t.start()
        t.join()
        for i, p in enumerate(made):
            assert read(p) == (10 ** 30 + i, [i])


def test_concurrent_writers() -> None:
    with _jit():
        # readers on the cache's fast path while other threads keep replacing (and so freeing) the attribute values:
        # every read sees a whole, live value
        point, read = _make()
        _tier_up(read, point(1, 2))
        shared = [point([0], (0,)) for _ in range(8)]
        stop = threading.Event()

        def writer() -> None:
            n = 0
            while not stop.is_set():
                for p in shared:
                    n += 1
                    p.x = [n]
                    p.y = (n,)

        errors: list = []

        def reader() -> None:
            try:
                for _ in range(3000):
                    for p in shared:
                        x, y = read(p)
                        assert type(x) is list and type(y) is tuple and len(x) == 1 and len(y) == 1
            except Exception as e:  # noqa: BLE001
                errors.append(e)

        writers = [threading.Thread(target=writer) for _ in range(2)]
        readers = [threading.Thread(target=reader) for _ in range(2)]
        for th in writers + readers:
            th.start()
        for th in readers:
            th.join()
        stop.set()
        for th in writers:
            th.join()
        assert not errors, errors[:3]


def test_inlined_method_body_reads_inline_values() -> None:
    with _jit():
        # a zero-arg method on an ordinary class is method-cached and inlined; its body's self.attr reads are the same
        # instance-value cache, vstack-native. A miss inside the body is the inline deopt: ceval re-runs the whole call.
        class Order:
            def __init__(self, q, p):  # noqa: ANN001
                self.q = q
                self.p = p

            def total(self):  # noqa: ANN202
                return self.q * self.p

        def run(xs):  # noqa: ANN001, ANN202
            t = 0
            for o in xs:
                t += o.total()
            return t

        big = 10 ** 25
        xs = [Order(big + i, 3) for i in range(50)]
        expected = sum((big + i) * 3 for i in range(50))
        for _ in range(50):  # the callee runs hot first, so its own feedback exists when the caller tiers up
            Order(1, 2).total()
        md = _tier_up(run, xs)
        assert md.get('inlined'), md
        assert run(xs) == expected

        unset = Order(1, 2)
        del unset.q
        with pytest.raises(AttributeError):
            run([unset])

        replaced = Order(1, 2)
        replaced.__dict__ = {'q': 5, 'p': 7}
        assert run([replaced]) == 35

        shadowing = Order(1, 2)
        shadowing.total = lambda: 'instance'  # type: ignore[method-assign]
        with pytest.raises(TypeError):
            run([shadowing])  # 0 + 'instance' - the instance attribute was called, as in the interpreter

        assert run(xs) == expected


def _make_slotted():  # noqa: ANN202
    class Vec:
        __slots__ = ('x', 'y')

        def __init__(self, x, y):  # noqa: ANN001
            self.x = x
            self.y = y

    def read(v):  # noqa: ANN001, ANN202
        return v.x, v.y

    return Vec, read


def test_slot_reads_are_cached_and_every_miss_falls_back() -> None:
    # CPython's LOAD_ATTR_SLOT (docs/42): type version guard, member read, try-incref; misses take the generic getattr
    with _jit():
        vec, read = _make_slotted()
        big = 10 ** 30
        md = _tier_up(read, vec(1, big))
        entries = list((md.get('attr_cache') or {}).values())
        assert len(entries) == 2 and all(e.is_slot for e in entries), entries
        for i in range(50):
            assert read(vec(i, big + i)) == (i, big + i)

        unset = vec.__new__(vec)
        unset.x = 1
        with pytest.raises(AttributeError):
            read(unset)

        sub = type('Sub', (vec,), {'__slots__': ('z',)})
        assert read(sub(3, 4)) == (3, 4)

        v = vec(5, 6)
        vec.y = property(lambda self: 'shadowed')  # a class attribute replaces the member: the version moves
        assert read(v) == (5, 'shadowed')


def test_slot_with_dict_member_wins() -> None:
    with _jit():
        class Both:
            __slots__ = ('x', '__dict__')

            def __init__(self, x):  # noqa: ANN001
                self.x = x

        def read(b):  # noqa: ANN001, ANN202
            return b.x

        _tier_up(read, Both(1))
        b = Both(2)
        b.__dict__['x'] = 'from-dict'  # a member descriptor is a data descriptor: the slot still wins
        assert read(b) == 2


def test_slot_values_replaced_by_other_threads() -> None:
    with _jit():
        vec, read = _make_slotted()
        _tier_up(read, vec(1, 2))
        shared = [vec([0], (0,)) for _ in range(8)]
        stop = threading.Event()
        errors: list = []

        def writer() -> None:
            n = 0
            while not stop.is_set():
                for v in shared:
                    n += 1
                    v.x = [n]
                    v.y = (n,)

        def reader() -> None:
            try:
                while not stop.is_set():
                    for v in shared:
                        x, y = read(v)
                        if not (isinstance(x, list) and isinstance(y, tuple)):
                            errors.append((x, y))
            except Exception as e:  # noqa: BLE001
                errors.append(e)

        threads = [threading.Thread(target=writer) for _ in range(2)]
        threads += [threading.Thread(target=reader) for _ in range(2)]
        for t in threads:
            t.start()
        time.sleep(1.0)
        stop.set()
        for t in threads:
            t.join()
        assert not errors, errors[:3]


def test_store_attr_instance_values_and_every_miss() -> None:
    # CPython's STORE_ATTR_INSTANCE_VALUE (docs/43): planned from the owner's recorded type; each guard miss is the
    # generic setattr, and the result - values and their insertion order - must be the interpreter's.
    with _jit():
        point, _ = _make()

        def bump(p, v):  # noqa: ANN001, ANN202
            p.x = v
            p.y = v + 1
            return p

        md = _tier_up(bump, point(0, 0), 1)
        assert len(md.get('store_cache') or {}) == 2, md.get('store_cache')
        assert all(e.kind == 'values' for e in md['store_cache'].values())
        p = bump(point(0, 0), 5)
        assert (p.x, p.y) == (5, 6)

        q = point(1, 2)
        del q.x                       # the slot becomes NULL: a store re-adds it at the END of the insertion order
        bump(q, 7)
        assert list(vars(q)) == ['y', 'x'] and (q.x, q.y) == (7, 8)

        r = point(1, 2)
        _ = r.__dict__                # a materialized dict: the guard misses, the generic path writes the dict
        bump(r, 9)
        assert vars(r) == {'x': 9, 'y': 10}

        s = point(1, 2)
        s.__dict__ = {'z': 0}         # a replaced dict
        bump(s, 3)
        assert vars(s) == {'z': 0, 'x': 3, 'y': 4}

        sub = type('Sub', (point,), {})
        assert vars(bump(sub(0, 0), 2)) == {'x': 2, 'y': 3}

        seen: list = []
        point.y = property(lambda self: 'p', lambda self, v: seen.append(v))  # a data descriptor: the version moves
        t = bump(point.__new__(point), 4)
        assert seen == [5] and t.x == 4


def test_store_attr_slots() -> None:
    with _jit():
        vec, _ = _make_slotted()

        def setx(v, x):  # noqa: ANN001, ANN202
            v.x = x
            return v

        md = _tier_up(setx, vec(0, 0), 1)
        assert [e.kind for e in (md.get('store_cache') or {}).values()] == ['slot']
        big = 10 ** 30
        for i in range(20):
            assert setx(vec(0, 0), big + i).x == big + i
        unset = vec.__new__(vec)
        assert setx(unset, 3).x == 3      # storing into an unset slot
        sub = type('Sub', (vec,), {'__slots__': ()})
        assert setx(sub(1, 2), 5).x == 5


def test_store_attr_concurrent_writers() -> None:
    # several threads storing through the cache into shared instances while others read: every read sees a whole value
    # some writer stored, and nothing leaks or double-frees (the old values are released after unlocking)
    with _jit():
        point, read = _make()

        def store(p, v):  # noqa: ANN001, ANN202
            p.x = v
            p.y = (v,)

        _tier_up(store, point(0, 0), [0])
        _tier_up(read, point(0, 0))
        shared = [point([0], (0,)) for _ in range(8)]
        stop = threading.Event()
        errors: list = []

        def writer() -> None:
            n = 0
            while not stop.is_set():
                for p in shared:
                    n += 1
                    store(p, [n])

        def reader() -> None:
            try:
                while not stop.is_set():
                    for p in shared:
                        x, y = read(p)
                        if not (isinstance(x, list) and isinstance(y, tuple)):
                            errors.append((x, y))
            except Exception as e:  # noqa: BLE001
                errors.append(e)

        threads = [threading.Thread(target=writer) for _ in range(3)]
        threads += [threading.Thread(target=reader) for _ in range(2)]
        for t in threads:
            t.start()
        time.sleep(1.0)
        stop.set()
        for t in threads:
            t.join()
        assert not errors, errors[:3]
