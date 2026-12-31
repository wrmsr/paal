"""
End-to-end AddressSanitizer (ASan) regression and memory-safety stress tests.

Runs cleanly on both regular and ASan-instrumented builds, exercising:
- `get_build_info()['asan']` & `CodeMemory` RW->RX fallback under ASan;
- HIR Tier-1 profiling (`ProfileStore`/`RawWords`), Tier-2, frameless & `[UB]` entries, deep splicing, lazy callee
  frames, `VirtualRecord`, virtual iterators/tuples/slices, `DictLookupTuple2`, `CallLruCache`, `BisectInt`, `PolyEq`,
  `DepSet` watchers, and deopt storms;
- `no_gc` structs + weakrefs, `inline=True` dataclass fields, and `dc.Soa[T]` + `ArrayCache`;
- Containers, strings, `bytearray`, `array.array` (incl. concurrent 4-thread stress);
- Generators, `yield from`, sync `await`, `hookless=True`, `rote`, and deep recursive JIT stack frame unpoisoning.
"""
import array
import asyncio
import bisect
import ctypes as ct
import functools
import gc
import glob
import os
import shlex
import shutil
import subprocess
import sys
import sysconfig
import tempfile
import threading
import time
import typing as ta
import weakref

import pytest

from .. import _rt
from .. import get_compiled_metadata
from ..testing import jit_session
from ..testing import native_backend
from ..utils import dataclasses as dc


##


_BUILD_INFO = _rt.get_build_info()
_ASAN = bool(_BUILD_INFO['asan'])
_UBSAN = bool(_BUILD_INFO['ubsan'])
_SAN = _ASAN or _UBSAN
_G_BIAS = 3


@dc.dataclass(frozen=True, slots=True)
@dc.class_options(no_gc=True, unboxed='auto')
class _InlineLeaf:
    x: int = 0
    y: int = 0


@dc.dataclass(slots=True)
@dc.class_options(no_gc=True, unboxed='auto', soa=True)
class _SoaRow:
    tag: int = 0
    weight: float = 0.0
    leaf: _InlineLeaf = dc.field(default_factory=_InlineLeaf) | dc.field_options(inline=True)
    opt_leaf: _InlineLeaf | None = dc.field(default=None) | dc.field_options(inline=True)
    note: object = None


@dc.dataclass(slots=True, weakref_slot=True)
@dc.class_options(no_gc=True)
class _WeakStructRec:
    val: int = 0
    payload: object = None


def _wait_ready(fn: ta.Any, timeout: float | None = None) -> dict[str, ta.Any] | None:
    if timeout is None:
        timeout = 180.0 if _SAN else 90.0
    co = fn.__code__
    _rt.set_thread_disabled(True)
    try:
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            st = _rt.get_code_state(co)
            if st is not None and st['state'] == 'READY':
                return st
            time.sleep(0.02)
        return _rt.get_code_state(co)
    finally:
        _rt.set_thread_disabled(False)


def _drive_tier2(
        fn: ta.Any,
        step: ta.Callable[[int], ta.Any],
        timeout: float | None = None,
) -> ta.Mapping[str, ta.Any] | None:
    if timeout is None:
        timeout = 240.0 if _SAN else 90.0
    deadline = time.monotonic() + timeout
    idx = 0
    while time.monotonic() < deadline:
        _rt.set_thread_disabled(True)
        try:
            md = get_compiled_metadata(fn)
        finally:
            _rt.set_thread_disabled(False)
        if md is not None and md.get('kind') in ('hir', 'rote'):
            return md
        for _ in range(40):
            step(idx)
            idx += 1
        time.sleep(0.02)
    return get_compiled_metadata(fn)


def _warm_stubs() -> None:
    ns: dict[str, ta.Any] = {}
    exec(compile('def _dummy(x):\n    return x + 1\n', '<asan-warm>', 'exec'), ns)  # noqa: S102
    dummy = ns['_dummy']
    for _ in range(15):
        dummy(1)
    _wait_ready(dummy)


def _run_threads(n_threads: int, fn: ta.Callable[[int], None]) -> None:
    errors: list[BaseException] = []

    def wrap(tid: int) -> None:
        try:
            fn(tid)
        except BaseException as e:  # noqa: BLE001
            errors.append(e)

    threads = [threading.Thread(target=wrap, args=(i,)) for i in range(n_threads)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert not errors, errors[:3]


@pytest.fixture(autouse=True)
def _native() -> None:
    if not native_backend():
        pytest.skip('no native backend for this arch')


def test_asan_build_info_and_code_memory() -> None:
    info = _rt.get_build_info()
    assert isinstance(info['asan'], bool)
    assert isinstance(info['ubsan'], bool)
    if info['asan']:
        assert _rt.get_asan_addrs() is not None
        mem = _rt.CodeMemory(64)
        assert mem.addr > 0
        stats = _rt.code_arena_stats()
        assert stats['forced'] is False
        del mem
    else:
        assert _rt.get_asan_addrs() is None

    rt_path = _rt.__file__
    assert rt_path is not None
    with open(rt_path, 'rb') as f:
        rt_bytes = f.read()
    if info['ubsan']:
        assert hasattr(ct.CDLL(None), '__ubsan_handle_add_overflow')
        assert b'__ubsan_handle_' in rt_bytes
    else:
        assert b'__ubsan_handle_' not in rt_bytes

    # Regression: zero-length buffer with a NULL data pointer must not pass nullptr to memcpy/memcmp (UBSan nonnull).
    empty_mem = _rt.CodeMemory(64)
    empty_mem.write(0, (ct.c_ubyte * 0).from_address(0))
    del empty_mem


def test_asan_hir_tiers_splicing_frameless_and_deopts() -> None:
    @functools.cache
    def cached_sq(x: int) -> int:
        return x * x + 1

    def leaf_add(a: int, b: int) -> int:
        return a + b + _G_BIAS

    def compute(
            xs: list[int],
            t: tuple[int, ...],
            d2: dict[tuple[str, int], int],
            fd: frozendict[str, int],
            k: str,
            n: int,
    ) -> int:
        tot = 0
        for i in range(n):
            tot += leaf_add(xs[i % len(xs)], i)
        for v in t[1:4]:
            tot += v
        t_spliced = (*t[:2], n, *t[2:])
        tot += len(t_spliced)
        tot += d2.get((k, n & 3), 0)
        tot += fd.get(k, 0)
        tot += cached_sq(n & 15)
        tot += bisect.bisect_left(xs, n)
        return tot

    xs = [1, 4, 9, 16, 25, 36]
    tup = (10, 20, 30, 40, 50)
    d2 = {(f'k{i}', i): i * 100 for i in range(4)}
    fd = frozendict({f'k{i}': i * 7 for i in range(4)})

    with jit_session(threshold=10, engine='hir', direct_entries=True):
        _warm_stubs()
        for i in range(15):
            compute(xs, tup, d2, fd, f'k{i & 3}', i + 1)
        assert _wait_ready(compute) is not None
        md = _drive_tier2(compute, lambda i: compute(xs, tup, d2, fd, f'k{i & 3}', (i % 8) + 1))
        assert md is not None and md.get('kind') == 'hir', md

        expected = compute(xs, tup, d2, fd, 'k2', 6)
        # Trigger global watch invalidation + polymorphic deopt storm cleanly.
        global _G_BIAS
        old_bias = _G_BIAS
        try:
            _G_BIAS = 11
            assert compute(xs, tup, d2, fd, 'k2', 6) == expected + 6 * (11 - old_bias)
        finally:
            _G_BIAS = old_bias
        assert compute(xs, tup, d2, fd, 'k2', 6) == expected


def test_asan_structs_inline_and_soa() -> None:
    gc.collect()

    def build_and_sum(n: int, payload: object) -> int:
        rows: list[_SoaRow] = []
        weaks: list[weakref.ref[_WeakStructRec]] = []
        for i in range(n):
            opt = _InlineLeaf(i, i + 1) if (i & 1) == 0 else None
            rows.append(_SoaRow(i, float(i) * 0.5, _InlineLeaf(i, i * 2), opt, payload))
            w = _WeakStructRec(i, payload)
            weaks.append(weakref.ref(w))
            del w
        assert all(wr() is None for wr in weaks)
        tot = 0
        for r in rows:
            tot += r.tag + r.leaf.x + r.leaf.y
            if r.opt_leaf is not None:
                tot += r.opt_leaf.x
        rows.clear()
        return tot

    def soa_scan(soa: dc.Soa[_SoaRow], cb: ta.Callable[[int], int]) -> int:
        tot = 0
        for i in range(len(soa)):
            v = soa[i]
            val = v.tag + v.leaf.x
            if (i & 7) == 3:
                val = cb(val)
            v.tag = val
            tot += v.tag
        return tot

    def bump(x: int) -> int:
        return x + 1

    payload = ['asan-struct-payload']
    soa = dc.Soa(_SoaRow)
    for i in range(64):
        soa.append(_SoaRow(i, float(i), _InlineLeaf(i, i + 1), _InlineLeaf(1, 2) if (i & 1) else None, payload))

    with jit_session(threshold=10, engine='hir', direct_entries=True):
        _warm_stubs()
        for _ in range(15):
            build_and_sum(16, payload)
            soa_scan(soa, bump)
        _drive_tier2(build_and_sum, lambda _: build_and_sum(16, payload))
        _drive_tier2(soa_scan, lambda _: soa_scan(soa, bump))

        assert build_and_sum(128, payload) > 0
        assert soa_scan(soa, bump) > 0

        # Cross-thread struct escape + deallocation under ASan.
        escaped: list[_SoaRow] = []

        def producer(_tid: int) -> None:
            for i in range(64):
                r = _SoaRow(i, 1.0, _InlineLeaf(i, 2), None, payload)
                if i % 8 == 0:
                    escaped.append(r)

        _run_threads(3, producer)
        assert sum(r.tag for r in escaped) >= 0
        escaped.clear()

    soa.clear()
    gc.collect()


def test_asan_containers_arrays_and_multithreaded_ops() -> None:
    def array_and_bytes(arr: array.array, ba: bytearray, s: str, n: int) -> int:
        tot = 0
        for i in range(n):
            v = arr[i]
            arr[i] = v + 1
            tot += v + ba[i % len(ba)] + ord(s[i % len(s)])
        return tot

    def container_mix(d: dict[str, int], st: set[int], lst: list[int], idx: int) -> int:
        k = f'k{idx}'
        v = d.get(k, 0)
        d[k] = v + 1
        st.add(idx)
        in_s = idx in st
        st.discard(idx + 100)
        lst.append(idx)
        popped = lst.pop()
        return v + int(in_s) + popped + len(d)

    iters = 40 if _ASAN else 120
    with jit_session(threshold=10, engine='hir', direct_entries=True):
        _warm_stubs()
        for i in range(15):
            array_and_bytes(array.array('i', range(16)), bytearray(range(16)), 'abcdef0123456789', 16)
            container_mix({'k0': 1}, {1, 2}, [1, 2, 3], i & 7)
        _drive_tier2(
            array_and_bytes,
            lambda _: array_and_bytes(array.array('i', range(16)), bytearray(range(16)), 'abcdef0123456789', 16),
        )
        _drive_tier2(container_mix, lambda i: container_mix({'k0': 1}, {1, 2}, [1, 2, 3], i & 7))

        def worker(tid: int) -> None:
            arr = array.array('i', range(32))
            ba = bytearray(range(32))
            d = {f'k{j}': j for j in range(16)}
            st = set(range(16))
            lst = [1, 2, 3, 4]
            for i in range(iters):
                assert array_and_bytes(arr, ba, 'hello_asan_world!', 32) > 0
                assert container_mix(d, st, lst, (i + tid) & 15) >= 0
                if i % 10 == 0:
                    tmp = [1, 2, 3, 4]
                    tmp.clear()

        _run_threads(4, worker)


def test_asan_generators_coroutines_hookless_and_rote() -> None:
    def inner_gen(n: int) -> ta.Iterator[int]:
        for i in range(n):
            yield i * 3

    def outer_gen(n: int) -> ta.Iterator[int]:
        yield from inner_gen(n)

    async def leaf_coro(x: int) -> int:
        return x + 5

    async def chain_coro(n: int) -> int:
        tot = 0
        for i in range(n):
            tot += await leaf_coro(i)
        return tot

    def run_all(n: int) -> int:
        return sum(outer_gen(n))

    for kwargs in (
            {'threshold': 10, 'engine': 'hir'},
            {'threshold': 10, 'engine': 'hir', 'hookless': True},
            {'threshold': 10, 'engine': 'rote'},
    ):
        with jit_session(**kwargs):
            for _ in range(30):
                assert run_all(12) == sum(i * 3 for i in range(12))
            if not kwargs.get('hookless'):
                async def _drive_async() -> int:
                    acc = 0
                    for _ in range(30):
                        acc += await chain_coro(10)
                    return acc

                assert asyncio.run(_drive_async()) == 30 * sum(i + 5 for i in range(10))


def test_asan_recursive_stack_unpoisoning() -> None:
    """Verify JIT redzoned `Alloc` stack frames unpoison cleanly on both normal return and exception unwind."""

    def rec_sum(n: int, arr: array.array, explode: bool) -> int:
        if n <= 0:
            if explode:
                raise ValueError('unwind')
            return arr[0]
        # Touch loop + array + local slots to ensure the function allocates MIR `Alloc` slots on stack.
        s = 0
        for i in range(len(arr)):
            s += arr[i]
        return s + rec_sum(n - 1, arr, explode)

    arr = array.array('i', [1, 2, 3, 4])
    with jit_session(threshold=10, engine='hir', direct_entries=True):
        _warm_stubs()
        for _ in range(15):
            assert rec_sum(5, arr, False) == 51
        _drive_tier2(rec_sum, lambda _: rec_sum(5, arr, False))

        # Deep recursion followed by exception unwind, then stack reuse by fresh calls.
        depth = 80 if _ASAN else 150
        assert rec_sum(depth, arr, False) == depth * 10 + 1
        with pytest.raises(ValueError, match='unwind'):
            rec_sum(depth, arr, True)
        for _ in range(20):
            assert rec_sum(20, arr, False) == 201


_VAULT_ROUNDTRIP_SRC = """
import sys, time
import paal
from paal.hir.vault.config import CacheConfig
from paal.hir.vault.engine import register_engine
from paal.testing import wait_jit_idle

cache_dir, phase = sys.argv[1], sys.argv[2]

def _tri_sum(n):
    s = 0
    for i in range(n):
        s += i * 3 + 1
    return s

def _dict_probe(d, keys):
    tot = 0
    for k in keys:
        tot += d.get(k, 0)
    return tot

cfg = CacheConfig(cache_dir=cache_dir, single_pass=True)
eng = register_engine(cfg, name='hir-asan-vault-test')
paal.install(threshold=5, engine='hir-asan-vault-test', direct_entries=True)
try:
    d = {'a': 10, 'b': 20, 'c': 30}
    keys = ('a', 'b', 'c', 'missing')
    if phase == 'train':
        deadline = time.monotonic() + 180.0
        while time.monotonic() < deadline:
            for _ in range(40):
                assert _tri_sum(12) == 210
                assert _dict_probe(d, keys) == 60
            wait_jit_idle()
            md1 = paal.get_compiled_metadata(_tri_sum)
            md2 = paal.get_compiled_metadata(_dict_probe)
            if md1 and md1.get('kind') == 'hir' and md2 and md2.get('kind') == 'hir':
                break
        assert eng.stats.saved >= 2, (eng.stats.snapshot(), eng._cache_errors)
        assert not eng._cache_errors, eng._cache_errors
        print('TRAIN_OK')
    else:
        assert eng.try_load_code(_tri_sum.__code__, (_tri_sum.__globals__, __builtins__.__dict__))
        assert eng.try_load_code(_dict_probe.__code__, (_dict_probe.__globals__, __builtins__.__dict__))
        assert _tri_sum(12) == 210
        assert _dict_probe(d, keys) == 60
        assert eng.stats.hits >= 2, eng.stats.snapshot()
        print('RELOAD_OK')
finally:
    paal.shutdown()
"""


def test_asan_vault_relocatable_roundtrip() -> None:
    """Verify vault relocatable save + cross-process ASLR reload with ASan `$__pt` instrumentation and map audit."""

    pkg_root = os.path.dirname(os.path.dirname(os.path.abspath(_rt.__file__)))
    env = dict(os.environ)
    env['PYTHONPATH'] = pkg_root
    if _ASAN:
        env.setdefault('ASAN_OPTIONS', 'detect_leaks=0')
    if _UBSAN:
        env.setdefault('UBSAN_OPTIONS', 'print_stacktrace=1:halt_on_error=1')

    with tempfile.TemporaryDirectory() as td:
        for phase, marker in (('train', 'TRAIN_OK'), ('reload', 'RELOAD_OK')):
            res = subprocess.run(  # noqa: S603
                [sys.executable, '-W', 'ignore', '-c', _VAULT_ROUNDTRIP_SRC, td, phase],
                cwd=pkg_root,
                env=env,
                capture_output=True,
                text=True,
                timeout=240,
                check=False,
            )
            assert res.returncode == 0, (phase, res.returncode, res.stdout[-500:], res.stderr[-1500:])
            assert marker in res.stdout, (phase, res.stdout[-500:], res.stderr[-1500:])


_UBSAN_PROBE_C = r"""
#include <limits.h>
int paal_ubsan_trigger_add_overflow(int x) {
    return x + 1;
}
"""


def test_ubsan_runtime_proof_of_life() -> None:
    """
    Verify UBSan actively catches C/C++ UB in a loaded extension under this interpreter and that `paal._rt`'s
    `_Py_NO_SANITIZE_FUNCTION` indirect JIT call path (`call_u64_func`) runs cleanly under Clang `-fsanitize=function`.
    """

    if not _UBSAN:
        pytest.skip('requires UBSan build')

    # Verify `_rt.call_u64_func` executes raw machine code without tripping Clang `-fsanitize=function`.
    stub = (
        b'\x48\xc7\xc0\x2a\x00\x00\x00\xc3'
        if _BUILD_INFO['machine'] == 'amd64' else
        b'\x40\x05\x80\xd2\xc0\x03\x5f\xd6'
    )
    mem = _rt.CodeMemory(len(stub))
    mem.write(0, stub)
    mem.make_executable()
    assert _rt.call_u64_func(mem.addr) == 42

    cc_raw = sysconfig.get_config_var('CC') or 'cc'
    cc_cmd = shlex.split(cc_raw)
    if shutil.which(cc_cmd[0]) is None:
        pytest.skip(f'C compiler not available: {cc_cmd[0]}')

    with tempfile.TemporaryDirectory(prefix='paal-ubsan-pol-') as td:
        src = os.path.join(td, 'probe.c')
        so = os.path.join(td, 'probe.so')
        with open(src, 'w', encoding='utf-8') as f:
            f.write(_UBSAN_PROBE_C)
        compile_flags = [*cc_cmd, '-O1', '-g', '-fPIC', '-shared', '-fsanitize=undefined']
        if _ASAN:
            compile_flags.append('-fsanitize=address')
        compile_flags.extend([src, '-o', so])
        comp = subprocess.run(compile_flags, capture_output=True, text=True, timeout=60, check=False)  # noqa: S603
        assert comp.returncode == 0, (comp.returncode, comp.stdout, comp.stderr)

        driver = (
            'import ctypes as ct, sys\n'
            'lib = ct.CDLL(sys.argv[1])\n'
            'lib.paal_ubsan_trigger_add_overflow.argtypes = [ct.c_int]\n'
            'lib.paal_ubsan_trigger_add_overflow.restype = ct.c_int\n'
            'print("VAL", lib.paal_ubsan_trigger_add_overflow(0x7fffffff))\n'
        )
        for halt in (1, 0):
            log_prefix = os.path.join(td, f'ubsan_h{halt}')
            env = dict(os.environ)
            if _ASAN:
                env['ASAN_OPTIONS'] = f'detect_leaks=0:symbolize=0:log_path={log_prefix}'
            env['UBSAN_OPTIONS'] = f'print_stacktrace=1:symbolize=0:halt_on_error={halt}:log_path={log_prefix}'
            res = subprocess.run(  # noqa: S603
                [sys.executable, '-W', 'ignore', '-c', driver, so],
                env=env,
                capture_output=True,
                text=True,
                timeout=60,
                check=False,
            )
            logs: list[str] = [res.stderr]
            for lp in sorted(glob.glob(log_prefix + '*')):
                with open(lp, encoding='utf-8', errors='replace') as f:
                    logs.append(f.read())
            combined = '\n'.join(logs)
            assert 'runtime error: signed integer overflow' in combined, (halt, res.returncode, combined)
            if halt:
                assert res.returncode != 0, (res.returncode, combined)
            else:
                assert res.returncode == 0, (res.returncode, combined)
