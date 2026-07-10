"""
Exception-table tests: the parser must agree with CPython's own dis oracle, and the front-end must build the table's
protected ranges into per-instruction handler edges (comprehensions compile; only the not-yet-supported try/except
handler opcodes still refuse).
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


def _comprehension(xs):  # noqa: ANN001, ANN202
    return [x + 1 for x in xs]


def test_frontend_builds_handler_edges_for_comprehension() -> None:
    # a comprehension carries an exception table (the hidden-variable cleanup); the front-end now decodes it, attaching
    # each protected instruction's HandlerInfo and making the handler target a block leader.
    d = decode(_comprehension.__code__, refuse_instrumented=False)

    entries = parse_exception_table(_comprehension.__code__)
    assert entries  # sanity
    e = entries[0]
    protected = [i for b in d.blocks for i in b.instrs if e.start <= i.offset < e.end]
    assert protected and all(i.handler is not None and i.handler.target == e.target for i in protected)
    assert any(b.label == f'bb{e.target}' for b in d.blocks)  # the handler is a compiled block


def test_frontend_still_refuses_try_except_handler_ops() -> None:
    # try/except needs the handler opcodes (PUSH_EXC_INFO/CHECK_EXC_MATCH/POP_EXCEPT) we don't lower yet: the refusal is
    # now an unsupported-op, not a blanket exception-table refusal.
    with pytest.raises(UnsupportedError) as ei:
        decode(_try_except.__code__, refuse_instrumented=False)
    assert ei.value.reason == 'unsupported_op'
