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


def read_field_twice_pure(b):
    a = b.x
    c = b.x
    return a + c


def store_then_read_field(b, v):
    b.x = v
    return b.x


def make_and_read_fresh(v, w):
    b = Box(v, w)
    return b.x + b.y


class CalcBox:
    def __init__(self, x, y):
        self.x = x
        self.y = y

    def set_and_read(self, v):
        self.x = v
        return self.x


def call_set_and_read(b, v):
    return b.set_and_read(v)


def fold_int_identities(x):
    a = x + 0
    b = a * 1
    c = b - b
    return a + b + c + (3 * 4)


def len_tuple_twice(t, mutate):
    a = len(t)
    mutate()
    return a + len(t)


def poly_helper(o):
    return o.x


def call_poly_with_known_box(v):
    b = Box(v, 1)
    return poly_helper(b)


def loop_hoist_str_len(s, n):
    total = 0
    for i in range(n):
        total += len(s) + i
    return total


def small_and_big_int_returns(x, y):
    return x + y


def int_binary_bounds(x, y):
    return (x + y, x - y, x * y)


def pending_len_materialized_in_diamond(s, fn):
    # Pending int local `sl = len(s)` materialized on two branches inside a loop must survive the back-edge join.
    sl = len(s)
    i = 0
    total = 0
    while i < sl:
        if i % 2 == 0:
            total += fn(i)
        else:
            total += fn(i + 1)
        i += 1
    return total + sl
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


def test_forward_loads_folding_and_small_int_boxing(monkeypatch) -> None:
    monkeypatch.setattr(testing, 'REFS_CALLS', 8)
    ns = _ns()
    box = ns['Box']

    class Other:
        def __init__(self, x):
            self.x = x

    def noop():
        pass

    with hir_session():
        # Duplicate LoadField across pure span is forwarded to Dup (only 1 LoadField remains!).
        drive(ns['read_field_twice_pure'], [(box(3, 4),)])
        g_dup = graph_of(ns['read_field_twice_pure'])
        assert g_dup.count('LoadField ') == 1, g_dup

        # Fresh constructor stores forward directly to subsequent LoadFields (0 LoadField remains!).
        drive(ns['make_and_read_fresh'], [(3, 4)])
        g_fresh = graph_of(ns['make_and_read_fresh'])
        assert g_fresh.count('LoadField ') == 0, g_fresh

        # StoreField inside a spliced method forwards directly to subsequent LoadField (0 LoadField remains!).
        cbox = ns['CalcBox']
        drive(ns['call_set_and_read'], [lambda: (cbox(1, 2), 9)])
        g_calc = graph_of(ns['call_set_and_read'])
        assert g_calc.count('LoadField ') == 0, g_calc

        # Algebraic int identities fold away (+0, *1, b-b, 3*4 -> 12).
        drive(ns['fold_int_identities'], [(7,)])
        g_fold = graph_of(ns['fold_int_identities'])
        assert 'ConstInt 12' in g_fold, g_fold
        assert g_fold.count('IntBinary ') == 2, g_fold

        # Immutable tuple Length CSE survives across Python calls.
        drive(ns['len_tuple_twice'], [((1, 2, 3), noop)])
        g_len = graph_of(ns['len_tuple_twice'])
        assert g_len.count('Length tuple') == 1, g_len

        # Polymorphic helper called with known Box prunes the dead Other arm via IsTypeVersion folding.
        drive(ns['poly_helper'], [(box(1, 2),), (Other(3),)])
        drive(ns['call_poly_with_known_box'], [(5,)])
        g_poly = graph_of(ns['call_poly_with_known_box'])
        assert 'Other' not in g_poly, g_poly

        drive(ns['pending_len_materialized_in_diamond'], [('abcd', lambda x: x)])
        g_diam = graph_of(ns['pending_len_materialized_in_diamond'])
        assert 'Length str' in g_diam, g_diam

    # Semantic + exact refcount verification including boundary values around small-int [-5, 256] and 2**30 compact.
    check(ns['read_field_twice_pure'], [(box(3, 4),)], [(box(-1000, 2),), (box('a', 'b'),)])
    check(ns['store_then_read_field'], [lambda: (box(1, 2), 9)], [lambda: (box(1, 2), [1, 2])])
    check(ns['make_and_read_fresh'], [(3, 4)], [(-5, 256), (10000, 20000)])
    check(ns['call_set_and_read'], [lambda: (ns['CalcBox'](1, 2), 9)], [lambda: (ns['CalcBox'](1, 2), 'hi')])
    check(ns['fold_int_identities'], [(7,)], [(0,), (-100000,)])
    check(ns['len_tuple_twice'], [((1, 2, 3), noop)], [((), noop)])
    check(ns['loop_hoist_str_len'], [('abc', 4)], [('hello', 0), ('x', 5)])
    check(
        ns['pending_len_materialized_in_diamond'],
        [('abcd', lambda x: x)],
        [('', lambda x: x), ('xyz', lambda x: x * 2)],
    )
    check(
        ns['small_and_big_int_returns'],
        [(0, 1), (10, 20)],
        [(-5, 0), (-6, 0), (256, 0), (257, 0), ((1 << 29) - 1, 1 << 29), (1 << 29, 1 << 29), (-(1 << 29), -(1 << 29))],
    )
    check(
        ns['int_binary_bounds'],
        [(3, 4)],
        [
            ((1 << 30) - 1, 0),
            ((1 << 30) - 1, 1),
            (-((1 << 30) - 1), 0),
            (-((1 << 30) - 1), -1),
            (1 << 15, 1 << 15),
            (-(1 << 15), 1 << 15),
        ],
    )
