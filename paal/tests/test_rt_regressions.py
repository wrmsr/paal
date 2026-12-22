"""
Regression tests for _rt runtime bugs and cleanups:
- RT-B1: eval_frame_locked OOM fallback must drop rt_lock before calling _PyEval_EvalFrameDefault.
- RT-B2: make_gen_in_place_borrowed must not leak func refcount when make_gen_alloc_and_init_header bails.
- RT-B5: hir_push_callee / hir_leave_callee across datastack chunk boundaries with kwonly / **kw callees.
- RT-B7: gen_resume must claim FRAME_EXECUTING before switching TLBC on a shared generator.
- RT-B8: rt_clear must uninstall active session state when exiting without explicit shutdown().
- Hookless vectorcall post-shutdown fast fallback and lock-free _PyList_GetItemRef in call_map_ctor.
"""
import gc
import subprocess
import sys
import textwrap
import threading
import typing as ta

import pytest

from .. import get_code_state
from .. import install
from .. import shutdown
from ..testing import jit_session
from ..testing import native_backend
from ..testing import settle_jit
from ..testing import wait_jit_idle


##


def _require_native() -> None:
    if not native_backend():
        pytest.skip('no native backend for this arch')


##


_RT_B1_SCRIPT = textwrap.dedent("""
    import faulthandler
    import os

    import _testcapi

    from paal.testing import keep_allocation_hook_in

    faulthandler.dump_traceback_later(10, exit=True)
    assert keep_allocation_hook_in()

    def _f_inner(x):
        return x + 1

    def _f_outer(x):
        return _f_inner(x) * 2

    import paal
    paal.install(threshold=1)

    _testcapi.set_nomemory(0, 1)
    try:
        res = _f_outer(20)
    finally:
        _testcapi.remove_mem_hooks()

    assert res == 42, res
    print('OK', res, flush=True)
    os._exit(0)
""")


def test_rt_b1_nested_unseen_first_call_oom_no_deadlock() -> None:
    _require_native()
    pytest.importorskip('_testcapi')
    proc = subprocess.run(  # noqa: S603
        [sys.executable, '-c', _RT_B1_SCRIPT],
        capture_output=True,
        text=True,
        timeout=30,
        check=False,
    )
    assert proc.returncode == 0, (proc.returncode, proc.stdout, proc.stderr[-800:])
    assert 'OK 42' in proc.stdout


##


def test_rt_b2_closure_generator_and_coro_origin_tracking_no_refcount_leak() -> None:
    _require_native()

    cell_val = 7

    def closure_gen(a: int) -> ta.Iterator[int]:
        yield a + cell_val

    async def plain_coro(a: int) -> int:
        return a + 1

    def call_via_ex(fn: ta.Any, args: tuple[int, ...]) -> ta.Any:
        return fn(*args)

    def call_via_vec(fn: ta.Any, x: int) -> ta.Any:
        return fn(x)

    with jit_session(threshold=1):
        def _warm_b2() -> None:
            for _ in range(20):
                assert list(call_via_ex(closure_gen, (3,))) == [10]
                assert list(call_via_vec(closure_gen, 3)) == [10]
                c = call_via_ex(plain_coro, (3,))
                c.close()

        assert settle_jit(_warm_b2, (call_via_ex, call_via_vec))
        assert get_code_state(call_via_ex)['state'] == 'READY'
        assert get_code_state(call_via_vec)['state'] == 'READY'

        gc.collect()
        rc_gen_before = sys.getrefcount(closure_gen)
        for _ in range(200):
            g1 = call_via_ex(closure_gen, (5,))
            assert next(g1) == 12
            g1.close()
            g2 = call_via_vec(closure_gen, 6)
            assert next(g2) == 13
            g2.close()
        del g1, g2
        wait_jit_idle()
        gc.collect()
        rc_gen_after = sys.getrefcount(closure_gen)
        assert rc_gen_after == rc_gen_before, (rc_gen_before, rc_gen_after)

        old_depth = sys.get_coroutine_origin_tracking_depth()
        sys.set_coroutine_origin_tracking_depth(1)
        try:
            gc.collect()
            rc_coro_before = sys.getrefcount(plain_coro)
            for _ in range(200):
                c1 = call_via_ex(plain_coro, (5,))
                c1.close()
                c2 = call_via_vec(plain_coro, 6)
                c2.close()
            del c1, c2
            wait_jit_idle()
            gc.collect()
            rc_coro_after = sys.getrefcount(plain_coro)
            assert rc_coro_after == rc_coro_before, (rc_coro_before, rc_coro_after)
        finally:
            sys.set_coroutine_origin_tracking_depth(old_depth)


##


def test_rt_b5_spliced_kwonly_and_varkw_across_datastack_chunks() -> None:
    _require_native()

    marker = object()
    sink = [0]

    def opaque(v: int) -> int:
        sink[0] += 1
        return v + 1

    def callee_req(a: int, *, k: int, **kw: ta.Any) -> int:
        return opaque(a + k + len(kw))

    def callee_def(a: int, *, tag: object = marker, **kw: ta.Any) -> int:
        return opaque(a + (1 if tag is marker else 0) + len(kw))

    def caller_req(x: int) -> int:
        return callee_req(x, k=x + 1, extra=x)

    def caller_def(x: int) -> int:
        return callee_def(x, extra=x)

    def recurse(depth: int, fn: ta.Callable[[int], int], x: int) -> int:
        if depth <= 0:
            return fn(x)
        return recurse(depth - 1, fn, x)

    expected_req = [recurse(d, caller_req, d) for d in range(1, 240, 3)]
    expected_def = [recurse(d, caller_def, d) for d in range(1, 240, 3)]

    with jit_session(threshold=1):
        def _sweep() -> None:
            assert [recurse(d, caller_req, d) for d in range(1, 240, 3)] == expected_req
            assert [recurse(d, caller_def, d) for d in range(1, 240, 3)] == expected_def

        # Settle baseline + optimizing tier-up across caller_req, caller_def, and recurse before measuring refcounts.
        assert settle_jit(_sweep, (caller_req, caller_def, recurse))

        gc.collect()
        rc_before = sys.getrefcount(marker)
        for _ in range(2):
            _sweep()
        wait_jit_idle()
        gc.collect()
        rc_after = sys.getrefcount(marker)
        assert rc_after == rc_before, (rc_before, rc_after)


##


def test_rt_b7_concurrent_shared_generator_direct_resume() -> None:
    _require_native()

    def counter_gen(n: int) -> ta.Generator[int]:
        i = 0
        while i < n:
            yield i
            i += 1

    def step_next(g: ta.Iterator[int]) -> int | None:
        try:
            return next(g)
        except StopIteration:
            return None

    def step_send(g: ta.Generator[int]) -> int | None:
        try:
            return g.send(None)
        except StopIteration:
            return None

    with jit_session(threshold=1):
        for _ in range(10):
            g = counter_gen(5)
            while step_next(g) is not None:
                pass
            g2 = counter_gen(5)
            while step_send(g2) is not None:
                pass
        wait_jit_idle()

        n_items = 500
        for _round in range(15):
            shared = counter_gen(n_items)
            collected: list[list[int]] = [[] for _ in range(4)]
            errors: list[BaseException] = []
            barrier = threading.Barrier(4)

            def worker(tid: int, gen: ta.Generator[int] = shared) -> None:
                out = collected[tid]
                use_send = (tid % 2) == 1
                try:
                    barrier.wait()
                    while True:
                        try:
                            val = step_send(gen) if use_send else step_next(gen)
                        except ValueError:
                            # Expected "generator already executing" under concurrent resume.
                            continue
                        if val is None:
                            break
                        out.append(val)
                except BaseException as exc:  # noqa: BLE001
                    errors.append(exc)

            threads = [threading.Thread(target=worker, args=(t,)) for t in range(4)]
            for t in threads:
                t.start()
            for t in threads:
                t.join(timeout=30)
                assert not t.is_alive()

            assert not errors, errors
            merged = sorted(x for chunk in collected for x in chunk)
            assert merged == list(range(n_items))


##


_RT_B8_SCRIPT = textwrap.dedent("""
    import atexit
    import sys

    import paal

    hookless = (sys.argv[1] == 'hookless')
    paal.install(threshold=1, hookless=hookless)

    def add(a, b):
        return a + b

    def run_hot():
        s = 0
        for i in range(50):
            s += add(i, 1)
        return s

    for _ in range(20):
        assert run_hot() == 1275

    @atexit.register
    def _on_exit():
        assert run_hot() == 1275

    # Deliberately exit without calling paal.shutdown() so rt_clear / rt_free run while installed.
""")


@pytest.mark.parametrize('mode', ['hook', 'hookless'])
def test_rt_b8_process_exit_without_shutdown_clean(mode: str) -> None:
    _require_native()
    proc = subprocess.run(  # noqa: S603
        [sys.executable, '-c', _RT_B8_SCRIPT, mode],
        capture_output=True,
        text=True,
        timeout=60,
        check=False,
    )
    assert proc.returncode == 0, (mode, proc.returncode, proc.stdout, proc.stderr[-800:])


##


def test_hookless_vectorcall_after_shutdown_fast_fallback() -> None:
    _require_native()

    def mul_add(a: int, b: int) -> int:
        return a * b + 3

    install(threshold=1, hookless=True)
    try:
        for i in range(30):
            assert mul_add(i, 2) == i * 2 + 3
        wait_jit_idle()
        assert get_code_state(mul_add)['state'] in ('READY', 'COUNTING', 'QUEUED')
    finally:
        shutdown()

    # Function keeps vectorcall_entry after shutdown; must fast-fallback cleanly with hot_state == nullptr.
    for i in range(100):
        assert mul_add(i, 5) == i * 5 + 3


##


def test_call_map_ctor_list_mutation_and_concurrent_safety() -> None:
    _require_native()

    def double(x: int) -> int:
        return x * 2

    def map_list(fn: ta.Callable[[int], int], xs: list[int]) -> list[int]:
        return list(map(fn, xs))

    def map_tuple(fn: ta.Callable[[int], int], xs: list[int]) -> tuple[int, ...]:
        return tuple(map(fn, xs))

    def shrink_during_map(xs: list[int]) -> list[int]:
        def fn(x: int) -> int:
            if len(xs) > 3:
                xs.pop()
            return x + 10

        return list(map(fn, xs))

    plain_shrink = shrink_during_map(list(range(10)))

    with jit_session(threshold=1):
        for _ in range(12):
            assert map_list(double, [1, 2, 3]) == [2, 4, 6]
            assert map_tuple(double, [1, 2, 3]) == (2, 4, 6)
            assert shrink_during_map(list(range(10))) == plain_shrink
        wait_jit_idle()

        assert shrink_during_map(list(range(10))) == plain_shrink

        shared = list(range(200))
        stop = threading.Event()
        errors: list[BaseException] = []

        def mutator() -> None:
            try:
                while not stop.is_set():
                    shared.append(1)
                    if len(shared) > 50:
                        del shared[20:40]
            except BaseException as exc:  # noqa: BLE001
                errors.append(exc)

        def reader() -> None:
            try:
                for _ in range(200):
                    res = map_list(double, shared)
                    assert all(isinstance(v, int) for v in res)
                    tup = map_tuple(double, shared)
                    assert isinstance(tup, tuple)
            except BaseException as exc:  # noqa: BLE001
                errors.append(exc)

        t_mut = threading.Thread(target=mutator)
        t_readers = [threading.Thread(target=reader) for _ in range(3)]
        t_mut.start()
        for tr in t_readers:
            tr.start()
        for tr in t_readers:
            tr.join(timeout=30)
            assert not tr.is_alive()
        stop.set()
        t_mut.join(timeout=30)
        assert not t_mut.is_alive()
        assert not errors, errors
