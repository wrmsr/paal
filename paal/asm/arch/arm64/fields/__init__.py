"""Declarative arm64 operand-field hierarchy shared by encoder and decoder."""
from .base import (
    Arm64OperandField,
    EncodedOperand,
)

from .branches import (
    AdrField,
    AdrpField,
    BranchField,
)

from .imms import (
    AddSubImmField,
    BitHighField,
    ImmField,
    LogicalImmField,
    MovImmField,
    MovWideAliasField,
    ShiftAmountField,
    VecRShiftField,
)

from .memory import (
    MemBaseField,
    MemPairField,
    MemRegField,
    MemSImm9Field,
    MemUImm12Field,
)

from .regs import (
    DupRegField,
    RegField,
    RegShiftField,
    VecElemField,
)

from .system import (
    BarrierField,
    BtiField,
    CondField,
    SysRegField,
)
