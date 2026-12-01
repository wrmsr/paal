# ruff: noqa: ANN001, ANN201, ANN202, ANN204, S101
"""
`super().name(...)` in a method (lifting.attributes.load_super, docs/87): where self's type is known, what the lookup
finds - the first `name` after the method's own class in that type's MRO - is found when the code is made, and the
call is of that function, a constant: no `super` object, no walk. Held to the interpreter on every way out - a self
of another class, an MRO that changes, a class in it that changes - and seen to be the function, known to its call.
"""
import pytest

from ..testing import check
from ..testing import drive
from ..testing import graph_of
from ..testing import hir_session


##


_SRC = """
class Base:
    def __init__(self, a):
        self.a = a

    def describe(self):
        return 'base'

    def twice(self, x):
        return x * 2

    @classmethod
    def named(cls):
        return cls.__name__


class Mid(Base):
    def __init__(self, a, b):
        super().__init__(a)
        self.b = b

    def describe(self):
        return 'mid:' + super().describe()

    @classmethod
    def named(cls):
        return 'a ' + super().named()

    @property
    def shown(self):
        return super().describe()


class Leaf(Mid):
    def describe(self):
        return 'leaf:' + super().describe()

    def twice(self, x):
        return super().twice(x) + 1


class Other(Mid):
    def describe(self):
        return 'other'


class Left(Base):
    def describe(self):
        return 'left:' + super().describe()


class Right(Base):
    def describe(self):
        return 'right'


class Both(Left, Right):
    pass


class Inserted(Base):
    def describe(self):
        return 'inserted'


def make(a, b):
    m = Mid(a, b)
    return m.a, m.b


def say(x):
    return x.describe()


def double(x, n):
    return x.twice(n)


def name_of(c):
    return c.named()


def show(x):
    return x.shown
"""


def _ns() -> dict:
    ns: dict = {'__name__': 'paal_hir_super'}
    exec(compile(_SRC, '<hir-super>', 'exec'), ns)  # noqa: S102
    return ns


def test_super_is_the_interpreters_on_every_way_out() -> None:
    ns = _ns()
    base, mid, leaf, other, left, both = (ns[n] for n in ('Base', 'Mid', 'Leaf', 'Other', 'Left', 'Both'))
    cases: list[tuple[str, list, list]] = [
        ('make', [(1, 2), ('a', None)], [(2.5, [1]), (None, None)]),
        ('say', [(leaf(1, 2),)], [(mid(1, 2),), (other(1, 2),), (base(1),), (both(1),), (3,)]),
        ('say', [(both(1),)], [(left(1),), (leaf(1, 2),), (None,)]),
        ('double', [(leaf(1, 2), 3)], [(leaf(1, 2), 2.5), (leaf(1, 2), 'x'), (mid(1, 2), 3), (leaf(1, 2), None)]),
        ('name_of', [(mid,), (leaf,)], [(base,), (mid(1, 2),), (3,)]),
        ('show', [(mid(1, 2),)], [(leaf(1, 2),), (other(1, 2),), (3,)]),
    ]
    for name, typical, others in cases:
        check(ns[name], typical, others)
    # ... and each method that says `super()`, as the function it is: a self of a subclass finds something else
    ns = _ns()
    mid, leaf, other, left, both = (ns[n] for n in ('Mid', 'Leaf', 'Other', 'Left', 'Both'))
    check(mid.describe, [(mid(1, 2),)], [(leaf(1, 2),), (other(1, 2),)])
    check(left.describe, [(both(1),)], [(left(1),)])
    check(left.describe, [(left(1),)], [(both(1),)])
    check(leaf.twice, [(leaf(1, 2), 4)], [(leaf(1, 2), 1.5), (leaf(1, 2), 'ab')])
    check(mid.__init__, [(lambda: (mid.__new__(mid), 1, 2))], [(lambda: (leaf.__new__(leaf), 1, 2))])


@pytest.mark.parametrize(('cls', 'method', 'args'), [
    ('Mid', 'describe', ()),
    ('Leaf', 'twice', (4,)),
    ('Left', 'describe', ()),
])
def test_what_super_finds_is_a_constant_and_its_call_knows_it(cls, method, args) -> None:
    ns = _ns()
    fn = getattr(ns[cls], method)
    made = ns[cls](1, 2) if cls != 'Left' else ns[cls](1)
    with hir_session():
        for _ in range(300):
            fn(made, *args)
        drive(fn, [(made, *args)])
        graph = graph_of(fn)
    assert 'LOAD_SUPER_ATTR' not in graph and 'GuardType' in graph, graph
    # (the method found is called as the function it is - spliced, or by the call that knows its callee)
    assert ' CALL ' not in graph, graph


def test_a_change_to_the_classes_is_seen() -> None:
    ns = _ns()
    mid, leaf, base, inserted = ns['Mid'], ns['Leaf'], ns['Base'], ns['Inserted']
    say = ns['say']
    obj = leaf(1, 2)
    with hir_session():
        drive(say, [(obj,)])
        drive(mid.describe, [(obj,)])
        drive(leaf.describe, [(obj,)])
        assert 'LOAD_SUPER_ATTR' not in graph_of(mid.describe)
        for _ in range(50):
            assert say(obj) == 'leaf:mid:base'
        base.describe = lambda self: 'changed'  # (what the lookup finds, replaced)
        for _ in range(50):
            assert say(obj) == 'leaf:mid:changed'
        mid.__bases__ = (inserted,)  # (and the classes after the method's own, another list)
        for _ in range(50):
            assert say(obj) == 'leaf:mid:inserted'
        del base.describe
        mid.__bases__ = (base,)
        for _ in range(50):
            with pytest.raises(AttributeError):
                say(obj)


_POLY_SUPER_SRC = """
class Base:
    def __init__(self, x):
        self.x = x

    def score(self, d):
        return self.x + d


class Mid(Base):
    def __init__(self, x):
        super(Mid, self).__init__(x)

    def score(self, d):
        return super(Mid, self).score(d) * 2


class SubA(Mid):
    pass


class SubB(Mid):
    pass


class SubC(Mid):
    pass


def run_all(objs, d):
    t = 0
    for o in objs:
        t += o.score(d)
    return t
"""


def test_explicit_two_arg_and_polymorphic_super_method() -> None:
    """Wave 4: explicit `super(Cls, self).m()` and 2..6-way polymorphic receiver `LOAD_SUPER_ATTR` PICs."""

    ns: dict = {'__name__': 'paal_hir_super_poly'}
    exec(compile(_POLY_SUPER_SRC, '<hir-super-poly>', 'exec'), ns)  # noqa: S102
    base, mid = ns['Base'], ns['Mid']
    sub_a, sub_b, sub_c = ns['SubA'], ns['SubB'], ns['SubC']
    run_all = ns['run_all']

    objs = [sub_a(1), sub_b(2), sub_c(3)] * 4
    want = run_all(objs, 5)
    with hir_session(direct_entries=True):
        drive(run_all, [(objs, 5)], until=mid.score)
        g = graph_of(mid.score)
        assert 'LOAD_SUPER_ATTR' not in g, g
        assert run_all(objs, 5) == want
        base.score = lambda self, d: self.x - d
        assert run_all(objs, 5) == sum((o.x - 5) * 2 for o in objs)
