"""Unit tests for Stage 0 `_rt.gc_*` probes and `paal.gc` wall-off invariants."""
import gc
import subprocess
import sys
import threading
import typing as ta

from .. import probe


##


class _Node:
    def __init__(self, val: int) -> None:
        self.val = val
        self.next: _Node | None = None
        self.children: list[_Node] = []


class _HashItem:
    __slots__ = ('val', 'next')

    def __init__(self, val: int) -> None:
        self.val = val
        self.next: _HashItem | None = None


def test_paal_does_not_eagerly_import_gc_subpackage() -> None:
    code = (
        'import sys, paal; '
        'assert "paal.gc" not in sys.modules, list(sys.modules); '
        'assert "paal.gc.probe" not in sys.modules'
    )
    subprocess.run([sys.executable, '-c', code], check=True)


def test_symbol_recon_exports_expected_apis() -> None:
    syms = probe.symbol_recon()
    assert syms['_PyEval_StopTheWorld'] != 0
    assert syms['_PyEval_StartTheWorld'] != 0
    assert syms['PyUnstable_GC_VisitObjects'] != 0
    assert syms['PyCriticalSection_Begin'] != 0
    assert syms['_PyWeakref_ClearRef'] != 0


def test_measure_stw_single_and_multithread() -> None:
    r1 = probe.measure_stw(5)
    assert r1.iters == 5
    assert r1.thread_count >= 1
    assert len(r1.total_ns) == 5
    assert all(x >= 0 for x in r1.total_ns)

    stop_ev = threading.Event()
    ready = threading.Barrier(3)

    def _spin() -> None:
        ready.wait()
        x = 0
        while not stop_ev.is_set():
            x = (x + 1) & 0xFFFF

    workers = [threading.Thread(target=_spin, daemon=True) for _ in range(2)]
    for w in workers:
        w.start()
    ready.wait()
    try:
        r3 = probe.measure_stw(5)
        assert r3.thread_count >= 3
        assert len(r3.stop_ns) == 5
    finally:
        stop_ev.set()
        for w in workers:
            w.join()


def test_snapshot_exact_heap_walk_and_cycle_detection() -> None:
    gc.collect()
    gc.disable()
    try:
        s0 = probe.snapshot(include_cycles=True)
        assert s0.heap['bitmap_mismatch_pages'] == 0
        assert s0.refstate['immortal_tracked'] == 0
        if s0.heap['abandoned_segments'] == 0:
            assert s0.heap['tracked_active'] == s0.heap['tracked_visit_objects']
        assert s0.cycles['unreachable_total'] == 0

        # Build 200-node OOP cycle + 100-list pure private-container cycle.
        nodes = [_Node(i) for i in range(200)]
        for i in range(200):
            nodes[i].next = nodes[(i + 1) % 200]
        del nodes

        lists: list[list[ta.Any]] = [[] for _ in range(100)]
        for i in range(100):
            lists[i].append(lists[(i + 1) % 100])
        del lists

        s1 = probe.snapshot(include_cycles=True)
        assert s1.heap['bitmap_mismatch_pages'] == 0
        assert s1.cycles['unreachable_total'] >= 300
        assert s1.cycles['components_pure_priv'] >= 1
        assert s1.cycles['objects_in_pure_priv_components'] >= 100

        collected = gc.collect()
        assert collected == s1.cycles['unreachable_total']
    finally:
        gc.enable()


def test_snapshot_detects_stack_only_list_and_set_subgraphs() -> None:
    gc.collect()
    gc.disable()
    try:
        # Stack-only list holding 500 nodes not reachable from globals or any heap edge.
        head = _Node(0)
        cur = head
        for i in range(1, 500):
            nxt = _Node(i)
            cur.next = nxt
            cur = nxt
        stack_list = [head]
        del head, cur

        s_list = probe.snapshot(include_cycles=False)
        assert s_list.marking['stack_priv_lists_skipped'] >= 1
        assert s_list.marking['only_via_stack_priv'] >= 500
        assert len(stack_list) == 1
        del stack_list

        # Stack-only set holding 300 hashable user instances.
        items = [_HashItem(i) for i in range(300)]
        stack_set = set(items)
        del items

        s_set = probe.snapshot(include_cycles=False)
        assert s_set.marking['stack_priv_sets_skipped'] >= 1
        assert s_set.marking['only_via_stack_priv'] >= 300
        assert len(stack_set) == 300
        del stack_set
    finally:
        gc.enable()


def test_pin_protocol_finding1_and_finding2() -> None:
    gc.collect()
    gc.disable()
    try:
        root = _Node(0)
        nodes = [root]
        for i in range(1, 2000):
            nd = _Node(i)
            nodes[(i - 1) // 2].children.append(nd)
            nodes.append(nd)

        rs0 = probe.inspect_refstate(nodes)
        assert rs0.owned_by_me == len(nodes)
        assert rs0.shared_zero == len(nodes)
        assert rs0.uniquely_referenced == 0 or rs0.uniquely_referenced <= len(nodes)

        def _worker(mode: str) -> probe.PinBenchResult:
            box: list[probe.PinBenchResult] = []

            def _run() -> None:
                box.append(probe.bench_pin(root, mode))

            t = threading.Thread(target=_run)
            t.start()
            t.join()
            return box[0]

        # Finding 1: try_incref_only fails on single-thread-owned objects with ob_ref_shared == 0.
        r_try0 = _worker('try_incref_only')
        assert r_try0.pin_failed_shared_zero > 0
        assert r_try0.visited < len(nodes)

        # Finding 2: lock_plain_incref visits the entire graph AND leaves zero residual ob_ref_shared state!
        # Exclude `nodes[0]` (`root`), whose refstate is touched by Python's `PyCell_GetRef` in the worker closure.
        r_plain = _worker('lock_plain_incref')
        assert r_plain.visited >= len(nodes)
        assert r_plain.unsupported_nodes == 0
        rs_after_plain = probe.inspect_refstate(nodes[1:])
        assert rs_after_plain.shared_zero == len(nodes) - 1
        assert rs_after_plain.shared_maybe_weakref == 0
        assert rs_after_plain.owned_by_me == len(nodes) - 1

        # Also verify `_PyObject_IsUniquelyReferenced` (refcnt == 1) survives `lock_plain_incref` but is permanently
        # cleared by `lock_newref_with_lock`.
        flat = [_Node(i) for i in range(500)]
        rs_flat0 = probe.inspect_refstate(flat)
        assert rs_flat0.uniquely_referenced == 500
        assert rs_flat0.shared_zero == 500

        def _worker_flat(mode: str) -> probe.PinBenchResult:
            box: list[probe.PinBenchResult] = []

            def _run() -> None:
                box.append(probe.bench_pin(flat, mode))

            t = threading.Thread(target=_run)
            t.start()
            t.join()
            return box[0]

        _worker_flat('lock_plain_incref')
        rs_flat_plain = probe.inspect_refstate(flat)
        assert rs_flat_plain.uniquely_referenced == 500
        assert rs_flat_plain.shared_zero == 500

        _worker_flat('lock_newref_with_lock')
        rs_flat_nrwl = probe.inspect_refstate(flat)
        assert rs_flat_nrwl.uniquely_referenced == 0
        assert rs_flat_nrwl.shared_maybe_weakref == 500

        # lock_newref_with_lock sets _Py_REF_MAYBE_WEAKREF permanently, enabling subsequent try_incref_only.
        r_nrwl = _worker('lock_newref_with_lock')
        assert r_nrwl.visited >= len(nodes)
        rs_after_nrwl = probe.inspect_refstate(nodes)
        assert rs_after_nrwl.shared_maybe_weakref == len(nodes)

        r_try1 = _worker('try_incref_only')
        assert r_try1.pin_failed_shared_zero == 0
        assert r_try1.visited >= len(nodes)

        mut = probe.bench_mutator_refops(nodes, 2)
        assert mut.ops == len(nodes) * 2
    finally:
        gc.enable()


def test_qsbr_stats_and_hold() -> None:
    s_fast = probe.qsbr_stats(stw=False)
    assert s_fast.thread_count >= 1
    assert s_fast.delayed_pages == -1

    s_stw = probe.qsbr_stats(stw=True)
    assert s_stw.thread_count >= 1
    assert s_stw.delayed_pages >= 0

    h = probe.qsbr_hold(2.0)
    assert h.hold_ns >= 1_000_000
    assert h.peak.delayed_pages >= 0
