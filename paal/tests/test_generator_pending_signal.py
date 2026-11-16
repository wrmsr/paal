"""
A signal pending at a compiled generator's resume is raised inside it (docs/65, 71).

ceval's RESUME after a yield looks at the eval breaker before the generator's next instruction: a SIGINT that arrived
while the generator was suspended is a KeyboardInterrupt at its `yield`, which its own `except` can catch. The
generated code has no check at its resume points, and the signal used to arrive after the generator had gone on and
returned - at whatever the interpreter ran next (CPython's test_raise_and_yield_from died of it under the soak). With
anything pending the runtime now hands that resume to the interpreter.
"""
import signal

import pytest

from .. import get_compiled_metadata
from ..api import get_default_engine
from ..testing import jit_session
from ..testing import native_backend
from ..testing import wait_jit_idle


_testcapi = pytest.importorskip('_testcapi')


def _inner():
    try:
        yield
    except KeyboardInterrupt:
        return 'PASSED'
    else:
        return 'FAILED'


def _outer():
    return (yield from _inner())


def _plain():
    try:
        yield 1
    except KeyboardInterrupt:
        yield 'caught'
    yield 'missed'


def _drain_once() -> None:
    g = _outer()
    g.send(None)
    try:
        g.send(None)
    except StopIteration:
        pass
    p = _plain()
    next(p)
    next(p)


@pytest.fixture(autouse=True)
def _native():  # noqa: ANN202
    if not native_backend():
        pytest.skip('no native backend for this arch')
    if signal.getsignal(signal.SIGINT) is not signal.default_int_handler:
        pytest.skip('SIGINT is not KeyboardInterrupt here')


def _compiled() -> None:
    for _ in range(400):
        _drain_once()
    wait_jit_idle()
    for _ in range(100):
        _drain_once()
    wait_jit_idle()
    if get_default_engine() is None:
        for fn in (_inner, _outer, _plain):
            md = get_compiled_metadata(fn)
            assert md is not None, fn


def test_a_signal_pending_at_send_is_raised_inside_a_yield_from() -> None:
    with jit_session(threshold=1, specialize=True):
        _compiled()
        for _ in range(20):
            gen = _outer()
            gen.send(None)
            try:
                _testcapi.raise_SIGINT_then_send_None(gen)
            except BaseException as e:  # noqa: BLE001
                exc = e
            else:
                raise AssertionError('the generator did not finish')
            assert type(exc) is StopIteration
            assert exc.value == 'PASSED'


def test_a_signal_pending_at_send_is_raised_at_the_yield() -> None:
    with jit_session(threshold=1, specialize=True):
        _compiled()
        for _ in range(20):
            gen = _plain()
            assert next(gen) == 1
            assert _testcapi.raise_SIGINT_then_send_None(gen) == 'caught'
            assert next(gen) == 'missed'
