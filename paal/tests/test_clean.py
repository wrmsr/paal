"""
Clean-coordinator vs. ephemeral-scratch-thread isolation (`paal.clean`).

Verifies:
- Fail-closed `clone_clean` / `clone_clean_metadata` semantics (non-GC pass-through, exact `Py_TPFLAGS_HAVE_GC`
  container cloning including untracked atomic tuples/frozensets, `pins` identity preservation, and `TypeError` on
  unknown GC-heap types).
- Ownership transfer via `adopt_clean()` on `DepSet`, `GlobalCacheCells`, `SitePlans`, and `SiteWords` without double
  frees or cross-thread drops.
- `ScratchRunner` lazy startup, `is_scratch_thread()`, `defer_clean_warm()`, exception propagation, and `retire()`.
- Zero background threads spawned on module import.
- Exact CPython 3.15t mimalloc regression test: zero surviving GC-heap objects in `paal-scratch` segments and zero
  cross-thread CPython freelist contamination on `paal-jit` across diverse tier-1/tier-2 `HirEngine` and
  `CachingHirEngine` workloads, plus automatic idle retirement of `paal-scratch`.
"""
import ctypes as ct
import gc
import json
import subprocess
import sys
import threading
import types
import typing as ta
import weakref

import pytest

from .. import _rt
from ..clean import EMPTY_DICT
from ..clean import CleanOpaque
from ..clean import clone_clean
from ..clean import clone_clean_metadata
from ..hir.lifting.plans import NO_CALL_PLANS
from ..hir.lifting.plans import SitePlans
from ..hir.lowering.deps import DepSet
from ..hir.lowering.sitewords import SiteWords
from ..hir.profiling.store import ProfileStore
from ..sites.caches import GlobalCacheCells
from ..testing import native_backend
from ..workers.store import ScopedStore
from ..workers.threads import CleanRunner
from ..workers.threads import ScratchRunner
from ..workers.threads import defer_clean_warm
from ..workers.threads import is_scratch_thread


##


class _Point(ta.NamedTuple):
    x: int
    y: tuple[int, ...]


class _CustomOpaque(CleanOpaque):
    __slots__ = ('tag',)

    def __init__(self, tag: str) -> None:
        super().__init__()
        self.tag = tag


class _UnhandledGcObj:
    def __init__(self, x: int) -> None:
        self.x = x


def test_clone_clean_non_gc_and_opaque_identity() -> None:
    buf = bytearray(32)
    raw_addr = ct.addressof(ct.c_char.from_buffer(buf))
    assert clone_clean(buf) is buf
    assert ct.addressof(ct.c_char.from_buffer(clone_clean(buf))) == raw_addr

    for val in (None, True, False, 42, 3.14, 'hello', b'bytes'):
        assert clone_clean(val) is val

    assert clone_clean(EMPTY_DICT) is EMPTY_DICT

    def sample() -> int:
        return 1

    store = ProfileStore()
    opaque = _CustomOpaque('ok')
    for obj in (
        sample,
        sample.__code__,
        types,
        int,
        len,
        str.upper,
        object.__init__,
        store,
        opaque,
    ):
        assert clone_clean(obj) is obj


def test_clone_clean_reconstructs_gc_containers_including_atomic() -> None:
    # Atomic tuples/frozensets have `gc.is_tracked() == False` yet still carry `Py_TPFLAGS_HAVE_GC` and live in
    # `_Py_MIMALLOC_HEAP_GC`, so `clone_clean` must reconstruct them on the clean thread's heap.
    a, b = 100_001, 200_002
    atomic_tup = (a, b)
    atomic_fs = frozenset((a, b))
    assert not gc.is_tracked(atomic_tup)
    assert not gc.is_tracked(atomic_fs)

    cloned_tup = clone_clean(atomic_tup)
    assert cloned_tup == atomic_tup
    assert cloned_tup is not atomic_tup

    cloned_fs = clone_clean(atomic_fs)
    assert cloned_fs == atomic_fs
    assert cloned_fs is not atomic_fs

    d: dict[str, ta.Any] = {'k': [1, atomic_tup], 's': {a, b}, 'p': _Point(7, atomic_tup)}
    cd = clone_clean(d)
    assert cd == d
    assert cd is not d
    assert cd['k'] is not d['k']
    assert cd['k'][1] is not atomic_tup
    assert cd['s'] is not d['s']
    assert cd['p'] is not d['p']
    assert cd['p'].y is not atomic_tup

    # Empty containers normalize to canonical singletons.
    assert clone_clean({}) is EMPTY_DICT
    assert clone_clean([]) == ()
    assert clone_clean(()) == ()
    assert clone_clean(frozenset()) == frozenset()


def test_clone_clean_metadata_preserves_pins_elements() -> None:
    pin_a = _UnhandledGcObj(1)
    pin_b = _UnhandledGcObj(2)
    orig_pins = [pin_a, pin_b]
    raw_md = {
        'kind': 'hir',
        'sites': [1, 2, 3],
        'empty': {},
        'pins': orig_pins,
    }
    clean_md = clone_clean_metadata(raw_md)
    assert type(clean_md) is dict
    assert clean_md is not raw_md
    assert clean_md['sites'] == [1, 2, 3]
    assert clean_md['sites'] is not raw_md['sites']
    assert clean_md['empty'] is EMPTY_DICT
    assert clean_md['pins'] == orig_pins
    assert clean_md['pins'] is not orig_pins
    assert clean_md['pins'][0] is pin_a
    assert clean_md['pins'][1] is pin_b


def test_clone_clean_fail_closed_on_unknown_gc_type() -> None:
    bad = _UnhandledGcObj(99)
    with pytest.raises(TypeError, match='_UnhandledGcObj'):
        clone_clean(bad)
    with pytest.raises(TypeError, match='_UnhandledGcObj'):
        clone_clean({'nested': [bad]})
    with pytest.raises(TypeError, match='_UnhandledGcObj'):
        clone_clean_metadata({'bad': (bad,)})


def test_adopt_clean_transfers_c_ownership() -> None:
    # 1. DepSet: C watcher ownership transfers; dropping scratch DepSet must not double-free or invalidate.
    g = {'x': 1}
    b: dict[str, ta.Any] = {}
    src_deps = DepSet()
    assert src_deps.watch_global(g, b, 'x', 1)
    assert src_deps.is_valid()
    orig_addr = src_deps.addr

    adopted_deps = clone_clean(src_deps)
    assert adopted_deps is not src_deps
    assert adopted_deps.addr == orig_addr
    assert src_deps.addr == 0
    assert adopted_deps.is_valid()

    del src_deps
    gc.collect()
    assert adopted_deps.is_valid()
    g['x'] = 2
    assert not adopted_deps.is_valid()

    # 2. GlobalCacheCells: C cell buffer transfers with identical raw address; tuple keys are cloned.
    k1 = (111_111, 222_222)
    k2 = (111_111, 333_333)
    src_cells = GlobalCacheCells((k1, k2), alloc=_rt.global_cells_alloc, release=_rt.global_cells_release)
    addr1 = src_cells.addr(k1)
    addr2 = src_cells.addr(k2)
    src_keys = list(src_cells._index.keys())  # noqa: SLF001

    adopted_cells = clone_clean(src_cells)
    assert adopted_cells is not src_cells
    assert adopted_cells.watchable
    assert not src_cells.watchable
    assert adopted_cells.addr(k1) == addr1
    assert adopted_cells.addr(k2) == addr2
    for orig_k, new_k in zip(src_keys, adopted_cells._index.keys()):  # noqa: SLF001
        assert new_k == orig_k
        assert new_k is not orig_k

    del src_cells
    gc.collect()
    assert adopted_cells.addr(k1) == addr1

    # 3. SitePlans: adopts nested GlobalCacheCells in keepalive and clones outer containers.
    k3 = (444_444, 555_555)
    sp_cells = GlobalCacheCells((k3,), alloc=_rt.global_cells_alloc, release=_rt.global_cells_release)
    sp_addr = sp_cells.addr(k3)
    sp_pin = _UnhandledGcObj(7)
    watch_pair = (id(g), id(b))
    src_plans = SitePlans(
        calls=NO_CALL_PLANS,
        watch_dicts=watch_pair,
        keepalive=[sp_cells, sp_pin],
    )
    adopted_plans = clone_clean(src_plans)
    assert adopted_plans is not src_plans
    assert adopted_plans.watch_dicts == watch_pair
    assert adopted_plans.watch_dicts is not watch_pair
    adopted_sp_cells = ta.cast(GlobalCacheCells, adopted_plans.keepalive[0])
    assert adopted_sp_cells is not sp_cells
    assert adopted_sp_cells.addr(k3) == sp_addr
    assert adopted_plans.keepalive[1] is sp_pin

    # 4. SiteWords: transfers backing non-GC `_rt.RawWords` with exact raw C buffer address preserved.
    sw = SiteWords()
    word_addr = sw.words(2, initial=0x1234)
    detached: ta.Any = clone_clean(sw)
    assert isinstance(detached, _rt.RawWords)
    assert detached.addr == word_addr
    assert detached.read_u64(0) == 0x1234
    assert detached.read_u64(1) == 0x1234

    # 5. SitePlans keepalive containing a class (`type`) that itself defines `.adopt_clean` (self-accel regression).
    type_plans = SitePlans(NO_CALL_PLANS, None, (SiteWords, DepSet, GlobalCacheCells))
    adopted_type_plans = clone_clean(type_plans)
    assert adopted_type_plans.keepalive == (SiteWords, DepSet, GlobalCacheCells)

    # 6. Hostile user objects & metaclasses in `pins` / `SitePlans.keepalive` must never have dunders invoked.
    class _HostileMeta(type):
        def __getattr__(cls, name: str) -> ta.Any:
            raise AssertionError(f'meta __getattr__({name!r})')

        def __getattribute__(cls, name: str) -> ta.Any:
            if name != '__class__':
                raise AssertionError(f'meta __getattribute__({name!r})')
            return type.__getattribute__(cls, name)

    class _HostileObj(metaclass=_HostileMeta):
        @property  # type: ignore[misc]
        def __class__(self) -> type:
            raise AssertionError('instance __class__')

        def __getattr__(self, name: str) -> ta.Any:
            raise AssertionError(f'instance __getattr__({name!r})')

        def __getattribute__(self, name: str) -> ta.Any:
            raise AssertionError(f'instance __getattribute__({name!r})')

    hostile = _HostileObj()
    md_t = clone_clean_metadata({'pins': (hostile, _HostileObj)})
    assert md_t['pins'] == (hostile, _HostileObj)
    md_l = clone_clean_metadata({'pins': [hostile, _HostileObj]})
    assert md_l['pins'] == [hostile, _HostileObj]
    hostile_plans = clone_clean(SitePlans(NO_CALL_PLANS, None, (hostile, _HostileObj)))
    assert hostile_plans.keepalive == (hostile, _HostileObj)


def test_clean_runner_lifecycle_and_reentrancy() -> None:
    runner = CleanRunner(name='paal-clean-test')
    assert runner.alive is False
    main_tid = threading.get_ident()

    clean_tid = runner.run(threading.get_ident)
    assert clean_tid != main_tid
    assert bool(runner.alive) is True

    # Re-entrant call from inside `paal-clean` runs inline without deadlocking.
    nested_tid = runner.run(lambda: runner.run(threading.get_ident))
    assert nested_tid == clean_tid

    # Exceptions propagate cleanly and leave the runner usable.
    def boom() -> int:
        raise RuntimeError('clean-boom')

    with pytest.raises(RuntimeError, match='clean-boom'):
        runner.run(boom)
    assert runner.run(lambda: 99) == 99

    assert runner.stop() is True
    assert bool(runner.alive) is False
    assert runner.stop() is False

    # Lazy restart after stop.
    restarted_tid = runner.run(threading.get_ident)
    assert restarted_tid != main_tid
    assert runner.stop() is True


def test_non_gc_raw_words_and_profile_store() -> None:
    have_gc = 1 << 14
    assert not (_rt.RawWords.__flags__ & have_gc)
    assert not (_rt.ProfileStore.__flags__ & have_gc)

    rw = _rt.RawWords(3)
    addr = rw.addr
    assert rw.nwords == 3
    assert rw.read_u64(0) == 0
    rw.write_u64(1, 0xDEAD_BEEF_CAFE_BABE)
    assert rw.read_u64(1) == 0xDEAD_BEEF_CAFE_BABE
    adopted = rw.adopt_clean()
    assert adopted is not rw
    assert adopted.addr == addr
    assert adopted.nwords == 3
    assert adopted.read_u64(1) == 0xDEAD_BEEF_CAFE_BABE
    assert rw.addr == 0

    st = _rt.ProfileStore()
    assert bool(st.has_entries) is False
    w_addr = st.words('receivers', 12, 6)
    assert w_addr != 0
    assert bool(st.has_entries) is True
    assert st.offsets('receivers') == [12]
    assert st.read('receivers', 12) == (0, 0, 0, 0, 0, 0)
    ct.c_uint64.from_address(w_addr).value = 42
    assert st.read('receivers', 12) == (42, 0, 0, 0, 0, 0)
    raw = st.read_bytes('receivers', 12)
    assert raw is not None and len(raw) == 48

    miss = _rt.ProfileStore()
    m_addr = miss.words('receivers', 12, 6)
    ct.c_uint64.from_address(m_addr).value = 99
    assert st.merge_miss(miss, 'receivers', 12) is True
    assert st.read('receivers', 12) == (42, 99, 0, 0, 0, 0)


def test_scratch_runner_lifecycle_deferred_and_retirement() -> None:
    runner = ScratchRunner(name='paal-scratch-test')
    assert runner.alive is False
    assert not is_scratch_thread()

    warmed: list[tuple[str, bool, int]] = []
    main_tid = threading.get_ident()

    def on_warm(tag: str) -> None:
        warmed.append((tag, is_scratch_thread(), threading.get_ident()))

    # Outside scratch thread, `defer_clean_warm` executes immediately.
    defer_clean_warm(on_warm, 'inline')
    assert warmed == [('inline', False, main_tid)]
    warmed.clear()

    seen_scratch: list[tuple[bool, int]] = []

    def work() -> dict[str, int]:
        seen_scratch.append((is_scratch_thread(), threading.get_ident()))
        defer_clean_warm(on_warm, 'deferred-a')
        defer_clean_warm(on_warm, 'deferred-b')
        return {'val': 123}

    committed_tids: list[tuple[bool, int]] = []

    def commit(res: dict[str, int]) -> dict[str, int]:
        committed_tids.append((is_scratch_thread(), threading.get_ident()))
        return clone_clean(res)

    out = runner.run(work, commit=commit)
    assert out == {'val': 123}
    assert bool(runner.alive) is True
    assert len(seen_scratch) == 1
    assert seen_scratch[0][0] is True
    assert seen_scratch[0][1] != main_tid
    assert warmed == [
        ('deferred-a', False, main_tid),
        ('deferred-b', False, main_tid),
    ]
    assert committed_tids == [(False, main_tid)]

    # Exception propagation keeps runner alive and usable.
    def boom() -> int:
        raise ValueError('scratch-boom')

    with pytest.raises(ValueError, match='scratch-boom'):
        runner.run(boom)
    assert bool(runner.alive) is True
    assert runner.run(lambda: 7) == 7

    # Returning `None` with no error or deferred callbacks skips the second drop wakeup (`_needs_drop` is False).
    assert runner.run(lambda: None) is None
    assert bool(runner._needs_drop) is False  # noqa: SLF001

    # Burst-scoped `ScopedStore` persists across consecutive `runner.run_with_store()` calls and clears/drops all
    # entries on `paal-scratch` when the runner retires.
    class _Token:
        pass

    class _BurstBucket:
        def __init__(self) -> None:
            self.hits = 0
            self.tok: _Token | None = None
            self.cleared = False

        def clear(self) -> None:
            self.tok = None
            self.cleared = True

    token_ref: list[weakref.ReferenceType[_Token]] = []
    bucket_ref: list[weakref.ReferenceType[_BurstBucket]] = []

    def _populate_store(store: ScopedStore) -> int:
        bucket = store[_BurstBucket]
        tok = _Token()
        token_ref.append(weakref.ref(tok))
        bucket_ref.append(weakref.ref(bucket))
        bucket.tok = tok
        bucket.hits += 1
        return id(bucket)

    def _check_store(store: ScopedStore) -> tuple[int, int]:
        bucket = store[_BurstBucket]
        bucket.hits += 1
        return bucket.hits, id(bucket)

    burst_id = runner.run_with_store(_populate_store)
    hits, burst_id2 = runner.run_with_store(_check_store)
    assert hits == 2  # burst store persisted across runs
    assert burst_id2 == burst_id
    assert token_ref[0]() is not None
    assert bucket_ref[0]() is not None

    # Retire clears and drops the burst store on `paal-scratch`, freeing its entries completely.
    assert runner.retire() is True
    gc.collect()
    assert token_ref[0]() is None
    assert bucket_ref[0]() is None

    # Respawn starts with a fresh empty burst store.
    assert runner.run_with_store(lambda store: len(store)) == 0
    assert runner.retire() is True
    assert runner.run(lambda: {'k': 1}, commit=clone_clean) == {'k': 1}
    assert bool(runner._needs_drop) is True  # noqa: SLF001

    # Explicit retirement stops the scratch thread; subsequent `run` lazily respawns a new one.
    first_tid = seen_scratch[0][1]
    assert runner.retire() is True
    assert bool(runner.alive) is False
    assert runner.retire() is False

    second_tid = runner.run(threading.get_ident)
    assert second_tid != main_tid
    assert bool(runner.alive) is True
    assert runner.retire() is True
    assert bool(runner.alive) is False
    assert first_tid != main_tid


_BUILD_INFO = _rt.get_build_info()
_SAN = bool(_BUILD_INFO['tsan'] or _BUILD_INFO['asan'] or _BUILD_INFO.get('ubsan'))


def test_import_paal_spawns_no_background_threads() -> None:
    code = (
        'import threading, paal, paal.clean, paal.runtime, '
        'paal.hir.runtime.engine, paal.hir.vault.engine; '
        'print(threading.active_count(), [t.name for t in threading.enumerate()])'
    )
    res = subprocess.run(  # noqa: S603
        [sys.executable, '-W', 'ignore', '-c', code],
        capture_output=True,
        text=True,
        timeout=180 if _SAN else 120,
        check=False,
    )
    assert res.returncode == 0, (res.returncode, res.stdout, res.stderr)
    assert res.stdout.strip().startswith('1 '), res.stdout


_LEAK_REGRESSION_DRIVER = r"""
import ctypes as ct, dataclasses, gc, json, re, sys, tempfile, threading, time, typing as ta
import paal
from paal import runtime as prt
from paal.runtime import workers as prt_workers
from paal.workers import threads as worker_threads


def ob_tid(o):
    return ct.c_uint64.from_address(id(o)).value


def current_py_tid():
    # `_Py_ThreadId()` differs from `threading.get_ident()` on Darwin arm64 (`tpidrro_el0` vs `pthread_self()`),
    # whereas `_Py_NewReference` stores `_Py_ThreadId()` directly into `PyObject.ob_tid` at offset 0 on every platform.
    return ob_tid(object())


def discover_segment_tid_layout():
    probe = (object(),)
    my_tid = current_py_tid()
    gc.collect()
    assert my_tid != 0 and ob_tid(probe) == my_tid, f'unexpected PyObject.ob_tid layout: {ob_tid(probe)} != {my_tid}'

    # Cross-check with a helper thread while it is live so we verify both `ob_tid` and `mi_segment_t.thread_id`.
    ready = threading.Event()
    done = threading.Event()
    other = [0, None]

    def _helper():
        other[0] = current_py_tid()
        other[1] = (object(),)
        ready.set()
        done.wait()

    ht = threading.Thread(target=_helper)
    ht.start()
    ready.wait()
    try:
        other_tid, other_probe = other[0], other[1]
        assert other_tid != 0 and other_tid != my_tid
        for shift in (25, 22):
            mask = ~((1 << shift) - 1)
            seg = id(probe) & mask
            other_seg = id(other_probe) & mask
            for off in range(0, 1024, 8):
                if (
                    ct.c_uint64.from_address(seg + off).value == my_tid
                    and ct.c_uint64.from_address(other_seg + off).value == other_tid
                ):
                    return shift, off
    finally:
        other[1] = None
        done.set()
        ht.join()
    raise RuntimeError('could not locate mi_segment_t.thread_id')


SEG_SHIFT, SEG_TID_OFF = discover_segment_tid_layout()
SEG_MASK = ~((1 << SEG_SHIFT) - 1)


def seg_tid(o):
    return ct.c_uint64.from_address((id(o) & SEG_MASK) + SEG_TID_OFF).value


scratch_tids = set()
fl_hits = []
orig_run = worker_threads.ScratchRunner.run


def check_freelist(tag):
    if not scratch_tids:
        return
    for kind, items in (
        ('1-tuple', [(i,) for i in range(16)]),
        ('2-tuple', [(i, i) for i in range(16)]),
        ('3-tuple', [(i, i, i) for i in range(16)]),
        ('dict', [{i: i} for i in range(16)]),
        ('list', [[i] for i in range(16)]),
    ):
        hits = [hex(id(x)) for x in items if seg_tid(x) in scratch_tids]
        if hits:
            fl_hits.append((tag, kind, len(hits)))


step = [0]


def wrapped_run(self, fn, commit=None):
    step[0] += 1
    n = step[0]
    check_freelist(f'step {n} BEFORE')
    tid_box = [0]

    def _wrapped_fn():
        tid_box[0] = current_py_tid()
        return fn()

    try:
        return orig_run(self, _wrapped_fn, commit=commit)
    finally:
        tid = tid_box[0]
        if tid:
            scratch_tids.add(tid)
        check_freelist(f'step {n} AFTER')


worker_threads.ScratchRunner.run = wrapped_run
# Keep scratch thread alive during the run so we can stamp `ob_tid = segment->thread_id` before retirement.
saved_retire = prt_workers._SCRATCH_IDLE_RETIRE
prt_workers._SCRATCH_IDLE_RETIRE = 100_000

mode = sys.argv[1]
tmpdir = None
if mode == 'vault':
    from paal.hir.vault.config import CacheConfig
    from paal.hir.vault.engine import register_engine
    tmpdir = tempfile.TemporaryDirectory()
    eng = register_engine(CacheConfig(cache_dir=tmpdir.name, single_pass=True), name='hir-cached-leak-test')
    paal.install(threshold=5, engine='hir-cached-leak-test')
elif mode == 'hookless-vault':
    from paal.hir.vault import VaultConfig
    tmpdir = tempfile.TemporaryDirectory()
    paal.install(
        threshold=5,
        hookless=True,
        compile_workers=2,
        vault=VaultConfig(cache_dir=tmpdir.name),
    )
    eng = prt._RUNTIME._engine
elif mode == 'self-accel-vault':
    tmpdir = tempfile.TemporaryDirectory()
    paal.install(
        threshold=5,
        compile_workers=2,
        self_accel=True,
        self_threshold=512,
        self_interleave=4,
        self_max_bytecode=1024,
        self_packages=('cpy', 'hir.vault'),
        vault=paal.VaultConfig(cache_dir=tmpdir.name, preload_self=True, preload_workers=2),
    )
    eng = prt._RUNTIME._engine
elif mode == 'hir-workers':
    eng = None
    paal.install(threshold=5, compile_workers=4)
else:
    eng = None
    paal.install(threshold=5)


class Point(ta.NamedTuple):
    x: int
    y: int


@dataclasses.dataclass
class Box:
    v: int

    def inc(self, n):
        s = self.v
        for i in range(n):
            s += i
        return s


class Slotted:
    __slots__ = ('a', 'b')

    def __init__(self, a, b):
        self.a = a
        self.b = b

    def dot(self, other):
        return self.a * other.a + self.b * other.b


class Dyn:
    def __init__(self, x):
        self.x = x

    def score(self, k):
        return self.x * k + 1


class A:
    def f(self, x):
        return x + 1


class B:
    def f(self, x):
        return x * 2


class C:
    def f(self, x):
        return x - 3


G = 10


def use_global(x):
    return x + G


def leaf(a, b):
    return a * 3 + b


def mid(a, b):
    return leaf(a, b) + leaf(b, a)


def caller(n):
    s = 0
    for i in range(n):
        s += mid(i, i + 1)
    return s


def make_adder(k):
    def add(x):
        return x + k
    return add


def gen_fn(n):
    for i in range(n):
        yield i * i


def nt_sum(pts):
    s = 0
    for p in pts:
        s += p.x + p.y
    return s


def dict_work(d, keys):
    s = 0
    for k in keys:
        s += d.get(k, 0)
    return s


def set_work(a, b):
    s = set(a)
    s.update(b)
    return len(s & b)


def list_comp_work(xs):
    return sum([x * x for x in xs if x % 2 == 0])


def poly(objs, x):
    s = 0
    for o in objs:
        s += o.f(x)
    return s


def big_math(x):
    return (x << 70) ^ (x << 3) ^ (~x)


def float_math(n):
    s = 0.0
    for i in range(1, n):
        s += (i * 1.5) / (i + 0.5)
    return s


def str_work(items):
    out = []
    for x in items:
        out.append(f'{x}:{x * 2}')
    return ','.join(out)


def re_work(pat, text):
    return len(pat.findall(text))


def json_work(obj):
    return len(json.dumps(obj))


def unsupported_try(x):
    try:
        return 100 // x
    except ZeroDivisionError:
        return -1


def isinst_work(vals):
    s = 0
    for x in vals:
        if isinstance(x, (int, float)):
            s += 1
        elif isinstance(x, (A, B)):
            s += 2
    return s


def run_workload():
    global G
    pts = [Point(i, i + 1) for i in range(20)]
    d = {f'k{i}': i for i in range(20)}
    keys = list(d.keys())
    b = Box(5)
    s1, s2 = Slotted(3, 4), Slotted(5, 6)
    dyns = [Dyn(i) for i in range(10)]
    objs = [A(), B()] * 5
    mixed = [1, 2.5, A(), B(), 'z', C()]
    adder = make_adder(7)
    pat = re.compile(r'\d+')
    sa, sb = list(range(15)), set(range(10, 25))

    for round_i in range(6):
        if round_i == 3:
            G = 25
            objs = [A(), B(), C()] * 4
        for _ in range(120):
            use_global(5)
            caller(8)
            sum(gen_fn(8))
            nt_sum(pts)
            dict_work(d, keys)
            set_work(sa, sb)
            list_comp_work(sa)
            b.inc(8)
            s1.dot(s2)
            sum(o.score(3) for o in dyns)
            poly(objs, 7)
            big_math(1234567)
            float_math(15)
            str_work(range(8))
            adder(10)
            re_work(pat, 'a1b22c333')
            json_work({'a': 1, 'b': [2, 3]})
            unsupported_try(2)
            unsupported_try(0)
            isinst_work(mixed)
        while not prt._RUNTIME.is_idle():
            time.sleep(0.01)


run_workload()

# Disable JIT hooks on the main thread during Phases 1-3 so the test harness's own inspection/polling loops
# (`ob_tid`, `gc` walks, `is_idle`, `ScratchRunner.alive`) never enqueue new compiles or respawn `paal-scratch`
# during idle retirement. Also run Phases 1-3 inside a function (using `LOAD_FAST` locals instead of module
# globals in `__main__.__dict__`): in CPython 3.15 (PEP 810), storing a `lazy_import` object yielded by
# `gc.get_referents()` into a module global and loading it via `LOAD_NAME` resolves lazy stdlib imports
# (`_colorize`, `dataclasses`, `re._parser`, `importlib`, ...), which previously triggered 130+ spurious compiles
# in Phase 1 and starved Phase 2's idle-retirement deadline on oversubscribed hosts.
paal._rt.set_thread_disabled(True)
try:
    while not prt._RUNTIME.is_idle():
        time.sleep(0.01)

    # Check `paal-clean` freelist too when running multi-worker.
    if prt._RUNTIME._clean_runner is not None:
        prt._RUNTIME._clean_runner.run(lambda: check_freelist('jit-clean'))


    def _verify_retirement_and_leaks():
        # Phase 1: stamp `ob_tid` while `paal-scratch` is still live (both tracked GC objects AND untracked GC-heap
        # objects like atomic `tuple`/`frozenset` reachable 1-hop or via `co_varnames` / `md['pins']`). Using `ob_tid`
        # in Phase 1 avoids dereferencing `(id(o) & SEG_MASK)` on statically allocated immortal objects in
        # `libpython`'s `.data`/`.bss`; Phase 3 then checks `type(o)` and `seg_tid(o) == 0` (exact
        # `mi_segment_t.thread_id`) on those confirmed mimalloc addresses, avoiding false positives when a live thread
        # reuses a freed segment address with merged `ob_tid == 0`.
        assert scratch_tids, 'no scratch thread tid captured'
        gc.collect()
        have_gc = 1 << 14
        suspects = {id(o): type(o) for o in gc.get_objects() if ob_tid(o) in scratch_tids}
        untracked_suspects = {}
        for parent in gc.get_objects():
            for o in gc.get_referents(parent):
                if (type(o).__flags__ & have_gc) and not gc.is_tracked(o) and ob_tid(o) in scratch_tids:
                    untracked_suspects[id(o)] = (type(o), type(o).__qualname__, repr(o)[:80])
        for co in prt._RUNTIME.compiled_codes():
            md = prt._RUNTIME.get_compiled_metadata(co) or {}
            for p in (md.get('pins') or ()):
                if (type(p).__flags__ & have_gc) and ob_tid(p) in scratch_tids:
                    untracked_suspects[id(p)] = (type(p), f'pin:{type(p).__qualname__}', repr(p)[:80])
        # Clear loop variables so they do not pin the final object from `gc.get_objects()` across retirement.
        parent = o = co = md = p = None

        # Phase 2: restore normal idle retirement and verify `paal-scratch` retires on its own when idle.
        prt_workers._SCRATCH_IDLE_RETIRE = saved_retire
        deadline = time.monotonic() + 15.0
        while time.monotonic() < deadline:
            if prt._RUNTIME.is_idle() and not any(r.alive or r._handle is not None for r in prt._RUNTIME._runners):
                break
            time.sleep(0.02)
        time.sleep(0.05)

        live_scratch_after_idle = [r._name for r in prt._RUNTIME._runners if r.alive]
        threading_scratch = [t.name for t in threading.enumerate() if t.name.startswith('jit-scratch')]

        # Phase 3: collect twice; any surviving object from `suspects` sits in an abandoned segment (`seg_tid == 0`).
        gc.collect()
        gc.collect()
        def _safe_repr(obj, limit):
            try:
                return repr(obj)[:limit]
            except Exception as exc:
                return f'<repr-error:{type(exc).__name__}>'

        leaks = []
        for o in gc.get_objects():
            oid = id(o)
            if oid in suspects and type(o) is suspects[oid] and seg_tid(o) == 0:
                refs = gc.get_referrers(o)
                leaks.append({
                    'type': f'{type(o).__module__}.{type(o).__qualname__}',
                    'repr': _safe_repr(o, 120),
                    'referrers': [(type(r).__name__, _safe_repr(r, 80)) for r in refs[:3]],
                })
        untracked_leaks = []
        seen_u = set()
        for parent in gc.get_objects():
            for o in gc.get_referents(parent):
                oid = id(o)
                if (
                    oid in untracked_suspects
                    and oid not in seen_u
                    and type(o) is untracked_suspects[oid][0]
                    and seg_tid(o) == 0
                ):
                    seen_u.add(oid)
                    untracked_leaks.append({'info': untracked_suspects[oid][1:], 'parent': type(parent).__name__})
        return leaks, untracked_leaks, live_scratch_after_idle, threading_scratch


    leaks, untracked_leaks, live_scratch_after_idle, threading_scratch = _verify_retirement_and_leaks()
finally:
    paal._rt.set_thread_disabled(False)

out = {
    'mode': mode,
    'compiles': prt._RUNTIME.compiles,
    'optimized': prt._RUNTIME.optimized_compiles,
    'steps': step[0],
    'saved': eng.stats.saved if eng is not None else 0,
    'fl_hits': fl_hits[:10],
    'leak_count': len(leaks),
    'leaks': leaks[:15],
    'untracked_leaks': untracked_leaks[:15],
    'live_scratch_after_idle': live_scratch_after_idle,
    'threading_scratch': threading_scratch,
}
paal.shutdown()
if tmpdir is not None:
    tmpdir.cleanup()
print(json.dumps(out))
"""


@pytest.mark.parametrize('mode', ['hir', 'hir-workers', 'vault', 'hookless-vault', 'self-accel-vault'])
def test_zero_scratch_segment_leaks_and_zero_freelist_contamination(mode: str) -> None:
    if not native_backend():
        pytest.skip('no native backend for this arch')
    base_timeout = 300 if mode == 'self-accel-vault' else 180
    res = subprocess.run(  # noqa: S603
        [sys.executable, '-W', 'ignore', '-c', _LEAK_REGRESSION_DRIVER, mode],
        capture_output=True,
        text=True,
        timeout=base_timeout * 3 if _SAN else base_timeout,
        check=False,
    )
    assert res.returncode == 0, (res.returncode, res.stdout[-500:], res.stderr[-2000:])
    out = json.loads(res.stdout.strip().splitlines()[-1])
    assert out['compiles'] >= 20, out
    assert out['optimized'] >= 10, out
    if mode in ('vault', 'hookless-vault', 'self-accel-vault'):
        assert out['saved'] >= 1, out
    assert out['fl_hits'] == [], f'cross-thread freelist contamination on paal-jit: {out["fl_hits"]}'
    assert out['leak_count'] == 0, f'GC-heap objects leaked in paal-scratch segments: {out["leaks"]}'
    assert out['untracked_leaks'] == [], (
        f'untracked GC-heap objects leaked in paal-scratch segments: {out["untracked_leaks"]}'
    )
    assert out['live_scratch_after_idle'] == [], f'paal-scratch did not retire when idle: {out}'
    assert out['threading_scratch'] == [], f'paal-scratch should not spawn threading.Thread: {out}'


def test_vault_schema_dataclasses_are_non_gc_and_pins_adopt_clean() -> None:
    from ..hir.vault.artifact import CachedArtifact
    from ..hir.vault.artifact import HelperSlot
    from ..hir.vault.artifact import PatchSlot
    from ..hir.vault.keys import VariantSpec
    from ..hir.vault.refs import ModuleRef
    from ..hir.vault.refs import ObjRef
    from ..hir.vault.validation import RuntimeSetupCheck
    from ..hir.vault.validation import ValidationRecord

    have_gc = 1 << 14
    for cls in (
        VariantSpec,
        PatchSlot,
        HelperSlot,
        CachedArtifact,
        ObjRef,
        ModuleRef,
        ValidationRecord,
        RuntimeSetupCheck,
    ):
        assert not (cls.__flags__ & have_gc), f'{cls.__name__} must be no_gc=True'

    # `pins` containing a `CleanAdoptable` (`GlobalCacheCells`) must be adopted cleanly.
    k = (777_111, 888_222)
    cells = GlobalCacheCells((k,), alloc=_rt.global_cells_alloc, release=_rt.global_cells_release)
    orig_addr = cells.addr(k)
    pin_obj = _UnhandledGcObj(3)
    md = clone_clean_metadata({'pins': [cells, pin_obj]})
    adopted_cells = ta.cast(GlobalCacheCells, md['pins'][0])
    assert adopted_cells is not cells
    assert adopted_cells.addr(k) == orig_addr
    assert not cells.watchable
    assert md['pins'][1] is pin_obj
    del cells
    gc.collect()
    assert adopted_cells.addr(k) == orig_addr


_PRELOAD_CLEAN_DRIVER = r"""
import ctypes as ct
import gc
import importlib
import json
import os
import sys
import threading
import time
import paal
import paal.runtime as prt
from paal import _rt
from paal.hir.lowering.deps import DepSet
from paal.hir.lowering.sitewords import SiteWords
from paal.hir.vault.preloading import preload_modules

cache_dir, mod_dir, phase = sys.argv[1], sys.argv[2], sys.argv[3]
sys.path.insert(0, mod_dir)
mod = importlib.import_module('_paal_preload_clean_mod')

if phase == 'warm':
    paal.install(engine='hir', vault=paal.VaultConfig(cache_dir=cache_dir, use_bundled=False))
    for _ in range(5):
        for _ in range(200):
            mod.f1(10)
            mod.f2(10)
            mod.f3([1, 2, 3, 4])
            mod.f4(3, 5)
        while not prt._RUNTIME.is_idle():
            time.sleep(0.01)
    eng = prt._RUNTIME._serving()
    saved = eng.stats.saved
    paal.shutdown()
    print(json.dumps({'phase': 'warm', 'saved': saved}))
else:
    SEG_MASK = ~((1 << 25) - 1)
    def seg_tid(obj):
        return ct.c_uint64.from_address((id(obj) & SEG_MASK) + 16).value

    paal.install(
        engine='hir',
        compile_workers=2,
        vault=paal.VaultConfig(
            cache_dir=cache_dir,
            use_bundled=False,
            preload_workers=4,
            read_only=True,
        ),
    )
    eng = prt._RUNTIME._serving()
    res = preload_modules(eng, ('_paal_preload_clean_mod',), runtime=prt._RUNTIME, workers=4)
    _rt.set_thread_disabled(True)
    try:
        gc.collect()
        gc.collect()
        site_words = [o for o in gc.get_objects() if isinstance(o, SiteWords)]
        bad_deps = [
            type(o._keep).__name__
            for o in gc.get_objects()
            if isinstance(o, DepSet) and type(o._keep) is not tuple
        ]
        abandoned = []
        for co in prt._RUNTIME.compiled_codes():
            md = prt._RUNTIME.get_compiled_metadata(co)
            if md is not None and seg_tid(md) == 0:
                abandoned.append(co.co_qualname)
        print(json.dumps({
            'phase': 'load',
            'loaded': res['loaded'],
            'site_words': len(site_words),
            'bad_deps': bad_deps,
            'abandoned_md': abandoned,
        }))
    finally:
        _rt.set_thread_disabled(False)
        paal.shutdown()
"""

_PRELOAD_CLEAN_MOD_SRC = """
K = 7


class Box:
    def __init__(self, x):
        self.x = x


def f1(n):
    s = 0
    for i in range(n):
        s += i + K
    return s


def f2(n):
    b = Box(n)
    return b.x * 3 + f1(n)


def f3(xs):
    return sum(x + K for x in xs)


def f4(a, b):
    return (a + b) * K
"""


def test_preload_workers_zero_sitewords_and_zero_pinned_segments() -> None:
    if not native_backend():
        pytest.skip('no native backend for this arch')
    import os  # noqa: PLC0415
    import tempfile  # noqa: PLC0415

    with tempfile.TemporaryDirectory() as td:
        cache_dir = os.path.join(td, 'vault')
        mod_dir = os.path.join(td, 'mods')
        os.makedirs(mod_dir, exist_ok=True)
        with open(os.path.join(mod_dir, '_paal_preload_clean_mod.py'), 'w', encoding='utf-8') as f:
            f.write(_PRELOAD_CLEAN_MOD_SRC)
        timeout = 240 if _SAN else 180
        r1 = subprocess.run(  # noqa: S603
            [sys.executable, '-W', 'ignore', '-c', _PRELOAD_CLEAN_DRIVER, cache_dir, mod_dir, 'warm'],
            capture_output=True,
            text=True,
            timeout=timeout,
            check=False,
        )
        assert r1.returncode == 0, (r1.returncode, r1.stdout[-500:], r1.stderr[-1500:])
        r2 = subprocess.run(  # noqa: S603
            [sys.executable, '-W', 'ignore', '-c', _PRELOAD_CLEAN_DRIVER, cache_dir, mod_dir, 'load'],
            capture_output=True,
            text=True,
            timeout=timeout,
            check=False,
        )
        assert r2.returncode == 0, (r2.returncode, r2.stdout[-500:], r2.stderr[-1500:])
        out = json.loads(r2.stdout.strip().splitlines()[-1])
        assert out['loaded'] >= 4, out
        assert out['site_words'] == 0, out
        assert out['bad_deps'] == [], out
        assert out['abandoned_md'] == [], out


def test_warm_vault_warms_preserve_wrappers() -> None:
    if not native_backend():
        pytest.skip('no native backend for this arch')
    script = (
        'import sys\n'
        'from paal.hir.vault.warmup import warm_vault, warm_vault_loader\n'
        'from paal.targets import get_native_target\n'
        'warm_vault_loader()\n'
        'assert "paal.llpy.preserve" not in sys.modules\n'
        'warm_vault()\n'
        'import paal.symbols as syms\n'
        'import paal.llpy.preserve as pr\n'
        'arch = get_native_target().arch\n'
        'assert syms._RESOLVE_PRESERVE is pr.resolve_preserve_wrapper\n'
        'if arch == "amd64":\n'
        '    assert pr._AMD64_REGS is not None\n'
        '    assert pr._ARM64_REGS is None\n'
        'elif arch == "arm64":\n'
        '    assert pr._ARM64_REGS is not None\n'
        '    assert pr._AMD64_REGS is None\n'
    )
    r = subprocess.run(  # noqa: S603
        [sys.executable, '-W', 'ignore', '-c', script],
        capture_output=True,
        text=True,
        check=False,
    )
    assert r.returncode == 0, (r.returncode, r.stdout, r.stderr)


def test_runtime_shutdown_and_stop_signal_do_not_deadlock_under_oom() -> None:
    """
    Regression (docs/143): `test.test_bytes` injects global OOM via `_testcapi.set_nomemory` while the background
    `paal-jit` worker polls idle (`stop.wait(...)`) and retires `paal-scratch`. `_StopSignal` and `ScratchRunner.retire`
    must be allocation-free so OOM never kills the worker while holding a lock or deadlocks `paal.shutdown()`.
    """

    if not native_backend():
        pytest.skip('no native backend for this arch')

    script = (
        'import sys, time\n'
        'try:\n'
        '    import _testcapi\n'
        'except ImportError:\n'
        '    sys.exit(0)\n'
        'import paal\n'
        'from paal.runtime import _StopSignal\n'
        'from paal.testing import keep_allocation_hook_in\n'
        'keep_allocation_hook_in()\n'
        '# 1. Direct _StopSignal OOM test: wait/set must succeed with zero allocations.\n'
        'sig = _StopSignal()\n'
        '_testcapi.set_nomemory(0)\n'
        'try:\n'
        '    assert not sig.wait(0.001)\n'
        '    sig.set()\n'
        '    assert sig.is_set()\n'
        '    assert sig.wait(0.001)\n'
        'finally:\n'
        '    _testcapi.remove_mem_hooks()\n'
        '# 2. Live JIT session under repeated OOM bursts while worker polls idle and retires scratch.\n'
        'keep_allocation_hook_in()\n'
        'paal.install(engine="hir", threshold=1, direct_entries=True)\n'
        'try:\n'
        '    def f(x):\n'
        '        return x * 3 + 1\n'
        '    for i in range(20):\n'
        '        assert f(i) == i * 3 + 1\n'
        '    for _ in range(150):\n'
        '        _testcapi.set_nomemory(0, 1)\n'
        '        try:\n'
        '            bytearray(16)\n'
        '        except MemoryError:\n'
        '            pass\n'
        '        finally:\n'
        '            _testcapi.set_nomemory(10**9)\n'
        '        time.sleep(0.002)\n'
        'finally:\n'
        '    _testcapi.set_nomemory(10**9)\n'
        '    paal.shutdown()\n'
    )
    r = subprocess.run(  # noqa: S603
        [sys.executable, '-W', 'ignore', '-c', script],
        capture_output=True,
        text=True,
        timeout=180,
        check=False,
    )
    assert r.returncode == 0, (r.returncode, r.stdout, r.stderr)
