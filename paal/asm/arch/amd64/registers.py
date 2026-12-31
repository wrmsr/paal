"""
amd64 registers. Width views are distinct objects with their honest names (RAX is not EAX), spanning the 64/32/16/8-bit
general-purpose views and the 128-bit xmm registers. The legacy high-byte registers (ah/ch/dh/bh) are deliberately
omitted - they are unrepresentable, so the rex-byte ambiguity cannot arise. spl/bpl/sil/dil carry `needs_rex`, recording
that encoding them requires a rex prefix to be present.
"""
import enum
import typing as ta

from ....utils import dataclasses as dc
from ....utils.enum import Enum


##


class Amd64RegisterClass(Enum):
    GPR = enum.auto()
    XMM = enum.auto()
    YMM = enum.auto()


@dc.dataclass(frozen=True, slots=True)
@dc.class_options(no_gc=True, unboxed='auto')
class Amd64Register:
    name: str
    cls: Amd64RegisterClass
    width: int    # in bits: 8/16/32/64 for gpr, 128 for xmm
    number: int   # machine encoding number 0..15
    needs_rex: bool = False

    def __repr__(self) -> str:
        return f'<%{self.name}>'


##


class Amd64Registers:
    """All amd64 register constants, as a mixin so they are reachable through assembler instances."""

    RAX: ta.Final = Amd64Register('rax', Amd64RegisterClass.GPR, 64, 0)
    RCX: ta.Final = Amd64Register('rcx', Amd64RegisterClass.GPR, 64, 1)
    RDX: ta.Final = Amd64Register('rdx', Amd64RegisterClass.GPR, 64, 2)
    RBX: ta.Final = Amd64Register('rbx', Amd64RegisterClass.GPR, 64, 3)
    RSP: ta.Final = Amd64Register('rsp', Amd64RegisterClass.GPR, 64, 4)
    RBP: ta.Final = Amd64Register('rbp', Amd64RegisterClass.GPR, 64, 5)
    RSI: ta.Final = Amd64Register('rsi', Amd64RegisterClass.GPR, 64, 6)
    RDI: ta.Final = Amd64Register('rdi', Amd64RegisterClass.GPR, 64, 7)
    R8: ta.Final = Amd64Register('r8', Amd64RegisterClass.GPR, 64, 8)
    R9: ta.Final = Amd64Register('r9', Amd64RegisterClass.GPR, 64, 9)
    R10: ta.Final = Amd64Register('r10', Amd64RegisterClass.GPR, 64, 10)
    R11: ta.Final = Amd64Register('r11', Amd64RegisterClass.GPR, 64, 11)
    R12: ta.Final = Amd64Register('r12', Amd64RegisterClass.GPR, 64, 12)
    R13: ta.Final = Amd64Register('r13', Amd64RegisterClass.GPR, 64, 13)
    R14: ta.Final = Amd64Register('r14', Amd64RegisterClass.GPR, 64, 14)
    R15: ta.Final = Amd64Register('r15', Amd64RegisterClass.GPR, 64, 15)

    EAX: ta.Final = Amd64Register('eax', Amd64RegisterClass.GPR, 32, 0)
    ECX: ta.Final = Amd64Register('ecx', Amd64RegisterClass.GPR, 32, 1)
    EDX: ta.Final = Amd64Register('edx', Amd64RegisterClass.GPR, 32, 2)
    EBX: ta.Final = Amd64Register('ebx', Amd64RegisterClass.GPR, 32, 3)
    ESP: ta.Final = Amd64Register('esp', Amd64RegisterClass.GPR, 32, 4)
    EBP: ta.Final = Amd64Register('ebp', Amd64RegisterClass.GPR, 32, 5)
    ESI: ta.Final = Amd64Register('esi', Amd64RegisterClass.GPR, 32, 6)
    EDI: ta.Final = Amd64Register('edi', Amd64RegisterClass.GPR, 32, 7)
    R8D: ta.Final = Amd64Register('r8d', Amd64RegisterClass.GPR, 32, 8)
    R9D: ta.Final = Amd64Register('r9d', Amd64RegisterClass.GPR, 32, 9)
    R10D: ta.Final = Amd64Register('r10d', Amd64RegisterClass.GPR, 32, 10)
    R11D: ta.Final = Amd64Register('r11d', Amd64RegisterClass.GPR, 32, 11)
    R12D: ta.Final = Amd64Register('r12d', Amd64RegisterClass.GPR, 32, 12)
    R13D: ta.Final = Amd64Register('r13d', Amd64RegisterClass.GPR, 32, 13)
    R14D: ta.Final = Amd64Register('r14d', Amd64RegisterClass.GPR, 32, 14)
    R15D: ta.Final = Amd64Register('r15d', Amd64RegisterClass.GPR, 32, 15)

    AX: ta.Final = Amd64Register('ax', Amd64RegisterClass.GPR, 16, 0)
    CX: ta.Final = Amd64Register('cx', Amd64RegisterClass.GPR, 16, 1)
    DX: ta.Final = Amd64Register('dx', Amd64RegisterClass.GPR, 16, 2)
    BX: ta.Final = Amd64Register('bx', Amd64RegisterClass.GPR, 16, 3)
    SP: ta.Final = Amd64Register('sp', Amd64RegisterClass.GPR, 16, 4)
    BP: ta.Final = Amd64Register('bp', Amd64RegisterClass.GPR, 16, 5)
    SI: ta.Final = Amd64Register('si', Amd64RegisterClass.GPR, 16, 6)
    DI: ta.Final = Amd64Register('di', Amd64RegisterClass.GPR, 16, 7)
    R8W: ta.Final = Amd64Register('r8w', Amd64RegisterClass.GPR, 16, 8)
    R9W: ta.Final = Amd64Register('r9w', Amd64RegisterClass.GPR, 16, 9)
    R10W: ta.Final = Amd64Register('r10w', Amd64RegisterClass.GPR, 16, 10)
    R11W: ta.Final = Amd64Register('r11w', Amd64RegisterClass.GPR, 16, 11)
    R12W: ta.Final = Amd64Register('r12w', Amd64RegisterClass.GPR, 16, 12)
    R13W: ta.Final = Amd64Register('r13w', Amd64RegisterClass.GPR, 16, 13)
    R14W: ta.Final = Amd64Register('r14w', Amd64RegisterClass.GPR, 16, 14)
    R15W: ta.Final = Amd64Register('r15w', Amd64RegisterClass.GPR, 16, 15)

    AL: ta.Final = Amd64Register('al', Amd64RegisterClass.GPR, 8, 0)
    CL: ta.Final = Amd64Register('cl', Amd64RegisterClass.GPR, 8, 1)
    DL: ta.Final = Amd64Register('dl', Amd64RegisterClass.GPR, 8, 2)
    BL: ta.Final = Amd64Register('bl', Amd64RegisterClass.GPR, 8, 3)
    SPL: ta.Final = Amd64Register('spl', Amd64RegisterClass.GPR, 8, 4, needs_rex=True)
    BPL: ta.Final = Amd64Register('bpl', Amd64RegisterClass.GPR, 8, 5, needs_rex=True)
    SIL: ta.Final = Amd64Register('sil', Amd64RegisterClass.GPR, 8, 6, needs_rex=True)
    DIL: ta.Final = Amd64Register('dil', Amd64RegisterClass.GPR, 8, 7, needs_rex=True)
    R8B: ta.Final = Amd64Register('r8b', Amd64RegisterClass.GPR, 8, 8)
    R9B: ta.Final = Amd64Register('r9b', Amd64RegisterClass.GPR, 8, 9)
    R10B: ta.Final = Amd64Register('r10b', Amd64RegisterClass.GPR, 8, 10)
    R11B: ta.Final = Amd64Register('r11b', Amd64RegisterClass.GPR, 8, 11)
    R12B: ta.Final = Amd64Register('r12b', Amd64RegisterClass.GPR, 8, 12)
    R13B: ta.Final = Amd64Register('r13b', Amd64RegisterClass.GPR, 8, 13)
    R14B: ta.Final = Amd64Register('r14b', Amd64RegisterClass.GPR, 8, 14)
    R15B: ta.Final = Amd64Register('r15b', Amd64RegisterClass.GPR, 8, 15)

    XMM0: ta.Final = Amd64Register('xmm0', Amd64RegisterClass.XMM, 128, 0)
    XMM1: ta.Final = Amd64Register('xmm1', Amd64RegisterClass.XMM, 128, 1)
    XMM2: ta.Final = Amd64Register('xmm2', Amd64RegisterClass.XMM, 128, 2)
    XMM3: ta.Final = Amd64Register('xmm3', Amd64RegisterClass.XMM, 128, 3)
    XMM4: ta.Final = Amd64Register('xmm4', Amd64RegisterClass.XMM, 128, 4)
    XMM5: ta.Final = Amd64Register('xmm5', Amd64RegisterClass.XMM, 128, 5)
    XMM6: ta.Final = Amd64Register('xmm6', Amd64RegisterClass.XMM, 128, 6)
    XMM7: ta.Final = Amd64Register('xmm7', Amd64RegisterClass.XMM, 128, 7)
    XMM8: ta.Final = Amd64Register('xmm8', Amd64RegisterClass.XMM, 128, 8)
    XMM9: ta.Final = Amd64Register('xmm9', Amd64RegisterClass.XMM, 128, 9)
    XMM10: ta.Final = Amd64Register('xmm10', Amd64RegisterClass.XMM, 128, 10)
    XMM11: ta.Final = Amd64Register('xmm11', Amd64RegisterClass.XMM, 128, 11)
    XMM12: ta.Final = Amd64Register('xmm12', Amd64RegisterClass.XMM, 128, 12)
    XMM13: ta.Final = Amd64Register('xmm13', Amd64RegisterClass.XMM, 128, 13)
    XMM14: ta.Final = Amd64Register('xmm14', Amd64RegisterClass.XMM, 128, 14)
    XMM15: ta.Final = Amd64Register('xmm15', Amd64RegisterClass.XMM, 128, 15)

    YMM0: ta.Final = Amd64Register('ymm0', Amd64RegisterClass.YMM, 256, 0)
    YMM1: ta.Final = Amd64Register('ymm1', Amd64RegisterClass.YMM, 256, 1)
    YMM2: ta.Final = Amd64Register('ymm2', Amd64RegisterClass.YMM, 256, 2)
    YMM3: ta.Final = Amd64Register('ymm3', Amd64RegisterClass.YMM, 256, 3)
    YMM4: ta.Final = Amd64Register('ymm4', Amd64RegisterClass.YMM, 256, 4)
    YMM5: ta.Final = Amd64Register('ymm5', Amd64RegisterClass.YMM, 256, 5)
    YMM6: ta.Final = Amd64Register('ymm6', Amd64RegisterClass.YMM, 256, 6)
    YMM7: ta.Final = Amd64Register('ymm7', Amd64RegisterClass.YMM, 256, 7)
    YMM8: ta.Final = Amd64Register('ymm8', Amd64RegisterClass.YMM, 256, 8)
    YMM9: ta.Final = Amd64Register('ymm9', Amd64RegisterClass.YMM, 256, 9)
    YMM10: ta.Final = Amd64Register('ymm10', Amd64RegisterClass.YMM, 256, 10)
    YMM11: ta.Final = Amd64Register('ymm11', Amd64RegisterClass.YMM, 256, 11)
    YMM12: ta.Final = Amd64Register('ymm12', Amd64RegisterClass.YMM, 256, 12)
    YMM13: ta.Final = Amd64Register('ymm13', Amd64RegisterClass.YMM, 256, 13)
    YMM14: ta.Final = Amd64Register('ymm14', Amd64RegisterClass.YMM, 256, 14)
    YMM15: ta.Final = Amd64Register('ymm15', Amd64RegisterClass.YMM, 256, 15)


##


def _build_register_table() -> ta.Mapping[tuple[Amd64RegisterClass, int, int], Amd64Register]:
    return frozendict({
        (r.cls, r.width, r.number): r
        for r in vars(Amd64Registers).values()
        if isinstance(r, Amd64Register)
    })


_REGISTERS_BY_CLASS_WIDTH_NUMBER: ta.Mapping[tuple[Amd64RegisterClass, int, int], Amd64Register] = \
    _build_register_table()

_REGISTERS_BY_CLASS_WIDTH: ta.Mapping[tuple[Amd64RegisterClass, int], tuple[Amd64Register, ...]] = frozendict({
    (cls, width): tuple(_REGISTERS_BY_CLASS_WIDTH_NUMBER[(cls, width, i)] for i in range(16))
    for cls, width in (
        (Amd64RegisterClass.GPR, 8),
        (Amd64RegisterClass.GPR, 16),
        (Amd64RegisterClass.GPR, 32),
        (Amd64RegisterClass.GPR, 64),
        (Amd64RegisterClass.XMM, 128),
        (Amd64RegisterClass.YMM, 256),
    )
})


def find_register(cls: Amd64RegisterClass, width: int, number: int) -> Amd64Register:
    return _REGISTERS_BY_CLASS_WIDTH_NUMBER[(cls, width, number)]


def find_register_table(cls: Amd64RegisterClass, width: int) -> tuple[Amd64Register, ...]:
    return _REGISTERS_BY_CLASS_WIDTH[(cls, width)]
