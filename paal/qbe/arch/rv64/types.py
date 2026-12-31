"""rv64 registers - the translation of qbe's ``rv64/all.h``."""
from ...ir.check import check
from ...ir.types import TMP0


##
# Registers (qbe enum Rv64Reg).


# caller-save
T0 = 1
T1 = 2
T2 = 3
T3 = 4
T4 = 5
T5 = 6
A0 = 7
A1 = 8
A2 = 9
A3 = 10
A4 = 11
A5 = 12
A6 = 13
A7 = 14

# callee-save
S1 = 15
S2 = 16
S3 = 17
S4 = 18
S5 = 19
S6 = 20
S7 = 21
S8 = 22
S9 = 23
S10 = 24
S11 = 25

# globally live
FP = 26
SP = 27
GP = 28
TP = 29
RA = 30

# FP caller-save
FT0 = 31
FT1 = 32
FT2 = 33
FT3 = 34
FT4 = 35
FT5 = 36
FT6 = 37
FT7 = 38
FT8 = 39
FT9 = 40
FT10 = 41
FA0 = 42
FA1 = 43
FA2 = 44
FA3 = 45
FA4 = 46
FA5 = 47
FA6 = 48
FA7 = 49

# FP callee-save
FS0 = 50
FS1 = 51
FS2 = 52
FS3 = 53
FS4 = 54
FS5 = 55
FS6 = 56
FS7 = 57
FS8 = 58
FS9 = 59
FS10 = 60
FS11 = 61

# reserved (see rv64/emit.py)
T6 = 62
FT11 = 63

NFPR = FS11 - FT0 + 1
NGPR = RA - T0 + 1
NGPS = A7 - T0 + 1
NFPS = FA7 - FT0 + 1
NCLR = (S11 - S1 + 1) + (FS11 - FS0 + 1)


def _check_regs() -> None:
    check(FT11 < TMP0)  # MAKESURE(reg_not_tmp)


_check_regs()
