"""
arm64 registers. Width views are distinct objects with their honest names (X0 is not W0), and SP/XZR are distinct
objects even though both encode as register number 31 - each instruction field declares which of the two it accepts,
making the classic encoding confusion unrepresentable.
"""
import enum
import typing as ta

from ....utils import dataclasses as dc
from ....utils.enum import Enum


##


class Arm64RegisterKind(Enum):
    X = enum.auto()    # 64-bit general-purpose (x0..x30)
    W = enum.auto()    # 32-bit general-purpose (w0..w30)
    SP = enum.auto()   # 64-bit stack pointer (encodes as 31)
    WSP = enum.auto()  # 32-bit stack pointer view (encodes as 31)
    XZR = enum.auto()  # 64-bit zero register (encodes as 31)
    WZR = enum.auto()  # 32-bit zero register (encodes as 31)
    S = enum.auto()    # 32-bit scalar fp view (s0..s31)
    D = enum.auto()    # 64-bit scalar fp view (d0..d31)
    Q = enum.auto()    # 128-bit vector view (q0..q31)


@dc.dataclass(frozen=True, slots=True)
@dc.class_options(no_gc=True, unboxed='auto')
class Arm64Register:
    name: str
    kind: Arm64RegisterKind
    index: int

    def __repr__(self) -> str:
        return f'<{self.name}>'


##


class Arm64Registers:
    """All arm64 register constants, as a mixin so they are reachable through assembler instances."""

    X0: ta.Final = Arm64Register('x0', Arm64RegisterKind.X, 0)
    X1: ta.Final = Arm64Register('x1', Arm64RegisterKind.X, 1)
    X2: ta.Final = Arm64Register('x2', Arm64RegisterKind.X, 2)
    X3: ta.Final = Arm64Register('x3', Arm64RegisterKind.X, 3)
    X4: ta.Final = Arm64Register('x4', Arm64RegisterKind.X, 4)
    X5: ta.Final = Arm64Register('x5', Arm64RegisterKind.X, 5)
    X6: ta.Final = Arm64Register('x6', Arm64RegisterKind.X, 6)
    X7: ta.Final = Arm64Register('x7', Arm64RegisterKind.X, 7)
    X8: ta.Final = Arm64Register('x8', Arm64RegisterKind.X, 8)
    X9: ta.Final = Arm64Register('x9', Arm64RegisterKind.X, 9)
    X10: ta.Final = Arm64Register('x10', Arm64RegisterKind.X, 10)
    X11: ta.Final = Arm64Register('x11', Arm64RegisterKind.X, 11)
    X12: ta.Final = Arm64Register('x12', Arm64RegisterKind.X, 12)
    X13: ta.Final = Arm64Register('x13', Arm64RegisterKind.X, 13)
    X14: ta.Final = Arm64Register('x14', Arm64RegisterKind.X, 14)
    X15: ta.Final = Arm64Register('x15', Arm64RegisterKind.X, 15)
    X16: ta.Final = Arm64Register('x16', Arm64RegisterKind.X, 16)
    X17: ta.Final = Arm64Register('x17', Arm64RegisterKind.X, 17)
    X18: ta.Final = Arm64Register('x18', Arm64RegisterKind.X, 18)
    X19: ta.Final = Arm64Register('x19', Arm64RegisterKind.X, 19)
    X20: ta.Final = Arm64Register('x20', Arm64RegisterKind.X, 20)
    X21: ta.Final = Arm64Register('x21', Arm64RegisterKind.X, 21)
    X22: ta.Final = Arm64Register('x22', Arm64RegisterKind.X, 22)
    X23: ta.Final = Arm64Register('x23', Arm64RegisterKind.X, 23)
    X24: ta.Final = Arm64Register('x24', Arm64RegisterKind.X, 24)
    X25: ta.Final = Arm64Register('x25', Arm64RegisterKind.X, 25)
    X26: ta.Final = Arm64Register('x26', Arm64RegisterKind.X, 26)
    X27: ta.Final = Arm64Register('x27', Arm64RegisterKind.X, 27)
    X28: ta.Final = Arm64Register('x28', Arm64RegisterKind.X, 28)
    X29: ta.Final = Arm64Register('x29', Arm64RegisterKind.X, 29)
    X30: ta.Final = Arm64Register('x30', Arm64RegisterKind.X, 30)

    W0: ta.Final = Arm64Register('w0', Arm64RegisterKind.W, 0)
    W1: ta.Final = Arm64Register('w1', Arm64RegisterKind.W, 1)
    W2: ta.Final = Arm64Register('w2', Arm64RegisterKind.W, 2)
    W3: ta.Final = Arm64Register('w3', Arm64RegisterKind.W, 3)
    W4: ta.Final = Arm64Register('w4', Arm64RegisterKind.W, 4)
    W5: ta.Final = Arm64Register('w5', Arm64RegisterKind.W, 5)
    W6: ta.Final = Arm64Register('w6', Arm64RegisterKind.W, 6)
    W7: ta.Final = Arm64Register('w7', Arm64RegisterKind.W, 7)
    W8: ta.Final = Arm64Register('w8', Arm64RegisterKind.W, 8)
    W9: ta.Final = Arm64Register('w9', Arm64RegisterKind.W, 9)
    W10: ta.Final = Arm64Register('w10', Arm64RegisterKind.W, 10)
    W11: ta.Final = Arm64Register('w11', Arm64RegisterKind.W, 11)
    W12: ta.Final = Arm64Register('w12', Arm64RegisterKind.W, 12)
    W13: ta.Final = Arm64Register('w13', Arm64RegisterKind.W, 13)
    W14: ta.Final = Arm64Register('w14', Arm64RegisterKind.W, 14)
    W15: ta.Final = Arm64Register('w15', Arm64RegisterKind.W, 15)
    W16: ta.Final = Arm64Register('w16', Arm64RegisterKind.W, 16)
    W17: ta.Final = Arm64Register('w17', Arm64RegisterKind.W, 17)
    W18: ta.Final = Arm64Register('w18', Arm64RegisterKind.W, 18)
    W19: ta.Final = Arm64Register('w19', Arm64RegisterKind.W, 19)
    W20: ta.Final = Arm64Register('w20', Arm64RegisterKind.W, 20)
    W21: ta.Final = Arm64Register('w21', Arm64RegisterKind.W, 21)
    W22: ta.Final = Arm64Register('w22', Arm64RegisterKind.W, 22)
    W23: ta.Final = Arm64Register('w23', Arm64RegisterKind.W, 23)
    W24: ta.Final = Arm64Register('w24', Arm64RegisterKind.W, 24)
    W25: ta.Final = Arm64Register('w25', Arm64RegisterKind.W, 25)
    W26: ta.Final = Arm64Register('w26', Arm64RegisterKind.W, 26)
    W27: ta.Final = Arm64Register('w27', Arm64RegisterKind.W, 27)
    W28: ta.Final = Arm64Register('w28', Arm64RegisterKind.W, 28)
    W29: ta.Final = Arm64Register('w29', Arm64RegisterKind.W, 29)
    W30: ta.Final = Arm64Register('w30', Arm64RegisterKind.W, 30)

    SP: ta.Final = Arm64Register('sp', Arm64RegisterKind.SP, 31)
    WSP: ta.Final = Arm64Register('wsp', Arm64RegisterKind.WSP, 31)
    XZR: ta.Final = Arm64Register('xzr', Arm64RegisterKind.XZR, 31)
    WZR: ta.Final = Arm64Register('wzr', Arm64RegisterKind.WZR, 31)

    S0: ta.Final = Arm64Register('s0', Arm64RegisterKind.S, 0)
    S1: ta.Final = Arm64Register('s1', Arm64RegisterKind.S, 1)
    S2: ta.Final = Arm64Register('s2', Arm64RegisterKind.S, 2)
    S3: ta.Final = Arm64Register('s3', Arm64RegisterKind.S, 3)
    S4: ta.Final = Arm64Register('s4', Arm64RegisterKind.S, 4)
    S5: ta.Final = Arm64Register('s5', Arm64RegisterKind.S, 5)
    S6: ta.Final = Arm64Register('s6', Arm64RegisterKind.S, 6)
    S7: ta.Final = Arm64Register('s7', Arm64RegisterKind.S, 7)
    S8: ta.Final = Arm64Register('s8', Arm64RegisterKind.S, 8)
    S9: ta.Final = Arm64Register('s9', Arm64RegisterKind.S, 9)
    S10: ta.Final = Arm64Register('s10', Arm64RegisterKind.S, 10)
    S11: ta.Final = Arm64Register('s11', Arm64RegisterKind.S, 11)
    S12: ta.Final = Arm64Register('s12', Arm64RegisterKind.S, 12)
    S13: ta.Final = Arm64Register('s13', Arm64RegisterKind.S, 13)
    S14: ta.Final = Arm64Register('s14', Arm64RegisterKind.S, 14)
    S15: ta.Final = Arm64Register('s15', Arm64RegisterKind.S, 15)
    S16: ta.Final = Arm64Register('s16', Arm64RegisterKind.S, 16)
    S17: ta.Final = Arm64Register('s17', Arm64RegisterKind.S, 17)
    S18: ta.Final = Arm64Register('s18', Arm64RegisterKind.S, 18)
    S19: ta.Final = Arm64Register('s19', Arm64RegisterKind.S, 19)
    S20: ta.Final = Arm64Register('s20', Arm64RegisterKind.S, 20)
    S21: ta.Final = Arm64Register('s21', Arm64RegisterKind.S, 21)
    S22: ta.Final = Arm64Register('s22', Arm64RegisterKind.S, 22)
    S23: ta.Final = Arm64Register('s23', Arm64RegisterKind.S, 23)
    S24: ta.Final = Arm64Register('s24', Arm64RegisterKind.S, 24)
    S25: ta.Final = Arm64Register('s25', Arm64RegisterKind.S, 25)
    S26: ta.Final = Arm64Register('s26', Arm64RegisterKind.S, 26)
    S27: ta.Final = Arm64Register('s27', Arm64RegisterKind.S, 27)
    S28: ta.Final = Arm64Register('s28', Arm64RegisterKind.S, 28)
    S29: ta.Final = Arm64Register('s29', Arm64RegisterKind.S, 29)
    S30: ta.Final = Arm64Register('s30', Arm64RegisterKind.S, 30)
    S31: ta.Final = Arm64Register('s31', Arm64RegisterKind.S, 31)

    D0: ta.Final = Arm64Register('d0', Arm64RegisterKind.D, 0)
    D1: ta.Final = Arm64Register('d1', Arm64RegisterKind.D, 1)
    D2: ta.Final = Arm64Register('d2', Arm64RegisterKind.D, 2)
    D3: ta.Final = Arm64Register('d3', Arm64RegisterKind.D, 3)
    D4: ta.Final = Arm64Register('d4', Arm64RegisterKind.D, 4)
    D5: ta.Final = Arm64Register('d5', Arm64RegisterKind.D, 5)
    D6: ta.Final = Arm64Register('d6', Arm64RegisterKind.D, 6)
    D7: ta.Final = Arm64Register('d7', Arm64RegisterKind.D, 7)
    D8: ta.Final = Arm64Register('d8', Arm64RegisterKind.D, 8)
    D9: ta.Final = Arm64Register('d9', Arm64RegisterKind.D, 9)
    D10: ta.Final = Arm64Register('d10', Arm64RegisterKind.D, 10)
    D11: ta.Final = Arm64Register('d11', Arm64RegisterKind.D, 11)
    D12: ta.Final = Arm64Register('d12', Arm64RegisterKind.D, 12)
    D13: ta.Final = Arm64Register('d13', Arm64RegisterKind.D, 13)
    D14: ta.Final = Arm64Register('d14', Arm64RegisterKind.D, 14)
    D15: ta.Final = Arm64Register('d15', Arm64RegisterKind.D, 15)
    D16: ta.Final = Arm64Register('d16', Arm64RegisterKind.D, 16)
    D17: ta.Final = Arm64Register('d17', Arm64RegisterKind.D, 17)
    D18: ta.Final = Arm64Register('d18', Arm64RegisterKind.D, 18)
    D19: ta.Final = Arm64Register('d19', Arm64RegisterKind.D, 19)
    D20: ta.Final = Arm64Register('d20', Arm64RegisterKind.D, 20)
    D21: ta.Final = Arm64Register('d21', Arm64RegisterKind.D, 21)
    D22: ta.Final = Arm64Register('d22', Arm64RegisterKind.D, 22)
    D23: ta.Final = Arm64Register('d23', Arm64RegisterKind.D, 23)
    D24: ta.Final = Arm64Register('d24', Arm64RegisterKind.D, 24)
    D25: ta.Final = Arm64Register('d25', Arm64RegisterKind.D, 25)
    D26: ta.Final = Arm64Register('d26', Arm64RegisterKind.D, 26)
    D27: ta.Final = Arm64Register('d27', Arm64RegisterKind.D, 27)
    D28: ta.Final = Arm64Register('d28', Arm64RegisterKind.D, 28)
    D29: ta.Final = Arm64Register('d29', Arm64RegisterKind.D, 29)
    D30: ta.Final = Arm64Register('d30', Arm64RegisterKind.D, 30)
    D31: ta.Final = Arm64Register('d31', Arm64RegisterKind.D, 31)

    Q0: ta.Final = Arm64Register('q0', Arm64RegisterKind.Q, 0)
    Q1: ta.Final = Arm64Register('q1', Arm64RegisterKind.Q, 1)
    Q2: ta.Final = Arm64Register('q2', Arm64RegisterKind.Q, 2)
    Q3: ta.Final = Arm64Register('q3', Arm64RegisterKind.Q, 3)
    Q4: ta.Final = Arm64Register('q4', Arm64RegisterKind.Q, 4)
    Q5: ta.Final = Arm64Register('q5', Arm64RegisterKind.Q, 5)
    Q6: ta.Final = Arm64Register('q6', Arm64RegisterKind.Q, 6)
    Q7: ta.Final = Arm64Register('q7', Arm64RegisterKind.Q, 7)
    Q8: ta.Final = Arm64Register('q8', Arm64RegisterKind.Q, 8)
    Q9: ta.Final = Arm64Register('q9', Arm64RegisterKind.Q, 9)
    Q10: ta.Final = Arm64Register('q10', Arm64RegisterKind.Q, 10)
    Q11: ta.Final = Arm64Register('q11', Arm64RegisterKind.Q, 11)
    Q12: ta.Final = Arm64Register('q12', Arm64RegisterKind.Q, 12)
    Q13: ta.Final = Arm64Register('q13', Arm64RegisterKind.Q, 13)
    Q14: ta.Final = Arm64Register('q14', Arm64RegisterKind.Q, 14)
    Q15: ta.Final = Arm64Register('q15', Arm64RegisterKind.Q, 15)
    Q16: ta.Final = Arm64Register('q16', Arm64RegisterKind.Q, 16)
    Q17: ta.Final = Arm64Register('q17', Arm64RegisterKind.Q, 17)
    Q18: ta.Final = Arm64Register('q18', Arm64RegisterKind.Q, 18)
    Q19: ta.Final = Arm64Register('q19', Arm64RegisterKind.Q, 19)
    Q20: ta.Final = Arm64Register('q20', Arm64RegisterKind.Q, 20)
    Q21: ta.Final = Arm64Register('q21', Arm64RegisterKind.Q, 21)
    Q22: ta.Final = Arm64Register('q22', Arm64RegisterKind.Q, 22)
    Q23: ta.Final = Arm64Register('q23', Arm64RegisterKind.Q, 23)
    Q24: ta.Final = Arm64Register('q24', Arm64RegisterKind.Q, 24)
    Q25: ta.Final = Arm64Register('q25', Arm64RegisterKind.Q, 25)
    Q26: ta.Final = Arm64Register('q26', Arm64RegisterKind.Q, 26)
    Q27: ta.Final = Arm64Register('q27', Arm64RegisterKind.Q, 27)
    Q28: ta.Final = Arm64Register('q28', Arm64RegisterKind.Q, 28)
    Q29: ta.Final = Arm64Register('q29', Arm64RegisterKind.Q, 29)
    Q30: ta.Final = Arm64Register('q30', Arm64RegisterKind.Q, 30)
    Q31: ta.Final = Arm64Register('q31', Arm64RegisterKind.Q, 31)

##


def _build_register_table() -> ta.Mapping[tuple[Arm64RegisterKind, int], Arm64Register]:
    return frozendict({
        (r.kind, r.index): r
        for r in vars(Arm64Registers).values()
        if isinstance(r, Arm64Register)
    })


_REGISTERS_BY_KIND_AND_INDEX: ta.Mapping[tuple[Arm64RegisterKind, int], Arm64Register] = _build_register_table()


def find_register(kind: Arm64RegisterKind, index: int) -> Arm64Register:
    return _REGISTERS_BY_KIND_AND_INDEX[(kind, index)]
