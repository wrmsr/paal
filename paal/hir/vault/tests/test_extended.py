"""
Extended cross-process & cross-arch regression tests for `paal.hir.vault`:
  1. Process-wide direct-entry & generator stub caching (`stubs_cache.py`) on `amd64` + `arm64`.
  2. Private/synthetic `__globals__` dicts (`exec()` + `@dataclass` codegen) across processes.
  3. Standalone arbitrary user script executed as `__main__`.
  4. Python stdlib multi-subsystem workload (`json`, `re`, `urllib`, `difflib`, `tomllib`, `ast`, `csv`, `html`).
  5. Free-threaded parallel preload (`workers=4`) + pure-C `@dataclass` `_ht_cached_keys` pre-seeding.
"""
import json
import os
import tempfile
import textwrap

from .... import _rt
from .... import api
from ....symbols import SymbolTable
from ....targets import Target
from ..loader import patch_arm64_raw
from ..stubs_cache import build_relocatable_stubs
from ..stubs_cache import decode_stub_bundle
from ..stubs_cache import encode_stub_bundle
from ._phases import PATIENCE
from ._phases import Phases
from ._phases import instrumented


##


def test_stubs_cache_amd64_and_arm64() -> None:
    """Build, persist, reload, and execute through cached direct-entry + generator stubs, plus arm64 cross-arch."""

    with tempfile.TemporaryDirectory() as d:
        # Run live execution through reloaded stubs in a fresh subprocess so _entries._STUBS starts empty!
        runner = textwrap.dedent("""
            import json, sys, time
            import paal, paal.runtime
            from paal.hir.lowering import entries as _e
            from paal.hir.vault import CacheConfig, code_key_hex, register_engine, preload_modules
            from paal.hir.vault.stubs_cache import ensure_cached_entry_stubs

            cache_dir = sys.argv[1]
            phase = sys.argv[2]

            def callee(x: int) -> int:
                s = 0
                for i in range(4):
                    s += x + i
                return s

            def gen(n: int):
                for i in range(n):
                    yield i * 3 + 1

            def outer(n: int) -> int:
                acc = 0
                for i in range(n):
                    acc += callee(i)
                for v in gen(n):
                    acc += v
                return acc

            cfg = CacheConfig(cache_dir=cache_dir, read_only=(phase == "reload"))
            eng = register_engine(cfg, name="hir-stubs-test")
            paal.install(engine="hir-stubs-test", threshold=2, compile_workers=0, direct_entries=True)
            try:
                _, stubs_from_c = ensure_cached_entry_stubs(eng.store, read_only=(phase == "reload"), disable_hook=True)
                res = 0
                for _ in range(6):
                    for _ in range(12):
                        res = outer(15)
                    deadline = time.perf_counter() + 20.0 * float(__import__("os").environ.get("A64_PATIENCE", "1.0"))
                    while not paal.runtime.is_runtime_idle() and time.perf_counter() < deadline:
                        time.sleep(0.01)
                md = paal.get_compiled_metadata(outer.__code__) or {}
                print("JSON_RESULT:" + json.dumps({
                    "res": res,
                    "stubs_from_cache": stubs_from_c,
                    "outer_from_cache": bool(md.get("from_disk_cache")),
                    "errors": eng._cache_errors,
                }))
            finally:
                paal.uninstall()
        """)

        phases = Phases()

        def run_phase(phase: str) -> dict:
            p = phases.run(runner, d, phase, label=phase)
            assert p.returncode == 0, f'[{phase}] rc={p.returncode}\n{p.stdout}\n{p.stderr}'
            for ln in p.stdout.splitlines():
                if ln.startswith('JSON_RESULT:'):
                    return json.loads(ln[len('JSON_RESULT:'):])
            raise AssertionError(p.stdout + p.stderr)

        tr = run_phase('train')
        rl = run_phase('reload')
        assert not tr['errors'] and not rl['errors']
        assert tr['res'] == rl['res']
        assert not tr['stubs_from_cache']
        assert rl['stubs_from_cache']
        assert rl['outer_from_cache']

    # Cross-arch arm64 stub build, binary round-trip, and multi-base Arm64Linker patching!
    api.install(engine='hir', threshold=10**9, compile_workers=0)
    try:
        arm_tgt = Target('arm64', 'linux')
        helpers = SymbolTable(_rt.get_helper_addrs())  # noqa: SLF001
        bundle = build_relocatable_stubs(helpers, arm_tgt)
        raw = encode_stub_bundle(bundle)
        dec = decode_stub_bundle(raw)
        assert len(dec.parts) == 6
        assert dec.arch == 'arm64'
        for part in dec.parts:
            assert len(part.arm64_relocs) > 0
            p1 = patch_arm64_raw(
                part.text, base_addr=0x1000_0000, pt_offset=part.pt_offset, arm64_relocs=part.arm64_relocs,
            )
            p2 = patch_arm64_raw(
                part.text, base_addr=0x7FFF_1234_5040, pt_offset=part.pt_offset, arm64_relocs=part.arm64_relocs,
            )
            assert len(p1) == len(part.text) == len(p2)
            assert p1 != p2  # Page-offset ADRP / ADD:lo12 differ across 4KB page offsets!
    finally:
        api.shutdown()


def test_standalone_main_script_and_exec_cross_process() -> None:
    """Arbitrary standalone user script (`__main__`) + dynamically `exec()`'d code with synthetic globals."""

    script_src = textwrap.dedent("""
        import dataclasses as dc
        import json
        import sys
        import time
        import paal
        import paal.runtime
        from paal.hir.vault import CacheConfig, code_key_hex, register_engine, preload_modules

        cache_dir = sys.argv[1]
        phase = sys.argv[2]

        SCALE = 11

        @dc.dataclass
        class Item:
            a: int
            b: int

            def score(self) -> int:
                return self.a * SCALE + self.b

        def make_fn(offset: int):
            def inner(it: Item) -> int:
                return it.score() + offset
            return inner

        SCORER = make_fn(5)

        def user_main(n: int) -> int:
            s = 0
            for i in range(n):
                s += SCORER(Item(i, i + 2))
            return s

        SYNTH_NS = {"K": 3, "B": 7}
        exec(
            "def synth_loop(n):\\n    acc = 0\\n    for i in range(n):\\n"
            "        acc += i * K + B\\n    return acc\\n",
            SYNTH_NS,
        )

        cfg = CacheConfig(cache_dir=cache_dir, read_only=(phase == "reload"))
        eng = register_engine(cfg, name="hir-user-test")
        paal.install(engine="hir-user-test", threshold=2, compile_workers=0)
        try:
            if phase == "reload":
                preload_modules(eng, ("__main__",))
            last = None
            for _ in range(6 if phase == "train" else 3):
                for _ in range(12):
                    last = [user_main(20), SYNTH_NS["synth_loop"](20)]
                deadline = time.perf_counter() + 20.0 * float(__import__("os").environ.get("A64_PATIENCE", "1.0"))
                while not paal.runtime.is_runtime_idle() and time.perf_counter() < deadline:
                    time.sleep(0.01)
            md_u = paal.get_compiled_metadata(user_main.__code__) or {}
            md_s = paal.get_compiled_metadata(SYNTH_NS["synth_loop"].__code__) or {}
            print("JSON_RESULT:" + json.dumps({
                "res": last,
                "user_cached": bool(md_u.get("from_disk_cache")),
                "synth_cached": bool(md_s.get("from_disk_cache")),
                "stats": eng.stats.snapshot(),
                "errors": eng._cache_errors,
            }))
        finally:
            paal.uninstall()
    """)

    with tempfile.TemporaryDirectory() as d:
        script_path = os.path.join(d, 'standalone_user_app.py')
        cache_dir = os.path.join(d, 'cache')
        with open(script_path, 'w', encoding='utf-8') as f:
            f.write(instrumented(script_src))

        phases = Phases()

        def run(phase: str) -> dict:
            env = dict(os.environ)
            env['PYTHONPATH'] = os.getcwd() + (os.pathsep + env['PYTHONPATH'] if env.get('PYTHONPATH') else '')
            p = phases.run_argv(script_path, cache_dir, phase, label=phase, env=env)
            assert p.returncode == 0, f'[{phase}] rc={p.returncode}\n{p.stdout}\n{p.stderr}'
            for ln in p.stdout.splitlines():
                if ln.startswith('JSON_RESULT:'):
                    return json.loads(ln[len('JSON_RESULT:'):])
            raise AssertionError(p.stdout + p.stderr)

        tr = run('train')
        rl = run('reload')
        assert not tr['errors'] and not rl['errors']
        assert tr['res'] == rl['res']
        assert tr['stats']['saved'] >= 4
        assert rl['user_cached'] is True
        assert rl['synth_cached'] is True


def test_stdlib_subset_cross_process_reload() -> None:
    """Exercise 8 stdlib subsystems across two processes with preload and verify 0 load errors & exact outputs."""

    runner = textwrap.dedent("""
        import ast, csv, difflib, html.parser, io, json, re, sys, time, tomllib, urllib.parse
        import paal, paal.runtime
        from paal.hir.vault import CacheConfig, code_key_hex, register_engine, preload_modules

        cache_dir = sys.argv[1]
        phase = sys.argv[2]

        class P(html.parser.HTMLParser):
            def __init__(self):
                super().__init__()
                self.n = 0
            def handle_starttag(self, tag, attrs):
                self.n += 1 + len(attrs)

        RX = re.compile(r"[a-z]+_[0-9]+")

        def work():
            d = json.loads(json.dumps({"a": [1, 2, 3], "b": "hello"}))
            m = len(RX.findall("foo_1 bar_22 baz_333"))
            u = urllib.parse.urlparse("https://host:9000/p?x=1&y=2")
            r = round(difflib.SequenceMatcher(None, "abcdef", "abXdef").ratio(), 3)
            t = tomllib.loads("[s]\\nk = 42\\n")["s"]["k"]
            c = len(list(csv.DictReader(io.StringIO("a,b\\n1,2\\n3,4\\n"))))
            hp = P()
            hp.feed("<p id='1'><b>hi</b></p>")
            tr = len(list(ast.walk(ast.parse("x = 1 + 2"))))
            return [len(d["a"]), m, u.port, r, t, c, hp.n, tr]

        cfg = CacheConfig(cache_dir=cache_dir, read_only=(phase == "reload"))
        eng = register_engine(cfg, name="hir-stdlib-test")
        paal.install(engine="hir-stdlib-test", threshold=3, compile_workers=2)
        try:
            preload = None
            if phase == "reload":
                preload = preload_modules(eng, ("json", "re", "urllib", "difflib", "tomllib", "csv", "html", "ast"))
            res = None
            for _ in range(5 if phase == "train" else 2):
                for _ in range(10):
                    res = work()
                deadline = time.perf_counter() + 30.0 * float(__import__("os").environ.get("A64_PATIENCE", "1.0"))
                while not paal.runtime.is_runtime_idle() and time.perf_counter() < deadline:
                    time.sleep(0.01)
            print("JSON_RESULT:" + json.dumps({
                "res": res,
                "preload": preload,
                "stats": eng.stats.snapshot(),
                "errors": eng._cache_errors,
            }))
        finally:
            paal.uninstall()
    """)

    with tempfile.TemporaryDirectory() as d:
        phases = Phases()

        def run(phase: str) -> dict:
            p = phases.run(runner, d, phase, label=phase)
            assert p.returncode == 0, f'[{phase}] rc={p.returncode}\n{p.stdout}\n{p.stderr}'
            for ln in p.stdout.splitlines():
                if ln.startswith('JSON_RESULT:'):
                    return json.loads(ln[len('JSON_RESULT:'):])
            raise AssertionError(p.stdout + p.stderr)

        tr = run('train')
        rl = run('reload')
        assert not tr['errors'] and not rl['errors']
        assert tr['res'] == rl['res']
        assert tr['stats']['saved'] >= 25
        assert rl['preload']['stubs_from_cache'] == 1
        assert rl['preload']['loaded'] >= 20
        assert rl['preload']['loaded'] + rl['stats']['hits'] >= 25
        # Any preload skips on stdlib are uninstantiated classes whose `_ht_cached_keys` is not yet populated;
        # verify zero lazy-load failures (all load failures came strictly from preload skips).
        assert rl['stats']['load_failures'] == rl['preload']['skipped']


def test_stubs_cache_corrupt_file_recovery() -> None:
    """Corrupted entry-stub packfile falls back cleanly to rebuilding relocatable stubs across fresh processes."""

    runner = textwrap.dedent("""
        import json, os, sys
        import paal
        from paal.hir.vault.pack import pack_filename
        from paal.hir.vault.store import DiskCacheStore
        from paal.hir.vault.stubs_cache import ensure_cached_entry_stubs
        from paal.targets import get_native_target

        cache_dir, phase = sys.argv[1], sys.argv[2]
        paal.install(engine='hir', threshold=10**9, compile_workers=0)
        try:
            store = DiskCacheStore(cache_dir)
            tgt = get_native_target()
            if phase == 'corrupt':
                os.makedirs(store.pack_dir, exist_ok=True)
                bad_path = os.path.join(store.pack_dir, pack_filename(tgt.arch, store.epoch, 0))
                with open(bad_path, 'wb') as f:
                    f.write(b'PAALPK01CORRUPTED_BYTES')
            st, from_c = ensure_cached_entry_stubs(
                store, target=tgt, read_only=(phase == 'reload'), disable_hook=True,
            )
            store.flush()
            print('JSON_RESULT:' + json.dumps({'from_c': from_c, 'known': st.known}))
        finally:
            paal.shutdown()
    """)

    with tempfile.TemporaryDirectory() as d:
        phases = Phases()

        def run(phase: str) -> dict:
            p = phases.run(runner, d, phase, label=phase)
            assert p.returncode == 0, f'[{phase}] rc={p.returncode}\n{p.stdout}\n{p.stderr}'
            for ln in p.stdout.splitlines():
                if ln.startswith('JSON_RESULT:'):
                    return json.loads(ln[len('JSON_RESULT:'):])
            raise AssertionError(p.stdout + p.stderr)

        r1 = run('corrupt')
        assert r1['from_c'] is False
        assert r1['known'] != 0
        # Subsequent boot reloads cleanly from the repaired file in a fresh process (never clearing live `_STUBS`!).
        r2 = run('reload')
        assert r2['from_c'] is True
        assert r2['known'] != 0


def test_parallel_preload_and_dataclass_preseed() -> None:
    """Verify free-threaded `workers=4` preload and safe pure-C `@dataclass` `_ht_cached_keys` pre-seeding."""

    runner = textwrap.dedent("""
        import json, sys, time
        import paal, paal.runtime
        from paal import _rt
        from paal.hir.vault import CacheConfig, code_key_hex, register_engine, preload_modules
        from paal.hir.vault.tests import _fixtures

        cache_dir = sys.argv[1]
        phase = sys.argv[2]
        warm_dc = bool(int(sys.argv[3]))

        cfg = CacheConfig(cache_dir=cache_dir, read_only=(phase == "reload"))
        eng = register_engine(cfg, name="hir-dc-par")
        paal.install(engine="hir-dc-par", threshold=2, compile_workers=0, direct_entries=True)
        try:
            dc_plan_before = _rt.plan_instance_attr(_fixtures.MutableDC, sys.intern("a")) is not None
            preload = None
            if phase == "train":
                for _ in range(6):
                    for _ in range(10):
                        res = _fixtures.run_all_workloads()
                    deadline = time.perf_counter() + 20.0 * float(__import__("os").environ.get("A64_PATIENCE", "1.0"))
                    while not paal.runtime.is_runtime_idle() and time.perf_counter() < deadline:
                        time.sleep(0.01)
                md_rec = paal.get_compiled_metadata(_fixtures.fn_records.__code__) or {}
            else:
                preload = preload_modules(
                    eng, ("paal.hir.vault.tests._fixtures",), workers=4, warm_dataclasses=warm_dc,
                )
                # Inspect `fn_records` immediately after preload (BEFORE running any workload!).
                md_rec = paal.get_compiled_metadata(_fixtures.fn_records.__code__) or {}
                res = _fixtures.run_all_workloads()
            dc_plan_after = _rt.plan_instance_attr(_fixtures.MutableDC, sys.intern("a")) is not None
            print("JSON_RESULT:" + json.dumps({
                "res": res,
                "dc_before": dc_plan_before,
                "dc_after": dc_plan_after,
                "records_preloaded": bool(md_rec.get("from_disk_cache")),
                "preload": preload,
                "stats": eng.stats.snapshot(),
                "errors": eng._cache_errors,
            }))
        finally:
            paal.uninstall()
    """)

    with tempfile.TemporaryDirectory() as d:
        phases = Phases()

        def run(phase: str, warm_dc: bool = False) -> dict:
            p = phases.run(runner, d, phase, '1' if warm_dc else '0', label=f'{phase}/{warm_dc}')
            assert p.returncode == 0, f'[{phase}/{warm_dc}] rc={p.returncode}\n{p.stdout}\n{p.stderr}'
            for ln in p.stdout.splitlines():
                if ln.startswith('JSON_RESULT:'):
                    return json.loads(ln[len('JSON_RESULT:'):])
            raise AssertionError(p.stdout + p.stderr)

        tr = run('train', False)
        rl_no_dc = run('reload', False)
        rl_warm = run('reload', True)
        assert not tr['errors'] and not rl_no_dc['errors'] and not rl_warm['errors']
        assert tr['res'] == rl_no_dc['res'] == rl_warm['res']
        # Without `warm_dataclasses`, `MutableDC._ht_cached_keys` is NULL at boot so `fn_records` is skipped.
        assert rl_no_dc['dc_before'] is False
        assert rl_no_dc['records_preloaded'] is False
        # With `warm_dataclasses=True` + `workers=4`, pure-C pre-seeding populates `_ht_cached_keys` safely
        # and `fn_records` preloads directly from disk before any user code runs!
        assert rl_warm['dc_before'] is False
        assert rl_warm['dc_after'] is True
        assert rl_warm['records_preloaded'] is True
        assert rl_warm['preload']['loaded'] > rl_no_dc['preload']['loaded']
        assert rl_warm['preload']['skipped'] < rl_no_dc['preload']['skipped']


def test_profile_guided_fast_recompile_after_layout_shift() -> None:
    """
    When a class's `__slots__` layout shifts across processes, the cached machine-code artifact MUST fail
    `FieldPlanCheck` (fail-closed!), AND `CachingHirEngine` reloads the persisted symbolic `ProfileStore`
    (`profile_hits >= 1`) to jump straight to `optimizing` tier without a Tier-1 recording round!
    """

    runner = textwrap.dedent("""
        import json, sys, time
        import paal, paal.runtime
        from paal.hir.vault import CacheConfig, code_key_hex, register_engine
        from paal.testing import wait_jit_idle

        cache_dir = sys.argv[1]
        shifted = int(sys.argv[2])

        if not shifted:
            class Vec:
                __slots__ = ("x", "y")
                def __init__(self, x, y):
                    self.x = x
                    self.y = y
        else:
            class Vec:
                __slots__ = ("_pad", "x", "y")
                def __init__(self, x, y):
                    self._pad = 999
                    self.x = x
                    self.y = y

        def compute_vec(v):
            return v.x * 13 + v.y * 7

        cfg = CacheConfig(cache_dir=cache_dir, use_profiles=True)
        eng = register_engine(cfg, name="hir-prof-recomp")
        paal.install(engine="hir-prof-recomp", threshold=2, compile_workers=0)
        try:
            v = Vec(5, 9)
            expected = 5 * 13 + 9 * 7
            if not shifted:
                for _ in range(8):
                    for _ in range(12):
                        assert compute_vec(v) == expected
                    assert wait_jit_idle(timeout=120.0 * float(__import__("os").environ.get("A64_PATIENCE", "1.0")))
                    md = paal.get_compiled_metadata(compute_vec.__code__)
                    if (
                        md and md.get("tier") == "optimizing" and not md.get("held_back")
                        and eng.store.load_variants(code_key_hex(compute_vec.__code__))
                        and eng.stats.profile_saved >= 1
                    ):
                        break
            else:
                # Just enough calls to trigger ONE compile request (threshold=2):
                for _ in range(4):
                    assert compute_vec(v) == expected
                deadline = time.perf_counter() + 120.0 * float(__import__("os").environ.get("A64_PATIENCE", "1.0"))
                while time.perf_counter() < deadline:
                    wait_jit_idle(timeout=120.0 * float(__import__("os").environ.get("A64_PATIENCE", "1.0")))
                    if paal.get_compiled_metadata(compute_vec.__code__) is not None:
                        break
                    time.sleep(0.01)
                assert compute_vec(v) == expected

            md = paal.get_compiled_metadata(compute_vec.__code__) or {}
            print("JSON_RESULT:" + json.dumps({
                "tier": md.get("tier"),
                "from_disk_cache": bool(md.get("from_disk_cache")),
                "by_tier": dict(eng.by_tier),
                "stats": eng.stats.snapshot(),
                "errors": eng._cache_errors,
            }))
        finally:
            paal.uninstall()
    """)

    with tempfile.TemporaryDirectory() as d:
        phases = Phases()

        def run(shifted: int) -> dict:
            p = phases.run(runner, d, str(shifted), label=f'shifted={shifted}')
            assert p.returncode == 0, f'[shifted={shifted}] rc={p.returncode}\n{p.stdout}\n{p.stderr}'
            for ln in p.stdout.splitlines():
                if ln.startswith('JSON_RESULT:'):
                    return json.loads(ln[len('JSON_RESULT:'):])
            raise AssertionError(p.stdout + p.stderr)

        tr = run(0)
        re = run(1)
        assert not tr['errors'] and not re['errors']
        assert tr['stats']['saved'] >= 1
        assert tr['stats']['profile_saved'] >= 1
        # Process 2 MUST reject stale machine code (load_failures >= 1), hydrate the saved symbolic profile
        # (profile_hits >= 1), and land directly in `optimizing` tier WITHOUT running a Tier-1 `entry` compile!
        assert re['stats']['load_failures'] >= 1
        assert re['stats']['profile_hits'] >= 1
        assert re['tier'] == 'optimizing'
        assert re['from_disk_cache'] is False
        assert re['by_tier'].get('entry', 0) == 0


def test_reloc_worker_bit_identical_amd64_and_arm64() -> None:
    """
    Verify `paal.hir.vault.worker` subprocess matches in-process `_assemble_relocatable` bit-for-bit on both
    `amd64` and `arm64`, recovers cleanly after worker death, and runs end-to-end inside `CachingHirEngine`.
    """

    import builtins

    from ....hir.profiling.profile import EmptyProfile
    from ....hir.runtime.compiling import Inputs
    from ....hir.runtime.tiers import OPTIMIZING
    from ..reloc import compile_relocatable
    from ..worker import create_worker_pool
    from . import _fixtures

    api.install(engine='hir', threshold=10**9, compile_workers=0)
    pool = create_worker_pool()
    try:
        made = Inputs(tier=OPTIMIZING, profile=EmptyProfile(), dicts=(_fixtures.__dict__, builtins.__dict__))
        for arch in ('amd64', 'arm64'):
            tgt = Target(arch, 'linux')
            for fn in (_fixtures.fn_arith_and_float, _fixtures.fn_virtual_iters, _fixtures.fn_enum_compare):
                a_in = compile_relocatable(fn.__code__, made, target=tgt, direct_entries=True, use_deps=False)
                a_wk = compile_relocatable(
                    fn.__code__, made, target=tgt, direct_entries=True, use_deps=False, reloc_worker=pool,
                )
                assert a_wk.text_bytes == a_in.text_bytes
                assert a_wk.pt_offset == a_in.pt_offset
                assert a_wk.arm64_relocs == a_in.arm64_relocs
                assert a_wk.deopt_table == a_in.deopt_table
        cli = pool.get()
        assert cli.calls == 6
        assert cli.starts == 1
        # Simulate worker crash: fallback returns cleanly on first call, restarts worker cleanly on next call!
        assert cli._proc is not None
        cli._proc.kill()
        cli._proc.wait(timeout=int(5 * PATIENCE))
        a_fb = compile_relocatable(
            _fixtures.fn_arith_and_float.__code__, made, target=Target('amd64', 'linux'),
            direct_entries=True, use_deps=False, reloc_worker=pool,
        )
        assert len(a_fb.text_bytes) > 0
        cli2 = pool.get()
        assert (cli2 is not cli and cli2.alive and cli2.calls >= 1) or cli.starts == 2 or cli.fallbacks >= 1
    finally:
        pool.close_all()
        api.shutdown()

    # Live end-to-end CachingHirEngine with `use_reloc_worker=True` and `compile_workers=2`!
    runner = textwrap.dedent("""
        import json, sys, time
        import paal, paal.runtime
        from paal.hir.vault import CacheConfig, code_key_hex, register_engine
        from paal.hir.vault.tests import _fixtures

        cache_dir = sys.argv[1]
        phase = sys.argv[2]
        cfg = CacheConfig(
            cache_dir=cache_dir,
            read_only=(phase == "reload"),
            use_reloc_worker=True,
            worker_preload_cache=(phase == "reload"),
        )
        eng = register_engine(cfg, name="hir-reloc-wk")
        paal.install(engine="hir-reloc-wk", threshold=2, compile_workers=2, direct_entries=True)
        try:
            res = None
            for _ in range(5 if phase == "train" else 3):
                for _ in range(10):
                    res = _fixtures.run_all_workloads()
                deadline = time.perf_counter() + 30.0 * float(__import__("os").environ.get("A64_PATIENCE", "1.0"))
                while not paal.runtime.is_runtime_idle() and time.perf_counter() < deadline:
                    time.sleep(0.01)
            print("JSON_RESULT:" + json.dumps({
                "res": res,
                "stats": eng.stats.snapshot(),
                "errors": eng._cache_errors,
            }))
        finally:
            eng.close()
            paal.uninstall()
    """)
    with tempfile.TemporaryDirectory() as d:
        phases = Phases()

        def run(phase: str) -> dict:
            p = phases.run(runner, d, phase, label=phase)
            assert p.returncode == 0, f'[{phase}] rc={p.returncode}\n{p.stdout}\n{p.stderr}'
            for ln in p.stdout.splitlines():
                if ln.startswith('JSON_RESULT:'):
                    return json.loads(ln[len('JSON_RESULT:'):])
            raise AssertionError(p.stdout + p.stderr)

        tr = run('train')
        rl = run('reload')
        assert not tr['errors'] and not rl['errors']
        assert tr['res'] == rl['res']
        assert tr['stats']['saved'] >= 15
        assert rl['stats']['hits'] >= 15
        assert rl['stats']['load_failures'] == 0


def test_inline_keys_preseed_and_worker_lease() -> None:
    """
    Verify:
      1. `InlineKeysPreseed` pre-seeds uninstantiated plain subclasses (`ht_cached_keys is None`) AND extends
         classes with trailing attributes set outside `__init__` (`ht_cached_keys` strict prefix), while refusing
         classes with `__del__` and failing closed on diverging prefixes.
      2. `preload_modules(..., workers=4)` hydrates saved `ProfileStore` on preloaded artifacts.
      3. `RelocWorkerPool.lease()` reuses subprocesses across distinct threads (never leaking 1 worker per thread).
    """

    import builtins
    import threading

    from ...profiling.profile import EmptyProfile
    from ...runtime.compiling import Inputs
    from ...runtime.tiers import OPTIMIZING
    from ..reloc import compile_relocatable
    from ..worker import create_worker_pool
    from . import _fixtures

    # Part A: RelocWorkerPool.lease() across 6 sequential threads spawns only 1 subprocess (not 6!).
    api.install(engine='hir', threshold=10**9, compile_workers=0)
    pool = create_worker_pool()
    try:
        made = Inputs(tier=OPTIMIZING, profile=EmptyProfile(), dicts=(_fixtures.__dict__, builtins.__dict__))
        tgt = Target('amd64', 'linux')
        ref = compile_relocatable(
            _fixtures.fn_arith_and_float.__code__, made, target=tgt, direct_entries=True, use_deps=False,
        )

        def run_in_fresh_thread() -> bytes:
            a = compile_relocatable(
                _fixtures.fn_arith_and_float.__code__,
                made,
                target=tgt,
                direct_entries=True,
                use_deps=False,
                reloc_worker=pool,
            )
            return a.text_bytes

        for _ in range(4):
            res_holder: list[bytes] = []
            th = threading.Thread(target=lambda: res_holder.append(run_in_fresh_thread()))
            th.start()
            th.join()
            assert res_holder == [ref.text_bytes]
        assert len(pool._clients) == 1, f'expected 1 leased worker across 4 threads, got {len(pool._clients)}'
    finally:
        pool.close_all()
        api.shutdown()

    # Part B: Cross-process InlineKeysPreseed (plain inherited subclass + trailing attr + __del__ safety + shift)
    # plus `preload_modules(..., workers=4)` and hydrated `md['profile']`.
    mod_src = textwrap.dedent("""
        class BasePlain:
            def __init__(self, x: int) -> None:
                self.x = x

        class SubPlain(BasePlain):
            def read(self) -> int:
                return self.x + 10

        class TrailingAttr:
            def __init__(self, a: int) -> None:
                self.a = a

            def setup_and_read(self, extra: int) -> int:
                self._ctx = extra
                return self.a + self._ctx

        DEL_CALLS = 0

        class WithDel:
            def __init__(self, v: int) -> None:
                self.v = v

            def __del__(self) -> None:
                global DEL_CALLS
                DEL_CALLS += 1

            def read(self) -> int:
                return self.v * 2

        def drive_sub(o: SubPlain) -> int:
            return o.read()

        def drive_trailing(o: TrailingAttr, extra: int) -> int:
            return o.setup_and_read(extra)

        def drive_del(o: WithDel) -> int:
            return o.read()

        # Pad module to >= 64 code objects so `preload_modules(..., workers=4)` exercises its `ThreadPoolExecutor` path!
        for _i in range(64):
            exec(f'def _pad_{_i}(x: int) -> int: return x + {_i}')
    """)

    runner = textwrap.dedent("""
        import json, sys, time
        import paal, paal.runtime
        from paal import _rt
        from paal.hir.vault import CacheConfig, code_key_hex, register_engine, preload_modules

        mod_dir, cache_dir, phase = sys.argv[1], sys.argv[2], sys.argv[3]
        sys.path.insert(0, mod_dir)
        import ik_mod

        if phase == 'reload_shift':
            # Force a diverging attribute order BEFORE preload so InlineKeysPreseed fails closed!
            dummy = ik_mod.SubPlain.__new__(ik_mod.SubPlain)
            object.__setattr__(dummy, 'other_first', 1)
            object.__setattr__(dummy, 'x', 2)

        cfg = CacheConfig(cache_dir=cache_dir, read_only=(phase != 'train'), use_profiles=True)
        eng = register_engine(cfg, name='hir-ik-test')
        paal.install(engine='hir-ik-test', threshold=2, compile_workers=2, direct_entries=True)
        try:
            if phase == 'train':
                s = ik_mod.SubPlain(5)
                t = ik_mod.TrailingAttr(7)
                w = ik_mod.WithDel(9)
                for _ in range(8):
                    for _ in range(12):
                        assert ik_mod.drive_sub(s) == 15
                        assert ik_mod.drive_trailing(t, 3) == 10
                        assert ik_mod.drive_del(w) == 18
                    dl = time.perf_counter() + 20.0 * float(__import__('os').environ.get('A64_PATIENCE', '1.0'))
                    while not paal.runtime.is_runtime_idle() and time.perf_counter() < dl:
                        time.sleep(0.01)
                print('JSON_RESULT:' + json.dumps({
                    'saved': eng.stats.saved,
                    'errors': eng._cache_errors,
                }))
            else:
                sub_keys_before = _rt.type_inline_keys(ik_mod.SubPlain)
                tr_keys_before = _rt.type_inline_keys(ik_mod.TrailingAttr)
                del_calls_before = ik_mod.DEL_CALLS
                preload = preload_modules(eng, ('ik_mod',), workers=4, warm_dataclasses=True)
                md_sub = paal.get_compiled_metadata(ik_mod.drive_sub.__code__) or {}
                md_tr = paal.get_compiled_metadata(ik_mod.drive_trailing.__code__) or {}
                md_del = paal.get_compiled_metadata(ik_mod.drive_del.__code__) or {}
                del_calls_after_preload = ik_mod.DEL_CALLS
                prof_sub = md_sub.get('profile')
                prof_nonempty = bool(
                    prof_sub is not None and
                    any(prof_sub.offsets(k) for k in ('operand_types', 'receivers', 'callees', 'executions'))
                )
                # Execute loaded functions to verify exact behavior!
                assert ik_mod.drive_sub(ik_mod.SubPlain(5)) == 15
                assert ik_mod.drive_trailing(ik_mod.TrailingAttr(7), 3) == 10
                assert ik_mod.drive_del(ik_mod.WithDel(9)) == 18
                print('JSON_RESULT:' + json.dumps({
                    'sub_keys_before': list(sub_keys_before) if sub_keys_before else None,
                    'tr_keys_before': list(tr_keys_before) if tr_keys_before else None,
                    'sub_preloaded': bool(md_sub.get('from_disk_cache')),
                    'tr_preloaded': bool(md_tr.get('from_disk_cache')),
                    'del_preloaded': bool(md_del.get('from_disk_cache')),
                    'del_calls_during_preload': del_calls_after_preload - del_calls_before,
                    'prof_nonempty': prof_nonempty,
                    'preload': preload,
                    'errors': eng._cache_errors,
                }))
        finally:
            eng.close()
            paal.shutdown()
    """)

    with tempfile.TemporaryDirectory() as d:
        mod_dir = os.path.join(d, 'mods')
        cache_dir = os.path.join(d, 'cache')
        os.makedirs(mod_dir, exist_ok=True)
        with open(os.path.join(mod_dir, 'ik_mod.py'), 'w') as f:
            f.write(mod_src)

        phases = Phases()

        def run(phase: str) -> dict:
            p = phases.run(runner, mod_dir, cache_dir, phase, label=phase)
            assert p.returncode == 0, f'[{phase}] rc={p.returncode}\n{p.stdout}\n{p.stderr}'
            for ln in p.stdout.splitlines():
                if ln.startswith('JSON_RESULT:'):
                    return json.loads(ln[len('JSON_RESULT:'):])
            raise AssertionError(p.stdout + p.stderr)

        tr = run('train')
        assert not tr['errors']
        assert tr['saved'] >= 3

        rl = run('reload')
        assert not rl['errors']
        assert rl['sub_keys_before'] is None
        assert rl['sub_preloaded'] is True
        assert rl['tr_preloaded'] is True
        assert rl['del_calls_during_preload'] == 0
        assert rl['prof_nonempty'] is True

        sh = run('reload_shift')
        assert not sh['errors']
        # Diverging inline key order on SubPlain must fail closed!
        assert sh['sub_preloaded'] is False
        assert sh['tr_preloaded'] is True


def test_multiworker_vault_entry_stubs_and_warmup_no_deadlock() -> None:
    """
    Regression test for multi-worker Vault AB-BA deadlock: `ensure_cached_entry_stubs` and `warm_vault_loader`/
    `warm_vault_compiler` must never hold `_STUBS_LOCK` or `_WARM_LOCK` across `run_clean(...)` while another worker
    dispatches `try_load_clean` (`warm_vault_loader()` + `try_load_cached_entry_stubs()`) onto the clean thread.
    """

    runner = textwrap.dedent("""
        import json, sys, threading, time
        import paal, paal.runtime
        from paal.hir.vault import CacheConfig, register_engine

        cache_dir = sys.argv[1]
        cfg = CacheConfig(cache_dir=cache_dir, use_reloc_worker=True)
        eng = register_engine(cfg, name="hir-mw-deadlock")
        paal.install(engine="hir-mw-deadlock", threshold=2, compile_workers=4, direct_entries=True)
        try:
            fns = []
            for k in range(16):
                ns = {}
                exec(f"def f_{k}(n):\\n s = 0\\n for i in range(n): s += (i * {k + 1}) ^ 7\\n return s\\n", ns)
                fns.append(ns[f"f_{k}"])
            # Hammer all 16 functions concurrently so worker threads simultaneously trigger `try_load_clean`
            # on the clean thread and `ensure_cached_entry_stubs` / `warm_vault_*` on worker threads.
            errs = []
            bar = threading.Barrier(4)
            def _worker(tid):
                try:
                    bar.wait(timeout=10.0)
                    for r in range(6):
                        for fn in fns[tid::4]:
                            fn(10 + r)
                except BaseException as exc:
                    errs.append(repr(exc))
            ts = [threading.Thread(target=_worker, args=(i,)) for i in range(4)]
            for t in ts:
                t.start()
            for t in ts:
                t.join(timeout=20.0)
                if t.is_alive():
                    raise RuntimeError("worker thread hung")
            deadline = time.perf_counter() + 25.0
            while not paal.runtime.is_runtime_idle() and time.perf_counter() < deadline:
                time.sleep(0.01)
            idle = paal.runtime.is_runtime_idle()
            print("JSON_RESULT:" + json.dumps({"idle": idle, "errs": errs, "cache_errors": eng._cache_errors}))
        finally:
            paal.shutdown()
            eng.close()
    """)

    with tempfile.TemporaryDirectory() as d:
        phases = Phases()
        p = phases.run(runner, d, label='mw_deadlock')
        assert p.returncode == 0, f'rc={p.returncode}\n{p.stdout}\n{p.stderr}'
        res = None
        for ln in p.stdout.splitlines():
            if ln.startswith('JSON_RESULT:'):
                res = json.loads(ln[len('JSON_RESULT:'):])
        assert res is not None, p.stdout + p.stderr
        assert res['idle'] is True, res
        assert not res['errs'] and not res['cache_errors'], res
