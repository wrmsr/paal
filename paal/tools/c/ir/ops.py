"""Typed SSA values, instructions, and block terminators for `paal.tools.c`'s mid-level C-IR."""

from ....utils import dataclasses as dc
from ....utils.abstract import Abstract
from ....utils.enum import Enum
from .types import IR_PTR
from .types import IrType
from .types import ScalarType


##
# Operands.


class IrValue(Abstract):
    def ir_type(self) -> IrType:
        raise NotImplementedError


@dc.dataclass(frozen=True, slots=True)
class Reg(IrValue):
    name: str
    ty: IrType

    def ir_type(self) -> IrType:
        return self.ty


@dc.dataclass(frozen=True, slots=True)
class IntConst(IrValue):
    value: int
    ty: ScalarType

    def ir_type(self) -> IrType:
        return self.ty


@dc.dataclass(frozen=True, slots=True)
class FloatConst(IrValue):
    value: float
    ty: ScalarType

    def ir_type(self) -> IrType:
        return self.ty


@dc.dataclass(frozen=True, slots=True)
class SymAddr(IrValue):
    name: str
    extern: bool = False
    thread_local: bool = False

    def ir_type(self) -> IrType:
        return IR_PTR


##
# Opcode enums.


class BinOpKind(Enum):
    ADD = 'add'
    SUB = 'sub'
    MUL = 'mul'
    DIV = 'div'
    REM = 'rem'
    AND = 'and'
    OR = 'or'
    XOR = 'xor'
    SHL = 'shl'
    SHR = 'shr'


class UnaryOpKind(Enum):
    NEG = 'neg'
    BITNOT = 'bitnot'
    CTZ = 'ctz'
    CLZ = 'clz'
    BSWAP = 'bswap'
    POPCNT = 'popcnt'


class CmpPred(Enum):
    EQ = 'eq'
    NE = 'ne'
    LT = 'lt'
    LE = 'le'
    GT = 'gt'
    GE = 'ge'


##
# Instructions.


class IrInst(Abstract):
    def def_reg(self) -> Reg | None:
        return None

    @property
    def is_pure(self) -> bool:
        return False

    def operands(self) -> tuple[IrValue, ...]:
        return ()


@dc.dataclass(frozen=True, slots=True)
class Alloca(IrInst):
    result: Reg
    size: int
    align: int

    def def_reg(self) -> Reg | None:
        return self.result

    @property
    def is_pure(self) -> bool:
        return True


@dc.dataclass(frozen=True, slots=True)
class DynAlloca(IrInst):
    """Runtime-sized stack allocation (C99/C11 VLAs and `__builtin_alloca`), lowered to QBE dynamic `alloc8/16`."""

    result: Reg
    size: IrValue
    align: int

    def def_reg(self) -> Reg | None:
        return self.result

    def operands(self) -> tuple[IrValue, ...]:
        return (self.size,)


@dc.dataclass(frozen=True, slots=True)
class Load(IrInst):
    result: Reg
    addr: IrValue
    load_ty: ScalarType
    volatile: bool = False

    def def_reg(self) -> Reg | None:
        return self.result

    @property
    def is_pure(self) -> bool:
        return not self.volatile

    def operands(self) -> tuple[IrValue, ...]:
        return (self.addr,)


@dc.dataclass(frozen=True, slots=True)
class Store(IrInst):
    addr: IrValue
    value: IrValue
    store_ty: ScalarType
    volatile: bool = False

    def operands(self) -> tuple[IrValue, ...]:
        return (self.addr, self.value)


@dc.dataclass(frozen=True, slots=True)
class Blit(IrInst):
    dst: IrValue
    src: IrValue
    size: int

    def operands(self) -> tuple[IrValue, ...]:
        return (self.dst, self.src)


@dc.dataclass(frozen=True, slots=True)
class ZeroMem(IrInst):
    dst: IrValue
    size: int

    def operands(self) -> tuple[IrValue, ...]:
        return (self.dst,)


@dc.dataclass(frozen=True, slots=True)
class BinOp(IrInst):
    result: Reg
    op: BinOpKind
    lhs: IrValue
    rhs: IrValue

    def def_reg(self) -> Reg | None:
        return self.result

    @property
    def is_pure(self) -> bool:
        # Integer division/rem can trap on zero divisor.
        return self.op not in (BinOpKind.DIV, BinOpKind.REM)

    def operands(self) -> tuple[IrValue, ...]:
        return (self.lhs, self.rhs)


@dc.dataclass(frozen=True, slots=True)
class UnaryOp(IrInst):
    result: Reg
    op: UnaryOpKind
    operand: IrValue

    def def_reg(self) -> Reg | None:
        return self.result

    @property
    def is_pure(self) -> bool:
        return True

    def operands(self) -> tuple[IrValue, ...]:
        return (self.operand,)


@dc.dataclass(frozen=True, slots=True)
class CmpOp(IrInst):
    result: Reg
    pred: CmpPred
    lhs: IrValue
    rhs: IrValue

    def def_reg(self) -> Reg | None:
        return self.result

    @property
    def is_pure(self) -> bool:
        return True

    def operands(self) -> tuple[IrValue, ...]:
        return (self.lhs, self.rhs)


@dc.dataclass(frozen=True, slots=True)
class Cast(IrInst):
    result: Reg
    src: IrValue
    dst_ty: ScalarType
    to_bool: bool = False

    def def_reg(self) -> Reg | None:
        return self.result

    @property
    def is_pure(self) -> bool:
        return True

    def operands(self) -> tuple[IrValue, ...]:
        return (self.src,)


@dc.dataclass(frozen=True, slots=True)
class PtrAdd(IrInst):
    result: Reg
    base: IrValue
    offset: IrValue

    def def_reg(self) -> Reg | None:
        return self.result

    @property
    def is_pure(self) -> bool:
        return True

    def operands(self) -> tuple[IrValue, ...]:
        return (self.base, self.offset)


@dc.dataclass(frozen=True, slots=True)
class Copy(IrInst):
    result: Reg
    src: IrValue

    def def_reg(self) -> Reg | None:
        return self.result

    @property
    def is_pure(self) -> bool:
        return True

    def operands(self) -> tuple[IrValue, ...]:
        return (self.src,)


@dc.dataclass(frozen=True, slots=True)
class CallArg:
    value: IrValue
    ty: IrType


@dc.dataclass(frozen=True, slots=True)
class Call(IrInst):
    result: Reg | None
    callee: IrValue
    args: tuple[CallArg, ...]
    ret_ty: IrType
    vararg_start: int | None = None

    def def_reg(self) -> Reg | None:
        return self.result

    def operands(self) -> tuple[IrValue, ...]:
        return (self.callee, *(a.value for a in self.args))


@dc.dataclass(frozen=True, slots=True)
class Phi(IrInst):
    result: Reg
    incoming: tuple[tuple[str, IrValue], ...]

    def def_reg(self) -> Reg | None:
        return self.result

    @property
    def is_pure(self) -> bool:
        return True

    def operands(self) -> tuple[IrValue, ...]:
        return tuple(v for _, v in self.incoming)


@dc.dataclass(frozen=True, slots=True)
class VaStart(IrInst):
    ap: IrValue

    def operands(self) -> tuple[IrValue, ...]:
        return (self.ap,)


@dc.dataclass(frozen=True, slots=True)
class VaArg(IrInst):
    result: Reg
    ap: IrValue
    arg_ty: ScalarType

    def def_reg(self) -> Reg | None:
        return self.result

    def operands(self) -> tuple[IrValue, ...]:
        return (self.ap,)


class AtomicRmwKind(Enum):
    XCHG = 'xchg'
    ADD = 'add'
    SUB = 'sub'
    AND = 'and'
    OR = 'or'
    XOR = 'xor'


class MemoryOrder(Enum):
    RELAXED = 0
    CONSUME = 1
    ACQUIRE = 2
    RELEASE = 3
    ACQ_REL = 4
    SEQ_CST = 5


@dc.dataclass(frozen=True, slots=True)
class AtomicLoad(IrInst):
    result: Reg
    addr: IrValue
    load_ty: ScalarType
    order: MemoryOrder = MemoryOrder.SEQ_CST
    volatile: bool = False

    def def_reg(self) -> Reg | None:
        return self.result

    def operands(self) -> tuple[IrValue, ...]:
        return (self.addr,)


@dc.dataclass(frozen=True, slots=True)
class AtomicStore(IrInst):
    addr: IrValue
    value: IrValue
    store_ty: ScalarType
    order: MemoryOrder = MemoryOrder.SEQ_CST
    volatile: bool = False

    def operands(self) -> tuple[IrValue, ...]:
        return (self.addr, self.value)


@dc.dataclass(frozen=True, slots=True)
class AtomicRmw(IrInst):
    result: Reg
    op: AtomicRmwKind
    addr: IrValue
    value: IrValue
    val_ty: ScalarType
    order: MemoryOrder = MemoryOrder.SEQ_CST

    def def_reg(self) -> Reg | None:
        return self.result

    def operands(self) -> tuple[IrValue, ...]:
        return (self.addr, self.value)


@dc.dataclass(frozen=True, slots=True)
class AtomicCas(IrInst):
    """Compare-and-exchange: writes old value to `*expected_ptr`, returns 1 (success) or 0 (failure) in `result`."""

    result: Reg
    addr: IrValue
    expected_ptr: IrValue
    desired: IrValue
    val_ty: ScalarType
    weak: bool = False
    succ_order: MemoryOrder = MemoryOrder.SEQ_CST
    fail_order: MemoryOrder = MemoryOrder.SEQ_CST

    def def_reg(self) -> Reg | None:
        return self.result

    def operands(self) -> tuple[IrValue, ...]:
        return (self.addr, self.expected_ptr, self.desired)


@dc.dataclass(frozen=True, slots=True)
class AtomicFence(IrInst):
    order: MemoryOrder = MemoryOrder.SEQ_CST


@dc.dataclass(frozen=True, slots=True)
class ReadTp(IrInst):
    """Read the platform TLS thread pointer (`%fs:0` / `%gs:0` / `tpidr_el0` / `tpidrro_el0`)."""

    result: Reg

    @property
    def is_pure(self) -> bool:
        return True

    def def_reg(self) -> Reg | None:
        return self.result


@dc.dataclass(frozen=True, slots=True)
class DbgLoc(IrInst):
    """Source line/column debug location marker lowered to QBE `dbgloc` -> DWARF `.debug_line`."""

    line: int
    col: int = 0


##
# Terminators.


class IrTerm(Abstract):
    def successors(self) -> tuple[str, ...]:
        return ()

    def operands(self) -> tuple[IrValue, ...]:
        return ()


@dc.dataclass(frozen=True, slots=True)
class Jump(IrTerm):
    target: str

    def successors(self) -> tuple[str, ...]:
        return (self.target,)


@dc.dataclass(frozen=True, slots=True)
class Branch(IrTerm):
    cond: IrValue
    if_true: str
    if_false: str

    def successors(self) -> tuple[str, ...]:
        return (self.if_true, self.if_false)

    def operands(self) -> tuple[IrValue, ...]:
        return (self.cond,)


@dc.dataclass(frozen=True, slots=True)
class Switch(IrTerm):
    value: IrValue
    cases: tuple[tuple[int, str], ...]
    default: str

    def successors(self) -> tuple[str, ...]:
        return tuple(dict.fromkeys([*(lbl for _, lbl in self.cases), self.default]))

    def operands(self) -> tuple[IrValue, ...]:
        return (self.value,)


@dc.dataclass(frozen=True, slots=True)
class Return(IrTerm):
    value: IrValue | None = None

    def operands(self) -> tuple[IrValue, ...]:
        return (self.value,) if self.value is not None else ()


@dc.dataclass(frozen=True, slots=True)
class Unreachable(IrTerm):
    pass
