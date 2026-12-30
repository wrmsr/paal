# ruff: noqa: I001
# flake8: noqa: E402
from ....utils import dataclasses as _dc


_dc.init_package(
    globals(),
    codegen=True,
    codegen_inproc=True,
)


##


from .link import (
    link_ir_modules,
    partition_ir_module,
)

from .module import (
    DataBytes,
    DataFloat,
    DataInt,
    DataItem,
    DataSymRef,
    DataZero,
    IrBlock,
    IrFunction,
    IrGlobal,
    IrModule,
    IrParam,
    IrTypeDef,
    IrTypeField,
    Linkage,
)

from .ops import (
    Alloca,
    AtomicCas,
    AtomicFence,
    AtomicLoad,
    AtomicRmw,
    AtomicRmwKind,
    AtomicStore,
    BinOp,
    BinOpKind,
    Blit,
    Branch,
    Call,
    CallArg,
    Cast,
    CmpOp,
    CmpPred,
    Copy,
    DbgLoc,
    DynAlloca,
    FloatConst,
    IntConst,
    IrInst,
    IrTerm,
    IrValue,
    Jump,
    Load,
    MemoryOrder,
    Phi,
    PtrAdd,
    ReadTp,
    Reg,
    Return,
    Store,
    Switch,
    SymAddr,
    UnaryOp,
    UnaryOpKind,
    Unreachable,
    VaArg,
    VaStart,
    ZeroMem,
)

from .printing import (
    format_block,
    format_function,
    format_module,
)

from .types import (
    IR_F32,
    IR_F64,
    IR_I8,
    IR_I16,
    IR_I32,
    IR_I64,
    IR_PTR,
    IR_U8,
    IR_U16,
    IR_U32,
    IR_U64,
    IR_VOID,
    AggType,
    IrType,
    ScalarKind,
    ScalarType,
)

from .verify import (
    IrVerifier,
)
