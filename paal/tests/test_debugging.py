"""
Debuggers, profilers and tracers see jitted functions (docs/41). Native code emits no monitoring events, so:

- the eval-frame hook runs a frame in the interpreter whenever monitoring is active - sys.settrace / setprofile, a
  sys.monitoring tool's global events, or local events on that code object;
- a jitted frame that is already running when a debugger arrives - breakpoint(), pdb.set_trace(), sys.settrace() from
  inside it - notices after the call that did it (the instrumentation version moved) and finishes in the interpreter.

Each case compares with the same function run purely in the interpreter.
"""
import io
import pdb  # noqa: T100 - the test drives a real pdb session
import sys

import pytest

from .. import get_code_state
from .. import install
from .. import shutdown
from ..testing import native_backend
from ..testing import wait_compiled


##


def _lines_traced(fn, *args):  # noqa: ANN001, ANN002, ANN202
    seen: list = []
    first = fn.__code__.co_firstlineno

    def tracer(frame, event, arg):  # noqa: ANN001, ANN202
        if frame.f_code is fn.__code__ and event in ('call', 'line', 'return'):
            seen.append((event, frame.f_lineno - first))
        return tracer

    sys.settrace(tracer)
    try:
        fn(*args)
    finally:
        sys.settrace(None)
    return seen


def _work(x):  # noqa: ANN001, ANN202
    a = x + 1
    b = a * 2
    for i in range(2):
        b += i
    return b


def _trace_from_inside(x):  # noqa: ANN001, ANN202
    seen: list = []
    first = _trace_from_inside.__code__.co_firstlineno

    def tracer(frame, event, arg):  # noqa: ANN001, ANN202
        if event == 'line' and frame.f_code is _trace_from_inside.__code__:
            seen.append(frame.f_lineno - first)
        return tracer

    sys._getframe().f_trace = tracer
    sys.settrace(tracer)
    a = x + 1
    b = a * 2
    sys.settrace(None)
    return seen, b


def _debugged(x):  # noqa: ANN001, ANN202
    y = x * 10
    pdb.Pdb(stdin=_PDB_IN[0], stdout=_PDB_OUT[0], nosigint=True).set_trace()
    z = y + 1
    w = z * 2
    return w


_PDB_IN: list = [None]
_PDB_OUT: list = [None]


def _run_pdb(x):  # noqa: ANN001, ANN202
    _PDB_IN[0] = io.StringIO('p y\nnext\np z\nnext\np w\ncontinue\n')
    _PDB_OUT[0] = io.StringIO()
    result = _debugged(x)
    return result, _PDB_OUT[0].getvalue().splitlines()


@pytest.fixture(autouse=True)
def _jit():  # noqa: ANN202
    if not native_backend():
        pytest.skip('no native backend for this arch')
    yield
    sys.settrace(None)


def _compile(fn, *args) -> None:  # noqa: ANN001, ANN002
    for _ in range(3):
        fn(*args)
    assert wait_compiled(fn) == 'READY'
    for _ in range(20):
        fn(*args)


def test_a_jitted_function_called_under_settrace_is_traced() -> None:
    expected = _lines_traced(_work, 1)
    install(threshold=1, specialize=True)
    try:
        _compile(_work, 1)
        assert get_code_state(_work)['state'] == 'READY'
        assert _lines_traced(_work, 1) == expected
        assert _lines_traced(_work, 1) == expected  # and again, once instrumentation has settled
    finally:
        shutdown()


def test_tracing_turned_on_inside_a_running_jitted_frame() -> None:
    expected = _trace_from_inside(1)
    install(threshold=1, specialize=True)
    try:
        _compile(_trace_from_inside, 1)
        assert _trace_from_inside(1) == expected
    finally:
        shutdown()


def test_pdb_steps_through_a_jitted_function() -> None:
    expected = _run_pdb(4)
    assert expected[0] == 82 and any('40' in ln for ln in expected[1]), expected  # pdb printed y in the interpreter
    install(threshold=1, specialize=True)
    try:
        for _ in range(3):
            _run_pdb(4)
        assert wait_compiled(_debugged) == 'READY'
        assert _run_pdb(4) == expected
    finally:
        shutdown()


def test_sys_monitoring_local_events_reach_a_jitted_code_object() -> None:
    mon = sys.monitoring
    tool = mon.PROFILER_ID
    install(threshold=1, specialize=True)
    try:
        _compile(_work, 2)
        events: list = []
        mon.use_tool_id(tool, 'paal-test')
        try:
            mon.register_callback(tool, mon.events.PY_START, lambda code, off: events.append(code.co_name))
            mon.set_local_events(tool, _work.__code__, mon.events.PY_START)
            _work(2)
            _work(3)
        finally:
            mon.set_local_events(tool, _work.__code__, 0)
            mon.register_callback(tool, mon.events.PY_START, None)
            mon.free_tool_id(tool)
        assert events == ['_work', '_work']
    finally:
        shutdown()


def _spin(flag):  # noqa: ANN001, ANN202
    n = 0
    while flag[0]:  # no calls in the loop: only the back-edge can notice a debugger
        n = n + 1
    return n


def test_monitoring_attached_from_another_thread_reaches_a_running_loop() -> None:
    # A tool turning on LINE events (sys.monitoring applies to running frames at once - unlike settrace, which only
    # reaches frames started after it) while a jitted loop with no calls runs on another thread: the back-edge sees the
    # instrumentation version move, deopts, and the interpreter delivers the loop's lines (docs/41).
    import threading  # noqa: PLC0415
    import time  # noqa: PLC0415

    mon = sys.monitoring
    tool = 3
    install(threshold=1, specialize=True)
    try:
        _spin([0])
        assert wait_compiled(_spin) == 'READY'
        flag = [1]
        result: list = []
        worker = threading.Thread(target=lambda: result.append(_spin(flag)))
        worker.start()
        time.sleep(0.2)  # the worker is now looping in native code
        seen = threading.Event()
        mon.use_tool_id(tool, 'paal-test-attach')
        try:
            mon.register_callback(
                tool, mon.events.LINE, lambda code, line: seen.set() if code is _spin.__code__ else None)
            mon.set_local_events(tool, _spin.__code__, mon.events.LINE)
            assert seen.wait(10), 'the running jitted loop never reported a line'
        finally:
            flag[0] = 0
            mon.set_local_events(tool, _spin.__code__, 0)
            mon.register_callback(tool, mon.events.LINE, None)
            mon.free_tool_id(tool)
            worker.join(10)
        assert result and result[0] > 0
    finally:
        shutdown()


def test_a_back_edge_deopt_resumes_at_the_jumps_extended_arg() -> None:
    # A call-free loop long enough that its JUMP_BACKWARD carries an EXTENDED_ARG prefix, deopted at the back-edge by a
    # tool attaching from another thread (docs/43). The interpreter must resume AT THE PREFIX: resumed at the jump
    # itself it reads only the oparg's low byte and lands mid-instruction (a crash, found by the chaos fuzz).
    import dis  # noqa: PLC0415
    import threading  # noqa: PLC0415
    import time  # noqa: PLC0415

    body = ''.join(f'        x{k} = i + {k}\n' for k in range(70))
    ns: dict = {}
    exec(  # noqa: S102
        'def long_loop(n, flag):\n    i = 0\n    t = 0\n    while flag[0] and i < n:\n'
        + body + '        t = t + x69\n        i = i + 1\n    return i, t\n',
        ns,
    )
    long_loop = ns['long_loop']
    ops = [ins.opname for ins in dis.get_instructions(long_loop)]
    assert 'EXTENDED_ARG' in ops and 'JUMP_BACKWARD' in ops

    mon = sys.monitoring
    tool = 3
    for _ in range(3):
        install(threshold=1, specialize=True)
        try:
            long_loop(5, [1])
            assert wait_compiled(long_loop) == 'READY'
            flag = [1]
            result: list = []
            worker = threading.Thread(target=lambda: result.append(long_loop(10 ** 12, flag)))
            worker.start()
            time.sleep(0.2)  # the worker is looping in native code
            mon.use_tool_id(tool, 'paal-test-extarg')
            try:
                mon.set_events(tool, mon.events.PY_START)  # every running jitted frame deopts at its next check
                time.sleep(0.2)
            finally:
                flag[0] = 0
                mon.set_events(tool, 0)
                mon.free_tool_id(tool)
                worker.join(30)
            assert result, 'the worker died'
            i, t = result[0]
            assert t == sum(k + 69 for k in range(i))
        finally:
            shutdown()
