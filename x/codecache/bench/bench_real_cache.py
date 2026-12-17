"""
Real-world workload benchmarks (`http_ping`, `marshal`, `json_stream`, `sql_render` from `paal.tools.bench.bench_real`)
comparing plain CPython, cold stock `HirEngine`, and warm-cache cold-boot `CachingHirEngine`!

Measures for each workload (each mode in a completely fresh OS process with independent ASLR):
  - Exact deterministic output verification across all processes
  - Cold-start time to settle (`settle_s`) and first-window throughput (`first_win_us/unit`)
  - Steady-state best & mean throughput (`steady_best_us/unit`, `steady_mean_us/unit`): `$__pt` vs stock HIR delta.
  - Boot + `preload_modules` time, cache hit rate, disk footprint, deopt count, and refusal census.

Example:
    ./python -m x.codecache.bench.bench_real_cache --workloads sql_render marshal json_stream http_ping --workers 4
"""
import argparse
import json
import subprocess
import sys
import tempfile
import typing as ta

from paal.tools.bench_real import REAL_WORKLOADS
from paal.tools.interpreter import interpreter_build


##


_REAL_CHILD = r"""
import hashlib, json, sys, time
sys.setrecursionlimit(100000)

name = sys.argv[1]
mode = sys.argv[2]
cache_dir = sys.argv[3]
workers = int(sys.argv[4])
threshold = int(sys.argv[5])
settle_budget_s = float(sys.argv[6])
steady_calls = int(sys.argv[7])
preload_flag = bool(int(sys.argv[8]))

from paal.tools.bench.bench import _make
from paal.tools.bench.bench_real import REAL_WORKLOADS

src, arg = REAL_WORKLOADS[name]
fn, a = _make(src, arg)

# One sanity call BEFORE installing JIT so `omcore` submodules are imported (and get reference output hash).
# Wait: for `preload`, we want all imported `omcore` modules loaded BEFORE `preload_modules` runs, just like a
# real service that imports its app modules at startup and calls `preload_modules()` before serving requests!
ref_out = fn(a)
ref_hash = hashlib.sha256(repr(ref_out).encode("utf-8")).hexdigest()[:16]

t_install = 0.0
t_preload = 0.0
preload_info = None
eng = None
curve = []

PRELOAD_PKGS = (
    "omcore", "x.http_server_ping_sync", "json", "re",
    "urllib", "email", "dataclasses", "enum", "collections",
)

if mode != "cpython":
    import paal, paal.runtime
    from paal.hir.vault import CacheConfig, register_engine, preload_modules
    if mode == "stock-hir":
        t0 = time.perf_counter()
        paal.install(engine="hir", threshold=threshold, compile_workers=workers)
        t_install = time.perf_counter() - t0
    else:
        cfg = CacheConfig(
            cache_dir=cache_dir,
            read_only=(mode == "cold-reload"),
            use_profiles=True,
        )
        eng = register_engine(cfg, name="hir-cached-real")
        t0 = time.perf_counter()
        paal.install(engine="hir-cached-real", threshold=threshold, compile_workers=workers)
        t_install = time.perf_counter() - t0
        if mode == "cold-reload" and preload_flag:
            tp0 = time.perf_counter()
            preload_info = preload_modules(eng, PRELOAD_PKGS)
            t_preload = time.perf_counter() - tp0

try:
    settle_s = 0.0
    if mode != "cpython":
        rt = paal.runtime._RUNTIME
        t0 = time.perf_counter()
        quiet = 0
        window_s = 1.5
        while True:
            w0 = time.perf_counter()
            c0 = rt.compiles
            units = 0
            while time.perf_counter() - w0 < window_s:
                out = fn(a)
                units += a
            w1 = time.perf_counter()
            # Verify output on every window!
            h = hashlib.sha256(repr(out).encode("utf-8")).hexdigest()[:16]
            assert h == ref_hash, f"output mismatch on {name}/{mode}!"
            curve.append({
                "t": round(w1 - t0, 2),
                "us": round((w1 - w0) / max(1, units) * 1e6, 2),
                "compiles": rt.compiles,
            })
            deadline = time.perf_counter() + 60.0
            while not paal.runtime.is_runtime_idle() and time.perf_counter() < deadline:
                time.sleep(0.01)
            if rt.compiles == c0:
                quiet += 1
            else:
                quiet = 0
            # Require fewer quiet windows on cold-reload since it settles almost instantly,
            # and stop training once settled for 3 quiet windows or budget reached.
            need_quiet = 2 if mode == "cold-reload" else 3
            if quiet >= need_quiet or (time.perf_counter() - t0) >= settle_budget_s:
                break
        settle_s = time.perf_counter() - t0
    else:
        # Warm CPython bytecode specialization before measuring.
        for _ in range(10):
            fn(a)

    # Measure steady-state best of 15 rounds + mean over `steady_calls` calls!
    best = float("inf")
    for _ in range(15):
        t = time.perf_counter()
        out = fn(a)
        best = min(best, (time.perf_counter() - t) / a)
    h = hashlib.sha256(repr(out).encode("utf-8")).hexdigest()[:16]
    assert h == ref_hash, f"steady output mismatch on {name}/{mode}!"

    t = time.perf_counter()
    for _ in range(steady_calls):
        fn(a)
    mean_us = (time.perf_counter() - t) / (steady_calls * a) * 1e6

    rt_info = {}
    if mode != "cpython":
        rt = paal.runtime._RUNTIME
        tiers = {}
        from_cache_cnt = 0
        total_deopts = 0
        for ref, md in list(rt._compiled_metadata._entries.values()):
            c = ref()
            if c is None or md is None:
                continue
            k = str(md.get("kind"))
            tiers[k] = tiers.get(k, 0) + 1
            if md.get("from_disk_cache"):
                from_cache_cnt += 1
            total_deopts += paal._rt.get_code_state(c)["deopts"]
        rt_info = {
            "compiles": rt.compiles,
            "tiers": tiers,
            "from_disk_cache": from_cache_cnt,
            "total_deopts": total_deopts,
            "engine_errors": len(rt._engine.errors),
        }

    print("JSON_RESULT:" + json.dumps({
        "name": name,
        "mode": mode,
        "ref_hash": ref_hash,
        "t_install": t_install,
        "t_preload": t_preload,
        "settle_s": settle_s,
        "curve": curve,
        "best_us": best * 1e6,
        "mean_us": mean_us,
        "preload": preload_info,
        "cache_stats": eng.stats.snapshot() if eng is not None else None,
        "cache_errors": eng._cache_errors if eng is not None else [],
        "disk": eng.store.disk_usage() if eng is not None else None,
        "runtime": rt_info,
    }))
finally:
    if mode != "cpython":
        paal.uninstall()
"""


def _run_child(
        name: str,
        mode: str,
        cache_dir: str,
        *,
        workers: int,
        threshold: int,
        settle_budget_s: float,
        steady_calls: int,
        preload: bool,
) -> dict[str, ta.Any]:
    p = subprocess.run(
        [
            sys.executable, '-c', _REAL_CHILD,
            name, mode, cache_dir, str(workers), str(threshold),
            str(settle_budget_s), str(steady_calls), '1' if preload else '0',
        ],
        capture_output=True,
        text=True,
        check=False,
        timeout=600,
    )
    if p.returncode != 0:
        raise RuntimeError(
            f'[{name}/{mode}] rc={p.returncode}\nSTDOUT:\n{p.stdout[-2000:]}\nSTDERR:\n{p.stderr[-2000:]}',
        )
    for line in p.stdout.splitlines():
        if line.startswith('JSON_RESULT:'):
            return json.loads(line[len('JSON_RESULT:'):])
    raise RuntimeError(f'[{name}/{mode}] missing JSON_RESULT:\n{p.stdout[-2000:]}\n{p.stderr[-2000:]}')


def run_benchmark(
        workloads: ta.Sequence[str],
        *,
        workers: int = 4,
        threshold: int = 10,
        settle_budget_s: float = 45.0,
        steady_calls: int = 200,
) -> int:
    workers = min(workers, 6)
    print(f'=== Real-World Workloads Cache Benchmark ({interpreter_build()}) ===')
    print(f'workloads={list(workloads)}, workers={workers}, threshold={threshold}, settle_budget_s={settle_budget_s}\n')

    summary_rows: list[str] = []
    for name in workloads:
        if name not in REAL_WORKLOADS:
            print(f'Skipping unavailable workload: {name}')
            continue
        with tempfile.TemporaryDirectory() as cdir:
            print(f'--- Workload: {name} ---', flush=True)

            def run_mode(mode: str, *, preload: bool = False) -> dict[str, ta.Any]:
                return _run_child(
                    name, mode, cdir,
                    workers=workers, threshold=threshold,
                    settle_budget_s=settle_budget_s, steady_calls=steady_calls,
                    preload=preload,
                )

            r_cpy = run_mode('cpython')
            r_stk = run_mode('stock-hir')
            r_trn = run_mode('train')
            r_lzy = run_mode('cold-reload')
            r_pre = run_mode('cold-reload', preload=True)

            for lbl, r in [('stock-hir', r_stk), ('train', r_trn), ('cold-lazy', r_lzy), ('cold-preload', r_pre)]:
                if r['ref_hash'] != r_cpy['ref_hash']:
                    print(f'ERROR: hash mismatch in {name}/{lbl}!')
                    return 1
                if r['cache_errors']:
                    print(f'CACHE ERRORS in {name}/{lbl}:', r['cache_errors'][:2])

            print(
                f'  {"Mode":<14} {"preload":>8} {"1st_win":>9} {"settle":>7} '
                f'{"best_us":>9} {"mean_us":>9} {"vs_cpy":>7} {"compiles":>8} {"deopts":>7}',
            )
            for lbl, r in [
                ('cpython', r_cpy),
                ('stock-hir', r_stk),
                ('cached-train', r_trn),
                ('cached-lazy', r_lzy),
                ('cached-preload', r_pre),
            ]:
                w0_us = r['curve'][0]['us'] if r['curve'] else r['best_us']
                rt = r['runtime']
                sp = r_cpy['mean_us'] / max(1e-9, r['mean_us'])
                print(
                    f'  {lbl:<14} {r["t_preload"] * 1000:6.1f}ms {w0_us:7.1f}us {r["settle_s"]:6.1f}s '
                    f'{r["best_us"]:7.1f}us {r["mean_us"]:7.1f}us {sp:6.2f}x '
                    f'{rt.get("compiles", 0):8d} {rt.get("total_deopts", 0):7d}',
                )
            ts = r_trn['cache_stats']
            ps = r_pre['cache_stats']
            ls = r_lzy['cache_stats']
            disk = r_trn['disk']
            pt_delta = 100.0 * (r_pre['mean_us'] - r_stk['mean_us']) / max(1e-9, r_stk['mean_us'])
            first_win_sp = (
                (r_stk['curve'][0]['us'] / max(1e-9, r_pre['curve'][0]['us']))
                if (r_stk['curve'] and r_pre['curve'])
                else 1.0
            )
            print(
                f'  Train:   saved={ts["saved"]}, uncacheable={ts["uncacheable"]}, '
                f'reasons={ts["uncacheable_reasons"]}',
            )
            print(
                f'  Disk:    {disk["code_files"]} codes ({disk["code_bytes"] / 1024:.1f} KB), '
                f'{disk["profile_files"]} profiles ({disk["profile_bytes"] / 1024:.1f} KB)',
            )
            print(
                f'  Preload: {r_pre["preload"]}, lazy_hits={ps["hits"]}, misses={ps["misses"]}, '
                f'load_fail={ps["load_failures"]}, reasons={ps["load_failure_reasons"]}',
            )
            print(
                f'  Lazy:    hits={ls["hits"]}, misses={ls["misses"]}, '
                f'load_fail={ls["load_failures"]}, load_ms={ls["load_seconds"] * 1000:.1f}ms',
            )
            print(
                f'  Delta:   first-window speedup={first_win_sp:.2f}x | '
                f'steady-state mean delta vs stock HIR = {pt_delta:+.2f}%\n',
                flush=True,
            )
            summary_rows.append(
                f'{name:<12} cpy={r_cpy["mean_us"]:6.1f}us  stock={r_stk["mean_us"]:6.1f}us  '
                f'cached={r_pre["mean_us"]:6.1f}us ({pt_delta:+5.1f}%)  '
                f'1st_win: {r_stk["curve"][0]["us"]:6.1f}->{r_pre["curve"][0]["us"]:6.1f}us ({first_win_sp:.2f}x)  '
                f'saved={ts["saved"]} uncach={ts["uncacheable"]}',
            )

    print('=== Summary ===')
    for s in summary_rows:
        print(' ', s)
    return 0


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description='Real-world workloads cache benchmark')
    ap.add_argument('--workloads', nargs='+', default=['sql_render', 'marshal', 'json_stream', 'http_ping'])
    ap.add_argument('--workers', type=int, default=4)
    ap.add_argument('--threshold', type=int, default=10)
    ap.add_argument('--settle-budget', type=float, default=45.0)
    ap.add_argument('--steady-calls', type=int, default=200)
    ns = ap.parse_args(argv)
    return run_benchmark(
        ns.workloads,
        workers=ns.workers,
        threshold=ns.threshold,
        settle_budget_s=ns.settle_budget,
        steady_calls=ns.steady_calls,
    )


if __name__ == '__main__':
    sys.exit(main())
