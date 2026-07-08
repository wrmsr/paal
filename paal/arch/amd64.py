import dataclasses as dc
import typing as ta

from .._utils import check


##


@dc.dataclass(frozen=True)
class Reg:
    index: int
    name: str


_REG_NAMES: ta.Final = (
    'rax',
    'rcx',
    'rdx',
    'rbx',
    'rsp',
    'rbp',
    'rsi',
    'rdi',
    'r8',
    'r9',
    'r10',
    'r11',
    'r12',
    'r13',
    'r14',
    'r15',
)


def reg(index: int) -> Reg:
    check.arg(0 <= index <= 15, lambda: f'invalid amd64 register index: {index}')

    return Reg(index, _REG_NAMES[index])


##


class Consts:
    RAX: ta.Final = reg(0)
    RCX: ta.Final = reg(1)
    RDX: ta.Final = reg(2)
    RBX: ta.Final = reg(3)
    RSP: ta.Final = reg(4)
    RBP: ta.Final = reg(5)
    RSI: ta.Final = reg(6)
    RDI: ta.Final = reg(7)
    R8: ta.Final = reg(8)
    R9: ta.Final = reg(9)
    R10: ta.Final = reg(10)
    R11: ta.Final = reg(11)
    R12: ta.Final = reg(12)
    R13: ta.Final = reg(13)
    R14: ta.Final = reg(14)
    R15: ta.Final = reg(15)
