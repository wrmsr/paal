# ruff: noqa: ANN001, ANN201, ANN202, ANN204, S101
"""
`type(x)` and `isinstance(x, C)` as instructions of the graph (paal.hir.lifting.calls): the builtin is known to be
the builtin - a global read of a definition leaves it on the stack as a constant behind its guard - so `type(x)` is
a load, and `isinstance` a load and a comparison where the object's type is the class asked about, the interpreter's
own function otherwise: called with the frame in order, since an `__instancecheck__` is Python and an error is an
error.
"""
import abc
import typing as ta
from unittest import mock

import pytest

from ..testing import check
from ..testing import drive
from ..testing import graph_of
from ..testing import hir_session


##


_SRC = """
import abc


class Base:
    pass


class Sub(Base):
    pass


class Other:
    pass


class Sized(abc.ABC):
    @classmethod
    def __subclasshook__(cls, c):
        return hasattr(c, 'size')


class HasSize:
    size = 3


class Loud(type):
    seen = 0

    def __instancecheck__(cls, obj):
        Loud.seen += 1
        return obj == 'yes'


class Asked(metaclass=Loud):
    pass


def kind(x):
    t = type(x)
    if t is int:
        return 'int'
    if t is Base:
        return 'base'
    return t.__name__


def is_base(x):
    if isinstance(x, Base):
        return 1
    return 0


def is_either(x):
    return isinstance(x, (Base, int))


def is_sized(x):
    return isinstance(x, Sized)


def is_asked(x):
    return isinstance(x, Asked), Loud.seen > 0


def is_what(x, c):
    try:
        return isinstance(x, c)
    except TypeError as e:
        return type(e).__name__


def count_bases(xs):
    n = 0
    for x in xs:
        if isinstance(x, Base):
            n += 1
    return n
"""


def _ns() -> dict:
    ns: dict = {'__name__': 'paal_hir_builtin_calls'}
    exec(compile(_SRC, '<hir-builtin-calls>', 'exec'), ns)  # noqa: S102
    return ns


def test_type_and_isinstance_are_the_interpreters_on_every_way_out() -> None:
    ns = _ns()
    base, sub, other = ns['Base'], ns['Sub'], ns['Other']
    spec = mock.Mock(spec=base)  # (not a Base, and `isinstance` says it is: its `__class__` answers)
    cases: list[tuple[ta.Any, list, list]] = [
        (ns['kind'], [(base(),), (3,)], [(sub(),), (2.5,), (None,), ('s',)]),
        (ns['is_base'], [(base(),)], [(sub(),), (other(),), (3,), (spec,), (None,)]),
        (ns['is_either'], [(base(),), (3,)], [(sub(),), (True,), (other(),), ('s',)]),
        (ns['is_sized'], [(ns['HasSize'](),)], [(other(),), (3,)]),
        (ns['is_asked'], [('yes',)], [('no',), (ns['Asked'](),)]),
        (ns['is_what'], [(base(), base)], [(3, 3), (3, (int, 'x')), (sub(), base), (other(), abc.ABC)]),
        (ns['count_bases'], [([base(), other(), sub(), 3],)], [([],), ([spec, base()],)]),
    ]
    for fn, typical, others in cases:
        check(fn, typical, others)


@pytest.mark.parametrize(('name', 'args', 'op'), [
    ('kind', (3,), 'TypeOf'),
    ('is_base', (None,), 'IsInstance'),
    ('count_bases', ([],), 'IsInstance'),
])
def test_the_call_is_an_instruction_of_the_graph(name, args, op) -> None:
    ns = _ns()
    fn = ns[name]
    typical = {'kind': [(ns['Base'](),), (3,)], 'is_base': [(ns['Base'](),)],
               'count_bases': [([ns['Base'](), ns['Other']()],)]}[name]
    with hir_session():
        drive(fn, typical)
        graph = graph_of(fn)
        fn(*args)
    assert op in graph and 'Generic CALL' not in graph, graph

