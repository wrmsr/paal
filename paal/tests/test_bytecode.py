from ..bytecode import AddPlan
from ..bytecode import ConstReturnPlan
from ..bytecode import match_plan


##


def test_match_const_return() -> None:
    def f():
        return 'native'

    assert match_plan(f.__code__) == ConstReturnPlan(0)


def test_match_add() -> None:
    def f(a, b):
        return a + b

    assert match_plan(f.__code__) == AddPlan(0, 1)


def test_reject_identity() -> None:
    def f(a):
        return a

    assert match_plan(f.__code__) is None


def test_reject_subtract() -> None:
    def f(a, b):
        return a - b

    assert match_plan(f.__code__) is None
