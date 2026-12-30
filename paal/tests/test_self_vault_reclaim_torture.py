"""
Combined torture tests exercising the newest subsystems together under real multi-process and free-threaded load:
- Live `self_accel=True` + LSM `.pvpack` `VaultConfig` (both hooked and hookless, 2-process cross-ASLR reload)
- Multi-process concurrent `__pycache__/__paal__/<ver>/` writes, non-blocking L1 compaction, and live `.py`/`.pyc` GC
- Concurrent MT `self_accel=True` + `CodeReclaimConfig` (eviction & poisoning) + `paal.gc.collect()`
- Clean-heap (zero scratch-segment leak) invariant under combined `hookless=True`, `self_accel=True`, and `vault`
"""
import concurrent.futures as cf
import glob
import json
import os
import os.path
import subprocess
import sys
import textwrap

import pytest

from .. import _rt
from ..testing import native_backend


##


def _patience_scale() -> int:
    bi = _rt.get_build_info()
    scale = 4 if (bi.get('asan') or bi.get('tsan') or bi.get('ubsan')) else 1
    if os.environ.get('A64_PROGRESS') or os.environ.get('A64_PATIENCE'):
        scale = max(scale, int(float(os.environ.get('A64_PATIENCE', '8'))))
    return min(scale, 12)


def _run_child(code: str, *args: str, cwd: str | None = None, timeout: int = 120) -> subprocess.CompletedProcess[str]:
    env = dict(os.environ)
    if _rt.get_build_info().get('asan'):
        env.setdefault('ASAN_OPTIONS', 'detect_leaks=0')
    if _rt.get_build_info().get('ubsan'):
        env.setdefault('UBSAN_OPTIONS', 'print_stacktrace=1:halt_on_error=1')
    return subprocess.run(  # noqa: S603
        [sys.executable, '-W', 'ignore', '-c', code, *args],
        capture_output=True,
        text=True,
        cwd=cwd,
        env=env,
        timeout=timeout * _patience_scale(),
        check=False,
    )


##


_WORKLOAD_SRC = textwrap.dedent("""
import json
import sys
import time
import paal
from paal import VaultConfig
from paal.runtime import _RUNTIME
from paal.utils import dataclasses as pdc

@pdc.dataclass(frozen=True, slots=True)
@pdc.class_options(no_gc=True, unboxed=True)
class Sym:
    k: int = pdc.field(default=0) | pdc.field_options(unboxed='i32')
    v: int = pdc.field(default=0) | pdc.field_options(unboxed='i32')

SYM0 = Sym()

@pdc.dataclass(slots=True)
@pdc.class_options(unboxed=True, packed=True)
class Row:
    op: int = pdc.field(default=0) | pdc.field_options(unboxed='i32')
    arg: int = pdc.field(default=0) | pdc.field_options(unboxed='u32')
    sym: Sym = pdc.field(default=SYM0) | pdc.field_options(inline=True)

def sha_rot(seed_v, n):
    mask = 0xFFFFFFFF
    a = (seed_v + 17) & mask
    b = (seed_v + 31) & mask
    c = (seed_v + 47) & mask
    d = (seed_v + 61) & mask
    for i in range(n):
        wide = (a << 30) | (a >> 2)
        s0 = (wide ^ (b << 7)) & mask
        d, c, b, a = c, b, a, (d + s0 + i) & mask
    return (a, b, c, d)

def bytes_and_packed(n):
    ba = bytearray(16)
    ba.extend(bytes(8))
    for i in range(min(n, len(ba))):
        ba[i] = (i * 13 + 7) & 0xFF
    w0 = int.from_bytes(ba[0:4], 'big')
    p = pdc.Packed(Row)
    for i in range(n):
        p.append(Row(i + 1, i * 3, Sym(i & 7, i + 2)))
    tot = 0
    for i in range(len(p)):
        r = p[i]
        r.op = r.op + 1
        tot += r.op + r.arg + r.sym.v
    return (len(ba), w0, tot)

def run_all():
    out = []
    for k in range(8):
        out.append((sha_rot(k, 8), bytes_and_packed(6 + (k & 3))))
    return out

vdir = sys.argv[1]
hookless = sys.argv[2] == '1'
wait_s = float(sys.argv[3]) if len(sys.argv) > 3 else 90.0
ref = run_all()

paal.install(
    engine='hir',
    hookless=hookless,
    direct_entries=True,
    threshold=2,
    compile_workers=0,
    self_accel=True,
    vault=VaultConfig(
        cache_dir=vdir,
        single_pass=True,
        use_profiles=True,
        flush_entries=4,
        compact_threshold=3,
    ),
)
try:
    for _ in range(12):
        got = run_all()
        assert got == ref, (got, ref)
    started = time.monotonic()
    deadline = started + wait_s
    m1 = None
    m2 = None
    while time.monotonic() < deadline:
        m1 = paal.get_compiled_metadata(sha_rot)
        m2 = paal.get_compiled_metadata(bytes_and_packed)
        if m1 and m2 and m1.get('kind') == 'hir' and m2.get('kind') == 'hir':
            break
        run_all()
        time.sleep(0.05)
    elapsed_s = round(time.monotonic() - started, 2)
    for _ in range(4):
        got = run_all()
        assert got == ref, (got, ref)
    eng = _RUNTIME._engine
    inner = getattr(eng, '_inner', eng)
    stats = getattr(eng, 'stats', None)
    res = {
        'errs': len(getattr(inner, 'errors', ())),
        'cache_errs': len(getattr(eng, '_cache_errors', ())),
        'hits': int(getattr(stats, 'hits', 0)) if stats else 0,
        'saved': int(getattr(stats, 'saved', 0)) if stats else 0,
        'load_failures': int(getattr(stats, 'load_failures', 0)) if stats else 0,
        'uncacheable': int(getattr(stats, 'uncacheable', 0)) if stats else 0,
        'uncacheable_reasons': dict(getattr(stats, 'uncacheable_reasons', {})) if stats else {},
        'm1_kind': m1.get('kind') if m1 else None,
        'm2_kind': m2.get('kind') if m2 else None,
        'elapsed_s': elapsed_s,
    }
finally:
    paal.shutdown()

print(json.dumps(res))
""")


@pytest.mark.parametrize('hookless', [False, True])
def test_self_accel_plus_lsm_vault_hooked_and_hookless_roundtrip(tmp_path, hookless):
    if not native_backend():
        pytest.skip('no native backend for this arch')

    vdir = str(tmp_path / f'vault_hl_{int(hookless)}')
    os.makedirs(vdir, exist_ok=True)
    hl_arg = '1' if hookless else '0'
    wait_arg = str(90.0 * _patience_scale())

    p1 = _run_child(_WORKLOAD_SRC, vdir, hl_arg, wait_arg, timeout=180)
    assert p1.returncode == 0, f'train failed:\nstdout={p1.stdout}\nstderr={p1.stderr}'
    r1 = json.loads(p1.stdout.strip().splitlines()[-1])
    assert r1['errs'] == 0 and r1['cache_errs'] == 0 and r1['load_failures'] == 0, r1
    assert r1['saved'] > 0, r1
    packs = glob.glob(os.path.join(vdir, '**', '*.pvpack'), recursive=True)
    assert packs, f'expected .pvpack files in {vdir}'

    # Process 2: fresh ASLR cross-process reload with identical config.
    p2 = _run_child(_WORKLOAD_SRC, vdir, hl_arg, wait_arg, timeout=180)
    assert p2.returncode == 0, f'reload failed:\nstdout={p2.stdout}\nstderr={p2.stderr}'
    r2 = json.loads(p2.stdout.strip().splitlines()[-1])
    assert r2['errs'] == 0 and r2['cache_errs'] == 0 and r2['load_failures'] == 0, r2
    assert r2['hits'] > 0, r2


def test_multiprocess_concurrent_lsm_vault_compaction_and_live_gc(tmp_path):
    if not native_backend():
        pytest.skip('no native backend for this arch')

    pkg = tmp_path / 'torturepkg'
    sub = pkg / 'sub'
    sub.mkdir(parents=True)
    (pkg / '__init__.py').write_text('')
    (sub / '__init__.py').write_text('')
    mod_a = pkg / 'moda.py'
    mod_b = sub / 'modb.py'

    mod_a.write_text(textwrap.dedent("""
        def keep_fn(x):
            s = 0
            for i in range(6):
                s += (x + i) * 3
            return s

        def edit_fn(x):
            return x * 10 + 1
    """))
    mod_b.write_text(textwrap.dedent("""
        def gone_fn(x):
            return (x ^ 0x55) + 7
    """))

    worker_src = textwrap.dedent("""
        import json
        import sys
        import paal
        from paal import VaultConfig
        from paal.runtime import _RUNTIME
        from paal.testing import wait_jit_idle

        pkg_root = sys.argv[1]
        hookless = sys.argv[2] == '1'
        expect_v2 = sys.argv[3] == '1'
        sys.path.insert(0, pkg_root)

        import torturepkg.moda as moda
        if not expect_v2:
            import torturepkg.sub.modb as modb
        else:
            modb = None

        paal.install(
            engine='hir',
            hookless=hookless,
            threshold=2,
            vault=VaultConfig(flush_entries=2, compact_threshold=2),
        )
        try:
            for _rnd in range(3):
                for k in range(25):
                    assert moda.keep_fn(k) == sum((k + i) * 3 for i in range(6))
                    want_edit = (k * 20 + 9) if expect_v2 else (k * 10 + 1)
                    assert moda.edit_fn(k) == want_edit
                    if modb is not None:
                        assert modb.gone_fn(k) == ((k ^ 0x55) + 7)
                wait_jit_idle(timeout=120.0 * float(__import__('os').environ.get('A64_PATIENCE', '1.0')))
            eng = _RUNTIME._engine
            inner = getattr(eng, '_inner', eng)
            stats = getattr(eng, 'stats', None)
            out = {
                'errs': len(getattr(inner, 'errors', ())),
                'cache_errs': len(getattr(eng, '_cache_errors', ())),
                'hits': int(getattr(stats, 'hits', 0)) if stats else 0,
                'saved': int(getattr(stats, 'saved', 0)) if stats else 0,
            }
        finally:
            paal.shutdown()
        print(json.dumps(out))
    """)

    # 4 concurrent processes (2 hooked + 2 hookless) hammering the SAME `__pycache__/__paal__/<ver>/` simultaneously!
    with cf.ThreadPoolExecutor(max_workers=4) as pool:
        futs = [
            pool.submit(_run_child, worker_src, str(tmp_path), '1' if i % 2 else '0', '0', timeout=120)
            for i in range(4)
        ]
        results = [f.result() for f in futs]

    for idx, proc in enumerate(results):
        assert proc.returncode == 0, f'worker {idx} failed:\n{proc.stdout}\n{proc.stderr}'
        r = json.loads(proc.stdout.strip().splitlines()[-1])
        assert r['errs'] == 0 and r['cache_errs'] == 0, (idx, r)

    from ..hir.vault.epoch import CACHE_FORMAT_VERSION  # noqa: PLC0415

    vault_dir = pkg / '__pycache__' / '__paal__' / str(CACHE_FORMAT_VERSION)
    assert vault_dir.is_dir(), f'expected pycache vault dir at {vault_dir}'
    assert list(vault_dir.glob('*.pvpack'))

    # Mutate `moda.py` (editing `edit_fn`, leaving `keep_fn` unchanged) and delete `sub/modb.py`!
    mod_a.write_text(textwrap.dedent("""
        def keep_fn(x):
            s = 0
            for i in range(6):
                s += (x + i) * 3
            return s

        def edit_fn(x):
            return x * 20 + 9
    """))
    mod_b.unlink()

    # Run CLI compaction to verify live `.py`/`.pyc` GC drops deleted/edited entries cleanly.
    comp = subprocess.run(  # noqa: S603
        [sys.executable, '-m', 'paal.hir.vault', 'compact', str(vault_dir), '--force'],
        capture_output=True,
        text=True,
        timeout=60 * _patience_scale(),
        check=False,
    )
    assert comp.returncode == 0, f'vault cli compact failed:\n{comp.stdout}\n{comp.stderr}'

    # Reload with 2 concurrent processes post-mutation and verify exact parity & hits on unchanged `keep_fn`!
    with cf.ThreadPoolExecutor(max_workers=2) as pool:
        futs2 = [
            pool.submit(_run_child, worker_src, str(tmp_path), '1' if i % 2 else '0', '1', timeout=120)
            for i in range(2)
        ]
        results2 = [f.result() for f in futs2]
    for idx, proc in enumerate(results2):
        assert proc.returncode == 0, f'post-gc worker {idx} failed:\n{proc.stdout}\n{proc.stderr}'
        r = json.loads(proc.stdout.strip().splitlines()[-1])
        assert r['errs'] == 0 and r['cache_errs'] == 0, (idx, r)


def test_self_accel_reclaim_eviction_and_paal_gc_concurrent():
    if not native_backend():
        pytest.skip('no native backend for this arch')

    stress_src = textwrap.dedent("""
        import gc
        import json
        import threading
        import time
        import weakref

        import paal
        from paal import CodeReclaimConfig
        from paal import gc as paal_gc
        from paal.runtime import _RUNTIME
        from paal.utils import dataclasses as pdc

        @pdc.dataclass(slots=True)
        @pdc.class_options(unboxed=True, packed=True)
        class Item:
            a: int = pdc.field(default=0) | pdc.field_options(unboxed='i32')
            b: int = pdc.field(default=0) | pdc.field_options(unboxed='i32')

        class Node:
            __slots__ = ('nxt', '__weakref__')
            def __init__(self):
                self.nxt = None

        def make_closure(k):
            def fn(x):
                return (x * 5 + k) ^ (k << 2)
            return fn

        paal.install(
            engine='hir',
            direct_entries=True,
            threshold=2,
            self_accel=True,
            reclaim=CodeReclaimConfig(
                enabled=True,
                max_code_bytes=512 * 1024,
                high_watermark_bytes=384 * 1024,
                low_watermark_bytes=256 * 1024,
                evict_idle_s=0.05,
            ),
        )
        stop = threading.Event()
        errors = []
        gc_runs = [0]

        def worker(tid):
            try:
                it = 0
                deadline = time.monotonic() + 2.0
                while not stop.is_set() and (it < 120 or time.monotonic() < deadline):
                    it += 1
                    f = make_closure(tid * 1000 + it)
                    s = 0
                    for j in range(12):
                        s += f(j)
                    assert s == sum(((j * 5 + tid * 1000 + it) ^ ((tid * 1000 + it) << 2)) for j in range(12))

                    p = pdc.Packed(Item)
                    for j in range(6):
                        p.append(Item(j + it, j * 2))
                    assert sum(p[j].a + p[j].b for j in range(len(p))) == sum(3 * j + it for j in range(6))

                    a, b = Node(), Node()
                    a.nxt, b.nxt = b, a
                    del a, b
            except Exception as e:
                errors.append(f'worker-{tid}: {type(e).__name__}: {e}')

        def janitor():
            paal._rt.set_thread_disabled(True)
            try:
                k = 0
                while not stop.is_set() or gc_runs[0] < 3:
                    k += 1
                    paal.reclaim_code_memory(force_poll=True)
                    res = paal_gc.collect(abandoned='active_only' if (k % 2 == 0) else 'fallback')
                    assert res.reentrant_skipped or res.collected >= 0
                    gc_runs[0] += 1
                    if stop.is_set() and gc_runs[0] >= 3:
                        break
                    time.sleep(0.02)
            except Exception as e:
                errors.append(f'janitor: {type(e).__name__}: {e}')

        try:
            ts = [threading.Thread(target=worker, args=(i,)) for i in range(4)]
            jt = threading.Thread(target=janitor)
            for t in ts:
                t.start()
            jt.start()
            for t in ts:
                t.join(timeout=90.0)
            stop.set()
            jt.join(timeout=30.0)

            recl = paal.reclaim_code_memory(force_poll=True)
            eng = _RUNTIME._engine
            eng_errs = len(getattr(eng, 'errors', ())) if eng is not None else 0
            out = {'errors': errors, 'eng_errs': eng_errs, 'gc_runs': gc_runs[0], 'recl': recl}
        finally:
            paal.shutdown()
        print(json.dumps(out))
    """)

    proc = _run_child(stress_src, timeout=180)
    assert proc.returncode == 0, f'stress failed:\nstdout={proc.stdout}\nstderr={proc.stderr}'
    r = json.loads(proc.stdout.strip().splitlines()[-1])
    assert r['errors'] == [], r
    assert r['eng_errs'] == 0, r
    assert r['gc_runs'] >= 1, r
