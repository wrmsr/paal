"""arm64 registers - the translation of qbe's ``arm64/all.h``."""
from ...ir.check import check
from ...ir.types import TMP0


##
# Registers (qbe enum Arm64Reg).


R0 = 1
R1 = 2
R2 = 3
R3 = 4
R4 = 5
R5 = 6
R6 = 7
R7 = 8
R8 = 9
R9 = 10
R10 = 11
R11 = 12
R12 = 13
R13 = 14
R14 = 15
R15 = 16
IP0 = 17
IP1 = 18
R18 = 19
R19 = 20
R20 = 21
R21 = 22
R22 = 23
R23 = 24
R24 = 25
R25 = 26
R26 = 27
R27 = 28
R28 = 29
FP = 30
LR = 31
SP = 32

V0 = 33
V1 = 34
V2 = 35
V3 = 36
V4 = 37
V5 = 38
V6 = 39
V7 = 40
V8 = 41
V9 = 42
V10 = 43
V11 = 44
V12 = 45
V13 = 46
V14 = 47
V15 = 48
V16 = 49
V17 = 50
V18 = 51
V19 = 52
V20 = 53
V21 = 54
V22 = 55
V23 = 56
V24 = 57
V25 = 58
V26 = 59
V27 = 60
V28 = 61
V29 = 62
V30 = 63
# V31 reserved (see arm64/emit.py)

NFPR = V30 - V0 + 1
NGPR = SP - R0 + 1
NGPS = R18 - R0 + 1 + 1  # + LR
NFPS = (V7 - V0 + 1) + (V30 - V16 + 1)
NCLR = (R28 - R19 + 1) + (V15 - V8 + 1)


def _check_regs() -> None:
    check(V30 < TMP0)  # MAKESURE(reg_not_tmp)


_check_regs()
