"""Soundness, invalidation, determinism, refcount-leak, arm64 relocation, and multi-process concurrency tests."""
import concurrent.futures
import json
import os
import subprocess
import sys
import tempfile
import textwrap

from paal.hir.profiling.reading import RecordedProfile
from paal.hir.profiling.store import ProfileStore
from paal.hir.runtime.compiling import Inputs
from paal.hir.runtime.compiling import plan_sites
from paal.hir.runtime.tiers import TIERS
from paal.targets import Target

from ..loader import patch_arm64_text
from ..reloc import compile_relocatable
from . import _fixtures


##


_PATIENCE = float(os.environ.get('A64_PATIENCE', '1.0'))
# 1. Two-process bit-for-bit .text determinism across ASLR + shifted type/func versions


_WARM_SNIPPET = """
def _warm_all():
    for _rnd in range(20):
        _c_before = paal.runtime._RUNTIME.compiles
        _d_before = [paal._rt.get_code_state(fn.__code__)["deopts"] for fn in _fixtures.ALL_WORKLOAD_FUNCS]
        for _ in range(15):
            _fixtures.run_all_workloads()
        _dl = time.perf_counter() + 20.0 * float(__import__("os").environ.get("A64_PATIENCE", "1.0"))
        while not paal.runtime.is_runtime_idle() and time.perf_counter() < _dl:
            time.sleep(0.01)
        _d_after = [paal._rt.get_code_state(fn.__code__)["deopts"] for fn in _fixtures.ALL_WORKLOAD_FUNCS]
        if (
            paal.runtime._RUNTIME.compiles == _c_before
            and _d_after == _d_before
            and all(
                (md := paal.get_compiled_metadata(fn.__code__)) is not None and
                md.get("tier") == "optimizing" and not md.get("held_back")
                for fn in _fixtures.ALL_WORKLOAD_FUNCS
            )
        ):
            break
"""

_DET_SCRIPT = _WARM_SNIPPET + textwrap.dedent("""
import hashlib, json, sys, time
import paal, paal.runtime
from paal.hir.vault import CacheConfig, register_engine, code_key_hex

cache_dir = sys.argv[1]
shift = int(sys.argv[2])
if shift:
    _dummies = [type(f"_DetShift{i}", (), {"x": i}) for i in range(shift)]
    for d in _dummies:
        paal._rt.type_version(d)

from paal.hir.vault.tests import _fixtures

cfg = CacheConfig(cache_dir=cache_dir)
eng = register_engine(cfg, name="hir-det")
paal.install(engine="hir-det", threshold=2, compile_workers=0, direct_entries=True)
try:
    _warm_all()
    shas = {}
    for fn in _fixtures.ALL_WORKLOAD_FUNCS:
        arts = eng.store.load_variants(code_key_hex(fn.__code__))
        if arts:
            shas[fn.__name__] = hashlib.sha256(arts[0].text_bytes).hexdigest()
    print("SHAS:" + json.dumps(shas))
finally:
    paal.uninstall()
""")


def test_two_process_bit_identical_text() -> None:
    with tempfile.TemporaryDirectory() as d1, tempfile.TemporaryDirectory() as d2:
        p1 = subprocess.run(
            [sys.executable, '-c', _DET_SCRIPT, d1, '0'],
            capture_output=True, text=True, check=False, timeout=int(60 * _PATIENCE),
        )
        p2 = subprocess.run(
            [sys.executable, '-c', _DET_SCRIPT, d2, '300'],
            capture_output=True, text=True, check=False, timeout=int(60 * _PATIENCE),
        )
        assert p1.returncode == 0, p1.stderr
        assert p2.returncode == 0, p2.stderr
        s1 = json.loads(next(l[5:] for l in p1.stdout.splitlines() if l.startswith('SHAS:')))
        s2 = json.loads(next(l[5:] for l in p2.stdout.splitlines() if l.startswith('SHAS:')))
        common = sorted(set(s1) & set(s2))
        assert len(common) >= 15, f'common={common}'
        mismatches = {k: (s1[k], s2[k]) for k in common if s1[k] != s2[k]}
        assert not mismatches, f'non-deterministic .text bytes across processes: {mismatches}'


##
# 2. Live mutation / deopt soundness AFTER reloading from disk cache


_MUTATION_SCRIPT = _WARM_SNIPPET + textwrap.dedent("""
import sys, time
import paal, paal.runtime
from paal.hir.vault import CacheConfig, register_engine, preload_modules
from paal.hir.vault.tests import _fixtures

cache_dir = sys.argv[1]
phase = sys.argv[2]

cfg = CacheConfig(cache_dir=cache_dir)
eng = register_engine(cfg, name="hir-mut")
paal.install(engine="hir-mut", threshold=2, compile_workers=0, direct_entries=True)
try:
    if phase == "train":
        _warm_all()
        assert eng.stats.saved >= 15, eng.stats.snapshot()
    else:
        preload_modules(eng, ("paal.hir.vault.tests._fixtures",))
        md = paal.get_compiled_metadata(_fixtures.fn_mutate_dep_target.__code__)
        assert md is not None and md.get("from_disk_cache") is True

        # Before mutation: 6 * 7 + (6 + 1) = 49
        assert _fixtures.fn_mutate_dep_target(6) == 49

        # Mutation 1: rebind watched module global CONST_SCALE!
        _fixtures.CONST_SCALE = 100
        assert _fixtures.fn_mutate_dep_target(6) == 6 * 100 + 7

        # Mutation 2: monkey-patch watched class staticmethod Point.add_pair!
        _fixtures.Point.add_pair = staticmethod(lambda a, b: a * b + 1000)
        assert _fixtures.fn_mutate_dep_target(6) == 6 * 100 + (6 * 1 + 1000)

        # Mutation 3: shadow method on an instance (GuardUnshadowed)!
        p = _fixtures.Point(3, 4)
        assert _fixtures.fn_bound_method_attr(p) == 25
        p.norm2 = lambda: 9999
        assert _fixtures.fn_bound_method_attr(p) == 9999

        # Mutation 4: overflow inline values to managed dict on Point!
        p2 = _fixtures.Point(2, 5)
        for k in range(30):
            setattr(p2, f"extra_{k}", k)
        assert p2.norm2() == 29

        # Mutation 5: mutate spliced callee __defaults__!
        res_before = _fixtures.fn_calls_and_builtins("  hello  ", 5)
        _fixtures._helper_kw.__defaults__ = (1000,)
        res_after = _fixtures.fn_calls_and_builtins("  hello  ", 5)
        assert res_after != res_before

        print("MUTATIONS_OK")
finally:
    paal.uninstall()
""")


def test_post_reload_mutations_deopt_cleanly() -> None:
    with tempfile.TemporaryDirectory() as d:
        p1 = subprocess.run(
            [sys.executable, '-c', _MUTATION_SCRIPT, d, 'train'],
            capture_output=True, text=True, check=False, timeout=int(60 * _PATIENCE),
        )
        assert p1.returncode == 0, f'{p1.stdout}\n{p1.stderr}'
        p2 = subprocess.run(
            [sys.executable, '-c', _MUTATION_SCRIPT, d, 'reload'],
            capture_output=True, text=True, check=False, timeout=int(60 * _PATIENCE),
        )
        assert p2.returncode == 0, f'{p2.stdout}\n{p2.stderr}'
        assert 'MUTATIONS_OK' in p2.stdout


##
# 3. Load-time layout mismatch validation (OpenJ9 validation records fail closed!)


_SWAP_LAYOUT_SCRIPT = textwrap.dedent("""
import json, sys, time
import paal, paal.runtime
from paal.hir.vault import CacheConfig, register_engine

cache_dir = sys.argv[1]
shifted = int(sys.argv[2])

class _PadBase:
    __slots__ = ("_pad",)

if not shifted:
    class SlotBox:
        __slots__ = ("a", "b")
        def __init__(self, a, b):
            self.a = a
            self.b = b
    class DictBox:
        def __init__(self, a, b):
            self.a = a
            self.b = b
else:
    class SlotBox:
        __slots__ = ("_0", "a", "b")
        def __init__(self, a, b):
            self._0 = 999
            self.a = a
            self.b = b
    class DictBox(_PadBase):
        def __init__(self, a, b):
            self._pad = 888
            self.a = a
            self.b = b

def read_slot(box):
    return box.a * 10 + box.b

def read_dict(box):
    return box.a * 10 + box.b

cfg = CacheConfig(cache_dir=cache_dir)
eng = register_engine(cfg, name="hir-swap")
paal.install(engine="hir-swap", threshold=2, compile_workers=0, call_stats=True)
try:
    sb = SlotBox(3, 7)
    db = DictBox(4, 9)
    for _rnd in range(10):
        for _ in range(15):
            assert read_slot(sb) == 37, f"WRONG SLOT FIELD READ: {read_slot(sb)}"
            assert read_dict(db) == 49, f"WRONG DICT FIELD READ: {read_dict(db)}"
        deadline = time.perf_counter() + 10.0 * float(__import__("os").environ.get("A64_PATIENCE", "1.0"))
        while not paal.runtime.is_runtime_idle() and time.perf_counter() < deadline:
            time.sleep(0.01)
        mds = paal.get_compiled_metadata(read_slot.__code__)
        mdd = paal.get_compiled_metadata(read_dict.__code__)
        if (mds is not None and mds.get("tier") == "optimizing" and
                mdd is not None and mdd.get("tier") == "optimizing"):
            break
    assert read_slot(sb) == 37
    assert read_dict(db) == 49
    mds = paal.get_compiled_metadata(read_slot.__code__)
    mdd = paal.get_compiled_metadata(read_dict.__code__)
    print("SWAP_INFO:" + json.dumps({
        "stats": eng.stats.snapshot(),
        "slot_from_cache": bool(mds.get("from_disk_cache")) if mds else False,
        "dict_from_cache": bool(mdd.get("from_disk_cache")) if mdd else False,
    }))
finally:
    paal.uninstall()
""")


def test_shifted_field_layout_rejected_safely() -> None:
    """
    Process 1 and Process 2 have IDENTICAL bytecode for `read_slot` and `read_dict`, but Process 2 shifts
    both `__slots__` (+32/+40 -> +40/+48) AND inline-values (+40/+48 -> +48/+56) offsets!
    Load-time `FieldPlanCheck` MUST reject BOTH stale artifacts and recompile cleanly without misreading fields!
    """

    with tempfile.TemporaryDirectory() as d:
        p1 = subprocess.run(
            [sys.executable, '-c', _SWAP_LAYOUT_SCRIPT, d, '0'],
            capture_output=True, text=True, check=False, timeout=int(60 * _PATIENCE),
        )
        assert p1.returncode == 0, p1.stderr
        i1 = json.loads(next(l[10:] for l in p1.stdout.splitlines() if l.startswith('SWAP_INFO:')))
        assert i1['stats']['saved'] >= 2, i1

        p2 = subprocess.run(
            [sys.executable, '-c', _SWAP_LAYOUT_SCRIPT, d, '1'],
            capture_output=True, text=True, check=False, timeout=int(60 * _PATIENCE),
        )
        assert p2.returncode == 0, f'{p2.stdout}\n{p2.stderr}'
        i2 = json.loads(next(l[10:] for l in p2.stdout.splitlines() if l.startswith('SWAP_INFO:')))
        assert i2['stats']['load_failures'] >= 2, f'expected validation failures on shifted layouts: {i2}'
        assert i2['slot_from_cache'] is False, i2
        assert i2['dict_from_cache'] is False, i2


##
# 4. Refcount & memory leak verification on disk-reloaded native code


_LEAK_SCRIPT = _WARM_SNIPPET + textwrap.dedent("""
import gc, sys, time
import paal, paal.runtime
from paal.hir.vault import CacheConfig, register_engine, preload_modules
from paal.hir.vault.tests import _fixtures

cache_dir = sys.argv[1]
phase = sys.argv[2]

cfg = CacheConfig(cache_dir=cache_dir)
eng = register_engine(cfg, name="hir-leak")
paal.install(engine="hir-leak", threshold=2, compile_workers=0, direct_entries=True)
try:
    if phase == "train":
        _warm_all()
    else:
        preload_modules(eng, ("paal.hir.vault.tests._fixtures",))
        assert eng.stats.preloaded >= 15, eng.stats.snapshot()
        # Warm up and drain any lazy background compiles before measuring steady-state block delta!
        for _ in range(4):
            c_prev = paal.runtime._RUNTIME.compiles
            for _ in range(20):
                _fixtures.run_all_workloads()
            dl = time.perf_counter() + 20.0 * float(__import__("os").environ.get("A64_PATIENCE", "1.0"))
            while not paal.runtime.is_runtime_idle() and time.perf_counter() < dl:
                time.sleep(0.01)
            if paal.runtime._RUNTIME.compiles == c_prev:
                break
        gc.collect()
        rc_point_before = sys.getrefcount(_fixtures.Point)
        rc_str_before = sys.getrefcount("  HelloWorld123  ")
        blocks_before = sys.getallocatedblocks()

        for _ in range(500):
            _fixtures.run_all_workloads()
        dl = time.perf_counter() + 20.0 * float(__import__("os").environ.get("A64_PATIENCE", "1.0"))
        while not paal.runtime.is_runtime_idle() and time.perf_counter() < dl:
            time.sleep(0.01)
        gc.collect()
        rc_point_after = sys.getrefcount(_fixtures.Point)
        rc_str_after = sys.getrefcount("  HelloWorld123  ")
        blocks_after = sys.getallocatedblocks()

        assert abs(rc_point_after - rc_point_before) <= 2, f"Point ref drift: {rc_point_before} -> {rc_point_after}"
        assert abs(rc_str_after - rc_str_before) <= 2, f"str refcount drift: {rc_str_before} -> {rc_str_after}"
        # Allow small allocator churn, forbid linear leak across 500 full workload runs (>5000 blocks would be a leak).
        assert blocks_after - blocks_before < 2000, f"block leak: {blocks_before} -> {blocks_after}"
        print(f"LEAK_OK blocks_delta={blocks_after - blocks_before}")
finally:
    paal.uninstall()
""")


def test_reloaded_code_zero_refcount_leaks() -> None:
    with tempfile.TemporaryDirectory() as d:
        p1 = subprocess.run(
            [sys.executable, '-c', _LEAK_SCRIPT, d, 'train'],
            capture_output=True, text=True, check=False, timeout=int(60 * _PATIENCE),
        )
        assert p1.returncode == 0, p1.stderr
        p2 = subprocess.run(
            [sys.executable, '-c', _LEAK_SCRIPT, d, 'reload'],
            capture_output=True, text=True, check=False, timeout=int(60 * _PATIENCE),
        )
        assert p2.returncode == 0, f'{p2.stdout}\n{p2.stderr}'
        assert 'LEAK_OK' in p2.stdout


##
# 5. Cross-arch arm64 compilation + Arm64Linker multi-base relocation verification


def test_arm64_relocatable_compile_and_patch() -> None:
    import builtins

    arm64 = Target('arm64', 'linux')
    gdict = _fixtures.__dict__
    bdict = builtins.__dict__
    opt_tier = next(t for t in TIERS.values() if t.speculates)

    compiled = 0
    for fn in (_fixtures.fn_arith_and_float, _fixtures.fn_virtual_iters, _fixtures.fn_globals_and_module,
               _fixtures.fn_enum_compare, _fixtures.fn_generator_sum):
        store = ProfileStore()
        profile = RecordedProfile(store)
        sp = plan_sites(fn.__code__, profile, global_dicts=(id(gdict), id(bdict)))
        made = Inputs(
            tier=opt_tier,
            profile=profile,
            dicts=(gdict, bdict),
            site_plans=sp,
            use_deps=False,
        )
        art = compile_relocatable(fn.__code__, made, target=arm64, direct_entries=True, use_deps=False)
        assert art.variant.arch == 'arm64'
        assert len(art.text_bytes) == art.pt_offset
        assert len(art.patch_slots) > 0
        assert len(art.arm64_relocs) > 0

        # Patch at 6 diverse 64-byte-aligned addresses including 4KB page crossings & high 48-bit addresses!
        images = [
            patch_arm64_text(art, base_addr=base)
            for base in (0x0, 0x1000, 0x1fc0, 0x400000, 0x7fff00001f80, 0x555555555540)
        ]
        assert all(len(img) == art.pt_offset for img in images)
        # Same page-offset bases (0x0 vs 0x1000 vs 0x400000) MUST produce identical patched arm64 code!
        assert images[0] == images[1] == images[3]
        # Different page-offset base (0x1fc0 crossing page boundary) produces distinct ADRP/LO12 encoding!
        assert images[0] != images[2]
        compiled += 1
    assert compiled == 5


##
# 6. Concurrent 8-process cache stress test (<= 8 vcores!)


_STRESS_WORKER = textwrap.dedent("""
import sys, time
import paal, paal.runtime
from paal.hir.vault import CacheConfig, register_engine
from paal.hir.vault.tests import _fixtures

cache_dir = sys.argv[1]
wid = int(sys.argv[2])
cfg = CacheConfig(cache_dir=cache_dir)
eng = register_engine(cfg, name=f"hir-stress-{wid}")
paal.install(engine=f"hir-stress-{wid}", threshold=2, compile_workers=0, direct_entries=True)
try:
    first = _fixtures.run_all_workloads()
    for i in range(60):
        assert _fixtures.run_all_workloads() == first
        if i < 30:
            time.sleep(0.001)
    deadline = time.perf_counter() + 10.0 * float(__import__("os").environ.get("A64_PATIENCE", "1.0"))
    while paal._rt.get_compile_queue_length() > 0 and time.perf_counter() < deadline:
        time.sleep(0.01)
    assert not eng._cache_errors, eng._cache_errors
    assert not eng.errors, eng.errors
finally:
    paal.uninstall()
""")


def test_concurrent_8_processes_shared_cache() -> None:
    with tempfile.TemporaryDirectory() as d:
        def run_one(wid: int) -> tuple[int, str, str]:
            p = subprocess.run(
                [sys.executable, '-c', _STRESS_WORKER, d, str(wid)],
                capture_output=True,
                text=True,
                check=False,
                timeout=int(60 * _PATIENCE),
            )
            return p.returncode, p.stdout, p.stderr

        with concurrent.futures.ThreadPoolExecutor(max_workers=8) as ex:
            results = list(ex.map(run_one, range(8)))
        for wid, (rc, out, err) in enumerate(results):
            assert rc == 0, f'worker {wid} failed rc={rc}\nSTDOUT:\n{out}\nSTDERR:\n{err}'
