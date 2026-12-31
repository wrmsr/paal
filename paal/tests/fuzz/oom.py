"""
Allocation-failure (OOM) fault-injection harness for `paal._rt` and JIT runtime boundaries.

Sweeps `_testcapi.set_nomemory(k, 1)` across isolated subprocesses armed with a `faulthandler` watchdog so
lock-reentrancy deadlocks (`RT-B1`), crashes, refcount corruption, or leaked error state fail loudly and cleanly.
Degrades gracefully on builds or platforms without `_testcapi.set_nomemory` (including Darwin/minimal builds).
"""
import concurrent.futures
import dataclasses as dc
import importlib
import json
import os
import os.path
import subprocess
import sys
import time
import typing as ta

from .corpus import FindingStore
from .corpus import compute_fingerprint
from .models import Finding
from .models import FuzzCase


##


_REPO_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..', '..'))


@dc.dataclass(frozen=True, slots=True)
class OomScenario:
    """Named allocation-failure injection scenario executed in a fresh subprocess."""

    name: str
    description: str
    default_max_k: int = 8


BUILTIN_OOM_SCENARIOS: tuple[OomScenario, ...] = (
    OomScenario(
        name='first_sight_entry',
        description='OOM on the first eval_frame entry after paal.install() (stresses get_or_create_code_state)',
        default_max_k=6,
    ),
    OomScenario(
        name='compile_enqueue',
        description='OOM on the hotness threshold call that enqueues a background compile',
        default_max_k=10,
    ),
    OomScenario(
        name='compiled_call_paths',
        description='OOM across compiled calls, *args/**kw wrappers, closure generators, and coroutines',
        default_max_k=16,
    ),
    OomScenario(
        name='hookless_entry',
        description='OOM on first-sight and compiled vectorcall_entry paths in hookless mode',
        default_max_k=8,
    ),
    OomScenario(
        name='install_and_teardown',
        description='OOM during paal.install() / shutdown() / interpreter teardown without explicit shutdown',
        default_max_k=6,
    ),
    OomScenario(
        name='reclaim_and_sweep_oom',
        description='OOM during _rt.sweep_code_cache(force=True) and reclaim_code_memory(True) under tight budget',
        default_max_k=12,
    ),
    OomScenario(
        name='gc_collect_oom',
        description='OOM during paal.gc.collect() over cyclic containers and user objects (C11 gc.c htab/vec paths)',
        default_max_k=12,
    ),
    OomScenario(
        name='profitability_and_watch_oom',
        description=(
            'OOM during Tier-2 profitability refusal/retire (_retired_profiles), '
            'detach_code, and watched type/global invalidation (watches.c)'
        ),
        default_max_k=14,
    ),
    OomScenario(
        name='raw_intlist_and_zip_oom',
        description=(
            'OOM during compilation, global int-tuple invalidation, and direct ll_raw_int_list_mat / '
            'll_make_zip2_iter_steal recovery for RawIntList + VirtualZipIter + TupleIntItem kernels'
        ),
        default_max_k=16,
    ),
)

BUILTIN_OOM_SCENARIO_MAP: ta.Mapping[str, OomScenario] = frozendict({s.name: s for s in BUILTIN_OOM_SCENARIOS})


@dc.dataclass(frozen=True, slots=True)
class OomProbeResult:
    scenario: str
    k: int
    ok: bool
    failure_kind: str | None = None
    detail: str = ''
    stderr: str = ''
    elapsed_ms: float = 0.0

    def to_dict(self) -> dict[str, ta.Any]:
        return dc.asdict(self)


def has_testcapi_oom() -> bool:
    """Return True if CPython's `_testcapi.set_nomemory` fault injector is available in this build."""

    try:
        testcapi = importlib.import_module('_testcapi')
    except ImportError:
        return False
    return hasattr(testcapi, 'set_nomemory') and hasattr(testcapi, 'remove_mem_hooks')


def _run_scenario_in_process(scenario: str, k: int, watchdog_s: float) -> int:
    """Subprocess entrypoint for one `(scenario, k)` OOM probe."""

    import faulthandler

    try:
        testcapi = importlib.import_module('_testcapi')
    except ImportError:
        sys.stdout.write(json.dumps({'skipped': True, 'reason': '_testcapi unavailable'}) + '\n')
        sys.stdout.flush()
        return 0

    if not (hasattr(testcapi, 'set_nomemory') and hasattr(testcapi, 'remove_mem_hooks')):
        sys.stdout.write(json.dumps({'skipped': True, 'reason': 'set_nomemory unavailable'}) + '\n')
        sys.stdout.flush()
        return 0

    from ... import DebugConfig
    from ... import install as paal_install
    from ... import is_installed
    from ... import shutdown as paal_shutdown
    from ...testing import wait_jit_idle

    # Free-threaded `_testcapi.set_nomemory` / `remove_mem_hooks` mutates global PyMemAllocatorEx hooks without
    # locking, so concurrent background threads allocating during hook install/teardown can SIGSEGV inside `_testcapi`.
    # Use `DebugConfig(sync=True)` so zero background threads run while the OOM hook is armed.
    sync_dbg = DebugConfig(sync=True)

    faulthandler.enable()

    def _arm_watchdog() -> None:
        # Arm the short deadlock watchdog only around the OOM-injected window (not cold llpy stub compilation).
        faulthandler.dump_traceback_later(max(1.0, watchdog_s), exit=True)

    def _with_oom(fn: ta.Callable[..., ta.Any], *args: ta.Any, **kwargs: ta.Any) -> tuple[str, ta.Any]:
        _arm_watchdog()
        testcapi.set_nomemory(k, 1)
        try:
            res = fn(*args, **kwargs)
            return 'ok', res
        except MemoryError:
            return 'oom', None
        finally:
            testcapi.remove_mem_hooks()

    def _clear_hook() -> None:
        try:
            testcapi.remove_mem_hooks()
        except Exception:  # noqa: BLE001, S110
            pass

    def _f_inner(x: int) -> int:
        return x * 3 + 1

    def _f_outer(x: int) -> int:
        # Calls an unseen inner Python function so any held runtime lock during fallback deadlocks immediately.
        return _f_inner(x)

    def _make_cgen(base: int) -> ta.Callable[..., ta.Iterator[int]]:
        def _cg(x: int, y: int) -> ta.Iterator[int]:
            yield base + x + y
        return _cg

    def _id_plus_one(z: int) -> int:
        return z + 1

    def _kw_callee(cb: ta.Callable[[int], int], a: int, *, req: int, **kw: int) -> int:
        return cb(a + req + len(kw))

    def _outer_calls(cgen: ta.Callable[..., ta.Iterator[int]], x: int) -> int:
        g = cgen(*(x, 2))
        v = next(g)
        return v + _kw_callee(_id_plus_one, x, req=3, extra=4)

    status = 'ok'
    detail = ''

    try:
        if scenario == 'first_sight_entry':
            paal_install(engine='hir', threshold=100, compile_workers=0, debug=sync_dbg)
            try:
                _arm_watchdog()
                testcapi.set_nomemory(k, 1)
                try:
                    val = _f_outer(5)
                    st = 'ok'
                except MemoryError:
                    val = None
                    st = 'oom'
                finally:
                    testcapi.remove_mem_hooks()
                if st == 'ok' and val != 16:
                    status, detail = 'mismatch', f'expected 16, got {val!r}'
                elif _f_outer(7) != 22:
                    status, detail = 'mismatch', f'post-oom expected 22, got {_f_outer(7)!r}'
            finally:
                paal_shutdown()

        elif scenario == 'compile_enqueue':
            paal_install(engine='hir', threshold=3, compile_workers=0, debug=sync_dbg)
            try:
                _f_outer(1)
                _f_outer(2)
                _arm_watchdog()
                testcapi.set_nomemory(k, 1)
                try:
                    val = _f_outer(3)
                    st = 'ok'
                except MemoryError:
                    val = None
                    st = 'oom'
                finally:
                    testcapi.remove_mem_hooks()
                if st == 'ok' and val != 10:
                    status, detail = 'mismatch', f'expected 10, got {val!r}'
                elif _f_outer(4) != 13:
                    status, detail = 'mismatch', f'post-oom expected 13, got {_f_outer(4)!r}'
            finally:
                paal_shutdown()

        elif scenario == 'compiled_call_paths':
            cgen = _make_cgen(7)
            paal_install(engine='hir', threshold=2, compile_workers=0, debug=sync_dbg)
            try:
                for i in range(12):
                    _outer_calls(cgen, i)
                wait_jit_idle(timeout=5.0)
                _arm_watchdog()
                testcapi.set_nomemory(k, 1)
                try:
                    val = _outer_calls(cgen, 5)
                    st = 'ok'
                except MemoryError:
                    val = None
                    st = 'oom'
                finally:
                    testcapi.remove_mem_hooks()
                expected = _outer_calls(cgen, 5)
                if st == 'ok' and val != expected:
                    status, detail = 'mismatch', f'expected {expected!r}, got {val!r}'
                elif _outer_calls(cgen, 6) != 26:
                    status, detail = 'mismatch', f'post-oom expected 26, got {_outer_calls(cgen, 6)!r}'
            finally:
                paal_shutdown()

        elif scenario == 'hookless_entry':
            paal_install(engine='hir', hookless=True, threshold=2, compile_workers=0, debug=sync_dbg)
            try:
                st, val = _with_oom(_f_outer, 5)
                if st == 'ok' and val != 16:
                    status, detail = 'mismatch', f'expected 16, got {val!r}'
                elif _f_outer(6) != 19:
                    status, detail = 'mismatch', f'post-oom expected 19, got {_f_outer(6)!r}'
            finally:
                paal_shutdown()

        elif scenario == 'install_and_teardown':
            st, _ = _with_oom(paal_install, engine='hir', threshold=2, compile_workers=0, debug=sync_dbg)
            faulthandler.cancel_dump_traceback_later()
            if st == 'ok':
                if _f_outer(4) != 13:
                    status, detail = 'mismatch', f'expected 13, got {_f_outer(4)!r}'
                _arm_watchdog()
                paal_shutdown()
            elif is_installed():
                _arm_watchdog()
                paal_shutdown()

        elif scenario == 'reclaim_and_sweep_oom':
            from ... import _rt

            paal_install(engine='hir', threshold=1, compile_workers=0, debug=sync_dbg)
            try:
                _rt.set_code_budget(
                    max_code_bytes=8192,
                    high_watermark_bytes=4096,
                    low_watermark_bytes=2048,
                    evict_idle_ns=0,
                )
                ephemeral = []
                for idx in range(8):
                    ns_ep: dict[str, ta.Any] = {}
                    exec(f'def _ep_{idx}(x): return x * {idx + 2} + 1\n', ns_ep)  # noqa: S102
                    fn_ep = ns_ep[f'_ep_{idx}']
                    fn_ep(3)
                    fn_ep(4)
                    ephemeral.append(fn_ep)

                def _do_sweep_and_reclaim() -> tuple[list[ta.Any], dict[str, int]]:
                    ev = _rt.sweep_code_cache(force=True)
                    rec = _rt.reclaim_code_memory(force_poll=True)
                    return ev, rec

                st, _ = _with_oom(_do_sweep_and_reclaim)
                faulthandler.cancel_dump_traceback_later()
                # Post-OOM sanity: compiled functions and reclaim still work cleanly without deadlock.
                if ephemeral[0](5) != 11:
                    status, detail = 'mismatch', f'post-oom expected 11, got {ephemeral[0](5)!r}'
                _rt.reclaim_code_memory(force_poll=True)
            finally:
                _rt.set_code_budget(
                    max_code_bytes=0,
                    high_watermark_bytes=0,
                    low_watermark_bytes=0,
                    evict_idle_ns=0,
                )
                paal_shutdown()

        elif scenario == 'gc_collect_oom':
            from ... import gc as pgc

            class _GcBox:
                def __init__(self, v: int) -> None:
                    self.v = v
                    self.peer: _GcBox | None = None

            def _make_cycles() -> None:
                for i in range(40):
                    a = _GcBox(i)
                    b = _GcBox(i + 1)
                    a.peer = b
                    b.peer = a

            _make_cycles()
            st, _ = _with_oom(pgc.collect)
            faulthandler.cancel_dump_traceback_later()
            # Post-OOM sanity: a normal paal.gc.collect() must still complete cleanly.
            _make_cycles()
            res = pgc.collect()
            if res.collected < 0:
                status, detail = 'mismatch', f'invalid post-oom gc collect result: {res!r}'

        elif scenario == 'profitability_and_watch_oom':
            class _WatchObj:
                factor: int = 3

                def __init__(self, v: int) -> None:
                    self.v = v

            def _tiny_hlp(x: int) -> int:
                return x * _WatchObj.factor + 1

            def _glue_unprof(a: int, b: int) -> str:
                return repr(_tiny_hlp(a)) + ':' + str(b)

            def _hot_splice(obj: _WatchObj, n: int) -> int:
                acc = 0
                for i in range(n):
                    acc += _tiny_hlp(obj.v + i)
                return acc

            paal_install(engine='hir', threshold=2, compile_workers=0, debug=sync_dbg)
            try:
                wo = _WatchObj(2)
                for _ in range(3):
                    _glue_unprof(1, 2)
                    _hot_splice(wo, 4)
                wait_jit_idle(timeout=5.0)

                def _oom_watch_and_retire() -> tuple[str, int]:
                    _WatchObj.factor = 5
                    g = _glue_unprof(3, 4)
                    h = _hot_splice(wo, 4)
                    return g, h

                st, _ = _with_oom(_oom_watch_and_retire)
                faulthandler.cancel_dump_traceback_later()
                _WatchObj.factor = 7
                got_g = _glue_unprof(3, 4)
                got_h = _hot_splice(wo, 4)
                exp_g = f'{3 * 7 + 1}:4'
                exp_h = sum((2 + i) * 7 + 1 for i in range(4))
                if (got_g, got_h) != (exp_g, exp_h):
                    status, detail = 'mismatch', f'post-oom mismatch: got={(got_g, got_h)!r} exp={(exp_g, exp_h)!r}'
            finally:
                paal_shutdown()

        elif scenario == 'raw_intlist_and_zip_oom':
            tbl_box: dict[str, tuple[int, ...]] = {
                'tbl': tuple(((i * 0x9E3779B1) ^ 0x55AA55AA) & 0xFFFFFFFF for i in range(64)),
            }

            def _ilz_oom_kernel(xs: list[int], ys: tuple[int, ...], n: int) -> int:
                tbl = tbl_box['tbl']
                w = [0, 1]
                for i in range(2, n):
                    w.append((w[i - 1] + w[i - 2] + tbl[i & 63]) & 0xFFFFFFFF)
                acc = w[n - 1]
                for a, b in zip(xs, ys):
                    acc = (acc + a * 3 + b) & 0xFFFFFFFF
                return acc

            def _warm_compiler(x: int) -> int:
                return x + 1

            want_70 = _ilz_oom_kernel([1, 2, 3, 4], (5, 6, 7, 8), 70)
            paal_install(engine='hir', threshold=2, compile_workers=0, debug=sync_dbg)
            try:
                # Pre-load compiler/llpy modules so the 8s OOM watchdog measures `_ilz_oom_kernel` itself.
                _warm_compiler(1)
                _warm_compiler(2)
                wait_jit_idle(timeout=10.0)
                # Warm up once (below threshold=2), then inject OOM on threshold-crossing compile + execution.
                _ilz_oom_kernel([1, 2, 3, 4], (5, 6, 7, 8), 70)
                st, val = _with_oom(_ilz_oom_kernel, [1, 2, 3, 4], (5, 6, 7, 8), 70)
                faulthandler.cancel_dump_traceback_later()
                if st == 'ok' and val != want_70:
                    status, detail = 'mismatch', f'expected {want_70!r}, got {val!r}'
                else:
                    # Verify post-OOM compilation + execution still completes cleanly with exact output.
                    got1 = _ilz_oom_kernel([1, 2, 3, 4], (5, 6, 7, 8), 70)
                    got2 = _ilz_oom_kernel([1, 2, 3, 4], (5, 6, 7, 8), 70)
                    if got1 != want_70 or got2 != want_70:
                        status, detail = 'mismatch', f'post-oom mismatch: got={(got1, got2)!r} exp={want_70!r}'
            finally:
                paal_shutdown()
        else:
            status, detail = 'harness_error', f'unknown OOM scenario {scenario!r}'

    except Exception as e:  # noqa: BLE001
        _clear_hook()
        status = 'unexpected_exc'
        detail = f'{type(e).__qualname__}: {e}'
    finally:
        _clear_hook()
        faulthandler.cancel_dump_traceback_later()

    sys.stdout.write(json.dumps({'ok': status == 'ok', 'status': status, 'detail': detail}) + '\n')
    sys.stdout.flush()
    return 0 if status == 'ok' else 1


def probe_oom_scenario(
        scenario: str,
        k: int,
        *,
        timeout_s: float = 25.0,
        watchdog_s: float = 8.0,
) -> OomProbeResult:
    """Run one `(scenario, k)` OOM probe in a fresh isolated subprocess."""

    env = dict(os.environ)
    env['PYTHONPATH'] = _REPO_ROOT + (os.pathsep + env['PYTHONPATH'] if env.get('PYTHONPATH') else '')
    cmd = [
        sys.executable,
        '-X', 'faulthandler',
        '-m', 'paal.tests.fuzz.oom',
        scenario,
        str(k),
        str(watchdog_s),
    ]
    t0 = time.monotonic()
    try:
        proc = subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            timeout=timeout_s,
            env=env,
            check=False,
        )
    except subprocess.TimeoutExpired as e:
        out_err = ''
        if e.stderr:
            out_err = e.stderr.decode('utf-8', errors='replace') if isinstance(e.stderr, bytes) else str(e.stderr)
        return OomProbeResult(
            scenario=scenario,
            k=k,
            ok=False,
            failure_kind='oom_deadlock',
            detail=f'OOM scenario {scenario!r} k={k} timed out after {timeout_s:.1f}s (probable deadlock)',
            stderr=out_err,
            elapsed_ms=(time.monotonic() - t0) * 1000.0,
        )

    elapsed_ms = (time.monotonic() - t0) * 1000.0
    stdout_lines = [ln.strip() for ln in proc.stdout.splitlines() if ln.strip()]
    if stdout_lines:
        try:
            msg = json.loads(stdout_lines[-1])
        except json.JSONDecodeError:
            msg = None
        if isinstance(msg, dict):
            if msg.get('skipped'):
                return OomProbeResult(
                    scenario=scenario,
                    k=k,
                    ok=True,
                    detail=str(msg.get('reason', 'skipped')),
                    stderr=proc.stderr,
                    elapsed_ms=elapsed_ms,
                )
            if msg.get('ok') and proc.returncode == 0:
                return OomProbeResult(scenario=scenario, k=k, ok=True, stderr=proc.stderr, elapsed_ms=elapsed_ms)
            return OomProbeResult(
                scenario=scenario,
                k=k,
                ok=False,
                failure_kind=f'oom_{msg.get("status", "error")}',
                detail=f'OOM scenario {scenario!r} k={k}: {msg.get("detail", "")}',
                stderr=proc.stderr,
                elapsed_ms=elapsed_ms,
            )

    if 'Timeout (' in proc.stderr or 'Current thread' in proc.stderr:
        fkind = 'oom_deadlock'
        detail = f'OOM scenario {scenario!r} k={k} triggered faulthandler watchdog (exit={proc.returncode})'
    else:
        fkind = 'oom_crash'
        detail = f'OOM scenario {scenario!r} k={k} crashed (exit={proc.returncode})'
    return OomProbeResult(
        scenario=scenario,
        k=k,
        ok=False,
        failure_kind=fkind,
        detail=detail,
        stderr=proc.stderr,
        elapsed_ms=elapsed_ms,
    )


def run_oom_campaign(
        *,
        out_dir: str | None = None,
        scenarios: ta.Sequence[str] = (),
        max_k: int | None = None,
        jobs: int = 4,
        timeout_s: float = 25.0,
        watchdog_s: float = 8.0,
        quiet: bool = False,
) -> list[OomProbeResult]:
    """Run all selected OOM fault-injection scenarios across `k = 0..max_k` in parallel subprocesses."""

    if not has_testcapi_oom():
        if not quiet:
            print('paal fuzz oom: _testcapi.set_nomemory unavailable on this build; skipping cleanly', flush=True)
        return []

    selected: list[OomScenario] = []
    if scenarios:
        for name in scenarios:
            if name not in BUILTIN_OOM_SCENARIO_MAP:
                valid = ', '.join(sorted(BUILTIN_OOM_SCENARIO_MAP))
                raise ValueError(f'unknown OOM scenario {name!r}; expected one of: {valid}')
            selected.append(BUILTIN_OOM_SCENARIO_MAP[name])
    else:
        selected = list(BUILTIN_OOM_SCENARIOS)

    tasks: list[tuple[str, int]] = []
    for sc in selected:
        lim = sc.default_max_k if max_k is None else max_k
        for k in range(max(1, lim)):
            tasks.append((sc.name, k))

    store = FindingStore(out_dir) if out_dir is not None else None
    results: list[OomProbeResult] = []
    with concurrent.futures.ThreadPoolExecutor(max_workers=max(1, jobs)) as pool:
        futs = [
            pool.submit(probe_oom_scenario, sc_name, k, timeout_s=timeout_s, watchdog_s=watchdog_s)
            for sc_name, k in tasks
        ]
        for fut in concurrent.futures.as_completed(futs):
            res = fut.result()
            results.append(res)
            if not res.ok:
                if store is not None:
                    case = FuzzCase(
                        case_id=f'oom_{res.scenario}_k{res.k}',
                        seed=res.k,
                        kind='source',
                        profile=f'oom:{res.scenario}',
                        origin='oom',
                        source=f'# OOM scenario {res.scenario!r} k={res.k}\n',
                    )
                    fp = compute_fingerprint(
                        'oom',
                        res.failure_kind or 'oom_error',
                        res.detail,
                        stderr=res.stderr,
                    )
                    finding = Finding(
                        fingerprint=fp,
                        case=case,
                        mode='oom',
                        failure_kind=res.failure_kind or 'oom_error',
                        summary=res.detail[:200],
                        detail=res.detail,
                        stderr=res.stderr,
                        confirmed_standalone=True,
                    )
                    is_new, fdir = store.record(finding)
                    if is_new and not quiet:
                        print(f'*** OOM FINDING [{fp}] ({res.scenario} k={res.k}): {res.detail}\n    saved: {fdir}')
                elif not quiet:
                    print(f'*** OOM FAILURE ({res.scenario} k={res.k}): {res.detail}')

    results.sort(key=lambda r: (r.scenario, r.k))
    if not quiet:
        n_fail = sum(1 for r in results if not r.ok)
        print(
            f'paal fuzz oom: ran {len(results)} probes across {len(selected)} scenarios, failures={n_fail}',
            flush=True,
        )
    return results


if __name__ == '__main__':
    if len(sys.argv) >= 4:
        raise SystemExit(_run_scenario_in_process(sys.argv[1], int(sys.argv[2]), float(sys.argv[3])))
    raise SystemExit(2)
