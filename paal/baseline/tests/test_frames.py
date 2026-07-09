"""
Frame-fidelity tests: exceptions that propagate out of jitted code must produce tracebacks identical to the interpreter
(frames present, correct lines), sys._getframe()/f_lineno must be correct, and the frame chain must be sound enough that
the cycle GC never collects a live jitted frame's objects. All of these rest on the eval-frame hook keeping the frame
materialized: linking frame->previous, keeping tstate->current_frame current, and syncing frame->instr_ptr.
"""
import gc
import sys
import time

import pytest

from ... import _rt
from ... import get_code_state
from ... import install
from ... import shutdown


##


def _native() -> bool:
    return _rt.get_build_info()['machine'] in ('arm64', 'amd64')


def _wait(fn: object, timeout: float = 3.0) -> str:
    deadline = time.monotonic() + timeout
    state = get_code_state(fn)
    while state['state'] not in ('READY', 'FAILED') and time.monotonic() < deadline:
        time.sleep(0.01)
        state = get_code_state(fn)
    return state['state']


def _tb_chain(exc: BaseException) -> list[tuple[str, int]]:
    out: list[tuple[str, int]] = []
    tb = exc.__traceback__
    while tb is not None:
        out.append((tb.tb_frame.f_code.co_name, tb.tb_lineno))
        tb = tb.tb_next
    return out


def _raises(x):  # noqa: ANN001, ANN202
    y = x
    return y + None  # TypeError: int + None


def _mid(x):  # noqa: ANN001, ANN202
    return _raises(x)


def _top(x):  # noqa: ANN001, ANN202
    return _mid(x)


# module-level so the callers reference them via LOAD_GLOBAL (closures would be LOAD_DEREF, which the baseline refuses)
def _peek() -> int:
    return sys._getframe(1).f_lineno  # the caller's current line


def _caller(a, b):  # noqa: ANN001, ANN202
    r = a + b  # noqa: F841
    return _peek()  # this call's line is what f_lineno should report


def _names_up() -> list[str]:
    out: list[str] = []
    f: object = sys._getframe(1)
    while f is not None:
        out.append(f.f_code.co_name)  # type: ignore[attr-defined]
        f = f.f_back  # type: ignore[attr-defined]
    return out


def _b(x):  # noqa: ANN001, ANN202
    return _names_up()


def _a(x):  # noqa: ANN001, ANN202
    return _b(x)


def _make(x):  # noqa: ANN001, ANN202
    return [x, x, x]


def _build(n):  # noqa: ANN001, ANN202
    acc = 0
    for i in range(n):
        tmp = _make(i)         # allocates each iteration; GC may run while our frame + tmp are live
        acc = acc + len(tmp)
    return acc


def test_traceback_includes_jit_frame_with_correct_line() -> None:
    if not _native():
        pytest.skip('no native backend for this arch')

    # reference from the interpreter before compiling
    try:
        _raises(1)
    except TypeError as e:
        interp = _tb_chain(e)

    install(threshold=1)
    try:
        try:
            _raises(1)
        except TypeError:
            pass
        assert _wait(_raises) == 'READY'

        try:
            _raises(1)
        except TypeError as e:
            jit = _tb_chain(e)

        # the _raises frame is present in the JIT traceback, at the same line as the interpreter
        assert ('_raises', dict(interp)['_raises']) in jit
        assert [n for n, _ in jit] == [n for n, _ in interp]
    finally:
        shutdown()


def test_nested_jit_frames_all_appear_in_traceback() -> None:
    if not _native():
        pytest.skip('no native backend for this arch')

    install(threshold=1)
    try:
        for _ in range(2):
            try:
                _top(1)
            except TypeError:
                pass
        for f in (_raises, _mid, _top):
            assert _wait(f) == 'READY', f.__name__

        try:
            _top(1)
        except TypeError as e:
            chain = _tb_chain(e)

        # every jitted frame in the call stack is present, deepest last (the three nested jitted calls, in order)
        names = [n for n, _ in chain]
        assert names[-3:] == ['_top', '_mid', '_raises']
    finally:
        shutdown()


def test_getframe_lineno_is_correct_inside_jit() -> None:
    if not _native():
        pytest.skip('no native backend for this arch')

    interp_line = _caller(1, 2)
    install(threshold=1)
    try:
        _caller(1, 2)
        assert _wait(_caller) == 'READY'
        assert _caller(1, 2) == interp_line
    finally:
        shutdown()


def test_getframe_walks_through_jit_frames() -> None:
    if not _native():
        pytest.skip('no native backend for this arch')

    install(threshold=1)
    try:
        _a(1)
        assert _wait(_a) == 'READY'
        assert _wait(_b) == 'READY'
        # _names_up starts at sys._getframe(1) (its caller _b), so the jitted frames _b then _a appear next, in order
        chain = _a(1)
        assert chain[:2] == ['_b', '_a']
    finally:
        shutdown()


def test_aggressive_gc_does_not_collect_live_jit_frames() -> None:
    if not _native():
        pytest.skip('no native backend for this arch')

    install(threshold=1)
    try:
        _build(3)
        assert _wait(_build) == 'READY'  # the loop frame is native; _make just supplies allocation pressure

        old = gc.get_threshold()
        gc.set_threshold(1)  # collect on almost every allocation
        try:
            assert _build(500) == 1500
        finally:
            gc.set_threshold(*old)
    finally:
        shutdown()
