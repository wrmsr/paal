"""
Stage 0 concurrent-GC measurement suite.

Run via:
    ./python -m paal.gc.bench
    ./python -m paal.gc.bench --section stw|workloads|pin|qsbr|all
    ./python -m paal.gc.bench --workload doctree_250k

Caps all thread parallelism to <= 8 threads.
"""
import argparse
import ast
import collections
import functools
import gc
import importlib
import importlib.util
import json
import os
import pathlib
import subprocess
import sys
import threading
import time
import typing as ta
import weakref
from xml.etree import ElementTree as ET  # noqa: N817

from . import probe


##
# helpers


_MAX_THREADS = 8


def _rss_bytes() -> int:
    try:
        with open('/proc/self/statm', encoding='ascii') as f:
            parts = f.read().split()
        return int(parts[1]) * os.sysconf('SC_PAGE_SIZE')
    except OSError:
        return 0


class _DocNode:
    def __init__(self, tag: str, parent: _DocNode | None = None) -> None:
        self.tag = tag
        self.parent = parent
        self.attrs: dict[str, ta.Any] = {'id': tag}
        self.children: list[_DocNode] = []


class _SlotDocNode:
    __slots__ = ('tag', 'parent', 'children')

    def __init__(self, tag: str, parent: _SlotDocNode | None = None) -> None:
        self.tag = tag
        self.parent = parent
        self.children: list[_SlotDocNode] = []


class _HashNode:
    __slots__ = ('key', 'peer')

    def __init__(self, key: int) -> None:
        self.key = key
        self.peer: _HashNode | None = None


def _build_doctree(n_nodes: int, *, slotted: bool = False) -> tuple[ta.Any, list[ta.Any]]:
    cls: type[ta.Any] = _SlotDocNode if slotted else _DocNode
    root = cls('root', None)
    all_nodes: list[ta.Any] = [root]
    parent_idx = 0
    for i in range(1, n_nodes):
        p = all_nodes[parent_idx]
        node = cls(f'n{i}', p)
        p.children.append(node)
        all_nodes.append(node)
        if len(p.children) >= 4:
            parent_idx += 1
    return root, all_nodes


def _build_tuple_tree(n_nodes: int) -> tuple[ta.Any, list[ta.Any]]:
    # Bottom-up balanced binary tree of tuples (immutable, zero locks needed for concurrent mark).
    leaves: list[ta.Any] = [(i, f'v{i}') for i in range(n_nodes // 2 + 1)]
    all_objs: list[ta.Any] = list(leaves)
    cur = leaves
    while len(cur) > 1:
        nxt: list[ta.Any] = []
        for i in range(0, len(cur), 2):
            node = (cur[i], cur[i + 1]) if i + 1 < len(cur) else (cur[i], None)
            nxt.append(node)
            all_objs.append(node)
        cur = nxt
    return cur[0], all_objs


def _make_oop_cycles(n_nodes: int) -> None:
    ring = [_DocNode(f'c{i}') for i in range(n_nodes)]
    for i in range(n_nodes):
        ring[i].parent = ring[(i + 1) % n_nodes]
        ring[i].children.append(ring[(i - 1) % n_nodes])


def _make_list_cycles(n_lists: int) -> None:
    ring: list[list[ta.Any]] = [[] for _ in range(n_lists)]
    for i in range(n_lists):
        ring[i].append(ring[(i + 1) % n_lists])


##
# section 1: symbols & STW latency


def _run_symbols() -> None:
    print('=== 0. Environment & Symbol Visibility ===')
    print(f'Interpreter: {probe.interpreter_build_info()}')
    print(f'OS CPUs:     {os.cpu_count()} (session parallelism cap: <= {_MAX_THREADS})')
    syms = probe.symbol_recon()
    exported = [k for k, v in syms.items() if v != 0]
    hidden = [k for k, v in syms.items() if v == 0]
    print(f'dlsym exported ({len(exported)}): {", ".join(exported)}')
    print(f'dlsym hidden   ({len(hidden)}): {", ".join(hidden)}')
    print()


def _run_stw() -> None:
    print('=== 1. STW Latency (_PyEval_StopTheWorld / StartTheWorld) ===')
    print(
        f'{"mode":<12} {"threads":>7} {"stop_p50":>10} {"stop_p95":>10} '
        f'{"stop_max":>10} {"tot_p50":>10} {"tot_max":>10} (us)',
    )
    for mode in ('cpu_python', 'alloc_churn'):
        for n_threads in (1, 2, 4, 8):
            stop_ev = threading.Event()
            ready_ev = threading.Barrier(n_threads)

            def _worker(m: str = mode) -> None:
                ready_ev.wait()
                x = 0
                if m == 'cpu_python':
                    while not stop_ev.is_set():
                        for i in range(200):
                            x = (x + i * 3) & 0xFFFF
                else:
                    while not stop_ev.is_set():
                        d = {i: [i, i + 1] for i in range(64)}
                        x += len(d)

            workers = [threading.Thread(target=_worker, daemon=True) for _ in range(n_threads - 1)]
            for w in workers:
                w.start()
            ready_ev.wait()
            time.sleep(0.01)
            res = probe.measure_stw(iters=40)
            stop_ev.set()
            for w in workers:
                w.join()
            print(
                f'{mode:<12} {res.thread_count:>7} '
                f'{res.stop_p50_us:>10.1f} {res.stop_p95_us:>10.1f} {res.stop_max_us:>10.1f} '
                f'{res.total_p50_us:>10.1f} {res.total_max_us:>10.1f}',
            )
    print()


##
# section 2: workload heap snapshots & stock GC comparison


_WORKLOAD_ROOT_HOLDER: list[ta.Any] = []


def _snapshot_and_stock_gc(label: str) -> dict[str, ta.Any]:
    snap = probe.snapshot(include_cycles=True, max_foreign=10)
    cm = probe.concurrent_mark(verify_stw=True)
    stock = probe.measure_stock_gc(2)
    return {
        'label': label,
        'timings': snap.timings,
        'heap': snap.heap,
        'refstate': snap.refstate,
        'marking': snap.marking,
        'stacks': snap.stacks,
        'cycles': snap.cycles,
        'all_by_class': snap.all_by_class,
        'marked_by_class': snap.marked_by_class,
        'residue_by_class': snap.residue_by_class,
        'top_foreign_all': list(snap.top_foreign_all),
        'top_foreign_residue': list(snap.top_foreign_residue),
        'concurrent_mark': {
            'timings': cm.timings,
            'stats': cm.stats,
            'bitmap': cm.bitmap,
            'sweep': cm.sweep,
        },
        'stock_gc': {
            'collected': stock.collected,
            'uncollectable': stock.uncollectable,
            'wall_ns': stock.wall_ns,
            'callback_ns': stock.callback_ns,
        },
    }


def _build_workload_state(name: str) -> ta.Any:
    gc.collect()
    gc.disable()
    _WORKLOAD_ROOT_HOLDER.clear()

    if name == 'baseline_empty':
        return None

    if name == 'doctree_250k':
        root, _ = _build_doctree(250_000, slotted=False)
        _WORKLOAD_ROOT_HOLDER.append(root)
        _make_oop_cycles(10_000)
        return None

    if name == 'doctree_slots_250k':
        root, _ = _build_doctree(250_000, slotted=True)
        _WORKLOAD_ROOT_HOLDER.append(root)
        _make_oop_cycles(10_000)
        return None

    if name == 'stack_list_subgraph':
        root, _ = _build_doctree(100_000, slotted=False)
        return [root]

    if name == 'stack_set_subgraph':
        nodes = [_HashNode(i) for i in range(50_000)]
        for i in range(len(nodes) - 1):
            nodes[i].peer = nodes[i + 1]
        return set(nodes)

    if name == 'mixed_cycles':
        root, _ = _build_doctree(100_000, slotted=False)
        _WORKLOAD_ROOT_HOLDER.append(root)
        _make_oop_cycles(20_000)
        _make_list_cycles(10_000)
        return None

    if name == 'paal_ast_corpus':
        pkg_root = pathlib.Path(__file__).resolve().parent.parent
        trees: dict[str, ast.AST] = {}
        for p in sorted(pkg_root.rglob('*.py')):
            src = p.read_text(encoding='utf-8')
            trees[str(p)] = ast.parse(src, filename=str(p))
        _WORKLOAD_ROOT_HOLDER.append(trees)
        _make_oop_cycles(4_000)
        return None

    if name == 'json_records':
        chunk = json.dumps([
            {
                'id': i,
                'name': f'item_{i}',
                'tags': [f't{i % 7}', f'g{i % 13}'],
                'meta': {'score': i * 0.5, 'active': (i % 2 == 0), 'nested': [i, i + 1, {'k': i}]},
            }
            for i in range(40_000)
        ])
        data = json.loads(chunk)
        _WORKLOAD_ROOT_HOLDER.append(data)
        _make_oop_cycles(5_000)
        return None

    if name == 'foreign_heavy':
        items: list[ta.Any] = []
        refs: list[ta.Any] = []
        for i in range(10_000):
            node = _DocNode(f'f{i}')
            dq = collections.deque([node, i])
            od = collections.OrderedDict([('a', node), ('b', dq)])
            dd: collections.defaultdict[str, list[ta.Any]] = collections.defaultdict(list)
            dd['x'].append(od)
            part = functools.partial(len, dq)
            el = ET.Element('row', {'id': str(i)})
            el.append(ET.Element('cell'))
            wr = weakref.ref(node)
            items.append((dq, od, dd, part, el))
            refs.append(wr)
        _WORKLOAD_ROOT_HOLDER.append((items, refs))
        return None

    if name.startswith('bench_real:'):
        wl_name = name.split(':', 1)[1]
        reg = importlib.import_module('paal.tools.bench.bench_real.registry')
        wl_mod, units = reg.REAL_WORKLOADS[wl_name]
        work = wl_mod.load()
        out = work(units)
        _WORKLOAD_ROOT_HOLDER.append(out)
        return None

    raise ValueError(f'unknown workload: {name}')


def _run_single_workload(name: str) -> dict[str, ta.Any]:
    stack_keep = _build_workload_state(name)
    res = _snapshot_and_stock_gc(name)
    if stack_keep is not None and not stack_keep:
        raise RuntimeError('unreachable')
    return res


def _run_single_collect(name: str, mode: str) -> dict[str, ta.Any]:
    stack_keep = _build_workload_state(name)
    if mode == 'stock':
        st = probe.measure_stock_gc(2)
        out: dict[str, ta.Any] = {
            'label': name,
            'mode': 'stock',
            'collected': st.collected,
            'wall_ns': st.wall_ns,
        }
    elif mode == 'concurrent':
        t0 = time.perf_counter_ns()
        cr = probe.collect()
        t1 = time.perf_counter_ns()
        leftover = gc.collect(2)
        out = {
            'label': name,
            'mode': 'concurrent',
            'collected': cr.collected,
            'leftover': leftover,
            'finalizers_run': cr.finalizers_run,
            'resurrected': cr.resurrected,
            'wall_ns': t1 - t0,
            'timings': cr.timings,
            'stats': cr.stats,
        }
    else:
        raise ValueError(f'unknown collect mode: {mode}')
    if stack_keep is not None and not stack_keep:
        raise RuntimeError('unreachable')
    return out


def _available_workloads() -> list[str]:
    names = [
        'baseline_empty',
        'doctree_250k',
        'doctree_slots_250k',
        'paal_ast_corpus',
        'json_records',
        'foreign_heavy',
        'stack_list_subgraph',
        'stack_set_subgraph',
        'mixed_cycles',
    ]
    if importlib.util.find_spec('omcore') is not None:
        reg = importlib.import_module('paal.tools.bench.bench_real.registry')
        for wl in ('marshal', 'json_stream', 'sql_render', 'jq', 'goyaml', 'reflect', 'btreemap'):
            if wl in reg.REAL_WORKLOADS:
                names.append(f'bench_real:{wl}')
    return names


def _run_workloads(selected: ta.Sequence[str] | None = None) -> None:
    print('=== 2. Heap Snapshots, Pause Breakdown, Mark Coverage, Foreign Types & Cycles ===')
    names = list(selected) if selected else _available_workloads()
    results: list[dict[str, ta.Any]] = []
    for name in names:
        proc = subprocess.run(
            [sys.executable, '-m', 'paal.gc.bench', '--workload', name],
            capture_output=True,
            text=True,
            check=True,
        )
        results.append(json.loads(proc.stdout))

    # Table A: Heap size, mark coverage, residue, shared_zero, cycles vs stock gc.collect()
    print(
        f'{"workload":<22} {"tracked":>8} {"mark%":>6} {"glob%":>6} {"res":>7} '
        f'{"stkPrv":>7} {"sh0%":>5} {"forAll%":>7} {"forRes%":>7} '
        f'{"unrPred":>7} {"unrAct":>7} {"purePrv":>7}',
    )
    for r in results:
        h = r['heap']
        m = r['marking']
        rs = r['refstate']
        c = r['cycles']
        ab = r['all_by_class']
        rb = r['residue_by_class']
        tr = max(1, h['tracked_active'])
        denom = max(1, tr - h['frozen_count'])
        res_n = max(1, m['residue_total'])
        mark_pct = 100.0 * m['marked_total'] / denom
        glob_pct = 100.0 * m['marked_global_roots'] / denom
        sh0_pct = 100.0 * rs['shared_zero'] / tr
        for_all_pct = 100.0 * ab['foreign'] / tr
        for_res_pct = 100.0 * rb['foreign'] / res_n if m['residue_total'] > 0 else 0.0
        print(
            f'{r["label"]:<22} {h["tracked_active"]:>8} {mark_pct:>6.1f} {glob_pct:>6.1f} '
            f'{m["residue_total"]:>7} {m["only_via_stack_priv"]:>7} {sh0_pct:>5.1f} '
            f'{for_all_pct:>7.2f} {for_res_pct:>7.2f} '
            f'{c["unreachable_total"]:>7} {r["stock_gc"]["collected"]:>7} '
            f'{c["objects_in_pure_priv_components"]:>7}',
        )
    print()

    # Table B: Timing breakdown (ms) vs stock gc.collect()
    print('--- Timing Breakdown (ms) ---')
    print(
        f'{"workload":<22} {"stockGC":>8} {"markGlb":>8} {"markStk":>8} {"flWalk":>7} '
        f'{"blkScn":>7} {"resAll":>7} {"resFor":>7} {"verify":>7} {"visObj":>7} {"abnd":>5}',
    )
    for r in results:
        t = r['timings']
        sg = r['stock_gc']
        h = r['heap']
        stk_ns = t['stack_scan_ns'] + t['mark_stack_rule91_ns'] + t['mark_stack_priv_ns']
        print(
            f'{r["label"]:<22} {sg["wall_ns"] / 1e6:>8.2f} {t["mark_global_roots_ns"] / 1e6:>8.2f} '
            f'{stk_ns / 1e6:>8.2f} '
            f'{t["freelist_walk_ns"] / 1e6:>7.2f} {t["block_scan_ns"] / 1e6:>7.2f} '
            f'{t["residue_traverse_all_ns"] / 1e6:>7.2f} {t["residue_traverse_foreign_ns"] / 1e6:>7.2f} '
            f'{t["verify_residue_ns"] / 1e6:>7.2f} {t["visit_objects_ns"] / 1e6:>7.2f} '
            f'{h["abandoned_segments"]:>5}',
        )
    print()

    # Top foreign types summary (for workloads with significant foreign residue or objects)
    print('--- Top Foreign Types (all / residue) ---')
    for r in results:
        fa = r['top_foreign_all'][:5]
        fr = r['top_foreign_residue'][:5]
        if fa:
            fa_s = ', '.join(f'{n}:{c}' for n, c, _ in fa)
            fr_s = ', '.join(f'{n}:{c}({e}e)' for n, c, e in fr) if fr else 'none'
            print(f'  {r["label"]:<20} all=[{fa_s}] | res=[{fr_s}]')
    print()

    _print_layer1_table(results)


def _print_layer1_table(results: ta.Sequence[dict[str, ta.Any]]) -> None:
    print('=== Layer 1 Concurrent Mark (2-Level Bitmap + lock_plain_incref) vs Stock GC ===')
    print(
        f'{"workload":<22} {"stockGC":>8} {"stw1_us":>8} {"mark_ms":>8} {"ns/nd":>6} '
        f'{"stw2_ms":>8} {"stwTot":>8} {"speedup":>7} {"cmMrk%":>6} {"res":>7} {"bmKB":>7}',
    )
    for r in results:
        cm = r['concurrent_mark']
        ct = cm['timings']
        cs = cm['stats']
        cb = cm['bitmap']
        sw = cm['sweep']
        sg_ms = r['stock_gc']['wall_ns'] / 1e6
        stw1_us = (ct['stw1_enter_ns'] + ct['stw1_roots_ns'] + ct['stw1_exit_ns']) / 1e3
        mark_ms = ct['mark_ns'] / 1e6
        stw2_ms = (ct['stw2_enter_ns'] + ct['stw2_sweep_ns'] + ct['stw2_exit_ns']) / 1e6
        stw_tot_ms = stw1_us / 1e3 + stw2_ms
        ns_nd = ct['mark_ns'] / max(1, cs['visited'])
        denom = max(1, sw['tracked'] - sw['frozen'])
        cm_pct = 100.0 * sw['marked'] / denom
        # Projected STW speedup (STW #1 + STW #2 sweep; Layer 2 adds residue verify which is shown in Table B).
        est_stw = stw_tot_ms + r['timings']['verify_residue_ns'] / 1e6
        speedup = sg_ms / est_stw if est_stw > 0 else 0.0
        print(
            f'{r["label"]:<22} {sg_ms:>8.2f} {stw1_us:>8.1f} {mark_ms:>8.2f} {ns_nd:>6.1f} '
            f'{stw2_ms:>8.2f} {stw_tot_ms:>8.2f} {speedup:>6.1f}x {cm_pct:>6.1f} '
            f'{sw["residue"]:>7} {cb["bytes"] / 1024:>7.1f}',
        )
    print()


def _run_mark_only() -> None:
    names = _available_workloads()
    results: list[dict[str, ta.Any]] = []
    for name in names:
        proc = subprocess.run(
            [sys.executable, '-m', 'paal.gc.bench', '--workload', name],
            capture_output=True,
            text=True,
            check=True,
        )
        results.append(json.loads(proc.stdout))
    _print_layer1_table(results)


##
# section 3: pin protocol & residual refcount effects


def _run_on_worker(fn: ta.Callable[..., ta.Any], *args: ta.Any) -> ta.Any:
    box: list[ta.Any] = []
    err: list[BaseException] = []

    def _target() -> None:
        try:
            box.append(fn(*args))
        except BaseException as exc:  # noqa: BLE001
            err.append(exc)

    t = threading.Thread(target=_target)
    t.start()
    t.join()
    if err:
        raise err[0]
    return box[0]


def _run_pin() -> None:
    print('=== 3. Pin Protocol Throughput & Residual Refcount Effects ===')
    gc.collect()
    gc.disable()

    n_nodes = 200_000
    print(f'-- Mutable OOP doctree ({n_nodes:,} nodes; dicts + lists + instances owned by main thread) --')

    # Case A: STW, try_incref_only, lock_plain_incref
    root_a, objs_a = _build_doctree(n_nodes, slotted=False)
    children_a = objs_a[1:]
    rs0 = probe.inspect_refstate(children_a)
    mut0 = probe.bench_mutator_refops(children_a, rounds=15)

    p_stw = _run_on_worker(probe.bench_pin, root_a, 'stw')
    p_try0 = _run_on_worker(probe.bench_pin, root_a, 'try_incref_only')
    p_plain = _run_on_worker(probe.bench_pin, root_a, 'lock_plain_incref')
    rs_plain = probe.inspect_refstate(children_a)
    mut_plain = probe.bench_mutator_refops(children_a, rounds=15)

    # Break cycles before timing pure owner-thread bulk dealloc!
    for nd in objs_a:
        nd.parent = None
    del children_a
    t_da0 = time.perf_counter_ns()
    del root_a
    del objs_a
    dealloc_plain_ms = (time.perf_counter_ns() - t_da0) / 1e6

    # Case B: lock_newref_with_lock + second-pass try_incref_only + dealloc cost
    root_b, objs_b = _build_doctree(n_nodes, slotted=False)
    children_b = objs_b[1:]
    p_nrwl = _run_on_worker(probe.bench_pin, root_b, 'lock_newref_with_lock')
    rs_nrwl = probe.inspect_refstate(children_b)
    mut_nrwl = probe.bench_mutator_refops(children_b, rounds=15)
    p_try1 = _run_on_worker(probe.bench_pin, root_b, 'try_incref_only')

    for nd in objs_b:
        nd.parent = None
    del children_b
    t_db0 = time.perf_counter_ns()
    del root_b
    del objs_b
    dealloc_nrwl_ms = (time.perf_counter_ns() - t_db0) / 1e6

    # Case C: Uniquely-referenced flat list (refcnt == 1) to isolate _PyObject_IsUniquelyReferenced + dealloc impact.
    flat_a = [_DocNode(f'u{i}') for i in range(100_000)]
    rs_u0 = probe.inspect_refstate(flat_a)
    _run_on_worker(probe.bench_pin, flat_a, 'lock_plain_incref')
    rs_u_plain = probe.inspect_refstate(flat_a)
    t_ua0 = time.perf_counter_ns()
    del flat_a
    dealloc_u_plain_ms = (time.perf_counter_ns() - t_ua0) / 1e6

    flat_b = [_DocNode(f'u{i}') for i in range(100_000)]
    _run_on_worker(probe.bench_pin, flat_b, 'lock_newref_with_lock')
    rs_u_nrwl = probe.inspect_refstate(flat_b)
    t_ub0 = time.perf_counter_ns()
    del flat_b
    dealloc_u_nrwl_ms = (time.perf_counter_ns() - t_ub0) / 1e6

    # Case D: Immutable tuple tree (lock-free even in lock_plain_incref mode!)
    troot, tobjs = _build_tuple_tree(200_000)
    t_stw = _run_on_worker(probe.bench_pin, troot, 'stw')
    t_plain = _run_on_worker(probe.bench_pin, troot, 'lock_plain_incref')
    del troot
    del tobjs

    print(
        f'{"mode":<28} {"visited":>8} {"pins":>8} {"locks":>8} {"failSh0":>8} '
        f'{"ms":>8} {"ns/node":>8}',
    )
    for label, p in (
        ('doctree: stw', p_stw),
        ('doctree: try_incref (fresh)', p_try0),
        ('doctree: lock_plain_incref', p_plain),
        ('doctree: lock_newref_w_lock', p_nrwl),
        ('doctree: try_incref (after)', p_try1),
        ('tuple_tree: stw', t_stw),
        ('tuple_tree: plain_incref', t_plain),
    ):
        print(
            f'{label:<28} {p.visited:>8} {p.pins:>8} {p.locks_taken:>8} '
            f'{p.pin_failed_shared_zero:>8} {p.elapsed_ms:>8.2f} {p.ns_per_visited:>8.1f}',
        )

    print()
    print('--- Owner-Thread Residual State & Performance (doctree non-root + 100k unique-ref list) ---')
    print(
        f'{"stage":<28} {"ownMe":>7} {"uniqRef":>7} {"sh0":>7} {"shMWR":>7} {"shMrg":>7} '
        f'{"refop_ns":>9} {"dealloc_ms":>10}',
    )
    print(
        f'{"doctree baseline":<28} {rs0.owned_by_me:>7} {rs0.uniquely_referenced:>7} '
        f'{rs0.shared_zero:>7} {rs0.shared_maybe_weakref:>7} {rs0.shared_merged:>7} '
        f'{mut0.ns_per_op:>9.2f} {"-":>10}',
    )
    print(
        f'{"doctree lock_plain_incref":<28} {rs_plain.owned_by_me:>7} {rs_plain.uniquely_referenced:>7} '
        f'{rs_plain.shared_zero:>7} {rs_plain.shared_maybe_weakref:>7} {rs_plain.shared_merged:>7} '
        f'{mut_plain.ns_per_op:>9.2f} {dealloc_plain_ms:>10.2f}',
    )
    print(
        f'{"doctree newref_with_lock":<28} {rs_nrwl.owned_by_me:>7} {rs_nrwl.uniquely_referenced:>7} '
        f'{rs_nrwl.shared_zero:>7} {rs_nrwl.shared_maybe_weakref:>7} {rs_nrwl.shared_merged:>7} '
        f'{mut_nrwl.ns_per_op:>9.2f} {dealloc_nrwl_ms:>10.2f}',
    )
    print(
        f'{"unique100k baseline":<28} {rs_u0.owned_by_me:>7} {rs_u0.uniquely_referenced:>7} '
        f'{rs_u0.shared_zero:>7} {rs_u0.shared_maybe_weakref:>7} {rs_u0.shared_merged:>7} '
        f'{"-":>9} {"-":>10}',
    )
    print(
        f'{"unique100k plain_incref":<28} {rs_u_plain.owned_by_me:>7} {rs_u_plain.uniquely_referenced:>7} '
        f'{rs_u_plain.shared_zero:>7} {rs_u_plain.shared_maybe_weakref:>7} {rs_u_plain.shared_merged:>7} '
        f'{"-":>9} {dealloc_u_plain_ms:>10.2f}',
    )
    print(
        f'{"unique100k newref_with_lock":<28} {rs_u_nrwl.owned_by_me:>7} {rs_u_nrwl.uniquely_referenced:>7} '
        f'{rs_u_nrwl.shared_zero:>7} {rs_u_nrwl.shared_maybe_weakref:>7} {rs_u_nrwl.shared_merged:>7} '
        f'{"-":>9} {dealloc_u_nrwl_ms:>10.2f}',
    )
    print()


##
# section 4: QSBR hold & delayed-free backlog


def _run_qsbr() -> None:
    print('=== 4. QSBR Hold Backlog (4 churning mutator threads + 1 collector hold thread) ===')
    gc.collect()
    gc.disable()

    n_mutators = 4
    stop_ev = threading.Event()
    ready = threading.Barrier(n_mutators + 1)
    ops_count = [0] * n_mutators

    # Pre-create shared dicts mutated by workers so dict resizes trigger QSBR-delayed frees!
    shared_dicts: list[dict[int, ta.Any]] = [{} for _ in range(n_mutators)]

    def _mutator(idx: int) -> None:
        d = shared_dicts[idx]
        ready.wait()
        k = 0
        while not stop_ev.is_set():
            # Grow dict across multiple table resizes (each resize uses _PyMem_FreeDelayed under FT!)
            for j in range(128):
                d[k + j] = [k, j]
            d.clear()
            # Also allocate & drop fresh GC objects to churn mimalloc GC pages.
            tmp = [{'a': j, 'b': [j, j + 1]} for j in range(64)]
            k += 128 + (len(tmp) - 64)
            del tmp
            ops_count[idx] += 1

    workers = [threading.Thread(target=_mutator, args=(i,), daemon=True) for i in range(n_mutators)]
    for w in workers:
        w.start()
    ready.wait()
    time.sleep(0.02)

    print(
        f'{"hold_ms":>8} {"actual":>8} {"wr_lag":>8} {"delPages":>9} {"defPgKB":>9} '
        f'{"thrChunks":>10} {"intChunks":>10} {"rss_MB":>8} {"postDelPg":>10}',
    )
    for hold_ms in (0.0, 1.0, 5.0, 10.0, 50.0, 100.0, 200.0):
        # Let queues drain briefly between holds.
        time.sleep(0.03)
        res = probe.qsbr_hold(hold_ms)
        rss_mb = _rss_bytes() / (1024 * 1024)
        time.sleep(0.03)
        post = probe.qsbr_stats(stw=True)
        print(
            f'{hold_ms:>8.1f} {res.hold_ns / 1e6:>8.2f} {res.peak.max_lag:>8} '
            f'{res.peak.delayed_pages:>9} {res.peak.deferred_page_memory / 1024:>9.1f} '
            f'{res.peak.thread_free_chunks:>10} {res.peak.interp_free_chunks:>10} '
            f'{rss_mb:>8.1f} {post.delayed_pages:>10}',
        )

    stop_ev.set()
    for w in workers:
        w.join()
    print(f'Mutator batches completed across {n_mutators} threads: {sum(ops_count):,}')
    print()


##
# entrypoint


def _run_collect_bench() -> None:
    print('=== Layer 2 End-to-End paal.gc.collect() vs Stock gc.collect(2) ===')
    print(f'Interpreter: {probe.interpreter_build_info()}')
    print(
        f'{"workload":<22} {"stockGC":>8} {"stwTot":>8} {"speedup":>7} '
        f'{"stw1_us":>8} {"stw2Swp":>8} {"stw2Ver":>8} {"mark_ms":>8} {"recl_ms":>8} '
        f'{"colAct":>7} {"colStk":>7} {"left":>5}',
    )
    for name in _available_workloads():
        p_stk = subprocess.run(
            [sys.executable, '-m', 'paal.gc.bench', '--collect-mode', 'stock', '--workload', name],
            capture_output=True,
            text=True,
            check=True,
        )
        p_cc = subprocess.run(
            [sys.executable, '-m', 'paal.gc.bench', '--collect-mode', 'concurrent', '--workload', name],
            capture_output=True,
            text=True,
            check=True,
        )
        rs = json.loads(p_stk.stdout)
        rc = json.loads(p_cc.stdout)
        t = rc['timings']
        stock_ms = rs['wall_ns'] / 1e6
        stw1_us = (t['stw1_enter_ns'] + t['stw1_roots_ns'] + t['stw1_exit_ns']) / 1e3
        stw2_swp = t['stw2_sweep_ns'] / 1e6
        stw2_ver = t['stw2_verify_ns'] / 1e6
        stw2_tot = (t['stw2_enter_ns'] + t['stw2_sweep_ns'] + t['stw2_verify_ns'] + t['stw2_exit_ns']) / 1e6
        stw3_tot = (t['stw3_enter_ns'] + t['stw3_verify_ns'] + t['stw3_exit_ns']) / 1e6
        stw_tot = stw1_us / 1e3 + stw2_tot + stw3_tot
        speedup = stock_ms / stw_tot if stw_tot > 0 else 0.0
        print(
            f'{name:<22} {stock_ms:>8.2f} {stw_tot:>8.2f} {speedup:>6.1f}x '
            f'{stw1_us:>8.1f} {stw2_swp:>8.2f} {stw2_ver:>8.2f} '
            f'{t["mark_ns"] / 1e6:>8.2f} {t["reclaim_ns"] / 1e6:>8.2f} '
            f'{rc["collected"]:>7} {rs["collected"]:>7} {rc["leftover"]:>5}',
        )
    print()


def _main() -> None:
    parser = argparse.ArgumentParser(description='Stage 0 / Layer 1 / Layer 2 concurrent-GC measurements')
    parser.add_argument(
        '--section',
        choices=('all', 'symbols', 'stw', 'workloads', 'mark', 'collect', 'pin', 'qsbr'),
        default='all',
    )
    parser.add_argument('--workload', type=str, default=None, help='Run single isolated workload and emit JSON')
    parser.add_argument('--collect-mode', choices=('stock', 'concurrent'), default=None)
    args = parser.parse_args()

    if args.workload is not None:
        if args.collect_mode is not None:
            print(json.dumps(_run_single_collect(args.workload, args.collect_mode)))
        else:
            print(json.dumps(_run_single_workload(args.workload)))
        return

    if args.section in ('all', 'symbols'):
        _run_symbols()
    if args.section in ('all', 'stw'):
        _run_stw()
    if args.section in ('all', 'workloads'):
        _run_workloads()
    if args.section == 'mark':
        _run_mark_only()
    if args.section == 'collect':
        _run_collect_bench()
    if args.section in ('all', 'pin'):
        _run_pin()
    if args.section in ('all', 'qsbr'):
        _run_qsbr()


if __name__ == '__main__':
    _main()
