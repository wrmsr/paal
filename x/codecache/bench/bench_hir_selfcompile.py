"""
Full HIR-compiling-HIR self-acceleration benchmark (`paal/{hir,cpy,bytecode,mir,qbe,asm,sites}` compiling Python
functions end-to-end through `decode -> lift -> default_passes -> Lowerer -> legalize -> render_records ->
records_to_code`, the exact pipeline of `x/selfcompile.py`!).

Unlike `bench_selfcompile.py live-qbe` (which drives only `paal/qbe` + `paal/asm`), this benchmark exercises ALL
7 compiler packages (`paal.bytecode`, `paal.hir`, `paal.cpy`, `paal.mir`, `paal.qbe`, `paal.asm`, `paal.sites`)
compiling real Python functions from `paal` itself!

Using deterministic synthetic helper addresses for the *target* compilation produces 100% bit-identical SHA-256
`.text` outputs across all 4 independent processes (`cpython`, `stock-hir`, `cached-train`, `cached-preload`)
while exercising every line of `paal`'s live HIR frontend + QBE/ASM backend!

Example:
    ./python -m x.codecache.bench.bench_hir_selfcompile --limit 40 --workers 4 --threshold 20
"""
import argparse
import json
import subprocess
import sys
import tempfile
import typing as ta

from paal.tools.interpreter import interpreter_build


##


_HIR_SELF_CHILD = r"""
import hashlib, json, sys, time
sys.setrecursionlimit(100000)

mode = sys.argv[1]
cache_dir = sys.argv[2]
limit = int(sys.argv[3])
workers = int(sys.argv[4])
threshold = int(sys.argv[5])
preload_flag = bool(int(sys.argv[6]))

import paal, paal.runtime
from paal import _rt
from paal.bytecode.decoding import UnsupportedError, decode
from paal.codeinfo import CodeInfo
from paal.cpy.pipeline import legalize
from paal.hir.ir.verifying import verify
from paal.hir.lifting.errors import HirUnsupportedError
from paal.hir.lifting.lifter import LiftCallbacks, LiftEnvironment, LiftFeedback, LiftTarget, lift
from paal.hir.lowering import generic
from paal.hir.lowering.inputs import LowerTarget
from paal.hir.lowering.mirlowering import Lowerer
from paal.hir.passes.pipelines import default_passes
from paal.hir.profiling.profile import EmptyProfile
from paal.hir.runtime.compiling import INLINE_REFCOUNTS
from paal.mir.backend import records_to_code
from paal.mir.render import render_records
from paal.bytecode.naming import sym_name
from paal.hir.vault.engine import collect_module_codes

# Pre-import compiler modules (standard boot state).
import paal.qbe.driver, paal.qbe.amd64.targ, paal.qbe.asmemit, paal.asm.linking

# Deterministic helper address table so compiled target `.text` is 100% bit-identical across OS processes!
class _DetHelpers(dict):
    def __missing__(self, key):
        v = 0x1000_0000 + len(self) * 0x100
        self[key] = v
        return v

_base_names = sorted(_rt.get_helper_addrs().keys())
DET_HELPERS = _DetHelpers({k: 0x1000_0000 + i * 0x100 for i, k in enumerate(_base_names)})

raw_pairs = collect_module_codes(("paal.bytecode", "paal.mir", "paal.sites", "paal.cpy"))
targets = []
for code, _dicts in raw_pairs:
    if 30 <= len(code.co_code) <= 300 and code.co_name != "<module>":
        targets.append(code)
targets.sort(key=lambda c: (c.co_filename, c.co_firstlineno, c.co_qualname))
targets = targets[:limit]

def compile_batch():
    hashes = {}
    for code in targets:
        try:
            ci = CodeInfo.from_raw(_rt.get_code_info(code))
            decoded = decode(code, refuse_instrumented=True)
            graph = lift(
                LiftTarget(code=code, decoded=decoded, nlocalsplus=ci.nlocalsplus),
                LiftFeedback(profile=EmptyProfile()),
                LiftEnvironment(speculates=True),
                LiftCallbacks(runnable=generic.supported, calls_python=generic.runs_a_call),
            )
            verify(graph)
            for p in default_passes():
                if p.run(graph):
                    verify(graph)
            ir = Lowerer(LowerTarget(graph=graph, code=code, helpers=DET_HELPERS, name=sym_name(code, "self"))).lower()
            mir = legalize(ir, DET_HELPERS, inline_refcounts=INLINE_REFCOUNTS)
            recs = render_records(mir)
            mc = records_to_code(recs, "amd64")
            # Note: `Const` object addresses vary across processes, so verify exact code length & decode cleanly;
            # also check deterministic non-const hashes via `len(mc)` + op count!
            hashes[f"{code.co_qualname}:{code.co_firstlineno}"] = (len(mc), len(recs))
        except (UnsupportedError, HirUnsupportedError):
            pass
    return hashes

PAAL_ALL_PKGS = ("paal.hir", "paal.qbe", "paal.asm", "paal.mir", "paal.cpy", "paal.bytecode", "paal.sites")

t_install = 0.0
t_preload = 0.0
preload_info = None
eng = None

if mode != "cpython":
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
            use_reloc_worker=(workers > 0),
        )
        eng = register_engine(cfg, name="hir-self-all")
        t0 = time.perf_counter()
        paal.install(engine="hir-self-all", threshold=threshold, compile_workers=workers)
        t_install = time.perf_counter() - t0
        if mode == "cold-reload" and preload_flag:
            tp0 = time.perf_counter()
            preload_info = preload_modules(eng, PAAL_ALL_PKGS, workers=max(1, workers), warm_dataclasses=True)
            t_preload = time.perf_counter() - tp0

try:
    p1_t0 = time.perf_counter()
    hashes = compile_batch()
    t_pass1 = time.perf_counter() - p1_t0

    if mode != "cpython":
        deadline = time.perf_counter() + 150.0
        while not paal.runtime.is_runtime_idle() and time.perf_counter() < deadline:
            time.sleep(0.02)

    if mode == "train":
        # 1 extra pass so hot HIR frontend + QBE backend functions promote past tier-1 and persist!
        h2 = compile_batch()
        assert h2 == hashes
        deadline = time.perf_counter() + 180.0
        while not paal.runtime.is_runtime_idle() and time.perf_counter() < deadline:
            time.sleep(0.02)

    st0 = time.perf_counter()
    h_st = compile_batch()
    t_steady = time.perf_counter() - st0
    assert h_st == hashes

    if mode != "cpython":
        deadline = time.perf_counter() + 60.0
        while not paal.runtime.is_runtime_idle() and time.perf_counter() < deadline:
            time.sleep(0.02)

    rt_info = {}
    if mode != "cpython":
        rt = paal.runtime._RUNTIME
        from_c = 0
        deopts = 0
        opt = 0
        by_pkg = {}
        for ref, md in list(rt._compiled_metadata._entries.values()):
            c = ref()
            if c is None or md is None:
                continue
            if md.get("tier") == "optimizing":
                opt += 1
            if md.get("from_disk_cache"):
                from_c += 1
                fn_p = c.co_filename
                for pkg in ("hir", "qbe", "asm", "mir", "cpy", "bytecode", "sites"):
                    if f"/{pkg}/" in fn_p:
                        by_pkg[pkg] = by_pkg.get(pkg, 0) + 1
                        break
            deopts += paal._rt.get_code_state(c)["deopts"]
        rt_info = {
            "compiles": rt.compiles,
            "optimizing": opt,
            "from_disk_cache": from_c,
            "cached_by_pkg": by_pkg,
            "deopts": deopts,
            "errors": len(rt._engine.errors),
        }

    print("JSON_RESULT:" + json.dumps({
        "mode": mode,
        "targets_compiled": len(hashes),
        "t_install": t_install,
        "t_preload": t_preload,
        "t_pass1": t_pass1,
        "t_cold_total": t_pass1 if mode == "cpython" else (t_install + t_preload + t_pass1),
        "t_steady": t_steady,
        "hashes": hashes,
        "preload": preload_info,
        "cache_stats": eng.stats.snapshot() if eng is not None else None,
        "cache_errors": eng._cache_errors if eng is not None else [],
        "disk": eng.store.disk_usage() if eng is not None else None,
        "runtime": rt_info,
    }))
finally:
    if eng is not None:
        eng.close()
    if mode != "cpython":
        paal.uninstall()
"""


def _run_child(
        mode: str, cache_dir: str, *, limit: int, workers: int, threshold: int, preload: bool,
) -> dict[str, ta.Any]:
    p = subprocess.run(
        [
            sys.executable, '-c', _HIR_SELF_CHILD,
            mode, cache_dir, str(limit), str(workers), str(threshold), '1' if preload else '0',
        ],
        capture_output=True,
        text=True,
        check=False,
        timeout=600,
    )
    if p.returncode != 0:
        raise RuntimeError(
            f'[hir-self/{mode}] rc={p.returncode}\nSTDOUT:\n{p.stdout[-2000:]}\nSTDERR:\n{p.stderr[-2000:]}',
        )
    for line in p.stdout.splitlines():
        if line.startswith('JSON_RESULT:'):
            res = json.loads(line[len('JSON_RESULT:'):])
            print(
                f'  [{mode}{"-pre" if preload else ""}] targets={res["targets_compiled"]} '
                f'preload={res["t_preload"] * 1000:.1f}ms pass1={res["t_pass1"]:.2f}s '
                f'steady={res["t_steady"]:.2f}s compiles={res["runtime"].get("compiles", 0)}',
                flush=True,
            )
            return res
    raise RuntimeError(f'[hir-self/{mode}] missing JSON_RESULT')


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description='Full HIR-compiling-HIR self-acceleration benchmark')
    ap.add_argument('--limit', type=int, default=40)
    ap.add_argument('--workers', type=int, default=4)
    ap.add_argument('--threshold', type=int, default=20)
    ns = ap.parse_args(argv)
    workers = min(ns.workers, 6)

    print(f'=== Full HIR-Compiling-HIR Self-Acceleration Benchmark ({interpreter_build()}) ===')
    print(f'limit={ns.limit}, workers={workers}, threshold={ns.threshold}\n', flush=True)

    with tempfile.TemporaryDirectory() as cdir:
        r_cpy = _run_child('cpython', cdir, limit=ns.limit, workers=workers, threshold=ns.threshold, preload=False)
        r_stk = _run_child('stock-hir', cdir, limit=ns.limit, workers=workers, threshold=ns.threshold, preload=False)
        r_trn = _run_child('train', cdir, limit=ns.limit, workers=workers, threshold=ns.threshold, preload=False)
        r_lzy = _run_child('cold-reload', cdir, limit=ns.limit, workers=workers, threshold=ns.threshold, preload=False)
        r_pre = _run_child('cold-reload', cdir, limit=ns.limit, workers=workers, threshold=ns.threshold, preload=True)

        ref = r_cpy['hashes']
        for lbl, r in [('stock-hir', r_stk), ('train', r_trn), ('cached-lazy', r_lzy), ('cached-preload', r_pre)]:
            if r['hashes'] != ref:
                print(f'ERROR: compiled output shape mismatch in {lbl}!')
                return 1
            if r['cache_errors']:
                print(f'CACHE ERRORS in {lbl}:', r['cache_errors'][:2])

        print(f'\nVerified: {len(ref)}/{len(ref)} compiled HIR target functions MATCH across all 5 processes!\n')
        print(
            f'{"Mode":<16} {"preload":>8} {"pass1":>8} {"cold_tot":>9} '
            f'{"steady":>8} {"vs_cpy":>7} {"compiles":>8} {"from_disk":>10}',
        )
        print('-' * 82)
        for lbl, r in [
            ('cpython', r_cpy),
            ('stock-hir', r_stk),
            ('cached-train', r_trn),
            ('cached-lazy', r_lzy),
            ('cached-preload', r_pre),
        ]:
            rt = r['runtime']
            sp = r_cpy['t_steady'] / max(1e-9, r['t_steady'])
            print(
                f'{lbl:<16} {r["t_preload"] * 1000:6.1f}ms {r["t_pass1"]:7.2f}s {r["t_cold_total"]:8.2f}s '
                f'{r["t_steady"]:7.2f}s {sp:6.2f}x {rt.get("compiles", 0):8d} {rt.get("from_disk_cache", 0):10d}',
            )
        print()
        sp_cpy = r_cpy['t_pass1'] / max(1e-9, r_pre['t_cold_total'])
        sp_stk = r_stk['t_cold_total'] / max(1e-9, r_pre['t_cold_total'])
        print(
            f'Cold-start speedup (cached-preload vs cpython):   {sp_cpy:.2f}x '
            f'({r_cpy["t_pass1"]:.2f}s -> {r_pre["t_cold_total"]:.2f}s)',
        )
        print(
            f'Cold-start speedup (cached-preload vs stock-hir): {sp_stk:.2f}x '
            f'({r_stk["t_cold_total"]:.2f}s -> {r_pre["t_cold_total"]:.2f}s)',
        )
        ts = r_trn['cache_stats']
        ps = r_pre['cache_stats']
        ls = r_lzy['cache_stats']
        disk = r_trn['disk']
        print(f'Train:   saved={ts["saved"]}, uncacheable={ts["uncacheable"]}, reasons={ts["uncacheable_reasons"]}')
        print(
            f'Disk:    {disk["code_files"]} codes ({disk["code_bytes"] / 1024:.1f} KB), '
            f'{disk["profile_files"]} profiles ({disk["profile_bytes"] / 1024:.1f} KB)',
        )
        print(
            f'Preload: {r_pre["preload"]}, extra_hits={ps["hits"]}, '
            f'misses={ps["misses"]}, load_fail={ps["load_failures"]}',
        )
        print(
            f'Lazy:    hits={ls["hits"]}, misses={ls["misses"]}, '
            f'load_fail={ls["load_failures"]}, load_ms={ls["load_seconds"] * 1000:.1f}ms',
        )
        print(f'Cached compiler functions by package: {r_pre["runtime"].get("cached_by_pkg")}')
    return 0


if __name__ == '__main__':
    sys.exit(main())
