import dataclasses as dc


##


@dc.dataclass(frozen=True)
class Reg:
    index: int
    name: str


def reg(index: int) -> Reg:
    if index < 0 or index > 30:
        raise ValueError(f'invalid arm64 register index: {index}')

    return Reg(index, f'x{index}')


X0 = reg(0)
X1 = reg(1)
X2 = reg(2)
X3 = reg(3)
X4 = reg(4)
X5 = reg(5)
X6 = reg(6)
X7 = reg(7)
X8 = reg(8)
X9 = reg(9)
X10 = reg(10)
X11 = reg(11)
X12 = reg(12)
X13 = reg(13)
X14 = reg(14)
X15 = reg(15)
X16 = reg(16)
X17 = reg(17)
X18 = reg(18)
X19 = reg(19)
X20 = reg(20)
X21 = reg(21)
X22 = reg(22)
X23 = reg(23)
X24 = reg(24)
X25 = reg(25)
X26 = reg(26)
X27 = reg(27)
X28 = reg(28)
X29 = reg(29)
X30 = reg(30)
