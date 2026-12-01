"""Tests for HIR middle-end optimization passes: FoldConstants and EliminateGuards."""
import types

from ... import get_code_state
from ...testing import wait_jit_idle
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

    def use_same_twice(self):
        return self.read_pair() + self.read_pair()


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


def call_use_same_twice(b):
    return b.use_same_twice()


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
        # Repeated GuardType / GuardUnshadowed across nested pure spliced calls on a normal `valid == 1` class
        # (`managed_dict=False`) are deduplicated to 1!
        drive(ns['call_use_twice'], [(box(3, 4),)])
        g_twice = graph_of(ns['call_use_twice'])
        assert g_twice.count('GuardType Box') == 1, g_twice
        assert g_twice.count('GuardUnshadowed Box') == 1, g_twice

        drive(ns['call_use_same_twice'], [(box(3, 4),)])
        g_same = graph_of(ns['call_use_same_twice'])
        assert g_same.count('GuardType Box') == 1, g_same
        assert g_same.count('GuardUnshadowed Box') == 1, g_same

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


def test_quiet_release_local_nofin_and_bool_int_arith() -> None:
    src = """
class Leaf:
    __slots__ = ('a', 'b')

    def __init__(self, a, b):
        self.a = a
        self.b = b


class Holder:
    __slots__ = ('leaf', 'tag')

    def __init__(self, leaf, tag):
        self.leaf = leaf
        self.tag = tag


def chained_field_reads(h):
    # Release of h.leaf is proven backed by h -> quiet Release -> GuardType Holder h is NOT re-emitted for h.tag!
    x = h.leaf.a + h.leaf.b
    return x + h.tag


def bitmask_loop(n):
    # Local `m` only holds int (IntBitop) -> SwapLocal(m) demotes Release -> Close!
    m = 0
    for i in range(n):
        m |= 1 << (i & 31)
    return m


def add_bool_to_int(x, flag):
    # (int, bool) arithmetic lifts to BoolToInt + IntBinary with zero Generic.
    return x + (not flag)


def big_int_promote(a, b):
    return (a + b) - b
"""
    ns: dict = {'__name__': 'paal_hir_wave3a'}
    exec(compile(src, '<hir-wave3a>', 'exec'), ns)  # noqa: S102
    h = ns['Holder'](ns['Leaf'](3, 4), 5)

    with hir_session():
        drive(ns['chained_field_reads'], [(h,)])
        g_chain = graph_of(ns['chained_field_reads'])
        assert ' quiet' in g_chain, g_chain
        # GuardType Holder should appear only ONCE (not re-emitted after Release of h.leaf)!
        assert g_chain.count('GuardType Holder@') == 1, g_chain

        drive(ns['bitmask_loop'], [(10,)])
        g_bit = graph_of(ns['bitmask_loop'])
        assert 'Release ' not in g_bit, g_bit

        drive(ns['add_bool_to_int'], [(10, 0), (10, 1)])
        g_bi = graph_of(ns['add_bool_to_int'])
        assert 'BoolToInt' in g_bi and 'Generic ' not in g_bi, g_bi

        # 2-digit ints (1 << 40) stay unboxed in IntBinary; >59-bit ints (1 << 70) trigger direct big_ints promotion!
        drive(ns['big_int_promote'], [(1, 2)])
        assert ns['big_int_promote'](1 << 40, 7) == (1 << 40)
        big = 1 << 70
        for _ in range(120):
            assert ns['big_int_promote'](big, 7) == big
        assert wait_jit_idle()
        g_big = graph_of(ns['big_int_promote'])
        assert 'IntArithObj add' in g_big, g_big

    check(ns['chained_field_reads'], [(h,)], [(ns['Holder'](ns['Leaf'](-100, 200), 7),)])
    check(ns['bitmask_loop'], [(8,)], [(0,), (64,)])
    check(ns['add_bool_to_int'], [(10, 0), (10, 1)], [(-5, True), (0, False), ((1 << 30) - 1, 0)])
    check(ns['big_int_promote'], [(1, 2)], [(1 << 40, 7), (-(1 << 50), 1 << 49)])


def test_wave4a_floordiv_mod_bool_phi_threading_and_spliced_dict_merge_delete() -> None:
    """
    Wave 4A:
    - `IntBinary` `floordiv` / `mod` with negative dividends (both power-of-2 bit-ops and non-pow2 / dynamic positive
      divisors) stays native with zero deopts.
    - `_thread_bool_phis` jump-threads `phi(ConstBool) -> Branch` joins (e.g. polymorphic `if node.left:`) so
      dominated `LoadField`/`GuardType` reuse fires.
    - Spliced callees with `BUILD_MAP; LOAD_FAST empty_kwargs; DICT_MERGE 1; CALL_FUNCTION_EX` and `DELETE_FAST`
      (the `asyncio.BaseEventLoop.create_task` pattern) stay native with zero deopts.
    """

    src = """
def pow2_divmod(x):
    return (x // 4, x % 4, x // 1, x % 1, x // 8, x % 8)


def general_divmod(x, y):
    return (x // 3, x % 3, x // y, x % y)


class Node:
    def __init__(self, val, left=None):
        self.val = val
        self.left = left


def read_left_val(n):
    if n.left:
        return n.left.val
    return -1


def _make_task(x, *, loop=None, name=None):
    return (x, loop, name)


def _create_task(x, loop, **kwargs):
    task = _make_task(x, loop=loop, **kwargs)
    try:
        return task
    finally:
        del task


def call_create_task(x, loop):
    return _create_task(x, loop)
"""
    ns: dict = {'__name__': 'paal_hir_wave4a'}
    exec(compile(src, '<hir-wave4a>', 'exec'), ns)  # noqa: S102

    p2 = ns['pow2_divmod']
    gd = ns['general_divmod']
    rl = ns['read_left_val']
    ct = ns['call_create_task']
    node_cls = ns['Node']

    check(
        p2,
        [(10,), (0,), (-1,)],
        [(-3,), (-4,), (-5,), (-7,), (-8,), (-9,), (-(1 << 30),), (1 << 29,)],
    )
    check(
        gd,
        [(10, 5), (0, 3)],
        [(-1, 3), (-3, 3), (-4, 3), (-7, 5), (-10, 1), (-1, 1), (7, -3), (-7, -3), (5, 0)],
    )
    n_some = node_cls(1, node_cls(42))
    n_none = node_cls(2, None)
    check(rl, [(n_some,), (n_none,)], [(node_cls(3, node_cls(-7)),), (node_cls(4, None),)])
    check(ct, [(1, 'L'), (2, 'M')], [(3, None), ([1, 2], 'Z')])

    with hir_session():
        p2_f = types.FunctionType(p2.__code__.replace(), p2.__globals__, 'pow2_divmod')
        gd_f = types.FunctionType(gd.__code__.replace(), gd.__globals__, 'general_divmod')
        rl_f = types.FunctionType(rl.__code__.replace(), rl.__globals__, 'read_left_val')
        ct_f = types.FunctionType(ct.__code__.replace(), ct.__globals__, 'call_create_task')

        drive(p2_f, [(10,)])
        drive(gd_f, [(10, 5)])
        drive(rl_f, [(n_some,), (n_none,)])
        drive(ct_f, [(1, 'L')])

        for x in (-100, -9, -8, -7, -5, -4, -3, -1, 0, 1, 3, 4, 7, 8, 99):
            assert p2_f(x) == (x // 4, x % 4, x // 1, x % 1, x // 8, x % 8)
            for y in (1, 2, 3, 5, 7):
                assert gd_f(x, y) == (x // 3, x % 3, x // y, x % y)
        assert get_code_state(p2_f)['deopts'] == 0
        assert get_code_state(gd_f)['deopts'] == 0

        # Bool-phi jump-threading exposes dominated `n.left` LoadField reuse (only 1 LoadField of `.left`, not 2).
        g_rl = graph_of(rl_f)
        assert g_rl.count('LoadField +48') == 1, g_rl
        rl_before = get_code_state(rl_f)['deopts']
        for _ in range(50):
            assert rl_f(n_some) == 42
            assert rl_f(n_none) == -1
        assert get_code_state(rl_f)['deopts'] == rl_before

        # Spliced `DICT_MERGE 1` (VirtualEmptyDict) + `DELETE_FAST` leaves zero deopts.
        g_ct = graph_of(ct_f)
        assert 'Generic DICT_MERGE' not in g_ct and 'Generic DELETE_FAST' not in g_ct, g_ct
        for i in range(100):
            assert ct_f(i, 'L') == (i, 'L', None)
        assert get_code_state(ct_f)['deopts'] == 0
