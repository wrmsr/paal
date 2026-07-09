"""
Exception-table groundwork tests: the parser must agree with CPython's own dis oracle, and the front-end must refuse
handler-bearing code with a precise (parsed) diagnostic while the CFG/lowering support is still being built.
"""
import dis

import pytest

from ..exceptiontable import ExceptionTableError
from ..exceptiontable import parse_exception_table
from ..frontend import UnsupportedError
from ..frontend import decode


##


def _try_except(x):  # noqa: ANN001, ANN202
    try:
        return x + 1
    except TypeError:
        return -1


def _try_finally(x):  # noqa: ANN001, ANN202
    try:
        return x + 1
    finally:
        x = None


def test_parse_matches_dis_oracle() -> None:
    for fn in (_try_except, _try_finally):
        code = fn.__code__
        assert code.co_exceptiontable  # sanity: these really do carry a table

        ours = parse_exception_table(code)
        theirs = dis._parse_exception_table(code)  # type: ignore[attr-defined]  # noqa: SLF001

        assert len(ours) == len(theirs)
        for a, b in zip(ours, theirs):
            assert (a.start, a.end, a.target, a.depth, a.lasti) == (b.start, b.end, b.target, b.depth, b.lasti)


def test_parse_empty_table() -> None:
    def f(a, b):  # noqa: ANN001, ANN202
        return a + b

    assert f.__code__.co_exceptiontable == b''
    assert parse_exception_table(f.__code__) == ()


def test_malformed_table_fails_closed() -> None:
    with pytest.raises(ExceptionTableError):
        _parse_bytes(b'\xff')  # a lone continuation byte: truncated varint


def _parse_bytes(data: bytes):  # noqa: ANN202
    # exercise the parser directly on raw bytes via a throwaway code object clone
    def f():  # noqa: ANN202
        return 1

    code = f.__code__.replace(co_exceptiontable=data)
    return parse_exception_table(code)


def test_frontend_refuses_with_handler_offsets() -> None:
    with pytest.raises(UnsupportedError) as ei:
        decode(_try_except.__code__, refuse_instrumented=False)

    assert ei.value.reason == 'exception_table'
    # the refusal names the actual handler target(s) from the parsed table, not a blanket message
    handlers = sorted({e.target for e in parse_exception_table(_try_except.__code__)})
    assert str(handlers) in ei.value.detail
