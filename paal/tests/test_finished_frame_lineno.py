"""
The line a finished frame reports, when an exception left it through a `with` block or a named `except` (docs/67).

CPython's test_exceptions (PEP626Tests: test_lineno_after_with, test_lineno_in_named_except) reads f_lineno off
the frames of a traceback after the call is over. The interpreter leaves the frame at the cleanup instruction the
exception went out through - the `with`'s, or the one that unbinds the `except ... as` name - whose line is the
block's. Compiled code leaves it at the instruction that raised (a line early), or at one with no line at all
(None). The traceback's own line numbers are right; this is what the frame object says afterwards.

Under either engine, at either tier - it is the shared lowering's. It shows in a soak only when those two small
functions, called once a round, happen to be compiled by the round that checks them.
"""
import typing as ta

import pytest

from ..testing import jit_session
from ..testing import native_backend
from ..testing import wait_compiled
from ..testing import wait_jit_idle


class _Noop:
    def __enter__(self) -> ta.Self:
        return self

    def __exit__(self, *args: object) -> None:
        pass


def _after_with() -> None:
    with _Noop():
        1 / 0  # noqa: B018


def _in_named_except() -> None:
    try:
        1 / 0  # noqa: B018
    except Exception as ex:  # noqa: BLE001, F841
        1 / 0  # noqa: B018


def _lines(f: ta.Callable[[], None]) -> tuple[int | None, ...]:
    # (as test_exceptions' lineno_after_raise has it)
    try:
        f()
    except Exception as ex:  # noqa: BLE001
        t = ex.__traceback__
    out: list[int | None] = []
    t = t.tb_next if t is not None else None
    while t is not None:
        frame = t.tb_frame
        out.append(None if frame.f_lineno is None else frame.f_lineno - frame.f_code.co_firstlineno)
        t = t.tb_next
    return tuple(out)


@pytest.mark.xfail(
    reason='a finished frame is left at the raising instruction, not at the cleanup the exception left through',
    strict=True,
)
@pytest.mark.parametrize('fn', [_after_with, _in_named_except])
def test_a_finished_frame_reports_the_line_the_interpreter_does(fn: ta.Callable[[], None]) -> None:
    if not native_backend():
        pytest.skip('no native backend for this arch')
    want = _lines(fn)
    with jit_session(threshold=1):
        for _ in range(3):
            _lines(fn)
        assert wait_compiled(fn) == 'READY'
        # (past the calls another engine may still hand to the interpreter part-way: those report its lines)
        for _ in range(3):
            for _ in range(40):
                _lines(fn)
            assert wait_jit_idle()
        assert _lines(fn) == want
