"""End-to-end parity, weakref, PEP 442 finalizer, abandoned-segment, and stress tests for Layer 2 `collect()`."""
import gc
import subprocess
import sys
import threading
import time
import typing as ta
import weakref

import pytest

from .. import probe


##


class _Node:
    def __init__(self, tag: int = 0) -> None:
        self.tag = tag
        self.other: ta.Any = None


@pytest.mark.parametrize('abandoned', ['fallback', 'active_only'])
def test_layer2_collects_plain_list_and_deferred_cycles(abandoned: probe.AbandonedPolicy) -> None:
    gc.collect()
    gc.disable()
    try:
        # 1. OOP cycle
        ring = [_Node(i) for i in range(400)]
        for i in range(400):
            ring[i].other = ring[(i + 1) % 400]
        wr_node = weakref.ref(ring[0])
        del ring

        # 2. Pure list cycle
        lists: list[list[ta.Any]] = [[] for _ in range(200)]
        for i in range(200):
            lists[i].append(lists[(i + 1) % 200])
        del lists

        # 3. Dead closure function + dead heap class + dead non-cyclic function (all with _PyGC_BITS_DEFERRED!)
        def _make_deferred_garbage() -> tuple[weakref.ref[ta.Any], weakref.ref[ta.Any], weakref.ref[ta.Any]]:
            class _DeadCls:
                pass

            _DeadCls.self_ref = _DeadCls  # type: ignore[attr-defined]

            def _cyc_fn() -> ta.Any:
                return _cyc_fn, _DeadCls

            def _plain_fn() -> int:
                return 42

            return weakref.ref(_cyc_fn), weakref.ref(_DeadCls), weakref.ref(_plain_fn)

        wr_cfn, wr_cls, wr_pfn = _make_deferred_garbage()

        res = probe.collect(abandoned=abandoned)
        assert not res.reentrant_skipped
        if abandoned == 'active_only':
            assert res.stats['used_stock_fallback'] == 0
        assert res.collected >= 603
        if res.stats['used_stock_fallback'] == 0:
            assert res.stats['deferred_stripped'] >= 3
        assert wr_node() is None
        assert wr_cfn() is None
        assert wr_cls() is None
        assert wr_pfn() is None
        assert gc.collect() == 0
    finally:
        gc.enable()


@pytest.mark.parametrize('abandoned', ['fallback', 'active_only'])
def test_layer2_weakref_callbacks_live_and_dying(abandoned: probe.AbandonedPolicy) -> None:
    gc.collect()
    gc.disable()
    try:
        fired: list[tuple[str, bool]] = []

        # Live weakref with callback pointing to dead cycle -> callback MUST fire with ref() is None.
        a = _Node(1)
        b = _Node(2)
        a.other = b
        b.other = a
        wr_live = weakref.ref(a, lambda r: fired.append(('live', r() is None)))
        wr_nocb = weakref.ref(b)

        # Dying weakref inside the cycle itself -> cleared, callback MUST NOT fire!
        c = _Node(3)
        d = _Node(4)
        c.other = d
        wr_dying = weakref.ref(c, lambda r: fired.append(('dying', r() is None)))
        d.other = (c, wr_dying)

        del a, b, c, d, wr_dying

        res = probe.collect(abandoned=abandoned)
        if res.stats['used_stock_fallback'] == 0:
            assert res.weakref_callbacks_run == 1
        assert fired == [('live', True)]
        assert wr_live() is None
        assert wr_nocb() is None
        assert gc.collect() == 0
    finally:
        gc.enable()


@pytest.mark.parametrize('abandoned', ['fallback', 'active_only'])
def test_layer2_pep442_finalizers_single_shot_and_self_breaking(abandoned: probe.AbandonedPolicy) -> None:
    gc.collect()
    gc.disable()
    try:
        events: list[str] = []

        class _FinNode:
            def __init__(self, name: str, *, break_cycle: bool = False) -> None:
                self.name = name
                self.other: _FinNode | None = None
                self.break_cycle = break_cycle

            def __del__(self) -> None:
                events.append(self.name)
                if self.break_cycle:
                    self.other = None

        # Non-self-breaking __del__ cycle -> finalized AND collected in ONE collect() call (Option a).
        a = _FinNode('a')
        b = _FinNode('b')
        a.other = b
        b.other = a
        wra = weakref.ref(a)
        wrb = weakref.ref(b)

        # Self-breaking __del__ cycle -> also collected cleanly in ONE collect() call.
        c = _FinNode('c', break_cycle=True)
        d = _FinNode('d')
        c.other = d
        d.other = c
        wrc = weakref.ref(c)
        wrd = weakref.ref(d)

        del a, b, c, d

        res = probe.collect(abandoned=abandoned)
        if res.stats['used_stock_fallback'] == 0:
            assert res.finalizers_run == 4
            assert res.resurrected == 0
        assert res.collected >= 4
        assert sorted(events) == ['a', 'b', 'c', 'd']
        assert wra() is None
        assert wrb() is None
        assert wrc() is None
        assert wrd() is None
        assert gc.collect() == 0
    finally:
        gc.enable()


@pytest.mark.parametrize('abandoned', ['fallback', 'active_only'])
def test_layer2_pep442_resurrection_and_weakref_parity(abandoned: probe.AbandonedPolicy) -> None:
    gc.collect()
    gc.disable()
    try:
        saved: list[ta.Any] = []
        events: list[tuple[str, bool, bool]] = []
        wr_nocb_box: list[weakref.ref[ta.Any]] = []
        wr_cb_box: list[weakref.ref[ta.Any]] = []

        class _Res:
            def __init__(self) -> None:
                self.other: _Res | None = None

            def __del__(self) -> None:
                events.append(('del', wr_nocb_box[0]() is None, wr_cb_box[0]() is None))
                saved.append(self)

        a = _Res()
        b = _Res()
        a.other = b
        b.other = a
        wr_nocb_box.append(weakref.ref(a))
        wr_cb_box.append(weakref.ref(a, lambda r: events.append(('wr_cb', r() is None, True))))
        del a, b

        r1 = probe.collect(abandoned=abandoned)
        if r1.stats['used_stock_fallback'] == 0:
            assert r1.finalizers_run == 2
            assert r1.resurrected == 2
            assert r1.weakref_callbacks_run == 1
        assert events == [('wr_cb', True, True), ('del', False, True), ('del', False, True)]
        assert len(saved) == 2
        assert wr_nocb_box[0]() is not None
        assert wr_cb_box[0]() is None
        assert gc.is_finalized(saved[0])
        assert gc.is_finalized(saved[1])

        # Drop resurrected refs: next collect() reclaims without calling __del__ a second time!
        saved.clear()
        r2 = probe.collect(abandoned=abandoned)
        if r2.stats['used_stock_fallback'] == 0:
            assert r2.finalizers_run == 0
            assert r2.resurrected == 0
        assert r2.collected >= 2
        assert wr_nocb_box[0]() is None
        assert gc.collect() == 0
    finally:
        gc.enable()


def test_layer2_dead_class_with_finalizer_and_generator_finally() -> None:
    gc.collect()
    gc.disable()
    try:
        gen_closed = False

        def _make_gen_cycle() -> weakref.ref[ta.Any]:
            box: list[ta.Any] = []

            def _gen() -> ta.Iterator[int]:
                nonlocal gen_closed
                try:
                    yield 1
                    yield len(box)
                finally:
                    gen_closed = True

            g = _gen()
            next(g)
            box.append(g)
            return weakref.ref(g)

        def _make_dead_cls_with_del() -> tuple[weakref.ref[ta.Any], weakref.ref[ta.Any], list[int]]:
            log: list[int] = []

            class _LocalFin:
                holder: ta.Any = None

                def __del__(self) -> None:
                    log.append(1)

            inst = _LocalFin()
            _LocalFin.holder = inst
            return weakref.ref(_LocalFin), weakref.ref(inst), log

        wr_g = _make_gen_cycle()
        wr_c, wr_i, log = _make_dead_cls_with_del()

        res = probe.collect()
        assert gen_closed
        assert log == [1]
        assert wr_g() is None
        assert wr_c() is None
        assert wr_i() is None
        assert res.finalizers_run >= 2 or res.stats['used_stock_fallback'] == 1
        assert gc.collect() == 0
    finally:
        gc.enable()


def test_layer2_reentrant_collect_guard_and_freeze() -> None:
    gc.collect()
    gc.disable()
    try:
        reentrant_flags: list[bool] = []

        class _Reenter:
            def __init__(self) -> None:
                self.other: _Reenter | None = None

            def __del__(self) -> None:
                inner = probe.collect()
                reentrant_flags.append(inner.reentrant_skipped)

        a = _Reenter()
        b = _Reenter()
        a.other = b
        b.other = a
        del a, b

        r = probe.collect()
        assert reentrant_flags == [True, True]
        assert r.finalizers_run == 2 or r.stats['used_stock_fallback'] == 1
        assert r.collected >= 2
        assert gc.collect() == 0

        # gc.freeze() protects frozen cycles until gc.unfreeze().
        fa = _Node(10)
        fb = _Node(20)
        fa.other = fb
        fb.other = fa
        wrf = weakref.ref(fa)
        del fa, fb

        gc.freeze()
        try:
            r_frozen = probe.collect(abandoned='active_only')
            assert wrf() is not None
            assert r_frozen.stats['sweep_frozen'] > 0
        finally:
            gc.unfreeze()

        r_unfrozen = probe.collect()
        assert r_unfrozen.collected >= 2
        assert wrf() is None
        assert gc.collect() == 0
    finally:
        gc.enable()


def test_layer2_real_abandoned_segments_from_exited_threads() -> None:
    gc.collect()
    gc.disable()
    try:
        weakrefs: list[weakref.ref[ta.Any]] = []
        live_keep: list[ta.Any] = []
        lock = threading.Lock()

        def _spawn_and_exit(tid: int) -> None:
            # Allocate a mix of live objects (kept alive so the thread's mimalloc segments cannot be immediately
            # reclaimed and become abandoned on thread exit!) and unreachable cyclic garbage in the same segments.
            local_live = [_Node(tid * 1000 + i) for i in range(128)]
            ring = [_Node(i) for i in range(128)]
            for i in range(128):
                ring[i].other = ring[(i + 1) % 128]
            wrs = [weakref.ref(ring[0]), weakref.ref(ring[64])]
            del ring
            with lock:
                live_keep.append(local_live)
                weakrefs.extend(wrs)

        threads = [threading.Thread(target=_spawn_and_exit, args=(i,)) for i in range(4)]
        for t in threads:
            t.start()
        for t in threads:
            t.join()

        res = probe.collect()
        assert res.collected >= 4 * 128
        assert all(w() is None for w in weakrefs)
        assert len(live_keep) == 4
        assert all(len(batch) == 128 for batch in live_keep)
        assert gc.collect() == 0
    finally:
        gc.enable()


def _run_layer2_multithreaded_collection_stress() -> None:
    """7 mutator threads creating live graphs + cyclic garbage + weakrefs + __del__ while 1 thread collects."""

    gc.collect()
    gc.disable()
    try:
        stop_ev = threading.Event()
        ready = threading.Barrier(8)
        errors: list[BaseException] = []
        live_roots: list[list[ta.Any]] = [[] for _ in range(4)]
        del_count = [0]
        del_lock = threading.Lock()

        class _StressFin:
            def __init__(self, v: int) -> None:
                self.v = v
                self.other: _StressFin | None = None

            def __del__(self) -> None:
                with del_lock:
                    del_count[0] += 1

        def _mutator_worker(idx: int) -> None:
            keep = live_roots[idx]
            ready.wait()
            k = 0
            try:
                while not stop_ev.is_set():
                    # Maintain live objects (verify they are never corrupted or freed!)
                    n = _Node(k)
                    n.other = {'k': k, 'list': [k, (k, idx)]}
                    keep.append(n)
                    if len(keep) > 64:
                        del keep[:32]

                    # Create plain cycles
                    a = _Node(k)
                    b = _Node(k + 1)
                    a.other = b
                    b.other = a
                    del a, b

                    # Periodically create __del__ cycles and weakref callbacks
                    if (k & 15) == 0:
                        fa = _StressFin(k)
                        fb = _StressFin(k + 1)
                        fa.other = fb
                        fb.other = fa
                        _ = weakref.ref(fa, lambda _r: None)
                        del fa, fb
                    k += 1
                    if (k & 63) == 0:
                        time.sleep(0.0002)
            except BaseException as exc:  # noqa: BLE001
                errors.append(exc)

        def _comprehension_and_types_worker() -> None:
            ready.wait()
            k = 0
            try:
                while not stop_ev.is_set():
                    pl = [_Node(i) for i in range(16)]
                    ps = {f's{i}' for i in range(16)}
                    cls = type(f'_StressT{k & 7}', (_Node,), {'v': len(pl) + len(ps)})
                    x = cls(k)
                    x.other = x
                    del x, cls, pl, ps
                    k += 1
                    if (k & 31) == 0:
                        time.sleep(0.0002)
            except BaseException as exc:  # noqa: BLE001
                errors.append(exc)

        workers = [
            *(threading.Thread(target=_mutator_worker, args=(i,), daemon=True) for i in range(4)),
            *(threading.Thread(target=_comprehension_and_types_worker, daemon=True) for _ in range(3)),
        ]
        for w in workers:
            w.start()
        ready.wait()

        total_collected = 0
        for _ in range(6):
            r = probe.collect()
            total_collected += r.collected

        stop_ev.set()
        for w in workers:
            w.join()

        assert not errors, errors
        assert total_collected > 0
        assert del_count[0] > 0

        # Verify all surviving live roots are completely intact!
        for batch in live_roots:
            for item in batch:
                assert isinstance(item, _Node)
                assert isinstance(item.other, dict)
                assert item.other['k'] == item.tag

        # Final quiescent collect should reclaim all remaining cycles cleanly.
        probe.collect()
        assert gc.collect() == 0
    finally:
        gc.enable()


def test_layer2_stock_fallback_collects_all_cycle_kinds() -> None:
    gc.collect()
    gc.disable()
    try:
        fired: list[bool] = []
        del_events: list[str] = []

        class _Fin:
            def __init__(self, tag: str) -> None:
                self.tag = tag
                self.other: _Fin | None = None

            def __del__(self) -> None:
                del_events.append(self.tag)

        a = _Fin('a')
        b = _Fin('b')
        a.other = b
        b.other = a
        wr = weakref.ref(a, lambda r: fired.append(r() is None))
        del a, b

        res = probe.collect(force_fallback=True)
        assert res.used_abandoned_path is True
        assert res.stats['used_stock_fallback'] == 1
        assert res.collected >= 2
        assert fired == [True]
        assert sorted(del_events) == ['a', 'b']
        assert wr() is None
        assert gc.collect() == 0
    finally:
        gc.enable()


def test_layer2_active_only_skips_arena_abandoned_safely() -> None:
    gc.collect()
    gc.disable()
    try:
        live_keep: list[ta.Any] = []
        abandoned_wrs: list[weakref.ref[ta.Any]] = []
        lock = threading.Lock()

        # Main-thread active-heap objects referenced ONLY from an abandoned-segment object must be spared!
        cross_live = _Node(999)
        wr_cross = weakref.ref(cross_live)

        def _spawn_and_exit(target: _Node) -> None:
            local_live = [_Node(i) for i in range(1024)]
            local_live[0].other = target
            ring = [_Node(i) for i in range(128)]
            for i in range(128):
                ring[i].other = ring[(i + 1) % 128]
            wr = weakref.ref(ring[0])
            del ring
            with lock:
                live_keep.append(local_live)
                abandoned_wrs.append(wr)

        t = threading.Thread(target=_spawn_and_exit, args=(cross_live,))
        t.start()
        t.join()
        del cross_live, t

        # Active-heap cycle created on the main thread MUST still be collected under `active_only`.
        active_ring = [_Node(i) for i in range(100)]
        for i in range(100):
            active_ring[i].other = active_ring[(i + 1) % 100]
        wr_active = weakref.ref(active_ring[0])
        del active_ring

        r_active = probe.collect(abandoned='active_only')
        assert r_active.stats['used_stock_fallback'] == 0
        assert r_active.collected >= 100
        assert wr_active() is None
        assert wr_cross() is not None  # live object referenced from abandoned segment is intact

        # Default fallback cleans up the abandoned-segment cycles too.
        r_full = probe.collect(abandoned='fallback')
        assert r_full.collected >= 0
        assert all(w() is None for w in abandoned_wrs)
        assert wr_cross() is not None
        assert gc.collect() == 0
    finally:
        gc.enable()


def _run_abandoned_concurrent_sequence_tuple_regression() -> None:
    """
    Regression test for `paal/_rt/gc.cc` abandoned-segment path vs CPython 3.15t `ensure_shared_on_resize`:
    previously `abandoned_sweep_visit_cb` called `Py_INCREF` on live uniquely-owned C-local `PyListObject`s inside
    `PySequence_Tuple` (`Objects/abstract.c:2061`) across `PyUnstable_GC_VisitObjects`'s STW release, tripping
    `assert(Py_REFCNT(self) == 1 || PyMutex_IsLocked(&self->ob_mutex))` (`Objects/listobject.c:82`).
    """

    stop = threading.Event()
    errors: list[BaseException] = []

    def _worker() -> None:
        try:
            while not stop.is_set():
                t = tuple(x + 1 for x in range(200))
                if len(t) != 200:
                    raise AssertionError(f'unexpected tuple length {len(t)}')
        except BaseException as exc:  # noqa: BLE001
            errors.append(exc)

    ts = [threading.Thread(target=_worker) for _ in range(4)]
    for t in ts:
        t.start()

    # Leave abandoned mimalloc segments from an exited thread so default `collect()` sees `abandoned_segments > 0`.
    leaked: list[list[int]] = []
    t0 = threading.Thread(target=lambda: leaked.extend([1, 2, 3] for _ in range(5000)))
    t0.start()
    t0.join()

    try:
        for i in range(40):
            probe.collect(abandoned='active_only' if (i & 1) else 'fallback')
    finally:
        stop.set()
        for t in ts:
            t.join()

    assert not errors, errors
    assert len(leaked) == 5000


def test_layer2_abandoned_segments_concurrent_sequence_tuple_no_abort() -> None:
    proc = subprocess.run(
        [
            sys.executable,
            '-c',
            (
                f'import importlib; '
                f'importlib.import_module({__name__!r})._run_abandoned_concurrent_sequence_tuple_regression()'
            ),
        ],
        capture_output=True,
        text=True,
        timeout=120,
        check=False,
    )
    assert proc.returncode == 0, proc.stdout + proc.stderr


def test_layer2_multithreaded_collection_stress() -> None:
    """Run the 8-thread collection stress test in a fresh subprocess to avoid bloating the pytest worker."""

    proc = subprocess.run(
        [
            sys.executable,
            '-c',
            f'import importlib; importlib.import_module({__name__!r})._run_layer2_multithreaded_collection_stress()',
        ],
        capture_output=True,
        text=True,
        timeout=120,
        check=False,
    )
    assert proc.returncode == 0, proc.stdout + proc.stderr


def test_layer2_concurrent_pep649_conditional_annotations_set_add() -> None:
    """
    Regression test for CPython 3.15t PEP 649 `__conditional_annotations__`: module-level annotated assignments publish
    an exact `set` into `mod.__dict__` (already reachable from `sys.modules`) and then mutate and resize it via unlocked
    `SET_ADD` (`_PySet_AddTakeRef`). Concurrent `collect()` must defer exact `set` traversal to STW #2 without racing,
    crashing on transient `so->table == NULL`, or leaking unreachable cycles that involve exact `set` objects.
    """

    mod_src = '\n'.join(f'x{i}: int = {i}' for i in range(40)) + '\n'
    mod_code = compile(mod_src, '<pep649-set-add-test>', 'exec')
    mod_names = ['_paal_gc_test_pep649_a', '_paal_gc_test_pep649_b']

    stop = threading.Event()
    errors: list[BaseException] = []
    live_nodes = [_Node(i) for i in range(64)]
    live_set = set(live_nodes)

    def mutator(slot: int) -> None:
        mname = mod_names[slot]
        try:
            while not stop.is_set():
                mod = type(sys)(mname)
                sys.modules[mname] = mod
                exec(mod_code, mod.__dict__)  # noqa: S102
                # Also create an unreachable cycle involving an exact `set` to verify STW #2 collects it cleanly.
                dead_a = _Node(slot)
                dead_b = _Node(slot + 1)
                dead_s: set[ta.Any] = {dead_a, dead_b}
                dead_a.other = dead_s
                dead_b.other = dead_a
                del dead_a, dead_b, dead_s
        except BaseException as exc:  # noqa: BLE001
            errors.append(exc)

    gc.collect()
    gc.disable()
    try:
        threads = [threading.Thread(target=mutator, args=(i,)) for i in range(len(mod_names))]
        for t in threads:
            t.start()
        try:
            for _ in range(25):
                res = probe.collect()
                assert res.collected >= 0
                time.sleep(0.002)
        finally:
            stop.set()
            for t in threads:
                t.join(timeout=10.0)
                assert not t.is_alive()
            for mname in mod_names:
                sys.modules.pop(mname, None)

        assert not errors, errors
        # Finalize collection after mutators stop and verify live set members survive while dead set-cycles are freed.
        wr_dead: list[weakref.ref[ta.Any]] = []
        for i in range(20):
            da = _Node(i)
            db = _Node(i + 1)
            ds: set[ta.Any] = {da, db}
            da.other = ds
            db.other = da
            wr_dead.append(weakref.ref(da))
            del da, db, ds
        probe.collect()
        assert all(wr() is None for wr in wr_dead)
        assert len(live_set) == len(live_nodes)
        assert all(n in live_set for n in live_nodes)
    finally:
        gc.enable()
