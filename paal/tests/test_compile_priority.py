"""
The compile queue serves its hottest entry first (docs/54): a queued first compile keeps counting its calls, and
the take picks the largest count. Thirty functions called once each queue ahead of one called a thousand times; the
hot one is ready while most of the thirty still wait.
"""
import dis
import time

import pytest

from .. import _rt
from .. import get_code_state
from ..bytecode.decoding import decode
from ..codeinfo import CodeInfo
from ..cpy.pipeline import legalize
from ..mir.backend import assemble
from ..rote.lowering import lower
from ..symbols import SymbolTable
from ..targets import get_native_target
from ..testing import jit_session
from ..testing import wait_jit_idle


def _make(n: int) -> dict:
    src = '\n'.join(f'def cold{i}(x):\n    return x + {i}\n' for i in range(n)) + '\ndef hot(x):\n    return x * 2\n'
    ns: dict = {}
    exec(compile(src, '<priority>', 'exec'), ns)  # noqa: S102
    return ns


def test_the_hottest_queued_code_compiles_first() -> None:
    ns = _make(30)
    colds = [ns[f'cold{i}'] for i in range(30)]
    hot = ns['hot']
    with jit_session(threshold=1):
        for f in colds:
            f(1)  # each queued, in this order, ahead of hot
        for _ in range(1000):
            hot(1)  # queued last, and counted while it waits
        deadline = time.monotonic() + 60
        while get_code_state(hot)['state'] != 'READY':
            assert time.monotonic() < deadline, get_code_state(hot)
            time.sleep(0.005)
        ready = sum(get_code_state(f)['state'] == 'READY' for f in colds)
        wait_jit_idle(timeout=120)
        # the compile in flight when hot was queued, at most a couple more: not the thirty it was queued behind
        assert ready <= 4, ready
        assert get_code_state(hot)['counter'] >= 1000
        assert all(get_code_state(f)['state'] == 'READY' for f in colds)
        assert hot(21) == 42 and colds[7](1) == 8


def test_hot_detached_tier_up_jumps_ahead_of_cold_tier_ups() -> None:
    if _rt.get_build_info()['machine'] not in ('arm64', 'amd64'):
        pytest.skip('no native backend for this arch')

    ns = _make(12)
    colds = [ns[f'cold{i}'] for i in range(12)]
    hot = ns['hot']
    hot_deopt_off = next(i.offset for i in dis.get_instructions(hot) if i.opname == 'BINARY_OP')

    def _compile_rote(fn, deopt_at=frozenset()):  # noqa: ANN001, ANN202
        code = fn.__code__
        ci = CodeInfo.from_raw(_rt.get_code_info(code))
        helpers = SymbolTable(_rt.get_helper_addrs())
        decoded = decode(code, refuse_instrumented=False)
        ir = lower(
            decoded,
            nlocalsplus=ci.nlocalsplus,
            helpers=helpers,
            consts=code.co_consts,
            names=code.co_names,
            deopt_at=deopt_at,
        )
        mir = legalize(ir, helpers, inline_refcounts=False)
        machine = assemble(mir, get_native_target().arch)
        mem = _rt.CodeMemory(len(machine))
        mem.write(0, machine)
        mem.make_executable()
        return mem

    cold_mems = [(f.__code__, _compile_rote(f)) for f in colds]
    hot_mem = _compile_rote(hot, frozenset({hot_deopt_off}))

    _rt.install(threshold=10 ** 9, fresh=True)
    try:
        for code, mem in cold_mems:
            _rt.attach_code(code, mem, 0, {})
            assert _rt.request_tier_up(code) is True
        _rt.attach_code(hot.__code__, hot_mem, 0, {})

        # Hammer `hot`: it detaches at STORM // 2 (32 deopts), then accumulates detached_calls while awaiting recompile.
        for _ in range(200):
            assert hot(21) == 42
        st = _rt.get_code_state(hot.__code__)
        assert st['state'] == 'READY' and st['entry'] == 0, st
        assert st['deopts'] <= 64, st

        # Even though all 12 cold functions were queued first, `hot` must jump to the head of tier_up_queue.
        taken = _rt.take_compile_request_for_worker()
        assert taken is not None and taken[0] is hot.__code__ and taken[4] is True, taken
        _rt.finish_compile_request(hot.__code__)
        # No code was reattached -> finish_compile_request restores the detached entry cleanly.
        assert _rt.get_code_state(hot.__code__)['entry'] != 0
    finally:
        _rt.uninstall()


def _make_deopting_rote(fn):
    deopt_off = next(i.offset for i in dis.get_instructions(fn) if i.opname == 'BINARY_OP')
    code = fn.__code__
    ci = CodeInfo.from_raw(_rt.get_code_info(code))
    helpers = SymbolTable(_rt.get_helper_addrs())
    decoded = decode(code, refuse_instrumented=False)
    ir = lower(
        decoded,
        nlocalsplus=ci.nlocalsplus,
        helpers=helpers,
        consts=code.co_consts,
        names=code.co_names,
        deopt_at=frozenset({deopt_off}),
    )
    mir = legalize(ir, helpers, inline_refcounts=False)
    machine = assemble(mir, get_native_target().arch)
    mem = _rt.CodeMemory(len(machine))
    mem.write(0, machine)
    mem.make_executable()
    return mem


def test_compile_queue_backpressure_raises_effective_threshold_and_recovers(request) -> None:
    if request.config.getoption('--hookless'):
        pytest.skip('direct _rt.install hook test')

    def _make_fn(idx: int):
        ns: dict = {}
        exec(f'def f_{idx}(x): return x + {idx}\n', ns)  # noqa: S102
        return ns[f'f_{idx}']

    burst = [_make_fn(i) for i in range(96)]
    late = _make_fn(200)
    after_drain = _make_fn(201)

    _rt.install(threshold=2)
    try:
        # Fill compile_queue past the soft backpressure mark (64): effective_threshold rises above 2.
        for fn in burst:
            for _ in range(10):
                fn(1)
        assert _rt.get_compile_queue_length() > 64

        # Under backpressure, 2 calls are no longer enough to queue a cold function.
        late(1)
        late(1)
        assert _rt.get_code_state(late.__code__)['state'] == 'COUNTING'

        # Calling it hotter still crosses effective_threshold and queues it.
        for _ in range(64):
            late(1)
        assert _rt.get_code_state(late.__code__)['state'] == 'QUEUED'

        # Drain compile_queue back below 64 -> effective_threshold recovers to base threshold=2.
        while _rt.get_compile_queue_length() > 32:
            assert _rt.take_compile_request() is not None

        after_drain(1)
        after_drain(1)
        assert _rt.get_code_state(after_drain.__code__)['state'] == 'QUEUED'
    finally:
        _rt.uninstall()


def test_self_no_enqueue_records_deopts_without_scheduling_a_storm(request) -> None:
    if request.config.getoption('--hookless'):
        pytest.skip('direct _rt.install hook test')

    fn = _make(0)['hot']
    mem = _make_deopting_rote(fn)
    _rt.install(threshold=10 ** 9, fresh=True, storm_window_ns=0)
    try:
        _rt.attach_code(fn.__code__, mem, 0, {})
        _rt.set_thread_self_accel(True, enqueue=False)
        for _ in range(64):
            assert fn(1) == 2
        st = _rt.get_code_state(fn.__code__)
        assert st['deopts'] == 64 and sum(st['deopt_sites'].values()) == 64
        assert st['entry'] != 0
        assert _rt.get_compile_queue_length() == 0

        _rt.set_thread_self_accel(True, enqueue=True)
        for _ in range(64):
            assert fn(1) == 2
        assert _rt.get_code_state(fn.__code__)['entry'] == 0
        assert _rt.get_queue_stats()['self_tier_up'] == 1

        # Suppression is for ordinary storms only. A failed dependency must still invalidate its entry immediately.
        dep = _rt.RawWords(1)
        dep.write_u64(0, 0)
        invalid = _make(0)['hot']
        _rt.attach_code(invalid.__code__, mem, 0, {'keep': dep}, 0, False, dep.addr)
        _rt.set_thread_self_accel(True, enqueue=False)
        assert invalid(1) == 2
        assert _rt.get_code_state(invalid.__code__)['entry'] == 0
        assert _rt.get_queue_stats()['self_tier_up'] == 2
    finally:
        _rt.set_thread_self_accel(False)
        _rt.uninstall()


def test_slow_rare_deopts_outside_storm_window_do_not_detach_or_enqueue(request) -> None:
    if request.config.getoption('--hookless'):
        pytest.skip('direct _rt.install hook test')

    ns: dict = {}
    exec('def slow_fn(x): return x + 1\n', ns)  # noqa: S102
    fn = ns['slow_fn']

    mem = _make_deopting_rote(fn)
    # Tiny 15ms storm window so the test runs in milliseconds.
    _rt.install(threshold=10 ** 9, fresh=True, storm_window_ns=15_000_000)
    try:
        _rt.attach_code(fn.__code__, mem, 0, {})
        assert fn(1) == 2  # deopt #1 stamps window start
        time.sleep(0.03)   # exceed 15ms window
        # Reaching delta == 24/32 AFTER the window elapsed resets the window without detaching or enqueueing.
        for _ in range(31):
            assert fn(1) == 2
        st = _rt.get_code_state(fn.__code__)
        assert st['state'] == 'READY' and st['entry'] != 0, st
        assert _rt.take_compile_request() is None

        # Now fire 32 deopts within < 15ms -> genuine storm: must detach and enqueue.
        for _ in range(32):
            assert fn(1) == 2
        st2 = _rt.get_code_state(fn.__code__)
        assert st2['state'] == 'READY' and st2['entry'] == 0, st2
        assert _rt.take_compile_request() is fn.__code__
    finally:
        _rt.uninstall()


def test_repeated_storm_recompiles_apply_exponential_backoff(request) -> None:
    if request.config.getoption('--hookless'):
        pytest.skip('direct _rt.install hook test')

    ns: dict = {}
    exec('def stormy_fn(x): return x + 1\n', ns)  # noqa: S102
    fn = ns['stormy_fn']
    mem = _make_deopting_rote(fn)

    _rt.install(threshold=10 ** 9, fresh=True)
    try:
        _rt.attach_code(fn.__code__, mem, 0, {})
        # First 8 storm cycles run at normal shift=0 (detaching at delta=32).
        for _ in range(8):
            for _ in range(32):
                assert fn(1) == 2
            assert _rt.get_code_state(fn.__code__)['entry'] == 0
            taken = _rt.take_compile_request_for_worker()
            assert taken is not None and taken[0] is fn.__code__
            _rt.attach_code(fn.__code__, mem, 0, {})
            _rt.finish_compile_request(fn.__code__)

        # On the 9th cycle (storm_recompiles == 8), backoff shift=1 -> stride=128: 64 deopts must NOT detach yet.
        for _ in range(64):
            assert fn(1) == 2
        st_mid = _rt.get_code_state(fn.__code__)
        assert st_mid['entry'] != 0, st_mid
        assert _rt.take_compile_request() is None

        # Reaching 128 deopts triggers the backed-off storm and detaches.
        for _ in range(64):
            assert fn(1) == 2
        st_end = _rt.get_code_state(fn.__code__)
        assert st_end['entry'] == 0, st_end
        assert _rt.take_compile_request() is fn.__code__
    finally:
        _rt.uninstall()
