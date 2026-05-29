import dataclasses as dc
import typing as ta

from .._utils import check


##


@dc.dataclass(frozen=True)
class Reg:
    index: int
    name: str


def reg(index: int) -> Reg:
    check.arg(0 <= index <= 30, lambda: ValueError(f'invalid arm64 register index: {index}'))

    return Reg(index, f'x{index}')


##


class Consts:
    X0: ta.Final = reg(0)
    X1: ta.Final = reg(1)
    X2: ta.Final = reg(2)
    X3: ta.Final = reg(3)
    X4: ta.Final = reg(4)
    X5: ta.Final = reg(5)
    X6: ta.Final = reg(6)
    X7: ta.Final = reg(7)
    X8: ta.Final = reg(8)
    X9: ta.Final = reg(9)
    X10: ta.Final = reg(10)
    X11: ta.Final = reg(11)
    X12: ta.Final = reg(12)
    X13: ta.Final = reg(13)
    X14: ta.Final = reg(14)
    X15: ta.Final = reg(15)
    X16: ta.Final = reg(16)
    X17: ta.Final = reg(17)
    X18: ta.Final = reg(18)
    X19: ta.Final = reg(19)
    X20: ta.Final = reg(20)
    X21: ta.Final = reg(21)
    X22: ta.Final = reg(22)
    X23: ta.Final = reg(23)
    X24: ta.Final = reg(24)
    X25: ta.Final = reg(25)
    X26: ta.Final = reg(26)
    X27: ta.Final = reg(27)
    X28: ta.Final = reg(28)
    X29: ta.Final = reg(29)
    X30: ta.Final = reg(30)
