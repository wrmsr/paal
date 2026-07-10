"""
End-to-end tests for RAISE_VARARGS - the `raise` statement in all three forms (bare re-raise, `raise X`, `raise X from
Y`), lowered via the paal_raise shim (a faithful re-implementation of the interpreter's do_raise) and routed to the
instruction's exception dest.
"""
import pytest

from ... import compile_under_instrumentation
from ... import install
from ... import shutdown
from ...testing import native_backend as _native
from ...testing import wait_compiled as _wait


##


@compile_under_instrumentation
def _raise_class(x):  # noqa: ANN001, ANN202
    if x < 0:
        raise ValueError          # a class: paal_raise instantiates it
    return x


@compile_under_instrumentation
def _raise_instance(x):  # noqa: ANN001, ANN202
    if x < 0:
        raise KeyError(x)         # an already-built instance
    return x


@compile_under_instrumentation
def _raise_from(x):  # noqa: ANN001, ANN202
    try:
        return 1 // x
    except ZeroDivisionError as e:
        raise RuntimeError('wrapped') from e   # explicit cause chaining (oparg 2)


@compile_under_instrumentation
def _bare_reraise(x):  # noqa: ANN001, ANN202
    try:
        return int(x)
    except ValueError:
        raise                     # bare re-raise (oparg 0)


@compile_under_instrumentation
def _bare_no_exc():  # noqa: ANN202
    raise  # noqa: PLE0704  (deliberately a bare raise with nothing active -> RuntimeError)


def _warm(f, *a):  # noqa: ANN001, ANN202
    try:
        f(*a)
    except BaseException:  # noqa: BLE001, S110  (warm-up call; the raises under test are expected)
        pass


def test_raise_all_forms_run_native() -> None:
    if not _native():
        pytest.skip('no native backend for this arch')

    install(threshold=1)
    try:
        for f, a in [(_raise_class, (-1,)), (_raise_instance, (-1,)),
                     (_raise_from, (0,)), (_bare_reraise, ('x',)), (_bare_no_exc, ())]:
            _warm(f, *a)
        for f in (_raise_class, _raise_instance, _raise_from, _bare_reraise, _bare_no_exc):
            assert _wait(f) == 'READY', f.__name__

        assert _raise_class(5) == 5
        with pytest.raises(ValueError):  # noqa: PT011
            _raise_class(-1)                      # class instantiated

        with pytest.raises(KeyError):
            _raise_instance(-2)                   # instance raised verbatim

        with pytest.raises(RuntimeError) as ei:   # cause chaining
            _raise_from(0)
        assert isinstance(ei.value.__cause__, ZeroDivisionError)
        assert ei.value.__suppress_context__

        assert _bare_reraise('7') == 7
        with pytest.raises(ValueError):  # noqa: PT011
            _bare_reraise('nope')                 # bare re-raise of the caught ValueError

        with pytest.raises(RuntimeError, match='No active exception'):
            _bare_no_exc()                        # bare raise, nothing active
    finally:
        shutdown()
