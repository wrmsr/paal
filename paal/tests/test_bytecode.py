import dis

from ..bytecode import AddPlan
from ..bytecode import ConstReturnPlan
from ..bytecode import PlanFailure
from ..bytecode import match_add
from ..bytecode import match_plan
from ..bytecode import plan_instructions


##


def _instr(opname: str, arg: int | None = None, argval=None, argrepr: str = '') -> dis.Instruction:
    return dis.Instruction(
        opname,
        dis.opmap.get(opname, 0),
        arg,
        argval,
        argrepr,
        0,
        0,
        True,  # FIXME: start_line?
        None,
    )


##


def test_match_const_return() -> None:
    def f():
        return 'native'

    assert match_plan(f.__code__) == ConstReturnPlan(0)


def test_match_add() -> None:
    def f(a, b):
        return a + b

    assert match_plan(f.__code__) == AddPlan(0, 1)


def test_match_add_explicit_load_fast() -> None:
    assert match_add([
        _instr('LOAD_FAST', 0, 'a', 'a'),
        _instr('LOAD_FAST', 1, 'b', 'b'),
        _instr('BINARY_OP', 0, 0, '+'),
        _instr('RETURN_VALUE'),
    ]) == AddPlan(0, 1)


def test_match_add_explicit_load_fast_borrow() -> None:
    assert match_add([
        _instr('LOAD_FAST_BORROW', 0, 'a', 'a'),
        _instr('LOAD_FAST_BORROW', 1, 'b', 'b'),
        _instr('BINARY_OP', 0, 0, '+'),
        _instr('RETURN_VALUE'),
    ]) == AddPlan(0, 1)


def test_reject_add_reversed_loads() -> None:
    instrs = [
        _instr('LOAD_FAST_BORROW', 1, 'b', 'b'),
        _instr('LOAD_FAST_BORROW', 0, 'a', 'a'),
        _instr('BINARY_OP', 0, 0, '+'),
        _instr('RETURN_VALUE'),
    ]

    assert match_add(instrs) is None
    assert plan_instructions(instrs) == PlanFailure(
        'unsupported_loads',
        'binary add did not use supported local-load shape',
    )


def test_reject_identity() -> None:
    def f(a):
        return a

    assert match_plan(f.__code__) is None


def test_reject_subtract() -> None:
    def f(a, b):
        return a - b

    assert match_plan(f.__code__) is None


def test_reject_subtract_reason() -> None:
    assert plan_instructions([
        _instr('LOAD_FAST_BORROW', 0, 'a', 'a'),
        _instr('LOAD_FAST_BORROW', 1, 'b', 'b'),
        _instr('BINARY_OP', 10, 10, '-'),
        _instr('RETURN_VALUE'),
    ]) == PlanFailure(
        'unsupported_binary_op',
        "unsupported BINARY_OP '-'",
    )
