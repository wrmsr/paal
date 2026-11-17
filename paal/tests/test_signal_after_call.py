"""
A signal that arrives during a call is handled when the call returns (docs/72).

ceval ends CALL, CALL_KW and CALL_FUNCTION_EX with its periodic check, so a signal raised inside a C function that
does not look for signals itself - libc's `raise` called through ctypes here; `signal.pidfd_send_signal` in CPython's
test_signal - runs its handler before the next instruction, inside whatever `try` or `with` is around the call. The
generated code looked at the eval breaker only on back-edges, and the handler ran wherever the next loop was. Each
shape here is run in the interpreter first, and the handler's view of the frame - its function, its line, its
locals - compared. (`signal.raise_signal` and `os.kill` check for signals before they return, and never showed it.)
"""
import signal
import typing as ta

import pytest

from ..testing import jit_session
from ..testing import native_backend
from ..testing import wait_jit_idle


_SRC = """
import ctypes
import signal


RAISE = getattr(ctypes.CDLL(None), 'raise')  # libc's: the signal is pending when the call returns, and not handled


class Hit(Exception):
    pass


SEEN = []
MODE = ['raise']


def handler(signum, frame):
    SEEN.append((frame.f_code.co_name, frame.f_lineno - frame.f_code.co_firstlineno, sorted(frame.f_locals)))
    if MODE[0] == 'raise':
        raise Hit(frame.f_code.co_name)
    if MODE[0] == 'rebind':
        frame.f_locals['x'] = 2.5


def tried(sig):
    try:
        RAISE(sig)
    except Hit as e:
        return ('caught', e.args)
    return 'missed'


class Swallow:
    def __enter__(self):
        return self

    def __exit__(self, tp, value, tb):
        return tp is Hit


def withed(sig):
    with Swallow():
        RAISE(sig)
        return 'missed'
    return 'swallowed'


def starred(sig):
    args = (sig,)
    try:
        RAISE(*args)
    except Hit as e:
        return ('caught', e.args)
    return 'missed'


def raiser(sig):
    RAISE(sig)
    return 'returned'


def through_python(sig):
    try:
        return raiser(sig)
    except Hit as e:
        return ('caught', e.args)


def by_keyword(sig):
    try:
        return raiser(sig=sig)
    except Hit as e:
        return ('caught', e.args)


def straight(sig):
    a = len(SEEN)
    RAISE(sig)
    b = len(SEEN)
    return (a, b)


def gen(sig, n):
    for i in range(n):
        try:
            RAISE(sig)
            yield ('missed', i)
        except Hit as e:
            yield ('caught', i, e.args)


def quiet(sig):
    x = 1.5
    RAISE(sig)
    y = x * 2.0
    return (x, y)
"""


@pytest.fixture(autouse=True)
def _native():  # noqa: ANN202
    if not native_backend():
        pytest.skip('no native backend for this arch')
    if not hasattr(signal, 'SIGUSR1'):
        pytest.skip('no SIGUSR1 on this platform')


@pytest.fixture
def ns() -> ta.Iterator[dict]:
    d: dict = {}
    exec(compile(_SRC, '<signal_after_call>', 'exec'), d)  # noqa: S102
    old = signal.signal(signal.SIGUSR1, d['handler'])
    try:
        yield d
    finally:
        signal.signal(signal.SIGUSR1, old)


def _run(ns: dict, name: str, *args: ta.Any) -> tuple[ta.Any, list]:
    ns['SEEN'].clear()
    out = ns[name](signal.SIGUSR1, *args)
    if name == 'gen':
        out = list(out)
    return out, list(ns['SEEN'])


@pytest.mark.parametrize('name', ['tried', 'withed', 'starred', 'through_python', 'by_keyword'])
def test_the_handler_runs_at_the_call(ns: dict, name: str) -> None:
    want = _run(ns, name)
    assert want[0] not in ('missed', 'returned') and len(want[1]) == 1
    with jit_session(threshold=1, specialize=True):
        for _ in range(300):
            assert _run(ns, name) == want
        wait_jit_idle()
        for _ in range(50):
            assert _run(ns, name) == want


def test_in_a_generator(ns: dict) -> None:
    want = _run(ns, 'gen', 3)
    assert [w[0] for w in want[0]] == ['caught'] * 3
    with jit_session(threshold=1, specialize=True):
        for _ in range(200):
            assert _run(ns, 'gen', 3) == want
        wait_jit_idle()
        for _ in range(50):
            assert _run(ns, 'gen', 3) == want


def test_in_straight_line_code_the_handler_has_run_by_the_next_statement(ns: dict) -> None:
    ns['MODE'][0] = 'quiet'
    want = _run(ns, 'straight')
    assert want[0] == (0, 1)
    with jit_session(threshold=1, specialize=True):
        for _ in range(300):
            assert _run(ns, 'straight') == want
        wait_jit_idle()
        for _ in range(50):
            assert _run(ns, 'straight') == want


@pytest.mark.parametrize('mode', ['quiet', 'rebind'])
def test_a_handler_that_returns_sees_the_frame_and_may_rebind_a_local(ns: dict, mode: str) -> None:
    ns['MODE'][0] = mode
    want = _run(ns, 'quiet')
    assert want[0] == ((2.5, 5.0) if mode == 'rebind' else (1.5, 3.0))
    with jit_session(threshold=1, specialize=True):
        for _ in range(300):
            assert _run(ns, 'quiet') == want
        wait_jit_idle()
        for _ in range(50):
            assert _run(ns, 'quiet') == want
