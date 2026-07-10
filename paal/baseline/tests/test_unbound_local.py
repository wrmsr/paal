"""
End-to-end tests for LOAD_FAST_CHECK and DELETE_FAST - the two ops that guard against an unbound local and raise
UnboundLocalError (via the paal_unbound_local shim). LOAD_FAST_CHECK is emitted for a read of a local that may not be
bound on all paths (conditional assignment, a comprehension's cleared loop variable); DELETE_FAST is `del local` (and
the implicit clear of `e` at the end of an `except X as e:` block).
"""
import pytest

from ... import compile_under_instrumentation
from ... import install
from ... import shutdown
from ...testing import native_backend as _native
from ...testing import wait_compiled as _wait


##


@compile_under_instrumentation
def _cond(flag):  # noqa: ANN001, ANN202
    if flag:
        y = 5
    return y  # noqa: F821  (LOAD_FAST_CHECK: y is deliberately unbound when flag is false)


@compile_under_instrumentation
def _del_use(x):  # noqa: ANN001, ANN202
    del x       # DELETE_FAST
    return x    # noqa: F821  (LOAD_FAST_CHECK on the deleted local - deliberately unbound)


@compile_under_instrumentation
def _as_bind(x):  # noqa: ANN001, ANN202
    try:
        return int(x)
    except ValueError as e:  # the `as e` cleanup is a DELETE_FAST
        return str(e)[:7]


@compile_under_instrumentation
def _shadow(xs):  # noqa: ANN001, ANN202
    x = 999
    r = [x * 2 for x in xs]   # loop var shadows x; the restore path reads it back via LOAD_FAST_CHECK
    return x, r


def _warm(f, *a):  # noqa: ANN001, ANN202
    try:
        f(*a)
    except Exception:  # noqa: BLE001, S110  (warm-up interpreter call; unbound/ValueError cases are expected)
        pass


def test_load_fast_check_and_delete_fast_run_native() -> None:
    if not _native():
        pytest.skip('no native backend for this arch')

    install(threshold=1)
    try:
        _warm(_cond, True)
        _warm(_del_use, 1)
        _warm(_as_bind, '5')
        _warm(_shadow, [1])
        for f in (_cond, _del_use, _as_bind, _shadow):
            assert _wait(f) == 'READY', f.__name__

        # bound reads
        assert _cond(True) == 5
        assert _as_bind('42') == 42
        assert _as_bind('bad').startswith('invalid')   # ValueError caught, `e` bound then deleted
        assert _shadow([1, 2, 3]) == (999, [2, 4, 6])  # comprehension loop var did not leak
        assert _shadow([]) == (999, [])

        # unbound reads raise UnboundLocalError with the CPython message (naming the variable)
        with pytest.raises(UnboundLocalError, match="local variable 'y'"):
            _cond(False)
        with pytest.raises(UnboundLocalError, match="local variable 'x'"):
            _del_use(7)

        assert _cond(True) == 5 and _as_bind('9') == 9  # healthy after the raises
    finally:
        shutdown()
