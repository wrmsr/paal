# ruff: noqa: ANN001, ANN201, ANN202, S101
"""
Regression tests for bugs surfaced during the CPython 3.15.2t full-stdlib soak:
1. Exact `±2**53` range check on `IntToFloat(exact=True)` and `UnboxNumber` so `int / int` avoids double-rounding
   (`test_long.test_correctly_rounded_true_division`, `test_datetime.test_microsecond_rounding_fraction`) and
   `int <cmp> float` never equates `(1 << 53) + 1` with `float(1 << 53)`.
2. CPython 3.15 `check_periodics_at_end` deferral after `LOAD_SPECIAL` + `CALL` (`test_with.InterruptDuringEnter`),
   ensuring `KeyboardInterrupt` raised during `__enter__` is delivered inside the `with` body so `__exit__` runs.
3. Free-threaded lock discipline (`is_unique_unlocked`) in `paal/llpy/{mappings,seqs,builtins,runtime}.py` and
   `for_iter_virtual_dict` under concurrent mutation (`test_weakref.test_threaded_weak_value_dict_copy`).
"""
import enum
import sys
import threading
import typing as ta
import weakref

import pytest

from ..testing import check
from ..testing import drive
from ..testing import graph_of
from ..testing import hir_session


##


def test_exact_int_to_float_true_div_and_cmp() -> None:
    def int_div(a, b):
        return a / b

    def poly_div(a, b):
        return a / b

    def int_cmp_float(a, b):
        return (a == b, a != b, a < b, a <= b, a > b, a >= b)

    def poly_cmp(a, b):
        return (a == b, a < b, a > b)

    # Exact cases from test_long (correctly_rounded_true_division) and test_datetime (microsecond_rounding_fraction)
    a_long = 63050394783186940  # > 2**53; double-rounding via f64 gives the wrong ULP when divided by 7
    a_edge = (1 << 53) + 1
    f_edge = float(1 << 53)
    a_dt = 5_000_000_000
    b_dt = 9_999_999_999_999_999

    exp_long = a_long / 7
    exp_neg_long = (-a_long) / 7
    exp_dt = a_dt / b_dt
    exp_edge_div = a_edge / 3

    with hir_session():
        drive(int_div, [(10, 2), (7, 3)])
        drive(poly_div, [(10, 2), (10.0, 2.0), (10, 2.0)])
        drive(int_cmp_float, [(10, 10.0), (9, 10.0), (11, 10.0)])
        drive(poly_cmp, [(10, 10.0), (10.0, 10), (10, 10), (10.0, 10.0)])

        assert 'IntToFloat exact' in graph_of(int_div)
        assert 'IntToFloat exact' in graph_of(int_cmp_float)

        # Single-rounded exact int / int beyond 2**53
        assert int_div(a_long, 7) == exp_long
        assert int_div(-a_long, 7) == exp_neg_long
        assert int_div(a_dt, b_dt) == exp_dt
        assert int_div(a_edge, 3) == exp_edge_div
        assert int_div(1 << 53, 2) == float(1 << 52)
        assert int_div(-(1 << 53), 2) == -float(1 << 52)

        assert poly_div(a_long, 7) == exp_long
        assert poly_div(a_dt, b_dt) == exp_dt
        assert poly_div(a_edge, 3) == exp_edge_div

        # Exact int <cmp> float at the 2**53 boundary
        assert int_cmp_float(1 << 53, f_edge) == (True, False, False, True, False, True)
        assert int_cmp_float(a_edge, f_edge) == (False, True, False, False, True, True)
        assert int_cmp_float(-a_edge, -f_edge) == (False, True, True, True, False, False)
        assert int_cmp_float(a_long, float(a_long)) == (a_long == float(a_long), a_long != float(a_long),
                                                        a_long < float(a_long), a_long <= float(a_long),
                                                        a_long > float(a_long), a_long >= float(a_long))

        assert poly_cmp(a_edge, f_edge) == (False, False, True)
        assert poly_cmp(f_edge, a_edge) == (False, True, False)
        assert poly_cmp(1 << 53, f_edge) == (True, False, False)


def test_with_interrupt_during_enter_runs_exit() -> None:
    _testinternalcapi = pytest.importorskip('_testinternalcapi')
    cm_cls = getattr(_testinternalcapi, 'SelfInterruptingContextManager', None)
    if cm_cls is None:
        pytest.skip('_testinternalcapi.SelfInterruptingContextManager not available')

    class DummyCM:
        def __init__(self) -> None:
            self._in = False

        def within(self) -> bool:
            return self._in

        def __enter__(self) -> None:
            self._in = True

        def __exit__(self, *args: object) -> None:
            self._in = False

    def run_with(cm):
        entered_inside = False
        try:
            with cm:
                entered_inside = cm.within()
        except KeyboardInterrupt:
            return ('interrupted', entered_inside, cm.within())
        return ('ok', entered_inside, cm.within())

    with hir_session():
        # Warm and compile `run_with` on a normal context manager first so the JITted code runs `with cm:`.
        drive(run_with, [(DummyCM(),)])
        cm = cm_cls()
        assert not cm.within()
        status, _entered, still_within = run_with(cm)
        assert status == 'interrupted'
        assert not still_within


def test_threaded_weak_value_dict_copy_and_mutations() -> None:
    class Obj:
        pass

    def copy_loop(wvd, rounds):
        total = 0
        for _ in range(rounds):
            c = wvd.copy()
            total += len(c)
        return total

    def mut_dict_loop(d, n):
        for i in range(n):
            k = i & 63
            d[k] = i
            _ = d.get(k)
            if (i & 7) == 0:
                d.pop(k, None)

    def mut_set_loop(s, n):
        for i in range(n):
            k = i & 63
            s.add(k)
            _ = k in s
            if (i & 7) == 0:
                s.discard(k)

    with hir_session():
        # Warm JIT on single-threaded runs before spawning concurrent mutators.
        wvd0: weakref.WeakValueDictionary[int, Obj] = weakref.WeakValueDictionary()
        o0 = Obj()
        wvd0[0] = o0
        drive(copy_loop, [(wvd0, 5)])
        drive(mut_dict_loop, [({}, 20)])
        drive(mut_set_loop, [(set(), 20)])

        # Concurrent WeakValueDictionary.copy() while another thread drops objects (firing weakref callbacks)
        wvd: weakref.WeakValueDictionary[int, Obj] = weakref.WeakValueDictionary()
        keep = [Obj() for _ in range(64)]
        for i, obj in enumerate(keep):
            wvd[i] = obj

        stop = threading.Event()
        errors: list[BaseException] = []

        def churn() -> None:
            try:
                i = 0
                while not stop.is_set():
                    idx = i & 63
                    keep[idx] = Obj()
                    wvd[idx] = keep[idx]
                    i += 1
            except BaseException as exc:  # noqa: BLE001
                errors.append(exc)

        t = threading.Thread(target=churn)
        t.start()
        try:
            copy_loop(wvd, 400)
        finally:
            stop.set()
            t.join()
        assert not errors, errors

        # Concurrent dict and set mutations on shared containers owned by the main thread
        shared_d: dict[int, int] = {i: i for i in range(64)}
        shared_s: set[int] = set(range(64))
        barrier = threading.Barrier(4)

        def worker(fn, container) -> None:
            try:
                barrier.wait()
                fn(container, 1000)
            except BaseException as exc:  # noqa: BLE001
                errors.append(exc)

        threads = [
            threading.Thread(target=worker, args=(mut_dict_loop, shared_d)),
            threading.Thread(target=worker, args=(mut_dict_loop, shared_d)),
            threading.Thread(target=worker, args=(mut_set_loop, shared_s)),
            threading.Thread(target=worker, args=(mut_set_loop, shared_s)),
        ]
        for th in threads:
            th.start()
        for th in threads:
            th.join()
        assert not errors, errors


def test_freethreaded_dict_pop_set_binops_and_virtual_dict_iter_zero_deopt() -> None:
    """
    When containers have `refcount > 1` under concurrent threads, `DictPop`, `set` binops, `set.isdisjoint`, and
    `VirtualDictIter` must take their free-threaded `mutex_trylock` path with ZERO deopts and exact results.
    """

    from ... import _rt

    def pop_ops(d, k1, k2):
        d[k1] = 10
        v1 = d.pop(k1, -1)
        v2 = d.pop(k2, -1)
        return v1 + v2

    def set_ops(a, b):
        u = a | b
        i = a & b
        s = a - b
        x = a ^ b
        dj = a.isdisjoint(b)
        c = set(a)
        c |= b
        c &= u
        c -= s
        c ^= x
        return len(u) + len(i) + len(s) + len(x) + len(c) + int(dj)

    def iter_keys(d):
        return {k for k in d if k >= 2}

    def iter_vals(d):
        tot = 0
        for v in d.values():
            tot += v
        return tot

    def iter_items(d):
        tot = 0
        for k, v in d.items():
            tot += k + v
        return tot

    with hir_session():
        d_int = {1: 10, 2: 20, 3: 30}
        d_str = {'a': 1, 'b': 2}
        sa = {1, 2, 3, 4}
        sb = {3, 4, 5, 6}
        sc = {7, 8}

        drive(pop_ops, [(d_int, 99, 100), (d_str, 'x', 'y')])
        drive(set_ops, [(sa, sb), (sa, sc)])
        drive(iter_keys, [(d_int,), ({},)])
        drive(iter_vals, [(d_int,), ({},)])
        drive(iter_items, [(d_int,), ({},)])

        assert 'VirtualDictIter' in graph_of(iter_keys)
        assert 'VirtualDictIter' in graph_of(iter_vals)
        assert 'VirtualDictIter' in graph_of(iter_items)

        stop = threading.Event()
        ready = threading.Event()

        def bg() -> None:
            ready.set()
            stop.wait()

        bg_t = threading.Thread(target=bg)
        bg_t.start()
        ready.wait()
        try:
            fns = (pop_ops, set_ops, iter_keys, iter_vals, iter_items)
            before = {fn.__name__: _rt.get_code_state(fn.__code__)['deopts'] for fn in fns}
            for _ in range(80):
                assert pop_ops(d_int, 99, 100) == 9
                assert pop_ops(d_str, 'x', 'y') == 9
                assert set_ops(sa, sb) == 6 + 2 + 2 + 4 + 4 + 0
                assert set_ops(sa, sc) == 6 + 0 + 4 + 6 + 4 + 1
                assert iter_keys(d_int) == {2, 3}
                assert iter_vals(d_int) == 60
                assert iter_items(d_int) == 66
            for fn in fns:
                delta = _rt.get_code_state(fn.__code__)['deopts'] - before[fn.__name__]
                assert delta == 0, f'{fn.__name__} deopted {delta}x under active background thread!'
        finally:
            stop.set()
            bg_t.join()


def test_cross_thread_load_field_newref_with_lock_zero_deopt() -> None:
    """
    Objects allocated on another thread start with `ob_tid != cur_tid` and `ob_ref_shared == 0`; reading their
    attributes via `LoadField` must take `_Py_NewRefWithLock` cleanly with ZERO deopts and exact refcounts.
    """

    from ... import _rt

    class _Box:
        __slots__ = ('val', 'tag')

        def __init__(self, val, tag) -> None:
            self.val = val
            self.tag = tag

    def read_vals(boxes):
        tot = 0
        for b in boxes:
            v = b.val
            t = b.tag
            tot += len(v) + len(t)
        return tot

    # Allocate boxes on a worker thread so their `ob_tid` belongs to the worker while their fields start with
    # `ob_ref_shared == 0`. Keep the worker alive during the loop so `ob_tid` stays live.
    created: list[_Box] = []
    ready = threading.Event()
    stop = threading.Event()

    def creator() -> None:
        for i in range(64):
            created.append(_Box([i, i + 1], (i, i + 2, i + 3)))
        ready.set()
        stop.wait()

    th = threading.Thread(target=creator)
    th.start()
    ready.wait()
    try:
        local_boxes = [_Box([1, 2], (3, 4, 5)) for _ in range(8)]
        with hir_session():
            drive(read_vals, [(local_boxes,)])
            before = _rt.get_code_state(read_vals.__code__)['deopts']
            for _ in range(50):
                assert read_vals(created) == 64 * 5
            after = _rt.get_code_state(read_vals.__code__)['deopts']
            assert after - before == 0, f'cross-thread LoadField deopted {after - before}x'
    finally:
        stop.set()
        th.join()


def test_tuple_compare_bool_and_contains_set_int_enum_zero_deopt() -> None:
    """
    `TupleCompare` must handle `bool` elements alongside `int` without deopting, and `ContainsSetInt` must handle
    `IntEnum` / `IntFlag` members (plain `int` subclasses with `long_richcompare`) without deopting.
    """

    from ... import _rt

    class _Op(enum.IntEnum):
        ADD = 1
        SUB = 2
        MUL = 3
        CALL = 4

    sink_ops = frozenset((_Op.ADD, _Op.SUB, _Op.MUL))

    def cmp_tuples(a, b):
        return (a < b, a <= b, a > b, a >= b, a == b)

    def check_ops(ops):
        n = 0
        for raw in ops:
            op = raw + 0
            if op in sink_ops:
                n += 1
        return n

    pairs = [
        ((False, -1), (True, -1)),
        ((True, 0), (False, 5)),
        ((False, 1), (0, 2)),
        ((True, 0), (1, 0)),
        ((True, 3), (True, 2)),
    ]
    # Plain `int` lookup into a `frozenset` of `IntEnum` members (`op in _SINK_OPS` pattern): emits `ContainsSetInt`
    # and exercises `int_obj_eq_i64` against `TPFLAGS_LONG_SUBCLASS` entries with zero deopts!
    ops_seq = [1, 4, 2, 3, 4, 1, 99]

    with hir_session():
        drive(cmp_tuples, pairs)
        drive(check_ops, [(ops_seq,)])
        assert 'ContainsSetInt' in graph_of(check_ops)
        b_cmp = _rt.get_code_state(cmp_tuples.__code__)['deopts']
        b_ops = _rt.get_code_state(check_ops.__code__)['deopts']
        for _ in range(60):
            for a, b in pairs:
                assert cmp_tuples(a, b) == (a < b, a <= b, a > b, a >= b, a == b)
            assert check_ops(ops_seq) == 4
        assert _rt.get_code_state(cmp_tuples.__code__)['deopts'] - b_cmp == 0
        assert _rt.get_code_state(check_ops.__code__)['deopts'] - b_ops == 0

    check(cmp_tuples, pairs)
    check(check_ops, [(ops_seq,)])


def test_tuple_item_backed_locals_and_spliced_inline_comp_after_if_join() -> None:
    """
    1. `TupleItem` / `LoadTupleItem` in `backed_locals` must still keep refs alive when the tuple local is
       reassigned before the unpacked element is used.
    2. Inlining a callee whose `if` join precedes an inline comprehension (`LOAD_FAST_AND_CLEAR`) must not
       treat the statically-unbound comprehension local as `maybe_unbound`.
    """

    def unpack_then_overwrite(pair):
        a, b = pair
        pair = (object(), object())
        return (a, b, pair[0] is not a)

    def callee_with_if_and_comp(flag, xs, ys):
        acc = 0
        if flag:
            acc = 1
        else:
            acc = 2
        res = {e for e in xs if e not in ys}
        return acc + len(res)

    def caller_splices_comp(flag, xs, ys):
        return callee_with_if_and_comp(flag, xs, ys) + callee_with_if_and_comp(not flag, ys, xs)

    check(unpack_then_overwrite, [(([1, 2], [3, 4]),), (([5], [6, 7]),)])
    check(
        caller_splices_comp,
        [
            (True, [1, 2, 3, 4], {2, 4}),
            (False, [5, 6], {6, 7, 8}),
        ],
    )


def test_freethreaded_call_ex_list_materialized_attr_namedtuple_and_local_monitors() -> None:
    """
    Regression coverage for free-threaded Section-2 audit fixes:
    1. `rt_call_ex` / `rt_call_function_ex` must snapshot `list` `callargs` under `Py_BEGIN_CRITICAL_SECTION`
       so concurrent resize/clear from another thread never races or use-after-frees `ob_item`.
    2. `ll_store_attr_values_named` / `ll_store_attr_values_keep_named` must handle materialized managed dicts
       (`valid == 0`) from non-owner threads with zero deopts.
    3. `ll_new_tuple_record` (uniform QSBR version cache) and `max(dict, key=...)` work cleanly across threads.
    4. `ll_code_local_monitors_active` (`mutex_trylock` on `code->ob_mutex`) safely synchronizes with concurrent
       `sys.monitoring.set_local_events` toggling across direct entries, `GuardFunction`, and frameless loops.
    """

    from ... import _rt

    def sum3(*args):
        return sum(args)

    class Adder:
        def __call__(self, *args):
            return sum(args)

    adder = Adder()

    def call_list_ex(fn, xs):
        return fn(*xs)

    class Box:
        def __init__(self, x):
            self.x = x

    def set_box_x(obj, v):
        obj.x = v
        return obj.x

    class Pt(ta.NamedTuple):
        x: int
        y: int

    def make_pt(a, b):
        return Pt(a, b)

    def max_dict(d):
        return max(d, key=d.get)

    def fl_loop(n):
        s = 0
        for i in range(n):
            s += i
        return s

    def call_fl(n):
        return fl_loop(n)

    def gen_seq(n):
        for i in range(n):
            yield i + 1

    def sum_gen(n):
        s = 0
        for x in gen_seq(n):
            s += x
        return s

    with hir_session():
        # Warm all targets on the main thread first.
        drive(sum3, [(1, 2, 3), (4, 5)])
        drive(call_list_ex, [(sum3, [1, 2, 3]), (adder, [1, 2, 3])])
        b_warm = Box(1)
        b_warm.__dict__['extra'] = 0  # materialize combined managed dict (`valid == 0`)
        del b_warm.x
        b_warm.x = 1
        drive(set_box_x, [(b_warm, 2), (b_warm, 3)])
        drive(make_pt, [(1, 2), (3, 4)])
        d_shared = {'a': 1, 'b': 5, 'c': 3}
        drive(max_dict, [(d_shared,)])
        drive(fl_loop, [(50,)])
        drive(call_fl, [(50,)])
        drive(sum_gen, [(20,)])

        # 1. Concurrent `call_ex` / `call_function_ex` against a concurrently mutated shared list.
        shared_list: list[int] = [1, 2, 3]
        stop = threading.Event()
        errors: list[BaseException] = []

        def mutator() -> None:
            try:
                i = 0
                while not stop.is_set():
                    i += 1
                    shared_list.clear()
                    shared_list.extend(range(i % 7))
                    if (i & 3) == 0:
                        shared_list.extend([10, 20, 30, 40, 50, 60, 70, 80, 90])
            except BaseException as exc:  # noqa: BLE001
                errors.append(exc)

        t_mut = threading.Thread(target=mutator)
        t_mut.start()
        try:
            for _ in range(400):
                res1 = call_list_ex(sum3, shared_list)
                res2 = call_list_ex(adder, shared_list)
                assert isinstance(res1, int) and isinstance(res2, int)
        finally:
            stop.set()
            t_mut.join()
        assert not errors, errors

        # 2. Non-owner thread writes to materialized managed-dict instances owned by main thread (zero deopts).
        owned_boxes = []
        for _ in range(4):
            bx = Box(0)
            bx.__dict__['extra'] = 1
            del bx.x
            bx.x = 0
            owned_boxes.append(bx)

        # Warm the materialized-dict path once so deopt count settles.
        set_box_x(owned_boxes[0], 1)
        deopts_before = _rt.get_code_state(set_box_x.__code__)['deopts']

        barrier = threading.Barrier(4)

        def attr_and_record_worker(wid: int) -> None:
            try:
                bx = owned_boxes[wid]
                barrier.wait(timeout=10.0)
                for j in range(100):
                    assert set_box_x(bx, wid * 1000 + j) == wid * 1000 + j
                    pt = make_pt(wid, j)
                    assert pt == (wid, j)
                    assert max_dict(d_shared) == 'b'
            except BaseException as exc:  # noqa: BLE001
                errors.append(exc)

        workers = [threading.Thread(target=attr_and_record_worker, args=(w,)) for w in range(4)]
        for w in workers:
            w.start()
        for w in workers:
            w.join()
        assert not errors, errors
        assert _rt.get_code_state(set_box_x.__code__)['deopts'] == deopts_before

        # 3. Concurrent `sys.monitoring.set_local_events` toggling across direct entries, frameless, & generators.
        tool_id = 3
        mon_stop = threading.Event()
        mon_ready = threading.Event()
        sys.monitoring.use_tool_id(tool_id, 'paal_test_local_mon')
        try:
            sys.monitoring.register_callback(tool_id, sys.monitoring.events.PY_START, lambda code, off: None)

            def mon_toggler() -> None:
                try:
                    mon_ready.set()
                    codes = (fl_loop.__code__, call_fl.__code__, gen_seq.__code__)
                    k = 0
                    while not mon_stop.is_set():
                        ev = sys.monitoring.events.PY_START if (k & 1) == 0 else 0
                        for co in codes:
                            sys.monitoring.set_local_events(tool_id, co, ev)
                        k += 1
                except BaseException as exc:  # noqa: BLE001
                    errors.append(exc)

            def mon_runner() -> None:
                try:
                    mon_ready.wait(timeout=10.0)
                    for _ in range(120):
                        assert call_fl(50) == 1225
                        assert fl_loop(50) == 1225
                        assert sum_gen(20) == 210
                except BaseException as exc:  # noqa: BLE001
                    errors.append(exc)

            t_tog = threading.Thread(target=mon_toggler)
            t_runs = [threading.Thread(target=mon_runner) for _ in range(3)]
            t_tog.start()
            for tr in t_runs:
                tr.start()
            for tr in t_runs:
                tr.join()
            mon_stop.set()
            t_tog.join()
        finally:
            for co in (fl_loop.__code__, call_fl.__code__, gen_seq.__code__):
                sys.monitoring.set_local_events(tool_id, co, 0)
            sys.monitoring.free_tool_id(tool_id)
        assert not errors, errors
