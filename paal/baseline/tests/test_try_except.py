"""
End-to-end tests for try/except - the exception-handler machinery (PUSH_EXC_INFO / CHECK_EXC_MATCH / POP_EXCEPT, and
RERAISE's lasti-restoring re-raise) on top of the landing-pad edges. Covers the matched-and-handled path, multiple and
bare handlers, try/finally, and - crucially - the non-matching re-raise, where the exception unwinds through the
handler and out of the frame with the original traceback location restored.
"""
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


def _catch_one(x):  # noqa: ANN001, ANN202
    try:
        return int(x)
    except ValueError:
        return -1


def _catch_multi(x):  # noqa: ANN001, ANN202
    try:
        return 10 // x
    except ZeroDivisionError:
        return 'div0'
    except TypeError:
        return 'typ'


def _catch_bare(x):  # noqa: ANN001, ANN202
    try:
        return 10 // x
    except:  # noqa: E722
        return 'caught'


def _try_finally(x, log):  # noqa: ANN001, ANN202
    try:
        return int(x)
    finally:
        log.append('ran')


def test_try_except_matches_and_handles() -> None:
    if not _native():
        pytest.skip('no native backend for this arch')

    install(threshold=1)
    try:
        for f in (_catch_one, _catch_multi, _catch_bare):
            f('1' if f is _catch_one else 2)
        for f in (_catch_one, _catch_multi, _catch_bare):
            assert _wait(f) == 'READY', f.__name__

        assert _catch_one('42') == 42            # no exception -> normal return
        assert _catch_one('bad') == -1           # ValueError caught
        assert _catch_multi(5) == 2
        assert _catch_multi(0) == 'div0'         # first handler matches
        assert _catch_multi('z') == 'typ'        # second handler matches (TypeError)
        assert _catch_bare(0) == 'caught'        # bare except catches anything
    finally:
        shutdown()


def test_try_except_non_matching_reraises() -> None:
    if not _native():
        pytest.skip('no native backend for this arch')

    install(threshold=1)
    try:
        _catch_reraise(2)
        assert _wait(_catch_reraise) == 'READY'

        assert _catch_reraise(5) == 2
        assert _catch_reraise(0) == 'div0'       # matches
        with pytest.raises(TypeError):           # 10 // 'x' is a TypeError -> does NOT match -> re-raise out of frame
            _catch_reraise('x')
        assert _catch_reraise(4) == 2            # healthy after the re-raise
    finally:
        shutdown()


def _catch_reraise(x):  # noqa: ANN001, ANN202
    try:
        return 10 // x
    except ZeroDivisionError:
        return 'div0'


def test_try_finally_runs() -> None:
    if not _native():
        pytest.skip('no native backend for this arch')

    install(threshold=1)
    try:
        _try_finally('1', [])
        assert _wait(_try_finally) == 'READY'

        log: list = []
        assert _try_finally('7', log) == 7 and log == ['ran']       # finally runs on normal return
        log2: list = []
        with pytest.raises(ValueError, match='invalid literal'):
            _try_finally('nope', log2)                               # finally runs while the exception propagates
        assert log2 == ['ran']
    finally:
        shutdown()
