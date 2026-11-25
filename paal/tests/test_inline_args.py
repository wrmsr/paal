"""
Inlined calls whose bodies read their arguments' attributes (docs/43): `v.dot(w)` with the method load and its CALL
separated by the argument's computation, and `qty(o)` as a function-call plan. Each argument read carries its own
type-version guard from the callee's feedback; a miss is the inline deopt, which re-runs only the CALL in the
interpreter - so an argument computed with a side effect must still have run exactly once.
"""
import pytest

from ..testing import drive_to_optimized
from ..testing import jit_session
from ..testing import native_backend
from ..testing import wait_compiled


##


class _Vec:
    __slots__ = ('x', 'y')

    def __init__(self, x, y):  # noqa: ANN001
        self.x = x
        self.y = y

    def dot(self, o):  # noqa: ANN001, ANN201
        return self.x * o.x + self.y * o.y


class _Plain:
    def __init__(self, x, y):  # noqa: ANN001
        self.x = x
        self.y = y


class _Order:
    def __init__(self, qty):  # noqa: ANN001
        self.qty = qty


def _qty(o):  # noqa: ANN001, ANN202
    return o.qty * 2


_CALLS = [0]


def _make_w(x):  # noqa: ANN001, ANN202
    _CALLS[0] += 1
    return x


def dots(vs, w):  # noqa: ANN001, ANN202
    s = 0
    for v in vs:
        s = s + v.dot(w)
    return s


def dots_side_effect(vs, w):  # noqa: ANN001, ANN202
    s = 0
    for v in vs:
        s = s + v.dot(_make_w(w))  # the argument's computation precedes the inlined call
    return s


def quantities(os):  # noqa: ANN001, ANN202
    t = 0
    for o in os:
        t = t + _qty(o)
    return t


def _settle(fn, *args) -> None:  # noqa: ANN001, ANN002
    drive_to_optimized(fn, *args)


@pytest.fixture(autouse=True)
def _native():  # noqa: ANN202
    if not native_backend():
        pytest.skip('no native backend for this arch')


def test_method_with_an_argument_is_inlined_and_argument_guards_miss_correctly() -> None:
    vs = [_Vec(i, i + 1) for i in range(20)]
    w = _Vec(2, 3)
    with jit_session(threshold=1):
        for _ in range(60):
            vs[0].dot(w)
        assert wait_compiled(_Vec.dot) == 'READY'
        _settle(dots, vs, w)
        assert dots(vs, w) == sum(v.x * 2 + v.y * 3 for v in vs)

        assert dots(vs, _Plain(5, 7)) == sum(v.x * 5 + v.y * 7 for v in vs)  # another argument type: deopt
        with pytest.raises(AttributeError):
            dots(vs, object())
        big = _Vec(10 ** 30, 1)
        assert dots(vs, big) == sum(v.x * 10 ** 30 + v.y for v in vs)    # not a compact int: the body's int guard
        assert dots(vs, w) == sum(v.x * 2 + v.y * 3 for v in vs)


def test_an_argument_with_a_side_effect_runs_once_per_call() -> None:
    vs = [_Vec(i, 1) for i in range(10)]
    w = _Vec(1, 1)
    with jit_session(threshold=1):
        for _ in range(60):
            vs[0].dot(w)
        assert wait_compiled(_Vec.dot) == 'READY'
        _settle(dots_side_effect, vs, w)
        for arg in (w, _Plain(3, 4), _Vec(10 ** 30, 2)):
            _CALLS[0] = 0
            assert dots_side_effect(vs, arg) == sum(v.x * arg.x + v.y * arg.y for v in vs)
            assert _CALLS[0] == len(vs)


def test_a_function_reading_its_argument_is_inlined() -> None:
    os = [_Order(i) for i in range(20)]
    with jit_session(threshold=1):
        for _ in range(60):
            _qty(os[1])
        assert wait_compiled(_qty) == 'READY'
        _settle(quantities, os)
        assert quantities(os) == sum(o.qty * 2 for o in os)

        class Sub(_Order):
            @property
            def qty(self):  # noqa: ANN202
                return 100

        assert quantities([*os, Sub.__new__(Sub)]) == sum(o.qty * 2 for o in os) + 200
        unset = _Order(1)
        del unset.qty
        with pytest.raises(AttributeError):
            quantities([unset])
        assert quantities(os) == sum(o.qty * 2 for o in os)
