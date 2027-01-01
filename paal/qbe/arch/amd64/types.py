"""amd64 registers and op info - the translation of qbe's ``amd64/all.h``."""
from ....utils import dataclasses as dc
from ...ir.check import check
from ...ir.types import TMP0


##
# Registers (qbe enum Amd64Reg).


RAX = 1  # caller-save
RCX = 2  # caller-save
RDX = 3  # caller-save
RSI = 4  # caller-save on sysv, callee-save on win
RDI = 5  # caller-save on sysv, callee-save on win
R8 = 6  # caller-save
R9 = 7  # caller-save
R10 = 8  # caller-save
R11 = 9  # caller-save

RBX = 10  # callee-save
R12 = 11
R13 = 12
R14 = 13
R15 = 14

RBP = 15  # globally live
RSP = 16

XMM0 = 17  # sse
XMM1 = 18
XMM2 = 19
XMM3 = 20
XMM4 = 21
XMM5 = 22
XMM6 = 23
XMM7 = 24
XMM8 = 25
XMM9 = 26
XMM10 = 27
XMM11 = 28
XMM12 = 29
XMM13 = 30
XMM14 = 31
XMM15 = 32

NFPR = XMM14 - XMM0 + 1  # reserve XMM15
NGPR = RSP - RAX + 1
NFPS = NFPR
NFPS_WIN = XMM5 - XMM0 + 1  # XMM0..XMM5 volatile; XMM6..XMM15 callee-saved on Win64

NGPS_SYSV = R11 - RAX + 1
NCLR_SYSV = R15 - RBX + 1

NGPS_WIN = R11 - RAX + 1 - 2  # -2 for RSI/RDI
NCLR_WIN = R15 - RBX + 1 + 2  # +2 for RSI/RDI


def _check_regs() -> None:
    check(XMM15 < TMP0)  # MAKESURE(reg_not_tmp)


_check_regs()


##
# Per-op amd64 info (qbe struct Amd64Op).


@dc.dataclass(frozen=True, slots=True)
class Amd64Op:
    nmem: int = 0
    zflag: int = 0
    lflag: int = 0
