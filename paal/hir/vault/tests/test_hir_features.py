"""
Cross-process HIR feature matrix tests: train & persist in Process 1, reload in Process 2 (with shifted ASLR
and artificially shifted type/function version tags!), execute natively, and verify exact outputs + high hit rate.

Tests all three runtime configurations:
- eval-frame hook + direct_entries=True (default)
- eval-frame hook + direct_entries=False (call_stats=True, proving native_calls > 0!)
- hookless=True (entry_mode='vectorcall') + direct_entries=True
- eager boot-time `preload_modules` on `_fixtures`!
"""
import json
import tempfile
import textwrap

import pytest

from . import _fixtures
from ._phases import Phases


##


_RUNNER = textwrap.dedent("""
import json, sys, time
import paal, paal.runtime
from paal.hir.vault import CacheConfig, code_key_hex, register_engine, preload_modules

cache_dir = sys.argv[1]
phase = sys.argv[2]
mode = sys.argv[3]

if phase == "reload":
    # Allocate 200 dummy types & assign versions BEFORE importing _fixtures to shift all tp_version_tag values!
    _dummies = [type(f"_ShiftDummy{i}", (), {"k": i}) for i in range(200)]
    for d in _dummies:
        paal._rt.type_version(d)

from paal.hir.vault.tests import _fixtures

cfg = CacheConfig(cache_dir=cache_dir)
eng = register_engine(cfg, name="hir-cached-matrix")

install_kw = dict(engine="hir-cached-matrix", threshold=2, compile_workers=0)
if mode == "call_stats":
    install_kw["call_stats"] = True
    install_kw["direct_entries"] = False
elif mode == "direct":
    install_kw["direct_entries"] = True
elif mode == "hookless":
    install_kw["hookless"] = True
    install_kw["direct_entries"] = True
elif mode == "preload":
    install_kw["direct_entries"] = True
else:
    raise ValueError(mode)

paal.install(**install_kw)
try:
    if mode == "call_stats":
        # Keep the harness driver interpreted in `call_stats` mode so it does not splice workload functions
        # away and every workload function's own reloaded code object records `native_calls > 0`!
        paal.disable_code(_fixtures.run_all_workloads)
    preload_info = None
    if phase == "reload" and mode == "preload":
        preload_info = preload_modules(eng, ("paal.hir.vault.tests._fixtures",))

    last = None
    if phase == "train":
        # Trigger threshold=2 Tier-1 compilation for `run_all_workloads` and all 17 workloads and drain the queue
        # first so every function starts Tier-1 at 0 calls in lockstep. Otherwise, under load `run_all_workloads`
        # (enqueued first) can attach Tier-1 mid-round, reach `FIRST.promote_after` (16) a round earlier than
        # later-queued loop-free workloads (e.g. `fn_mutate_dep_target`), and splice them inline before they ever
        # hit 16 standalone Tier-1 calls.
        for _ in range(2):
            res = _fixtures.run_all_workloads()
            if last is not None:
                assert res == last, f"result drift on warmup: {res} != {last}"
            last = res
        deadline = time.perf_counter() + 20.0 * float(__import__("os").environ.get("A64_PATIENCE", "1.0"))
        while not paal.runtime.is_runtime_idle() and time.perf_counter() < deadline:
            time.sleep(0.01)

        # Run rounds alternating execution + compile-queue drain until every workload function reaches
        # settled optimizing tier (>= FIRST.promote_after=16 calls per round so all loop-free workloads enqueue
        # optimizing compiles on the same call #16 as `run_all_workloads` before it can splice them inline).
        for rnd in range(12):
            for _ in range(20):
                res = _fixtures.run_all_workloads()
                if last is not None:
                    assert res == last, f"result drift on rnd {rnd}: {res} != {last}"
                last = res
            deadline = time.perf_counter() + 20.0 * float(__import__("os").environ.get("A64_PATIENCE", "1.0"))
            while not paal.runtime.is_runtime_idle() and time.perf_counter() < deadline:
                time.sleep(0.01)
            all_opt = all(
                (md := paal.get_compiled_metadata(fn.__code__)) is not None and
                md.get("tier") == "optimizing" and not md.get("held_back")
                for fn in _fixtures.ALL_WORKLOAD_FUNCS
            )
            if all_opt:
                break
    else:
        for rnd in range(4):
            for _ in range(10):
                res = _fixtures.run_all_workloads()
                if last is not None:
                    assert res == last
                last = res
            deadline = time.perf_counter() + 10.0 * float(__import__("os").environ.get("A64_PATIENCE", "1.0"))
            while not paal.runtime.is_runtime_idle() and time.perf_counter() < deadline:
                time.sleep(0.01)

    # Run 5 more iterations after queue drains so reloaded/compiled code runs natively!
    for _ in range(5):
        res = _fixtures.run_all_workloads()
        assert res == last

    func_info = {}
    for fn in _fixtures.ALL_WORKLOAD_FUNCS:
        st = paal._rt.get_code_state(fn.__code__)
        md = paal.get_compiled_metadata(fn.__code__)
        func_info[fn.__name__] = {
            "state": st["state"],
            "native_calls": st["native_calls"],
            "deopts": st["deopts"],
            "tier": md.get("tier") if md else None,
            "saved": bool(eng.store.load_variants(code_key_hex(fn.__code__))),
            "from_cache": bool(md.get("from_disk_cache")) if md else False,
        }

    out = {
        "results": last,
        "stats": eng.stats.snapshot(),
        "cache_errors": eng._cache_errors,
        "engine_errors": [(e.qualname, e.traceback) for e in eng.errors],
        "disk": eng.store.disk_usage(),
        "funcs": func_info,
        "preload": preload_info,
    }
    print("JSON_RESULT:" + json.dumps(out))
finally:
    paal.uninstall()
""")


def _run_phase(phases: Phases, cache_dir: str, phase: str, mode: str) -> dict:
    p = phases.run(_RUNNER, cache_dir, phase, mode, label=phase)
    assert p.returncode == 0, f'[{phase}/{mode}] rc={p.returncode}\nSTDOUT:\n{p.stdout}\nSTDERR:\n{p.stderr}'
    for line in p.stdout.splitlines():
        if line.startswith('JSON_RESULT:'):
            return json.loads(line[len('JSON_RESULT:'):])
    raise AssertionError(f'missing JSON_RESULT in output:\n{p.stdout}\n{p.stderr}')


@pytest.mark.parametrize('mode', ['call_stats', 'direct', 'hookless', 'preload'])
def test_cross_process_full_hir_matrix(mode: str) -> None:
    with tempfile.TemporaryDirectory() as d:
        phases = Phases()
        train = _run_phase(phases, d, 'train', mode)
        assert not train['cache_errors'], f'cache_errors on train/{mode}: {train["cache_errors"]}'
        assert not train['engine_errors'], f'engine_errors on train/{mode}: {train["engine_errors"]}'
        assert train['stats']['saved'] >= 17, f'too few saved on train/{mode}: {train["stats"]}'
        # Note: `_fixtures` also calls stdlib helpers (e.g. `functools.cached_property.__get__`, `dataclasses`,
        # `abc` internals) which may include `<locals>` helpers; assert ALL 17 workload functions themselves saved!
        # (By what is on disk, not by tier: optimizing code that is `held_back` for a callee's profile is not saved -
        # with the machine several times oversubscribed a function can be left that way for good, optimized before
        # its one callee had first-tier code - and code that was saved may since have been compiled again.)
        train_saved_workloads = [name for name, info in train['funcs'].items() if info['saved']]
        # Note: in modes where `run_all_workloads` compiles (`direct`, `hookless`, `preload`), `fn_spliced_exception`
        # leaves in its hinted `'first'` tier (on `ValueError` inside `_inner_may_raise`) and must redo an unhinted
        # `'first'` compile. If `run_all_workloads` optimizes and splices `fn_spliced_exception` inline first, its
        # standalone code object is never entered again and legitimately stays at tier `'first'` (its body is saved
        # spliced inside `run_all_workloads`). In `call_stats` mode `run_all_workloads` is disabled so all 17 save.
        allowed_unsaved = set() if mode == 'call_stats' else {'fn_spliced_exception'}
        unsaved = sorted(set(train['funcs']) - set(train_saved_workloads))
        assert set(unsaved) <= allowed_unsaved, f'not saved on train/{mode}: {unsaved} {train["stats"]}'

        reload = _run_phase(phases, d, 'reload', mode)
        assert not reload['cache_errors'], f'cache_errors on reload/{mode}: {reload["cache_errors"]}'
        assert not reload['engine_errors'], f'engine_errors on reload/{mode}: {reload["engine_errors"]}'
        assert reload['results'] == train['results']

        if mode == 'preload':
            assert reload['preload'] is not None
            assert reload['preload']['loaded'] >= 15, f'preload stats: {reload["preload"]} {reload["stats"]}'
        else:
            assert reload['stats']['hits'] >= 15, f'too few reload hits on {mode}: {reload["stats"]}'

        # Every workload function should run from disk cache!
        # Note: `fn_own_dict_and_delete` and `fn_spliced_exception` intentionally raise exceptions inside
        # spliced callees on every call, and `fn_globals_and_module` executes `STORE_GLOBAL` (which leaves at
        # offset 2 on every call identically in stock `HirEngine`).
        expected_deopt_funcs = {'fn_own_dict_and_delete', 'fn_spliced_exception', 'fn_globals_and_module'}
        cached_funcs = [name for name, info in reload['funcs'].items() if info['from_cache']]
        # In `call_stats` and `preload` modes, all 3 intentional-deopt fixtures execute from call #1 of the 45-call
        # reload loop and cross `PAAL_DEOPT_STORM // 2 == 32` deopts after loading from disk cache
        # (`hits`/`loaded >= 15`),
        # triggering an in-process storm recompile on all 3 while all 14 non-deopt workloads stay `from_cache=True`.
        non_deopt_workloads = {f.__name__ for f in _fixtures.ALL_WORKLOAD_FUNCS} - expected_deopt_funcs
        assert non_deopt_workloads.issubset(set(cached_funcs)), (
            f'missing={non_deopt_workloads - set(cached_funcs)}, funcs={reload["funcs"]}'
        )
        assert len(cached_funcs) >= (14 if mode in ('call_stats', 'preload') else 15), (
            f'cached_funcs={cached_funcs}, funcs={reload["funcs"]}'
        )
        if mode == 'call_stats':
            for name in cached_funcs:
                assert reload['funcs'][name]['native_calls'] > 0, f'{name} never ran native!'
                if name not in expected_deopt_funcs:
                    assert reload['funcs'][name]['deopts'] == 0, f'{name} deopted: {reload["funcs"][name]}'
