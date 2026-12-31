"""
Compile workers (docs/54): the backend compile stage - binary QBE IL records to bytes through qbe and asm - in a
worker subprocess per compile thread, byte-identical to the in-process stage; a session with several; a worker that
dies is replaced and the compile still lands; shutdown leaves no worker behind.
"""
import gc
import os
import re
import subprocess
import threading
import time
import weakref
from unittest import mock

import pytest

from .. import get_compiled_metadata
from .. import install
from .. import shutdown
from ..engines import register_engine
from ..mir.stage import WorkerStage
from ..mir.stage import run_stage_in_process
from ..qbe.frontend import il as qbe_il
from ..qbe.ir.ops import O
from ..runtime import _RUNTIME
from ..runtime import is_runtime_idle
from ..testing import native_backend
from ..testing import wait_jit_idle


_RECORDS: tuple[qbe_il.Record, ...] = (
    qbe_il.FuncBegin(
        name='f',
        ret=qbe_il.Cls.L,
        params=(qbe_il.Param(qbe_il.Cls.L, 'a'), qbe_il.Param(qbe_il.Cls.L, 'b')),
        linkage=qbe_il.Linkage(export=True),
    ),
    qbe_il.Label('start'),
    qbe_il.Comment('add and scale'),
    qbe_il.Ins(op=O.add, dst=qbe_il.Def('c', qbe_il.Cls.L), args=(qbe_il.Temp('a'), qbe_il.Temp('b'))),
    qbe_il.Ins(op=O.mul, dst=qbe_il.Def('d', qbe_il.Cls.L), args=(qbe_il.Temp('c'), qbe_il.Int(3))),
    qbe_il.Ins(op=O.csltl, dst=qbe_il.Def('e', qbe_il.Cls.W), args=(qbe_il.Temp('d'), qbe_il.Int(100))),
    qbe_il.Jnz(qbe_il.Temp('e'), 'small', 'big'),
    qbe_il.Label('small'),
    qbe_il.Ret(qbe_il.Temp('d')),
    qbe_il.Label('big'),
    qbe_il.Ins(op=O.sub, dst=qbe_il.Def('g', qbe_il.Cls.L), args=(qbe_il.Temp('d'), qbe_il.Int(100))),
    qbe_il.Ret(qbe_il.Temp('g')),
    qbe_il.FuncEnd(),
)


def _worker_count() -> int:
    # This process's own workers: its children. (Every paal process on the machine has workers of the same name -
    # another test process's, a soak's - and counted with them, the comparisons below failed whenever one of
    # those started or ended a session meanwhile: docs/80.)
    # (counted from pgrep's list of pids: `-c` is procps's alone - BSD's pgrep, macOS's, rejects it, and the count
    # was always 0 there)
    out = subprocess.run(  # noqa: S603, S607
        ['pgrep', '-P', str(os.getpid()), '-f', 'paal.mir.worker'], capture_output=True, text=True, check=False)
    return len(out.stdout.split())


def _labels_normalized(asm: str | None) -> str:
    # qbe numbers its block labels from a counter that lives as long as the process: a fresh worker's labels start
    # low, a long-lived test process's high. The bytes know no labels; the text is compared modulo their numbers.
    return re.sub(r'\.Lbb\d+', '.Lbb#', asm or '')


def test_a_worker_answers_byte_for_byte_what_the_in_process_stage_does() -> None:
    stage = WorkerStage()
    try:
        for arch in ('amd64', 'arm64'):
            for comments in (False, True):
                mine = stage.run(_RECORDS, arch, comments=comments, want_asm=True)
                theirs = run_stage_in_process(_RECORDS, arch, comments=comments, want_asm=True)
                assert mine.data == theirs.data
                assert _labels_normalized(mine.asm) == _labels_normalized(theirs.asm)
        assert stage.alive and stage.restarts == 0 and stage.fallbacks == 0
        # the stage's own error comes back as an error, and the worker lives on
        with pytest.raises(RuntimeError, match=r'stage \(worker\)'):
            stage.run((qbe_il.FuncEnd(),), 'amd64', comments=False, want_asm=False)
        assert stage.alive
        again = stage.run(_RECORDS, 'amd64', comments=False, want_asm=False)
        theirs_amd64 = run_stage_in_process(_RECORDS, 'amd64', comments=False, want_asm=False)
        assert again.data == theirs_amd64.data
    finally:
        stage.close()
    assert not stage.alive


def test_a_dead_worker_is_replaced_and_the_compile_still_lands() -> None:
    stage = WorkerStage()
    try:
        first = stage.run(_RECORDS, 'amd64', comments=False, want_asm=False)
        proc = stage._proc  # noqa: SLF001
        assert proc is not None
        proc.kill()
        proc.wait(timeout=5)
        second = stage.run(_RECORDS, 'amd64', comments=False, want_asm=False)  # found dead before the request: replaced
        assert second.data == first.data and stage.restarts == 1 and stage.fallbacks == 0 and stage.alive
        # a worker lost mid-request (the pipe breaks under it): that compile in-process, the next on a fresh worker
        with mock.patch.object(stage._client, '_read_exact', side_effect=EOFError('gone')):  # noqa: SLF001
            third = stage.run(_RECORDS, 'amd64', comments=False, want_asm=False)
        assert third.data == first.data
        assert stage.fallbacks == 1
        assert getattr(stage, 'alive') is False  # noqa: B009  (a property mypy would otherwise hold narrowed)
        fourth = stage.run(_RECORDS, 'amd64', comments=False, want_asm=False)
        assert fourth.data == first.data
        assert getattr(stage, 'alive') is True  # noqa: B009
        assert stage.restarts == 2
    finally:
        stage.close()


def test_a_session_with_workers_compiles_in_parallel_and_shuts_down_clean() -> None:
    if not native_backend():
        pytest.skip('no native backend for this arch')
    src = '\n'.join(
        f'def f{i}(x):\n    t = 0\n    for k in range(x):\n        t += k * {i} + x\n    return t\n' for i in range(16))
    ns: dict = {}
    exec(compile(src, '<workers>', 'exec'), ns)  # noqa: S102
    fns = [ns[f'f{i}'] for i in range(16)]
    expected = [f(40) for f in fns]
    before = _worker_count()
    install(threshold=1, compile_workers=3)
    try:
        for _ in range(4):  # (enough calls to arm and fire each tier-up, in rounds, so the threads share the queue)
            for f in fns:
                for _ in range(60):
                    f(40)
            wait_jit_idle(timeout=180)
        names = sorted(t.name for t in threading.enumerate() if t.name.startswith('jit-worker'))
        assert names == ['jit-worker-0', 'jit-worker-1', 'jit-worker-2'], names
        assert _worker_count() >= before + 3
        assert all((get_compiled_metadata(f) or {}).get('kind') == 'hir' for f in fns)
        assert [f(40) for f in fns] == expected
        assert _RUNTIME.compiles >= 32  # (16 first-tier compiles, 16 tier-ups, at least)
    finally:
        shutdown()
    deadline = time.monotonic() + 10
    while _worker_count() > before and time.monotonic() < deadline:
        time.sleep(0.1)
    assert _worker_count() <= before
    assert not [t for t in threading.enumerate() if t.name.startswith('jit-worker')]


def test_idle_multiworker_does_not_retain_dynamic_code() -> None:
    """Idle multi-worker threads must clear `miss_taken` before parking so dynamic code objects can be collected."""

    if not native_backend():
        pytest.skip('no native backend for this arch')
    install(threshold=4, compile_workers=2)
    try:
        for idx in range(3):
            ns: dict = {}
            exec(compile('def work(n):\n    return n + 1\n', f'<dyn_{idx}>', 'exec'), ns)  # noqa: S102
            work = ns.pop('work')
            ref = weakref.ref(work.__code__)
            for i in range(40):
                assert work(i) == i + 1
            wait_jit_idle(timeout=60)
            assert get_compiled_metadata(work) is not None
            del work, ns
            for _ in range(3):
                gc.collect()
            assert ref() is None, f'dynamic code {idx} retained by parked worker'
    finally:
        shutdown()


def test_is_runtime_idle_waits_for_engine_on_idle() -> None:
    """`is_runtime_idle()` must stay False until `engine.on_idle()` finishes draining post-compile work."""

    entered_idle = threading.Event()
    release_idle = threading.Event()
    idle_calls = 0

    class _IdleGateEngine:
        name = '_test_idle_gate_engine'

        def compile_one(self, runtime, worker, job) -> None:
            runtime.engine_compiled_nothing()

        def on_idle(self) -> None:
            nonlocal idle_calls
            idle_calls += 1
            entered_idle.set()
            release_idle.wait(timeout=10.0)

    register_engine('_test_idle_gate_engine', _IdleGateEngine())
    install(engine='_test_idle_gate_engine', threshold=1, compile_workers=0, direct_entries=False)
    try:
        ns: dict = {}
        exec(compile('def ping(x):\n    return x + 1\n', '<idle_gate>', 'exec'), ns)  # noqa: S102
        ping = ns['ping']
        assert ping(1) == 2
        assert ping(2) == 3

        assert entered_idle.wait(timeout=5.0), 'engine.on_idle() was not invoked after compile drained'
        assert not is_runtime_idle(), 'is_runtime_idle() returned True while engine.on_idle() was still running'
        release_idle.set()
        wait_jit_idle(timeout=5.0)
        assert is_runtime_idle()
        assert idle_calls >= 1
    finally:
        release_idle.set()
        shutdown()
