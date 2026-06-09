import sys

import pytest

from ..frontend import DecodedCode
from ..frontend import UnsupportedError
from ..frontend import decode


##


def _names(d: DecodedCode) -> list[str]:
    return [i.opinfo.name for i in d.instrs]


def test_decode_add() -> None:
    def f(a, b):
        return a + b

    d = decode(f.__code__)

    assert _names(d)[-1] == 'RETURN_VALUE'
    binops = [i for i in d.instrs if i.opinfo.name == 'BINARY_OP']
    assert len(binops) == 1
    assert binops[0].stack_depth == 2          # both operands loaded first
    assert d.instrs[-1].stack_depth == 1       # RETURN_VALUE sees one value
    assert d.stacksize >= 2


def test_decode_const_return() -> None:
    def g():
        return 'native'

    d = decode(g.__code__)

    assert _names(d) == ['LOAD_CONST', 'RETURN_VALUE']
    assert d.instrs[0].stack_depth == 0
    assert d.instrs[-1].opinfo.terminator


def test_refuse_unsupported_op() -> None:
    def f():
        x = 5
        return x

    with pytest.raises(UnsupportedError) as ei:
        decode(f.__code__)
    assert ei.value.reason == 'unsupported_op'


def test_refuse_exception_table() -> None:
    def f():
        try:
            return 1
        except ValueError:
            return 2

    assert f.__code__.co_exceptiontable
    with pytest.raises(UnsupportedError) as ei:
        decode(f.__code__)
    assert ei.value.reason == 'exception_table'


def test_refuse_when_traced() -> None:
    def f(a, b):
        return a + b

    old = sys.gettrace()
    sys.settrace(lambda *a: None)
    try:
        with pytest.raises(UnsupportedError) as ei:
            decode(f.__code__)
        assert ei.value.reason == 'instrumented'
    finally:
        sys.settrace(old)
