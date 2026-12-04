"""
Concurrency, deadlock-freedom, encapsulation, and fork-safety tests for `paal.pool` (`_CleanWorker` & `CleanPool`).
"""
import builtins
import gc
import os
import subprocess
import sys
import threading
import time
import types

import pytest

from .. import pool
from ..codedicts import dicts_by_address
from ..codedicts import note_function_dicts
from ..compiler import CompileFailure
from ..pool import CleanPool
from ..pool import clean_weakref
from ..pool import run_on_clean_heap
from ..pool import set_clean_thread_change_hook
from ..pool import shutdown_clean_heap
from ..runtime import CodeMap
from ..runtime import JitRuntime


##


def _make_code(i: int) -> types.CodeType:
    ns: dict[str, object] = {}
    exec(f'def _f_{i}(x):\n    return x + {i}\n', ns)  # noqa: S102
    fn = ns[f'_f_{i}']
    assert isinstance(fn, types.FunctionType)
    return fn.__code__


def test_clean_worker_not_instantiable_or_subclassable() -> None:
    cls = pool._CleanWorker  # noqa: SLF001
    with pytest.raises(TypeError):
        cls()
    with pytest.raises(TypeError):
        type('_Sub', (cls,), {})


def test_reentrant_run_and_exception_propagation() -> None:
    outer_tid = run_on_clean_heap(threading.get_ident)
    assert outer_tid != threading.get_ident()

    inner_tid = run_on_clean_heap(lambda: run_on_clean_heap(threading.get_ident))
    assert inner_tid == outer_tid

    with pytest.raises(ValueError, match='boom'):
        run_on_clean_heap(lambda: (_ for _ in ()).throw(ValueError('boom')))

    # Worker stays alive and responsive after an exception.
    assert run_on_clean_heap(lambda: 42) == 42


def test_no_deadlock_thread_change_hook_vs_jit_runtime_lock() -> None:
    """
    Regression for Deadlock #1: `_thread_change_hook` (`JitRuntime._refresh_st_head_if_idle`, taking
    `JitRuntime._lock`) vs `JitRuntime.engine_compiled`/`engine_failed` (`CodeMap` allocation).
    """

    rt = JitRuntime()
    codes = [_make_code(i) for i in range(40)]
    stop = threading.Event()
    errors: list[BaseException] = []

    set_clean_thread_change_hook(rt._refresh_st_head_if_idle)  # noqa: SLF001
    try:
        def _churn_worker() -> None:
            try:
                for _ in range(40):
                    if stop.is_set():
                        return
                    shutdown_clean_heap()
                    run_on_clean_heap(lambda: None)
            except BaseException as e:  # noqa: BLE001
                errors.append(e)

        def _churn_runtime(tid: int) -> None:
            try:
                fail = CompileFailure(reason='test', detail='d', instructions=())
                for i in range(200):
                    c = codes[(i + tid * 7) % len(codes)]
                    if i % 2 == 0:
                        rt.engine_compiled(c, {'i': i})
                    else:
                        rt.engine_failed(c, fail, keep_code=True)
            except BaseException as e:  # noqa: BLE001
                errors.append(e)

        t0 = threading.Thread(target=_churn_worker)
        workers = [threading.Thread(target=_churn_runtime, args=(k,)) for k in range(3)]
        t0.start()
        for w in workers:
            w.start()
        try:
            for w in workers:
                w.join(timeout=60.0)
                assert not w.is_alive(), 'deadlock in JitRuntime vs _CleanWorker'
        finally:
            stop.set()
            t0.join(timeout=60.0)
            for w in workers:
                w.join(timeout=5.0)
        assert not t0.is_alive(), 'deadlock in _CleanWorker start/shutdown churn'
        assert not errors
    finally:
        set_clean_thread_change_hook(None)


def test_no_deadlock_reentrant_clean_pool_refill() -> None:
    """
    Regression for Deadlock #3: concurrent `CleanPool.acquire()` misses vs a clean-heap callable that itself
    triggers a `CleanPool.acquire()` miss on `paal-pool`.
    """

    p: CleanPool[list[int]] = CleanPool(list, batch=8)
    errors: list[BaseException] = []
    try:
        def _caller() -> None:
            try:
                for _ in range(80):
                    x = p.acquire()
                    assert isinstance(x, list)
            except BaseException as e:  # noqa: BLE001
                errors.append(e)

        def _reentrant() -> None:
            try:
                for _ in range(40):
                    x = run_on_clean_heap(p.acquire)
                    assert isinstance(x, list)
            except BaseException as e:  # noqa: BLE001
                errors.append(e)

        threads = [
            *(threading.Thread(target=_caller) for _ in range(4)),
            *(threading.Thread(target=_reentrant) for _ in range(2)),
        ]
        for t in threads:
            t.start()
        for t in threads:
            t.join(timeout=30.0)
            assert not t.is_alive(), 'deadlock in CleanPool refill'
        assert not errors
    finally:
        with pool._CleanWorker._lock:  # noqa: SLF001
            pool._CleanWorker._pools.remove(p)  # noqa: SLF001


def test_no_deadlock_weakref_gc_callbacks_on_clean_worker() -> None:
    """
    Regression for Deadlock #4: `CodeMap` and `codedicts` never hold their `RLock`s across `run_on_clean_heap`,
    so weakref callbacks (`_drop_ref`, `_drop_code_dicts`) firing during GC on `paal-pool` cannot deadlock.
    """

    cmap: CodeMap[int] = CodeMap()
    bdict = vars(builtins)
    errors: list[BaseException] = []
    done = threading.Event()

    def _mutator(offset: int) -> None:
        try:
            for i in range(80):
                c = _make_code(offset * 1000 + i)
                cmap[c] = i
                ns: dict[str, object] = {'__name__': f'_tmp_mod_{offset}_{i}'}
                note_function_dicts(c, ns, bdict, None)
                if i % 10 == 0:
                    dicts_by_address(id(ns), id(bdict))
                # Drop `c` immediately so GC fires `_drop_ref` & `_drop_code_dicts`.
                del c
        except BaseException as e:  # noqa: BLE001
            errors.append(e)

    def _gc_on_clean_heap() -> None:
        try:
            while not done.is_set():
                run_on_clean_heap(gc.collect)
                time.sleep(0.002)
        except BaseException as e:  # noqa: BLE001
            errors.append(e)

    gc_thread = threading.Thread(target=_gc_on_clean_heap)
    mutators = [threading.Thread(target=_mutator, args=(k,)) for k in range(3)]
    gc_thread.start()
    for m in mutators:
        m.start()
    try:
        for m in mutators:
            m.join(timeout=60.0)
            assert not m.is_alive(), 'deadlock between CodeMap/codedicts and GC on paal-pool'
    finally:
        done.set()
        gc_thread.join(timeout=60.0)
        for m in mutators:
            m.join(timeout=5.0)
    assert not gc_thread.is_alive(), 'gc thread stuck on paal-pool'
    assert not errors


def test_no_deadlock_caller_finalizer_reentering_run() -> None:
    """
    Regression for Deadlock #5: a `__del__` firing either on the caller thread or on `paal-pool` (via 3.15t BRC
    merge) must be able to re-enter `run_on_clean_heap` without self-deadlocking.
    """

    reentered: list[int] = []

    class _ReenterOnDel:
        def __del__(self) -> None:
            reentered.append(run_on_clean_heap(lambda: 99))

    # Caller-owned object: `__del__` runs synchronously on caller thread.
    local_obj = _ReenterOnDel()
    local_ref = clean_weakref(local_obj)
    assert local_ref() is local_obj
    del local_obj
    assert reentered == [99]

    # Clean-worker-owned object: `__del__` runs on `paal-pool` once its BRC queue merges.
    clean_obj = run_on_clean_heap(_ReenterOnDel)
    clean_ref = clean_weakref(clean_obj)
    assert clean_ref() is clean_obj
    del clean_obj
    run_on_clean_heap(gc.collect)
    assert reentered == [99, 99]


def test_concurrent_run_and_shutdown_races() -> None:
    errors: list[BaseException] = []
    stop = threading.Event()

    def _runner() -> None:
        try:
            for i in range(80):
                assert run_on_clean_heap(lambda v=i: v + 1) == i + 1
        except BaseException as e:  # noqa: BLE001
            errors.append(e)

    def _stopper() -> None:
        try:
            while not stop.is_set():
                shutdown_clean_heap()
        except BaseException as e:  # noqa: BLE001
            errors.append(e)

    s = threading.Thread(target=_stopper)
    rs = [threading.Thread(target=_runner) for _ in range(4)]
    s.start()
    for r in rs:
        r.start()
    try:
        for r in rs:
            r.join(timeout=60.0)
            assert not r.is_alive(), 'deadlock in concurrent run vs shutdown'
    finally:
        stop.set()
        s.join(timeout=60.0)
        for r in rs:
            r.join(timeout=5.0)
    assert not s.is_alive(), 'shutdown thread stuck'
    assert not errors


@pytest.mark.skipif(not hasattr(os, 'fork'), reason='POSIX fork required')
def test_fork_with_live_clean_worker() -> None:
    """A process with a live `paal-pool` worker and active callers can `os.fork()` without deadlocking."""

    script = """
import os, sys, threading
from paal.pool import clean_heap_threads, new_dict, new_list, run_on_clean_heap

assert run_on_clean_heap(lambda: 7) == 7
assert clean_heap_threads() == 1

stop = threading.Event()
def _busy():
    while not stop.is_set():
        d = new_dict()
        d['k'] = new_list()
        run_on_clean_heap(lambda: 1)

t = threading.Thread(target=_busy, daemon=True)
t.start()
try:
    for _ in range(3):
        pid = os.fork()
        if pid == 0:
            try:
                assert clean_heap_threads() == 0
                assert run_on_clean_heap(lambda: 123) == 123
                assert clean_heap_threads() == 1
                d = new_dict()
                d['ok'] = new_list()
                os._exit(0)
            except BaseException as e:
                sys.stderr.write(repr(e) + '\\n')
                os._exit(1)
        _, status = os.waitpid(pid, 0)
        assert os.WIFEXITED(status) and os.WEXITSTATUS(status) == 0, f'child failed: {status}'
finally:
    stop.set()
    t.join(timeout=5.0)
"""
    res = subprocess.run(
        [sys.executable, '-c', script],
        capture_output=True,
        text=True,
        timeout=30.0,
        check=False,
    )
    assert res.returncode == 0, f'fork test failed:\nstdout={res.stdout}\nstderr={res.stderr}'


def test_importing_paal_modules_does_not_spawn_clean_worker() -> None:
    """Importing `paal.*` modules (including `paal.hir.vault.reloc`) must not spawn `paal-pool` at import time."""

    script = """
import paal
import paal.hir
import paal.hir.vault.reloc
import paal.hir.vault.engine
import paal.llpy.stubs
import paal.mir.backend
import paal.runtime
from paal.pool import clean_heap_threads

assert clean_heap_threads() == 0, f'clean worker spawned during import: {clean_heap_threads()}'
"""
    res = subprocess.run(
        [sys.executable, '-c', script],
        capture_output=True,
        text=True,
        timeout=30.0,
        check=False,
    )
    assert res.returncode == 0, f'import test failed:\nstdout={res.stdout}\nstderr={res.stderr}'
