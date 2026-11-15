"""
The line a finished frame reports, when an exception left it through cleanup handlers (docs/67, fixed in docs/70).

CPython's test_exceptions (PEP626Tests: test_lineno_after_with, test_lineno_in_named_except) reads f_lineno off
the frames of a traceback after the call is over. `with`, `except ... as e:` and `finally` end in a cleanup handler
that re-raises with `RERAISE 1`: it puts frame->instr_ptr back to the `lasti` the handler was given - the
instruction that raised - and unwinds on. Around that handler there is usually another (the one that pops the
handled exception), which wants a `lasti` too, and ceval gives it where the frame now says it is: the original
fault is carried outward, and the frame is left at the line that raised.

The shared lowering's landing pad gave the outer handler the inner RERAISE's own offset. The outer RERAISE then
restored *that*, and the frame was left in the cleanup: at the `with` line, or at an instruction with no line
(None). The traceback's own line numbers were right; this is what the frame object says afterwards. Under either
engine, at either tier; it showed in a soak only when those small functions, called once a round, happened to be
compiled by the round that checked them.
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


def _nested_with() -> None:
    with _Noop():
        with _Noop():
            1 / 0  # noqa: B018


def _in_finally() -> None:
    try:
        try:
            1 / 0  # noqa: B018
        finally:
            pass
    finally:
        pass


def _named_except_in_with() -> None:
    with _Noop():
        try:
            1 / 0  # noqa: B018
        except ZeroDivisionError as ex:  # noqa: F841
            x = None
            x.missing  # type: ignore[attr-defined]  # noqa: B018


def _lines(f: ta.Callable[[], None]) -> tuple[tuple[int | None, int], ...]:
    # (as test_exceptions' lineno_after_raise has it - and each traceback entry's own line beside the frame's)
    try:
        f()
    except Exception as ex:  # noqa: BLE001
        t = ex.__traceback__
    out: list[tuple[int | None, int]] = []
    t = t.tb_next if t is not None else None
    while t is not None:
        frame = t.tb_frame
        first = frame.f_code.co_firstlineno
        out.append((None if frame.f_lineno is None else frame.f_lineno - first, t.tb_lineno - first))
        t = t.tb_next
    return tuple(out)


@pytest.mark.parametrize('fn', [_after_with, _in_named_except, _nested_with, _in_finally, _named_except_in_with])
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
