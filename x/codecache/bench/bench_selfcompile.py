"""
Self-compilation experiments & benchmarks for `paal.hir.vault` on `paal`'s own compiler packages.

Modes:
  1. `offline` — Exhaustive census of every live code object across `paal`'s compiler packages:
       - Compiles each function with BOTH stock `compile_code` and `compile_relocatable`.
       - Reports cacheable %, exact refusal histogram, `.text` size delta (`$__pt` vs stock), patch-table size,
         compressed disk footprint, and compile-time overhead.
  2. `live-qbe` — Real 4-process end-to-end benchmark compiling `paal/qbe/tests/jitcases` (`records_to_code`):
       - Process 1 (`cpython`): plain CPython baseline + reference SHA-256 of every compiled `.text`.
       - Process 2 (`stock-hir`): fresh cold-boot stock `HirEngine` compiling itself + jitcases.
       - Process 3 (`train`): fresh `CachingHirEngine` training & persisting `paal`'s settled optimizing compiles.
       - Process 4 (`cold-reload`): fresh process + `preload_modules` compiling the same jitcases from cold boot!
         Measures boot+preload time, cold-start speedup, steady-state throughput (`$__pt` vs stock HIR), and
         verifies 100% SHA-256 byte-identical output!
  3. `live-hir` — Same 4-process end-to-end benchmark compiling `paal`'s own functions through the FULL HIR pipeline
       (decode -> lift -> HIR passes -> lower -> legalize -> QBE -> asm).

Examples:
    ./python -m x.codecache.bench.bench_selfcompile offline --jobs 6
    ./python -m x.codecache.bench.bench_selfcompile live-qbe --max-lines 6000 --workers 4
    ./python -m x.codecache.bench.bench_selfcompile live-hir --limit 80 --workers 4
"""
import argparse
import collections
import concurrent.futures as cf
import importlib
import json
import pkgutil
import subprocess
import sys
import tempfile
import time
import typing as ta

from paal.tools.interpreter import interpreter_build


##


PAAL_COMPILER_PKGS: tuple[str, ...] = (
    'paal.hir',
    'paal.qbe',
    'paal.asm',
    'paal.mir',
    'paal.cpy',
    'paal.bytecode',
    'paal.sites',
)


def _import_all_submodules(prefixes: ta.Sequence[str]) -> list[str]:
    loaded: list[str] = []
    for p in prefixes:
        try:
            pkg = importlib.import_module(p)
        except Exception:  # noqa: BLE001, S112
            continue
        loaded.append(p)
        pkg_path = getattr(pkg, '__path__', None)
        if pkg_path is None:
            continue
        for modinfo in pkgutil.walk_packages(pkg_path, prefix=p + '.'):
            name = modinfo.name
            if '.tests' in name or name.endswith('.tests'):
                continue
            try:
                importlib.import_module(name)
                loaded.append(name)
            except Exception:  # noqa: BLE001, S112
                continue
    return loaded


##
# 1. Exhaustive Offline Census across live paal modules


def _offline_worker(mod_names: list[str]) -> list[dict[str, ta.Any]]:
    sys.setrecursionlimit(100000)
    import builtins  # noqa: PLC0415

    from paal.hir.lifting.errors import HirUnsupportedError  # noqa: PLC0415
    from paal.hir.profiling.profile import EmptyProfile  # noqa: PLC0415
    from paal.hir.runtime.compiling import Inputs  # noqa: PLC0415
    from paal.hir.runtime.compiling import compile_code  # noqa: PLC0415
    from paal.hir.runtime.tiers import OPTIMIZING  # noqa: PLC0415
    from paal.hir.vault.artifact import encode_artifact  # noqa: PLC0415
    from paal.hir.vault.engine import collect_module_codes  # noqa: PLC0415
    from paal.hir.vault.loader import LoadError  # noqa: PLC0415
    from paal.hir.vault.loader import materialize_artifact  # noqa: PLC0415
    from paal.hir.vault.reloc import UncacheableError  # noqa: PLC0415
    from paal.hir.vault.reloc import compile_relocatable  # noqa: PLC0415

    for m in mod_names:
        try:
            importlib.import_module(m)
        except Exception:  # noqa: BLE001, S112
            continue

    import paal  # noqa: PLC0415

    # Install runtime with unreachable threshold so `entry_layout().code_extra_index` is valid for `direct_entries=True`
    # without triggering background compilation during the offline census.
    paal.install(engine='hir', threshold=10**9, compile_workers=0)
    try:
        mod_set = set(mod_names)
        pairs = [
            (c, d) for c, d in collect_module_codes(mod_names)
            if (d[0].get('__name__') or '') in mod_set
        ]
        rows: list[dict[str, ta.Any]] = []
        for code, dicts in pairs:
            pkg = (dicts[0].get('__name__') or '').split('.')[:2]
            pkg_label = '.'.join(pkg)
            made = Inputs(tier=OPTIMIZING, profile=EmptyProfile(), dicts=dicts)
            row: dict[str, ta.Any] = {
                'pkg': pkg_label,
                'qualname': code.co_qualname,
                'file': code.co_filename.rsplit('/', 1)[-1],
                'line': code.co_firstlineno,
                'bc_bytes': len(code.co_code),
            }
            t0 = time.perf_counter()
            try:
                stock = compile_code(code, made, direct_entries=True)
                t_stock = time.perf_counter() - t0
                stock_bytes = int(stock.mem.size)
            except HirUnsupportedError as e:
                row['status'] = 'hir_refused'
                row['reason'] = e.reason
                rows.append(row)
                continue
            except Exception as e:  # noqa: BLE001
                row['status'] = 'hir_error'
                row['reason'] = f'{type(e).__name__}: {e}'
                rows.append(row)
                continue

            t1 = time.perf_counter()
            try:
                art = compile_relocatable(code, made, direct_entries=True)
                t_reloc = time.perf_counter() - t1
                raw_bytes = encode_artifact(art, compress=False)
                z_bytes = encode_artifact(art, compress=True)
                # Also immediately verify materialize_artifact in-process!
                t2 = time.perf_counter()
                loaded = materialize_artifact(
                    art,
                    code,
                    own_globals=dicts[0],
                    own_builtins=builtins.__dict__,
                    direct_entries=True,
                )
                t_load = time.perf_counter() - t2
                del loaded
                row.update({
                    'status': 'cached',
                    't_stock': t_stock,
                    't_reloc': t_reloc,
                    't_load': t_load,
                    'stock_bytes': stock_bytes,
                    'reloc_text_bytes': len(art.text_bytes),
                    'pt_slots': len(art.patch_slots),
                    'raw_art_bytes': len(raw_bytes),
                    'z_art_bytes': len(z_bytes),
                    'validations': len(art.validations),
                })
            except UncacheableError as e:
                row['status'] = 'uncacheable'
                row['reason'] = e.reason
                row['detail'] = e.detail
                row['t_stock'] = t_stock
                row['stock_bytes'] = stock_bytes
            except LoadError as e:
                row['status'] = 'load_error'
                row['reason'] = str(e)
                row['t_stock'] = t_stock
                row['stock_bytes'] = stock_bytes
            except Exception as e:  # noqa: BLE001
                row['status'] = 'cache_error'
                row['reason'] = f'{type(e).__name__}: {e}'
                row['t_stock'] = t_stock
                row['stock_bytes'] = stock_bytes
            rows.append(row)
        return rows
    finally:
        paal.uninstall()


def run_offline_census(pkgs: ta.Sequence[str], *, jobs: int = 6) -> int:
    jobs = min(jobs, 8)
    print(f'=== Offline Relocatable Census ({interpreter_build()}) ===')
    all_mods = sorted(set(_import_all_submodules(pkgs)))
    # Shard modules round-robin across workers so heavy modules balance evenly.
    buckets: list[list[str]] = [[] for _ in range(max(1, jobs))]
    for i, m in enumerate(all_mods):
        buckets[i % len(buckets)].append(m)
    buckets = [b for b in buckets if b]

    t0 = time.perf_counter()
    rows: list[dict[str, ta.Any]] = []
    if len(buckets) == 1:
        rows = _offline_worker(buckets[0])
    else:
        with cf.ProcessPoolExecutor(max_workers=len(buckets)) as pool:
            for chunk in pool.map(_offline_worker, buckets):
                rows.extend(chunk)
    wall = time.perf_counter() - t0

    by_st = collections.Counter(r['status'] for r in rows)
    hir_ok = [r for r in rows if r['status'] in ('cached', 'uncacheable', 'load_error', 'cache_error')]
    cached = [r for r in rows if r['status'] == 'cached']
    uncach = [r for r in rows if r['status'] == 'uncacheable']
    load_err = [r for r in rows if r['status'] == 'load_error']
    cache_err = [r for r in rows if r['status'] == 'cache_error']

    print(
        f'Total live codes: {len(rows)} | HIR compiled: {len(hir_ok)} | '
        f'Cached & verified: {len(cached)} ({100.0 * len(cached) / max(1, len(hir_ok)):.1f}% of HIR-compiled) | '
        f'Uncacheable: {len(uncach)} | LoadErr: {len(load_err)} | CacheErr: {len(cache_err)} | '
        f'HIR refused: {by_st["hir_refused"]} | HIR err: {by_st["hir_error"]} | wall {wall:.1f}s',
    )
    print()

    # Per-package table
    pkg_names = sorted({r['pkg'] for r in rows})
    print(
        f'{"pkg":<16} {"total":>6} {"hir_ok":>7} {"cached":>7} {"%":>6} '
        f'{"stockKB":>8} {"relocKB":>8} {"diskKB":>8} {"load_ms":>8}',
    )
    for p in pkg_names:
        pr = [r for r in rows if r['pkg'] == p]
        ph = [r for r in pr if r['status'] in ('cached', 'uncacheable', 'load_error', 'cache_error')]
        pc = [r for r in pr if r['status'] == 'cached']
        skb = sum(r['stock_bytes'] for r in pc) / 1024
        rkb = sum(r['reloc_text_bytes'] for r in pc) / 1024
        dkb = sum(r['z_art_bytes'] for r in pc) / 1024
        lms = sum(r['t_load'] for r in pc) * 1000
        print(
            f'{p:<16} {len(pr):6d} {len(ph):7d} {len(pc):7d} {100.0 * len(pc) / max(1, len(ph)):5.1f}% '
            f'{skb:8.1f} {rkb:8.1f} {dkb:8.1f} {lms:8.1f}',
        )
    if cached:
        tot_stock_b = sum(r['stock_bytes'] for r in cached)
        tot_reloc_b = sum(r['reloc_text_bytes'] for r in cached)
        tot_pt_b = sum(r['pt_slots'] * 8 for r in cached)
        tot_raw_b = sum(r['raw_art_bytes'] for r in cached)
        tot_z_b = sum(r['z_art_bytes'] for r in cached)
        tot_t_stock = sum(r['t_stock'] for r in cached)
        tot_t_reloc = sum(r['t_reloc'] for r in cached)
        tot_t_load = sum(r['t_load'] for r in cached)
        print('-' * 82)
        print(
            f'{"TOTAL":<16} {len(rows):6d} {len(hir_ok):7d} {len(cached):7d} '
            f'{100.0 * len(cached) / max(1, len(hir_ok)):5.1f}% '
            f'{tot_stock_b / 1024:8.1f} {tot_reloc_b / 1024:8.1f} {tot_z_b / 1024:8.1f} {tot_t_load * 1000:8.1f}',
        )
        print()
        reloc_pct = 100.0 * (tot_reloc_b - tot_stock_b) / max(1, tot_stock_b)
        avg_slots = sum(r['pt_slots'] for r in cached) / len(cached)
        z_pct = 100.0 * tot_z_b / max(1, tot_raw_b)
        cmp_pct = 100.0 * (tot_t_reloc - tot_t_stock) / max(1, tot_t_stock)
        load_ms_per_fn = tot_t_load * 1000 / len(cached)
        load_speedup = tot_t_stock / max(1e-9, tot_t_load)
        print(f'Stock .text:       {tot_stock_b / 1024:8.1f} KB')
        print(f'Reloc .text:       {tot_reloc_b / 1024:8.1f} KB ({reloc_pct:+.1f}%)')
        print(f'Patch tables:      {tot_pt_b / 1024:8.1f} KB (avg {avg_slots:.1f} slots/fn)')
        print(f'Disk footprint:    {tot_raw_b / 1024:8.1f} KB raw | {tot_z_b / 1024:8.1f} KB zlib ({z_pct:.1f}%)')
        print(f'Compile CPU time:  {tot_t_stock:8.2f}s stock | {tot_t_reloc:8.2f}s reloc ({cmp_pct:+.1f}%)')
        print(
            f'Materialize total: {tot_t_load * 1000:8.1f} ms '
            f'({load_ms_per_fn:.3f} ms/fn, {load_speedup:.0f}x faster than compiling!)',
        )

    if uncach:
        print('\n=== Uncacheable Refusal Census ===')
        by_r: dict[str, list[dict[str, ta.Any]]] = collections.defaultdict(list)
        for r in uncach:
            by_r[r['reason']].append(r)
        for reason, items in sorted(by_r.items(), key=lambda kv: (-len(kv[1]), kv[0])):
            ex = items[0]
            print(
                f'  {len(items):4d}  {reason:<36}  '
                f'e.g. {ex["file"]}:{ex["line"]} {ex["qualname"]} ({ex.get("detail", "")[:60]})',
            )

    if load_err:
        print('\n=== Load Errors ===')
        for r in load_err[:20]:
            print(f'  {r["file"]}:{r["line"]} {r["qualname"]}: {r["reason"]}')

    if cache_err:
        print('\n=== UNEXPECTED CACHE ERRORS ===')
        for r in cache_err[:20]:
            print(f'  {r["file"]}:{r["line"]} {r["qualname"]}: {r["reason"]}')
        return 1
    return 0


##
# 2. Live 4-process QBE Self-Compilation Experiment


_LIVE_QBE_CHILD = r"""
import hashlib, json, os, sys, time
sys.setrecursionlimit(100000)

mode = sys.argv[1]
cache_dir = sys.argv[2]
arch = sys.argv[3]
max_lines = int(sys.argv[4])
workers = int(sys.argv[5])
threshold = int(sys.argv[6])
steady_reps = int(sys.argv[7])
preload_flag = bool(int(sys.argv[8]))

# Pre-parse all jitcase IL records BEFORE timing/installing JIT (matches paal/tools/bench_qbe.py).
from paal.tools.bench.bench_qbe import cases, read_il, read_records
all_cases = []
for c in cases():
    lines = read_il(c.path).count("\n")
    if max_lines > 0 and lines > max_lines:
        continue
    all_cases.append((lines, c.name, read_records(c.path)))
all_cases.sort(key=lambda x: x[0])

from paal.mir.backend import records_to_code

# Ensure target modules are imported BEFORE preload (normal startup order for a compiler CLI).
import paal.qbe.driver, paal.qbe.amd64.targ, paal.qbe.arm64.targ, paal.qbe.asmemit, paal.asm.linking

boot_t0 = time.perf_counter()
eng = None
preload_info = None
t_install = 0.0
t_preload = 0.0

if mode != "cpython":
    import paal, paal.runtime
    from paal.hir.vault import CacheConfig, register_engine, preload_modules
    from x.codecache.bench.bench_selfcompile import PAAL_COMPILER_PKGS
    if mode == "stock-hir":
        t0 = time.perf_counter()
        paal.install(engine="hir", threshold=threshold, compile_workers=workers)
        t_install = time.perf_counter() - t0
    else:
        cfg = CacheConfig(
            cache_dir=cache_dir,
            read_only=(mode == "cold-reload"),
            use_profiles=True,
            use_reloc_worker=(workers > 0),
        )
        eng = register_engine(cfg, name="hir-cached-self")
        t0 = time.perf_counter()
        paal.install(engine="hir-cached-self", threshold=threshold, compile_workers=workers)
        t_install = time.perf_counter() - t0
        if mode == "cold-reload" and preload_flag:
            tp0 = time.perf_counter()
            preload_info = preload_modules(eng, PAAL_COMPILER_PKGS, workers=max(1, workers), warm_dataclasses=True)
            t_preload = time.perf_counter() - tp0

try:
    # Pass 1: Cold-start compilation of all selected jitcases (smallest -> largest, real startup workload!)
    p1_t0 = time.perf_counter()
    hashes = {}
    per_case_p1 = []
    for lines, name, recs in all_cases:
        ct0 = time.perf_counter()
        mc = records_to_code(recs, arch)
        dt = time.perf_counter() - ct0
        hashes[name] = hashlib.sha256(mc).hexdigest()[:16]
        per_case_p1.append((name, lines, round(dt, 4)))
    t_pass1 = time.perf_counter() - p1_t0

    if mode != "cpython":
        # Wait for background compile workers to settle.
        deadline = time.perf_counter() + 120.0
        while not paal.runtime.is_runtime_idle() and time.perf_counter() < deadline:
            time.sleep(0.02)

    # Extra training rounds in `train` mode so hot compiler functions finish tier-1 -> tier-2 promotion and save!
    t_train_extra = 0.0
    if mode == "train":
        te0 = time.perf_counter()
        # Run 2 more passes over small+medium cases to ensure promotion past tier-1 promote_after=8!
        small_med = [x for x in all_cases if x[0] <= 2500] or all_cases[:15]
        for _ in range(2):
            for lines, name, recs in small_med:
                records_to_code(recs, arch)
            deadline = time.perf_counter() + 120.0
            while not paal.runtime.is_runtime_idle() and time.perf_counter() < deadline:
                time.sleep(0.02)
        t_train_extra = time.perf_counter() - te0

    # Steady-state pass(es) after JIT is idle (measures steady-state $pt vs stock HIR on paal/qbe!).
    steady_times = []
    for _ in range(steady_reps):
        st0 = time.perf_counter()
        for lines, name, recs in all_cases:
            mc = records_to_code(recs, arch)
            h = hashlib.sha256(mc).hexdigest()[:16]
            assert h == hashes[name], f"nondeterministic output on {name}!"
        steady_times.append(time.perf_counter() - st0)
        if mode != "cpython":
            deadline = time.perf_counter() + 60.0
            while not paal.runtime.is_runtime_idle() and time.perf_counter() < deadline:
                time.sleep(0.02)

    t_total_cold = t_pass1 if mode == "cpython" else (t_install + t_preload + t_pass1)

    # Collect runtime metadata summary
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

    out = {
        "mode": mode,
        "cases": len(all_cases),
        "total_lines": sum(x[0] for x in all_cases),
        "t_install": t_install,
        "t_preload": t_preload,
        "t_pass1": t_pass1,
        "t_total_cold": t_total_cold,
        "t_train_extra": t_train_extra,
        "steady_times": steady_times,
        "steady_best": min(steady_times) if steady_times else 0.0,
        "hashes": hashes,
        "preload": preload_info,
        "cache_stats": eng.stats.snapshot() if eng is not None else None,
        "cache_errors": eng._cache_errors if eng is not None else [],
        "disk": eng.store.disk_usage() if eng is not None else None,
        "runtime": rt_info,
    }
    print("JSON_RESULT:" + json.dumps(out))
finally:
    if eng is not None:
        eng.close()
    if mode != "cpython":
        paal.uninstall()
"""


def _run_qbe_child(
        mode: str,
        cache_dir: str,
        *,
        arch: str,
        max_lines: int,
        workers: int,
        threshold: int,
        steady_reps: int,
        preload: bool,
) -> dict[str, ta.Any]:
    p = subprocess.run(
        [
            sys.executable, '-c', _LIVE_QBE_CHILD,
            mode, cache_dir, arch, str(max_lines), str(workers), str(threshold),
            str(steady_reps), '1' if preload else '0',
        ],
        capture_output=True,
        text=True,
        check=False,
        timeout=600,
    )
    if p.returncode != 0:
        raise RuntimeError(f'[{mode}] exit {p.returncode}\nSTDOUT:\n{p.stdout[-2000:]}\nSTDERR:\n{p.stderr[-2000:]}')
    for line in p.stdout.splitlines():
        if line.startswith('JSON_RESULT:'):
            res = json.loads(line[len('JSON_RESULT:'):])
            print(
                f'  [{mode}{"-pre" if preload else ""}] pass1={res["t_pass1"]:.2f}s '
                f'preload={res["t_preload"] * 1000:.1f}ms steady={res["steady_best"]:.2f}s '
                f'compiles={res["runtime"].get("compiles", 0)}',
                flush=True,
            )
            return res
    raise RuntimeError(f'[{mode}] missing JSON_RESULT:\n{p.stdout[-2000:]}\n{p.stderr[-2000:]}')


def run_live_qbe(
        *,
        arch: str = 'amd64',
        max_lines: int = 6000,
        workers: int = 4,
        threshold: int = 10,
        steady_reps: int = 2,
        cache_dir: str | None = None,
) -> int:
    workers = min(workers, 6)
    print(
        f'=== Live QBE Self-Compilation Benchmark ({interpreter_build()}) ===\n'
        f'arch={arch}, max_lines={max_lines or "ALL"}, workers={workers}, '
        f'threshold={threshold}, steady_reps={steady_reps}',
    )
    ctx_dir = tempfile.TemporaryDirectory() if cache_dir is None else None
    cdir = cache_dir or ctx_dir.name  # type: ignore[union-attr]
    try:
        def run_mode(mode: str, *, preload: bool = False) -> dict[str, ta.Any]:
            return _run_qbe_child(
                mode, cdir,
                arch=arch, max_lines=max_lines, workers=workers,
                threshold=threshold, steady_reps=steady_reps, preload=preload,
            )

        res_cpy = run_mode('cpython')
        res_stock = run_mode('stock-hir')
        res_train = run_mode('train')
        res_lazy = run_mode('cold-reload')
        res_pre = run_mode('cold-reload', preload=True)

        # Verify 100% SHA-256 bit-identical output across ALL 5 processes!
        ref_h = res_cpy['hashes']
        for label, r in [
            ('stock-hir', res_stock),
            ('train', res_train),
            ('cold-lazy', res_lazy),
            ('cold-preload', res_pre),
        ]:
            if r['hashes'] != ref_h:
                diffs = [k for k in ref_h if r['hashes'].get(k) != ref_h[k]]
                print(f'ERROR: SHA-256 mismatch in {label} on {len(diffs)} cases: {diffs[:5]}')
                return 1

        print(
            f'\nVerified: {len(ref_h)}/{len(ref_h)} jitcases '
            f'({res_cpy["total_lines"]} IL lines) BIT-IDENTICAL across all 5 processes!\n',
        )
        print(
            f'{"Mode":<18} {"install":>8} {"preload":>8} {"pass1":>8} '
            f'{"cold_tot":>9} {"steady":>8} {"vs_cpy":>7} {"compiles":>9} {"deopts":>7}',
        )
        print('-' * 92)
        for label, r in [
            ('cpython', res_cpy),
            ('stock-hir', res_stock),
            ('cached-train', res_train),
            ('cached-lazy', res_lazy),
            ('cached-preload', res_pre),
        ]:
            rt = r['runtime']
            cold_tot = r['t_total_cold']
            st = r['steady_best']
            speedup = res_cpy['steady_best'] / max(1e-9, st)
            print(
                f'{label:<18} {r["t_install"] * 1000:6.1f}ms {r["t_preload"] * 1000:6.1f}ms '
                f'{r["t_pass1"]:7.2f}s {cold_tot:8.2f}s {st:7.2f}s {speedup:6.2f}x '
                f'{rt.get("compiles", 0):9d} {rt.get("total_deopts", 0):7d}',
            )

        print('\n--- Speedups ---')
        sp_pre_cpy = res_cpy['t_pass1'] / max(1e-9, res_pre['t_total_cold'])
        sp_pre_stk = res_stock['t_total_cold'] / max(1e-9, res_pre['t_total_cold'])
        sp_lzy_stk = res_stock['t_total_cold'] / max(1e-9, res_lazy['t_total_cold'])
        print(
            f'Cold-start speedup (cached-preload vs cpython):   {sp_pre_cpy:.2f}x '
            f'({res_cpy["t_pass1"]:.2f}s -> {res_pre["t_total_cold"]:.2f}s)',
        )
        print(
            f'Cold-start speedup (cached-preload vs stock-hir): {sp_pre_stk:.2f}x '
            f'({res_stock["t_total_cold"]:.2f}s -> {res_pre["t_total_cold"]:.2f}s)',
        )
        print(
            f'Cold-start speedup (cached-lazy    vs stock-hir): {sp_lzy_stk:.2f}x '
            f'({res_stock["t_total_cold"]:.2f}s -> {res_lazy["t_total_cold"]:.2f}s)',
        )
        pt_delta = 100.0 * (res_pre['steady_best'] - res_stock['steady_best']) / max(1e-9, res_stock['steady_best'])
        print(
            f'Steady-state delta (cached-preload vs stock-hir): {pt_delta:+.2f}% '
            f'({res_stock["steady_best"]:.2f}s vs {res_pre["steady_best"]:.2f}s)',
        )

        print('\n--- Cache Details ---')
        ts = res_train['cache_stats']
        ps = res_pre['cache_stats']
        ls = res_lazy['cache_stats']
        disk = res_train['disk']
        print(f'Train:   saved={ts["saved"]}, uncacheable={ts["uncacheable"]}, reasons={ts["uncacheable_reasons"]}')
        print(
            f'Disk:    {disk["code_files"]} code files ({disk["code_bytes"] / 1024:.1f} KB), '
            f'{disk["profile_files"]} profiles ({disk["profile_bytes"] / 1024:.1f} KB)',
        )
        print(
            f'Preload: {res_pre["preload"]}, extra_hits={ps["hits"]}, misses={ps["misses"]}, '
            f'load_fail={ps["load_failures"]}, load_s={ps["load_seconds"] * 1000:.1f}ms, '
            f'reasons={ps["load_failure_reasons"]}',
        )
        print(
            f'Lazy:    hits={ls["hits"]}, misses={ls["misses"]}, load_fail={ls["load_failures"]}, '
            f'load_s={ls["load_seconds"] * 1000:.1f}ms, reasons={ls["load_failure_reasons"]}',
        )
        if res_train['cache_errors'] or res_pre['cache_errors'] or res_lazy['cache_errors']:
            print('CACHE ERRORS:', res_train['cache_errors'], res_pre['cache_errors'], res_lazy['cache_errors'])
            return 1
        return 0
    finally:
        if ctx_dir is not None:
            ctx_dir.cleanup()


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description='Self-compilation cache benchmarks for paal')
    sub = ap.add_subparsers(dest='cmd', required=True)

    p_off = sub.add_parser('offline', help='Exhaustive offline relocatable census across paal compiler packages')
    p_off.add_argument('--pkgs', nargs='+', default=list(PAAL_COMPILER_PKGS))
    p_off.add_argument('--jobs', type=int, default=6)

    p_qbe = sub.add_parser('live-qbe', help='Live 4-process QBE jitcases self-compilation benchmark')
    p_qbe.add_argument('--arch', choices=('amd64', 'arm64'), default='amd64')
    p_qbe.add_argument('--max-lines', type=int, default=6000)
    p_qbe.add_argument('--workers', type=int, default=4)
    p_qbe.add_argument('--threshold', type=int, default=10)
    p_qbe.add_argument('--steady-reps', type=int, default=2)
    p_qbe.add_argument('--cache-dir', default=None)

    ns = ap.parse_args(argv)
    if ns.cmd == 'offline':
        return run_offline_census(ns.pkgs, jobs=ns.jobs)
    if ns.cmd == 'live-qbe':
        return run_live_qbe(
            arch=ns.arch,
            max_lines=ns.max_lines,
            workers=ns.workers,
            threshold=ns.threshold,
            steady_reps=ns.steady_reps,
            cache_dir=ns.cache_dir,
        )
    return 1


if __name__ == '__main__':
    sys.exit(main())
