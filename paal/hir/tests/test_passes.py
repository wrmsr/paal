"""Tests for HIR middle-end optimization passes: FoldConstants and EliminateGuards."""
from .. import testing
from ..testing import check
from ..testing import drive
from ..testing import graph_of
from ..testing import hir_session


##


_PASSES_SRC = """
class Box:
    def __init__(self, x, y):
        self.x = x
        self.y = y

    def read_pair(self):
        return self.x + self.y

    def use_twice(self):
        return self.read_pair() + self.x


def const_flag_branch(x, flag):
    if flag:
        return x + 10
    return x + 20


def call_const_flag(x):
    return const_flag_branch(x, True)


def sum_list_spliced(xs):
    total = 0
    for x in xs:
        total += x
    return total


def use_sum_list(xs):
    return sum_list_spliced(xs)


def unbox_across_call(x, items):
    a = x + 1
    items.append(a)
    return x + 2


def call_use_twice(b):
    return b.use_twice()


def mutate_class_between(obj, mutate):
    a = obj.x
    mutate(obj)
    return a + obj.x
"""


def _ns() -> dict:
    ns: dict = {'__name__': 'paal_hir_passes'}
    exec(compile(_PASSES_SRC, '<paal_hir_passes>', 'exec'), ns)  # noqa: S102
    return ns


def test_fold_constants_and_eliminate_guards_reduce_ir() -> None:
    ns = _ns()
    box = ns['Box']
    with hir_session():
        # Repeated GuardType / GuardUnshadowed across nested pure spliced calls on `self` are deduplicated.
        drive(ns['call_use_twice'], [(box(3, 4),)])
        g_twice = graph_of(ns['call_use_twice'])
        assert g_twice.count('GuardType Box') == 1, g_twice
        assert g_twice.count('GuardUnshadowed Box') == 1, g_twice

        # Constant branch inside spliced helper is pruned away completely.
        drive(ns['call_const_flag'], [(5,)])
        g_flag = graph_of(ns['call_const_flag'])
        assert 'ConstInt 20' not in g_flag and 'Const 20' not in g_flag, g_flag

        # Trivial self-referencing loop phi (`phi v8 v9`) for for_iter iterator is eliminated!
        drive(ns['use_sum_list'], [([1, 2, 3],)])
        g_sum = graph_of(ns['use_sum_list'])
        assert 'for_iter list' in g_sum, g_sum
        assert 'GetIter list' in g_sum, g_sum
        # Only `total` (int) and `x` (ref) need phis in the loop header, NOT the invariant iterator!
        header_line = g_sum.split('spliced bb')[1].split('for_iter')[0]
        assert header_line.count('= phi ') == 2, header_line

        # Immutable UnboxInt on parameter `x` is reused across `items.append(...)` call!
        drive(ns['unbox_across_call'], [lambda: (5, [])])
        g_unbox = graph_of(ns['unbox_across_call'])
        assert g_unbox.count('UnboxInt v0') == 1, g_unbox


def test_mutable_guards_not_eliminated_across_python_calls(monkeypatch) -> None:
    monkeypatch.setattr(testing, 'REFS_CALLS', 8)
    ns = _ns()
    box = ns['Box']

    class AltBox:
        def __init__(self):
            self.x = 100

    def noop(o):
        pass

    def swap_class(o):
        o.__class__ = AltBox
        o.x = 100

    check(ns['call_use_twice'], [(box(3, 4),)], [(box(0, 1),), (box(-5, 2),)])
    check(ns['call_const_flag'], [(5,), (0,)], [(-3,)])
    check(ns['use_sum_list'], [([1, 2, 3],), ([],)], [([10],)])
    check(ns['unbox_across_call'], [lambda: (5, [])], [lambda: (-1, [1])])
    check(ns['mutate_class_between'], [lambda: (box(3, 4), noop)], [lambda: (box(3, 4), swap_class)])
