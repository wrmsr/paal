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
import textwrap
import threading
import types
import typing as ta
import weakref

import pytest

from ...testing import wait_jit_idle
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


def test_s6_lockfree_local_monitors_hookless_and_version_churn() -> None:
    """
    S6 regression: lock-free `local_monitors_active` via `_co_instrumentation_version == thread_ver` must:
    1. Run lock-free in hookless mode across direct entries, frameless entries, `GuardFunction` spliced calls,
       frameless loops, and generator resumes (where `_co_monitoring != NULL` on every code object).
    2. Deliver local monitoring callbacks promptly when `set_local_events` is enabled on a compiled code object.
    3. Stay race-free (TSan clean) under concurrent `set_local_events`, `set_events`, and `restart_events`
       version churn (exercising both `civ == thread_ver` fast path and `civ != thread_ver` fallback).
    """

    def leaf_add(a, b):
        return a + b

    def spliced_caller(n):
        s = 0
        for i in range(n):
            s = leaf_add(s, i)
        return s

    def gen_vals(n):
        for i in range(n):
            yield i * 2

    def consume_gen(n):
        tot = 0
        for x in gen_vals(n):
            tot += x
        return tot

    with hir_session(hookless=True):
        drive(leaf_add, [(1, 2), (3, 4)])
        drive(spliced_caller, [(20,), (30,)])
        drive(consume_gen, [(15,), (25,)])

        # Verify local monitoring callback fires even on already-compiled hookless functions.
        tool_id = 4
        seen_codes: list[object] = []
        sys.monitoring.use_tool_id(tool_id, 'paal_s6_test')
        try:
            sys.monitoring.register_callback(
                tool_id,
                sys.monitoring.events.PY_START,
                lambda code, off: seen_codes.append(code),
            )
            sys.monitoring.set_local_events(tool_id, leaf_add.__code__, sys.monitoring.events.PY_START)
            assert leaf_add(10, 20) == 30
            assert spliced_caller(10) == 45
            assert leaf_add.__code__ in seen_codes

            # Clear local events and hammer concurrently with version churn (`set_local_events` + `set_events` +
            # `restart_events`) to exercise both lock-free `civ == thread_ver` and cold `civ != thread_ver` paths.
            sys.monitoring.set_local_events(tool_id, leaf_add.__code__, 0)
            errors: list[BaseException] = []
            stop = threading.Event()
            ready = threading.Event()

            def churner() -> None:
                try:
                    ready.set()
                    codes = (leaf_add.__code__, spliced_caller.__code__, gen_vals.__code__, consume_gen.__code__)
                    k = 0
                    while not stop.is_set():
                        ev = sys.monitoring.events.PY_START if (k & 1) == 0 else 0
                        sys.monitoring.set_local_events(tool_id, codes[k % len(codes)], ev)
                        if (k & 7) == 0:
                            sys.monitoring.set_events(tool_id, sys.monitoring.events.PY_THROW)
                            sys.monitoring.set_events(tool_id, 0)
                        if (k & 15) == 0:
                            sys.monitoring.restart_events()
                        k += 1
                except BaseException as exc:  # noqa: BLE001
                    errors.append(exc)

            def runner() -> None:
                try:
                    ready.wait(timeout=10.0)
                    for _ in range(80):
                        assert leaf_add(7, 8) == 15
                        assert spliced_caller(30) == 435
                        assert consume_gen(20) == 380
                except BaseException as exc:  # noqa: BLE001
                    errors.append(exc)

            t_ch = threading.Thread(target=churner)
            t_ws = [threading.Thread(target=runner) for _ in range(4)]
            t_ch.start()
            for tw in t_ws:
                tw.start()
            for tw in t_ws:
                tw.join()
            stop.set()
            t_ch.join()
            assert not errors, errors
        finally:
            sys.monitoring.set_events(tool_id, 0)
            for co in (leaf_add.__code__, spliced_caller.__code__, gen_vals.__code__, consume_gen.__code__):
                sys.monitoring.set_local_events(tool_id, co, 0)
            sys.monitoring.free_tool_id(tool_id)


def test_m1_qsbr_unpack_and_locked_list_hoisting() -> None:
    """
    M1 regression: QSBR lock-free `UnpackList` (`ll_unpack_list` + inline), loop-hoisted `ArrayBuf('list')`
    + `ArrayUnlock`, and intra-block `StoreListInt` lock batching:
    1. Exact parity on aliased unpack (`n=0..5`), wrong-length `ValueError`, negative indices, OOB `IndexError`,
       empty-list fallback, and self-aliasing (`a is b`) with zero deadlocks or refcount leaks.
    2. Overwriting an element whose `__del__` mutates the same list unlocks `ob_mutex` before running `__del__`.
    3. Multi-threaded stress under concurrent `UnpackList`, loop-hoisted `StoreListInt`, block-batched
       `StoreListInt`, and `append`/`pop` resizes (TSan clean).
    """

    def unpack3(xs):
        a, b, c = xs
        return a + b + c

    def unpack5(xs):
        a, b, c, d, e = xs
        return a + b + c + d + e

    def unpack0(xs):
        () = xs
        return 1

    def loop_copy_and_scale(dst, src, n):
        s = 0
        for i in range(n):
            v = src[i]
            dst[i] = v + 1
            s += v
        return s

    def loop_neg_idx(xs, idxs):
        tot = 0
        for k in idxs:
            v = xs[k]
            xs[k] = v + 1
            tot += v
        return tot

    def block_vec3_update(v, dx, dy, dz):
        v[0] = v[0] + dx
        v[1] = v[1] + dy
        v[2] = v[2] + dz
        return v[0] + v[1] + v[2]

    def loop_overwrite_any(xs, val, n):
        for i in range(n):
            xs[i] = val
        return len(xs)

    with hir_session():
        # 1. Aliased unpacks (`ob_ref_local >= 2`) + wrong-length ValueError + n=0..5.
        shared3 = [10, 20, 30]
        holder = [shared3, shared3]
        drive(unpack3, [(shared3,), (holder[0],)])
        assert unpack3(shared3) == 60
        with pytest.raises(ValueError, match='unpack'):
            unpack3([1, 2])
        with pytest.raises(ValueError, match='unpack'):
            unpack3([1, 2, 3, 4])

        shared5 = [1, 2, 3, 4, 5]
        drive(unpack5, [(shared5,), ([2, 3, 4, 5, 6],)])
        assert unpack5(shared5) == 15

        empty: list[object] = []
        drive(unpack0, [(empty,), ([],)])
        assert unpack0(empty) == 1
        with pytest.raises(ValueError, match='unpack'):
            unpack0([1])

        # 2. Loop-hoisted `ArrayBuf('list')` + self-aliasing (`dst is src`) + OOB IndexError + empty list.
        src = [1, 2, 3, 4, 5, 6]
        dst = [0] * 6
        drive(loop_copy_and_scale, [(dst, src, 6), (src, src, 6)])
        g_loop = graph_of(loop_copy_and_scale)
        assert "ArrayBuf 'list'" in g_loop and 'ArrayUnlock' in g_loop, g_loop

        alias = [1, 2, 3, 4]
        assert loop_copy_and_scale(alias, alias, 4) == 10
        assert alias == [2, 3, 4, 5]
        assert loop_copy_and_scale([], [], 0) == 0
        with pytest.raises(IndexError):
            loop_copy_and_scale([0, 0], [1, 2, 3], 3)

        # Negative indices + OOB.
        neg_xs = [10, 20, 30]
        drive(loop_neg_idx, [(neg_xs, [-1, -2, -3]), (neg_xs, [0, -1])])
        neg_check = [1, 2, 3]
        assert loop_neg_idx(neg_check, [-1, -2, 0]) == 6
        assert neg_check == [2, 3, 4]
        with pytest.raises(IndexError):
            loop_neg_idx([1, 2], [-3])

        # 3. Intra-block `StoreListInt` lock batching (`v[0]`, `v[1]`, `v[2]`) + OOB + `__del__` re-entrancy!
        v3 = [1.0, 2.0, 3.0]
        drive(block_vec3_update, [(v3, 0.5, 1.5, 2.5), ([0.0, 0.0, 0.0], 1.0, 2.0, 3.0)])
        g_blk = graph_of(block_vec3_update)
        assert "ArrayBuf 'list'" in g_blk and 'ArrayUnlock' in g_blk, g_blk
        v_short = [1.0, 2.0]
        with pytest.raises(IndexError):
            block_vec3_update(v_short, 1.0, 2.0, 3.0)
        assert v_short == [2.0, 4.0]

        # Finalizer re-entrancy: `__del__` mutating the same list MUST NOT deadlock!
        fin_hits: list[int] = []

        class ReentrantFin:
            def __init__(self, target: list[object], tag: int) -> None:
                self._target = target
                self._tag = tag

            def __del__(self) -> None:
                # Touches the exact same list's `ob_mutex` while overwriting it!
                self._target.append(self._tag)
                fin_hits.append(self._tag)

        drive(loop_overwrite_any, [([1, 2, 3], 0, 3), ([4, 5, 6], 1, 3)])
        fin_list: list[object] = [None, None, None]
        fin_list[0] = ReentrantFin(fin_list, 101)
        fin_list[1] = ReentrantFin(fin_list, 102)
        fin_list[2] = ReentrantFin(fin_list, 103)
        loop_overwrite_any(fin_list, 0, 3)
        assert sorted(fin_hits) == [101, 102, 103]

        # Same re-entrancy test for intra-block batched `StoreListInt`!
        fin_hits2: list[int] = []

        class ReentrantNum:
            def __init__(self, target: list[object], val: float) -> None:
                self._target = target
                self._val = val

            def __add__(self, other: float) -> float:
                return self._val + other

            def __del__(self) -> None:
                self._target.append(self._val)
                fin_hits2.append(1)

        blk_fin: list[object] = [0.0, 0.0, 0.0]
        blk_fin[0] = ReentrantNum(blk_fin, 1.0)
        block_vec3_update(blk_fin, 1.0, 2.0, 3.0)
        assert fin_hits2 == [1]

        # 4. Concurrent multi-threaded stress (QSBR unpack + loop-hoisted + block-batched + resize/mutate).
        errors: list[BaseException] = []
        stop = threading.Event()
        mt_vec = [1.0, 2.0, 3.0]
        mt_arr_a = [1, 2, 3, 4, 5, 6, 7, 8]
        mt_arr_b = [10, 20, 30, 40, 50, 60, 70, 80]
        mt_resizing: list[int] = [1, 2, 3]

        def worker_vec() -> None:
            try:
                for _ in range(300):
                    block_vec3_update(mt_vec, 0.25, 0.5, 0.75)
                    unpack3(mt_vec)
            except BaseException as exc:  # noqa: BLE001
                errors.append(exc)

        def worker_loop() -> None:
            try:
                for _ in range(300):
                    loop_copy_and_scale(mt_arr_a, mt_arr_b, 8)
                    loop_copy_and_scale(mt_arr_b, mt_arr_a, 8)
            except BaseException as exc:  # noqa: BLE001
                errors.append(exc)

        def worker_resizer() -> None:
            try:
                while not stop.is_set():
                    mt_resizing.append(4)
                    mt_resizing.pop()
                    mt_resizing[:] = [7, 8, 9]
            except BaseException as exc:  # noqa: BLE001
                errors.append(exc)

        def worker_unpacker() -> None:
            try:
                for _ in range(300):
                    try:
                        unpack3(mt_resizing)
                    except ValueError:
                        pass
            except BaseException as exc:  # noqa: BLE001
                errors.append(exc)

        t_res = threading.Thread(target=worker_resizer)
        t_ws = [
            threading.Thread(target=worker_vec),
            threading.Thread(target=worker_vec),
            threading.Thread(target=worker_loop),
            threading.Thread(target=worker_loop),
            threading.Thread(target=worker_unpacker),
        ]
        t_res.start()
        for tw in t_ws:
            tw.start()
        for tw in t_ws:
            tw.join()
        stop.set()
        t_res.join()
        assert not errors, errors


def test_m2_native_generators_and_coroutines() -> None:
    """
    M2: native `coro.send`/`gen.send`, `next(it[, default])`, hoisted generator draining for
    `str.join`/`bytes.join`/`list`/`tuple`/`any`/`all`, Tier-1->Tier-2 `gen_resume` in hookless mode,
    and coroutine `fl_wait_states` retiering.
    """

    for hookless in (False, True):
        mod = types.ModuleType(f'_m2_gen_coro_{"hl" if hookless else "dir"}')
        exec(
            textwrap.dedent("""\
                async def leaf(x):
                    return x + 1

                async def mid(x):
                    return await leaf(x) * 2

                async def top(x):
                    return await mid(x) + await mid(x + 1)

                async def ret_tuple(x):
                    return (x, x + 1)

                async def ret_none():
                    return None

                def run_coro(c):
                    try:
                        c.send(None)
                    except StopIteration as e:
                        return e.value
                    return 'yielded'

                def send_val(g, v):
                    return g.send(v)

                def echo_gen():
                    v = yield 10
                    v2 = yield v + 1
                    return (v, v2)

                def sub_gen(n):
                    for i in range(n):
                        yield i

                def yf_gen(n):
                    yield from sub_gen(n)
                    yield from sub_gen(n)

                def str_gen(items):
                    for x in items:
                        yield x

                def yf_str_gen(a, b):
                    yield from str_gen(a)
                    yield from str_gen(b)

                def bad_gen(items):
                    for x in items:
                        yield x
                    raise RuntimeError('mid-drain boom')

                def join_s(sep, g):
                    return sep.join(g)

                def join_b(sep, g):
                    return sep.join(g)

                def drain_list(g):
                    return list(g)

                def drain_tuple(g):
                    return tuple(g)

                def check_any(g):
                    return any(g)

                def check_all(g):
                    return all(g)

                def step_next1(it):
                    return next(it)

                def step_next2(it, default):
                    return next(it, default)
            """),
            mod.__dict__,
        )

        # Capture exact CPython reference outputs before installing PAAL.
        want_top = [mod.run_coro(mod.top(i)) for i in range(10)]
        want_tup = mod.run_coro(mod.ret_tuple(7))
        want_none = mod.run_coro(mod.ret_none())

        with hir_session(threshold=5, direct_entries=True, hookless=hookless):
            def inc_one(v: int) -> int:
                return v + 1

            for _ in range(4):
                for _ in range(10):
                    for i in range(10):
                        assert mod.run_coro(mod.top(i)) == want_top[i]
                    assert mod.run_coro(mod.ret_tuple(7)) == want_tup == (7, 8)
                    assert mod.run_coro(mod.ret_none()) is want_none is None

                    eg = mod.echo_gen()
                    assert mod.send_val(eg, None) == 10
                    assert mod.send_val(eg, 20) == 21
                    with pytest.raises(StopIteration) as si:
                        mod.send_val(eg, 99)
                    assert si.value.value == (20, 99)

                    assert mod.join_s(',', mod.str_gen([])) == ''
                    assert mod.join_s(',', mod.str_gen(['only'])) == 'only'
                    assert mod.join_s(',', mod.str_gen([f's{i}' for i in range(16)])) == ','.join(
                        f's{i}' for i in range(16)
                    )
                    a_xs = [f'a{i}' for i in range(25)]
                    b_xs = [f'b{i}' for i in range(25)]
                    assert mod.join_s(':', mod.yf_str_gen(a_xs, b_xs)) == ':'.join([*a_xs, *b_xs])
                    assert mod.join_s('-', mod.str_gen(['caf\u00e9', 'na\u00efve'])) == 'caf\u00e9-na\u00efve'
                    assert mod.join_s('\u2603', mod.str_gen(['a', 'b'])) == 'a\u2603b'

                    assert mod.join_b(b',', mod.str_gen([])) == b''
                    assert mod.join_b(b',', mod.str_gen([b'one'])) == b'one'
                    assert mod.join_b(b'-', mod.str_gen([b'ab'] * 12)) == b'-'.join([b'ab'] * 12)
                    assert mod.join_b(b':', mod.str_gen([b'xy'] * 40)) == b':'.join([b'xy'] * 40)
                    assert mod.join_b(b'.', mod.str_gen([bytearray(b'a'), memoryview(b'b')])) == b'a.b'

                    assert mod.drain_list(mod.yf_gen(5)) == [0, 1, 2, 3, 4, 0, 1, 2, 3, 4]
                    assert mod.drain_tuple(mod.sub_gen(0)) == ()
                    assert mod.drain_tuple(mod.sub_gen(8)) == tuple(range(8))
                    assert mod.drain_tuple(mod.yf_gen(12)) == (*range(12), *range(12))
                    assert mod.check_any(mod.yf_gen(4)) is True
                    assert mod.check_any(mod.str_gen([0, '', False])) is False
                    assert mod.check_all(mod.str_gen([1, 'x', True])) is True
                    assert mod.check_all(mod.yf_gen(3)) is False

                    g1 = mod.yf_gen(2)
                    assert [mod.step_next1(g1) for _ in range(4)] == [0, 1, 0, 1]
                    with pytest.raises(StopIteration):
                        mod.step_next1(g1)

                    g2 = mod.yf_gen(2)
                    assert [mod.step_next2(g2, -1) for _ in range(5)] == [0, 1, 0, 1, -1]
                    assert mod.step_next2(iter([10]), -1) == 10
                    assert mod.step_next2(iter(()), -1) == -1
                    assert mod.step_next2(iter(range(1)), -1) == 0
                    assert mod.step_next2(map(inc_one, [3]), -1) == 4
                    assert mod.step_next2(filter(None, [0, 5]), -1) == 5
                wait_jit_idle(timeout=30.0)

            # Error & edge-case semantics after steady-state Tier-2 compilation.
            c_bad = mod.top(1)
            try:
                with pytest.raises(TypeError, match='non-None'):
                    mod.send_val(c_bad, 123)
            finally:
                c_bad.close()

            c_done = mod.top(2)
            assert mod.run_coro(c_done) == want_top[2]
            with pytest.raises(RuntimeError, match='already awaited'):
                mod.send_val(c_done, None)

            with pytest.raises(TypeError, match='sequence item 1'):
                mod.join_s(',', mod.str_gen(['ok', 42]))
            with pytest.raises(TypeError, match='sequence item 0'):
                mod.join_s(',', mod.str_gen([42]))
            with pytest.raises(TypeError, match='sequence item 1'):
                mod.join_b(b',', mod.str_gen([b'ok', 'nope']))
            with pytest.raises(RuntimeError, match='mid-drain boom'):
                mod.join_s(',', mod.bad_gen(['a', 123]))
            with pytest.raises(RuntimeError, match='mid-drain boom'):
                mod.join_b(b',', mod.bad_gen([b'a', 'bad']))
            with pytest.raises(RuntimeError, match='mid-drain boom'):
                mod.drain_list(mod.bad_gen([1, 2]))
            with pytest.raises(RuntimeError, match='mid-drain boom'):
                mod.drain_tuple(mod.bad_gen([1, 2]))

            def raise_si(_x: object) -> object:
                raise StopIteration(99)

            with pytest.raises(StopIteration) as si_map:
                mod.step_next1(map(raise_si, [1]))
            assert si_map.value.value == 99
            assert mod.step_next2(map(raise_si, [1]), 'fallback') == 'fallback'

            with pytest.raises(TypeError, match='not an iterator'):
                mod.step_next1([1, 2])
            with pytest.raises(TypeError, match='not an iterator'):
                mod.step_next2([1, 2], 'd')

            # Concurrent multi-thread generator/coroutine execution under live JIT.
            errors: list[BaseException] = []

            def worker(tid_i: int) -> None:
                try:
                    for j in range(100):
                        assert mod.run_coro(mod.top(j % 10)) == want_top[j % 10]
                        assert mod.join_s(',', mod.str_gen(['a', 'b', str(tid_i)])) == f'a,b,{tid_i}'
                        assert mod.drain_list(mod.yf_gen(4)) == [0, 1, 2, 3, 0, 1, 2, 3]
                        assert mod.drain_tuple(mod.sub_gen(6)) == (0, 1, 2, 3, 4, 5)
                        g_mt = mod.sub_gen(3)
                        assert mod.step_next2(g_mt, -1) == 0
                        assert mod.step_next1(g_mt) == 1
                except BaseException as exc:  # noqa: BLE001
                    errors.append(exc)

            threads = [threading.Thread(target=worker, args=(i,)) for i in range(4)]
            for t in threads:
                t.start()
            for t in threads:
                t.join()
            assert not errors, errors


def test_m4_zero_overhead_caught_exceptions() -> None:
    """
    Verify M4 zero-overhead caught control-flow exceptions across hooked direct and hookless modes:
    - `IndexError` landings on `list` (owned + concurrently mutated shared list), `tuple`, `str`, `bytes`, `bytearray`
    - `__slots__` `AttributeError` landings
    - Multi-exception tuples `except (KeyError, IndexError):`, container builds (`[]`/`()`/`{}`), `is`, and `n += m`
    - `StopIteration` unseen landings (`next(gen)`, `next(iter)`, `contextlib.@contextmanager`)
    - `StopIteration as e:` value-extracting landings (`total += e.value`, `return e.value`), non-int / big-int
      fallbacks, pre-bound `e` finalizer rejection, mid-call `StopIteration` global mutation, dynamic
      `sys.monitoring`, custom `StopIteration` subclass, nested `except` (`PopExcept` fast path 2), and custom
      exception `__del__` mutating `f_locals`.
    """

    src = """
import contextlib
import sys

class Slotted:
    __slots__ = ('a', 'b')
    def __init__(self, set_a=True):
        if set_a:
            self.a = 42

def get_slot(obj):
    try:
        return obj.a
    except AttributeError:
        return -1

def list_idx(xs, i):
    try:
        return xs[i]
    except IndexError:
        return -1

def tuple_idx(xs, i):
    try:
        return xs[i]
    except IndexError:
        return -1

def str_idx(s, i):
    try:
        return s[i]
    except IndexError:
        return ''

def bytes_idx(b, i):
    try:
        return b[i]
    except IndexError:
        return -1

def bytearray_idx(ba, i):
    try:
        return ba[i]
    except IndexError:
        return -1

def multi_exc_dict(d, k):
    try:
        return d[k]
    except (KeyError, IndexError):
        return []

def multi_exc_list(xs, i):
    try:
        return xs[i]
    except (AttributeError, KeyError, IndexError):
        return ()

def multi_exc_dict_empty_map(d, k):
    try:
        return d[k]
    except KeyError:
        return {}

def add_local_on_miss(d, keys, step):
    n = 0
    for k in keys:
        try:
            n += d[k]
        except KeyError:
            n += step
    return n

def next_gen_unseen(g):
    try:
        return next(g)
    except StopIteration:
        return False

def make_gen(n):
    for i in range(n):
        yield i

@contextlib.contextmanager
def cm_noop(x):
    yield x + 1

def run_cm(n):
    s = 0
    for i in range(n):
        with cm_noop(i) as v:
            s += v
    return s

async def leaf(x):
    return x + 1

async def mid(x):
    return await leaf(x) * 2

async def top(x):
    return await mid(x) + await mid(x + 1)

def coro_sum(xs):
    total = 0
    for x in xs:
        c = top(x)
        try:
            c.send(None)
        except StopIteration as e:
            total += e.value
    return total

def coro_ret_val(c):
    try:
        c.send(None)
    except StopIteration as e:
        return e.value
    return -999

async def ret_any(val):
    return val

def nested_except_stop(xs):
    out = []
    try:
        raise ValueError('outer')
    except ValueError as outer:
        tot = coro_sum(xs)
        out.append((tot, str(sys.exception()), str(outer)))
    return out[0]

def nested_except_key(d, keys):
    try:
        raise ValueError('outer_k')
    except ValueError:
        n = 0
        for k in keys:
            try:
                n += d[k]
            except KeyError:
                n -= 1
        return (n, str(sys.exception()))

def prebound_e_finalizer(fin_cls, log, c):
    e = fin_cls(log)
    try:
        c.send(None)
    except StopIteration as e:
        return e.value
    return -1

def mutate_stop_global_gen(ns, alt_exc):
    ns['StopIteration'] = alt_exc
    return 77
    yield

def run_mutating_stop(ns, alt_exc):
    g = mutate_stop_global_gen(ns, alt_exc)
    try:
        g.send(None)
    except StopIteration as e:
        return e.value
    return -1

class CustomStopSender:
    def __init__(self, sub_cls):
        self.sub_cls = sub_cls
    def send(self, _arg):
        raise self.sub_cls()
    def __iter__(self):
        return self
    def __next__(self):
        raise self.sub_cls()

def run_custom_stop(sub_cls):
    g = CustomStopSender(sub_cls)
    try:
        g.send(None)
    except StopIteration as e:
        return e.value
    return -1

def run_custom_stop_next(sub_cls):
    g = CustomStopSender(sub_cls)
    try:
        return next(g)
    except StopIteration:
        return False

def monitor_attach_gen(tool_id, events):
    sys.monitoring.register_callback(
        tool_id,
        sys.monitoring.events.STOP_ITERATION,
        lambda code, off, val: events.append(val),
    )
    sys.monitoring.set_events(tool_id, sys.monitoring.events.STOP_ITERATION)
    return 123
    yield

def run_monitor_attach(tool_id, events):
    g = monitor_attach_gen(tool_id, events)
    try:
        g.send(None)
    except StopIteration as e:
        return e.value
    return -1
"""

    class Fin:
        def __init__(self, log: list[str]) -> None:
            self.log = log

        def __del__(self) -> None:
            self.log.append('del')

    class CustomStop(StopIteration):
        @property
        def value(self) -> int:
            return 555

    for hookless in (False, True):
        mod = types.ModuleType(f'test_m4_exc_{int(hookless)}')
        exec(compile(src, f'<test_m4_exc_{int(hookless)}>', 'exec'), mod.__dict__)

        with hir_session(threshold=4, direct_entries=True, hookless=hookless):
            s_ok = mod.Slotted(True)
            s_no = mod.Slotted(False)
            lst = [10, 20, 30]
            tup = (10, 20, 30)
            st = 'abc'
            bs = b'xyz'
            ba = bytearray(b'pqr')
            d = {'a': 10, 'b': 20}
            keys = ['a', 'miss', 'b', 'nope']
            xs_small = list(range(8))
            want_coro = sum((x + 1) * 2 + (x + 2) * 2 for x in xs_small)

            for _ in range(3):
                for _ in range(30):
                    assert mod.get_slot(s_ok) == 42
                    assert mod.get_slot(s_no) == -1
                    assert mod.list_idx(lst, 1) == 20
                    assert mod.list_idx(lst, -1) == 30
                    assert mod.list_idx(lst, 9) == -1
                    assert mod.list_idx(lst, -9) == -1
                    assert mod.tuple_idx(tup, 2) == 30
                    assert mod.tuple_idx(tup, 9) == -1
                    assert mod.str_idx(st, 1) == 'b'
                    assert mod.str_idx(st, 9) == ''
                    assert mod.bytes_idx(bs, 0) == ord('x')
                    assert mod.bytes_idx(bs, 9) == -1
                    assert mod.bytearray_idx(ba, 2) == ord('r')
                    assert mod.bytearray_idx(ba, 9) == -1
                    assert mod.multi_exc_dict(d, 'a') == 10
                    assert mod.multi_exc_dict(d, 'z') == []
                    assert mod.multi_exc_list(lst, 0) == 10
                    assert mod.multi_exc_list(lst, 99) == ()
                    assert mod.multi_exc_dict_empty_map(d, 'z') == {}
                    assert mod.add_local_on_miss(d, keys, 5) == 40
                    g = mod.make_gen(2)
                    assert mod.next_gen_unseen(g) == 0
                    assert mod.next_gen_unseen(g) == 1
                    assert mod.next_gen_unseen(g) is False
                    it_l = iter([7])
                    assert mod.next_gen_unseen(it_l) == 7
                    assert mod.next_gen_unseen(it_l) is False
                    it_t = iter((8,))
                    assert mod.next_gen_unseen(it_t) == 8
                    assert mod.next_gen_unseen(it_t) is False
                    it_r = iter(range(1))
                    assert mod.next_gen_unseen(it_r) == 0
                    assert mod.next_gen_unseen(it_r) is False
                    assert mod.run_cm(6) == sum(i + 1 for i in range(6))
                    assert mod.coro_sum(xs_small) == want_coro
                    assert mod.coro_ret_val(mod.ret_any(123)) == 123
                    assert mod.nested_except_stop(xs_small) == (want_coro, 'outer', 'outer')
                    assert mod.nested_except_key(d, keys) == (28, 'outer_k')
                wait_jit_idle(timeout=30.0)

            # Edge cases after Tier-2 compilation:
            # 1. Non-int and big-int (>s59) return values through `StopIteration as e:` fallback.
            assert mod.coro_ret_val(mod.ret_any('hello')) == 'hello'
            big = 1 << 70
            assert mod.coro_ret_val(mod.ret_any(big)) == big
            assert mod.coro_ret_val(mod.ret_any(None)) is None

            # Verify non-int in `total += e.value` raises TypeError properly.
            orig_top = mod.__dict__['top']
            try:
                async def bad_top(_x: int) -> str:
                    return 'not_an_int'
                mod.__dict__['top'] = bad_top
                with pytest.raises(TypeError):
                    mod.coro_sum([1])
            finally:
                mod.__dict__['top'] = orig_top
            assert mod.coro_sum(xs_small) == want_coro

            # 2. Pre-bound `e` with `__del__` must still finalize (not elided).
            fin_log: list[str] = []
            for _ in range(10):
                assert mod.prebound_e_finalizer(Fin, fin_log, mod.ret_any(7)) == 7
            assert len(fin_log) == 10

            # 3. Custom `StopIteration` subclass with `@property def value` (via non-generator `.send()` / `next()`).
            for _ in range(10):
                assert mod.run_custom_stop(CustomStop) == 555
                assert mod.run_custom_stop_next(CustomStop) is False

            # 4. Generator mutating `StopIteration` global mid-call must hit cold dep check and NOT match.
            for _ in range(10):
                mod.run_mutating_stop(mod.__dict__, StopIteration)
            wait_jit_idle(timeout=15.0)

            class AltStopError(Exception):
                pass
            try:
                with pytest.raises(StopIteration) as si_mut:
                    mod.run_mutating_stop(mod.__dict__, AltStopError)
                assert si_mut.value.value == 77
            finally:
                mod.__dict__.pop('StopIteration', None)

            # 5. Dynamic `sys.monitoring` STOP_ITERATION attachment inside generator.
            tool_id = 3
            mon_events: list[object] = []
            if sys.monitoring.get_tool(tool_id) is None:
                sys.monitoring.use_tool_id(tool_id, 'test_m4_mon')
                try:
                    assert mod.run_monitor_attach(tool_id, mon_events) == 123
                finally:
                    sys.monitoring.set_events(tool_id, 0)
                    sys.monitoring.register_callback(tool_id, sys.monitoring.events.STOP_ITERATION, None)
                    sys.monitoring.free_tool_id(tool_id)

            # 6. Concurrent shared-list `IndexError` landing + coroutine `StopIteration` + `@contextmanager` (TSan).
            shared_list = [1, 2, 3]
            stop_flag = threading.Event()
            errors: list[BaseException] = []

            def mutator() -> None:
                try:
                    k = 0
                    while not stop_flag.is_set():
                        if k & 1:
                            shared_list.append(k)
                        elif len(shared_list) > 1:
                            shared_list.pop()
                        k += 1
                except BaseException as exc:  # noqa: BLE001
                    errors.append(exc)

            def reader() -> None:
                try:
                    for j in range(200):
                        v = mod.list_idx(shared_list, j % 8)
                        assert isinstance(v, int)
                        assert mod.coro_sum(xs_small) == want_coro
                        assert mod.run_cm(4) == 10
                        assert mod.nested_except_key(d, keys) == (28, 'outer_k')
                except BaseException as exc:  # noqa: BLE001
                    errors.append(exc)

            m_thr = threading.Thread(target=mutator)
            r_thrs = [threading.Thread(target=reader) for _ in range(3)]
            m_thr.start()
            for t in r_thrs:
                t.start()
            for t in r_thrs:
                t.join()
            stop_flag.set()
            m_thr.join()
            assert not errors, errors


def test_m4_pop_except_extended_arg_jump_backward_deopt() -> None:
    """
    Regression for `PopExcept.next_offset`: when `PopExcept` takes its slow path and deopts (`frame->frame_obj != NULL`
    from a raised exception traceback), `next_offset` MUST use `then.resume_offset` (not `then.offset`) so a following
    `EXTENDED_ARG` + `JUMP_BACKWARD` across a large loop body (>512 bytes, like `ast.dump._format`) never jumps into
    the middle of bytecode. Also covers `force_leave` skipping `PopExcept` (post-pop stack).
    """

    import ast  # noqa: PLC0415

    # Generate a function whose `try: getattr(...) except AttributeError: continue` has >600 bytes between
    # `FOR_ITER` and `POP_EXCEPT` so CPython emits `EXTENDED_ARG` before `JUMP_BACKWARD`.
    pad = '\n'.join(f'        if x == {i + 1000}: total += {i}' for i in range(45))
    src = (
        'def big_loop(obj, names):\n'
        '    total = 0\n'
        '    for name in names:\n'
        '        try:\n'
        '            x = getattr(obj, name)\n'
        '        except AttributeError:\n'
        '            total += 1\n'
        '            continue\n'
        f'{pad}\n'
        '        total += x\n'
        '    return total\n'
    )
    ns: dict[str, ta.Any] = {}
    exec(compile(src, '<pop-except-extarg>', 'exec'), ns)  # noqa: S102
    big_loop = ns['big_loop']

    class _Obj:
        a = 10
        c = 30

    obj = _Obj()
    with hir_session(threshold=1):
        drive(big_loop, [(obj, ('a', 'b', 'c')), (obj, ('a', 'missing', 'c'))])
        assert 'PopExcept' in graph_of(big_loop), graph_of(big_loop)
        for _ in range(20):
            assert big_loop(obj, ('a', 'missing1', 'c', 'missing2')) == 42

        # Exercise `ast.dump._format` on incomplete AST nodes (`test_ast.test_dump_incomplete` shape).
        nodes = [
            ast.Raise(lineno=3, col_offset=4),
            ast.Raise(exc=ast.Name(id='e', ctx=ast.Load()), lineno=3, col_offset=4),
            ast.Raise(cause=ast.Name(id='e', ctx=ast.Load())),
        ]
        for _ in range(30):
            assert ast.dump(nodes[0]) == 'Raise()'
            assert ast.dump(nodes[1], include_attributes=True) == "Raise(exc=Name(id='e'), lineno=3, col_offset=4)"
            assert ast.dump(nodes[2], annotate_fields=False) == "Raise(cause=Name('e'))"
        assert wait_jit_idle()
        for _ in range(30):
            assert ast.dump(nodes[0]) == 'Raise()'
            assert ast.dump(nodes[1], include_attributes=True) == "Raise(exc=Name(id='e'), lineno=3, col_offset=4)"
            assert ast.dump(nodes[2], annotate_fields=False) == "Raise(cause=Name('e'))"

    check(big_loop, [(obj, ('a', 'c'))], [(obj, ('a', 'missing', 'c')), (obj, ('x', 'y'))])


def test_mid_deopt_syncs_stale_instrumentation_version() -> None:
    """
    Regression for mid-function `_PyEval_EvalFrameDefault(..., throwflag=0)` resumes (`frame_ensure_thread_bytecode`
    in `eval.cc` and `yield from` parent resumes in `llpy/lib/calls.py`): when `sys.monitoring.set_events` leaves
    stale `INSTRUMENTED_*` opcodes and an outdated `_co_instrumentation_version` on a code object that later enters
    native code and deopts mid-function (bypassing `RESUME`'s `_MAYBE_INSTRUMENT`), PAAL MUST call `_Py_Instrument`
    so CPython's `debug_check_sanity` passes and stale monitoring hooks are never invoked.
    """

    import sys  # noqa: PLC0415

    mon = sys.monitoring
    tool = 4
    while tool >= 0 and mon.get_tool(tool) is not None:
        tool -= 1
    if tool < 0:
        pytest.skip('no free sys.monitoring tool id')

    calls_seen: list[str] = []

    def _on_call(code: ta.Any, offset: int, callable_: ta.Any, arg0: ta.Any) -> None:
        calls_seen.append(code.co_name)

    def _on_ret(code: ta.Any, offset: int, retval: ta.Any) -> None:
        calls_seen.append('ret:' + code.co_name)

    ns: dict[str, ta.Any] = {}
    exec(  # noqa: S102
        textwrap.dedent("""\
            def leaf(x):
                return x + 1

            def mid_deopt(x, flag):
                if flag:
                    # Polymorphic add forces mid-function deopt before CALL/RETURN_VALUE.
                    y = x + '!'
                else:
                    y = x + 1
                return (y, leaf(1))

            def fl_callee(x, flag):
                if flag:
                    return str(x) + '!'
                return x + 2

            def fl_caller(x, flag):
                return fl_callee(x, flag)

            def sub_g(n, toggle):
                for i in range(n):
                    if toggle is not None and i == 1:
                        toggle()
                    yield i
                return n * 10

            def parent_yf(n, toggle):
                res = yield from sub_g(n, toggle)
                return res + leaf(1)
        """),
        ns,
    )
    mid_deopt = ns['mid_deopt']
    fl_caller = ns['fl_caller']
    parent_yf = ns['parent_yf']

    ev_mask = mon.events.CALL | mon.events.PY_RETURN
    mon.use_tool_id(tool, 'paal_mid_deopt_instr_test')
    try:
        mon.register_callback(tool, mon.events.CALL, _on_call)
        mon.register_callback(tool, mon.events.PY_RETURN, _on_ret)

        with hir_session(threshold=1, direct_entries=True):
            drive(mid_deopt, [(1, False), (2, False)])
            drive(fl_caller, [(1, False), (2, False)])
            for _ in range(10):
                g = parent_yf(2, None)
                vals: list[int] = []
                ret_val: ta.Any = None
                try:
                    while True:
                        vals.append(next(g))
                except StopIteration as e:
                    ret_val = e.value
                assert (vals, ret_val) == ([0, 1], 22)
            assert wait_jit_idle()

            # 1. Instrument `mid_deopt` and `fl_caller` with CALL | PY_RETURN, run once so their bytecode holds
            #    INSTRUMENTED_CALL / INSTRUMENTED_RETURN_VALUE, then disable global events WITHOUT re-running them.
            #    Now their `_co_instrumentation_version` is stale while bytecode still has INSTRUMENTED_* opcodes.
            mon.set_events(tool, ev_mask)
            assert mid_deopt(3, False) == (4, 2)
            assert fl_caller(3, False) == 5
            mon.set_events(tool, 0)
            calls_seen.clear()

            # 2. Enter natively (monitors are now off!) and force mid-function deopt (`resume_in_interpreter` and
            #    `hir_finish_pushed`): `_Py_Instrument` must refresh bytecode before `_PyEval_EvalFrameDefault` runs.
            assert mid_deopt('hi', True) == ('hi!', 2)
            assert fl_caller('hi', True) == 'hi!'
            # No stale callbacks may fire after `set_events(tool, 0)`.
            assert not calls_seen, f'stale monitoring callbacks fired: {calls_seen}'

            # 3. `yield from` parent resume (`_paal_yf_depth1_ended`): enable monitoring mid-`sub_g`, so when
            #    `sub_g` returns and `parent_yf` resumes at `END_SEND` (past `RESUME`) in ceval, `_Py_Instrument`
            #    must sync `parent_yf` before `PyEval_EvalFrameDefault`.
            def _flip_on() -> None:
                mon.set_events(tool, ev_mask)

            g2 = parent_yf(2, _flip_on)
            got: list[int] = []
            ret2: ta.Any = None
            try:
                while True:
                    got.append(next(g2))
            except StopIteration as e:
                ret2 = e.value
            assert (got, ret2) == ([0, 1], 22)
            mon.set_events(tool, 0)
    finally:
        mon.set_events(tool, 0)
        mon.register_callback(tool, mon.events.CALL, None)
        mon.register_callback(tool, mon.events.PY_RETURN, None)
        mon.free_tool_id(tool)
