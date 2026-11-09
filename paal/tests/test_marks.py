"""
Tests for per-code compilation marks (paal.marks): the @compile_under_instrumentation decorator stashes a directive in
the target's co_consts, which the front-end reads to bypass the fail-closed instrumentation refusal for that one
function - so its JIT can be single-stepped under a debugger.
"""
import sys
import time

import pytest

from .. import _rt
from .. import compile_under_instrumentation
from .. import get_code_state
from .. import install
from .. import is_compiled
from .. import shutdown
from ..baseline.frontend import UnsupportedError
from ..baseline.frontend import decode
from ..marks import CompileMarks
from ..marks import marks_of


##


def _native() -> bool:
    return _rt.get_build_info()['machine'] in ('arm64', 'amd64')


def _loop(n):  # noqa: ANN001, ANN202
    s = 0
    while n > 0:
        s += n
        n -= 1
    return s


@compile_under_instrumentation
def _loop_marked(n):  # noqa: ANN001, ANN202
    s = 0
    while n > 0:
        s += n
        n -= 1
    return s


def test_mark_round_trips_and_is_inert() -> None:
    assert marks_of(_loop_marked.__code__) == CompileMarks(compile_under_instrumentation=True)
    assert marks_of(_loop.__code__) == CompileMarks(compile_under_instrumentation=False)
    # the appended const does not change behavior (nothing loads it)
    assert _loop_marked(5) == 15 == _loop(5)
    # the mark sits in co_consts as one CompileMarks instance
    assert sum(isinstance(c, CompileMarks) for c in _loop_marked.__code__.co_consts) == 1
    assert not any(isinstance(c, CompileMarks) for c in _loop.__code__.co_consts)


def test_decorator_is_idempotent() -> None:
    def fresh(n):  # noqa: ANN001, ANN202
        return n + 1

    twice = compile_under_instrumentation(compile_under_instrumentation(fresh))
    assert sum(isinstance(c, CompileMarks) for c in twice.__code__.co_consts) == 1
    assert marks_of(twice.__code__).compile_under_instrumentation


def test_decode_bypasses_instrumentation_refusal_when_marked() -> None:
    def tracer(frame, event, arg):  # noqa: ANN001, ANN202
        return tracer

    old = sys.gettrace()
    sys.settrace(tracer)
    try:
        decode(_loop_marked.__code__)  # marked: must not raise even with a trace function active
        with pytest.raises(UnsupportedError) as ei:
            decode(_loop.__code__)     # unmarked: fails closed
        assert ei.value.reason == 'instrumented'
    finally:
        sys.settrace(old)


def _wait(fn: object, timeout: float = 60.0) -> str:
    deadline = time.monotonic() + timeout
    state = get_code_state(fn)
    while state['state'] not in ('READY', 'FAILED') and time.monotonic() < deadline:
        time.sleep(0.01)
        state = get_code_state(fn)
    return state['state']


def test_marked_compiles_under_global_instrumentation() -> None:
    # A faithful end-to-end: sys.monitoring is a *global* (cross-thread) signal, so the background JIT thread's decode
    # sees the instrumentation - the unmarked function is refused there, the marked one is compiled and runs.
    if not _native():
        pytest.skip('no native backend for this arch')

    mon = sys.monitoring
    tool = 5
    mon.use_tool_id(tool, 'paal-marks-test')
    mon.set_events(tool, mon.events.PY_START)
    install(threshold=1)
    try:
        _loop_marked(3)
        _loop(3)
        assert _wait(_loop_marked) == 'READY'
        assert _wait(_loop) == 'FAILED'          # unmarked is refused under (global) instrumentation
        assert is_compiled(_loop_marked)
        assert _loop_marked(10) == 55            # the jitted marked function runs correctly
    finally:
        shutdown()
        mon.set_events(tool, 0)
        mon.free_tool_id(tool)
