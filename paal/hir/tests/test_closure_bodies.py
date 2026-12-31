# ruff: noqa: ANN001, ANN201, ANN202, ANN204, S101
"""
The body of a closure spliced into its caller (docs/87). A body has no frame for its cells to be in; the function it
is of is known as an object where it is spliced, and a function's cells are its own for good - so a free variable is
read from a cell that is a constant of the caller's code: its value as it is now; or, where it holds a definition (a
function, a class), that definition as a constant behind a guard on the cell's word - something a call can know.
Held to the interpreter on every way out, with a cell that is rebound, and with a body the interpreter finishes: the
frame it is given has the function's cells in it.
"""
import pytest

from ...testing import wait_jit_idle
from ..testing import check
from ..testing import drive
from ..testing import graph_of
from ..testing import hir_session


##


_SRC = """
def make_adder(n):
    def add(x):
        return x + n
    return add


add3 = make_adder(3)


def use_add(x):
    return add3(x) * 2


def make_checker(kind):
    def is_kind(x):
        return isinstance(x, kind)
    return is_kind


is_int = make_checker(int)


def count_ints(xs):
    n = 0
    for x in xs:
        if is_int(x):
            n += 1
    return n


def double(x):
    return x * 2


def make_caller(f):
    def call(x):
        return f(x) + 1
    return call


call_double = make_caller(double)


def use_call(x):
    return call_double(x)


class Tally:
    def __init__(self):
        self.n = 0


def make_bumper(tally):
    def bump(x):
        tally.n = tally.n + x
        if x > 100:
            return str(tally.n)
        return tally.n
    return bump


TALLY = Tally()
bump = make_bumper(TALLY)


def use_bump(x):
    TALLY.n = 10
    return bump(x), TALLY.n


class Shape:
    def __init__(self, w, h):
        self.w = w
        self.h = h


def make_scaled(k):
    def area(self):
        return self.w * self.h * k
    return area


Shape.area = make_scaled(2)


def area_of(s):
    return s.area()
"""


def _ns() -> dict:
    ns: dict = {'__name__': 'paal_hir_closure_bodies'}
    exec(compile(_SRC, '<hir-closure-bodies>', 'exec'), ns)  # noqa: S102
    return ns


def _spliced(fn, argsets) -> str:
    """`fn`'s graph once its calls are bodies: a compile made before a callee had a profile is made again."""

    drive(fn, argsets)
    text = graph_of(fn)
    for _ in range(30):
        if 'CallKnown' not in text and ' CALL ' not in text:
            break
        for _ in range(80):
            for args in argsets:
                fn(*args)
        assert wait_jit_idle()
        text = graph_of(fn)
    return text


def test_closure_bodies_are_the_interpreters_on_every_way_out() -> None:
    ns = _ns()
    shape = ns['Shape']
    cases: list[tuple[str, list, list]] = [
        ('use_add', [(1,), (5,)], [(2.5,), ('a',), (None,), (2 ** 40,)]),
        ('count_ints', [([1, 'a', 2, None],), ([],)], [([True, 2.5],), (None,), ((1, 2),)]),
        ('use_call', [(1,), (7,)], [(2.5,), ('a',), (None,)]),
        ('use_bump', [(1,), (2,)], [(500,), (2.5,), ('a',)]),
        ('area_of', [(shape(2, 3),), (shape(1, 1),)], [(shape(2.5, 2),), (shape('a', 2),), (3,)]),
    ]
    for name, typical, others in cases:
        check(ns[name], typical, others)


@pytest.mark.parametrize(('name', 'argsets', 'has'), [
    ('use_add', [(1,), (5,)], 'LoadField'),
    ('count_ints', [([1, 'a', 2, None],)], 'GuardCell'),
    ('use_call', [(1,), (7,)], 'GuardCell'),
    ('area_of', None, 'LoadField'),
])
def test_a_closures_body_is_spliced(name, argsets, has) -> None:
    ns = _ns()
    fn = ns[name]
    if argsets is None:
        argsets = [(ns['Shape'](2, 3),)]
    with hir_session():
        for _ in range(300):
            ns['add3'](1)
            ns['is_int'](1)
            ns['call_double'](1)
            ns['double'](1)
            ns['Shape'](1, 2).area()
        graph = _spliced(fn, argsets)
    assert has in graph and 'CallKnown' not in graph and ' CALL ' not in graph, graph


def test_a_cell_rebound_is_seen() -> None:
    ns = _ns()
    use_add, count_ints, use_call = ns['use_add'], ns['count_ints'], ns['use_call']
    with hir_session():
        for _ in range(300):
            ns['add3'](1)
            ns['is_int'](1)
            ns['call_double'](1)
            ns['double'](1)
        for fn, argsets in ((use_add, [(1,), (5,)]), (count_ints, [([1, 'a', 2, None],)]), (use_call, [(1,), (7,)])):
            _spliced(fn, argsets)
        assert use_add(1) == 8 and count_ints([1, 'a', 2]) == 2 and use_call(3) == 7
        ns['add3'].__closure__[0].cell_contents = 10  # (a value: read where it is, every time)
        ns['is_int'].__closure__[0].cell_contents = str  # (a definition: the guard on the cell's word misses)
        ns['call_double'].__closure__[0].cell_contents = lambda x: -x
        for _ in range(100):
            assert use_add(1) == 22 and count_ints([1, 'a', 2]) == 1 and use_call(3) == -2


def test_a_body_the_interpreter_finishes_has_its_cells() -> None:
    ns = _ns()
    use_bump, tally = ns['use_bump'], ns['TALLY']
    with hir_session():
        for _ in range(300):
            ns['bump'](0)
        graph = _spliced(use_bump, [(1,), (2,)])
        assert 'StoreField' in graph and 'CallKnown' not in graph, graph
        for _ in range(50):
            # (past the store the body comes to a call it has no form for: the interpreter finishes it, in a frame
            # made for it - and reads the cell again, from the frame. What the body stored is stored once.)
            assert use_bump(500) == ('510', 510) and tally.n == 510
            assert use_bump(1) == (11, 11)
