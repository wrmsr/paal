"""
Live runtime self-acceleration (`paal.install(..., self_accel=True)`), both hooked and hookless.

Verifies:
- C++ `_rt` self-compile queue isolation, strict user-first / interleaved scheduling, prefix + bytecode-size +
  non-generator filtering, non-pollution of user backpressure, and weakref-free origin/swap capture on scratch threads
  (in both eval-frame hook and hookless `sys.monitoring` modes).
- API / Config / CLI validation (refusing `engine='rote'`, negative `self_max_bytecode`, and live toggling without
  shutting down; accepting `hookless=True` + `self_accel=True`).
- Cross-mode `GuardFunction(own=...)` soundness when switching from hookless `self_accel=True` (which permanently sets
  `vectorcall_entry` and clears `func_version`) to hooked `self_accel=True` in the same process.
- End-to-end live self-acceleration on both single-worker (`compile_workers=0`) and free-threaded in-process
  multi-worker (`compile_workers=2`, no `paal.mir.worker` subprocesses), both hooked and hookless, confirming compiler
  functions reach `READY` / `optimizing` (and receive `vectorcall_entry` in hookless mode) with zero errors and exact
  user results.
- Full lifecycle with `uninstall()`, `shutdown()`, and re-`install()`: mid-flight `uninstall()` cleanly stops
  self-accel workers and settles noted types, re-`install(self_accel=True)` reuses already-compiled compiler native
  code without recompiling, switching between hookless/hooked, `self_accel=False`, or `engine='rote'` works cleanly,
  and bare `uninstall()` from `self_accel=False` recycles workers when switching to `self_accel=True`.
- Zero CPython 3.15t mimalloc GC-heap leaks, zero untracked leaks, zero cross-thread freelist contamination, and clean
  idle `paal-scratch` retirement under live self-acceleration (both hooked and hookless).
"""
import json
import pathlib
import subprocess
import sys
import types

import pytest

from .. import Config
from .. import VaultConfig
from .. import _rt
from .. import api
from .. import install
from .. import install_from_config
from .. import is_installed
from .. import shutdown
from .. import uninstall
from ..engines import INLINE_COMPILE_WORKER
from ..engines import CompileJob
from ..testing import native_backend
from . import test_clean


##


def _make_exec_fn(name: str, filename: str, body: str = 'return x + 1') -> types.FunctionType:
    ns: dict[str, object] = {}
    exec(compile(f'def {name}(x):\n    {body}\n', filename, 'exec'), ns)  # noqa: S102
    fn = ns[name]
    assert isinstance(fn, types.FunctionType)
    return fn


def _run_py(code: str, *args: str, timeout: int = 120) -> subprocess.CompletedProcess[str]:
    bi = _rt.get_build_info()
    scale = 4 if (bi['asan'] or bi['tsan']) else 1
    return subprocess.run(  # noqa: S603
        [sys.executable, '-W', 'ignore', '-c', code, *args],
        capture_output=True,
        text=True,
        timeout=timeout * scale,
        check=False,
    )


##
# _rt C++ self-accel queue, filtering, origin & scheduling unit tests


def test_rt_self_accel_filtering_and_queue_isolation() -> None:
    prefix = '/virtual/paal_self_test/'
    eligible = _make_exec_fn('elig', prefix + 'hot.py')
    ineligible = _make_exec_fn('other', '/virtual/stdlib/mod.py')
    gen_fn = _make_exec_fn('gen', prefix + 'gen.py', body='yield x + 1')
    # Make a function whose bytecode exceeds `self_max_bytecode=64`.
    big_body = '\n    '.join(f'x = x + {i}' for i in range(40)) + '\n    return x'
    big_fn = _make_exec_fn('big', prefix + 'big.py', body=big_body)
    assert len(big_fn.__code__.co_code) > 64

    user_fn = _make_exec_fn('user', '/virtual/app/main.py')

    # Use a high user `threshold` so background threads (e.g. pytest-xdist's `execnet` receiver) cannot accidentally
    # cross the threshold and enqueue unrelated user code while exact queue lengths are asserted.
    user_threshold = 10_000
    _rt.install(
        threshold=user_threshold,
        fresh=True,
        self_threshold=3,
        self_prefixes=(prefix,),
        self_interleave=0,
        self_max_bytecode=64,
    )
    try:
        # Simulate a `paal-scratch` thread executing compiler + stdlib code with self-accel active.
        _rt.set_thread_self_accel(True)
        try:
            for i in range(5):
                assert eligible(i) == i + 1
                assert ineligible(i) == i + 1
                assert next(gen_fn(i)) == i + 1
                assert big_fn(i) == i + sum(range(40))
        finally:
            _rt.set_thread_self_accel(False)

        qs = _rt.get_queue_stats()
        assert qs == {'user_compile': 0, 'user_tier_up': 0, 'self_compile': 1, 'self_tier_up': 0}, qs
        assert _rt.get_compile_queue_length() == 1
        assert _rt.get_compile_queue_length(user_only=True) == 0
        assert _rt.get_code_state(eligible.__code__)['state'] == 'QUEUED'
        # Non-matching prefix, generator, and oversized code remain COUNTING (never DISABLED) for user code.
        assert _rt.get_code_state(ineligible.__code__)['state'] == 'COUNTING'
        assert _rt.get_code_state(ineligible.__code__)['counter'] == 0
        assert _rt.get_code_state(gen_fn.__code__)['state'] == 'COUNTING'
        assert _rt.get_code_state(big_fn.__code__)['state'] == 'COUNTING'

        # User code still compiles the stdlib/ineligible function normally on user threads!
        for i in range(user_threshold):
            assert ineligible(i) == i + 1
            assert user_fn(i) == i + 1
        qs2 = _rt.get_queue_stats()
        assert qs2 == {'user_compile': 2, 'user_tier_up': 0, 'self_compile': 1, 'self_tier_up': 0}, qs2
        assert _rt.get_compile_queue_length() == 3
        assert _rt.get_compile_queue_length(user_only=True) == 2

        # Strict user-first (`self_interleave=0`): both user requests dequeue before the self request!
        taken1 = _rt.take_compile_request_for_worker()
        taken2 = _rt.take_compile_request_for_worker()
        taken3 = _rt.take_compile_request_for_worker()
        assert taken1 is not None and taken2 is not None and taken3 is not None
        assert {taken1[0], taken2[0]} == {ineligible.__code__, user_fn.__code__}
        # User requests capture weakref origin (`was_self=False`); self skips PyWeakref_NewRef (`was_self=True`).
        assert taken1[1] is not None and taken2[1] is not None
        assert taken1[5] is False and taken2[5] is False
        assert taken3[0] is eligible.__code__
        assert taken3[1] is None
        assert taken3[2] == id(eligible.__globals__)
        assert taken3[5] is True
        assert _rt.get_compile_queue_length() == 0
        assert _rt.get_compile_queue_length(user_only=True) == 0
    finally:
        _rt.uninstall()


def test_rt_self_accel_interleave_and_user_backpressure_isolation() -> None:
    prefix = '/virtual/paal_interleave/'
    self_fns = [_make_exec_fn(f'sf_{i}', prefix + f'm{i}.py') for i in range(5)]
    user_fns = [_make_exec_fn(f'uf_{i}', f'/virtual/user/u{i}.py') for i in range(5)]

    user_threshold = 10_000
    _rt.install(
        threshold=user_threshold,
        fresh=True,
        self_threshold=2,
        self_prefixes=(prefix,),
        self_interleave=2,
        self_max_bytecode=0,
    )
    try:
        _rt.set_thread_self_accel(True)
        try:
            for fn in self_fns:
                fn(1)
                fn(2)
        finally:
            _rt.set_thread_self_accel(False)

        for fn in user_fns:
            for i in range(user_threshold):
                fn(i)

        assert _rt.get_queue_stats() == {
            'user_compile': 5,
            'user_tier_up': 0,
            'self_compile': 5,
            'self_tier_up': 0,
        }

        # With `self_interleave=2`, dequeue pattern is: user, user, self, user, user, self, user, self, self, self.
        kinds = []
        while True:
            req = _rt.take_compile_request_for_worker()
            if req is None:
                break
            kinds.append('self' if req[0].co_filename.startswith(prefix) else 'user')
        assert kinds == ['user', 'user', 'self', 'user', 'user', 'self', 'user', 'self', 'self', 'self'], kinds
    finally:
        _rt.uninstall()


def test_rt_hookless_self_accel_filtering_and_swap_isolation() -> None:
    from ..hookless import HooklessSession

    prefix = '/virtual/paal_hl_self_test/'
    eligible = _make_exec_fn('hl_elig', prefix + 'hot.py')
    ineligible = _make_exec_fn('hl_other', '/virtual/stdlib/mod.py')
    gen_fn = _make_exec_fn('hl_gen', prefix + 'gen.py', body='yield x + 1')
    big_body = '\n    '.join(f'x = x + {i}' for i in range(40)) + '\n    return x'
    big_fn = _make_exec_fn('hl_big', prefix + 'big.py', body=big_body)
    assert len(big_fn.__code__.co_code) > 64

    user_fn = _make_exec_fn('hl_user', '/virtual/app/main.py')

    user_threshold = 10_000
    hl = HooklessSession()
    _rt.install(
        threshold=user_threshold,
        fresh=True,
        hookless=True,
        monitoring_disable=sys.monitoring.DISABLE,
        self_threshold=3,
        self_prefixes=(prefix,),
        self_interleave=0,
        self_max_bytecode=64,
    )
    hl.begin()
    try:
        # Simulate a `paal-scratch` thread hitting hookless `PY_START` on compiler + stdlib code.
        _rt.set_thread_self_accel(True)
        try:
            for i in range(5):
                assert eligible(i) == i + 1
                assert ineligible(i) == i + 1
                assert next(gen_fn(i)) == i + 1
                assert big_fn(i) == i + sum(range(40))
        finally:
            _rt.set_thread_self_accel(False)

        qs = _rt.get_queue_stats()
        assert qs == {'user_compile': 0, 'user_tier_up': 0, 'self_compile': 1, 'self_tier_up': 0}, qs
        assert _rt.get_code_state(eligible.__code__)['state'] == 'QUEUED'
        # Non-matching prefix, generator, and oversized code remain COUNTING AND still receive PY_START on user threads.
        assert _rt.get_code_state(ineligible.__code__)['state'] == 'COUNTING'
        assert _rt.get_code_state(ineligible.__code__)['counter'] == 0
        assert _rt.get_code_state(gen_fn.__code__)['state'] == 'COUNTING'
        assert _rt.get_code_state(big_fn.__code__)['state'] == 'COUNTING'

        # User code still compiles the stdlib/ineligible function normally (PY_START was NOT disabled by scratch!).
        for i in range(user_threshold):
            assert ineligible(i) == i + 1
            assert user_fn(i) == i + 1
        qs2 = _rt.get_queue_stats()
        assert qs2 == {'user_compile': 2, 'user_tier_up': 0, 'self_compile': 1, 'self_tier_up': 0}, qs2

        # Strict user-first dequeue, and self request has NO weakref origin.
        taken1 = _rt.take_compile_request_for_worker()
        taken2 = _rt.take_compile_request_for_worker()
        taken3 = _rt.take_compile_request_for_worker()
        assert taken1 is not None and taken2 is not None and taken3 is not None
        assert {taken1[0], taken2[0]} == {ineligible.__code__, user_fn.__code__}
        assert taken1[1] is not None and taken2[1] is not None
        assert taken3[0] is eligible.__code__
        assert taken3[1] is None
        assert taken3[2] == id(eligible.__globals__)
        assert _rt.pending_swaps() == 0
    finally:
        hl.end()
        _rt.uninstall()


def test_rt_is_thread_disabled_roundtrip() -> None:
    orig = _rt.is_thread_disabled()
    try:
        _rt.set_thread_disabled(True)
        assert _rt.is_thread_disabled() is True
        _rt.set_thread_disabled(False)
        assert _rt.is_thread_disabled() is False
    finally:
        _rt.set_thread_disabled(orig)


@pytest.mark.parametrize('hookless', [False, True])
def test_rt_self_accel_no_enqueue_and_user_only_idle(hookless: bool) -> None:
    """
    Verify both self-compile queue mitigators at the `_rt` + `JitRuntime` layer:
      1. `set_thread_self_accel(True, enqueue=False)` runs already-compiled compiler functions natively while
         suppressing new `self_compile` counting/enqueues, queued counter bumps, and `self_tier_up` triggers.
      2. `get_compile_queue_length(user_only=True)`, `pending_swaps(user_only=True)`, and `is_idle(user_only=True)`
         ignore self-compile queues, in-flight self compiles, and self swaps while still reporting user activity.
    """

    from ..hir.runtime.engine import HirEngine
    from ..hookless import HooklessSession
    from ..runtime import JitRuntime

    prefix = f'/virtual/paal_no_cascade_{int(hookless)}/'
    cold_self = _make_exec_fn('cold_self', prefix + 'cold.py')
    queued_self = _make_exec_fn('queued_self', prefix + 'queued.py')
    ready_self = _make_exec_fn('ready_self', prefix + 'ready.py')
    user_fn = _make_exec_fn('user_fn', f'/virtual/app_no_cascade_{int(hookless)}/u.py')

    hl = HooklessSession() if hookless else None
    rt_probe = JitRuntime()
    if hl is not None:
        rt_probe.hookless_session = hl
    eng = HirEngine() if native_backend() else None

    # Use a high user `threshold` so background threads (e.g. pytest-xdist's `execnet` receiver) cannot accidentally
    # cross `threshold` and enqueue unrelated user code while `eng.compile_one` runs.
    user_threshold = 50_000
    _rt.install(
        threshold=user_threshold,
        call_stats=True,
        fresh=True,
        hookless=hookless,
        monitoring_disable=sys.monitoring.DISABLE if hookless else None,
        self_threshold=3,
        self_prefixes=(prefix,),
        self_interleave=0,
        self_max_bytecode=0,
    )
    if hl is not None:
        hl.begin()
    try:
        # 1. With `enqueue=False`, calling `cold_self` never bumps counter or enqueues it (and never disables PY_START).
        _rt.set_thread_self_accel(True, enqueue=False)
        try:
            for i in range(10):
                assert cold_self(i) == i + 1
        finally:
            _rt.set_thread_self_accel(False)

        assert _rt.get_code_state(cold_self.__code__)['state'] == 'COUNTING'
        assert _rt.get_code_state(cold_self.__code__)['counter'] == 0
        assert _rt.get_queue_stats() == {'user_compile': 0, 'user_tier_up': 0, 'self_compile': 0, 'self_tier_up': 0}

        # 2. Switching to `enqueue=True` (user-compile mode) counts & enqueues normally, and `enqueue=False` does not
        #    inflate the counter of an already-queued self function.
        _rt.set_thread_self_accel(True, enqueue=True)
        try:
            for i in range(3):
                assert queued_self(i) == i + 1
        finally:
            _rt.set_thread_self_accel(False)

        assert _rt.get_code_state(queued_self.__code__)['state'] == 'QUEUED'
        cnt_before = _rt.get_code_state(queued_self.__code__)['counter']
        _rt.set_thread_self_accel(True, enqueue=False)
        try:
            for i in range(5):
                assert queued_self(i) == i + 1
        finally:
            _rt.set_thread_self_accel(False)
        assert _rt.get_code_state(queued_self.__code__)['counter'] == cnt_before

        # 3. `user_only=True` queue length and `JitRuntime.is_idle(user_only=True)` ignore self-only backlog/in-flight.
        _rt.set_thread_disabled(True)
        try:
            assert _rt.get_compile_queue_length() == 1
            assert _rt.get_compile_queue_length(user_only=True) == 0
            assert rt_probe.is_idle() is False
            assert rt_probe.is_idle(user_only=True) is True

            # Simulate an in-flight self compile (`_busy=1, _user_busy=0`) vs user compile (`_user_busy=1`).
            rt_probe._pool._busy = 1  # noqa: SLF001
            assert rt_probe.is_idle() is False
            assert rt_probe.is_idle(user_only=True) is True
            rt_probe._pool._user_busy = 1  # noqa: SLF001
            assert rt_probe.is_idle(user_only=True) is False
            rt_probe._pool._busy = 0  # noqa: SLF001
            rt_probe._pool._user_busy = 0  # noqa: SLF001
        finally:
            _rt.set_thread_disabled(False)

        # Enqueue a user compile -> now `user_only=True` reports busy until user queue drains.
        for i in range(user_threshold):
            assert user_fn(i) == i + 1
        _rt.set_thread_disabled(True)
        try:
            assert _rt.get_compile_queue_length() == 2
            assert _rt.get_compile_queue_length(user_only=True) == 1
            assert rt_probe.is_idle(user_only=True) is False
            taken_u = _rt.take_compile_request_for_worker()
            assert taken_u is not None and taken_u[0] is user_fn.__code__ and taken_u[5] is False
            assert _rt.get_compile_queue_length(user_only=True) == 0
            assert rt_probe.is_idle(user_only=True) is True
            taken_s = _rt.take_compile_request_for_worker()
            assert taken_s is not None and taken_s[0] is queued_self.__code__ and taken_s[5] is True
        finally:
            _rt.set_thread_disabled(False)

        # 4. Already-READY compiler code STILL runs natively under `enqueue=False` without triggering `tier_up_at`!
        if eng is not None:
            _rt.set_thread_self_accel(True, enqueue=True)
            try:
                for i in range(3):
                    assert ready_self(i) == i + 1
            finally:
                _rt.set_thread_self_accel(False)
            _rt.set_thread_disabled(True)
            try:
                req_r = _rt.take_compile_request_for_worker()
                assert req_r is not None and req_r[0] is ready_self.__code__ and req_r[5] is True
                eng.compile_one(
                    rt_probe,
                    INLINE_COMPILE_WORKER,
                    CompileJob(
                        ready_self.__code__,
                        (ready_self.__globals__, __import__('builtins').__dict__),
                        is_self=True,
                    ),
                )
                assert _rt.get_code_state(ready_self.__code__)['state'] == 'READY'
                assert _rt.arm_tier_up(ready_self.__code__, 2) is True
            finally:
                _rt.set_thread_disabled(False)

            if hookless:
                # First call under `enqueue=False` queues `ready_self` into `self_swap_pending` (ignored by user_only).
                _rt.set_thread_self_accel(True, enqueue=False)
                try:
                    assert ready_self(10) == 11
                finally:
                    _rt.set_thread_self_accel(False)
                _rt.set_thread_disabled(True)
                try:
                    assert _rt.pending_swaps() >= 1
                    assert _rt.pending_swaps(user_only=True) == 0
                    assert rt_probe.is_idle() is False
                    assert rt_probe.is_idle(user_only=True) is True
                    _rt.swap_vectorcalls()
                    assert _rt.has_vectorcall_entry(ready_self)
                finally:
                    _rt.set_thread_disabled(False)

            # Call 5 times under `enqueue=False`: native code runs (`native_calls` increments via `call_stats`),
            # yet `self_tier_up` is NOT enqueued!
            nc_before = _rt.get_code_state(ready_self.__code__)['native_calls']
            _rt.set_thread_self_accel(True, enqueue=False)
            try:
                for i in range(5):
                    assert ready_self(i) == i + 1
            finally:
                _rt.set_thread_self_accel(False)
            assert _rt.get_code_state(ready_self.__code__)['native_calls'] >= nc_before + 5
            assert _rt.get_queue_stats()['self_tier_up'] == 0

            # Switching back to `enqueue=True` (user compile) lets the armed `tier_up_at` fire into `self_tier_up`!
            _rt.set_thread_self_accel(True, enqueue=True)
            try:
                assert ready_self(42) == 43
            finally:
                _rt.set_thread_self_accel(False)
            assert _rt.get_queue_stats()['self_tier_up'] == 1
            assert _rt.get_compile_queue_length(user_only=True) == 0
            req_tu = _rt.take_compile_request_for_worker()
            assert req_tu is not None and req_tu[0] is ready_self.__code__
            assert req_tu[4] is True and req_tu[5] is True
            _rt.finish_compile_request(ready_self.__code__)
    finally:
        if hl is not None:
            hl.end()
        _rt.uninstall()


##
# API, Config & CLI validation


def test_self_accel_api_validation_and_mode_switch_guard() -> None:
    shutdown()
    try:
        with pytest.raises(ValueError, match='hir'):
            install(engine='rote', hookless=False, self_accel=True)
        assert not is_installed()

        with pytest.raises(ValueError, match='hir'):
            install(engine='rote', hookless=False, self_accel='prepack')
        assert not is_installed()

        with pytest.raises(ValueError, match='self_accel'):
            install(engine='hir', self_accel='bogus')  # type: ignore[arg-type]
        assert not is_installed()

        with pytest.raises(ValueError, match='vault'):
            install(engine='hir', self_accel='prepack', vault=False)
        assert not is_installed()

        with pytest.raises(ValueError, match='adaptive_self'):
            install(engine='hir', self_accel='prepack', vault=VaultConfig(adaptive_self=True))
        assert not is_installed()

        with pytest.raises(ValueError, match='self_max_bytecode'):
            install(engine='hir', hookless=False, self_accel=True, self_max_bytecode=-1)
        assert not is_installed()

        with pytest.raises(ValueError, match='hir'):
            install(engine='rote', hookless=False, self_packages=('qbe',))
        assert not is_installed()

        with pytest.raises(TypeError, match='self_packages'):
            install(engine='hir', self_accel=True, self_packages='qbe')
        assert not is_installed()

        with pytest.raises(ValueError, match='self_packages'):
            install(engine='hir', self_accel=True, self_packages=('bad-pkg',))
        assert not is_installed()

        with pytest.raises(ValueError, match='preload_workers'):
            install(engine='hir', vault=VaultConfig(enabled=True, preload_workers=0))
        assert not is_installed()

        with pytest.raises(ValueError, match='preload_modules'):
            install(engine='hir', vault=VaultConfig(enabled=True, preload_modules=('',)))
        assert not is_installed()

        assert api._normalize_self_packages(None) == api.DEFAULT_SELF_PACKAGES  # noqa: SLF001
        assert api._normalize_self_packages(  # noqa: SLF001
            ('paal.qbe', 'hir.vault', 'qbe', ' asm '),
        ) == ('qbe', 'hir.vault', 'asm')

        # Hookless + self_accel is supported on HIR.
        install(engine='hir', hookless=True, self_accel=True, self_threshold=100_000)
        assert is_installed()
        assert _rt.entry_mode() == 'vectorcall'
        with pytest.raises(RuntimeError, match='self_accel'):
            install(engine='hir', hookless=True, self_accel=False)
        with pytest.raises(RuntimeError, match='no eval-frame hook'):
            install(engine='hir', hookless=False, self_accel=True)
        shutdown()

        # Toggling self_accel while already installed must fail explicitly rather than keeping stale workers.
        install(engine='hir', hookless=False, self_accel=False)
        with pytest.raises(RuntimeError, match='self_accel'):
            install(engine='hir', hookless=False, self_accel=True)
        # Bare uninstall from self_accel=False leaves idle workers; switching to self_accel=True recycles them cleanly.
        uninstall()
        install(engine='hir', hookless=False, self_accel=True, self_threshold=100_000)
        assert is_installed()
    finally:
        shutdown()


def test_self_accel_config_and_cli() -> None:
    # CLI help & validation
    res_help = subprocess.run(  # noqa: S603
        [sys.executable, '-m', 'paal', '--help'],
        capture_output=True, text=True, check=False, timeout=30,
    )
    assert res_help.returncode == 0
    assert '--self-accel' in res_help.stdout

    res_rote = subprocess.run(  # noqa: S603
        [sys.executable, '-m', 'paal', '--rote', '--self-accel', '-c', 'pass'],
        capture_output=True, text=True, check=False, timeout=30,
    )
    assert res_rote.returncode == 2
    assert '--self-accel' in res_rote.stderr

    # CLI execution + clean atexit shutdown (both hooked and hookless)
    for extra_flags, exp_mode in (
        ([], 'hook'),
        (['--hookless'], 'vectorcall'),
    ):
        res_run = subprocess.run(  # noqa: S603
            [
                sys.executable, '-m', 'paal', '--hir', *extra_flags, '--self-accel', '--threshold', '3', '-c',
                (
                    'import json, paal\n'
                    'from paal import _rt, runtime as prt\n'
                    'def sq(n):\n'
                    '    s = 0\n'
                    '    for i in range(n):\n'
                    '        s += i * i\n'
                    '    return s\n'
                    'out = [sq(20) for _ in range(10)]\n'
                    'print(json.dumps({\n'
                    '    "installed": paal.is_installed(),\n'
                    '    "sa": prt._RUNTIME.self_accel,\n'
                    '    "mode": _rt.entry_mode(),\n'
                    '    "v": out[-1],\n'
                    '}))\n'
                ),
            ],
            capture_output=True, text=True, check=False, timeout=180,
        )
        assert res_run.returncode == 0, (extra_flags, res_run.stderr)
        data = json.loads(res_run.stdout.strip())
        assert data == {
            'installed': True,
            'sa': True,
            'mode': exp_mode,
            'v': sum(i * i for i in range(20)),
        }

    # Config round-trip (hooked and hookless)
    for hl, exp_mode in ((False, 'hook'), (True, 'vectorcall')):
        cfg = Config(engine='hir', hookless=hl, threshold=100, self_accel=True)
        shutdown()
        try:
            install_from_config(cfg)
            assert is_installed()
            assert _rt.entry_mode() == exp_mode
        finally:
            shutdown()


def test_guard_function_own_handles_previously_swapped_vectorcall_in_hooked_mode() -> None:
    if not native_backend():
        pytest.skip('no native backend for this arch')
    script = (
        'import json, paal\n'
        'from paal import _rt\n'
        'from paal.hir.testing import graph_of\n'
        'from paal.testing import drive_to_optimized\n'
        'def leaf(x):\n'
        '    return x * 3 + 1\n'
        'def caller(n):\n'
        '    s = 0\n'
        '    for i in range(n):\n'
        '        s += leaf(i)\n'
        '    return s\n'
        '# 1. Compile and swap `leaf` in hookless mode (permanently sets vectorcall_entry and clears func_version).\n'
        'paal.install(engine="hir", hookless=True, threshold=2)\n'
        'try:\n'
        '    drive_to_optimized(leaf, 5)\n'
        '    assert _rt.has_vectorcall_entry(leaf)\n'
        'finally:\n'
        '    paal.shutdown()\n'
        '# 2. Switch to hooked mode in the same process and compile `caller` splicing `leaf`.\n'
        'paal.install(engine="hir", hookless=False, threshold=2)\n'
        'try:\n'
        '    md = drive_to_optimized(caller, 20)\n'
        '    g = graph_of(caller)\n'
        '    before = paal.get_code_state(caller)["deopts"]\n'
        '    vals = [caller(20) for _ in range(40)]\n'
        '    after = paal.get_code_state(caller)["deopts"]\n'
        '    exp = sum(i * 3 + 1 for i in range(20))\n'
        '    assert all(v == exp for v in vals)\n'
        '    print(json.dumps({\n'
        '        "kind": md.get("kind"),\n'
        '        "has_own_guard": ("GuardFunction leaf" in g and " own " in g),\n'
        '        "has_call": ("Call " in g or "CallKnown " in g),\n'
        '        "deopts_delta": after - before,\n'
        '    }))\n'
        'finally:\n'
        '    paal.shutdown()\n'
    )
    res = _run_py(script, timeout=90)
    assert res.returncode == 0, (res.returncode, res.stdout[-1000:], res.stderr[-2000:])
    out = json.loads(res.stdout.strip().splitlines()[-1])
    assert out['kind'] == 'hir', out
    assert out['has_own_guard'], f'expected GuardFunction ... own for previously-swapped leaf: {out}'
    assert not out['has_call'], f'expected leaf to be spliced into caller: {out}'
    assert out['deopts_delta'] == 0, f'GuardFunction deopted on previously-swapped vectorcall: {out}'


##
# End-to-end live self-acceleration, lifecycle (uninstall/shutdown/re-install) & in-process multi-worker


_LIVE_E2E_SCRIPT = r"""
import gc, json, os, subprocess, sys, threading, time, types
import paal
from paal import _rt, api, runtime as prt

workers = int(sys.argv[1])
hookless = bool(int(sys.argv[2]))

# Use a fast subset of hot backend modules so the test compiles real compiler code through Tier-1 & Tier-2 quickly.
root = os.path.dirname(api._as_code(paal.install).co_filename)
fast_prefixes = tuple(
    os.path.join(root, 'qbe', 'ir', name)
    for name in ('types.py', 'bits.py', 'check.py', 'ops.py', 'util.py')
)
api._self_accel_prefixes = lambda: fast_prefixes


def _mirror_worker_procs():
    # Count any child `paal.mir.worker` subprocesses of this PID via /proc (Linux).
    if not os.path.isdir('/proc'):
        return 0
    me = os.getpid()
    found = 0
    for ent in os.listdir('/proc'):
        if not ent.isdigit():
            continue
        try:
            with open(f'/proc/{ent}/stat', 'r', encoding='utf-8') as f:
                stat = f.read().rsplit(')', 1)[1].split()
            if int(stat[1]) != me:
                continue
            with open(f'/proc/{ent}/cmdline', 'rb') as f:
                cmd = f.read()
            if b'paal.mir.worker' in cmd:
                found += 1
        except OSError:
            continue
    return found


def make_batch(tag, n=24):
    fns = []
    for i in range(n):
        ns = {}
        exec(
            f'def fn_{tag}_{i}(m):\n'
            f'    s = 0\n'
            f'    for k in range(m):\n'
            f'        s += (k * {i + 3}) if (k & 1) else -(k >> 1)\n'
            f'    return s\n',
            ns,
        )
        fns.append(ns[f'fn_{tag}_{i}'])
    return fns


def wait_idle(timeout=60.0):
    bi = _rt.get_build_info()
    scale = 4.0 if (bi['asan'] or bi['tsan']) else 1.0
    deadline = time.monotonic() + timeout * scale
    calm = 0
    while time.monotonic() < deadline:
        prt.flush_runtime_swaps()
        calm = calm + 1 if prt.is_runtime_idle() else 0
        if calm >= 2:
            return True
        time.sleep(0.02)
    return False


# 1. Start live self-acceleration (in-process workers, no subprocess `paal.mir.worker`!)
paal.install(
    engine='hir',
    hookless=hookless,
    threshold=2,
    compile_workers=workers,
    self_accel=True,
    self_threshold=64,
    self_interleave=4,
    self_max_bytecode=4096,
)
entry_mode_1 = _rt.entry_mode()
subproc_count = _mirror_worker_procs()

fns1 = make_batch('a', 24)
exp1 = [fn(30) for fn in fns1]
for _ in range(5):
    assert [fn(30) for fn in fns1] == exp1
assert wait_idle(60.0), _rt.get_queue_stats()

# Second batch executes WITH the newly self-compiled compiler functions running natively on paal-scratch
# (in hookless mode, two sub-batches ensure Tier-1 compiler code receives vectorcall_entry and promotes to Tier-2).
fns2 = make_batch('b', 16)
exp2 = [fn(30) for fn in fns2]
for chunk in (fns2[:8], fns2[8:]):
    for _ in range(5):
        assert [fn(30) for fn in chunk] == [exp2[fns2.index(fn)] for fn in chunk]
    assert wait_idle(60.0), _rt.get_queue_stats()

# Inspect self-compiled functions
import paal.qbe.ir.types as qt
import paal.qbe.ir.check as qc
import paal.qbe.ir.bits as qb

self_ready = []
self_tier2 = []
self_swapped = []
self_failed = []
seen = set()
for mod in (qt, qc, qb):
    for v in vars(mod).values():
        fs = [v] if isinstance(v, types.FunctionType) else (
            [mv for mv in vars(v).values() if isinstance(mv, types.FunctionType)] if isinstance(v, type) else []
        )
        for f in fs:
            c = f.__code__
            if id(c) in seen or c.co_filename != mod.__file__:
                continue
            seen.add(id(c))
            st = _rt.get_code_state(c)
            if st['state'] == 'READY':
                self_ready.append((f.__qualname__, st['retired']))
                if _rt.has_vectorcall_entry(f):
                    self_swapped.append(f.__qualname__)
                md = paal.get_compiled_metadata(c) or {}
                if md.get('tier') == 'optimizing':
                    self_tier2.append(f.__qualname__)
            elif st['state'] == 'FAILED':
                self_failed.append(f.__qualname__)

tmp_state_before = _rt.get_code_state(qt.TMP.__code__)
eng_errors = len(prt._RUNTIME._engine.errors)

# 2. Test bare `uninstall()` MID-FLIGHT: enqueue fresh work and call `paal.uninstall()` immediately!
fns3 = make_batch('c', 16)
for fn in fns3:
    fn(10)
    _rt.enqueue_compile_request(fn.__code__)
paal.uninstall()
assert not paal.is_installed()
assert _rt.entry_mode() is None
assert not prt._RUNTIME.self_accel
assert not prt._RUNTIME.hookless_session.is_active()
live_jit_threads = [
    t.name for t in threading.enumerate()
    if t.name.startswith(('jit-worker', 'jit-scratch', 'jit-clean'))
]
# Everything executes cleanly interpreted after uninstall
assert [fn(30) for fn in fns1] == exp1
gc.collect()

# 3. Re-install with self_accel=True -> reuses already-compiled compiler native code with ZERO recompile churn!
paal.install(
    engine='hir',
    hookless=hookless,
    threshold=2,
    compile_workers=workers,
    self_accel=True,
    self_threshold=64,
    self_interleave=0,
)
fns4 = make_batch('d', 8)
exp4 = [fn(30) for fn in fns4]
for _ in range(5):
    assert [fn(30) for fn in fns4] == exp4
assert wait_idle(45.0), _rt.get_queue_stats()
tmp_state_reused = _rt.get_code_state(qt.TMP.__code__)
paal.shutdown()
assert not paal.is_installed()

# 4. If started hookless, switch to hooked self_accel=True in the SAME process (verifies already-swapped
#    compiler functions remain sound under hooked GuardFunction/splicing!).
cross_mode_errors = 0
if hookless:
    paal.install(
        engine='hir',
        hookless=False,
        threshold=2,
        compile_workers=workers,
        self_accel=True,
        self_threshold=64,
        self_interleave=4,
    )
    fns5 = make_batch('e', 8)
    exp5 = [fn(30) for fn in fns5]
    for _ in range(5):
        assert [fn(30) for fn in fns5] == exp5
    assert wait_idle(45.0), _rt.get_queue_stats()
    cross_mode_errors = len(prt._RUNTIME._engine.errors)
    paal.shutdown()

# 5. Re-install with self_accel=False, then with engine='rote'
paal.install(engine='hir', hookless=False, threshold=2, compile_workers=0, self_accel=False)
assert [fn(30) for fn in fns2] == exp2
paal.shutdown()

paal.install(engine='rote', hookless=False, threshold=2, compile_workers=0, self_accel=False)
assert [fn(30) for fn in fns1] == exp1
paal.shutdown()

print(json.dumps({
    'workers': workers,
    'hookless': hookless,
    'entry_mode': entry_mode_1,
    'subproc_count': subproc_count,
    'self_ready': len(self_ready),
    'self_tier2': len(self_tier2),
    'self_swapped': len(self_swapped),
    'self_failed': self_failed,
    'eng_errors': eng_errors,
    'cross_mode_errors': cross_mode_errors,
    'live_jit_threads_after_uninstall': live_jit_threads,
    'tmp_state_before': tmp_state_before['state'],
    'tmp_retired_before': tmp_state_before['retired'],
    'tmp_state_reused': tmp_state_reused['state'],
    'tmp_retired_reused': tmp_state_reused['retired'],
}))
"""


@pytest.mark.parametrize('hookless', [False, True])
@pytest.mark.parametrize('workers', [0, 2])
def test_live_self_accel_e2e_and_lifecycle(hookless: bool, workers: int) -> None:
    if not native_backend():
        pytest.skip('no native backend for this arch')
    res = _run_py(_LIVE_E2E_SCRIPT, str(workers), '1' if hookless else '0', timeout=120)
    assert res.returncode == 0, (res.returncode, res.stdout[-1000:], res.stderr[-2000:])
    out = json.loads(res.stdout.strip().splitlines()[-1])
    assert out['entry_mode'] == ('vectorcall' if hookless else 'hook'), out
    assert out['subproc_count'] == 0, f'self_accel should run QBE+ASM in-process, not subprocesses: {out}'
    assert out['self_ready'] >= 5, f'expected compiler functions to self-compile: {out}'
    assert out['self_tier2'] >= 3, f'expected compiler functions to reach optimizing tier: {out}'
    if hookless:
        assert out['self_swapped'] >= 5, f'expected compiler functions to receive vectorcall_entry: {out}'
    assert out['self_failed'] == [], f'unexpected self-compile failures: {out}'
    assert out['eng_errors'] == 0, f'unexpected HIR engine errors: {out}'
    assert out['cross_mode_errors'] == 0, f'unexpected errors switching hookless -> hooked: {out}'
    assert out['live_jit_threads_after_uninstall'] == [], f'uninstall() left self-accel threads alive: {out}'
    assert out['tmp_state_before'] == 'READY'
    assert out['tmp_state_reused'] == 'READY'
    assert out['tmp_retired_reused'] == out['tmp_retired_before'], f'expected reuse without recompile: {out}'


@pytest.mark.parametrize('hookless', [False, True])
@pytest.mark.parametrize('workers', [0, 2])
def test_live_self_accel_zero_scratch_segment_leaks(hookless: bool, workers: int) -> None:
    if not native_backend():
        pytest.skip('no native backend for this arch')
    driver = test_clean._LEAK_REGRESSION_DRIVER  # noqa: SLF001
    target = "elif mode == 'hir-workers':\n    eng = None\n    paal.install(threshold=5, compile_workers=4)"
    repl = (
        "elif mode == 'hir-workers':\n"
        "    eng = None\n"
        "    paal.install(threshold=5, compile_workers=4)\n"
        "elif mode.startswith('self-accel:'):\n"
        "    import os\n"
        "    from paal import api as _api\n"
        "    _, _hl_s, _w_s = mode.split(':', 2)\n"
        "    _hl = bool(int(_hl_s))\n"
        "    _w = int(_w_s)\n"
        "    _root = os.path.dirname(_api._as_code(paal.install).co_filename)\n"
        "    _api._self_accel_prefixes = lambda: tuple(\n"
        "        os.path.join(_root, 'qbe', 'ir', f) for f in ('types.py', 'bits.py', 'check.py', 'ops.py')\n"
        "    )\n"
        "    eng = None\n"
        "    paal.install(\n"
        "        engine='hir', hookless=_hl, threshold=5, compile_workers=_w,\n"
        "        self_accel=True, self_threshold=64, self_interleave=4,\n"
        "    )"
    )
    assert target in driver
    patched = driver.replace(target, repl, 1)
    res = _run_py(patched, f'self-accel:{1 if hookless else 0}:{workers}', timeout=120)
    assert res.returncode == 0, (res.returncode, res.stdout[-500:], res.stderr[-2000:])
    out = json.loads(res.stdout.strip().splitlines()[-1])
    assert out['compiles'] >= 30, out
    assert out['optimized'] >= 15, out
    assert out['fl_hits'] == [], f'cross-thread freelist contamination: {out["fl_hits"]}'
    assert out['leak_count'] == 0, f'GC-heap objects leaked in paal-scratch segments: {out["leaks"]}'
    assert out['untracked_leaks'] == [], f'untracked GC-heap objects leaked: {out["untracked_leaks"]}'
    assert out['live_scratch_after_idle'] == [], f'paal-scratch did not retire when idle: {out}'
    assert out['threading_scratch'] == [], f'paal-scratch should not spawn threading.Thread: {out}'


def test_live_self_accel_no_tail_cascade_and_user_only_wait() -> None:
    """
    Live end-to-end verification of both mitigators:
      1. `wait_jit_idle(user_only=True)` returns promptly once user compiles finish even while `self_compile` jobs are
         still draining.
      2. Once user queues are empty and only self-compiles are executing, the `self_compile` queue drains monotonically
         without enqueuing new waves of secondary self-compiles.
    """

    if not native_backend():
        pytest.skip('no native backend for this arch')
    script = (
        'import json, os, time\n'
        'import paal\n'
        'from paal import _rt, api, runtime as prt\n'
        'from paal.testing import wait_jit_idle\n'
        'root = os.path.dirname(api._as_code(paal.install).co_filename)\n'
        'api._self_accel_prefixes = lambda: (\n'
        '    os.path.join(root, "qbe"),\n'
        '    os.path.join(root, "asm"),\n'
        '    os.path.join(root, "hir"),\n'
        ')\n'
        'paal.install(\n'
        '    engine="hir", threshold=2, compile_workers=0,\n'
        '    self_accel=True, self_threshold=600, self_interleave=0, self_max_bytecode=2048,\n'
        ')\n'
        'try:\n'
        '    fns = []\n'
        '    for i in range(16):\n'
        '        ns = {}\n'
        '        exec(f"def u_{i}(n):\\n    s = 0\\n    for k in range(n): s += k * {i + 1}\\n    return s\\n", ns)\n'
        '        fns.append(ns[f"u_{i}"])\n'
        '    for _ in range(4):\n'
        '        for f in fns:\n'
        '            f(10)\n'
        '    assert wait_jit_idle(timeout=60.0, user_only=True)\n'
        '    qs_after_user = _rt.get_queue_stats()\n'
        '    assert qs_after_user["user_compile"] == 0 and qs_after_user["user_tier_up"] == 0\n'
        '    # While draining only self_compile (zero user activity), self_compile must never grow!\n'
        '    prev_sc = qs_after_user["self_compile"]\n'
        '    max_growth = 0\n'
        '    samples = 0\n'
        '    dl = time.monotonic() + 120.0\n'
        '    while not prt.is_runtime_idle() and time.monotonic() < dl:\n'
        '        cur_sc = _rt.get_queue_stats()["self_compile"]\n'
        '        if cur_sc > prev_sc:\n'
        '            max_growth = max(max_growth, cur_sc - prev_sc)\n'
        '        prev_sc = cur_sc\n'
        '        samples += 1\n'
        '        time.sleep(0.01)\n'
        '    assert wait_jit_idle(timeout=30.0)\n'
        '    print(json.dumps({\n'
        '        "self_after_user": qs_after_user["self_compile"],\n'
        '        "max_growth": max_growth,\n'
        '        "samples": samples,\n'
        '        "errors": len(prt._RUNTIME._engine.errors),\n'
        '    }))\n'
        'finally:\n'
        '    paal.shutdown()\n'
    )
    res = _run_py(script, timeout=180)
    assert res.returncode == 0, (res.returncode, res.stdout[-1000:], res.stderr[-2000:])
    out = json.loads(res.stdout.strip().splitlines()[-1])
    assert out['self_after_user'] >= 5, f'expected non-empty self queue right after user_only idle: {out}'
    assert out['max_growth'] == 0, f'self_compile queue grew during self-only drain (cascade!): {out}'
    assert out['errors'] == 0, out


_SELF_VAULT_TRAIN_SCRIPT = r"""
import json, pathlib, sys, types
import paal
from paal import Config, VaultConfig, _rt, runtime as prt
from paal.testing import wait_jit_idle

vdir = sys.argv[1]
mod_dir = sys.argv[2]
hookless = bool(int(sys.argv[3]))

sys.path.insert(0, mod_dir)
import _self_vault_user_mod as umod

paal.install_from_config(Config(
    engine='hir',
    hookless=hookless,
    threshold=2,
    compile_workers=2,
    self_accel=True,
    self_threshold=32,
    self_interleave=2,
    self_max_bytecode=1024,
    self_packages=('cpy', 'hir.vault'),
    vault=VaultConfig(
        enabled=True,
        cache_dir=vdir,
        # Exercise cold training even when the checkout already has a matching compiler bundle.
        use_bundled=False,
        preload_self=True,
        preload_workers=2,
    ),
))
try:
    disabled_after_install = _rt.is_thread_disabled()
    eng = prt._RUNTIME._engine
    preload_cold = dict(eng.last_preload or {})

    # Train both user functions (preloaded & lazy-loaded in proc 2) plus a batch of synthetic functions so
    # `CachingHirEngine` compiles through Tier-2 relocatable compile with `self_accel=True`, hot-spotting both
    # compiler (`qbe`/`asm`/`cpy`/`mir`) AND `paal.hir.vault` functions into the vault!
    exp_pre = umod.preloaded_work(25)
    exp_lazy = umod.lazy_work(25)
    for _ in range(3):
        for _ in range(25):
            assert umod.preloaded_work(25) == exp_pre
            assert umod.lazy_work(25) == exp_lazy
        assert wait_jit_idle(timeout=60.0)

    for i in range(12):
        ns = {}
        exec(
            f'def train_{i}(n):\n'
            f'    s = 0\n'
            f'    for k in range(n):\n'
            f'        s += (k * {i + 3}) if (k & 1) else -(k >> 1)\n'
            f'    return s\n',
            ns,
        )
        fn = ns[f'train_{i}']
        exp = fn(20)
        for _ in range(25):
            assert fn(20) == exp
    assert wait_jit_idle(timeout=90.0)
    # Run a second wave so Tier-1 self-compiled vault/compiler functions promote to Tier-2 and persist to vault.
    for i in range(12):
        ns = {}
        exec(f'def train2_{i}(n):\n    s = 0\n    for k in range(n): s += k + {i}\n    return s\n', ns)
        fn = ns[f'train2_{i}']
        exp = fn(20)
        for _ in range(25):
            assert fn(20) == exp
    assert wait_jit_idle(timeout=90.0)
    eng.flush(compact=False)

    vault_ready = 0
    comp_ready = 0
    for mname, mod in list(sys.modules.items()):
        if type(mod) is not types.ModuleType:
            continue
        is_v = mname == 'paal.hir.vault' or mname.startswith('paal.hir.vault.')
        is_c = any(mname == p or mname.startswith(p + '.') for p in ('paal.qbe', 'paal.asm', 'paal.cpy', 'paal.mir'))
        if not (is_v or is_c):
            continue
        for val in list(mod.__dict__.values()):
            if type(val) is types.FunctionType and val.__module__ == mname:
                if _rt.get_code_state(val.__code__)['state'] == 'READY':
                    if is_v:
                        vault_ready += 1
                    else:
                        comp_ready += 1

    print(json.dumps({
        'disabled_after_install': disabled_after_install,
        'preload_cold': preload_cold,
        'saved': eng.stats.saved,
        'vault_ready': vault_ready,
        'comp_ready': comp_ready,
        'errors': len(eng.errors),
        'cache_errors': len(eng._cache_errors),
    }))
finally:
    paal.shutdown()
"""


_SELF_VAULT_RELOAD_SCRIPT = r"""
import json, sys, types
import paal
from paal import Config, VaultConfig, _rt, runtime as prt
from paal.testing import wait_jit_idle

vdir = sys.argv[1]
mod_dir = sys.argv[2]
hookless = bool(int(sys.argv[3]))

sys.path.insert(0, mod_dir)
import _self_vault_user_mod as umod

paal.install_from_config(Config(
    engine='hir',
    hookless=hookless,
    threshold=2,
    compile_workers=2,
    self_accel=True,
    self_threshold=64,
    self_interleave=2,
    self_max_bytecode=1024,
    self_packages=('cpy', 'hir.vault'),
    vault=VaultConfig(
        enabled=True,
        cache_dir=vdir,
        # Only the first process's artifacts should contribute hits or skips on reload.
        use_bundled=False,
        preload_self=True,
        preload_modules=('_self_vault_user_mod',),
        preload_workers=2,
    ),
))
try:
    disabled_after_install = _rt.is_thread_disabled()
    eng = prt._RUNTIME._engine
    preload_warm = dict(eng.last_preload or {})
    pre_state_before_call = _rt.get_code_state(umod.preloaded_work.__code__)['state']

    # Count how many vault functions were swapped to vectorcall during hookless self-bootstrapped preload.
    vault_swapped = 0
    for mname, mod in list(sys.modules.items()):
        if type(mod) is types.ModuleType and (mname == 'paal.hir.vault' or mname.startswith('paal.hir.vault.')):
            for val in list(mod.__dict__.values()):
                if type(val) is types.FunctionType and val.__module__ == mname and _rt.has_vectorcall_entry(val):
                    vault_swapped += 1

    # 1. Preloaded user function executes immediately from disk cache!
    exp_pre = sum((k * 7 + 3) if (k & 1) else (k * 2) for k in range(25))
    assert umod.preloaded_work(25) == exp_pre
    pre_md = paal.get_compiled_metadata(umod.preloaded_work.__code__) or {}

    # 2. Brand-new uncached function compiles cleanly using the preloaded native compiler + vault!
    def fresh_uncached(n):
        acc = 0
        for i in range(n):
            acc += i * i - (i >> 1)
        return acc

    exp_fresh = sum(i * i - (i >> 1) for i in range(30))
    for _ in range(30):
        assert fresh_uncached(30) == exp_fresh
    assert wait_jit_idle(timeout=60.0)
    assert fresh_uncached(30) == exp_fresh
    fresh_state = _rt.get_code_state(fresh_uncached.__code__)['state']

    # 3. Lazy vault load (with self_accel=True in `try_load_code`) on a second user module imported AFTER install!
    import _self_vault_lazy_mod as lmod
    exp_lazy2 = sum(k * 5 + 1 for k in range(25))
    for _ in range(10):
        assert lmod.late_work(25) == exp_lazy2
    assert wait_jit_idle(timeout=60.0)
    late_md = paal.get_compiled_metadata(lmod.late_work.__code__) or {}

    print(json.dumps({
        'disabled_after_install': disabled_after_install,
        'preload_warm': preload_warm,
        'pre_state_before_call': pre_state_before_call,
        'pre_from_cache': bool(pre_md.get('from_disk_cache')),
        'fresh_state': fresh_state,
        'late_from_cache': bool(late_md.get('from_disk_cache')),
        'vault_swapped': vault_swapped,
        'load_failures': eng.stats.load_failures,
        'errors': len(eng.errors),
        'cache_errors': len(eng._cache_errors),
    }))
finally:
    paal.shutdown()
"""


@pytest.mark.parametrize('hookless', [False, True])
def test_self_accel_plus_vault_config_bootstraps_vault_and_compiler(
        tmp_path: pathlib.Path,
        hookless: bool,
) -> None:
    if not native_backend():
        pytest.skip('no native backend for this arch')

    vdir = tmp_path / 'vault'
    mod_dir = tmp_path / 'mods'
    mod_dir.mkdir()
    (mod_dir / '_self_vault_user_mod.py').write_text(
        'def preloaded_work(n):\n'
        '    s = 0\n'
        '    for k in range(n):\n'
        '        s += (k * 7 + 3) if (k & 1) else (k * 2)\n'
        '    return s\n'
        '\n'
        'def lazy_work(n):\n'
        '    s = 0\n'
        '    for k in range(n):\n'
        '        s += k * 5 + 1\n'
        '    return s\n',
        encoding='utf-8',
    )
    (mod_dir / '_self_vault_lazy_mod.py').write_text(
        'def late_work(n):\n'
        '    s = 0\n'
        '    for k in range(n):\n'
        '        s += k * 5 + 1\n'
        '    return s\n',
        encoding='utf-8',
    )

    # Also train `_self_vault_lazy_mod` during Process 1 by importing & running it there so Process 2 tests a
    # post-install lazy `try_load_code` cache hit under `self_accel=True`.
    train_script = _SELF_VAULT_TRAIN_SCRIPT.replace(
        'import _self_vault_user_mod as umod\n',
        'import _self_vault_user_mod as umod\nimport _self_vault_lazy_mod as lmod\n',
    ).replace(
        'assert umod.lazy_work(25) == exp_lazy\n',
        'assert umod.lazy_work(25) == exp_lazy\n            assert lmod.late_work(25) == exp_lazy\n',
    )

    r1 = _run_py(train_script, str(vdir), str(mod_dir), '1' if hookless else '0', timeout=180)
    assert r1.returncode == 0, (r1.returncode, r1.stdout[-1000:], r1.stderr[-2000:])
    o1 = json.loads(r1.stdout.strip().splitlines()[-1])
    assert o1['disabled_after_install'] is False, o1
    assert o1['preload_cold']['loaded'] == 0 and o1['preload_cold']['vault_bootstrapped'] == 0, o1
    assert o1['saved'] >= 10, f'expected user + compiler + vault artifacts saved: {o1}'
    assert o1['vault_ready'] >= 3, f'expected paal.hir.vault functions to self-compile during training: {o1}'
    assert o1['comp_ready'] >= 5, f'expected compiler functions to self-compile during training: {o1}'
    assert o1['errors'] == 0, o1
    assert o1['cache_errors'] == 0, o1

    r2 = _run_py(_SELF_VAULT_RELOAD_SCRIPT, str(vdir), str(mod_dir), '1' if hookless else '0', timeout=180)
    assert r2.returncode == 0, (r2.returncode, r2.stdout[-1000:], r2.stderr[-2000:])
    o2 = json.loads(r2.stdout.strip().splitlines()[-1])
    assert o2['disabled_after_install'] is False, o2
    pw = o2['preload_warm']
    assert pw['vault_bootstrapped'] >= 1, f'expected vault to bootstrap itself on install: {o2}'
    assert pw['loaded'] > pw['vault_bootstrapped'], f'expected compiler + user modules preloaded too: {o2}'
    assert pw['skipped'] == 0, o2
    assert pw['stubs_from_cache'] == 1, o2
    assert o2['pre_state_before_call'] == 'READY', o2
    assert o2['pre_from_cache'] is True, o2
    assert o2['fresh_state'] == 'READY', o2
    assert o2['late_from_cache'] is True, o2
    if hookless:
        assert o2['vault_swapped'] >= 1, f'expected hookless preload to swap vault vectorcall entries: {o2}'
    assert o2['load_failures'] == 0, o2
    assert o2['errors'] == 0, o2
    assert o2['cache_errors'] == 0, o2


def test_self_accel_prepack_empty_cache_never_dynamically_compiles(tmp_path: pathlib.Path) -> None:
    """
    `self_accel='prepack'` with an empty read-only Vault must NEVER fall back to dynamic self-compilation,
    must keep `use_reloc_worker=True` + `lazy_compiler=True` non-lite backends out of the parent, and must
    write zero files to disk.
    """

    empty_dir = tmp_path / 'empty_vault'
    empty_dir.mkdir()
    script = r"""
import json, os, sys
import paal
from paal import VaultConfig, runtime as prt
from paal.testing import wait_jit_idle

empty_dir = sys.argv[1]
assert not paal.is_installed_release()

paal.install(
    engine='hir',
    threshold=2,
    self_accel='prepack',
    self_threshold=1,
    vault=VaultConfig(
        cache_dir=empty_dir,
        use_bundled=False,
        read_only=True,
        use_reloc_worker=True,
    ),
)
try:
    eng = prt._RUNTIME._engine
    self_jobs = []

    def trace(ev):
        if ev.kind in ('compiled', 'failed') and ev.is_self:
            self_jobs.append(ev.code.co_qualname)

    prt.add_runtime_trace_listener(trace)

    def user_fn(n):
        acc = 0
        for i in range(n):
            acc += (i * 3 + 1) ^ (i >> 1)
        return acc

    exp = sum((i * 3 + 1) ^ (i >> 1) for i in range(50))
    for _ in range(4):
        for _ in range(15):
            assert user_fn(50) == exp
        assert wait_jit_idle(timeout=60.0)
    assert paal.is_compiled(user_fn)
    allowed_exact = {'paal.qbe', 'paal.asm', 'paal.asm.arch', 'paal.asm.arch.amd64', 'paal.asm.arch.arm64'}
    allowed_prefixes = (
        'paal.qbe.lite',
        'paal.asm.lite',
        'paal.asm.arch.amd64.lite',
        'paal.asm.arch.arm64.lite',
    )
    leaked = sorted(
        m for m in sys.modules
        if (
            m == 'paal.qbe' or m.startswith('paal.qbe.') or
            m == 'paal.asm' or m.startswith('paal.asm.') or
            m == 'paal.mir.render'
        ) and m not in allowed_exact and not any(m == p or m.startswith(p + '.') for p in allowed_prefixes)
    )
    print(json.dumps({
        'mode': prt._RUNTIME.self_accel_mode,
        'sa': prt._RUNTIME.self_accel,
        'sa_dyn': prt._RUNTIME.self_accel_dynamic,
        'self_enqueue': eng.self_enqueue,
        'read_only': eng.config.read_only,
        'use_reloc_worker': eng.config.use_reloc_worker,
        'worker_preload_cache': eng.config.worker_preload_cache,
        'preload_self': eng.config.preload_self,
        'effective_lazy_compiler': eng.config.effective_lazy_compiler,
        'self_jobs': self_jobs,
        'errors': len(eng.errors),
        'leaked': leaked,
        'disk_entries': os.listdir(empty_dir),
    }))
finally:
    paal.shutdown()
"""
    res = _run_py(script, str(empty_dir), timeout=120)
    assert res.returncode == 0, (res.returncode, res.stdout[-1000:], res.stderr[-2000:])
    out = json.loads(res.stdout.strip().splitlines()[-1])
    assert out['mode'] == 'prepack', out
    assert out['sa'] is True and out['sa_dyn'] is False, out
    assert out['self_enqueue'] is False, out
    assert out['read_only'] is True, out
    assert out['use_reloc_worker'] is True and out['worker_preload_cache'] is True, out
    assert out['preload_self'] is True and out['effective_lazy_compiler'] is True, out
    assert out['self_jobs'] == [], out
    assert out['errors'] == 0, out
    assert out['leaked'] == [], out
    assert out['disk_entries'] == [], out


def test_installed_release_revision_defaults() -> None:
    """
    When `paal.__about__.__revision__` is stamped (installed wheel/sdist), `paal.install()` and
    `install_from_config(Config())` default to `self_accel='prepack'`, `use_reloc_worker=True`,
    `lazy_compiler=True`, and read-only Layer 2 (`read_only=True`), while `engine='rote'`,
    `debug=DebugConfig(sync=True)`, `vault=False`, and `self_accel='off'` stay cleanly respected.
    """

    script = r"""
import json, sys
import paal
from paal import Config, DebugConfig, __about__, runtime as prt
from paal.testing import wait_jit_idle

assert not paal.is_installed_release()
__about__.__revision__ = 'deadbeef' * 5
assert paal.is_installed_release()

# 1. Default bare `install_from_config(Config())` -> prepack + reloc_worker + lazy_compiler + read_only.
paal.install_from_config(Config(threshold=2))
try:
    eng = prt._RUNTIME._engine
    self_jobs = []

    def trace(ev):
        if ev.kind in ('compiled', 'failed') and ev.is_self:
            self_jobs.append(ev.code.co_qualname)

    prt.add_runtime_trace_listener(trace)
    default_snap = {
        'engine_name': prt._RUNTIME.engine_name,
        'mode': prt._RUNTIME.self_accel_mode,
        'self_enqueue': eng.self_enqueue,
        'read_only': eng.config.read_only,
        'use_bundled': eng.config.use_bundled,
        'use_reloc_worker': eng.config.use_reloc_worker,
        'worker_preload_cache': eng.config.worker_preload_cache,
        'preload_self': eng.config.preload_self,
        'effective_lazy_compiler': eng.config.effective_lazy_compiler,
        'compiler_deferred': (eng.last_preload or {}).get('compiler_deferred'),
    }

    def f(n):
        s = 0
        for i in range(n):
            s += i * 2 + 1
        return s

    exp = sum(i * 2 + 1 for i in range(40))
    for _ in range(4):
        for _ in range(15):
            assert f(40) == exp
        assert wait_jit_idle(timeout=60.0)
    default_snap['compiled'] = paal.is_compiled(f)
    default_snap['self_jobs'] = self_jobs
    default_snap['errors'] = len(eng.errors)
finally:
    paal.shutdown()

# 2. Explicit `self_accel='off'` in release mode disables prepack/dynamic self-accel while keeping thin read-only vault.
paal.install(self_accel='off')
try:
    eng = prt._RUNTIME._engine
    off_snap = {
        'mode': prt._RUNTIME.self_accel_mode,
        'read_only': eng.config.read_only,
        'use_reloc_worker': eng.config.use_reloc_worker,
        'preload_self': eng.config.preload_self,
        'worker_preload_cache': eng.config.worker_preload_cache,
    }
finally:
    paal.shutdown()

# 3. Explicit `vault=False`, `engine='rote'`, and `debug=DebugConfig(sync=True)` work cleanly with zero errors.
paal.install(vault=False)
try:
    no_vault_snap = {'engine_name': prt._RUNTIME.engine_name, 'mode': prt._RUNTIME.self_accel_mode}
finally:
    paal.shutdown()

paal.install(engine='rote')
try:
    rote_snap = {'engine_name': prt._RUNTIME.engine_name, 'mode': prt._RUNTIME.self_accel_mode}
finally:
    paal.shutdown()

paal.install(debug=DebugConfig(sync=True))
try:
    sync_snap = {'engine_name': prt._RUNTIME.engine_name, 'mode': prt._RUNTIME.self_accel_mode}
finally:
    paal.shutdown()

print(json.dumps({
    'default': default_snap,
    'off': off_snap,
    'no_vault': no_vault_snap,
    'rote': rote_snap,
    'sync': sync_snap,
}))
"""
    res = _run_py(script, timeout=120)
    assert res.returncode == 0, (res.returncode, res.stdout[-1000:], res.stderr[-2000:])
    out = json.loads(res.stdout.strip().splitlines()[-1])
    assert out['default'] == {
        'engine_name': 'hir-cached',
        'mode': 'prepack',
        'self_enqueue': False,
        'read_only': True,
        'use_bundled': True,
        'use_reloc_worker': True,
        'worker_preload_cache': True,
        'preload_self': True,
        'effective_lazy_compiler': True,
        'compiler_deferred': 1,
        'compiled': True,
        'self_jobs': [],
        'errors': 0,
    }, out['default']
    assert out['off'] == {
        'mode': 'off',
        'read_only': True,
        'use_reloc_worker': True,
        'preload_self': False,
        'worker_preload_cache': False,
    }, out['off']
    assert out['no_vault'] == {'engine_name': 'hir', 'mode': 'off'}, out['no_vault']
    assert out['rote'] == {'engine_name': 'rote', 'mode': 'off'}, out['rote']
    assert out['sync'] == {'engine_name': 'hir', 'mode': 'off'}, out['sync']
