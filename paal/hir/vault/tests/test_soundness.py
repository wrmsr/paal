"""Soundness, invalidation, determinism, refcount-leak, arm64 relocation, and multi-process concurrency tests."""
import concurrent.futures as cf
import json
import os
import tempfile
import textwrap

from ....targets import Target
from ...profiling.reading import RecordedProfile
from ...profiling.store import ProfileStore
from ...runtime.compiling import Inputs
from ...runtime.compiling import plan_sites
from ...runtime.tiers import TIERS
from ..loader import patch_arm64_text
from ..reloc import compile_relocatable
from . import _fixtures
from ._phases import Phases


##


_WARM_SNIPPET = """
def _warm_all():
    for _ in range(2):
        _fixtures.run_all_workloads()
    _dl = time.perf_counter() + 20.0 * float(__import__("os").environ.get("A64_PATIENCE", "1.0"))
    while not paal.runtime.is_runtime_idle() and time.perf_counter() < _dl:
        time.sleep(0.01)
    for _rnd in range(20):
        _c_before = paal.runtime._RUNTIME.compiles
        _d_before = [paal._rt.get_code_state(fn.__code__)["deopts"] for fn in _fixtures.ALL_WORKLOAD_FUNCS]
        for _ in range(20):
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


##
# 1. Two-process bit-for-bit .text determinism across ASLR + shifted type/func versions


# What is compared is the relocatable code of ONE compile, made twice: each process records every workload function
# over the same calls (`paal.hir.testing.record`: first-tier code made and run here, nothing in the background - the
# session's threshold is out of reach) and makes its optimizing code from that. The inputs are then the same in both
# processes, and the text may differ by nothing but what relocation leaves in it.
#
# (It used to compare what two warmed-up sessions happened to end on. Which compile a function ends on depends on
# when the compile thread reaches it - before a site has seen all its types and so into a storm and a recompile
# without that site, or after - and with the suite's other workers on the machine two processes ended differently:
# `fn_isinstance_and_abc` and `fn_own_dict_and_delete`, in two runs of eight on a machine twice oversubscribed.)
_DET_SCRIPT = textwrap.dedent("""
import hashlib, json, sys
import paal
from paal.hir.runtime.compiling import Inputs, plan_sites
from paal.hir.runtime.tiers import OPTIMIZING
from paal.hir.testing import record
from paal.hir.vault import UncacheableError, compile_relocatable
from paal.hir.vault.artifact import FuncVersionSlot, KeysVersionSlot, TypeVersionSlot

shift = int(sys.argv[1])
if shift:
    _dummies = [type(f"_DetShift{i}", (), {"x": i}) for i in range(shift)]
    for d in _dummies:
        paal._rt.type_version(d)

from paal.hir.vault.tests import _fixtures as fx

CALLS = [
    (fx.fn_arith_and_float, lambda: (20,)),
    (fx.fn_big_int_and_bits, lambda: (10,)),
    (fx.fn_virtual_iters, lambda: ([1, 2, 3, 4, 5], (10, 20, 30))),
    (fx.fn_attrs_and_slots, lambda: (10,)),
    (fx.fn_own_dict_and_delete, lambda: (7,)),
    (fx.fn_records, lambda: (10,)),
    (fx.fn_polymorphic, lambda: ([fx.PolyA(1), fx.PolyB(2), fx.PolyC(3), fx.PolyA(4), fx.PolyB(5), fx.PolyC(6)],)),
    (fx.fn_calls_and_builtins, lambda: ("  HelloWorld123  ", 5)),
    (fx.fn_map_partial, lambda: ([1, 2, 3, 4],)),
    (fx.fn_isinstance_and_abc, lambda: ([1, "hi", 2.5, fx.Rect(3, 4), {"a": 1}, True, fx.Point(1, 2)],)),
    (fx.fn_enum_compare, lambda: (fx.Color.GREEN, 5)),
    (fx.fn_globals_and_module, lambda: (9,)),
    (fx.fn_closure_caller, lambda: (15,)),
    (fx.fn_generator_sum, lambda: (12,)),
    (fx.fn_spliced_exception, lambda: ([1, 2, -1, 3, -5, 4],)),
    (fx.fn_mutate_dep_target, lambda: (6,)),
    (fx.fn_bound_method_attr, lambda: (fx.Point(3, 4),)),
]
assert [fn for fn, _ in CALLS] == list(fx.ALL_WORKLOAD_FUNCS)

paal.install(engine="hir", threshold=10**9, compile_workers=0, direct_entries=True)
try:
    shas = {}
    versions = {}
    refused = {}
    for fn, args in CALLS:
        profile = record(fn, [args])
        dicts = (fn.__globals__, fn.__builtins__)
        made = Inputs(
            tier=OPTIMIZING,
            profile=profile,
            dicts=dicts,
            site_plans=plan_sites(fn.__code__, profile, global_dicts=(id(dicts[0]), id(dicts[1]))),
        )
        try:
            art = compile_relocatable(fn.__code__, made, direct_entries=True)
        except UncacheableError as e:
            refused[fn.__name__] = e.reason
            continue
        h = hashlib.sha256(art.text_bytes)
        slots = art.patch_slots
        if art.frameless is not None:
            h.update(art.frameless.text_bytes)
            slots += art.frameless.patch_slots
        shas[fn.__name__] = h.hexdigest()
        versions[fn.__name__] = sum(isinstance(s, (TypeVersionSlot, KeysVersionSlot, FuncVersionSlot)) for s in slots)
    print("RESULT:" + json.dumps({"shas": shas, "versions": versions, "refused": refused}))
finally:
    paal.uninstall()
""")


def test_two_process_bit_identical_text() -> None:
    phases = Phases()
    out = []
    for shift in ('0', '300'):
        p = phases.run(_DET_SCRIPT, shift, label=f'shift={shift}')
        assert p.returncode == 0, f'[shift={shift}] rc={p.returncode}\n{p.stdout}\n{p.stderr}'
        out.append(json.loads(next(l[7:] for l in p.stdout.splitlines() if l.startswith('RESULT:'))))
    r1, r2 = out
    assert r1['refused'] == r2['refused'], (r1['refused'], r2['refused'])
    assert sorted(r1['shas']) == sorted(r2['shas'])
    assert len(r1['shas']) >= 15, f'compiled={sorted(r1["shas"])} refused={r1["refused"]}'
    # (made from what was recorded, not from nothing: the code is specialized on types and their keys, whose
    # versions the second process has shifted - there is something for relocation to get wrong)
    assert r1['versions'] == r2['versions'], (r1['versions'], r2['versions'])
    assert sum(r1['versions'].values()) >= 10, r1['versions']
    mismatches = {k: (v, r2['shas'][k]) for k, v in r1['shas'].items() if v != r2['shas'][k]}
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
        phases = Phases()
        p1 = phases.run(_MUTATION_SCRIPT, d, 'train', label='train')
        assert p1.returncode == 0, f'{p1.stdout}\n{p1.stderr}'
        p2 = phases.run(_MUTATION_SCRIPT, d, 'reload', label='reload')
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
        phases = Phases()
        p1 = phases.run(_SWAP_LAYOUT_SCRIPT, d, '0', label='shifted=0')
        assert p1.returncode == 0, p1.stderr
        i1 = json.loads(next(l[10:] for l in p1.stdout.splitlines() if l.startswith('SWAP_INFO:')))
        assert i1['stats']['saved'] >= 2, i1

        p2 = phases.run(_SWAP_LAYOUT_SCRIPT, d, '1', label='shifted=1')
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
        # Warm up and drain any lazy background compiles (including >PAAL_DEOPT_STORM=64 storm recompiles on
        # intentional-deopt fixtures) before measuring steady-state refcount and block delta!
        for _ in range(10):
            paal._rt.set_thread_disabled(True)
            c_prev = paal.runtime._RUNTIME.compiles
            d_prev = [paal._rt.get_code_state(fn.__code__)["deopts"] for fn in _fixtures.ALL_WORKLOAD_FUNCS]
            paal._rt.set_thread_disabled(False)
            for _ in range(70):
                _fixtures.run_all_workloads()
            dl = time.perf_counter() + 20.0 * float(__import__("os").environ.get("A64_PATIENCE", "1.0"))
            while not paal.runtime.is_runtime_idle() and time.perf_counter() < dl:
                time.sleep(0.01)
            paal._rt.set_thread_disabled(True)
            d_after = [paal._rt.get_code_state(fn.__code__)["deopts"] for fn in _fixtures.ALL_WORKLOAD_FUNCS]
            settled = (
                paal.runtime._RUNTIME.compiles == c_prev
                and d_after == d_prev
                and all(
                    (md := paal.get_compiled_metadata(fn.__code__)) is not None
                    and md.get("tier") == "optimizing"
                    and not md.get("held_back")
                    for fn in _fixtures.ALL_WORKLOAD_FUNCS
                )
            )
            paal._rt.set_thread_disabled(False)
            if settled:
                dl = time.perf_counter() + 20.0 * float(__import__("os").environ.get("A64_PATIENCE", "1.0"))
                while not paal.runtime.is_runtime_idle() and time.perf_counter() < dl:
                    time.sleep(0.01)
                break
        # Keep JIT disabled across test-harness GC so finalizers on Vault internals (`PackReader.__del__`) cannot
        # enqueue unrelated background compiles right on the boundary of the leak-measurement window.
        paal._rt.set_thread_disabled(True)
        gc.collect()
        rc_point_before = sys.getrefcount(_fixtures.Point)
        rc_str_before = sys.getrefcount("  HelloWorld123  ")
        blocks_before = sys.getallocatedblocks()
        compiles_before = paal.runtime._RUNTIME.compiles
        paal._rt.set_thread_disabled(False)

        for _ in range(500):
            _fixtures.run_all_workloads()
        dl = time.perf_counter() + 20.0 * float(__import__("os").environ.get("A64_PATIENCE", "1.0"))
        while not paal.runtime.is_runtime_idle() and time.perf_counter() < dl:
            time.sleep(0.01)
        paal._rt.set_thread_disabled(True)
        gc.collect()
        rc_point_after = sys.getrefcount(_fixtures.Point)
        rc_str_after = sys.getrefcount("  HelloWorld123  ")
        blocks_after = sys.getallocatedblocks()
        compiles_after = paal.runtime._RUNTIME.compiles
        paal._rt.set_thread_disabled(False)

        assert abs(rc_point_after - rc_point_before) <= 2, f"Point ref drift: {rc_point_before} -> {rc_point_after}"
        assert abs(rc_str_after - rc_str_before) <= 2, f"str refcount drift: {rc_str_before} -> {rc_str_after}"
        # Allow small allocator churn, forbid linear leak across 500 full workload runs (>5000 blocks would be a leak).
        assert blocks_after - blocks_before < 2000, (
            f"block leak: {blocks_before} -> {blocks_after} (compiles {compiles_before} -> {compiles_after})"
        )
        print(f"LEAK_OK blocks_delta={blocks_after - blocks_before} compiles={compiles_before}->{compiles_after}")
finally:
    paal.uninstall()
""")


def test_reloaded_code_zero_refcount_leaks() -> None:
    with tempfile.TemporaryDirectory() as d:
        phases = Phases()
        p1 = phases.run(_LEAK_SCRIPT, d, 'train', label='train')
        assert p1.returncode == 0, p1.stderr
        p2 = phases.run(_LEAK_SCRIPT, d, 'reload', label='reload')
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
        phases = Phases()

        def run_one(wid: int) -> tuple[int, str, str]:
            p = phases.run(_STRESS_WORKER, d, str(wid), label=f'worker {wid}')
            return p.returncode, p.stdout, p.stderr

        with cf.ThreadPoolExecutor(max_workers=8) as ex:
            results = list(ex.map(run_one, range(8)))
        for wid, (rc, out, err) in enumerate(results):
            assert rc == 0, f'worker {wid} failed rc={rc}\nSTDOUT:\n{out}\nSTDERR:\n{err}'


##
# 7. Mutated globals in Process 1 must NEVER produce tautological reloads in Process 2


def test_mutated_globals_reject_stale_vault_artifacts_cross_process() -> None:
    """
    Regression test for tautological `GlobalValueCheck` / `DepGlobalSpec` and `FieldPlanCheck` small-int aliasing:
    Process 1 mutates watched globals (small int, big int, float, interned str, frozendict, aliased function,
    opaque object type) and monkey-patches a method whose `co_consts` contains `1`, then persists recompiled artifacts.
    Process 2 imports the module fresh with the original globals and MUST reject stale artifacts (exact results, zero
    silent wrong-code miscompilations, and zero spurious `resolve failed for FieldPlanCheck` load failures).
    """

    mod_src = textwrap.dedent("""
        import dataclasses

        G_SMALL = 3
        G_BIG = 10_000
        G_FLT = 1.5
        G_TAG = 'alpha'
        G_FD = frozendict({'k': 1, 0: 10})

        def fn_a(x):
            return x + 100

        def fn_b(x):
            return x + 900

        G_FN = fn_a

        class BoxA:
            __slots__ = ('v',)
            def __init__(self, v):
                self.v = v

        class BoxB:
            __slots__ = ('pad', 'v')
            def __init__(self, v):
                self.pad = 777
                self.v = v

        G_OBJ = BoxA(5)

        @dataclasses.dataclass(frozen=True, slots=False)
        class RecDC:
            a: object
            b: object = 1

        class SlotNode:
            __slots__ = ('x',)
            def __init__(self, x):
                self.x = x
            def bump(self, d):
                self.x = self.x + d
                return self.x

        def use_small(x):
            return x * G_SMALL + 1

        def use_big(x):
            return x + G_BIG

        def use_flt(x):
            return x + G_FLT

        def use_tag():
            return G_TAG

        def use_fd():
            return G_FD['k'] + G_FD[0]

        def use_fn(x):
            return G_FN(x)

        def use_obj():
            return G_OBJ.v

        def use_rec(x):
            r = RecDC(x)
            return r.a + r.b

        def run_all(x):
            return (
                use_small(x),
                use_big(x),
                use_flt(float(x)),
                use_tag(),
                use_fd(),
                use_fn(x),
                use_obj(),
                use_rec(x),
            )
    """)

    runner = textwrap.dedent("""
        import json, sys
        import paal
        from paal.hir.vault import CacheConfig, register_engine
        from paal.testing import wait_jit_idle

        mod_dir, cache_dir, phase = sys.argv[1], sys.argv[2], sys.argv[3]
        sys.path.insert(0, mod_dir)
        import mut_g_mod as m

        cfg = CacheConfig(cache_dir=cache_dir, read_only=(phase != 'train'))
        eng = register_engine(cfg, name='hir_mut_globals')
        paal.install(threshold=2, engine='hir_mut_globals', direct_entries=True)
        try:
            if phase == 'train':
                for _ in range(16):
                    m.run_all(1)
                    wait_jit_idle(timeout=30.0)
                # Now mutate every global and monkey-patch SlotNode.bump (with const `1`), then re-warm & save!
                m.G_SMALL = 7
                m.G_BIG = 20_000
                m.G_FLT = 2.5
                m.G_TAG = 'beta'
                m.G_FD = frozendict({'k': 9, 0: 90})
                m.G_FN = m.fn_b
                m.G_OBJ = m.BoxB(5)
                orig_bump = m.SlotNode.bump
                def patched_bump(self, d):
                    return orig_bump(self, d + 1)
                m.SlotNode.bump = patched_bump
                sn = m.SlotNode(1)
                for _ in range(20):
                    mut_out = m.run_all(1)
                    sn.bump(1)
                    wait_jit_idle(timeout=30.0)
                print('JSON_RESULT:' + json.dumps({
                    'out': list(mut_out),
                    'stats': eng.stats.snapshot(),
                    'errors': eng._cache_errors,
                }))
            else:
                for _ in range(12):
                    fresh_out = m.run_all(1)
                    wait_jit_idle(timeout=30.0)
                print('JSON_RESULT:' + json.dumps({
                    'out': list(fresh_out),
                    'stats': eng.stats.snapshot(),
                    'errors': eng._cache_errors,
                }))
        finally:
            paal.shutdown()
    """)

    with tempfile.TemporaryDirectory() as d:
        mod_dir = os.path.join(d, 'mod')
        cache_dir = os.path.join(d, 'cache')
        os.makedirs(mod_dir)
        with open(os.path.join(mod_dir, 'mut_g_mod.py'), 'w', encoding='utf-8') as f:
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
        assert not tr['errors'], tr
        assert tr['out'] == [8, 20_001, 3.5, 'beta', 99, 901, 5, 2], tr
        assert tr['stats']['saved'] >= 1, tr

        rl = run('reload')
        assert not rl['errors'], rl
        # Process 2 MUST see original module globals, NEVER Process 1's mutated baked constants!
        assert rl['out'] == [4, 10_001, 2.5, 'alpha', 11, 101, 5, 2], rl
        lfr = rl['stats'].get('load_failure_reasons', {})
        assert 'resolve failed for FieldPlanCheck' not in lfr, lfr


def test_mutated_class_attrs_and_methods_reject_stale_vault_artifacts_cross_process() -> None:
    """
    Regression test for `ClassAttrCheck`: Process 1 mutates class attributes (`plan_class_value`, `plan_class_attr`,
    PEA-folded class defaults, managed-dict fallback defaults, non-small ints) and monkey-patches methods,
    classmethods, properties, dunders, and `super()` targets before saving recompiled artifacts.
    Process 2 MUST:
      1. Achieve genuine Vault cache hits on unmutated artifacts (no false rejections).
      2. Reject every stale artifact trained after Process-1 class mutations, returning exact fresh results.
    """

    mod_src = textwrap.dedent("""
        class Base:
            base_val = 10
            def super_m(self, x):
                return x + 5

        class Holder(Base):
            shared_def = 42
            big_def = 10_000

            def __init__(self, a, b):
                self.a = a
                self.b = b

            def calc(self, x):
                return self.a + x + 1

            @classmethod
            def tag(cls, x):
                return x + 100

            @property
            def prop(self):
                return self.a * 2

            def __len__(self):
                return 3

            def call_super(self, x):
                return super().super_m(x) + super().base_val

        def alt_calc(self, x):
            return self.a + x + 900

        @classmethod
        def alt_tag(cls, x):
            return x + 9000

        def alt_prop(self):
            return self.a * 20

        def alt_len(self):
            return 99

        def alt_super_m(self, x):
            return x + 500

        def read_pea_default(salt):
            h = Holder(salt, salt + 1)
            return h.a + h.shared_def + h.big_def

        def read_class_attr(salt):
            return salt + Holder.shared_def + Holder.big_def

        def call_method_and_cls(h, x):
            return h.calc(x) + Holder.tag(x) + h.prop + len(h) + h.call_super(x)
    """)

    runner = textwrap.dedent("""
        import json, sys
        import paal
        from paal.hir.vault import CacheConfig, register_engine
        from paal.testing import wait_jit_idle

        mod_dir, cache_dir, phase = sys.argv[1], sys.argv[2], sys.argv[3]
        sys.path.insert(0, mod_dir)
        import mut_cls_mod as m

        cfg = CacheConfig(cache_dir=cache_dir, read_only=(phase == 'reload'))
        eng = register_engine(cfg, name='hir_mut_cls')
        paal.install(threshold=2, engine='hir_mut_cls', direct_entries=True)
        try:
            if phase == 'train_clean':
                for _ in range(16):
                    for _ in range(8):
                        h = m.Holder(3, 4)
                        out = (
                            m.read_pea_default(3),
                            m.read_class_attr(3),
                            m.call_method_and_cls(h, 3),
                        )
                    wait_jit_idle(timeout=30.0)
            elif phase == 'train_mutated':
                for _ in range(8):
                    for _ in range(8):
                        h = m.Holder(3, 4)
                        m.read_pea_default(3)
                        m.read_class_attr(3)
                        m.call_method_and_cls(h, 3)
                    wait_jit_idle(timeout=30.0)
                m.Holder.shared_def = 100
                m.Holder.big_def = 20_000
                m.Base.base_val = 777
                m.Base.super_m = m.alt_super_m
                m.Holder.calc = m.alt_calc
                m.Holder.tag = m.alt_tag
                m.Holder.prop = property(m.alt_prop)
                m.Holder.__len__ = m.alt_len
                for _ in range(20):
                    for _ in range(8):
                        h = m.Holder(3, 4)
                        out = (
                            m.read_pea_default(3),
                            m.read_class_attr(3),
                            m.call_method_and_cls(h, 3),
                        )
                    wait_jit_idle(timeout=30.0)
            else:
                for _ in range(12):
                    for _ in range(8):
                        h = m.Holder(3, 4)
                        out = (
                            m.read_pea_default(3),
                            m.read_class_attr(3),
                            m.call_method_and_cls(h, 3),
                        )
                    wait_jit_idle(timeout=30.0)

            from_cache = {
                fn.__name__: bool((paal.get_compiled_metadata(fn.__code__) or {}).get('from_disk_cache'))
                for fn in (m.read_pea_default, m.read_class_attr, m.call_method_and_cls)
            }
            print('JSON_RESULT:' + json.dumps({
                'out': list(out),
                'from_cache': from_cache,
                'stats': eng.stats.snapshot(),
                'errors': eng._cache_errors,
            }))
        finally:
            paal.shutdown()
    """)

    with tempfile.TemporaryDirectory() as d:
        mod_dir = os.path.join(d, 'mod')
        clean_cache = os.path.join(d, 'cache_clean')
        mut_cache = os.path.join(d, 'cache_mut')
        os.makedirs(mod_dir)
        with open(os.path.join(mod_dir, 'mut_cls_mod.py'), 'w', encoding='utf-8') as f:
            f.write(mod_src)

        phases = Phases()

        def run(cache_dir: str, phase: str) -> dict:
            p = phases.run(runner, mod_dir, cache_dir, phase, label=phase)
            assert p.returncode == 0, f'[{phase}] rc={p.returncode}\n{p.stdout}\n{p.stderr}'
            for ln in p.stdout.splitlines():
                if ln.startswith('JSON_RESULT:'):
                    return json.loads(ln[len('JSON_RESULT:'):])
            raise AssertionError(p.stdout + p.stderr)

        expected_clean = [
            3 + 42 + 10_000,
            3 + 42 + 10_000,
            (3 + 3 + 1) + (3 + 100) + (3 * 2) + 3 + ((3 + 5) + 10),
        ]
        expected_mut = [
            3 + 100 + 20_000,
            3 + 100 + 20_000,
            (3 + 3 + 900) + (3 + 9000) + (3 * 20) + 99 + ((3 + 500) + 777),
        ]

        # 1. Clean train -> clean reload MUST hit disk cache cleanly!
        tr_clean = run(clean_cache, 'train_clean')
        assert not tr_clean['errors'], tr_clean
        assert tr_clean['out'] == expected_clean, tr_clean
        rl_clean = run(clean_cache, 'reload')
        assert not rl_clean['errors'], rl_clean
        assert rl_clean['out'] == expected_clean, rl_clean
        assert all(rl_clean['from_cache'].values()), rl_clean

        # 2. Mutated train -> fresh reload MUST reject stale class-attr/method artifacts!
        tr_mut = run(mut_cache, 'train_mutated')
        assert not tr_mut['errors'], tr_mut
        assert tr_mut['out'] == expected_mut, tr_mut
        rl_mut = run(mut_cache, 'reload')
        assert not rl_mut['errors'], rl_mut
        assert rl_mut['out'] == expected_clean, rl_mut
        assert not any(rl_mut['from_cache'].values()), rl_mut
        assert rl_mut['stats']['load_failures'] >= 3, rl_mut
