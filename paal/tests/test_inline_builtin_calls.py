"""
`type(x)` and `isinstance` inside an inlined body (docs/62). A body may run no Python - a deopt runs the call it
stands for again - so its isinstance is answered there only where that needs none: the exact type, a plain class by
the mro, an ABC's remembered answer. Anything else is the inline deopt; the function then runs compiled, on its own
frame, and its isinstance - a real one - leaves the answer for the next call. The shape is the user library's
`check.isinstance(v, spec)`: a class is the common spec, a tuple or `None` an arm the body's runs may never take.
"""
import collections.abc
import gc
import random
import sys
import time

import pytest

from ..runtime import _RUNTIME
from ..testing import drive_to_optimized
from ..testing import jit_session
from ..testing import native_backend
from ..testing import wait_jit_idle


_SRC = """
import abc
import collections.abc

class Checks:
    def _raise(self, exc, what, v, spec):
        raise exc(f'{what}: {v!r} {spec!r}')

    def _unpack(self, spec):
        if spec is None:
            return None.__class__
        return spec

    def isinstance(self, v, spec, msg=None):
        if not isinstance(
                v,
                spec if (st := type(spec)) is type or (st is tuple and all(type(x) is type for x in spec))
                else self._unpack(spec)):
            self._raise(TypeError, 'Must be instance', v, spec)
        return v

    def plain(self, v, spec):
        if not isinstance(v, spec):
            self._raise(TypeError, 'Must be instance', v, spec)
        return v

    def kind(self, v):
        return type(v)

    def same_kind(self, a, b):
        return type(a) is type(b)

check = Checks()

class A:
    pass

class B(A):
    pass

class Shape(abc.ABC):
    pass

class Square(Shape):
    pass

class Virtual:
    pass

Shape.register(Virtual)

def is_a(x):
    return check.isinstance(x, A)

def is_shape(x):
    return check.isinstance(x, Shape)

def plain_shape(x):
    return check.plain(x, Shape)

def is_seq(x):
    return check.isinstance(x, collections.abc.Sequence)

def is_pair(x):
    return check.isinstance(x, (A, int))

def is_none(x):
    return check.isinstance(x, None)

def kinds(x, y):
    return check.kind(x), check.same_kind(x, y)
"""


@pytest.fixture
def ns() -> dict:
    if not native_backend():
        pytest.skip('no native backend for this arch')
    out: dict = {}
    exec(compile(_SRC, '<inline_builtins>', 'exec'), out)  # noqa: S102
    return out


def _settle(fn, *args, rounds: int = 8) -> None:  # noqa: ANN001, ANN002
    drive_to_optimized(fn, *args)
    for _ in range(rounds):
        for _ in range(20):
            fn(*args)
        wait_jit_idle()


def test_a_class_spec_is_answered_in_the_body(ns: dict) -> None:
    is_a, a, b = ns['is_a'], ns['A'](), ns['B']()
    with jit_session(threshold=1):
        _settle(is_a, a)
        for _ in range(500):
            assert is_a(a) is a and is_a(b) is b
        with pytest.raises(TypeError, match='Must be instance: 5'):
            is_a(5)
        assert is_a(a) is a


def test_an_abc_spec_once_its_answer_is_remembered(ns: dict) -> None:
    is_shape, shape = ns['plain_shape'], ns['Shape']
    square, virtual = ns['Square'](), ns['Virtual']()
    with jit_session(threshold=1):
        _settle(is_shape, square)
        assert is_shape(virtual) is virtual
        for _ in range(500):
            assert is_shape(square) is square and is_shape(virtual) is virtual
        collections.abc.Hashable.register(type('Unhashable', (), {'__hash__': None}))
        assert is_shape(square) is square and is_shape(virtual) is virtual
        with pytest.raises(TypeError, match='Must be instance'):
            is_shape(7)
        late = type('Late', (), {})
        with pytest.raises(TypeError):
            is_shape(late())
        shape.register(late)
        obj = late()
        for _ in range(50):
            assert is_shape(obj) is obj


def test_every_kind_of_spec_matches_the_interpreter(ns: dict) -> None:
    ref: dict = {}
    exec(compile(_SRC, '<inline_builtins>', 'exec'), ref)  # noqa: S102

    def outcome(m: dict, name: str, make) -> tuple:  # noqa: ANN001
        x = make(m)
        try:
            return ('ok', m[name](x) is x)
        except TypeError as e:
            return ('TypeError', str(e).split(':')[0])

    makers = [
        lambda m: m['A'](), lambda m: m['B'](), lambda m: m['Square'](), lambda m: m['Virtual'](),
        lambda m: 5, lambda m: 'text', lambda m: [1], lambda m: (2,), lambda m: None, lambda m: 2.5, lambda m: m['A'],
    ]
    names = ['is_a', 'is_shape', 'plain_shape', 'is_seq', 'is_pair', 'is_none']
    rng = random.Random(7)
    script = [(rng.choice(names), rng.choice(makers)) for _ in range(400)]
    want = [outcome(ref, name, make) for name, make in script]
    with jit_session(threshold=1):
        for _ in range(6):
            assert [outcome(ns, name, make) for name, make in script] == want
            wait_jit_idle()
        # ... and each function called only with what passes: spliced, and still the same answers
        for name, make in (('is_a', makers[1]), ('is_shape', makers[2]), ('is_seq', makers[6]), ('is_none', makers[8])):
            x = make(ns)
            _settle(ns[name], x, rounds=4)
            assert ns[name](x) is x


def test_type_in_a_body(ns: dict) -> None:
    kinds = ns['kinds']
    with jit_session(threshold=1):
        _settle(kinds, 1, 2)
        for x, y in ((1, 2), (1, 'a'), ('a', 'b'), (None, None), (ns['A'](), ns['B']()), (int, str), (True, 1)):
            assert kinds(x, y) == (type(x), type(x) is type(y))
        # `type` rebound in the body's globals: the guard misses, and the call that runs is the new callable's
        ns['type'] = lambda v: 'shadowed'
        try:
            for _ in range(80):
                assert kinds(1, 2) == ('shadowed', True)
        finally:
            del ns['type']
        assert kinds(1, 'a') == (int, False)


def test_reference_counts(ns: dict) -> None:
    # the body's window - the builtin, its NULL, the arguments - is closed as the call's would be, and `type(x)` is a
    # reference of its own: nothing gained or lost over two thousand spliced calls, hits and deopts alike
    is_a, kinds, plain_shape = ns['is_a'], ns['kinds'], ns['plain_shape']
    a, b, square = ns['A'](), ns['B'](), ns['Square']()
    with jit_session(threshold=1):
        _settle(is_a, a)
        _settle(kinds, a, b)
        _settle(plain_shape, square)
        watched = [a, b, square, ns['A'], ns['B'], ns['Shape'], ns['check'], isinstance]

        def counts() -> list[int]:
            return [sys.getrefcount(o) for o in watched]

        def spin() -> None:
            for _ in range(2000):
                is_a(a)
                is_a(b)
                kinds(a, b)
                plain_shape(square)
            for _ in range(50):  # (and the deopts: a miss in the body, the call run by the interpreter)
                try:
                    is_a(5)
                except TypeError:
                    pass
                try:
                    plain_shape(a)
                except TypeError:
                    pass

        def _wait_scratch_retired() -> None:
            # Wait for idle `paal-scratch` threads to retire before sampling `isinstance` (a process-wide deferred-RC
            # builtin whose count can otherwise shift when a scratch thread exits mid-spin).
            deadline = time.monotonic() + 5.0
            while any(r.alive for r in _RUNTIME._runners) and time.monotonic() < deadline:  # noqa: SLF001
                time.sleep(0.02)

        # Two spins per round (100 deopts > HirEngine's RETIER_AFTER=64) so every deopting site settles first,
        # and warm `counts()` itself so `before` and `after` run in the same tier (deferred-RC objects differ by 1
        # between interpreted ceval and compiled LOAD_FAST_BORROW).
        for _ in range(10):
            compiles = _RUNTIME.compiles
            spin()
            spin()
            counts()
            wait_jit_idle()
            if _RUNTIME.compiles == compiles:
                break
        _wait_scratch_retired()
        gc.collect()
        before = counts()
        spin()
        wait_jit_idle()
        _wait_scratch_retired()
        gc.collect()
        assert counts() == before
