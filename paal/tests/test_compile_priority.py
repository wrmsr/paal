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

    _rt.install(threshold=10 ** 9)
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
