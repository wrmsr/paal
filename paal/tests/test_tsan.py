"""
Multithreaded ThreadSanitizer (TSan) regression and concurrency stress tests.

Runs cleanly on both regular and TSan-instrumented builds, exercising concurrent Tier-1 profiling, Tier-2 tier-up,
deopt storms, shared dict/list/set/bytearray/lru_cache operations, inline/slot/managed attributes, global/type/func
watchers, generators, hookless vectorcall, rote, isinstance/ABC caches, and atomic code-bytes reading.
"""
import array
import bisect
import collections.abc
import dataclasses
import functools
import gc
import threading
import time
import typing as ta

import pytest

from .. import _rt
from .. import get_compiled_metadata
from ..bytecode.codeattrs import code_bytes
from ..testing import jit_session
from ..testing import native_backend


##


_TSAN = bool(_rt.get_build_info()['tsan'])
_G_VAL = 10


class _Base:
    pass


class _Sub1(_Base):
    pass


class _Sub2(_Base):
    pass


class _Leaf:
    pass


class _Pt(ta.NamedTuple):
    x: int
    y: int


@dataclasses.dataclass
class _Rec:
    a: int
    b: int


def _wait_ready(fn: ta.Any, timeout: float | None = None) -> dict[str, ta.Any] | None:
    if timeout is None:
        timeout = 180.0 if _TSAN else 90.0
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
        timeout = 240.0 if _TSAN else 90.0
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
    exec(compile('def _dummy(x):\n    return x + 1\n', '<tsan-warm>', 'exec'), ns)  # noqa: S102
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


def test_get_code_bytes_matches_co_code() -> None:
    def plain(x: int) -> int:
        return (x + 1) * 2

    def gen(n: int) -> ta.Iterator[int]:
        for i in range(n):
            yield i + 1

    def outer(k: int) -> ta.Callable[[int], int]:
        def inner(x: int) -> int:
            return x + k

        return inner

    codes = [plain.__code__, gen.__code__, outer.__code__, outer(3).__code__, (lambda v: v * v).__code__]
    expected = [c.co_code for c in codes]
    for co, exp in zip(codes, expected, strict=True):
        assert _rt.get_code_bytes(co) == exp
        assert code_bytes(co) == exp

    # Exercise concurrent execution + specialization alongside _rt.get_code_bytes (avoids _PyCode_GetCode race).
    stop = threading.Event()
    inner_fn = outer(5)

    def runner(_tid: int) -> None:
        while not stop.is_set():
            plain(7)
            list(gen(4))
            inner_fn(9)

    def reader(_tid: int) -> None:
        for _ in range(150):
            for co, exp in zip(codes, expected, strict=True):
                assert _rt.get_code_bytes(co) == exp

    t_run = threading.Thread(target=runner, args=(0,))
    t_run.start()
    try:
        _run_threads(3, reader)
    finally:
        stop.set()
        t_run.join()


def test_tsan_concurrent_get_bytecode_copies() -> None:
    """
    Regression test for `py_get_bytecode_copies` synchronizing with CPython's `create_tlbc_lock_held` (which writes
    `tlbc->entries[idx] = bc` non-atomically under `Py_BEGIN_CRITICAL_SECTION(co)` when new threads first execute a
    code object).
    """

    rounds = 12 if _TSAN else 24
    for r in range(rounds):
        ns: dict[str, ta.Any] = {}
        exec(compile(f'def f(x):\n    return (x + {r}) * 2 + 1\n', '<tsan-tlbc>', 'exec'), ns)  # noqa: S102
        fn = ns['f']
        co = fn.__code__
        stop = threading.Event()
        errors: list[BaseException] = []

        def reader() -> None:
            try:
                while not stop.is_set():
                    copies = _rt.get_bytecode_copies(co)
                    assert len(copies) >= 1
            except BaseException as e:  # noqa: BLE001
                errors.append(e)

        t_read = threading.Thread(target=reader)
        t_read.start()
        try:
            def caller(tid: int) -> None:
                for i in range(40):
                    assert fn(i + tid) == (i + tid + r) * 2 + 1

            _run_threads(4, caller)
        finally:
            stop.set()
            t_read.join()
        assert not errors, errors[:3]
        # Once worker threads have quiesced, `include_caches=True` is also safe to inspect raw TLBC copies.
        assert len(_rt.get_bytecode_copies(co, True)) >= 1


def test_tsan_concurrent_tierup_and_profiling() -> None:
    def poly_add(a: ta.Any, b: ta.Any) -> ta.Any:
        return a + b

    class A:
        def f(self, x: int) -> int:
            return x + 1

    class B:
        def f(self, x: int) -> int:
            return x + 2

    def call_method(obj: ta.Any, x: int) -> int:
        return obj.f(x)

    def branch_loop(n: int, flag: int) -> int:
        s = 0
        for i in range(n):
            if flag:
                s += i
            else:
                s += i * 2
        return s

    iters = 250 if _TSAN else 600
    objs: list[ta.Any] = [A(), B()]

    with jit_session(threshold=10):
        _warm_stubs()
        for i in range(15):
            poly_add(i, 1)
            call_method(objs[0], i)
            branch_loop(10, 1)
        assert _wait_ready(poly_add) is not None
        assert _wait_ready(call_method) is not None
        assert _wait_ready(branch_loop) is not None

        def worker(tid: int) -> None:
            for i in range(iters):
                if (i + tid) % 3 == 0:
                    assert poly_add(i, 1) == i + 1
                elif (i + tid) % 3 == 1:
                    assert poly_add(float(i), 1.5) == float(i) + 1.5
                else:
                    assert poly_add('a', 'b') == 'ab'
                o = objs[(i + tid) & 1]
                assert call_method(o, i) == i + (1 if isinstance(o, A) else 2)
                assert branch_loop(20, (i + tid) & 1) in (190, 380)

        _run_threads(4, worker)


def test_tsan_concurrent_dicts_and_lists() -> None:
    shared_d: dict[str, int] = {f'k{i}': i for i in range(32)}
    shared_t2: dict[tuple[int, int], int] = {(i, i + 1): i * 10 for i in range(32)}
    frozen_d = frozendict({f'k{i}': i for i in range(16)})
    shared_l = list(range(64))
    sorted_l = list(range(0, 128, 2))
    small_l = [1, 2, 3]

    def dict_ops(
            d: dict[str, int],
            t2: dict[tuple[int, int], int],
            fd: frozendict[str, int],
            k: str,
            a: int,
            b: int,
            do_mut: bool,
    ) -> int:
        v = d.get(k, -1)
        present = k in d
        tv = t2.get((a, b), -1)
        fv = fd.get(k, -1)
        s = 0
        for dk, dv in d.items():
            s += len(dk) + dv
        if do_mut:
            d[k] = v + 1
            t2[(a, b)] = tv + 1
        return (v if present else 0) + tv + fv + s

    def list_read_ops(lst: list[int], slst: list[int], sml: list[int], idx: int, needle: int) -> int:
        x = lst[idx]
        c = needle in lst
        bi = bisect.bisect_left(slst, needle)
        a0, a1, a2 = sml
        sl = lst[2:10]
        sl2 = lst[2:14:2]
        s = 0
        for v in lst:
            s += v
        t = tuple(sml)
        return x + int(c) + bi + a0 + a1 + a2 + len(sl) + len(sl2) + s + len(t)

    def list_mut_ops(lst: list[int], idx: int, val: int) -> int:
        lst[idx] = val
        lst.append(val)
        lst.pop()
        lst[:4] = lst[:4][::-1]
        return len(lst)

    iters = 150 if _TSAN else 300
    with jit_session(threshold=10, engine='hir'):
        _warm_stubs()
        for i in range(15):
            dict_ops(shared_d, shared_t2, frozen_d, f'k{i}', i, i + 1, False)
            list_read_ops(shared_l, sorted_l, small_l, i, i * 2)
            list_mut_ops(shared_l, i, i)
        assert _wait_ready(dict_ops) is not None
        assert _wait_ready(list_read_ops) is not None
        assert _wait_ready(list_mut_ops) is not None
        _drive_tier2(
            dict_ops,
            lambda i: dict_ops(shared_d, shared_t2, frozen_d, f'k{i % 32}', i % 32, (i % 32) + 1, False),
        )
        _drive_tier2(list_read_ops, lambda i: list_read_ops(shared_l, sorted_l, small_l, i % 32, (i % 64) * 2))
        _drive_tier2(list_mut_ops, lambda i: list_mut_ops(shared_l, i % 32, i))

        def worker(tid: int) -> None:
            for i in range(iters):
                idx = (i + tid) % 32
                dict_ops(shared_d, shared_t2, frozen_d, f'k{idx}', idx, idx + 1, tid == 0 and i % 5 == 0)
                if tid == 0:
                    list_mut_ops(shared_l, idx, i)
                else:
                    list_read_ops(shared_l, sorted_l, small_l, idx, (i % 64) * 2)

        _run_threads(4, worker)


def test_tsan_concurrent_containers_and_lru() -> None:
    shared_s1 = set(range(32))
    shared_s2 = set(range(16, 48))
    shared_ba = bytearray(range(64))

    @functools.cache
    def cached_fn(x: int) -> int:
        return x * x + 1

    def container_ops(s1: set[int], s2: set[int], ba: bytearray, i: int, do_mut: bool) -> int:
        c = i in s1
        u = len(s1 | s2)
        inter = len(s1 & s2)
        disj = s1.isdisjoint(s2)
        bv = ba[i % 64]
        cv = cached_fn(i % 20)
        if do_mut:
            s1.add(100 + (i % 8))
            s1.discard(100 + ((i + 4) % 8))
            ba[i % 64] = (i * 3) & 255
        return int(c) + u + inter + int(disj) + bv + cv

    iters = 150 if _TSAN else 300
    with jit_session(threshold=10, engine='hir'):
        _warm_stubs()
        for i in range(20):
            cached_fn(i)
        for i in range(15):
            container_ops(shared_s1, shared_s2, shared_ba, i, False)
        assert _wait_ready(container_ops) is not None
        _drive_tier2(container_ops, lambda i: container_ops(shared_s1, shared_s2, shared_ba, i, False))

        def worker(tid: int) -> None:
            for i in range(iters):
                container_ops(shared_s1, shared_s2, shared_ba, i + tid, tid == 0)

        _run_threads(4, worker)


def test_tsan_concurrent_attrs_globals_and_watches() -> None:
    class InlineObj:
        C = 5

        def __init__(self, a: int, b: int) -> None:
            self.a = a
            self.b = b

    class SlotObj:
        __slots__ = ('a', 'b')

        def __init__(self, a: int, b: int) -> None:
            self.a = a
            self.b = b

    class ManagedObj:
        def __init__(self, a: int, b: int) -> None:
            self.a = a
            self.b = b

    io = InlineObj(1, 2)
    so = SlotObj(3, 4)
    mo = ManagedObj(5, 6)
    _ = mo.__dict__  # materialize managed dict

    def helper(x: int) -> int:
        return x + 1

    def attr_global_ops(i_obj: InlineObj, s_obj: SlotObj, m_obj: ManagedObj, do_mut: bool, v: int) -> int:
        r = i_obj.a + i_obj.b + i_obj.C + s_obj.a + s_obj.b + m_obj.a + m_obj.b + _G_VAL + helper(v)
        if do_mut:
            i_obj.a = v
            s_obj.a = v
            m_obj.a = v
        return r

    iters = 150 if _TSAN else 300
    with jit_session(threshold=10, engine='hir'):
        _warm_stubs()
        for i in range(15):
            attr_global_ops(io, so, mo, True, i)
        assert _wait_ready(attr_global_ops) is not None
        _drive_tier2(attr_global_ops, lambda i: attr_global_ops(io, so, mo, False, i))

        def worker(tid: int) -> None:
            global _G_VAL
            for i in range(iters):
                if tid == 0 and i % 40 == 0:
                    _G_VAL = 10 + (i % 5)
                    InlineObj.C = 5 + (i % 3)
                attr_global_ops(io, so, mo, tid == 0, i)

        _run_threads(4, worker)


def test_tsan_concurrent_generators_hookless_and_rote() -> None:
    def gen(n: int) -> ta.Iterator[int]:
        for i in range(n):
            yield i * 2

    def sum_gen(n: int) -> int:
        s = 0
        for x in gen(n):
            s += x
        return s

    iters = 80 if _TSAN else 200
    for kwargs in (
            {'threshold': 10},
            {'threshold': 10, 'engine': 'hir', 'hookless': True},
            {'threshold': 10, 'engine': 'rote'},
    ):
        with jit_session(**kwargs):
            for _ in range(15):
                assert sum_gen(20) == 380

            def worker(_tid: int) -> None:
                for _ in range(iters):
                    assert sum_gen(20) == 380

            _run_threads(4, worker)


def test_tsan_concurrent_rote_type_version_guards() -> None:
    """
    Regression test for relaxed atomic `tp_version_tag` loads in rote's `_CHECK_ATTR_CLASS` and
    `_GUARD_TYPE_VERSION_LOCKED` uops when another thread concurrently mutates a class attribute
    (`set_version_unlocked` uses `_Py_atomic_store_uint_relaxed`).
    """

    class Box:
        shared_def = 42

        def __init__(self, a: int) -> None:
            self.a = a
            self.b = 0

    def read_class_and_store_inst(b: Box, val: int) -> int:
        b.b = val
        return Box.shared_def + b.a + b.b

    iters = 150 if _TSAN else 400
    with jit_session(threshold=10, engine='rote'):
        _warm_stubs()
        warm_box = Box(1)
        for i in range(25):
            assert read_class_and_store_inst(warm_box, i) == 42 + 1 + i
        _drive_tier2(read_class_and_store_inst, lambda i: read_class_and_store_inst(warm_box, i))

        def worker(tid: int) -> None:
            box = Box(tid)
            for i in range(iters):
                if tid == 0 and (i & 3) == 0:
                    Box.shared_def = 42 + (i & 7)
                res = read_class_and_store_inst(box, i)
                assert res >= tid + i + 42

        _run_threads(4, worker)


def test_tsan_concurrent_isinstance_and_records() -> None:
    def check_ops(obj: ta.Any, i: int) -> int:
        r = 0
        if isinstance(obj, _Base):
            r += 1
        if isinstance(obj, _Leaf):
            r += 2
        if isinstance(obj, (_Sub1, _Leaf)):
            r += 4
        if isinstance(obj, collections.abc.Sequence):
            r += 8
        p = _Pt(i, i + 1)
        rc = _Rec(i, i + 2)
        return r + p.x + p.y + rc.a + rc.b

    items: list[ta.Any] = [_Sub1(), _Sub2(), _Leaf(), [1, 2], (3, 4), 'hi', 42]
    iters = 150 if _TSAN else 300
    with jit_session(threshold=10, engine='hir'):
        _warm_stubs()
        for i in range(15):
            check_ops(items[i % len(items)], i)
        assert _wait_ready(check_ops) is not None
        md = _drive_tier2(check_ops, lambda i: check_ops(items[i % len(items)], i))
        assert md is not None and md.get('kind') == 'hir', md

        def worker(tid: int) -> None:
            for i in range(iters):
                check_ops(items[(i + tid) % len(items)], i)

        _run_threads(4, worker)


def test_tsan_concurrent_array_locks_and_inline_ops() -> None:
    def or_pair(dst: array.array, src: array.array, n: int) -> int:
        acc = 0
        for i in range(n):
            v = dst[i] | src[i]
            dst[i] = v
            acc += v
        return acc

    def find_in_pair(a: array.array, b: array.array, n: int, target: int) -> int:
        for i in range(n):
            if a[i] == target:
                return b[i]
        return -1

    def single_rw(a: array.array, idx: int, val: int) -> int:
        old = a[idx]
        a[idx] = val
        return old

    def oob_in_locked_loop(a: array.array, n: int) -> int:
        s = 0
        for i in range(n):
            s += a[i]
        return s

    a_shared = array.array('I', range(1, 33))
    b_shared = array.array('I', range(100, 132))
    iters = 100 if _TSAN else 400
    with jit_session(threshold=10, engine='hir', direct_entries=True):
        _warm_stubs()
        for _ in range(15):
            or_pair(array.array('I', [1, 2, 3, 4]), array.array('I', [4, 5, 6, 7]), 4)
            find_in_pair(a_shared, b_shared, 32, 17)
            single_rw(array.array('I', [1, 2, 3, 4]), 2, 9)
            oob_in_locked_loop(a_shared, 16)
        _drive_tier2(or_pair, lambda _: or_pair(array.array('I', [1, 2, 3, 4]), array.array('I', [4, 5, 6, 7]), 4))
        _drive_tier2(find_in_pair, lambda i: find_in_pair(a_shared, b_shared, 32, (i % 32) + 1))
        _drive_tier2(single_rw, lambda i: single_rw(array.array('I', [1, 2, 3, 4]), i % 4, i))
        _drive_tier2(oob_in_locked_loop, lambda _: oob_in_locked_loop(a_shared, 16))

        # Aliased arrays (`dst is src`) and OOB exception exit inside locked loops must never deadlock or leak locks.
        alias_arr = array.array('I', [1, 2, 4, 8])
        assert or_pair(alias_arr, alias_arr, 4) == 15
        with pytest.raises(IndexError):
            oob_in_locked_loop(alias_arr, 10)
        assert oob_in_locked_loop(alias_arr, 4) == 15
        assert find_in_pair(alias_arr, alias_arr, 4, 4) == 4

        # Note: CPython 3.15t `Modules/arraymodule.c` has no internal locking on `array_item`/`array_buffer_getbuf`,
        # so under TSan we test multi-threaded execution with `ob_ref_local >= 2` per-thread mutable arrays +
        # shared read-only arrays (exercising every inline `ob_mutex` `casb` lock/unlock & aliasing path).
        long_a = array.array('I', range(2048))
        long_b = array.array('I', range(2048))
        _pin_long = (long_a, long_b)

        def worker(tid: int) -> None:
            local_dst = array.array('I', range(1, 33))
            local_rw = array.array('I', range(1, 33))
            # Extra container refs keep `ob_ref_local >= 2` so `_emit_array_uncontended` takes the `casb` lock path.
            _pin = (local_dst, local_rw)
            for i in range(iters):
                or_pair(local_dst, a_shared, 16)
                or_pair(local_dst, local_dst, 16)
                assert find_in_pair(a_shared, b_shared, 32, ((i + tid) % 32) + 1) >= 100
                if i % 8 == 0:
                    # Exercise BackEdge periodic check (`ll_check_periodic_no_python` -> `hand_over`) while locked.
                    assert find_in_pair(long_a, long_b, 2048, 2047) == 2047
                if tid == 0 and i % 16 == 0:
                    gc.collect(0)
                single_rw(local_rw, (i + tid) % 16, i & 0xFFFF)
                try:
                    oob_in_locked_loop(a_shared, 40 if (i % 10 == 0) else 16)
                except IndexError:
                    pass
            assert len(_pin) == 2

        _run_threads(4, worker)
        assert len(_pin_long) == 2


def test_tsan_concurrent_frameless_list_clear_and_sparse_bitset() -> None:
    """Layer 6 TSan stress: concurrent frameless `list.clear()` (`ll_list_clear_nofin`) + `SparseBitIntSet` ops."""

    from ..utils.collections.ints.bitset import SparseBitIntSet  # noqa: PLC0415

    def clear_only(lst: list[object]) -> int:
        n = len(lst)
        lst.clear()
        return n

    def refill(lst: list[object], a: object, b: object, n: int) -> int:
        i = 0
        while i < n:
            lst.append(a if (i & 1) == 0 else b)
            i += 1
        return len(lst)

    def sparse_step(dst: SparseBitIntSet, src: SparseBitIntSet, sub: SparseBitIntSet, x: int) -> int:
        dst.add(x)
        dst.union_update_changed(src)
        dst.ior_sub_changed(src, sub)
        dst.discard(x)
        return len(dst)

    shared_lst: list[object] = [1, 2, 3, 4]
    shared_src = SparseBitIntSet([1, 40, 130, 300, 700])
    shared_sub = SparseBitIntSet([40, 300])
    ext_a, ext_b = object(), object()
    iters = 80 if _TSAN else 250

    with jit_session(threshold=10, engine='hir', direct_entries=True):
        _warm_stubs()
        for i in range(15):
            tmp_l: list[object] = [1, 2]
            clear_only(tmp_l)
            refill(tmp_l, ext_a, ext_b, 4)
            sparse_step(SparseBitIntSet([2, 131]), shared_src, shared_sub, 200 + i)
        _drive_tier2(clear_only, lambda _: clear_only([1, 2, ext_a]))
        _drive_tier2(
            sparse_step,
            lambda i: sparse_step(SparseBitIntSet([2, 131, 500]), shared_src, shared_sub, 200 + (i % 50)),
        )
        assert _rt.state_frameless_status(_rt.code_state_addr(clear_only.__code__)) == 1

        def worker(tid: int) -> None:
            local_lst: list[object] = [1, 2, 3]
            local_s = SparseBitIntSet([1, 130, 500])
            _pin = (local_lst,)
            for i in range(iters):
                # Local unique/multi-ref `ll_list_clear_nofin` fast path:
                clear_only(local_lst)
                assert refill(local_lst, ext_a, ext_b, (i % 6) + 1) == (i % 6) + 1
                # Shared cross-thread list exercises `GC_BITS_SHARED` / `ob_tid != tid` bailout -> `PyList_Clear`:
                if tid == 0:
                    clear_only(shared_lst)
                    refill(shared_lst, i, i + 1, 4)
                else:
                    _ = len(shared_lst)
                # Thread-local `SparseBitIntSet` reading shared read-only `shared_src`/`shared_sub`:
                assert sparse_step(local_s, shared_src, shared_sub, 100 + ((i + tid) % 200)) >= 1
            assert len(_pin) == 1

        _run_threads(4, worker)


def test_tsan_concurrent_array_cache() -> None:
    """
    TSan stress for clobber-aware `ArrayCache`: exercises `ll_array_cache_load_batch`, `ll_array_cache_clear`,
    `ll_array_cache_slow_*` (negative index + OOB `IndexError`), cold-call array resize, and nested outer
    `ArrayCache` + inner `ArrayBuf` under 4 concurrent threads.
    """

    class Holder:
        __slots__ = ('a',)

        def __init__(self, a: array.array) -> None:
            self.a = a

        def get(self, idx: int) -> int:
            return self.a[idx]

        def set(self, idx: int, val: int) -> None:
            self.a[idx] = val

    def cold_bump(v: int) -> int:
        return v + 1

    def cold_bump2(v: int) -> int:
        return v + 2

    def cached_holder_and_direct(h: Holder, b: array.array, n: int, cb: ta.Callable[[int], int], trig: int) -> int:
        tot = 0
        for i in range(n):
            v = h.get(i) + b[i]
            if (i & 7) == trig:
                v = cb(v)
            h.set(i, v)
            tot += h.get(i)
        return tot

    def cached_nested(a: array.array, b: array.array, n: int, cb: ta.Callable[[int], int], trig: int) -> int:
        tot = 0
        for i in range(n):
            if (i & 3) == trig:
                tot += cb(a[i])
            s = 0
            for j in range(len(b)):
                s += b[j]
            tot += a[i] + s
        return tot

    def cached_neg_and_oob(a: array.array, idxs: list[int], cb: ta.Callable[[int], int], trig: int) -> int:
        tot = 0
        for k in range(len(idxs)):
            if (k & 3) == trig:
                tot += cb(k)
            idx = idxs[k]
            tot += a[idx]
        return tot

    shared_ro = array.array('i', range(1, 33))
    iters = 80 if _TSAN else 250
    with jit_session(threshold=10, engine='hir', direct_entries=True):
        _warm_stubs()
        for k_w in range(15):
            cb_w = cold_bump if (k_w & 1) == 0 else cold_bump2
            cached_holder_and_direct(Holder(array.array('i', range(16))), shared_ro, 16, cb_w, 7)
            cached_nested(array.array('i', range(8)), shared_ro, 8, cb_w, 3)
            cached_neg_and_oob(shared_ro, [0, 1, 2, 3, 4, 5, 6, 7], cb_w, 3)
        _drive_tier2(
            cached_holder_and_direct,
            lambda i: cached_holder_and_direct(
                Holder(array.array('i', range(16))), shared_ro, 16, cold_bump if (i & 1) == 0 else cold_bump2, 7,
            ),
        )
        _drive_tier2(
            cached_nested,
            lambda i: cached_nested(
                array.array('i', range(8)), shared_ro, 8, cold_bump if (i & 1) == 0 else cold_bump2, 3,
            ),
        )
        _drive_tier2(
            cached_neg_and_oob,
            lambda i: cached_neg_and_oob(
                shared_ro, [0, 1, 2, 3, 4, 5, 6, 7], cold_bump if (i & 1) == 0 else cold_bump2, 3,
            ),
        )

        def worker(tid: int) -> None:
            local_a = array.array('i', range(16))
            local_h = Holder(local_a)
            local_b = array.array('i', range(8))
            _pin = (local_a, local_h, local_b)
            for i in range(iters):
                # Reset local_a and exercise hot + cold-call + mid-loop resize under MT `ArrayCache`:
                if i % 15 == 0:
                    grow_a = array.array('i', range(12))
                    grow_h = Holder(grow_a)

                    def _grow_cb(v: int, _arr: array.array = grow_a) -> int:
                        _arr.extend([7] * 32)
                        return v + 2

                    assert cached_holder_and_direct(grow_h, shared_ro, 12, _grow_cb, 4) > 0
                else:
                    for k in range(16):
                        local_a[k] = k
                    res = cached_holder_and_direct(local_h, shared_ro, 16, cold_bump, 5 if (i & 1) else -1)
                    assert res == sum(k + (k + 1) for k in range(16)) + (2 if (i & 1) else 0)

                # Outer `ArrayCache` + inner `ArrayBuf` (both disjoint and aliased):
                assert cached_nested(local_b, shared_ro, 8, cold_bump, 3 if (i % 4 == 0) else -1) > 0
                assert cached_nested(local_b, local_b, 8, cold_bump, 2 if (i % 6 == 0) else -1) > 0

                # Negative index slow path & OOB IndexError cleanup (`ll_array_cache_slow_get` + unlock):
                assert cached_neg_and_oob(shared_ro, [0, -1, 2, -2], cold_bump, 1) == 1 + 32 + 3 + 31 + 2
                if i % 8 == 0:
                    try:
                        cached_neg_and_oob(shared_ro, [0, 99, 1], cold_bump, -1)
                        raise AssertionError('expected IndexError')
                    except IndexError:
                        pass
            assert len(_pin) == 3

        _run_threads(4, worker)


class _TsanL1BRecDict:
    def __init__(self, x: float, y: float, z: float) -> None:
        self.x = x
        self.y = y
        self.z = z


class _TsanL1BRecSlot:
    __slots__ = ('x', 'y', 'z')

    def __init__(self, x: float, y: float, z: float) -> None:
        self.x = x
        self.y = y
        self.z = z


def test_tsan_wave3_poly_attrs_and_sets() -> None:
    """
    TSan stress for Wave 3 M4 (polymorphic class/overflowed-dict attrs) and M5 (`set`/`frozenset` comparisons,
    binops, and fused `len(a & b)` in both operand orders) under concurrent mutation and GC.
    """

    class _SlotA:
        __slots__ = ('v',)
        TAG = 10

        def __init__(self, v: int) -> None:
            self.v = v

    class _SlotB:
        __slots__ = ('v',)
        TAG = 20

        def __init__(self, v: int) -> None:
            self.v = v

    class _DictA:
        TAG = 30

        def __init__(self, v: int) -> None:
            self.v = v

    class _DictB:
        TAG = 40

        def __init__(self, v: int) -> None:
            self.v = v

    def read_poly_tags(objs: list) -> int:
        s = 0
        for o in objs:
            s += o.TAG
        return s

    def set_ops_and_cmps(fs: frozenset, mut_s: set, other_fs: frozenset) -> int:
        u = fs | other_fs
        inter = fs & other_fs
        diff = fs - other_fs
        sym = fs ^ other_fs
        acc = len(u) + len(inter) + len(diff) + len(sym) + len(fs & mut_s) + len(mut_s & fs)
        if fs <= u:
            acc += 1
        if inter < u:
            acc += 2
        if u >= other_fs:
            acc += 4
        if fs == other_fs:
            acc += 8
        if fs != mut_s:
            acc += 16
        if mut_s.issubset(u):
            acc += 32
        if u.issuperset(mut_s):
            acc += 64
        return acc

    a_slot = _SlotA(1)
    b_slot = _SlotB(2)
    a_dict = _DictA(3)
    b_dict = _DictB(4)
    a_shadow = _DictA(5)
    a_shadow.TAG = 300
    b_over = _DictB(6)
    for k in range(36):
        setattr(b_over, f'ov_{k}', k)
    b_over_shadow = _DictB(7)
    for k in range(36):
        setattr(b_over_shadow, f'ov_{k}', k)
    b_over_shadow.TAG = 400
    poly_objs = [a_slot, b_slot, a_dict, b_dict, a_shadow, b_over, b_over_shadow]

    fs1 = frozenset(range(16))
    fs2 = frozenset(range(8, 24))
    shared_set = set(range(4, 14))
    iters = 80 if _TSAN else 200

    with jit_session(threshold=6, engine='hir', direct_entries=True):
        _warm_stubs()
        _drive_tier2(read_poly_tags, lambda _i: read_poly_tags(poly_objs))
        _drive_tier2(set_ops_and_cmps, lambda _i: set_ops_and_cmps(fs1, shared_set, fs2))

        def worker(tid: int) -> None:
            for i in range(iters):
                if tid == 0:
                    _DictA.TAG = 30 + (i & 3)
                    _SlotB.TAG = 20 + (i & 3)
                    if (i & 7) == 0:
                        b_over_shadow.TAG = 400 + (i & 7)
                    elif (i & 7) == 4:
                        try:
                            del b_over_shadow.TAG
                        except AttributeError:
                            pass
                    shared_set.add(i & 31)
                    shared_set.discard((i + 5) & 31)
                    if (i % 25) == 0:
                        gc.collect()
                else:
                    assert read_poly_tags(poly_objs) >= 0
                    assert set_ops_and_cmps(fs1, shared_set, fs2) >= 0

        _run_threads(4, worker)


def test_tsan_wave3_genexpr_and_unboxed_multi_ret() -> None:
    """
    TSan stress for Wave 3 M6 (genexpr fusion) and L1-Part B (unboxed float + multi-return tuple/record ABI & PEA)
    under concurrent list mutation, `__init__` monkey-patching, recompilation, and GC.
    """

    def fused_genexpr_work(xs: list[int], start: int, stop: int, step: int) -> int:
        t = tuple(x + 1 for x in xs if x >= 0)
        s = set(x & 7 for x in xs)  # noqa: C401
        r = range(start, stop, step)
        mn = min(i * 2 for i in r)
        mx = max(i * 2 for i in r)
        return len(t) + len(s) + mn + mx

    def ub_float_callee(a: float, b: float, n: int) -> float:
        acc = a * 1.0
        for i in range(n):
            acc = acc + b * 0.25 + float(i & 1) * 0.0
        return acc

    def ub_tuple_callee(a: int, b: float, tag: object, n: int) -> tuple:
        si = a
        sf = b
        for i in range(n):
            si += (i & 3)
            sf += 0.5
        return (si, sf, si > 5, tag)

    def ub_rec_dict_callee(x: float, y: float, z: float, n: int) -> _TsanL1BRecDict:
        ax, ay, az = x + 0.0, y + 0.0, z + 0.0
        for i in range(n):
            ax = ax + 0.5
            ay = ay - 0.25
            az = az + float(i & 1) * 0.125
        return _TsanL1BRecDict(ax, ay, az)

    def ub_rec_slot_callee(x: float, y: float, z: float, n: int) -> _TsanL1BRecSlot:
        ax, ay, az = x + 0.0, y + 0.0, z + 0.0
        for i in range(n):
            ax = ax + 0.5
            ay = ay - 0.25
            az = az + float(i & 1) * 0.125
        return _TsanL1BRecSlot(ax, ay, az)

    def l1b_caller(x: float, y: float, z: float, tag: object, n: int, esc: bool) -> float:
        fv = ub_float_callee(x, y, n)
        a, b, c, d = ub_tuple_callee(n, fv, tag, n)
        rd = ub_rec_dict_callee(fv, y, z, n)
        rs = ub_rec_slot_callee(fv, y, z, n)
        if esc:
            return rd.x + rd.y + rd.z + (1.0 if (rd is not None and c and d is not None) else 0.0)
        return float(a) + b + rd.x + rd.y + rd.z + rs.x + rs.y + rs.z

    shared_list = list(range(16))
    iters = 60 if _TSAN else 200
    orig_init = _TsanL1BRecDict.__init__

    def _alt_init(self: _TsanL1BRecDict, x: float, y: float, z: float) -> None:
        self.x = x + 1.0
        self.y = y + 1.0
        self.z = z + 1.0

    with jit_session(threshold=6, engine='hir', direct_entries=True):
        _warm_stubs()
        _drive_tier2(fused_genexpr_work, lambda _i: fused_genexpr_work(shared_list, 0, 12, 2))
        _drive_tier2(ub_float_callee, lambda _i: ub_float_callee(1.5, 2.0, 4))
        _drive_tier2(ub_tuple_callee, lambda _i: ub_tuple_callee(4, 1.5, 'ok', 4))
        _drive_tier2(ub_rec_dict_callee, lambda _i: ub_rec_dict_callee(1.0, 2.0, 3.0, 4))
        _drive_tier2(ub_rec_slot_callee, lambda _i: ub_rec_slot_callee(1.0, 2.0, 3.0, 4))
        _drive_tier2(l1b_caller, lambda _i: l1b_caller(1.0, 2.0, 3.0, 'ok', 4, False))

        try:
            def worker(tid: int) -> None:
                for i in range(iters):
                    if tid == 0:
                        if len(shared_list) < 24:
                            shared_list.append(i & 15)
                        elif len(shared_list) > 8:
                            shared_list.pop()
                        if (i % 17) == 0:
                            _TsanL1BRecDict.__init__ = _alt_init  # type: ignore[method-assign]
                        elif (i % 17) == 8:
                            _TsanL1BRecDict.__init__ = orig_init  # type: ignore[method-assign]
                        if (i % 25) == 0:
                            gc.collect()
                    else:
                        assert fused_genexpr_work(shared_list, 0, 12, 2) >= 0
                        v = l1b_caller(1.0 + (i & 3), 2.0, 3.0, ('t', i), 4, (i & 7) == 0)
                        assert isinstance(v, float) and v > -1e9

            _run_threads(4, worker)
        finally:
            _TsanL1BRecDict.__init__ = orig_init  # type: ignore[method-assign]


def test_tsan_rote_concurrent_monitoring_instrumentation() -> None:
    """
    Regression test (TSan): `paal.rote` executes adaptive sites against thread-local bytecode (`co_tlbc`), which
    CPython's `sys.monitoring` (`_Py_Instrument` / `de_instrument`) patches concurrently from other threads via
    `FT_ATOMIC_STORE_UINT8_RELAXED` (opcode) and `FT_ATOMIC_STORE_UINT16_RELAXED` (adaptive counter). Every opcode
    and counter access in `rote/site.py`, `rote/stubs.py`, and `rote/uops/arith.py` must therefore be
    `atomic='relaxed'` so concurrent monitoring toggles are 100% data-race-free under 3-layer TSan.
    """

    import sys  # noqa: PLC0415

    class _Box:
        def __init__(self, v: int) -> None:
            self.v = v

    def hot_rote(b: _Box, n: int) -> int:
        acc = 0
        s = 'a'
        for i in range(n):
            acc += b.v + i
            s += 'x'
        return acc + len(s)

    tool = sys.monitoring.PROFILER_ID
    if sys.monitoring.get_tool(tool) is not None:
        pytest.skip('PROFILER_ID monitoring tool already in use')

    iters = 120 if _TSAN else 400
    box = _Box(7)
    with jit_session(engine='rote', threshold=2):
        _drive_tier2(hot_rote, lambda _i: hot_rote(box, 6))

        sys.monitoring.use_tool_id(tool, 'paal-tsan-rote-mon')
        try:
            sys.monitoring.register_callback(tool, sys.monitoring.events.LINE, lambda _c, _l: None)
            sys.monitoring.register_callback(tool, sys.monitoring.events.CALL, lambda _c, _o, _fn, _a: None)

            def worker(tid: int) -> None:
                if tid == 0:
                    for i in range(iters // 2):
                        if (i & 1) == 0:
                            sys.monitoring.set_events(
                                tool,
                                sys.monitoring.events.LINE | sys.monitoring.events.CALL,
                            )
                        else:
                            sys.monitoring.set_events(tool, 0)
                else:
                    for _ in range(iters):
                        assert hot_rote(box, 6) == 64

            _run_threads(4, worker)
        finally:
            sys.monitoring.set_events(tool, 0)
            sys.monitoring.register_callback(tool, sys.monitoring.events.LINE, None)
            sys.monitoring.register_callback(tool, sys.monitoring.events.CALL, None)
            sys.monitoring.free_tool_id(tool)


def test_tsan_hir_dict_probe0_and_list_item_status_concurrent() -> None:
    """
    Regression test (TSan):
    1. All 6 `dict_probe0_*_inline` fast paths (`paal/llpy/lib/dicts.py`) read `dk_indices[i]` lock-free on shared
       dicts and must use `atomic_load_i8/16/32_relaxed` to match `dictkeys_set_index`'s concurrent relaxed stores.
    2. `ll_list_item_status` (`paal/llpy/lib/lists.py`, used for `try: lst[i] except IndexError:` landings) must not
       read `ob_size`/`ob_item` unlocked on aliased (`ob_ref_local > 1`) lists that another thread can concurrently
       clear/mutate through a shared container.
    """

    def reader_dicts(ds: dict[str, int], di: dict[int, int], k: str, n: int) -> int:
        acc = 0
        for i in range(n):
            if k in ds:
                try:
                    acc += ds[k]
                except KeyError:
                    pass
            ki = i & 3
            if ki in di:
                try:
                    acc += di[ki]
                except KeyError:
                    pass
        return acc

    def reader_list_landing(holder: list[list[int]], n: int) -> int:
        lst = holder[0]
        acc = 0
        for i in range(n):
            try:
                acc += lst[i & 3]
            except IndexError:
                acc += 1
        return acc

    ds: dict[str, int] = {'a': 1, 'b': 2, 'c': 3}
    di: dict[int, int] = {0: 1, 1: 2, 2: 3, 3: 4}
    shared_lst: list[int] = [10, 20, 30, 40]
    holder: list[list[int]] = [shared_lst]

    iters = 40 if _TSAN else 250
    inner = 60 if _TSAN else 200
    with jit_session(engine='hir', threshold=2):
        _drive_tier2(reader_dicts, lambda _i: reader_dicts(ds, di, 'a', 8))
        _drive_tier2(reader_list_landing, lambda _i: reader_list_landing(holder, 8))

        def worker(tid: int) -> None:
            if tid == 0:
                for i in range(iters):
                    ds.pop('a', None)
                    ds['a'] = i
                    di.pop(0, None)
                    di[0] = i
            elif tid == 1:
                for i in range(iters):
                    lst = holder[0]
                    lst.clear()
                    lst.extend([i, i + 1, i + 2, i + 3])
            else:
                for _ in range(iters):
                    assert reader_dicts(ds, di, 'a', inner) >= 0
                    assert reader_list_landing(holder, inner) >= 0

        _run_threads(4, worker)


def test_tsan_hir_yf_monitoring_and_defaults_mutation_concurrent() -> None:
    """
    Regression test (TSan):
    1. `ll_yf_step`, `_paal_yf_step_deep`, and `ll_check_pending` (`paal/llpy/lib/calls.py`) read `co_tlbc`
       opcode bytes (`atomic_load_u8_relaxed`) while other threads toggle `sys.monitoring` instrumentation.
    2. `ll_call_known_defaults` (`paal/llpy/lib/calls.py`) acquires `func_defaults` via `atomic_load_ptr_acquire` +
       `sr_try_new_compare_strong` so concurrent `fn.__defaults__` swaps never race or UAF the old defaults tuple.
    """

    import sys  # noqa: PLC0415

    def inner_gen(n: int) -> ta.Iterator[int]:
        i = 0
        while i < n:
            yield i
            i += 1

    def outer_yf(n: int) -> ta.Iterator[int]:
        yield from inner_gen(n)

    def sum_yf(n: int) -> int:
        return sum(outer_yf(n))

    def with_defaults(x: int, a: int = 1, b: int = 2) -> int:
        return x + a + b

    def call_defaults_loop(n: int) -> int:
        acc = 0
        for i in range(n):
            acc += with_defaults(i)
        return acc

    tool = sys.monitoring.PROFILER_ID
    use_mon = sys.monitoring.get_tool(tool) is None
    iters = 30 if _TSAN else 200

    with jit_session(engine='hir', threshold=2):
        _drive_tier2(sum_yf, lambda _i: sum_yf(5))
        _drive_tier2(call_defaults_loop, lambda _i: call_defaults_loop(6))

        if use_mon:
            sys.monitoring.use_tool_id(tool, 'paal-tsan-hir-yf-mon')
            sys.monitoring.register_callback(tool, sys.monitoring.events.LINE, lambda _c, _l: None)
        try:
            def worker(tid: int) -> None:
                if tid == 0 and use_mon:
                    for i in range(iters):
                        sys.monitoring.set_events(tool, sys.monitoring.events.LINE if (i & 1) == 0 else 0)
                elif tid == 1:
                    for i in range(iters):
                        with_defaults.__defaults__ = (i & 3, (i + 1) & 3)
                else:
                    for _ in range(iters):
                        assert sum_yf(6) == 15
                        assert call_defaults_loop(6) >= 15

            _run_threads(4, worker)
        finally:
            with_defaults.__defaults__ = (1, 2)
            if use_mon:
                sys.monitoring.set_events(tool, 0)
                sys.monitoring.register_callback(tool, sys.monitoring.events.LINE, None)
                sys.monitoring.free_tool_id(tool)


def test_tsan_hir_load_global_concurrent_dict_mutation() -> None:
    """
    Stress lock-free `ll_load_global` -> `_rt_dictkeys_get_index` atomic relaxed `dk_indices` reads while another thread
    concurrently inserts, overwrites, deletes, and resizes the function's shared globals dict.
    """

    ns: dict[str, ta.Any] = {'G0': 10, 'G1': 20, 'G2': 30}
    exec(  # noqa: S102
        'def read_globals(n):\n'
        '    acc = 0\n'
        '    for _ in range(n):\n'
        '        acc += G0 + G1 + G2\n'
        '    return acc\n',
        ns,
    )
    read_globals = ns['read_globals']
    iters = 40 if _TSAN else 300

    with jit_session(engine='hir', threshold=2):
        _drive_tier2(read_globals, lambda _i: read_globals(5))

        def worker(tid: int) -> None:
            if tid == 0:
                for i in range(iters):
                    k = f'dyn_{i & 63}'
                    ns[k] = i
                    ns['G0'] = 10
                    if (i & 3) == 0:
                        ns.pop(f'dyn_{(i - 16) & 63}', None)
            else:
                for _ in range(iters):
                    assert read_globals(8) == 480

        _run_threads(4, worker)
