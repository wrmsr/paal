"""
The first forms (docs/66): instance attributes and slots read where the interpreter found them, int and float
arithmetic - each against the interpreter, on what it was specialized for and on what it was not.
"""
import typing as ta

from ...testing import native_backend
from ..testing import check


class P:
    def __init__(self, x: ta.Any, y: ta.Any) -> None:
        self.x = x
        self.y = y


class S:
    __slots__ = ('x', 'y')

    def __init__(self, x: ta.Any, y: ta.Any) -> None:
        self.x = x
        self.y = y


class Q:  # (another type with the same attributes: a P-specialized read's guard sends it the long way)
    def __init__(self, x: ta.Any, y: ta.Any) -> None:
        self.y = y
        self.x = x


def _fresh(src: str, name: str) -> ta.Any:
    ns: dict = {'__builtins__': __builtins__}
    exec(compile(src, f'<rote-{name}>', 'exec'), ns)  # noqa: S102
    return ns[name]


def test_instance_values_and_slots() -> None:
    if not native_backend():
        return
    f = _fresh('def f(o):\n    return o.x, o.y, o.x\n', 'f')
    check(f, [(P(1, 2),), (P('a', None),)], expect_forms={'LOAD_ATTR_INSTANCE_VALUE'},
          then=[(Q(3, 4),), (S(5, 6),), (object(),), (3,)])
    g = _fresh('def g(o):\n    return o.x, o.y\n', 'g')
    check(g, [(S(1, 2),), (S([], {}),)], expect_forms={'LOAD_ATTR_SLOT'}, then=[(P(3, 4),), (None,)])


def test_an_attribute_that_went_away() -> None:
    if not native_backend():
        return
    f = _fresh('def f(o):\n    return o.x\n', 'f')
    gone = P(1, 2)
    del gone.x
    unset = S.__new__(S)
    check(f, [(P(1, 2),)], expect_forms={'LOAD_ATTR_INSTANCE_VALUE'}, then=[(gone,)])
    g = _fresh('def g(o):\n    return o.x\n', 'g')
    check(g, [(S(1, 2),)], expect_forms={'LOAD_ATTR_SLOT'}, then=[(unset,)])


def test_int_and_float_arithmetic() -> None:
    if not native_backend():
        return
    f = _fresh('def f(a, b):\n    return a + b, a - b, a * b\n', 'f')
    check(f, [(1, 2), (100, 7), (-5, 5)],
          expect_forms={'BINARY_OP_ADD_INT', 'BINARY_OP_SUBTRACT_INT', 'BINARY_OP_MULTIPLY_INT'},
          then=[(10**30, 7), (1.5, 2), ('a', 'b'), (None, 1), (True, 2)])
    g = _fresh('def g(a, b):\n    return a + b, a - b, a * b\n', 'g')
    check(g, [(1.5, 2.25), (1e308, 1e308), (float('nan'), 0.0)],
          expect_forms={'BINARY_OP_ADD_FLOAT', 'BINARY_OP_SUBTRACT_FLOAT', 'BINARY_OP_MULTIPLY_FLOAT'},
          then=[(1, 2), (1.5, 2), ([], [])])


def test_a_loop_of_them() -> None:
    if not native_backend():
        return
    f = _fresh('def f(xs):\n    t = 0\n    for o in xs:\n        t += o.x * o.y\n    return t\n', 'f')
    xs = [P(i, i + 1) for i in range(50)]
    mixed = [P(1, 2), S(3, 4), Q(5.5, 2), P(7, 8)]
    check(f, [(xs,)], expect_forms={'LOAD_ATTR_INSTANCE_VALUE', 'BINARY_OP_MULTIPLY_INT', 'BINARY_OP_ADD_INT'},
          then=[(mixed,), ([],), ([P('a', 3)],)])
