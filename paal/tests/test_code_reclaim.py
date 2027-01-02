"""
End-to-end tests for Stages 1-4 code-memory reclamation, reuse, Design A zero-STW safety,
opt-in budget eviction / hard-cap compile pause (OFF by default), and HIR Vault relocation.
"""
import gc
import json
import os
import subprocess
import sys
import tempfile
import threading
import time
import typing as ta
import weakref

import pytest

from .. import _rt
from .. import api
from .. import cli
from ..config import CodeReclaimConfig
from ..testing import drive_to_optimized
from ..testing import jit_session
from ..testing import native_backend
from ..testing import wait_jit_idle


##


_BUILD_INFO = _rt.get_build_info()
_SAN = bool(_BUILD_INFO['tsan'] or _BUILD_INFO['asan'] or _BUILD_INFO.get('ubsan'))
_WAIT_S = 180.0 if _SAN else 30.0


def _require_native() -> None:
    if not native_backend():
        pytest.skip('no native backend for this arch')


def _drain_reclaim(*, timeout: float = 5.0) -> dict[str, int]:
    """
    Wait for background compiles to settle and poll Design A reclamation until `pending == 0` (or `timeout`),
    giving recently-joined threads and idle worker threads time to cross a CPython QSBR quiescent state.
    """

    deadline = time.monotonic() + timeout
    wait_jit_idle(timeout=timeout)
    rec = api.reclaim_code_memory(force_poll=True)
    while rec['pending'] != 0 and time.monotonic() < deadline:
        wait_jit_idle(timeout=max(0.1, deadline - time.monotonic()))
        time.sleep(0.01)
        rec = api.reclaim_code_memory(force_poll=True)
    return rec


# Keep `_drain_reclaim` interpreted so it can never compile/tier-up and pin its own frame while polling reclamation.
_rt.disable_code(_drain_reclaim.__code__)


def _flush_live_code() -> None:
    """Evict and reap leftover live/prior-engine code from earlier tests in this xdist worker."""

    with jit_session(
        threshold=100,
        engine='hir',
        reclaim=CodeReclaimConfig(max_code_bytes=1, high_watermark_bytes=1, low_watermark_bytes=1, evict_idle_s=3600.0),
    ):
        # First forced sweep clears Pass-0 dead/prior-engine entries and arms probes on leftover live hir code;
        # second forced sweep evicts those armed leftover entries too.
        _rt.sweep_code_cache(force=True)
        _rt.sweep_code_cache(force=True)
    gc.collect()
    api.reclaim_code_memory(force_poll=True)


# Keep `_flush_live_code` interpreted so it does not leave itself in the live budget.
_rt.disable_code(_flush_live_code.__code__)


def test_default_code_budget_and_background_reclaim_are_disabled() -> None:
    _require_native()
    ns: dict[str, ta.Any] = {}
    exec(
        'def default_hot(n):\n'
        '    s = 0\n'
        '    for i in range(n):\n'
        '        s += i * 5 + 2\n'
        '    return s\n',
        ns,
    )
    fn = ns['default_hot']

    before = api.code_arena_stats()
    with jit_session(threshold=2, engine='hir'):
        st = api.code_arena_stats()
        budget = st['budget']
        assert budget['max_code_bytes'] == 0
        assert budget['high_watermark_bytes'] == 0
        assert budget['low_watermark_bytes'] == 0
        assert budget['compile_paused'] is False
        assert budget['evictions'] == before['budget']['evictions']
        # Calling sweep_code_cache with budget disabled must be a safe no-op.
        assert _rt.sweep_code_cache(force=True) == []

        # Tier up from hir_first -> hir: Tier-1 is retired onto the queue, and TLS tracking stays active,
        # but background reaping must NOT sweep or reap it while reclaim_code defaults to False.
        md = drive_to_optimized(fn, 20)
        assert md.get('kind') == 'hir'
        assert fn(20) == sum(i * 5 + 2 for i in range(20))
        wait_jit_idle()
        time.sleep(0.35)
        mid = api.code_arena_stats()
        assert mid['reclamation']['total_retired'] > before['reclamation']['total_retired']
        assert mid['reclamation']['retired_pending'] >= 1
        assert mid['reclamation']['sweeps'] == before['reclamation']['sweeps']
        assert mid['reclamation']['total_reaped'] == before['reclamation']['total_reaped']

    # Even shutdown() must not reap when background reaping was left off by default.
    after_shutdown = api.code_arena_stats()
    assert after_shutdown['reclamation']['sweeps'] == before['reclamation']['sweeps']
    assert after_shutdown['reclamation']['total_reaped'] == before['reclamation']['total_reaped']

    # Explicitly calling reclaim_code_memory() still works on demand.
    rec = api.reclaim_code_memory(force_poll=True)
    assert rec['pending'] == 0
    assert api.code_arena_stats()['reclamation']['total_reaped'] > before['reclamation']['total_reaped']


def test_opt_in_background_reclaim_reaps_automatically() -> None:
    _require_native()
    with pytest.raises(ValueError, match=r'reclaim\.enabled'):
        api.install(reclaim=CodeReclaimConfig(enabled=False, max_code_bytes=1024 * 1024))

    ns: dict[str, ta.Any] = {}
    exec(
        'def bg_hot(n):\n'
        '    s = 0\n'
        '    for i in range(n):\n'
        '        s += i * 7 + 3\n'
        '    return s\n',
        ns,
    )
    fn = ns['bg_hot']

    api.reclaim_code_memory(force_poll=True)
    before = api.code_arena_stats()
    with jit_session(threshold=2, engine='hir', reclaim=CodeReclaimConfig(enabled=True)):
        md = drive_to_optimized(fn, 20)
        assert md.get('kind') == 'hir'
        assert fn(20) == sum(i * 7 + 3 for i in range(20))
        wait_jit_idle()
        deadline = time.monotonic() + 5.0
        while time.monotonic() < deadline:
            cur = api.code_arena_stats()
            if (
                cur['reclamation']['retired_pending'] == 0 and
                cur['reclamation']['total_reaped'] > before['reclamation']['total_reaped']
            ):
                break
            time.sleep(0.02)
        after = api.code_arena_stats()
        assert after['reclamation']['retired_pending'] == 0
        assert after['reclamation']['sweeps'] > before['reclamation']['sweeps']
        assert after['reclamation']['total_reaped'] > before['reclamation']['total_reaped']
        assert after['budget']['max_code_bytes'] == 0
        assert after['budget']['evictions'] == before['budget']['evictions']


def test_tier_up_reclaims_transient_code_and_metadata() -> None:
    _require_native()
    ns: dict[str, ta.Any] = {}
    exec(
        'def hot_sum(n):\n'
        '    s = 0\n'
        '    for i in range(n):\n'
        '        s += i * 3 + 1\n'
        '    return s\n',
        ns,
    )
    fn = ns['hot_sum']
    with jit_session(threshold=2, engine='hir'):
        before = api.code_arena_stats()
        md = drive_to_optimized(fn, 20)
        assert md.get('kind') == 'hir'
        assert fn(20) == sum(i * 3 + 1 for i in range(20))

        # Reclaim retired Tier-1 code and verify both stats and monotonic per-code retired counter.
        rec = _drain_reclaim()
        after = api.code_arena_stats()
        assert rec['pending'] == 0
        assert after['reclamation']['total_retired'] > before['reclamation']['total_retired']
        assert after['reclamation']['total_reaped'] > before['reclamation']['total_reaped']
        assert after['reclamation']['total_reaped_code_bytes'] > before['reclamation']['total_reaped_code_bytes']
        assert after['pools']['transient']['allocs'] > before['pools']['transient']['allocs']
        assert after['pools']['transient']['frees'] > before['pools']['transient']['frees']
        assert after['pools']['optimized']['allocs'] > before['pools']['optimized']['allocs']

        cs = api.get_code_state(fn)
        assert cs['state'] == 'READY'
        assert cs['has_code'] is True
        assert cs['retired'] >= 1
        assert cs['code_bytes'] > 0


def test_reclamation_releases_pinned_objects_and_deopt_tables() -> None:
    _require_native()

    class _PinTarget:
        def __init__(self, v: int) -> None:
            self.v = v

    def _make_helper(v: int) -> ta.Callable[[int], int]:
        box = _PinTarget(v)

        def _h(x: int) -> int:
            return x + box.v

        return _h

    ns: dict[str, ta.Any] = {'helper': _make_helper(10)}
    exec(
        'def read_g(x):\n'
        '    return helper(x)\n',
        ns,
    )
    fn = ns['read_g']
    weak_old = weakref.ref(ns['helper'])

    with jit_session(threshold=2, engine='hir'):
        md1 = drive_to_optimized(fn, 5)
        assert md1.get('kind') == 'hir'
        del md1  # drop test's local ref to v1's metadata so only the runtime's retirement queue holds it
        assert fn(5) == 15

        # Replace the watched global function `helper`: invalidates DepSet & GuardGlobal, forcing a recompile
        # whose retirement must release the old compile's keepalive tuple and pinned reference to `old_helper`!
        retired_before = api.get_code_state(fn)['retired']
        ns['helper'] = _make_helper(99)
        for _ in range(40):
            assert fn(5) == 104
            wait_jit_idle()
            if api.get_code_state(fn)['retired'] > retired_before:
                break
        assert api.get_code_state(fn)['retired'] > retired_before

        # Run Design A reclamation + GC: the old compile's keepalive tuple & pins must be released!
        for _ in range(5):
            api.reclaim_code_memory(force_poll=True)
            gc.collect()
            if weak_old() is None:
                break
        assert weak_old() is None, 'retired compile still pinned old global function!'
        assert api.code_arena_stats()['reclamation']['total_reaped_deopt_bytes'] > 0


def test_active_frame_pins_retired_code_until_return_under_poison() -> None:
    """
    Design A crown-jewel safety test: keep v1 of a compiled function live on a thread's call stack while v2
    supersedes and retires v1 under trap-byte poisoning. Verify v1 stays pinned while active, returns cleanly
    with zero UAF/SIGTRAP, and is reaped immediately once it exits.
    """

    _require_native()
    prev_poison = _rt.set_poison_freed_code(True)
    try:
        ns: dict[str, ta.Any] = {}
        exec(
            'def get_bonus():\n'
            '    return 7\n'
            '\n'
            'def blocking_fn(ev_in, ev_go, x):\n'
            '    b = get_bonus()\n'
            '    if ev_in is not None:\n'
            '        ev_in.set()\n'
            f'        ev_go.wait({_WAIT_S})\n'
            '    return x + b\n',
            ns,
        )
        fn = ns['blocking_fn']
        with jit_session(threshold=2, engine='hir', reclaim=CodeReclaimConfig(enabled=True)):
            drive_to_optimized(ns['get_bonus'])
            ev_warm = threading.Event()
            ev_warm.set()
            # Warm both branches so `if ev_in is not None:` is compiled natively (not pruned as a cold Leave).
            drive_to_optimized(fn, ev_warm, ev_warm, 10)
            md1 = drive_to_optimized(fn, None, None, 10)
            assert md1.get('kind') == 'hir'
            deopts_before = api.get_code_state(fn)['deopts']
            assert fn(None, None, 10) == 17
            assert fn(ev_warm, ev_warm, 10) == 17
            assert api.get_code_state(fn)['deopts'] == deopts_before
            rec0 = _drain_reclaim()
            assert rec0['pending'] == 0
            assert api.code_arena_stats()['reclamation']['retired_pending'] == 0

            ev_in = threading.Event()
            ev_go = threading.Event()
            out: list[int] = []

            def _runner() -> None:
                # Warm this worker thread's TLBC for `blocking_fn` so the blocking call executes v1's native code.
                fn(None, None, 0)
                out.append(fn(ev_in, ev_go, 100))

            t = threading.Thread(target=_runner)
            t.start()
            try:
                assert ev_in.wait(_WAIT_S), 'worker thread never entered native blocking_fn v1'
                # Let worker settle inside C `ev_go.wait` (thread detached -> QSBR passes immediately!).
                time.sleep(0.05)

                # Replace `get_bonus` to invalidate blocking_fn v1's DepSet and compile v2 while v1 is STILL on stack!
                retired_before = api.get_code_state(fn)['retired']
                exec('def get_bonus():\n    return 1000\n', ns)
                for _ in range(50):
                    assert fn(None, None, 1) == 1001
                    wait_jit_idle()
                    st = api.get_code_state(fn)
                    if st['retired'] > retired_before and st['state'] == 'READY':
                        break
                st = api.get_code_state(fn)
                assert st['retired'] > retired_before and st['state'] == 'READY'
                assert t.is_alive(), 'worker thread exited before v2 finished compiling'

                # Multiple aggressive sweeps MUST NOT reap v1 while `t` is inside v1!
                for _ in range(5):
                    rec = api.reclaim_code_memory(force_poll=True)
                    assert rec['pending'] >= 1, 'v1 was prematurely reaped while active on stack!'

                reaped_while_active = api.code_arena_stats()['reclamation']['total_reaped']
            finally:
                # Release v1: if v1 had been freed/poisoned, returning into v1 would SIGTRAP or corrupt!
                ev_go.set()
                t.join(timeout=_WAIT_S)
            assert not t.is_alive()
            assert out == [107]

            # Now v1 is off the stack -> sweeping once `t` and workers pass QSBR MUST reap v1!
            rec_after = _drain_reclaim()
            assert rec_after['pending'] == 0
            assert api.code_arena_stats()['reclamation']['total_reaped'] > reaped_while_active
    finally:
        _rt.set_poison_freed_code(prev_poison)


def test_deep_recursion_grows_tcs_slots_under_poison() -> None:
    """Exceed `TCS_INLINE_CAP` (256) active framed native entries while triggering a mid-stack recompile."""

    _require_native()
    prev_poison = _rt.set_poison_freed_code(True)
    old_limit = sys.getrecursionlimit()
    try:
        sys.setrecursionlimit(max(old_limit, 2000))
        ns: dict[str, ta.Any] = {}
        exec(
            'def get_scale():\n'
            '    return 1\n'
            '\n'
            # 8 positional parameters exceed `FRAMELESS_MAX_ARGS` (7) so `rec_wait` stays framed with a direct
            # entry (`_emit_tcs_push_code` -> `tcs_grow_slots`), rather than bypassing `tcs->slots` via frameless.
            'def rec_wait(n, ev_in, ev_go, a, b, c, d, e):\n'
            '    s = get_scale()\n'
            '    if n <= 0:\n'
            '        if ev_in is not None:\n'
            '            ev_in.set()\n'
            f'            ev_go.wait({_WAIT_S})\n'
            '        return 0\n'
            '    return s + rec_wait(n - 1, ev_in, ev_go, a, b, c, d, e)\n',
            ns,
        )
        rw = ns['rec_wait']
        with jit_session(threshold=2, engine='hir'):
            drive_to_optimized(ns['get_scale'])
            ev_warm = threading.Event()
            ev_warm.set()
            # Warm both branches so `if ev_in is not None:` compiles natively without a cold Leave or self-splicing.
            drive_to_optimized(rw, 5, ev_warm, ev_warm, 0, 0, 0, 0, 0)
            md = drive_to_optimized(rw, 5, None, None, 0, 0, 0, 0, 0)
            assert md.get('kind') == 'hir'
            assert md.get('frameless_offset') is None
            assert api.get_code_state(rw)['direct'] is True
            deopts_before = api.get_code_state(rw)['deopts']

            # Recurse 320 levels deep (> 256 inline cap) through framed direct-entry stubs on the main thread.
            assert rw(320, None, None, 0, 0, 0, 0, 0) == 320
            assert rw(5, ev_warm, ev_warm, 0, 0, 0, 0, 0) == 5
            assert api.get_code_state(rw)['deopts'] == deopts_before
            assert _drain_reclaim()['pending'] == 0

            # Now trigger a recompile via dep invalidation while > 256 framed v1 entries are active on stack!
            ev_in = threading.Event()
            ev_go = threading.Event()
            res_box: list[int] = []

            def _runner() -> None:
                # Warm this worker thread's TLBC for `rec_wait` so the 300-deep recursion executes v1 natively.
                rw(1, None, None, 0, 0, 0, 0, 0)
                res_box.append(rw(300, ev_in, ev_go, 0, 0, 0, 0, 0))

            t = threading.Thread(target=_runner)
            t.start()
            try:
                assert ev_in.wait(_WAIT_S)
                time.sleep(0.05)
                assert api.code_arena_stats()['reclamation']['active_frames'] > 256

                # Replace `get_scale` AFTER `t` is blocked on 300+ v1 frames so v1's DepSet invalidates mid-stack.
                retired_before = api.get_code_state(rw)['retired']
                exec('def get_scale():\n    return 2\n', ns)
                for _ in range(40):
                    assert rw(3, None, None, 0, 0, 0, 0, 0) == 6
                    wait_jit_idle()
                    st = api.get_code_state(rw)
                    if st['retired'] > retired_before and st['state'] == 'READY':
                        break
                st = api.get_code_state(rw)
                assert st['retired'] > retired_before and st['state'] == 'READY'
                assert t.is_alive(), 'worker thread exited before rec_wait v2 finished compiling'

                # Multiple aggressive sweeps MUST NOT reap v1 while `t`'s grown `tcs->slots` pins it!
                for _ in range(5):
                    rec = api.reclaim_code_memory(force_poll=True)
                    assert rec['pending'] >= 1, 'v1 was prematurely reaped while active on grown TCS stack!'
                reaped_while_active = api.code_arena_stats()['reclamation']['total_reaped']
            finally:
                ev_go.set()
                t.join(timeout=_WAIT_S)
            assert not t.is_alive()
            assert res_box == [300]
            assert _drain_reclaim()['pending'] == 0
            assert api.code_arena_stats()['reclamation']['total_reaped'] > reaped_while_active
    finally:
        sys.setrecursionlimit(old_limit)
        _rt.set_poison_freed_code(prev_poison)


def test_frameless_and_generators_concurrent_reclaim_under_poison() -> None:
    """
    Multithreaded stress under trap-byte poisoning covering framed->frameless calls (`CallKnown`, `CallBound`,
    `sorted(key=...)`, `map`), frameless->frameless chains, generators, `yield from`, and `sum(gen)` while
    concurrently invalidating dependencies and sweeping code memory.
    """

    _require_native()
    prev_poison = _rt.set_poison_freed_code(True)
    try:
        ns: dict[str, ta.Any] = {'K': 1}
        exec(
            'def leaf(x):\n'
            '    return x * 2 + K\n'
            '\n'
            'def mid(x):\n'
            '    return leaf(x) + leaf(x + 1)\n'
            '\n'
            'def outer_fl(xs):\n'
            '    t = 0\n'
            '    for x in xs:\n'
            '        t += mid(x)\n'
            '    return t + sum(sorted(xs, key=leaf))\n'
            '\n'
            'def inner_gen(n):\n'
            '    k = K\n'
            '    for i in range(n):\n'
            '        yield i + k\n'
            '\n'
            'def deleg_gen(n):\n'
            '    yield from inner_gen(n)\n'
            '\n'
            'def drive_gens(n):\n'
            '    s1 = sum(inner_gen(n))\n'
            '    s2 = 0\n'
            '    for v in deleg_gen(n):\n'
            '        s2 += v\n'
            '    return s1 + s2\n',
            ns,
        )
        outer_fl = ns['outer_fl']
        drive_gens = ns['drive_gens']
        xs = list(range(16))

        before_reaped = api.code_arena_stats()['reclamation']['total_reaped']
        with jit_session(threshold=2, engine='hir', reclaim=CodeReclaimConfig(enabled=True)):
            drive_to_optimized(ns['leaf'], 3)
            drive_to_optimized(ns['mid'], 3)
            drive_to_optimized(outer_fl, xs)
            drive_to_optimized(drive_gens, 12)

            stop = threading.Event()
            errors: list[BaseException] = []

            def _worker(tid: int) -> None:
                try:
                    while not stop.is_set():
                        r1 = outer_fl(xs)
                        r2 = drive_gens(12)
                        assert isinstance(r1, int) and r1 > 0
                        assert isinstance(r2, int) and r2 > 0
                except BaseException as exc:  # noqa: BLE001
                    errors.append(exc)

            def _churn() -> None:
                try:
                    for step in range(1, 9):
                        ns['K'] = step
                        time.sleep(0.03)
                        api.reclaim_code_memory(force_poll=True)
                except BaseException as exc:  # noqa: BLE001
                    errors.append(exc)
                finally:
                    stop.set()

            workers = [threading.Thread(target=_worker, args=(i,)) for i in range(4)]
            churner = threading.Thread(target=_churn)
            for w in workers:
                w.start()
            churner.start()
            churner.join(timeout=30.0)
            stop.set()
            for w in workers:
                w.join(timeout=30.0)
            assert not errors, errors

            rec = _drain_reclaim()
            assert rec['pending'] == 0
            assert api.code_arena_stats()['reclamation']['total_reaped'] > before_reaped
    finally:
        _rt.set_poison_freed_code(prev_poison)


def test_thread_churn_recycles_tcs_cleanly() -> None:
    _require_native()
    ns: dict[str, ta.Any] = {}
    exec('def sq(x):\n    return x * x + 1\n', ns)
    fn = ns['sq']
    with jit_session(threshold=2):
        drive_to_optimized(fn, 7)

        def _work() -> None:
            for i in range(20):
                assert fn(i) == i * i + 1

        for _ in range(32):
            t = threading.Thread(target=_work)
            t.start()
            t.join(timeout=10.0)
        api.reclaim_code_memory(force_poll=True)
        # Dead ThreadCodeState entries must have been unlinked on exit (only live threads remain).
        assert api.code_arena_stats()['reclamation']['tracked_threads'] <= 8


def test_stage3_opt_in_eviction_clock_second_chance_and_recompile() -> None:
    _require_native()
    ns: dict[str, ta.Any] = {}
    fns: list[ta.Callable[[int], int]] = []
    for i in range(12):
        src = (
            f'def f_{i}(n):\n'
            f'    t = {i}\n'
            f'    for j in range(n):\n'
            f'        t += (j * {i + 1}) ^ (j >> 1)\n'
            f'    return t\n'
        )
        exec(src, ns)
        fns.append(ns[f'f_{i}'])

    # Flush stale prior-engine Pass-0 entries and leftover live hir entries from earlier tests in this worker so
    # Sweep #1 does not drop `active` below `high_watermark_bytes` before Sweep #2 runs, and Sweep #2 reaches `fns`.
    _flush_live_code()

    with jit_session(threshold=2, engine='hir'):
        for fn in fns:
            md = drive_to_optimized(fn, 10)
            assert md.get('kind') == 'hir'

        budget = api.code_arena_stats()['budget']
        live_bytes = budget['active_code_bytes'] + budget['active_deopt_bytes']
        assert live_bytes > 0

        # Opt into a tight budget whose high watermark is well below current live code, with 1 ms idle threshold.
        bcfg = _rt.set_code_budget(
            max_code_bytes=max(4096, live_bytes * 2),
            high_watermark_bytes=max(1024, live_bytes // 4),
            low_watermark_bytes=max(512, live_bytes // 8),
            evict_idle_ns=1_000_000,
        )
        assert bcfg['max_code_bytes'] > 0

        # Sweep #1 arms the clock probe on optimized functions (no evictions yet on optimized functions).
        ev1 = _rt.sweep_code_cache()
        assert isinstance(ev1, list)

        # Call ONLY fns[0] and fns[1] -> they earn their second chance!
        hot0, hot1 = fns[0], fns[1]
        assert hot0(10) == sum((j * 1) ^ (j >> 1) for j in range(10))
        assert hot1(10) == 1 + sum((j * 2) ^ (j >> 1) for j in range(10))

        # Wait past evict_idle_ns (1 ms) and run Sweep #2 -> cold functions evicted, hot0/hot1 preserved!
        time.sleep(0.01)
        ev2 = _rt.sweep_code_cache()
        assert len(ev2) > 0, f'expected cold functions to be evicted; stats={api.code_arena_stats()}'
        assert not any(c is hot0.__code__ for c in ev2)
        assert not any(c is hot1.__code__ for c in ev2)
        assert api.get_code_state(hot0)['has_code'] is True
        assert api.get_code_state(hot1)['has_code'] is True

        # Evicted cold functions must have returned to COUNTING with has_code=False, yet still work and recompile!
        evicted_fn = next(fn for fn in fns[2:] if fn.__code__ in ev2)
        assert api.get_code_state(evicted_fn)['state'] == 'COUNTING'
        assert api.get_code_state(evicted_fn)['has_code'] is False

        # Disable budget and verify the evicted function transparently recompiles when hot again!
        _rt.set_code_budget(max_code_bytes=0)
        md_re = drive_to_optimized(evicted_fn, 10)
        assert md_re.get('kind') == 'hir'
        assert api.get_code_state(evicted_fn)['has_code'] is True


def test_stage3_hard_cap_pauses_and_resumes_compilation() -> None:
    _require_native()
    ns: dict[str, ta.Any] = {}
    exec('def first_fn(x):\n    return x * 3 + 5\n', ns)
    exec('def late_fn(x):\n    return x * 7 + 11\n', ns)
    first_fn = ns['first_fn']
    late_fn = ns['late_fn']

    # Flush any stale prior-engine (e.g. rote) or leftover live entries from earlier tests in this worker before
    # measuring `base_b`, so background sweeping during the test cannot unexpectedly drop `active` below `cap_b`.
    _flush_live_code()
    base_b = (
        api.code_arena_stats()['budget']['active_code_bytes'] +
        api.code_arena_stats()['budget']['active_deopt_bytes']
    )
    cap_b = base_b + 256
    with jit_session(
        threshold=2,
        engine='hir',
        reclaim=CodeReclaimConfig(
            max_code_bytes=cap_b,
            high_watermark_bytes=base_b + 128,
            low_watermark_bytes=base_b + 64,
            evict_idle_s=3600.0,
        ),
    ):
        assert api.code_arena_stats()['budget']['max_code_bytes'] == cap_b
        assert api.code_arena_stats()['budget']['compile_paused'] is False
        # Compile `first_fn` so active bytes exceed `cap_b` -> compile_paused flips True!
        for _ in range(15):
            assert first_fn(4) == 17
        wait_jit_idle()
        assert api.get_code_state(first_fn)['has_code'] is True
        assert api.code_arena_stats()['budget']['compile_paused'] is True

        # While paused at the hard cap, `late_fn` runs cleanly in the interpreter and does NOT compile!
        for i in range(50):
            assert late_fn(i) == i * 7 + 11
        wait_jit_idle()
        assert api.get_code_state(late_fn)['state'] == 'COUNTING'
        assert api.get_code_state(late_fn)['has_code'] is False

        # Disabling the cap resumes compilation immediately!
        _rt.set_code_budget(max_code_bytes=0)
        assert api.code_arena_stats()['budget']['compile_paused'] is False
        md = drive_to_optimized(late_fn, 4)
        assert md.get('kind') == 'hir'
        assert late_fn(4) == 39


def test_stage3_fresh_engine_switch_retires_stale_budget_bytes() -> None:
    """
    Switching engines (`fresh=True`, e.g. `rote` -> `hir`) must unlink superseded code from the Stage 3
    live-code budget when touched or swept, so stale bytes cannot permanently lock `compile_paused=True`.
    """

    _require_native()
    keep: list[ta.Callable[[int], int]] = []
    with jit_session(threshold=1, engine='rote'):
        for i in range(80):
            ns: dict[str, ta.Any] = {}
            exec(
                f'def rfn_{i}(x):\n'
                '    s = 0\n'
                '    for j in range(x):\n'
                f'        s += j * {i + 1}\n'
                '    return s\n',
                ns,
            )
            fn = ns[f'rfn_{i}']
            keep.append(fn)
            for _ in range(3):
                fn(5)
            wait_jit_idle()
            b = api.code_arena_stats()['budget']
            if b['active_code_bytes'] + b['active_deopt_bytes'] >= 280 * 1024:
                break

    # Touch half the rote functions once in a fresh hir session without recompiling them, leaving the other half
    # untouched with `generation < reuse_from`: neither set may pin budget bytes in a tight-budget hir session.
    with jit_session(threshold=100, engine='hir'):
        for fn in keep[:len(keep) // 2]:
            fn(1)

    target_ns: dict[str, ta.Any] = {}
    exec('def target_after_rote(n):\n    return sum(range(n))\n', target_ns)
    target_fn = target_ns['target_after_rote']

    reclaim_cfg = CodeReclaimConfig(
        enabled=True,
        max_code_bytes=256 * 1024,
        high_watermark_bytes=192 * 1024,
        low_watermark_bytes=128 * 1024,
        evict_idle_s=0.05,
    )
    with jit_session(threshold=2, engine='hir', reclaim=reclaim_cfg):
        md = drive_to_optimized(target_fn, 10)
        assert md.get('kind') == 'hir'
        assert target_fn(10) == 45
        assert api.code_arena_stats()['budget']['compile_paused'] is False


_VAULT_MOD_SRC = """
def leaf(x):
    return x * 3 + 1

def caller_fl(xs):
    t = 0
    for x in xs:
        t += leaf(x)
    return t + sum(sorted(xs, key=leaf))

def gen_fn(n):
    for i in range(n):
        yield i * 2

def drive_gen(n):
    return sum(gen_fn(n))
"""


_VAULT_SUBPROC = r"""
import json, sys
sys.path.insert(0, sys.argv[3])
import _vault_reclaim_mod as m
import paal
from paal import _rt
from paal.hir.vault import CacheConfig, register_engine
from paal.testing import drive_to_optimized, wait_jit_idle

cache_dir = sys.argv[1]
phase = sys.argv[2]

cfg = CacheConfig(cache_dir=cache_dir)
eng = register_engine(name='hir-vault-reclaim-test', config=cfg)
prev_p = _rt.set_poison_freed_code(True)
try:
    paal.install(threshold=2, engine='hir-vault-reclaim-test', direct_entries=True)
    xs = [5, 1, 4, 2, 3]
    if phase == 'cold':
        drive_to_optimized(m.leaf, 3, timeout=180.0)
        drive_to_optimized(m.caller_fl, xs, timeout=180.0)
        drive_to_optimized(m.drive_gen, 10, timeout=180.0)
    else:
        for _ in range(30):
            assert m.caller_fl(xs) == sum(x * 3 + 1 for x in xs) + sum(xs)
            assert m.drive_gen(10) == sum(i * 2 for i in range(10))
            wait_jit_idle(timeout=90.0)
    assert m.caller_fl(xs) == sum(x * 3 + 1 for x in xs) + sum(xs)
    assert m.drive_gen(10) == sum(i * 2 for i in range(10))
    _rt.reclaim_code_memory(force_poll=True)
    md_fl = paal.get_compiled_metadata(m.caller_fl) or {}
    md_gn = paal.get_compiled_metadata(m.drive_gen) or {}
    st = _rt.code_arena_stats()
    print(json.dumps({
        'phase': phase,
        'fl_cache': bool(md_fl.get('from_disk_cache')),
        'gn_cache': bool(md_gn.get('from_disk_cache')),
        'fl_deopts': paal.get_code_state(m.caller_fl)['deopts'],
        'gn_deopts': paal.get_code_state(m.drive_gen)['deopts'],
        'stubs_allocs': st['pools']['stubs']['allocs'],
        'opt_allocs': st['pools']['optimized']['allocs'],
        'hits': eng.stats.hits,
        'load_failures': eng.stats.load_failures,
    }))
finally:
    paal.shutdown()
    _rt.set_poison_freed_code(prev_p)
"""


def test_vault_cross_process_reload_with_design_a_and_pools() -> None:
    _require_native()
    with tempfile.TemporaryDirectory(prefix='paal_vault_reclaim_') as tmp:
        mod_dir = os.path.join(tmp, 'src')
        cache_dir = os.path.join(tmp, 'cache')
        os.makedirs(mod_dir, exist_ok=True)
        with open(os.path.join(mod_dir, '_vault_reclaim_mod.py'), 'w', encoding='utf-8') as f:
            f.write(_VAULT_MOD_SRC)
        env = dict(os.environ)
        vault_timeout = 540 if _SAN else int(300 * max(1.0, float(os.environ.get('A64_PATIENCE', '1'))))
        for phase in ('cold', 'warm'):
            res = subprocess.run(  # noqa: S603
                [sys.executable, '-W', 'ignore', '-c', _VAULT_SUBPROC, cache_dir, phase, mod_dir],
                capture_output=True, text=True, timeout=vault_timeout, check=False, env=env,
            )
            assert res.returncode == 0, (phase, res.returncode, res.stdout, res.stderr[-2000:])
            info = json.loads(res.stdout.strip().splitlines()[-1])
            assert info['stubs_allocs'] > 0
            assert info['opt_allocs'] > 0
            if phase == 'warm':
                assert info['fl_cache'] is True, info
                assert info['gn_cache'] is True, info
                assert info['fl_deopts'] == 0, info
                assert info['gn_deopts'] == 0, info


def test_cli_max_code_bytes_config() -> None:
    default_parsed = cli.parse_args(['-c', 'pass'])
    assert default_parsed.config.reclaim is None
    reclaim_parsed = cli.parse_args(['--reclaim-code', '-c', 'pass'])
    assert reclaim_parsed.config.reclaim == CodeReclaimConfig(enabled=True)
    no_reclaim_parsed = cli.parse_args(['--no-reclaim-code', '-c', 'pass'])
    assert no_reclaim_parsed.config.reclaim == CodeReclaimConfig(enabled=False)
    custom_parsed = cli.parse_args(['--max-code-bytes', '67108864', '-c', 'pass'])
    assert custom_parsed.config.reclaim == CodeReclaimConfig(max_code_bytes=67108864)
    with pytest.raises(SystemExit):
        cli.parse_args(['--no-reclaim-code', '--max-code-bytes', '67108864', '-c', 'pass'])


def test_set_unboxed_entry_replace_reclaims_cleanly() -> None:
    """
    Regression (docs/145): replacing an unboxed entry via `set_unboxed_entry` must zero-initialize its
    `RetiredCompile` record so `reclaim_code_memory()` does not decref garbage `code_mem`/`metadata` pointers
    or corrupt `retired_code_bytes`/`retired_deopt_bytes`.
    """

    def f(x: int) -> int:
        return x + 1

    api.reclaim_code_memory(force_poll=True)
    with jit_session(threshold=100, engine='hir', compile_workers=0):
        cm = _rt.CodeMemory(64)
        cm.write(0, b'\xc3')
        cm.make_executable()
        _rt.attach_code(f.__code__, cm, 0, None, 0, False)
        assert _rt.set_unboxed_entry(f.__code__, cm.addr, 0x11) is True
        assert _rt.set_unboxed_entry(f.__code__, cm.addr, 0x22) is True
        st = api.code_arena_stats()['reclamation']
        assert st['retired_pending'] >= 1
        assert st['retired_code_bytes'] == 0
        assert st['retired_deopt_bytes'] == 0
        rec = _drain_reclaim()
        assert rec['pending'] == 0


def test_code_memory_heap_type_refcount_and_size_overflow() -> None:
    """
    Regression (docs/145):
    - `CodeMemory` dealloc must release its heap-type reference (`_Py_DECREF_TYPE(tp)`).
    - `CodeMemory(size)` must reject near-SIZE_MAX sizes that would wrap `map_size` to 0.
    """

    # Drain multi-pass GC cascades from earlier tests in this xdist worker: PyCodeObject's tp_traverse cannot see
    # CodeState->metadata inside opaque co_extra, so freeing an outer compiled function on pass 1 can release
    # deferred-refcount pinned callees (and their CodeMemory instances) only on subsequent gc.collect() passes.
    cls = _rt.CodeMemory
    for _ in range(16):
        if not gc.collect():
            break

    r0 = sys.getrefcount(cls)
    for _ in range(500):
        cm = cls(64)
        del cm

    gc.collect()
    r1 = sys.getrefcount(cls)
    assert r1 == r0, f'CodeMemory heap type refcount leaked: {r0} -> {r1}'

    for bad_sz in ((1 << 64) - 1, (1 << 64) - 4096, (1 << 63) - 1, (1 << 63) - 4095):
        with pytest.raises(OverflowError):
            cls(bad_sz)
