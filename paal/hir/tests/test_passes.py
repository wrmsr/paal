"""Tests for HIR middle-end optimization passes: FoldConstants and EliminateGuards."""
import types
import typing as ta

import pytest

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


def test_wave1_array_buf_range_idx_and_resumed_hoisting() -> None:
    """
    Wave 1: inline + loop-hoisted `ArrayBuf`/`ArrayLen` for `array.array('d'|'i')`, unboxed `RangeIdx` local
    elision, loop-invariant `LoadLocal`/`LoadField`/`IntBinary` hoisting, and cold spliced-call `resumed`
    block detachment (`Leave` on cold resume).
    """

    src = """
import array


def sparse_dot(val, col, x, n):
    s = 0.0
    for j in range(n):
        s += val[j] * x[col[j]]
    return s


def fill_and_sum_i(a, n):
    for i in range(n):
        a[i] = i * 2 - 1
    s = 0
    for i in range(n):
        s += a[i]
    return s


def range_last_and_break(n, stop):
    last = -99
    for i in range(n):
        last = i
        if i == stop:
            break
    return i if n > 0 else -1, last


class Grid2D:
    def __init__(self, h, w):
        self.h = h
        self.w = w
        self.data = array.array('d', [float(k + 1) for k in range(h * w)])

    def _idx(self, r, c):
        if r < 0 or r >= self.h or c < 0 or c >= self.w:
            raise IndexError('oob')
        return r * self.w + c

    def __getitem__(self, pos):
        r, c = pos
        return self.data[self._idx(r, c)]

    def __setitem__(self, pos, v):
        r, c = pos
        self.data[self._idx(r, c)] = v


def scale_row(g, omega):
    for c in range(g.w):
        g[0, c] = g[0, c] * omega
    return g[0, 0]


def relax_grid(g, omega):
    h = g.h
    w = g.w
    for r in range(1, h - 1):
        for c in range(1, w - 1):
            g[r, c] = omega * g[r - 1, c] + (1.0 - omega) * g[r, c]
    return g[1, 1]
"""
    ns: dict = {'__name__': 'paal_hir_wave1_arrays'}
    exec(compile(src, '<hir-wave1-arrays>', 'exec'), ns)  # noqa: S102

    import array as _array

    sparse_dot = ns['sparse_dot']
    fill_and_sum_i = ns['fill_and_sum_i']
    range_last_and_break = ns['range_last_and_break']
    grid_cls = ns['Grid2D']
    scale_row = ns['scale_row']
    relax_grid = ns['relax_grid']

    val_d = _array.array('d', [1.5, 2.5, 3.5, 4.5, 5.5])
    col_i = _array.array('i', [4, 3, 2, 1, 0])
    col_l = _array.array('l', [4, 3, 2, 1, 0])
    x_d = _array.array('d', [10.0, 20.0, 30.0, 40.0, 50.0])

    check(
        sparse_dot,
        [(val_d, col_i, x_d, 5), (val_d, col_i, x_d, 3)],
        [
            (val_d, col_i, x_d, 0),
            (val_d, col_l, x_d, 5),
            (val_d, _array.array('i', [-1, -2, 0, 1, 2]), x_d, 5),
            (val_d, col_i, x_d, 9),
        ],
    )

    def _run_fill(n: int, tc: str = 'i') -> int:
        return fill_and_sum_i(_array.array(tc, [0] * max(n, 0)), n)

    check(
        fill_and_sum_i,
        [
            lambda: (_array.array('i', [0] * 10), 10),
            lambda: (_array.array('i', [0] * 5), 5),
        ],
        [
            lambda: (_array.array('i', []), 0),
            lambda: (_array.array('l', [0] * 6), 6),
            lambda: (_array.array('d', [0.0] * 4), 4),
            lambda: (_array.array('i', [0] * 3), 5),
        ],
    )
    assert _run_fill(10) == sum(i * 2 - 1 for i in range(10))

    check(
        range_last_and_break,
        [(10, 100), (10, 4)],
        [(0, 0), (1, 0), (300, 295), (300, 500)],
    )

    def _run_grid(h: int, w: int, omega: float) -> float:
        return relax_grid(grid_cls(h, w), omega)

    check(
        scale_row,
        [
            lambda: (grid_cls(2, 4), 0.5),
        ],
        [
            lambda: (grid_cls(1, 2), 2.0),
        ],
    )

    check(
        relax_grid,
        [
            lambda: (grid_cls(4, 4), 0.25),
        ],
        [
            lambda: (grid_cls(2, 2), 0.25),
            lambda: (grid_cls(3, 3), 0.5),
        ],
        leaves=False,
    )
    assert _run_grid(5, 5, 0.25) == pytest.approx(relax_grid(grid_cls(5, 5), 0.25))

    with hir_session(direct_entries=True):
        sd_f = types.FunctionType(sparse_dot.__code__.replace(), sparse_dot.__globals__, 'sparse_dot')
        rg_f = types.FunctionType(relax_grid.__code__.replace(), relax_grid.__globals__, 'relax_grid')

        drive(sd_f, [(val_d, col_i, x_d, 5)])
        g_sd = graph_of(sd_f)
        assert "ArrayBuf 'd'" in g_sd and "ArrayBuf 'i'" in g_sd and 'ArrayLen' in g_sd, g_sd
        assert 'BoxInt' not in g_sd, g_sd
        for _ in range(50):
            assert sd_f(val_d, col_i, x_d, 5) == pytest.approx(425.0)
        assert get_code_state(sd_f)['deopts'] == 0

        # Cold fallback for other typecode ('l') and negative indices still works without error.
        assert sd_f(val_d, col_l, x_d, 5) == pytest.approx(425.0)
        assert sd_f(val_d, _array.array('i', [-1, -2, -3, -4, -5]), x_d, 5) == pytest.approx(425.0)

    with hir_session(direct_entries=True, memory_model='relaxed'):
        g_in = grid_cls(6, 6)
        drive(rg_f, [(g_in, 0.25)])
        g_rg = graph_of(rg_f)
        assert "ArrayBuf 'd'" in g_rg and 'ArrayLen' in g_rg, g_rg
        deopts_before = get_code_state(rg_f)['deopts']
        for _ in range(20):
            rg_f(grid_cls(6, 6), 0.25)
        assert get_code_state(rg_f)['deopts'] == deopts_before

        # Trigger a cold resumed-block exit inside the hoisted loop (mutated `.h` causes oob in `_idx`).
        g_bad = grid_cls(5, 5)
        g_bad.data = _array.array('d', [1.0, 2.0])
        with pytest.raises(IndexError):
            rg_f(g_bad, 0.25)


def test_wave3_poly_dispatch_threading_istypever_cse_virtual_records_and_unboxed_phis() -> None:
    """
    Wave 3:
    - `_thread_const_is_same_phis` threads 2..3-way polymorphic `LOAD_ATTR` -> `CALL` `Phi(Const)` + `IsSame` ladders
      directly into each spliced/known target arm, eliminating `IsSame` chains.
    - `EliminateGuards` CSEs `IsTypeVersion` across non-clobbering spans and folds edge-known `IsTypeVersion` checks
      (pruning redundant `num op rf` arms on `x * x`).
    - Spliced callees propagate exact `TypeFact` across `after call` joins.
    - `EscapeAnalysis` virtualizes spliced-call `CallRecord`s past `Resumed` blocks containing `Release`, steals
      loop-local `Phi` fields via SSA redef-bounded reachability, and elides dead `BoxFloat`/`BoxInt` locals.
    - `_unbox_number_phis` unboxes `Phi(BoxFloat | BoxInt)` consumed by `UnboxNumber` across non-leaving `FloatBinary`.
    """

    src = """
class Base:
    def __init__(self, a, b, flag):
        self.a = a
        self.b = b
        self.flag = flag


class SubA(Base):
    def step(self, k):
        return self.a + k


class SubB(Base):
    def step(self, k):
        return self.b * k


class SubC(Base):
    def step(self, k):
        return self.a - self.b + k


class SubD(Base):
    def step(self, k):
        return (self.a + self.b) * k


def dispatch_all(items, k):
    tot = 0
    for it in items:
        tot += it.step(k)
    return tot


def pick_field(obj):
    if obj.flag == 1:
        return obj.a
    return obj.b


class Vec:
    def __init__(self, x, y, z):
        self.x = x
        self.y = y
        self.z = z

    def dot(self, other):
        return self.x * other.x + self.y * other.y + self.z * other.z


class Pt:
    def __init__(self, x, y, z):
        self.x = x
        self.y = y
        self.z = z

    def __sub__(self, other):
        return Vec(self.x - other.x, self.y - other.y, self.z - other.z)


def ray_sphere_like(c, p, d, r):
    cp = c - p
    v = cp.dot(d)
    disc = (r * r) - (cp.dot(cp) - v * v)
    if disc < 0.0:
        return -1.0
    return v - disc


def loop_vec_sum(pts, origin, d):
    acc = 0.0
    for p in pts:
        acc += (p - origin).dot(d)
    return acc
"""
    ns: dict = {'__name__': 'paal_hir_wave3'}
    exec(compile(src, '<hir-wave3>', 'exec'), ns)  # noqa: S102

    sub_a = ns['SubA']
    sub_b = ns['SubB']
    sub_c = ns['SubC']
    sub_d = ns['SubD']
    vec_cls = ns['Vec']
    pt_cls = ns['Pt']

    dispatch_all = ns['dispatch_all']
    pick_field = ns['pick_field']
    ray_sphere_like = ns['ray_sphere_like']
    loop_vec_sum = ns['loop_vec_sum']

    items3 = [sub_a(2, 3, 1), sub_b(4, 5, 0), sub_c(9, 1, 1)]
    items4 = [sub_a(1, 2, 1), sub_b(3, 4, 0), sub_c(5, 6, 1), sub_d(7, 8, 0)]
    check(dispatch_all, [(items3, 3)], [(items4, 2), ([], 5)])
    check(
        pick_field,
        [(sub_a(10, 20, 1),), (sub_b(30, 40, 0),), (sub_a(1, 2, 0),), (sub_b(3, 4, 1),)],
        [(sub_c(5, 6, 1),), (sub_d(7, 8, 0),)],
    )

    c_int = pt_cls(0, 0, -5)
    p_int = pt_cls(0, 0, 5)
    p_flt = pt_cls(0.5, 1.25, 2.5)
    d_vec = vec_cls(0.1, 0.2, -0.9)
    check(
        ray_sphere_like,
        [
            (c_int, p_int, d_vec, 1),
            (c_int, p_flt, d_vec, 1.5),
            (c_int, p_flt, d_vec, 10.0),
        ],
        [
            (pt_cls(1.0, 2.0, 3.0), pt_cls(0.25, 0.5, 0.75), d_vec, 2.5),
            (c_int, p_int, vec_cls(1, 2, 3), 2),
        ],
        leaves=False,
    )

    pts_mix = [pt_cls(1, 2, 3), pt_cls(1.5, 2.5, 3.5), pt_cls(0, 4, -2)]
    check(
        loop_vec_sum,
        [(pts_mix, p_int, d_vec), (pts_mix, p_flt, d_vec)],
        [([], p_int, d_vec), ([pt_cls(2.0, 3.0, 4.0)], pt_cls(1, 1, 1), d_vec)],
        leaves=False,
    )

    with hir_session(direct_entries=True):
        da_f = types.FunctionType(dispatch_all.__code__.replace(), dispatch_all.__globals__, 'dispatch_all')
        pf_f = types.FunctionType(pick_field.__code__.replace(), pick_field.__globals__, 'pick_field')
        rs_f = types.FunctionType(ray_sphere_like.__code__.replace(), ray_sphere_like.__globals__, 'ray_sphere_like')
        lv_f = types.FunctionType(loop_vec_sum.__code__.replace(), loop_vec_sum.__globals__, 'loop_vec_sum')

        drive(da_f, [(items3, 3)])
        g_da = graph_of(da_f)
        assert 'IsSame' not in g_da, g_da
        assert da_f(items3, 3) == dispatch_all(items3, 3)
        assert da_f(items4, 2) == dispatch_all(items4, 2)

        drive(pf_f, [(sub_a(10, 20, 1),), (sub_a(1, 2, 0),), (sub_b(30, 40, 0),), (sub_b(3, 4, 1),)])
        g_pf = graph_of(pf_f)
        assert g_pf.count('IsTypeVersion') == 1, g_pf
        assert pf_f(sub_a(10, 20, 1)) == 10
        assert pf_f(sub_b(30, 40, 0)) == 40
        assert pf_f(sub_c(5, 6, 1)) == 5

        drive(rs_f, [(c_int, p_int, d_vec, 1), (c_int, p_flt, d_vec, 1.5), (c_int, p_flt, d_vec, 10.0)])
        g_rs = graph_of(rs_f)
        assert 'CallRecord' not in g_rs and 'VirtualRecord Vec' in g_rs, g_rs
        assert rs_f(c_int, p_flt, d_vec, 10.0) == pytest.approx(ray_sphere_like(c_int, p_flt, d_vec, 10.0))

        drive(lv_f, [(pts_mix, p_int, d_vec), (pts_mix, p_flt, d_vec)])
        g_lv = graph_of(lv_f)
        assert 'CallRecord' not in g_lv and 'VirtualRecord Vec' in g_lv, g_lv
        assert lv_f(pts_mix, p_flt, d_vec) == pytest.approx(loop_vec_sum(pts_mix, p_flt, d_vec))


def test_wave4_cold_branch_pruning_dict_cse_hoisting_and_inline_probe0() -> None:
    """
    Wave 4: `Branches` probe + cold-branch pruning (top-level and spliced callees), `ForwardLoads` dict CSE,
    `HoistInvariants` dict/global/bool hoisting + `GetIter(range)` non-clobbering loops + dominated-branch folding,
    and inline probe-0 dict fast paths (str, 1/2-digit int, type, shared/concurrent dicts).
    """

    src = """
import threading

DEBUG_LEVEL = 10


class BoxWithFin:
    def __init__(self, v):
        self.v = v

    def __del__(self):
        pass


class FakeLogger:
    def __init__(self, enabled=False):
        self.disabled = False
        self._cache = {10: enabled}
        self.logged = []

    def is_enabled(self, level):
        if self.disabled:
            return False
        return self._cache[level]

    def _log(self, msg):
        self.logged.append(msg)

    def debug(self, msg):
        if self.is_enabled(DEBUG_LEVEL):
            self._log(msg)


def silent_loop(n, logger, msg):
    it = range(n)
    for _ in it:
        logger.debug(msg)
        logger.debug(msg)
        logger.debug(msg)
        logger.debug(msg)
    return len(logger.logged)


def cold_none_branch(x, make_fin):
    obj = BoxWithFin(x) if make_fin else (x + 1 if x >= 0 else None)
    if obj is None:
        return len(str(x)) + 100
    return x * 2


def dict_cse_and_invalidation(d, k):
    a = d[k]
    b = d[k]
    c = d.get(k, -1)
    h1 = k in d
    h2 = k in d
    d[k] = a + b + 1
    e = d[k]
    return (a, b, c, h1, h2, e)


def dict_hoist_loop(n, d, k):
    acc = 0
    for i in range(n):
        if k in d:
            acc += d[k] + d.get(k, 0) + i
    return acc


def probe0_str_ops(d, k, default):
    present = k in d
    g = d.get(k, default)
    try:
        it = d[k]
    except KeyError:
        it = default
    return (present, g, it)


def probe0_int_ops(d, k, default):
    present = k in d
    g = d.get(k, default)
    if present:
        it = d[k]
    else:
        it = default
    return (present, g, it)


def probe0_type_ops(d, x, default):
    cls = type(x)
    return (cls in d, d.get(cls, default))


def whichmodule_like(flag, items):
    if flag is None:
        for k, v in items:
            try:
                if v == 999:
                    return k
            except KeyError:
                pass
        return 'fallback'
    return flag
"""
    ns: dict = {'__name__': 'paal_hir_wave4'}
    exec(compile(src, '<hir-wave4>', 'exec'), ns)  # noqa: S102

    fake_logger = ns['FakeLogger']
    silent_loop = ns['silent_loop']
    cold_none_branch = ns['cold_none_branch']
    dict_cse_and_invalidation = ns['dict_cse_and_invalidation']
    dict_hoist_loop = ns['dict_hoist_loop']
    probe0_str_ops = ns['probe0_str_ops']
    probe0_int_ops = ns['probe0_int_ops']
    probe0_type_ops = ns['probe0_type_ops']
    whichmodule_like = ns['whichmodule_like']

    def mk_silent() -> tuple[int, object, str]:
        return (5, fake_logger(False), 'hi')

    def mk_enabled() -> tuple[int, object, str]:
        return (3, fake_logger(True), 'hi')

    def mk_disabled() -> tuple[int, object, str]:
        lg = fake_logger(True)
        lg.disabled = True
        return (3, lg, 'hi')

    check(
        silent_loop,
        [mk_silent],
        [mk_enabled, mk_disabled, lambda: (0, fake_logger(False), 'hi'), lambda: (0, None, 'hi')],
    )
    check(
        cold_none_branch,
        [(1, False), (2, False), (3, True), (4, True)],
        [(-1, False), (-5, False), (0, False)],
    )
    check(
        dict_cse_and_invalidation,
        [lambda: ({'a': 3, 'b': 7}, 'a'), lambda: ({'a': 10, 'b': 2}, 'b')],
        [lambda: ({'x': 5}, 'x')],
    )
    check(
        dict_hoist_loop,
        [(4, {'k': 7}, 'k'), (6, {'k': 3, 'm': 9}, 'm')],
        [(0, {'k': 7}, 'missing'), (3, {'k': 7}, 'missing'), (0, 'not_a_dict', 'k')],
    )

    # Probe-0 str: hit, miss, non-interned equal str, empty dict, 2-byte (>128) and 4-byte (>32768) tables
    big2 = {f'k{i}': i for i in range(200)}
    big4 = {f'k{i}': i for i in range(40000)}
    non_interned = ''.join(['k', '4', '2'])
    check(
        probe0_str_ops,
        [({'a': 1, 'b': 2}, 'a', -1), ({'a': 1, 'b': 2}, 'z', -1), (big2, 'k42', -1)],
        [({}, 'a', -1), (big2, non_interned, -1), (big4, 'k12345', -1), (big4, 'nope', -1)],
    )

    # Probe-0 int: small ints, 1-digit, 2-digit 48-bit id(x), negative 2-digit, 3-digit bigint, bool/float keys
    id_obj = object()
    id_k1 = id(id_obj)
    id_k2 = int(str(id_k1))  # distinct PyLong instance with same 48-bit value
    neg2 = -((1 << 40) + 17)
    neg2_b = int(str(neg2))
    big_int = (1 << 70) + 5
    check(
        probe0_int_ops,
        [({1: 'one', id_k1: 'obj', neg2: 'neg'}, 1, None), ({1: 'one', id_k1: 'obj'}, 999, None)],
        [
            ({1: 'one', id_k1: 'obj', neg2: 'neg'}, id_k2, None),
            ({1: 'one', id_k1: 'obj', neg2: 'neg'}, neg2_b, None),
            ({big_int: 'big'}, int(str(big_int)), None),
            ({True: 'bool_one', 2.0: 'flt_two'}, 1, None),
            ({True: 'bool_one', 2.0: 'flt_two'}, 2, None),
            ({}, 1, None),
            ({'only_str': 1}, 1, None),
        ],
    )

    # Probe-0 type keys (`type(x) in d`, `d.get(cls, default)`)
    dispatch_map = {int: 'I', str: 'S', list: 'L'}
    check(
        probe0_type_ops,
        [(dispatch_map, 1, None), (dispatch_map, 'x', None), (dispatch_map, 1.5, 'D')],
        [({}, 1, 'E'), ({'s': 1}, 1, 'U'), (dispatch_map, [1], None)],
    )

    # Top-level cold branch leading to loop + try/except handler must never raise VerifyError
    check(
        whichmodule_like,
        [('mod', [('a', 1)])],
        [(None, [('a', 1), ('b', 999)]), (None, [('a', 1)])],
    )

    # Structural IR assertions + multi-threaded shared-dict stress test for inline probe-0
    # Use fresh `FakeLogger` / `silent_loop` code objects so `FakeLogger.debug` does not carry stale
    # `despecialized` state from the earlier `check(..., [mk_enabled, ...])` storm run.
    ns_ir: dict = {'__name__': 'paal_hir_wave4_ir'}
    exec(compile(src, '<hir-wave4-ir>', 'exec'), ns_ir)  # noqa: S102
    fake_logger_ir = ns_ir['FakeLogger']
    sl_f = ns_ir['silent_loop']

    with hir_session(direct_entries=True):
        drive(sl_f, [lambda: (5, fake_logger_ir(False), 'hi')])
        g_sl = graph_of(sl_f)
        # All 4 logger.debug() calls hoisted to 1 DictItem + 2 BoolOf in preheader, 0 CheckBreaker anywhere.
        assert g_sl.count('DictItem') == 1, g_sl
        assert g_sl.count('BoolOf') == 2, g_sl
        assert g_sl.count('CheckBreaker') == 0, g_sl

        # Dynamically flipping enabled & disabled must still produce exact results.
        lg_on = fake_logger_ir(True)
        assert sl_f(3, lg_on, 'hello') == 12
        lg_dis = fake_logger_ir(True)
        lg_dis.disabled = True
        assert sl_f(3, lg_dis, 'hello') == 0

        dc_f = types.FunctionType(
            dict_cse_and_invalidation.__code__.replace(), dict_cse_and_invalidation.__globals__, 'dc')
        drive(dc_f, [lambda: ({'a': 3, 'b': 7}, 'a')])
        g_dc = graph_of(dc_f)
        assert g_dc.count('= DictItem ') == 2, g_dc  # 1 before store (b & c CSE'd), 1 after store
        assert 'DictGet' not in g_dc, g_dc
        assert g_dc.count('Contains') == 1, g_dc
        assert dc_f({'a': 3}, 'a') == (3, 3, 3, True, True, 7)

        # Multi-threaded shared-dict concurrent reader/writer stress test on inline probe-0.
        import threading as _threading  # noqa: PLC0415

        p_str = types.FunctionType(probe0_str_ops.__code__.replace(), probe0_str_ops.__globals__, 'p_str')
        p_int = types.FunctionType(probe0_int_ops.__code__.replace(), probe0_int_ops.__globals__, 'p_int')
        shared_s: dict[str, int] = {f's{i}': i for i in range(64)}
        shared_i: dict[int, int] = {i: i * 2 for i in range(64)}
        drive(p_str, [(shared_s, 's1', -1), (shared_s, 'miss', -1)])
        drive(p_int, [(shared_i, 1, -1), (shared_i, 9999, -1)])

        stop = _threading.Event()
        errs: list[BaseException] = []

        def writer() -> None:
            try:
                step = 0
                while not stop.is_set():
                    for j in range(64, 160):
                        shared_s[f's{j}'] = j + step
                        shared_i[j] = j + step
                    for j in range(64, 160):
                        shared_s.pop(f's{j}', None)
                        shared_i.pop(j, None)
                    step += 1
            except BaseException as exc:  # noqa: BLE001
                errs.append(exc)

        th = _threading.Thread(target=writer)
        th.start()
        try:
            for i in range(300):
                k = f's{i % 64}'
                assert p_str(shared_s, k, -1) == (True, i % 64, i % 64)
                assert p_str(shared_s, 'never_there', -1) == (False, -1, -1)
                ik = i % 64
                assert p_int(shared_i, ik, -1) == (True, ik * 2, ik * 2)
                assert p_int(shared_i, 999999, -1) == (False, -1, -1)
        finally:
            stop.set()
            th.join()

        assert not errs, errs


def test_wave5_seq_subclasses_trig_refcount_and_scalar_cse() -> None:
    """
    Wave 5 optimizations:
    1. `list`/`tuple` subclasses inheriting `__iter__`/`__len__`/`__getitem__`/`__bool__` lower to `GetIter`,
       `Length`, `Item`, and `Truth` guarded by exact `GuardType(cls, version)` (invalidated on monkey-patch).
    2. `math.sin`/`math.cos` lower to `FloatTrig` (exact libm call on finite doubles, leaves on `+-inf`/`NaN`)
       and hoist out of loops when loop-invariant.
    3. `LOAD_FAST_AND_CLEAR` / dead-exit `SwapLocal` provenance + loop-backed `Release(quiet=True)` + nested
       container owner re-parenting unlock `RangeIdx` box elision and loop-invariant hoisting.
    4. Dominator-tree pure scalar CSE deduplicates `IntBinary`/`FloatBinary`/`FloatTrig`/comparisons without
       commuting IEEE-754 `min`/`max` (`-0.0` vs `+0.0`).
    5. Non-loop callers decline splicing a `FOR_ITER` + `BINARY_SLICE` callee so the callee keeps top-level
       `VirtualSeqIter` slice fusion.
    """

    import math as _math  # noqa: PLC0415
    import typing as _ta  # noqa: PLC0415

    ns: dict[str, _ta.Any] = {}
    exec(
        """
import math

class MyList(list):
    pass

class MyTuple(tuple):
    __slots__ = ()

class CustomLenList(list):
    def __len__(self):
        return super().__len__() + 100

class Pt:
    def __init__(self, i):
        self.x = math.sin(i)
        self.y = math.cos(i)

    def norm(self):
        n = math.sqrt(self.x * self.x + self.y * self.y)
        self.x = self.x / n
        self.y = self.y / n

class Grid:
    def __init__(self, rows):
        self.rows = rows

    def sum_row(self, r, n):
        _ = [i * 4 + 4 * i for i in range(4)]
        acc = 0
        for i in range(n):
            acc += self.rows[r][i]
        return acc

def use_subseq(xs, ts):
    if not xs or not ts:
        return 0
    total = len(xs) + len(ts) + xs[0] + ts[0]
    for x in xs:
        total += x
    for t in ts:
        total += t
    return total

def use_trig(x, n):
    acc = 0.0
    for _ in range(n):
        acc += math.sin(x) + math.sin(x) + math.cos(x)
    return acc

def trig_single(x):
    return (math.sin(x), math.cos(x))

def two_loops_pts(n):
    pts = [None] * n
    for i in range(n):
        pts[i] = Pt(i)
    for p in pts:
        p.norm()
    last = pts[-1]
    return last.x + last.y

def slice_loop_callee(xs):
    acc = xs[0]
    for x in xs[1:]:
        acc += x
    return acc

def call_slice_loop(xs):
    return slice_loop_callee(xs)

def signed_zero_minmax(a, b):
    return (min(a, b), min(b, a))
""",
        ns,
    )

    my_list = ns['MyList']
    my_tuple = ns['MyTuple']
    custom_len_list = ns['CustomLenList']
    grid_cls = ns['Grid']

    with hir_session():
        # 1. list/tuple subclasses + custom override + dynamic monkey-patch invalidation
        sub_f = ns['use_subseq']
        ml = my_list([1, 2, 3])
        mt = my_tuple((10, 20))
        drive(sub_f, [(ml, mt), (my_list([]), mt)])
        g_sub = graph_of(sub_f)
        assert g_sub.count('VirtualSeqIter') == 2, g_sub
        assert 'Length list' in g_sub and 'Length tuple' in g_sub, g_sub
        assert sub_f(ml, mt) == 3 + 2 + 1 + 10 + 6 + 30
        assert sub_f(custom_len_list([1, 2]), mt) == 102 + 2 + 1 + 10 + 3 + 30

        my_list.__len__ = lambda self: 999
        try:
            assert sub_f(ml, mt) == 999 + 2 + 1 + 10 + 6 + 30
        finally:
            del my_list.__len__

        # 2. FloatTrig + scalar CSE + loop hoisting + edge cases (inf, -inf, nan, -0.0)
        tr_f = ns['use_trig']
        drive(tr_f, [(0.5, 5), (1.0, 3)])
        g_tr = graph_of(tr_f)
        assert g_tr.count('FloatTrig sin') == 1, g_tr
        assert g_tr.count('FloatTrig cos') == 1, g_tr
        assert _math.isclose(tr_f(0.5, 4), 4 * (2 * _math.sin(0.5) + _math.cos(0.5)))

        ts_f = ns['trig_single']
        drive(ts_f, [(0.0,), (1.25,), (3,)])
        assert repr(ts_f(-0.0)) == repr((_math.sin(-0.0), _math.cos(-0.0)))
        nan_r = ts_f(float('nan'))
        assert _math.isnan(nan_r[0]) and _math.isnan(nan_r[1])
        for bad in (float('inf'), float('-inf')):
            try:
                ts_f(bad)
                raise AssertionError('expected ValueError')
            except ValueError:
                pass

        # 3. LOAD_FAST_AND_CLEAR + dead handler SwapLocal + nested container owner re-parenting
        grid = grid_cls([[1, 2, 3, 4], [10, 20, 30, 40]])
        sr_f = grid_cls.sum_row
        drive(sr_f, [(grid, 0, 4), (grid, 1, 4)])
        g_sr = graph_of(sr_f)
        assert 'RangeIdx' in g_sr, g_sr
        assert g_sr.count('IntBinary mul') == 1, g_sr
        assert sr_f(grid, 1, 4) == 100

        # 4. Two-loop points: FloatTrig in Pt.__init__ + loop-backed quiet Releases in Loop 2
        tl_f = ns['two_loops_pts']
        drive(tl_f, [(8,), (12,)])
        assert _math.isclose(tl_f(10), _math.sin(9) + _math.cos(9))

        # 5. Non-loop caller does not splice FOR_ITER + BINARY_SLICE callee; callee gets VirtualSeqIter slice
        sl_caller = ns['call_slice_loop']
        drive(sl_caller, [([1, 2, 3, 4],), ([10, 20, 30],)])
        g_callee = graph_of(ns['slice_loop_callee'])
        assert 'VirtualSeqIter' in g_callee and 'slice' in g_callee, g_callee
        assert sl_caller([5, 6, 7]) == 18

        # 6. IEEE-754 min/max must not be commuted across -0.0 / +0.0
        zm_f = ns['signed_zero_minmax']
        drive(zm_f, [(1.0, 2.0), (2.0, 1.0)])
        r0, r1 = zm_f(0.0, -0.0)
        assert _math.copysign(1.0, r0) == 1.0 and _math.copysign(1.0, r1) == -1.0

        # 7. FloatToInt (`int(float)` via dtosi): finite, negative, -0.0, large bigint, inf/nan leaves
        fti_ns: dict[str, _ta.Any] = {}
        exec(
            """
def fti_direct(x):
    return int(x * 1.5)

def fti_ref(x):
    return int(x)
""",
            fti_ns,
        )
        fd = fti_ns['fti_direct']
        fr = fti_ns['fti_ref']
        drive(fd, [(2.5,), (-3.5,)])
        drive(fr, [(1.9,), (-2.7,)])
        assert 'FloatToInt' in graph_of(fd), graph_of(fd)
        assert 'FloatToInt' in graph_of(fr), graph_of(fr)
        assert fd(2.5) == 3 and fd(-3.5) == -5 and fr(-0.0) == 0 and fr(1.9) == 1 and fr(-1.9) == -1
        assert fr(2.0 ** 60) == 1 << 60 and fr(-(2.0 ** 60)) == -(1 << 60)
        for bad_v, exc_t in ((float('inf'), OverflowError), (float('-inf'), OverflowError), (float('nan'), ValueError)):
            try:
                fr(bad_v)
                raise AssertionError(f'expected {exc_t}')
            except exc_t:
                pass


def test_wave6c_call_safe_hoisting_and_never_called_frameless() -> None:
    """
    Verify Wave 6C optimizations:
    1. Call-safe loop invariant hoisting (`frame_safe_ok`): hoists `LoadLocal`, immutable-`ob_type` `GuardType`, and
       non-escaping local `ArrayBuf`/`ArrayLen` even when the loop contains a Python call guarded by
       `GuardNoFrameObject`.
    2. Soundness guards: an ESCAPED `array.array` resized by a callee inside the loop MUST NOT hoist `ArrayBuf`,
       and a callee mutating `sys._getframe(1).f_locals` MUST still deopt cleanly via `GuardNoFrameObject`.
    3. Cold `never_called` call bailout: a never-executed cold-branch `Call`/`CallKnown` (like `die(...)` or
       `check(False)`) allows frameless compilation of the hot path and self-heals cleanly if taken later.
    """

    import typing as _ta  # noqa: PLC0415

    from ... import api  # noqa: PLC0415

    ns: dict[str, _ta.Any] = {}
    exec(
        """
import array, sys

def side_helper(x):
    return sum([x, 1, 2, 3])

def local_array_with_call(n):
    z = bytes(n * 4)
    counts = array.array('i', z)
    s = 0
    for i in range(n):
        if i == 0:
            s += side_helper(i)
        c = counts[i]
        counts[i] = c + 1
        s += counts[i]
    return s

def resize_arr(a):
    a.extend([7] * 64)
    return len(a)

def escaped_array_with_call(n):
    z = bytes(n * 4)
    counts = array.array('i', z)
    s = 0
    for i in range(n):
        if i == 1:
            s += resize_arr(counts)
        s += counts[i]
    return s

def mutate_caller_local(flag):
    if flag:
        f = sys._getframe(1)
        f.f_locals['scale'] = 10
    return 1

def frame_mut_loop(n, flag):
    scale = 2
    s = 0
    for i in range(n):
        if i == 1:
            s += mutate_caller_local(flag)
        s += scale
    return s

def die_cold(msg):
    raise RuntimeError(msg)

def hot_with_never_called(x, y):
    if x < 0:
        return die_cold('neg')
    return x * 3 + y

def rare_fallback(x):
    return x + 100

def hot_with_later_warm_cold_call(x, y):
    if x < 0:
        return rare_fallback(y)
    return x + y

def cond_unbox_in_loop(xs, opt):
    s = 0
    for x in xs:
        if x == 1:
            s += side_helper(x)
        if opt is not None:
            s += opt + x
    return s
""",
        ns,
    )

    with hir_session(direct_entries=True):
        # 1. Local non-escaping array MUST hoist ArrayBuf + ArrayLen despite live CallKnown in loop!
        fn_local = ns['local_array_with_call']
        drive(fn_local, [(10,), (20,)])
        gl = graph_of(fn_local)
        assert 'ArrayBuf' in gl and 'ArrayLen' in gl, gl
        assert fn_local(15) == sum([0, 1, 2, 3]) + 15

        # 2a. Escaped array resized inside callee MUST NOT hoist ArrayBuf and MUST return exact result!
        fn_esc = ns['escaped_array_with_call']
        drive(fn_esc, [(8,), (12,)])
        ge = graph_of(fn_esc)
        assert 'ArrayBuf' not in ge, ge
        assert fn_esc(10) == 74

        # 2b. Callee mutating caller's f_locals via sys._getframe(1) MUST still see updated `scale`!
        fn_fmut = ns['frame_mut_loop']
        drive(fn_fmut, [(5, False), (6, False)])
        assert fn_fmut(5, False) == 11
        assert fn_fmut(5, True) == 2 + 1 + 10 * 4

        # 3a. Cold `never_called` error helper allows frameless compilation and raises cleanly if taken.
        fn_die = ns['hot_with_never_called']
        drive(fn_die, [(1, 2), (5, 7)])
        md_die = api.get_compiled_metadata(fn_die.__code__) or {}
        assert md_die.get('frameless_offset') is not None, md_die
        assert fn_die(4, 3) == 15
        with pytest.raises(RuntimeError, match='neg'):
            fn_die(-1, 3)

        # 3b. Cold `never_called` branch that later turns hot (>=40 calls) self-heals cleanly.
        fn_warm = ns['hot_with_later_warm_cold_call']
        drive(fn_warm, [(1, 2), (3, 4)])
        md_warm = api.get_compiled_metadata(fn_warm.__code__) or {}
        assert md_warm.get('frameless_offset') is not None, md_warm
        for k in range(50):
            assert fn_warm(-1, k) == k + 100
        assert fn_warm(10, 5) == 15

        # 4. Conditional UnboxInt/GuardType inside a loop branch MUST NOT speculatively hoist to preheader.
        from ... import _rt  # noqa: PLC0415

        fn_cu = ns['cond_unbox_in_loop']
        drive(fn_cu, [([1, 2, 3], 10), ([1, 2, 3], 20)])
        assert fn_cu([1, 2, 3], None) == 7
        d0 = _rt.get_code_state(fn_cu.__code__)['deopts']
        for _ in range(10):
            assert fn_cu([1, 2, 3], None) == 7
        assert _rt.get_code_state(fn_cu.__code__)['deopts'] == d0


def test_layer2_p1b_analyze_int_ranges() -> None:
    """
    Layer 2 Wave P1-B (`AnalyzeIntRanges`):
    - Bitset shifts/masks (`1 << (x & 31)`, `w << 5`), Kernighan `while w: w &= w - 1`, and hash-probe loop phi
      `idx = (idx + 1) & mask` become `IntBinary ... unchecked`.
    - Explicit bounds guards (`if 0 <= u <= 0xFFFFFFFF:` and spliced `check.arg(...)`) narrow intervals, eliminate
      `_check_s59` / `floordiv`/`mod` sign checks, and fold redundant dominated comparisons.
    - `LoadMember('u32')` arithmetic & `StoreMember('u32')` range-check elision.
    - Soundness: unbounded loop counters overflow cleanly to big `int` without silent wrap; negative `//` and `%`
      keep Python floor semantics; `abs(-2**59)` leaves cleanly.
    """

    import array as _array  # noqa: PLC0415

    from ...utils import dataclasses as udc  # noqa: PLC0415

    @udc.dataclass(slots=True)
    @udc.class_options(no_gc=True, unboxed='auto')
    class U32Box:
        a: int = udc.field(default=0) | udc.field_options(unboxed='u32')
        b: int = udc.field(default=0) | udc.field_options(unboxed='u32')

    def bitset_ops(x: int) -> int:
        if x < 0:
            raise ValueError(x)
        return (x >> 5) + (1 << (x & 31))

    def checked_u32_guard(u: int) -> int:
        if not (0 <= u <= 0xFFFFFFFF):
            raise ValueError(u)
        # Dominated redundant `u < 0` folds away; `+ 1`, `<< 16`, `// 7`, `% 7` are all unchecked!
        if u < 0:
            return -999
        return ((u + 1) << 16) + (u // 7) + (u % 7)

    def checked_u32_or_guard(u: int) -> int:
        if u < 0 or u > 0xFFFFFFFF:
            raise ValueError(u)
        if u < 0:
            return -999
        return ((u + 1) << 16) + (u // 7) + (u % 7)

    def checked_u32_assert(u: int) -> int:
        assert 0 <= u <= 0xFFFFFFFF
        if u < 0:
            return -999
        return ((u + 1) << 16) + (u // 7) + (u % 7)

    def hash_probe_loop(states: _array.array, keys: _array.array, target: int) -> int:
        n = len(states)
        if n == 0:
            return -1
        mask = n - 1
        idx = (target * 2654435761) & mask
        while True:
            st = states[idx]
            if st == 0:
                return -1
            if st == 1 and keys[idx] == target:
                return idx
            idx = (idx + 1) & mask

    def kernighan_sum(words: _array.array) -> int:
        tot = 0
        n = len(words)
        for i in range(n):
            w = words[i] & 0xFFFFFFFF
            base = i << 5
            while w:
                lsb = w & -w
                tot += base + (lsb.bit_length() - 1)
                w &= w - 1
        return tot

    def member_u32_step(box: U32Box) -> int:
        v = (box.a & 0xFFFF) + (box.b & 0xFFFF)
        box.a = v
        return v

    def unbounded_counter(start: int, step: int, n: int) -> int:
        cur = start
        i = 0
        while i < n:
            cur = cur + step
            i = i + 1
        return cur

    def signed_divmod(x: int, d: int) -> int:
        return (x // d) * 100 + (x % d)

    def bounded_abs(x: int) -> int:
        if x < -1000:
            return 0
        return abs(x)

    def raw_abs(x: int) -> int:
        return abs(x)

    st_arr = _array.array('B', [0, 0, 1, 1, 0, 0, 0, 0])
    ky_arr = _array.array('q', [0, 0, 10, 18, 0, 0, 0, 0])
    w_arr = _array.array('I', [0b10101, 0, 0x80000001])

    with hir_session():
        drive(bitset_ops, [(0,), (31,), (100,)])
        g_bs = graph_of(bitset_ops)
        assert 'IntBinary rshift unchecked' in g_bs, g_bs
        assert 'IntBinary lshift unchecked' in g_bs, g_bs
        assert bitset_ops(65) == 2 + 2

        drive(checked_u32_guard, [(0,), (12345,), (0xFFFFFFFF,)])
        g_u32 = graph_of(checked_u32_guard)
        assert 'IntBinary add unchecked' in g_u32, g_u32
        assert 'IntBinary lshift unchecked' in g_u32, g_u32
        assert 'IntBinary floordiv unchecked' in g_u32, g_u32
        assert 'IntBinary mod unchecked' in g_u32, g_u32
        assert '-999' not in g_u32, g_u32
        assert checked_u32_guard(0xFFFFFFFF) == ((0xFFFFFFFF + 1) << 16) + (0xFFFFFFFF // 7) + (0xFFFFFFFF % 7)
        with pytest.raises(ValueError, match='-1'):
            checked_u32_guard(-1)

        drive(checked_u32_or_guard, [(0,), (12345,), (0xFFFFFFFF,)])
        g_u32_or = graph_of(checked_u32_or_guard)
        assert 'IntBinary add unchecked' in g_u32_or, g_u32_or
        assert 'IntBinary lshift unchecked' in g_u32_or, g_u32_or
        assert '-999' not in g_u32_or, g_u32_or
        assert checked_u32_or_guard(0xFFFFFFFF) == ((0xFFFFFFFF + 1) << 16) + (0xFFFFFFFF // 7) + (0xFFFFFFFF % 7)

        drive(checked_u32_assert, [(0,), (12345,), (0xFFFFFFFF,)])
        g_ca = graph_of(checked_u32_assert)
        assert 'IntBinary add unchecked' in g_ca, g_ca
        assert 'IntBinary lshift unchecked' in g_ca, g_ca
        assert '-999' not in g_ca, g_ca
        assert checked_u32_assert(0xFFFFFFFF) == ((0xFFFFFFFF + 1) << 16) + (0xFFFFFFFF // 7) + (0xFFFFFFFF % 7)
        with pytest.raises(AssertionError):
            checked_u32_assert(-1)

        drive(hash_probe_loop, [(st_arr, ky_arr, 10), (st_arr, ky_arr, 18), (st_arr, ky_arr, 26)])
        g_hp = graph_of(hash_probe_loop)
        assert 'IntBinary add unchecked' in g_hp, g_hp
        assert hash_probe_loop(st_arr, ky_arr, 10) == 2
        assert hash_probe_loop(st_arr, ky_arr, 18) == 3
        assert hash_probe_loop(st_arr, ky_arr, 26) == -1

        drive(kernighan_sum, [(w_arr,), (_array.array('I', [0xFF, 1]),)])
        g_ks = graph_of(kernighan_sum)
        assert 'IntBinary lshift unchecked' in g_ks, g_ks
        assert 'IntBinary sub unchecked' in g_ks, g_ks
        assert kernighan_sum(w_arr) == (0 + 2 + 4) + (64 + 95)

        b0 = U32Box(10, 20)
        drive(member_u32_step, [(b0,), (U32Box(0xFFFF, 0xFFFF),)])
        g_mb = graph_of(member_u32_step)
        assert 'IntBinary add unchecked' in g_mb, g_mb
        # `StoreMember` on `box.a` has proven u32 range so its leave state is dropped!
        sm_lines = [ln for ln in g_mb.splitlines() if 'StoreMember' in ln]
        assert sm_lines and all('@' not in ln for ln in sm_lines), g_mb
        assert member_u32_step(U32Box(100, 200)) == 300

        # Soundness: unbounded counter MUST overflow cleanly to Python arbitrary-precision int!
        drive(unbounded_counter, [(0, 1, 5), (10, 2, 5)])
        assert unbounded_counter(1 << 58, 1 << 58, 4) == (1 << 58) * 5

        # Soundness: negative floor division & modulo MUST keep Python floor semantics!
        drive(signed_divmod, [(7, 3), (-7, 3), (-1, 5)])
        assert signed_divmod(-7, 3) == (-3) * 100 + 2
        assert signed_divmod(-6, 3) == (-2) * 100 + 0
        assert signed_divmod(7, 3) == 2 * 100 + 1

        # Bounded abs becomes unchecked; raw abs leaves cleanly at -2**59!
        drive(bounded_abs, [(-5,), (10,)])
        assert 'IntAbs unchecked' in graph_of(bounded_abs)
        assert bounded_abs(-999) == 999

        drive(raw_abs, [(-5,), (10,)])
        assert 'IntAbs unchecked' not in graph_of(raw_abs)
        assert raw_abs(-(1 << 59)) == 1 << 59

    check(bitset_ops, [(0,), (65,)], [(1 << 40,)])
    check(checked_u32_guard, [(0,), (0xFFFFFFFF,)], [(42,)])
    check(kernighan_sum, [(w_arr,)], [(_array.array('I', [0, 0xFFFFFFFF]),)])
    check(unbounded_counter, [(0, 1, 5)], [(1 << 58, 1 << 58, 3)])
    check(signed_divmod, [(7, 3), (-7, 3)], [(-10, 4), (10, -3)])
    check(raw_abs, [(-5,), (10,)], [(-(1 << 59),)])


def test_layer5_array_buf_mt_slots_range_elision_and_cold_join() -> None:
    """
    Layer 5 optimizer regressions:
    1. Single-typecode `ArrayBuf(fmt=...)`, polymorphic mixed-format degradation to `fmt=''`, multi-loop (>8 arrays)
       lock-slot reuse, pure short-circuit `while a < b and c < d:` hoisting (including self-aliasing & active MT);
    2. Early-return `_elide_range_idx_boxes` + `_elide_dead_materialize_locals` across `ForIter`/`BackEdge` +
       `UnboxInt(MaterializeLocal)` fold (`0 MaterializeLocal`, `0 BoxInt`, frameless + unboxed ABI);
    3. Unprofiled inner `while ib < nb and bb[ib] < ka: ib += 2` unboxing (`0 MaterializeLocal` on `ib`) and
       cold-branch materialization non-contamination (`same_pending_val` / `mixed_number_phi` in `_open`).
    """

    import array as _array  # noqa: PLC0415
    import ctypes as ct  # noqa: PLC0415
    import threading  # noqa: PLC0415
    import time  # noqa: PLC0415

    from ... import _rt  # noqa: PLC0415

    # 1a. Single-typecode ArrayBuf + short-circuit `while ia < na and ib < nb:` + self-aliasing + active MT.
    def merge_u32(a: _array.array, b: _array.array) -> int:
        na = len(a)
        nb = len(b)
        ia = 0
        ib = 0
        acc = 0
        while ia < na and ib < nb:
            va = a[ia]
            vb = b[ib]
            if va == vb:
                acc += va
                ia += 1
                ib += 1
            elif va < vb:
                ia += 1
            else:
                ib += 1
        return acc

    # 1b. Polymorphic array format function degrades cleanly to `fmt=''` with zero corruption.
    def poly_arr_sum(arr: _array.array) -> int:
        tot = 0
        for i in range(len(arr)):
            tot += arr[i]
        return tot

    # 1c. Multi-loop (>8 arrays) lock-slot reuse + unlock on normal return and exception.
    def ten_loop_sum(arrs: tuple[_array.array, ...], boom: bool) -> int:
        tot = 0
        a0, a1, a2, a3, a4, a5, a6, a7, a8, a9 = arrs
        for a in (a0, a1, a2, a3, a4, a5, a6, a7, a8, a9):
            i = 0
            n = len(a)
            while i < n:
                tot += a[i]
                i += 1
        if boom:
            raise ValueError('ten_boom')
        return tot

    # 2. Early-return range loop (`_sfind` pattern): 0 MaterializeLocal, 0 BoxInt, frameless + unboxed ABI.
    def early_return_find(xs: _array.array, ys: _array.array, t: int, off: int, end: int) -> int:
        for k in range(off, end):
            if xs[k] == t:
                return ys[k]
        return -1

    # 3a. Unprofiled inner `while ib < nb and bb[ib] < ka: ib += 2` stays unboxed.
    def unprof_inner_scan(ab: _array.array, bb: _array.array) -> int:
        na = len(ab)
        nb = len(bb)
        ia = 0
        ib = 0
        hits = 0
        while ia < na:
            ka = ab[ia]
            while ib < nb and bb[ib] < ka:
                ib += 2
            if ib < nb and bb[ib] == ka:
                hits += bb[ib + 1]
                ib += 2
            ia += 2
        return hits

    # 3b. Cold-branch `Leaf` materialization does not contaminate hot loop edge.
    def cold_join_no_contam(arr: _array.array, cold_arr: object, flag: int) -> int:
        n = len(arr)
        i = 0
        acc = 0
        while i < n:
            x = arr[i]
            acc += x
            if flag != 0:
                acc += cold_arr[i]  # type: ignore[index]
            i += 1
        return acc

    au = _array.array('I', [2, 5, 9, 14, 21, 30])
    bu = _array.array('I', [1, 5, 10, 14, 25, 30])
    aq = _array.array('q', [-5, 10, 1 << 40, -100])
    ab_i = _array.array('I', [10, 1, 20, 2, 30, 3])
    bb_same = _array.array('I', [10, 7, 20, 8, 30, 9])
    bb_skip = _array.array('I', [1, 99, 5, 99, 10, 7, 15, 99, 20, 8, 25, 99, 30, 9])
    ten_arrs = tuple(_array.array('I', [k + 1, k + 2, k + 3]) for k in range(10))
    ob_mutex_off = _rt.get_ll_layout()['ob_mutex_offset']

    def _mutex_byte(obj: object) -> int:
        return ct.c_ubyte.from_address(id(obj) + ob_mutex_off).value

    with hir_session():
        drive(merge_u32, [(au, bu), (bu, au)])
        g_m = graph_of(merge_u32)
        assert "ArrayBuf 'i' fmt='I'" in g_m, g_m
        assert 'lock=0' in g_m and 'lock=1' in g_m, g_m
        assert merge_u32(au, bu) == 5 + 14 + 30
        assert merge_u32(au, au) == sum(au)
        assert _mutex_byte(au) == 0 and _mutex_byte(bu) == 0

        # Active MT check: busy background thread exercises inline `casb` lock path!
        stop = threading.Event()
        ready = threading.Event()

        def _busy() -> None:
            ready.set()
            s = 0
            while not stop.is_set():
                s += 1
                time.sleep(0.0005)

        t = threading.Thread(target=_busy, daemon=True)
        t.start()
        ready.wait(timeout=2.0)
        try:
            d0 = _rt.get_code_state(merge_u32.__code__)['deopts']
            for _ in range(50):
                assert merge_u32(au, bu) == 49
                assert merge_u32(au, au) == sum(au)
            assert _rt.get_code_state(merge_u32.__code__)['deopts'] == d0
            assert _mutex_byte(au) == 0 and _mutex_byte(bu) == 0
        finally:
            stop.set()
            t.join(timeout=2.0)

        drive(poly_arr_sum, [(au,), (aq,)])
        g_p = graph_of(poly_arr_sum)
        assert "ArrayBuf 'i'" in g_p and "fmt='I'" not in g_p and "fmt='q'" not in g_p, g_p
        assert poly_arr_sum(au) == sum(au)
        assert poly_arr_sum(aq) == sum(aq)

        drive(ten_loop_sum, [(ten_arrs, False), (ten_arrs, False)])
        assert ten_loop_sum(ten_arrs, False) == sum(sum(a) for a in ten_arrs)
        with pytest.raises(ValueError, match='ten_boom'):
            ten_loop_sum(ten_arrs, True)
        assert all(_mutex_byte(a) == 0 for a in ten_arrs)

        drive(early_return_find, [(au, bu, 14, 0, len(au)), (au, bu, 99, 0, len(au))])
        g_ef = graph_of(early_return_find)
        assert 'MaterializeLocal' not in g_ef, g_ef
        assert 'BoxInt' not in g_ef, g_ef
        assert _rt.state_frameless_status(_rt.code_state_addr(early_return_find.__code__)) == 1
        assert _rt.state_unboxed_sig(_rt.code_state_addr(early_return_find.__code__)) > 0
        assert early_return_find(au, bu, 14, 0, len(au)) == 14
        assert early_return_find(au, bu, 99, 0, len(au)) == -1
        with pytest.raises(IndexError):
            early_return_find(au, _array.array('I', [1]), 14, 0, len(au))

        # Warm unprof_inner_scan ONLY with bb_same (inner `ib += 2` never runs in Tier 1!), then execute bb_skip!
        drive(unprof_inner_scan, [(ab_i, bb_same), (ab_i, bb_same)])
        g_us = graph_of(unprof_inner_scan)
        assert 'MaterializeLocal 5 ' not in g_us, g_us  # `ib` (local 5) stays unboxed!
        d_us = _rt.get_code_state(unprof_inner_scan.__code__)['deopts']
        assert unprof_inner_scan(ab_i, bb_skip) == 7 + 8 + 9
        assert _rt.get_code_state(unprof_inner_scan.__code__)['deopts'] == d_us

        drive(cold_join_no_contam, [(au, bu, 0), (au, bu, 0)])
        assert cold_join_no_contam(au, bu, 0) == sum(au)
        assert cold_join_no_contam(au, bu, 1) == sum(au) + sum(bu)

    check(merge_u32, [(au, bu), (bu, au)], [(au, au), (_array.array('I'), au)])
    check(poly_arr_sum, [(au,), (aq,)], [(_array.array('i', [-1, 2, -3]),)])
    check(ten_loop_sum, [(ten_arrs, False)], [(ten_arrs, True)])
    check(
        early_return_find,
        [(au, bu, 14, 0, len(au)), (au, bu, 99, 0, len(au))],
        [(au, _array.array('I', [1]), 14, 0, len(au))],
    )
    check(unprof_inner_scan, [(ab_i, bb_same)], [(ab_i, bb_skip)])
    check(cold_join_no_contam, [(au, bu, 0)], [(au, bu, 1)])


def test_inline_refcounts_large_nonloop_and_splice_budget() -> None:
    """Layer 6: large (>300-block) non-loop functions disable inline refcounts; caller splice budget stays exact."""

    from ..runtime.compiling import INLINE_REFCOUNTS_LARGE_BLOCKS  # noqa: PLC0415
    from ..runtime.compiling import inline_refcounts_for  # noqa: PLC0415

    class _FakeBlk:
        __slots__ = ('loop',)

        def __init__(self, loop: bool = False) -> None:
            self.loop = loop

    class _FakeIR:
        __slots__ = ('blocks',)

        def __init__(self, blocks: list[_FakeBlk]) -> None:
            self.blocks = blocks

    big_straight = _FakeIR([_FakeBlk(False) for _ in range(INLINE_REFCOUNTS_LARGE_BLOCKS + 5)])
    big_looped = _FakeIR([_FakeBlk(i == 10) for i in range(INLINE_REFCOUNTS_LARGE_BLOCKS + 5)])
    small_straight = _FakeIR([_FakeBlk(False) for _ in range(20)])

    assert inline_refcounts_for(big_straight, speculates=True) is False
    assert inline_refcounts_for(big_looped, speculates=True) == 'loops'
    assert inline_refcounts_for(small_straight, speculates=True) == 'hot'
    assert inline_refcounts_for(small_straight, speculates=False) is False

    # Many sequential medium callee calls exceed `_MAX_TOTAL_SPLICED_OPS_STRAIGHT` and remain exact.
    def med_helper(x: int, y: int) -> int:
        a = x + y
        b = a ^ (x * 3)
        c = b + (y * 5)
        if c & 1:
            c = (c >> 1) + a
        else:
            c = (c >> 1) - b
        return c + (a & 7) - (b & 3)

    def wide_straight_caller(n: int) -> int:
        s = n
        s = med_helper(s, 1)
        s = med_helper(s, 2)
        s = med_helper(s, 3)
        s = med_helper(s, 4)
        s = med_helper(s, 5)
        s = med_helper(s, 6)
        s = med_helper(s, 7)
        s = med_helper(s, 8)
        s = med_helper(s, 9)
        s = med_helper(s, 10)
        s = med_helper(s, 11)
        s = med_helper(s, 12)
        s = med_helper(s, 13)
        s = med_helper(s, 14)
        s = med_helper(s, 15)
        s = med_helper(s, 16)
        return s

    with hir_session():
        drive(wide_straight_caller, [(1,), (42,)])
        g_wide = graph_of(wide_straight_caller)
        # Caller splice budget must splice early sites yet stop before all 16 sequential medium calls.
        ck_cnt = g_wide.count('CallKnown ')
        assert 1 <= ck_cnt < 16, (ck_cnt, g_wide)

    check(wide_straight_caller, [(1,), (42,)], [(-7,), (1000,)], leaves=False)


def test_analyze_int_ranges_preserves_spliced_resumed_edge() -> None:
    """
    Regression: `AnalyzeIntRanges` must never treat synthetic `Branch(ConstBool(True), spliced, resumed)` edges as dead.
    Otherwise, when a spliced callee's non-negative hot return joins with its `Resumed` block (reached after a callee
    cold-branch deopt returns `-1` or an out-of-range int), `AnalyzeIntRanges` drops the `Resumed` incoming edge from
    `live_in` and folds caller guards like `if fi != -1:` to `True` (silent wrong code, caught in `_Amd64Isel._seljmp`).
    """

    # 1. Direct spliced callee with cold-branch `return -1` and caller `if x != -1:` check.
    def callee_cold_neg(n: int) -> int:
        if n > 0:
            return n - 1
        return -1

    def caller_cold_neg(n: int, xs: list[int]) -> tuple[str, int]:
        x = callee_cold_neg(n)
        if x != -1:
            return ('hit', xs[x])
        return ('miss', x)

    # 2. Loop-based `_flagi` / `_seljmp` shape where empty-list exit is cold during warmup.
    def find_last_nz(xs: list[int], i: int) -> int:
        while i > 0:
            i -= 1
            if xs[i] != 0:
                return i
        return -1

    def use_last_nz(xs: list[int]) -> int:
        fi = find_last_nz(xs, len(xs))
        if fi != -1 and xs[fi] > 0:
            return xs[fi]
        return -99

    # 3. Nested spliced callee (`outer -> mid -> leaf`) where leaf cold-branch returns `-1`.
    def leaf_neg(n: int) -> int:
        if n > 0:
            return n - 1
        return -1

    def mid_neg(n: int) -> int:
        return leaf_neg(n)

    def outer_neg(n: int) -> tuple[str, int]:
        x = mid_neg(n)
        if x != -1:
            return ('nonneg', x)
        return ('neg', x)

    # 4. Callee bounded `[0, 3]` on hot arm must not suppress caller bounds check on `Resumed` return.
    def clamp_or_fallback(k: int) -> int:
        if k >= 0:
            return k & 3
        return 99

    def caller_sym_bound(xs: list[int], k: int) -> int:
        idx = clamp_or_fallback(k)
        if 0 <= idx < 4:
            return xs[idx]
        return -1

    hot_xs = [10, 20, 30, 40]
    with hir_session(threshold=2):
        # Warm strictly on the hot arm (> _COLD_BRANCH_MIN = 16) so the `-1` / fallback arm is pruned to `Leave`.
        for i in range(40):
            assert caller_cold_neg(1 + (i % 4), hot_xs) == ('hit', hot_xs[i % 4])
            assert use_last_nz(hot_xs) == 40
            assert outer_neg(i + 1) == ('nonneg', i)
            assert caller_sym_bound(hot_xs, i) == hot_xs[i & 3]
        assert wait_jit_idle()

        # Drive each caller until its optimizing-tier spliced compile lands (deterministic under TSan / hookless).
        for fn, args in (
                (caller_cold_neg, [(1, hot_xs), (2, hot_xs), (3, hot_xs), (4, hot_xs)]),
                (use_last_nz, [(hot_xs,)]),
                (outer_neg, [(1,), (2,), (3,), (4,)]),
                (caller_sym_bound, [(hot_xs, 0), (hot_xs, 1), (hot_xs, 2), (hot_xs, 3)]),
        ):
            md = drive(fn, args)
            assert md['tier'] == 'optimizing', (fn.__name__, md)
            assert md['spliced_sites'], (fn.__name__, md)

        # Now hit the cold branch in each spliced callee -> callee deopts -> returns via `Resumed`!
        assert caller_cold_neg(0, []) == ('miss', -1)
        assert caller_cold_neg(-5, []) == ('miss', -1)
        assert use_last_nz([]) == -99
        assert use_last_nz([0, 0]) == -99
        assert outer_neg(0) == ('neg', -1)
        assert caller_sym_bound(hot_xs, -1) == -1
        assert caller_sym_bound([], -1) == -1


def test_scalarfields_no_stale_cross_field_unbox_reuse() -> None:
    """
    Regression (`HIR-B1`): `cache_loop_scalar_fields` must only reuse a dominating unbox for a `StoreField`
    source `val = LoadField(...)` when that unbox unboxes the EXACT same `val` SSA op (not an earlier load of
    `(other, off2)` invalidated by an intervening `StoreField` to `other.y`).
    """

    class Pair:
        def __init__(self, x: ta.Any, y: ta.Any) -> None:
            self.x = x
            self.y = y

    def loop_float(s: Pair, o: Pair, n: int) -> float:
        t = 0.0
        for i in range(n):
            t += s.x + o.y
            if i & 1:
                o.y = t
            s.x = o.y
        return t

    def loop_int(s: Pair, o: Pair, n: int) -> int:
        t = 0
        for i in range(n):
            t += s.x + o.y
            if i & 1:
                o.y = t
            s.x = o.y
        return t

    want_f = loop_float(Pair(1.0, 2.0), Pair(3.0, 4.0), 10)
    want_i = loop_int(Pair(1, 2), Pair(3, 4), 10)

    with hir_session(threshold=2):
        drive(loop_float, [lambda: (Pair(1.0, 2.0), Pair(3.0, 4.0), 10)])
        assert loop_float(Pair(1.0, 2.0), Pair(3.0, 4.0), 10) == want_f

        drive(loop_int, [lambda: (Pair(1, 2), Pair(3, 4), 10)])
        assert loop_int(Pair(1, 2), Pair(3, 4), 10) == want_i

    check(loop_float, [lambda: (Pair(1.0, 2.0), Pair(3.0, 4.0), 10)], [lambda: (Pair(0.5, 1.5), Pair(2.5, 3.5), 12)])
    check(loop_int, [lambda: (Pair(1, 2), Pair(3, 4), 10)], [lambda: (Pair(2, 3), Pair(4, 5), 12)])


def test_re_pattern_match_observes_signal_handler_mutation() -> None:
    """
    Regression (`HIR-B1b`): `re.Pattern.{match,search,fullmatch}` call `PyErr_CheckSignals()` every 4096 steps
    and can therefore execute Python signal handlers. They must NOT be marked pure/non-clobbering, so loads
    and guards across them observe mutations performed by signal handlers.
    """

    import re as _re  # noqa: PLC0415
    import signal as _signal  # noqa: PLC0415

    if not (hasattr(_signal, 'SIGALRM') and hasattr(_signal, 'setitimer')):
        pytest.skip('SIGALRM/setitimer unavailable on this platform')

    pat = _re.compile(r'(a+)+b')

    class State:
        __slots__ = ('stop',)

        def __init__(self) -> None:
            self.stop = False

    def check_match(s: State, text: str) -> tuple[bool, bool, bool]:
        before = s.stop
        m = pat.match(text)
        after = s.stop
        return (before, after, m is not None)

    def run_with_alarm(text: str) -> tuple[bool, bool, bool, bool]:
        s = State()

        def on_alarm(_signum: int, _frame: ta.Any) -> None:
            s.stop = True

        prev = _signal.signal(_signal.SIGALRM, on_alarm)
        try:
            _signal.setitimer(_signal.ITIMER_REAL, 0.002)
            before, after, matched = check_match(s, text)
        finally:
            _signal.setitimer(_signal.ITIMER_REAL, 0.0)
            _signal.signal(_signal.SIGALRM, prev)
        return (before, after, s.stop, matched)

    want = run_with_alarm('a' * 21 + 'c')
    assert want == (False, True, True, False)

    with hir_session(threshold=2):
        drive(check_match, [(State(), 'aaaaab'), (State(), 'aaac')])
        g = graph_of(check_match)
        assert 'CallC' in g and ' pure' not in g, g
        got = run_with_alarm('a' * 21 + 'c')
        assert got == want, (got, want)


def test_entry_facts_clobbered_by_non_dominating_side_arm() -> None:
    """
    Regression (`HIR-B2`): `hoisting.factrules.entry_facts` must check ALL reachable paths between consecutive
    dominators for clobbers before carrying `guarded_types` / `guarded_vsets`, rather than walking only `idom`.
    """

    class Base:
        def __init__(self, x: float) -> None:
            self.x = x

    class Sub(Base):
        @property
        def x(self) -> float:
            return 999.0

        @x.setter
        def x(self, v: float) -> None:
            self.__dict__['x'] = v

    def mutate_cls(o: Base, do_swap: bool) -> None:
        if do_swap:
            o.__class__ = Sub

    def f_side_arm(o: Base, mode: int, n: int) -> tuple[float, float]:
        z = o.x
        if mode != 0:
            mutate_cls(o, mode == 2)
        t = 0.0
        for i in range(n):
            if i & 1:
                t += o.x
                o.x = t
        return (z, t)

    want_clean = f_side_arm(Base(1.0), 0, 6)
    want_morph = f_side_arm(Base(1.0), 2, 6)
    want_zero_iter = f_side_arm(Base(1.0), 2, 0)

    with hir_session(threshold=2):
        drive(f_side_arm, [lambda: (Base(1.0), 0, 6), lambda: (Base(1.0), 1, 6)])
        assert f_side_arm(Base(1.0), 0, 6) == want_clean
        assert f_side_arm(Base(1.0), 2, 6) == want_morph
        assert f_side_arm(Base(1.0), 2, 0) == want_zero_iter

    check(f_side_arm, [lambda: (Base(1.0), 0, 6), lambda: (Base(1.0), 1, 6)], [lambda: (Base(1.0), 2, 6)])


def test_guard_empty_dict_and_spliced_virtual_empty_dict_mutations() -> None:
    """
    Regression (`HIR-B3` + `VirtualEmptyDict` detached-materialization fix):
    1. `EliminateGuards` must invalidate `('emptydict', ...)` facts on `StoreDictItem` so a second
       `GuardEmptyDict` after `kw['k'] = 1` is preserved and raises `TypeError` when forwarding `**kw`.
    2. `FrameStateModel.materialize_virtual_empty_dict` must update aliased locals and stack slots in place when
       a spliced `**kw` `VirtualEmptyDict` materializes on mutation, preserving mutations, identity (`x is kw`),
       and CFG diamond/loop merges.
    """

    def inner_pure(*args: int) -> int:
        return len(args) + 1

    def outer_b3(mode: int, *args: int, **kw: int) -> tuple[int, int]:
        r1 = inner_pure(*args, **kw)
        if mode >= 1:
            kw['k'] = 1
        if mode == 1:
            return (r1, -1)
        r2 = inner_pure(*args, **kw)
        return (r1, r2)

    def caller_spliced_b3(mode: int, a: int) -> tuple[int, int]:
        return outer_b3(mode, a)

    def spliced_kw_mutate(**kw: int) -> tuple[int, int, bool]:
        alias = kw
        kw['a'] = 42
        return (len(kw), alias['a'], alias is kw)

    def spliced_kw_branch(flag: bool, **kw: int) -> tuple[int, int]:
        if flag:
            kw['x'] = 7
        return (len(kw), kw.get('x', 0))

    def spliced_kw_loop(n: int, **kw: int) -> int:
        for i in range(n):
            kw[f'k{i}'] = i
        return len(kw)

    def call_spliced_kw_all(flag: bool, n: int) -> tuple[ta.Any, ...]:
        return (spliced_kw_mutate(), spliced_kw_branch(flag), spliced_kw_loop(n))

    with hir_session(threshold=2):
        drive(inner_pure, [(1,)])
        drive(outer_b3, [(0, 1), (1, 1)])
        assert outer_b3(0, 1) == (2, 2)
        assert outer_b3(1, 1) == (2, -1)
        with pytest.raises(TypeError):
            outer_b3(2, 1)

        drive(caller_spliced_b3, [(0, 1), (1, 1)])
        assert caller_spliced_b3(0, 1) == (2, 2)
        assert caller_spliced_b3(1, 1) == (2, -1)
        with pytest.raises(TypeError):
            caller_spliced_b3(2, 1)

        drive(call_spliced_kw_all, [(False, 3), (True, 3)])
        assert call_spliced_kw_all(False, 3) == ((1, 42, True), (0, 0), 3)
        assert call_spliced_kw_all(True, 4) == ((1, 42, True), (1, 7), 4)

    check(outer_b3, [(0, 1), (1, 1)], [(2, 1)])
    check(caller_spliced_b3, [(0, 1), (1, 1)], [(2, 1)])
    check(call_spliced_kw_all, [(False, 3), (True, 3)], [(True, 0), (False, 5)])


def test_optraits_non_null_load_stack_consistency() -> None:
    """
    Regression (`HIR-B5`): `LoadStack` defaults to `non_null=False` (handler slots may hold NULL) and must NOT
    appear in `NON_NULL_DEF_OPS`; `entry_facts` must add `LoadStack` to `non_null` iff `op.non_null` is True.
    """

    from ...bytecode.decoding import decode  # noqa: PLC0415
    from ..ir.graphs import Block  # noqa: PLC0415
    from ..ir.graphs import Graph  # noqa: PLC0415
    from ..ir.graphs import Return  # noqa: PLC0415
    from ..ir.graphs import dominators  # noqa: PLC0415
    from ..ir.ops import Const  # noqa: PLC0415
    from ..ir.ops import LoadStack  # noqa: PLC0415
    from ..ir.ops import Op  # noqa: PLC0415
    from ..ir.optraits import NON_NULL_DEF_OPS  # noqa: PLC0415
    from ..passes.hoisting.factrules import entry_facts  # noqa: PLC0415

    assert LoadStack not in NON_NULL_DEF_OPS

    b = Block(number=0, note='entry')
    g = Graph(
        decoded=decode((lambda: None).__code__),
        nlocalsplus=0,
        entry=b,
        blocks=[b],
    )
    try:
        ls_maybe = ta.cast(Op, g.add(LoadStack(depth=0, non_null=False)))
        ls_sure = ta.cast(Op, g.add(LoadStack(depth=1, non_null=True)))
        ret_v = ta.cast(Op, g.add(Const(obj=None, type=type(None))))
        b.ops.extend((ls_maybe, ls_sure, ret_v))
        b.term = Return(value=ret_v, owned=False)

        order = g.reachable()
        ef = entry_facts(g, dominators(order), b)
        assert ls_maybe not in ef.non_null
        assert ls_sure in ef.non_null
    finally:
        g.dispose()


def test_memory_model_strict_and_relaxed_hir_and_linearizability() -> None:
    """
    Regression (`HIR-B1c`): verify `memory_model: Literal['strict', 'relaxed']` (default `'strict'`) across:
    - LICM (`LoadField` across mutable `Item`),
    - straight-line `ForwardLoads` (`LoadField` across mutable `Item` vs adjacent same-field forwarding),
    - `EliminateGuards` mutable data guards (`GuardFieldIs` / `GuardGlobal`) across mutable `Item`,
    - pure `range` loop invariant hoisting (preserved in `'strict'`),
    - partial-hoist protection when one mutable read feeds a loop `Phi`,
    - B2 `scalarfields` single-field vs cross-object mutable reads,
    - fail-closed `is_shared_heap_op` on an unknown `Op` subclass,
    - live concurrent reader/writer linearizability (`bad == 0` in `'strict'`),
    - API validation and session mode switching (`strict` <-> `relaxed`).
    """

    import threading  # noqa: PLC0415

    from ... import api as paal_api  # noqa: PLC0415
    from ..ir.ops import Op  # noqa: PLC0415
    from ..passes.guards import is_shared_heap_op  # noqa: PLC0415

    class _State:
        __slots__ = ('flag', 'other', 'opt', 'scale', 'bias', 'acc')

        def __init__(self, flag: int = 0, other: int = 0, opt: int | None = None) -> None:
            self.flag = flag
            self.other = other
            self.opt = opt
            self.scale = 3
            self.bias = 7
            self.acc = 0

    def loop_flag_box(s: _State, box: list[int], n: int) -> int:
        bad = 0
        for _ in range(n):
            bad += box[0] * (1 - s.flag)
        return bad

    def loop_flag_dict(s: _State, d: dict[int, int], n: int) -> int:
        bad = 0
        for i in range(n):
            bad += d[i] * (1 - s.flag)
        return bad

    def straight_flag_box(s: _State, box: list[int]) -> int:
        a = s.flag
        b = box[0]
        c = s.flag
        return a + b + c

    def straight_same_field(s: _State) -> int:
        a = s.flag
        b = s.flag
        return a + b

    def guard_opt_box(s: _State, box: list[int]) -> int:
        if s.opt is None:
            v = box[0]
            if s.opt is None:
                return v + 1
        return 0

    def pure_range_cfg(cfg: _State, n: int) -> int:
        tot = 0
        for i in range(n):
            tot += i * cfg.scale + cfg.bias
        return tot

    def partial_phi_and_flag(s: _State, n: int) -> int:
        last: ta.Any = 0
        tot = 0
        for _ in range(n):
            last = s.other
            tot += 1 - s.flag
        return tot + (1 if last is None else 0)

    def b2_single_field(s: _State, n: int) -> int:
        for i in range(n):
            s.acc += i
        return s.acc

    def b2_cross_list(s: _State, xs: list[int], n: int) -> int:
        for i in range(n):
            s.acc += xs[i]
        return s.acc

    def b2_cross_dict(s: _State, d: dict[int, int], n: int) -> int:
        for i in range(n):
            s.acc += d[i]
        return s.acc

    # Fail-closed check: an unknown Op subclass MUST be treated as touching shared heap.
    class _UnknownTestOp(Op):
        pass

    assert is_shared_heap_op(_UnknownTestOp()) is True

    # API defaults and validation.
    assert paal_api.DEFAULT_MEMORY_MODEL == 'strict'
    assert paal_api.get_default_memory_model() is None
    paal_api.set_default_memory_model('relaxed')
    try:
        assert paal_api.get_default_memory_model() == 'relaxed'
    finally:
        paal_api.set_default_memory_model(None)
    assert paal_api.get_default_memory_model() is None
    with pytest.raises(ValueError, match='memory_model'):
        paal_api.set_default_memory_model(ta.cast(ta.Any, 'bogus'))
    with pytest.raises(ValueError, match='memory_model'):
        paal_api.install(memory_model=ta.cast(ta.Any, 'bogus'))
    with pytest.raises(ValueError, match='memory_model'):
        paal_api.install(engine='rote', memory_model='relaxed')

    xs = [1, 2, 3, 4, 5, 6, 7, 8]
    box0 = [0]
    box1 = [1]
    dict0 = {i: 0 for i in range(10)}
    dict1 = {i: 1 for i in range(10)}

    # 1. Default (`strict`) mode IR + API guard + concurrent linearizability.
    with hir_session(threshold=2):
        # Switching memory_model while already installed MUST fail cleanly.
        with pytest.raises(RuntimeError, match='memory_model'):
            paal_api.install(memory_model='relaxed')

        # Lockable loop (`list` item + `LoadField`): `strict` hoists `s.flag` safely behind `ObjectLock`+`ArrayUnlock`.
        drive(loop_flag_box, [(_State(0), box0, 10), (_State(1), box1, 10)])
        g_lfb_s = graph_of(loop_flag_box)
        assert 'ObjectLock' in g_lfb_s and 'ArrayUnlock' in g_lfb_s, g_lfb_s
        assert g_lfb_s.index('ObjectLock') < g_lfb_s.index('LoadField') < g_lfb_s.index('phi'), g_lfb_s

        # Non-lockable loop (`dict` lookup can take blocking critical section): `strict` keeps `LoadField` in loop body.
        drive(loop_flag_dict, [(_State(0), dict0, 10), (_State(1), dict1, 10)])
        g_lfd_s = graph_of(loop_flag_dict)
        assert 'ObjectLock' not in g_lfd_s, g_lfd_s
        assert 'LoadField' in g_lfd_s and g_lfd_s.index('LoadField') > g_lfd_s.index('phi'), g_lfd_s

        drive(straight_flag_box, [(_State(1), box1)])
        g_sfb_s = graph_of(straight_flag_box)
        assert g_sfb_s.count('LoadField') == 2, g_sfb_s

        drive(straight_same_field, [(_State(1),)])
        g_ssf_s = graph_of(straight_same_field)
        assert g_ssf_s.count('LoadField') == 1, g_ssf_s

        drive(guard_opt_box, [(_State(0, 0, None), box1)])
        g_gob_s = graph_of(guard_opt_box)
        assert g_gob_s.count('GuardFieldIs') == 2 or g_gob_s.count('LoadField') == 2, g_gob_s

        drive(pure_range_cfg, [(_State(), 10)])
        g_prc_s = graph_of(pure_range_cfg)
        assert g_prc_s.count('LoadField') == 2, g_prc_s
        assert g_prc_s.rindex('LoadField') < g_prc_s.index('phi'), g_prc_s
        assert 'ObjectLock' not in g_prc_s, g_prc_s

        drive(partial_phi_and_flag, [(_State(0, 1), 10)])
        g_ppf_s = graph_of(partial_phi_and_flag)
        assert 'ObjectLock' in g_ppf_s and 'ArrayUnlock' in g_ppf_s, g_ppf_s

        drive(b2_single_field, [(_State(), 10)])
        g_b2s_s = graph_of(b2_single_field)
        loop_body_s = g_b2s_s[g_b2s_s.index('phi'):g_b2s_s.index('BackEdge')]
        assert g_b2s_s.index('LoadField') < g_b2s_s.index('phi') and 'LoadField' not in loop_body_s, g_b2s_s

        drive(b2_cross_list, [(_State(), xs, 8)])
        g_b2c_s = graph_of(b2_cross_list)
        loop_body_c = g_b2c_s[g_b2c_s.index('phi'):g_b2c_s.index('BackEdge')]
        assert 'ObjectLock' in g_b2c_s and 'ArrayUnlock' in g_b2c_s and ' locked' in g_b2c_s, g_b2c_s
        assert 'LoadField' not in loop_body_c, g_b2c_s

        drive(b2_cross_dict, [(_State(), dict0, 8)])
        g_b2d_s = graph_of(b2_cross_dict)
        loop_body_d = g_b2d_s[g_b2d_s.index('phi'):g_b2d_s.index('BackEdge')]
        assert 'ObjectLock' not in g_b2d_s and 'LoadField' in loop_body_d, g_b2d_s

        # Concurrent HIR-B1c linearizability stress under `strict`: writer sets `s.flag = 1` then `box[0] = 1`;
        # reader must NEVER observe `(box[0] == 1, s.flag == 0)` (`bad > 0`).
        n_rounds = 400
        states = [_State(0) for _ in range(n_rounds)]
        boxes = [[0] for _ in range(n_rounds)]
        start_ev = threading.Event()
        bad_total = 0
        errs: list[BaseException] = []

        def writer() -> None:
            try:
                start_ev.wait(timeout=10.0)
                for r in range(n_rounds):
                    states[r].flag = 1
                    boxes[r][0] = 1
            except BaseException as exc:  # noqa: BLE001
                errs.append(exc)

        wt = threading.Thread(target=writer)
        wt.start()
        start_ev.set()
        for r in range(n_rounds):
            bad_total += loop_flag_box(states[r], boxes[r], 200)
        wt.join(timeout=30.0)
        assert not wt.is_alive()
        assert not errs, errs
        assert bad_total == 0

    # 2. `relaxed` mode: cross-object hoisting, forwarding, guard elim, and B2 caching all activate.
    with hir_session(threshold=2, memory_model='relaxed'):
        drive(loop_flag_box, [(_State(0), box0, 10), (_State(1), box1, 10)])
        g_lfb_r = graph_of(loop_flag_box)
        assert 'ObjectLock' not in g_lfb_r, g_lfb_r
        assert 'LoadField' in g_lfb_r and g_lfb_r.index('LoadField') < g_lfb_r.index('phi'), g_lfb_r
        assert loop_flag_box(_State(0), box1, 5) == 5
        assert loop_flag_box(_State(1), box1, 5) == 0

        drive(loop_flag_dict, [(_State(0), dict0, 10), (_State(1), dict1, 10)])
        g_lfd_r = graph_of(loop_flag_dict)
        assert 'ObjectLock' not in g_lfd_r, g_lfd_r
        assert 'LoadField' in g_lfd_r and g_lfd_r.index('LoadField') < g_lfd_r.index('phi'), g_lfd_r
        assert loop_flag_dict(_State(0), dict1, 5) == 5
        assert loop_flag_dict(_State(1), dict1, 5) == 0

        drive(straight_flag_box, [(_State(1), box1)])
        g_sfb_r = graph_of(straight_flag_box)
        assert g_sfb_r.count('LoadField') == 1, g_sfb_r
        assert straight_flag_box(_State(2), box1) == 5

        drive(guard_opt_box, [(_State(0, 0, None), box1)])
        g_gob_r = graph_of(guard_opt_box)
        assert g_gob_r.count('GuardFieldIs') <= 1 and g_gob_r.count('LoadField') <= 1, g_gob_r
        assert guard_opt_box(_State(0, 0, None), box1) == 2

        drive(partial_phi_and_flag, [(_State(0, 1), 10)])
        g_ppf_r = graph_of(partial_phi_and_flag)
        assert g_ppf_r.index('LoadField') < g_ppf_r.index('phi'), g_ppf_r

        drive(b2_cross_list, [(_State(), xs, 8)])
        g_b2c_r = graph_of(b2_cross_list)
        loop_body_cr = g_b2c_r[g_b2c_r.index('phi'):g_b2c_r.index('BackEdge')]
        assert 'ObjectLock' not in g_b2c_r, g_b2c_r
        assert g_b2c_r.index('LoadField') < g_b2c_r.index('phi') and 'LoadField' not in loop_body_cr, g_b2c_r
        assert b2_cross_list(_State(), xs, 8) == sum(xs)

        drive(b2_cross_dict, [(_State(), dict0, 8)])
        g_b2d_r = graph_of(b2_cross_dict)
        loop_body_dr = g_b2d_r[g_b2d_r.index('phi'):g_b2d_r.index('BackEdge')]
        assert 'ObjectLock' not in g_b2d_r, g_b2d_r
        assert g_b2d_r.index('LoadField') < g_b2d_r.index('phi') and 'LoadField' not in loop_body_dr, g_b2d_r
        assert b2_cross_dict(_State(), dict0, 8) == 0

    # 3. Switching back to `strict` MUST discard cached relaxed code (`fresh=True`).
    with hir_session(threshold=2, memory_model='strict'):
        drive(loop_flag_box, [(_State(0), box0, 10), (_State(1), box1, 10)])
        g_lfb_s2 = graph_of(loop_flag_box)
        assert 'ObjectLock' in g_lfb_s2 and 'ArrayUnlock' in g_lfb_s2, g_lfb_s2
        drive(loop_flag_dict, [(_State(0), dict0, 10), (_State(1), dict1, 10)])
        g_lfd_s2 = graph_of(loop_flag_dict)
        assert 'ObjectLock' not in g_lfd_s2 and g_lfd_s2.index('LoadField') > g_lfd_s2.index('phi'), g_lfd_s2

    # Value parity for both modes.
    check(loop_flag_box, [(_State(0), box0, 10), (_State(1), box1, 10)], [(_State(0), box1, 7)])
    check(
        loop_flag_box,
        [(_State(0), box0, 10), (_State(1), box1, 10)],
        [(_State(0), box1, 7)],
        memory_model='relaxed',
    )
    check(straight_flag_box, [(_State(1), box1)], [(_State(3), [4])])
    check(straight_flag_box, [(_State(1), box1)], [(_State(3), [4])], memory_model='relaxed')
    check(pure_range_cfg, [(_State(), 10)], [(_State(), 25)])
    check(
        b2_cross_list,
        [lambda: (_State(), xs, 8)],
        [lambda: (_State(), xs, 4)],
        memory_model='relaxed',
    )


class _ObjLockVecInline:
    def __init__(self, x: float, y: float, z: float) -> None:
        self.x = x
        self.y = y
        self.z = z
        self.stop = False


class _ObjLockVecSlot:
    __slots__ = ('x', 'y', 'z')

    def __init__(self, x: int, y: int, z: int) -> None:
        self.x = x
        self.y = y
        self.z = z


def test_object_lock_scalar_field_caching_and_locked_stores() -> None:
    """
    `cache_loop_scalar_fields` under default `strict`:
    - Acquires/reuses loop-scoped `ObjectLock` for multi-field scalar caching on inline-values and `__slots__`
      objects, rewriting stores on locked owners to `StoreField(locked=True)` (zero per-iteration mutex ops)
      and non-slot stores on unlocked owners to `StoreField(trylock_only=True)` (deadlock-free + aliasing safe).
    - Preserves exact results on aliased `f(a, a)`, materialized `__dict__` (`vars(p)`), exit-feeding `while`
      livelock protection, concurrent multithreaded contention, Vault round-trip, and cross-arch amd64/arm64.
    """

    import builtins  # noqa: PLC0415
    import threading  # noqa: PLC0415

    from ... import _rt  # noqa: PLC0415
    from ... import get_compiled_metadata  # noqa: PLC0415
    from ...targets import Target  # noqa: PLC0415
    from ..profiling.reading import RecordedProfile  # noqa: PLC0415
    from ..profiling.store import ProfileStore  # noqa: PLC0415
    from ..runtime.compiling import Inputs  # noqa: PLC0415
    from ..runtime.compiling import generate  # noqa: PLC0415
    from ..runtime.compiling import plan_sites  # noqa: PLC0415
    from ..runtime.tiers import OPTIMIZING as _OPT_TIER  # noqa: PLC0415
    from ..vault.loader import materialize_artifact  # noqa: PLC0415
    from ..vault.reloc import compile_relocatable  # noqa: PLC0415

    def accum_inline(v: _ObjLockVecInline, n: int) -> float:
        for i in range(n):
            f = i * 0.5
            v.x += f
            v.y -= f * 2.0
            v.z += f * 3.0
        return v.x + v.y + v.z

    def accum_slot(v: _ObjLockVecSlot, n: int) -> int:
        for i in range(n):
            v.x += i
            v.y += i * 2
            v.z -= i
        return v.x + v.y + v.z

    def two_bodies(a: _ObjLockVecInline, b: _ObjLockVecInline, n: int) -> float:
        for i in range(n):
            d = i * 0.25
            a.x -= d
            a.y += d
            b.x += d * 2.0
            b.y -= d * 2.0
        return a.x + a.y + b.x + b.y

    def while_stop_mut(v: _ObjLockVecInline) -> float:
        k = 0
        while not v.stop:
            v.x += 1.0
            v.y += 2.0
            k += 1
            if k >= 100_000:
                break
        return v.x + v.y

    with hir_session(threshold=2):
        drive(accum_inline, [(_ObjLockVecInline(0.0, 0.0, 0.0), 10), (_ObjLockVecInline(1.0, 2.0, 3.0), 5)])
        g_in = graph_of(accum_inline)
        lb_in = g_in[g_in.index('phi'):g_in.index('BackEdge')]
        assert g_in.count('ObjectLock') == 1 and 'ArrayUnlock' in g_in and ' locked' in g_in, g_in
        assert 'LoadField' not in lb_in, g_in
        d0 = _rt.get_code_state(accum_inline.__code__)['deopts']
        vi = _ObjLockVecInline(1.0, 2.0, 3.0)
        assert accum_inline(vi, 20) == 1.0 + 2.0 + 3.0 + sum((i * 0.5) * 2.0 for i in range(20))
        assert _rt.get_code_state(accum_inline.__code__)['deopts'] == d0

        # Materializing `__dict__` via `vars(vi)` must bail out of `ObjectLock` cleanly without losing edits.
        vi_d = _ObjLockVecInline(1.0, 2.0, 3.0)
        _ = vars(vi_d)
        assert accum_inline(vi_d, 10) == 1.0 + 2.0 + 3.0 + sum((i * 0.5) * 2.0 for i in range(10))

        drive(accum_slot, [(_ObjLockVecSlot(0, 0, 0), 10), (_ObjLockVecSlot(1, 2, 3), 5)])
        g_sl = graph_of(accum_slot)
        lb_sl = g_sl[g_sl.index('phi'):g_sl.index('BackEdge')]
        assert g_sl.count('ObjectLock') == 1 and 'ArrayUnlock' in g_sl and ' locked' in g_sl, g_sl
        assert 'LoadField' not in lb_sl, g_sl
        d1 = _rt.get_code_state(accum_slot.__code__)['deopts']
        vs = _ObjLockVecSlot(1, 2, 3)
        assert accum_slot(vs, 20) == 1 + 2 + 3 + sum(i * 2 for i in range(20))
        assert _rt.get_code_state(accum_slot.__code__)['deopts'] == d1

        # Two objects with overlapping stored field offsets: `a` locked + cached, `b` trylock_only.
        drive(two_bodies, [(_ObjLockVecInline(0.0, 0.0, 0.0), _ObjLockVecInline(1.0, 1.0, 0.0), 10)])
        g_tb = graph_of(two_bodies)
        assert g_tb.count('ObjectLock') == 1 and ' locked' in g_tb and ' trylock' in g_tb, g_tb
        a_d, b_d = _ObjLockVecInline(1.0, 2.0, 0.0), _ObjLockVecInline(3.0, 4.0, 0.0)
        assert two_bodies(a_d, b_d, 10) == 10.0
        assert a_d.x == 1.0 - sum(i * 0.25 for i in range(10))
        assert b_d.x == 3.0 + sum(i * 0.5 for i in range(10))
        # Aliased `two_bodies(c, c, 10)` MUST bail out cleanly and apply BOTH updates!
        c_a = _ObjLockVecInline(5.0, 7.0, 0.0)
        res_al = two_bodies(c_a, c_a, 10)
        want_cx = 5.0 + sum(i * 0.25 for i in range(10))
        want_cy = 7.0 - sum(i * 0.25 for i in range(10))
        assert c_a.x == want_cx and c_a.y == want_cy and res_al == 2.0 * (want_cx + want_cy)

        # Exit-feeding `while not v.stop:` MUST NOT emit `ObjectLock` on `v` (prevents livelock).
        v_done = _ObjLockVecInline(0.0, 0.0, 0.0)
        v_done.stop = True
        drive(while_stop_mut, [(v_done,), (v_done,)])
        assert 'ObjectLock' not in graph_of(while_stop_mut), graph_of(while_stop_mut)

        # Concurrent multithreaded contention on locked multi-field writer + external reader/writer: 0 deadlocks!
        shared_v = _ObjLockVecInline(0.0, 0.0, 0.0)
        stop_ev = threading.Event()
        errs: list[BaseException] = []

        def _contender() -> None:
            try:
                k = 0
                while not stop_ev.is_set():
                    _ = shared_v.x + shared_v.y + shared_v.z
                    if (k & 7) == 0:
                        shared_v.z = shared_v.z + 1.0
                    k += 1
            except BaseException as exc:  # noqa: BLE001
                errs.append(exc)

        tc = threading.Thread(target=_contender)
        tc.start()
        try:
            for _ in range(80):
                accum_inline(shared_v, 50)
        finally:
            stop_ev.set()
            tc.join(timeout=15.0)
        assert not tc.is_alive()
        assert not errs, errs

        # Vault round-trip + cross-arch amd64/arm64 on inline locked, slot locked, and trylock_only stores.
        for fn_v in (accum_inline, accum_slot, two_bodies):
            md = get_compiled_metadata(fn_v)
            assert md is not None and md.get('tier') == 'optimizing'
            prof = md.get('profile')
            assert isinstance(prof, ProfileStore)
            made = Inputs(
                tier=_OPT_TIER,
                profile=RecordedProfile(prof),
                dicts=(fn_v.__globals__, builtins.__dict__),
                site_plans=plan_sites(fn_v.__code__, RecordedProfile(prof)),
            )
            art = compile_relocatable(fn_v.__code__, made, direct_entries=True)
            assert art is not None
            loaded = materialize_artifact(
                art,
                fn_v.__code__,
                own_globals=fn_v.__globals__,
                own_builtins=builtins.__dict__,
                direct_entries=True,
                verify_epoch=False,
            )
            assert loaded.mem.size > 0
            for arch in ('amd64', 'arm64'):
                gen = generate(fn_v.__code__, made, target=Target(arch, 'linux'))
                assert len(gen.machine) > 0, arch

    check(
        two_bodies,
        [(_ObjLockVecInline(0.0, 0.0, 0.0), _ObjLockVecInline(1.0, 1.0, 0.0), 10)],
        [
            lambda: (v := _ObjLockVecInline(2.0, 3.0, 0.0), v, 10),
            lambda: (_ObjLockVecInline(2.0, 3.0, 0.0), _ObjLockVecInline(4.0, 5.0, 0.0), 0),
        ],
    )


def test_object_lock_cross_thread_load_field_no_deadlock() -> None:
    """
    Regression test: `LoadField` on a cross-thread mortal object (`ob_ref_shared == 0`) while `ObjectLock` holds
    `owner->ob_mutex` must NOT re-lock `owner->ob_mutex` via `Py_BEGIN_CRITICAL_SECTION(owner)` (self-deadlock) or
    acquire a second object's mutex blocking (AB-BA deadlock).
    """

    import threading  # noqa: PLC0415

    from ... import _rt  # noqa: PLC0415

    def accum_inline(v: _ObjLockVecInline, n: int) -> float:
        for i in range(n):
            f = i * 0.5
            v.x += f
            v.y -= f * 2.0
            v.z += f * 3.0
        return v.x + v.y + v.z

    def lock_a_read_b(a: _ObjLockVecInline, b: _ObjLockVecInline, n: int) -> float:
        acc = 0.0
        for i in range(n):
            a.x += i * 0.25
            a.y -= i * 0.25
            acc += b.z
        return acc + a.x + a.y

    with hir_session(threshold=2):
        drive(accum_inline, [(_ObjLockVecInline(0.0, 0.0, 0.0), 10), (_ObjLockVecInline(1.0, 2.0, 3.0), 5)])
        assert 'ObjectLock' in graph_of(accum_inline), graph_of(accum_inline)

        drive(
            lock_a_read_b,
            [(_ObjLockVecInline(0.0, 0.0, 0.0), _ObjLockVecInline(0.0, 0.0, 1.5), 10)],
        )
        assert 'ObjectLock' in graph_of(lock_a_read_b), graph_of(lock_a_read_b)

        # 1. Deterministic single-shot cross-thread fresh float (`ob_ref_shared == 0`) on locked owner:
        #    before the fix, `accum_inline(v_xt, 10)` self-deadlocked 100% deterministically on the first call!
        v_xt = _ObjLockVecInline(0.0, 0.0, 0.0)

        def _write_fresh_floats(target: _ObjLockVecInline) -> None:
            # Brand-new floats allocated on a worker thread have `ob_tid != main_tid` and `ob_ref_shared == 0`.
            target.x = float(101) + 0.125
            target.y = float(202) + 0.25
            target.z = float(303) + 0.5

        t_init = threading.Thread(target=_write_fresh_floats, args=(v_xt,))
        t_init.start()
        t_init.join(timeout=10.0)
        assert not t_init.is_alive()

        d_before = _rt.get_code_state(accum_inline.__code__)['deopts']
        got_xt = accum_inline(v_xt, 10)
        want_xt = 101.125 + 202.25 + 303.5 + sum((i * 0.5) * 2.0 for i in range(10))
        assert got_xt == want_xt
        # Already-locked tag (`owner | 1`) upgrades via `_Py_NewRefWithLock` in place with zero deopt!
        assert _rt.get_code_state(accum_inline.__code__)['deopts'] == d_before

        # 2. Aliased `lock_a_read_b(v_al, v_al, 10)` with cross-thread fresh float in `v_al.z`:
        v_al = _ObjLockVecInline(0.0, 0.0, 0.0)
        t_al = threading.Thread(target=_write_fresh_floats, args=(v_al,))
        t_al.start()
        t_al.join(timeout=10.0)
        assert not t_al.is_alive()
        got_al = lock_a_read_b(v_al, v_al, 10)
        assert got_al == 10 * 303.5 + 101.125 + 202.25

        # 3. Sustained cross-thread contention + AB-BA pressure across two locked objects: zero deadlocks!
        obj_a = _ObjLockVecInline(0.0, 0.0, 0.0)
        obj_b = _ObjLockVecInline(0.0, 0.0, 1.0)
        stop_ev = threading.Event()
        errs: list[BaseException] = []

        def _hammer() -> None:
            try:
                k = 0
                while not stop_ev.is_set():
                    obj_a.z = float(k) + 0.25
                    obj_b.z = float(k) + 0.75
                    _ = obj_b.x + obj_a.x
                    k += 1
            except BaseException as exc:  # noqa: BLE001
                errs.append(exc)

        th = threading.Thread(target=_hammer)
        th.start()
        try:
            for _ in range(300):
                accum_inline(obj_a, 25)
                lock_a_read_b(obj_a, obj_b, 20)
                lock_a_read_b(obj_b, obj_a, 20)
        finally:
            stop_ev.set()
            th.join(timeout=15.0)
        assert not th.is_alive()
        assert not errs, errs


def test_eliminate_self_stores_preserves_missing_class_attr_and_deleted_semantics() -> None:
    """
    `eliminate_self_stores` must never drop `LoadField`/`StoreField` unless the field is already proven present on
    the instance (and non-default) with no intervening clobber or `DeleteField`:
    - Missing instance attrs and unset `__slots__` must still raise `AttributeError` on `o.x = o.x` and
      `o.x = o.x if cond else v`.
    - Inherited class attrs (`C.x = 42`) must still materialize `c.__dict__['x'] = 42` on `c.x = c.x` and
      `c.x = c.x if cond else v` so subsequent `C.x = 999` leaves `c.x == 42`.
    - A prior dominating load followed by `del b.x` (including along a loop back-edge) must not elide a subsequent
      self-store.
    - Legitimate `self.x = self.x if self.x > other.x else other.x` (`Pt.maximize`) still eliminates both arms.
    """

    class _Dyn:
        def __init__(self, set_x: bool = True) -> None:
            if set_x:
                self.x = 1

    class _Slot:
        __slots__ = ('x',)

        def __init__(self, set_x: bool = True) -> None:
            if set_x:
                self.x = 1

    class _ClsAttr:
        x = 42

        def __init__(self, set_x: bool = True) -> None:
            if set_x:
                self.x = 1

    class _ClsAttr2:
        x = 42

        def __init__(self, set_x: bool = True) -> None:
            if set_x:
                self.x = 1

    class _Pt:
        def __init__(self, x: float, y: float) -> None:
            self.x = x
            self.y = y

        def maximize(self, other: _Pt) -> _Pt:
            self.x = self.x if self.x > other.x else other.x
            self.y = self.y if self.y > other.y else other.y
            return self

    def direct_dyn(o: _Dyn) -> None:
        o.x = o.x

    def diamond_dyn(o: _Dyn, cond: bool, v: int) -> None:
        o.x = o.x if cond else v

    def direct_slot(o: _Slot) -> None:
        o.x = o.x

    def diamond_slot(o: _Slot, cond: bool, v: int) -> None:
        o.x = o.x if cond else v

    def direct_cls(o: _ClsAttr) -> None:
        o.x = o.x

    def diamond_cls(o: _ClsAttr2, cond: bool, v: int) -> None:
        o.x = o.x if cond else v

    def loop_del_then_self_store(a: _Dyn, b: _Dyn, n: int) -> int:
        s = a.x
        for i in range(n):
            a.x = a.x
            if i == 0:
                del b.x
        return s

    from ... import is_compiled  # noqa: PLC0415

    with hir_session(threshold=2):
        dw = _Dyn(True)
        sw = _Slot(True)
        cw1 = _ClsAttr(True)
        cw2 = _ClsAttr2(True)
        p1, p2 = _Pt(1.0, 2.0), _Pt(3.0, 0.5)
        drive(direct_dyn, [(dw,)])
        drive(diamond_dyn, [(dw, True, 2), (dw, False, 1)])
        drive(direct_slot, [(sw,)])
        drive(diamond_slot, [(sw, True, 2), (sw, False, 1)])
        drive(direct_cls, [(cw1,)])
        drive(diamond_cls, [(cw2, True, 2), (cw2, False, 1)])
        drive(loop_del_then_self_store, [(_Dyn(True), _Dyn(True), 3)])
        drive(_Pt.maximize, [(p1, p2)])

        assert is_compiled(direct_dyn)
        assert is_compiled(diamond_dyn)
        assert is_compiled(direct_slot)
        assert is_compiled(diamond_slot)
        assert is_compiled(direct_cls)
        assert is_compiled(diamond_cls)
        assert is_compiled(loop_del_then_self_store)
        assert is_compiled(_Pt.maximize)
        # `_Pt.maximize` still eliminates BOTH the diamond (`x`) and direct (`y`) self-stores (only 2 StoreFields
        # remain - one on each mutating arm - instead of 3, and `Null` feeds the diamond phi).
        max_g = graph_of(_Pt.maximize)
        assert max_g.count('StoreField') == 2 and 'Null' in max_g, max_g

        with pytest.raises(AttributeError):
            direct_dyn(_Dyn(False))
        with pytest.raises(AttributeError):
            diamond_dyn(_Dyn(False), True, 99)
        with pytest.raises(AttributeError):
            direct_slot(_Slot(False))
        with pytest.raises(AttributeError):
            diamond_slot(_Slot(False), True, 99)

        c1 = _ClsAttr(False)
        direct_cls(c1)
        assert 'x' in c1.__dict__ and c1.__dict__['x'] == 42
        _ClsAttr.x = 999
        assert c1.x == 42

        c2 = _ClsAttr2(False)
        diamond_cls(c2, True, 777)
        assert 'x' in c2.__dict__ and c2.__dict__['x'] == 42
        _ClsAttr2.x = 999
        assert c2.x == 42

        aliased = _Dyn(True)
        with pytest.raises(AttributeError):
            loop_del_then_self_store(aliased, aliased, 2)


def test_hoist_is_cell_load_does_not_hoist_unguarded_slot_at_cell_offset() -> None:
    """
    The first `__slots__` member of a user class lives at the same byte offset as `PyCellObject.ob_ref`
    (`CELL_REF`). `_h_load_field`'s `is_cell_load` check must require `op.cls is types.CellType`, never guessing
    from `op.offset == CELL_REF` on an arbitrary `LoadLocal` - otherwise a slot `LoadField` whose `GuardType`
    could not hoist (e.g. because a later `del obj` excluded `obj` from `bound_locals`/`non_null`) hoists above
    its `GuardType` into the loop preheader and segfaults when called with `n=0` and a non-slot object (such as an
    `int` whose raw digits sit at `+CELL_REF`). Real closure cells must still hoist cleanly.
    """

    class _Slot0:
        __slots__ = ('x',)

        def __init__(self, x: int) -> None:
            self.x = x

    def slot_with_post_loop_del(obj: ta.Any, n: int, do_del: bool) -> int:
        _ = obj
        tot = 0
        for _ in range(n):
            tot += obj.x
        if do_del:
            del obj
        return tot

    def make_closure_loop(val: int) -> ta.Callable[[int], int]:
        cell_v = val

        def run(n: int) -> int:
            tot = cell_v
            for _ in range(n):
                tot += cell_v
            return tot

        return run

    with hir_session(threshold=2):
        drive(slot_with_post_loop_del, [(_Slot0(10), 5, False), (_Slot0(20), 3, False)])
        g_txt = graph_of(slot_with_post_loop_del)
        # LoadField must remain inside the loop body AFTER GuardType, never hoisted into b0!
        b0_txt = g_txt.split('\nb1:')[0]
        assert 'LoadField' not in b0_txt, g_txt

        # Calling with an integer (raw digits at +CELL_REF) and 0 iterations must return 0 cleanly, never segfault!
        assert slot_with_post_loop_del(0x4141414141414141, 0, False) == 0
        assert slot_with_post_loop_del(None, 0, True) == 0
        assert slot_with_post_loop_del(_Slot0(7), 4, True) == 28

        # Real closure cell load must still hoist into the preheader!
        closure_fn = make_closure_loop(11)
        drive(closure_fn, [(5,), (3,)])
        cg_txt = graph_of(closure_fn)
        assert 'LoadField' in cg_txt.split('\nb1:')[0], cg_txt
        assert closure_fn(6) == 77
        assert closure_fn(0) == 11
