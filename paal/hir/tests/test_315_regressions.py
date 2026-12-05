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
import threading
import weakref

import pytest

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
    When extra threads exist (e.g. background compile workers or user threads so `paal_st_head != interp_threads_head`)
    and containers have `refcount > 1`, `DictPop`, `set` binops, `set.isdisjoint`, and `VirtualDictIter` must take
    their free-threaded `mutex_trylock` path with ZERO deopts and exact results.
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
