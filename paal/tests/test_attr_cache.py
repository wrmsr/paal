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
from .. import install
from .. import shutdown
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
def _jit():  # noqa: ANN202
    if not native_backend():
        pytest.skip('no native backend for this arch')
    install(threshold=1, specialize=True)
    try:
        yield
    finally:
        shutdown()


def test_hits_read_the_instance_values() -> None:
    point, read = _make()
    big = 10 ** 30  # a non-immortal, non-deferred value: the owner-thread incref path
    md = _tier_up(read, point(1, big))
    assert len(md.get('attr_cache') or {}) == 2
    for i in range(100):
        assert read(point(i, big + i)) == (i, big + i)


def test_misses_fall_back_to_the_interpreters_answer() -> None:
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
    point, read = _make()
    _tier_up(read, point(1, 2))
    p = point(3, 4)
    assert read(p) == (3, 4)
    point.x = property(lambda self: 'from-property')  # a data descriptor now shadows the instance value
    assert read(p) == ('from-property', 4)
    del point.x
    assert read(p) == (3, 4)


def test_values_owned_by_another_thread() -> None:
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
    # readers on the cache's fast path while other threads keep replacing (and so freeing) the attribute values: every
    # read sees a whole, live value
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
