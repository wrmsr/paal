"""Typed wrappers around the Stage 0 `_rt.gc_*` C++ reconnaissance and measurement probes."""
import collections
import dataclasses as dc
import gc
import sys
import sysconfig
import time
import typing as ta

from .. import _rt


##


class _SampleUserObject:
    """Plain heap-type class used solely to pass CPython's `subtype_traverse` pointer to `_rt.gc_*`."""


def _percentile(sorted_vals: ta.Sequence[int], frac: float) -> float:
    if not sorted_vals:
        return 0.0
    idx = min(len(sorted_vals) - 1, max(0, round((len(sorted_vals) - 1) * frac)))
    return float(sorted_vals[idx])


def interpreter_build_info() -> str:
    cfg = str(sysconfig.get_config_var('CONFIG_ARGS') or '')
    pgo = '--enable-optimizations' in cfg
    lto = '--with-lto' in cfg
    gil = sys._is_gil_enabled()  # noqa: SLF001
    flags = 'PGO+LTO' if (pgo and lto) else ('PGO' if pgo else ('LTO' if lto else 'plain -O3 (no PGO/LTO)'))
    return f'Python {sys.version.split()[0]} (gil_enabled={gil}, {flags})'


##


@dc.dataclass(frozen=True, slots=True)
class StwResult:
    iters: int
    thread_count: int
    stop_ns: tuple[int, ...]
    start_ns: tuple[int, ...]
    total_ns: tuple[int, ...]

    @property
    def stop_p50_us(self) -> float:
        return _percentile(sorted(self.stop_ns), 0.50) / 1000.0

    @property
    def stop_p95_us(self) -> float:
        return _percentile(sorted(self.stop_ns), 0.95) / 1000.0

    @property
    def stop_max_us(self) -> float:
        return (max(self.stop_ns) if self.stop_ns else 0) / 1000.0

    @property
    def total_p50_us(self) -> float:
        return _percentile(sorted(self.total_ns), 0.50) / 1000.0

    @property
    def total_p95_us(self) -> float:
        return _percentile(sorted(self.total_ns), 0.95) / 1000.0

    @property
    def total_max_us(self) -> float:
        return (max(self.total_ns) if self.total_ns else 0) / 1000.0


def measure_stw(iters: int = 20) -> StwResult:
    raw = _rt.gc_measure_stw(iters)
    return StwResult(
        iters=int(raw['iters']),
        thread_count=int(raw['thread_count']),
        stop_ns=tuple(int(x) for x in raw['stop_ns']),
        start_ns=tuple(int(x) for x in raw['start_ns']),
        total_ns=tuple(int(x) for x in raw['total_ns']),
    )


##


@dc.dataclass(frozen=True, slots=True)
class GcSnapshot:
    timings: dict[str, int]
    heap: dict[str, int]
    refstate: dict[str, int]
    marking: dict[str, int]
    stacks: dict[str, int]
    cycles: dict[str, ta.Any]
    all_by_class: dict[str, int]
    marked_by_class: dict[str, int]
    residue_by_class: dict[str, int]
    top_foreign_all: tuple[tuple[str, int, int], ...]
    top_foreign_residue: tuple[tuple[str, int, int], ...]

    @property
    def tracked_active(self) -> int:
        return int(self.heap['tracked_active'])

    @property
    def mark_coverage_pct(self) -> float:
        denom = self.tracked_active - int(self.heap['frozen_count'])
        if denom <= 0:
            return 0.0
        return 100.0 * int(self.marking['marked_total']) / denom

    @property
    def mark_global_pct(self) -> float:
        denom = self.tracked_active - int(self.heap['frozen_count'])
        if denom <= 0:
            return 0.0
        return 100.0 * int(self.marking['marked_global_roots']) / denom

    @property
    def foreign_all_pct(self) -> float:
        if self.tracked_active <= 0:
            return 0.0
        return 100.0 * int(self.all_by_class.get('foreign', 0)) / self.tracked_active

    @property
    def foreign_residue_pct(self) -> float:
        res = int(self.marking['residue_total'])
        if res <= 0:
            return 0.0
        return 100.0 * int(self.residue_by_class.get('foreign', 0)) / res

    @property
    def shared_zero_pct(self) -> float:
        if self.tracked_active <= 0:
            return 0.0
        return 100.0 * int(self.refstate['shared_zero']) / self.tracked_active


def snapshot(*, include_cycles: bool = True, max_foreign: int = 20) -> GcSnapshot:
    raw = _rt.gc_snapshot(_SampleUserObject, collections.deque, include_cycles, max_foreign)
    return GcSnapshot(
        timings=dict(raw['timings']),
        heap=dict(raw['heap']),
        refstate=dict(raw['refstate']),
        marking=dict(raw['marking']),
        stacks=dict(raw['stacks']),
        cycles=dict(raw['cycles']),
        all_by_class=dict(raw['all_by_class']),
        marked_by_class=dict(raw['marked_by_class']),
        residue_by_class=dict(raw['residue_by_class']),
        top_foreign_all=tuple((str(n), int(c), int(e)) for n, c, e in raw['top_foreign_all']),
        top_foreign_residue=tuple((str(n), int(c), int(e)) for n, c, e in raw['top_foreign_residue']),
    )


##


@dc.dataclass(frozen=True, slots=True)
class StockGcTiming:
    generation: int
    collected: int
    uncollectable: int
    wall_ns: int
    callback_ns: int


def measure_stock_gc(generation: int = 2) -> StockGcTiming:
    cb_start = 0
    cb_end = 0
    cb_collected = 0
    cb_uncollectable = 0

    def _cb(phase: str, info: dict[str, int]) -> None:
        nonlocal cb_start, cb_end, cb_collected, cb_uncollectable
        if phase == 'start':
            cb_start = time.perf_counter_ns()
        elif phase == 'stop':
            cb_end = time.perf_counter_ns()
            cb_collected = int(info.get('collected', 0))
            cb_uncollectable = int(info.get('uncollectable', 0))

    gc.callbacks.append(_cb)
    try:
        t0 = time.perf_counter_ns()
        collected = gc.collect(generation)
        t1 = time.perf_counter_ns()
    finally:
        gc.callbacks.remove(_cb)

    return StockGcTiming(
        generation=generation,
        collected=collected,
        uncollectable=cb_uncollectable,
        wall_ns=t1 - t0,
        callback_ns=(cb_end - cb_start) if cb_end > cb_start else (t1 - t0),
    )


##


@dc.dataclass(frozen=True, slots=True)
class PinBenchResult:
    mode: str
    visited: int
    edges_seen: int
    skipped_untracked: int
    skipped_seen: int
    pins: int
    pin_failed_shared_zero: int
    pin_failed_other: int
    locks_taken: int
    qsbr_reports: int
    unsupported_nodes: int
    elapsed_ns: int

    @property
    def elapsed_ms(self) -> float:
        return self.elapsed_ns / 1e6

    @property
    def ns_per_visited(self) -> float:
        return self.elapsed_ns / self.visited if self.visited > 0 else 0.0


def bench_pin(root: ta.Any, mode: str, *, batch_qsbr: int = 64) -> PinBenchResult:
    raw = _rt.gc_bench_pin(root, mode, _SampleUserObject, batch_qsbr)
    return PinBenchResult(
        mode=mode,
        visited=int(raw['visited']),
        edges_seen=int(raw['edges_seen']),
        skipped_untracked=int(raw['skipped_untracked']),
        skipped_seen=int(raw['skipped_seen']),
        pins=int(raw['pins']),
        pin_failed_shared_zero=int(raw['pin_failed_shared_zero']),
        pin_failed_other=int(raw['pin_failed_other']),
        locks_taken=int(raw['locks_taken']),
        qsbr_reports=int(raw['qsbr_reports']),
        unsupported_nodes=int(raw['unsupported_nodes']),
        elapsed_ns=int(raw['elapsed_ns']),
    )


##


@dc.dataclass(frozen=True, slots=True)
class RefStateSummary:
    total: int
    owned_by_me: int
    unowned_tid0: int
    uniquely_referenced: int
    gc_shared_bit: int
    shared_zero: int
    shared_init_nonzero: int
    shared_maybe_weakref: int
    shared_queued: int
    shared_merged: int


def inspect_refstate(objs: list[ta.Any]) -> RefStateSummary:
    raw = _rt.gc_inspect_refstate(objs)
    return RefStateSummary(
        total=int(raw['total']),
        owned_by_me=int(raw['owned_by_me']),
        unowned_tid0=int(raw['unowned_tid0']),
        uniquely_referenced=int(raw['uniquely_referenced']),
        gc_shared_bit=int(raw['gc_shared_bit']),
        shared_zero=int(raw['shared_zero']),
        shared_init_nonzero=int(raw['shared_init_nonzero']),
        shared_maybe_weakref=int(raw['shared_maybe_weakref']),
        shared_queued=int(raw['shared_queued']),
        shared_merged=int(raw['shared_merged']),
    )


@dc.dataclass(frozen=True, slots=True)
class MutatorRefopsResult:
    elapsed_ns: int
    ops: int
    unique_hits: int

    @property
    def ns_per_op(self) -> float:
        return self.elapsed_ns / self.ops if self.ops > 0 else 0.0


def bench_mutator_refops(objs: list[ta.Any], rounds: int = 20) -> MutatorRefopsResult:
    raw = _rt.gc_bench_mutator_refops(objs, rounds)
    return MutatorRefopsResult(
        elapsed_ns=int(raw['elapsed_ns']),
        ops=int(raw['ops']),
        unique_hits=int(raw['unique_hits']),
    )


##


@dc.dataclass(frozen=True, slots=True)
class QsbrStats:
    wr_seq: int
    rd_seq: int
    max_lag: int
    thread_count: int
    attached_threads: int
    offline_threads: int
    deferred_count: int
    deferred_memory: int
    deferred_page_memory: int
    delayed_pages: int
    thread_free_chunks: int
    interp_free_chunks: int


@dc.dataclass(frozen=True, slots=True)
class QsbrHoldResult:
    hold_ns: int
    start_seq: int
    peak: QsbrStats


def qsbr_stats(*, stw: bool = False) -> QsbrStats:
    raw = _rt.gc_qsbr_stats(stw)
    return QsbrStats(
        wr_seq=int(raw['wr_seq']),
        rd_seq=int(raw['rd_seq']),
        max_lag=int(raw['max_lag']),
        thread_count=int(raw['thread_count']),
        attached_threads=int(raw['attached_threads']),
        offline_threads=int(raw['offline_threads']),
        deferred_count=int(raw['deferred_count']),
        deferred_memory=int(raw['deferred_memory']),
        deferred_page_memory=int(raw['deferred_page_memory']),
        delayed_pages=int(raw['delayed_pages']),
        thread_free_chunks=int(raw['thread_free_chunks']),
        interp_free_chunks=int(raw['interp_free_chunks']),
    )


def qsbr_hold(hold_ms: float) -> QsbrHoldResult:
    raw = _rt.gc_qsbr_hold(hold_ms)
    return QsbrHoldResult(
        hold_ns=int(raw['hold_ns']),
        start_seq=int(raw['start_seq']),
        peak=QsbrStats(
            wr_seq=int(raw['wr_seq']),
            rd_seq=int(raw['rd_seq']),
            max_lag=int(raw['max_lag']),
            thread_count=int(raw['thread_count']),
            attached_threads=int(raw['attached_threads']),
            offline_threads=int(raw['offline_threads']),
            deferred_count=int(raw['deferred_count']),
            deferred_memory=int(raw['deferred_memory']),
            deferred_page_memory=int(raw['deferred_page_memory']),
            delayed_pages=int(raw['delayed_pages']),
            thread_free_chunks=int(raw['thread_free_chunks']),
            interp_free_chunks=int(raw['interp_free_chunks']),
        ),
    )


def symbol_recon() -> dict[str, int]:
    return {str(k): int(v) for k, v in _rt.gc_symbol_recon().items()}


##


@dc.dataclass(frozen=True, slots=True)
class ConcurrentMarkResult:
    timings: dict[str, int]
    stats: dict[str, int]
    bitmap: dict[str, int]
    sweep: dict[str, ta.Any] | None = None

    @property
    def stw1_total_us(self) -> float:
        t = self.timings
        return (t['stw1_enter_ns'] + t['stw1_roots_ns'] + t['stw1_exit_ns']) / 1000.0

    @property
    def mark_ms(self) -> float:
        return self.timings['mark_ns'] / 1e6

    @property
    def stw2_total_ms(self) -> float:
        t = self.timings
        return (t['stw2_enter_ns'] + t['stw2_sweep_ns'] + t['stw2_exit_ns']) / 1e6

    @property
    def ns_per_visited(self) -> float:
        v = self.stats['visited']
        return self.timings['mark_ns'] / v if v > 0 else 0.0

    @property
    def sweep_mark_pct(self) -> float:
        if self.sweep is None:
            return 0.0
        denom = int(self.sweep['tracked']) - int(self.sweep['frozen'])
        if denom <= 0:
            return 0.0
        return 100.0 * int(self.sweep['marked']) / denom


def concurrent_mark(
        root: ta.Any = None,
        *,
        batch_qsbr: int = 64,
        verify_stw: bool = False,
) -> ConcurrentMarkResult:
    raw = _rt.gc_concurrent_mark(root, _SampleUserObject, collections.deque, batch_qsbr, verify_stw)
    sweep_raw = raw.get('sweep')
    return ConcurrentMarkResult(
        timings=dict(raw['timings']),
        stats=dict(raw['stats']),
        bitmap=dict(raw['bitmap']),
        sweep=dict(sweep_raw) if sweep_raw is not None else None,
    )


##


@dc.dataclass(frozen=True, slots=True)
class CollectResult:
    collected: int
    uncollectable: int
    finalizers_run: int
    resurrected: int
    weakref_callbacks_run: int
    used_abandoned_path: bool
    reentrant_skipped: bool
    timings: dict[str, int]
    stats: dict[str, int]

    @property
    def stw1_us(self) -> float:
        t = self.timings
        return (t.get('stw1_enter_ns', 0) + t.get('stw1_roots_ns', 0) + t.get('stw1_exit_ns', 0)) / 1000.0

    @property
    def mark_ms(self) -> float:
        return self.timings.get('mark_ns', 0) / 1e6

    @property
    def stw2_sweep_ms(self) -> float:
        return self.timings.get('stw2_sweep_ns', 0) / 1e6

    @property
    def stw2_verify_ms(self) -> float:
        return self.timings.get('stw2_verify_ns', 0) / 1e6

    @property
    def stw2_total_ms(self) -> float:
        t = self.timings
        return (
            t.get('stw2_enter_ns', 0)
            + t.get('stw2_sweep_ns', 0)
            + t.get('stw2_verify_ns', 0)
            + t.get('stw2_exit_ns', 0)
        ) / 1e6

    @property
    def stw3_total_ms(self) -> float:
        t = self.timings
        return (t.get('stw3_enter_ns', 0) + t.get('stw3_verify_ns', 0) + t.get('stw3_exit_ns', 0)) / 1e6

    @property
    def total_stw_ms(self) -> float:
        return self.stw1_us / 1000.0 + self.stw2_total_ms + self.stw3_total_ms

    @property
    def reclaim_ms(self) -> float:
        return self.timings.get('reclaim_ns', 0) / 1e6


AbandonedPolicy: ta.TypeAlias = ta.Literal['fallback', 'active_only']

_ABANDONED_MODES: ta.Mapping[AbandonedPolicy, int] = {
    'fallback': 0,
    'active_only': 1,
}


def collect(
        *,
        batch_qsbr: int = 64,
        abandoned: AbandonedPolicy = 'fallback',
        force_fallback: bool = False,
) -> CollectResult:
    """
    Run Layer 2 concurrent cycle collection.

    `abandoned` controls behavior when arena-backed abandoned mimalloc segments from exited threads exist (segments on
    `abandoned_os_list` are always walked directly inside STW #2):
    - `'fallback'` (default): delegate to stock `gc.collect(2)` for 100% cycle-collection parity without releasing STW
      between heap sweep and verification.
    - `'active_only'`: stay on PAAL's single-STW path over active heaps + `abandoned_os_list` only (100% memory-safe;
      any active-heap object referenced from an unvisited abandoned segment keeps `gc_refs >= 1` and is spared).
    """

    if abandoned not in _ABANDONED_MODES:
        raise ValueError(f'unknown abandoned policy: {abandoned!r} (expected "fallback" or "active_only")')
    mode = 2 if force_fallback else _ABANDONED_MODES[abandoned]
    raw = _rt.gc_collect(_SampleUserObject, collections.deque, batch_qsbr, mode)
    return CollectResult(
        collected=int(raw['collected']),
        uncollectable=int(raw['uncollectable']),
        finalizers_run=int(raw['finalizers_run']),
        resurrected=int(raw['resurrected']),
        weakref_callbacks_run=int(raw['weakref_callbacks_run']),
        used_abandoned_path=bool(raw['used_abandoned_path']),
        reentrant_skipped=bool(raw['reentrant_skipped']),
        timings=dict(raw['timings']),
        stats=dict(raw['stats']),
    )
