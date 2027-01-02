"""
Typed Semantic IR (`SModule`, `SFn`, `SStmt`, `SExpr`) for `x.llpy2`.

Produced once by `SemaBuilder` (with generics monomorphized, types checked, field offsets resolved, and `spec=`
partially evaluated), checked by `OwnershipChecker` (affine moves, borrow exclusivity, lexical regions), and consumed
mechanically by all three backends:
- `backends/cir.py` -> `paal.tools.c.ir.IrModule` (AOT ELF64 / Mach-O / CPython `.so`)
- `backends/mir.py` -> `paal.mir.Function` / `emit_inline` (JIT fast-path + pluggable MIR intrinsics)
- `backends/sim.py` -> `Llpy2Simulator` (Mini-Miri pure-Python C-ABI simulator)
"""
import typing as ta

from paal.tools.c.ir import MemoryOrder
from paal.tools.c.targets import TargetSpec
from paal.tools.c.types import LayoutCalculator
from paal.tools.c.types import RecordRegistry
from paal.utils import dataclasses as dc
from paal.utils.abstract import Abstract
from paal.utils.enum import Enum

from .types import SFuncSig
from .types import StructSType
from .types import SType


##
# Source location & operator enums.


@dc.dataclass(frozen=True, slots=True)
class SourceSpan:
    filename: str = '<llpy2>'
    lineno: int = 0
    col_offset: int = 0

    def fmt(self) -> str:
        return f'{self.filename}:{self.lineno}:{self.col_offset}'


class SUnaryOp(Enum):
    NEG = 'neg'
    BITNOT = 'bitnot'
    NOT = 'not'


class SBinOpKind(Enum):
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


class SCmpOp(Enum):
    EQ = 'eq'
    NE = 'ne'
    LT = 'lt'
    LE = 'le'
    GT = 'gt'
    GE = 'ge'


class SAtomicKind(Enum):
    LOAD = 'load'
    STORE = 'store'
    FENCE = 'fence'
    ADD = 'add'
    SUB = 'sub'
    XCHG = 'xchg'
    CAS = 'cas'


##
# Typed expressions (`SExpr`).


class SExpr(Abstract):
    ty: SType
    span: SourceSpan
    cval: int | float | bool | None


@dc.dataclass(frozen=True, slots=True)
class SConst(SExpr):
    ty: SType
    span: SourceSpan
    value: int | float | bool | None
    is_addr: bool = False
    cval: int | float | bool | None = None


@dc.dataclass(frozen=True, slots=True)
class SCStr(SExpr):
    ty: SType
    span: SourceSpan
    text: str
    cval: int | float | bool | None = None


@dc.dataclass(frozen=True, slots=True)
class SVar(SExpr):
    ty: SType
    span: SourceSpan
    name: str
    cval: int | float | bool | None = None


@dc.dataclass(frozen=True, slots=True)
class SGlobalRef(SExpr):
    ty: SType
    span: SourceSpan
    name: str
    extern: bool = False
    thread_local: bool = False
    is_function: bool = False
    cval: int | float | bool | None = None


@dc.dataclass(frozen=True, slots=True)
class SField(SExpr):
    ty: SType
    span: SourceSpan
    base: SExpr
    field: str
    offset: int
    via_ptr: bool
    cval: int | float | bool | None = None


@dc.dataclass(frozen=True, slots=True)
class SIndex(SExpr):
    ty: SType
    span: SourceSpan
    base: SExpr
    index: SExpr
    stride: int
    cval: int | float | bool | None = None


@dc.dataclass(frozen=True, slots=True)
class SDeref(SExpr):
    ty: SType
    span: SourceSpan
    ptr: SExpr
    cval: int | float | bool | None = None


@dc.dataclass(frozen=True, slots=True)
class SAddrOf(SExpr):
    ty: SType
    span: SourceSpan
    target: SExpr
    cval: int | float | bool | None = None


@dc.dataclass(frozen=True, slots=True)
class SUnary(SExpr):
    ty: SType
    span: SourceSpan
    op: SUnaryOp
    operand: SExpr
    cval: int | float | bool | None = None


@dc.dataclass(frozen=True, slots=True)
class SBinOp(SExpr):
    ty: SType
    span: SourceSpan
    op: SBinOpKind
    lhs: SExpr
    rhs: SExpr
    ptr_stride: int = 0
    ptr_diff_stride: int = 0
    cval: int | float | bool | None = None


@dc.dataclass(frozen=True, slots=True)
class SBoolOp(SExpr):
    ty: SType
    span: SourceSpan
    is_and: bool
    values: tuple[SExpr, ...]
    cval: int | float | bool | None = None


@dc.dataclass(frozen=True, slots=True)
class SCompare(SExpr):
    ty: SType
    span: SourceSpan
    ops: tuple[SCmpOp, ...]
    operands: tuple[SExpr, ...]
    common_tys: tuple[SType, ...]
    cval: int | float | bool | None = None


@dc.dataclass(frozen=True, slots=True)
class SIfExp(SExpr):
    ty: SType
    span: SourceSpan
    cond: SExpr
    if_true: SExpr
    if_false: SExpr
    cval: int | float | bool | None = None


@dc.dataclass(frozen=True, slots=True)
class SCall(SExpr):
    ty: SType
    span: SourceSpan
    callee_name: str
    args: tuple[SExpr, ...]
    callee_sig: SFuncSig
    is_extern: bool
    is_method: bool = False
    consumes_self: bool = False
    mutates_self: bool = False
    borrows_from: tuple[int, ...] = ()
    raises: tuple[SType, ...] = ()
    cc: str = 'default'
    cval: int | float | bool | None = None


@dc.dataclass(frozen=True, slots=True)
class SIndirectCall(SExpr):
    ty: SType
    span: SourceSpan
    callee: SExpr
    args: tuple[SExpr, ...]
    callee_sig: SFuncSig
    cval: int | float | bool | None = None


@dc.dataclass(frozen=True, slots=True)
class SFieldInit:
    name: str
    offset: int
    ty: SType
    value: SExpr


@dc.dataclass(frozen=True, slots=True)
class SStructInit(SExpr):
    ty: StructSType
    span: SourceSpan
    struct_name: str
    field_inits: tuple[SFieldInit, ...]
    cval: int | float | bool | None = None


@dc.dataclass(frozen=True, slots=True)
class SCast(SExpr):
    ty: SType
    span: SourceSpan
    value: SExpr
    to_bool: bool = False
    cval: int | float | bool | None = None


@dc.dataclass(frozen=True, slots=True)
class SZeroInit(SExpr):
    ty: SType
    span: SourceSpan
    cval: int | float | bool | None = None


@dc.dataclass(frozen=True, slots=True)
class SStackAlloc(SExpr):
    ty: SType
    span: SourceSpan
    size: int
    align: int
    cval: int | float | bool | None = None


@dc.dataclass(frozen=True, slots=True)
class SAtomicOp(SExpr):
    ty: SType
    span: SourceSpan
    kind: SAtomicKind
    ptr: SExpr | None
    value: SExpr | None
    expected_ptr: SExpr | None
    order: MemoryOrder
    fail_order: MemoryOrder = MemoryOrder.SEQ_CST
    cval: int | float | bool | None = None


@dc.dataclass(frozen=True, slots=True)
class SMove(SExpr):
    ty: SType
    span: SourceSpan
    target: SExpr
    cval: int | float | bool | None = None


@dc.dataclass(frozen=True, slots=True)
class SIntrinsicSpec:
    """Declares a backend-handled custom intrinsic (e.g. CPython MIR macros registered by `x.llpy2.cpy`)."""

    name: str
    ret_ty: SType
    num_const_args: int = 0


@dc.dataclass(frozen=True, slots=True)
class SIntrinsicCall(SExpr):
    """Pluggable backend intrinsic (e.g. CPython MIR macros registered by `x.llpy2.cpy`)."""

    ty: SType
    span: SourceSpan
    name: str
    args: tuple[SExpr, ...]
    const_args: tuple[ta.Any, ...] = ()
    cval: int | float | bool | None = None


##
# Typed statements (`SStmt`).


class SStmt(Abstract):
    span: SourceSpan


@dc.dataclass(frozen=True, slots=True)
class SExprStmt(SStmt):
    span: SourceSpan
    expr: SExpr


@dc.dataclass(frozen=True, slots=True)
class SVarDecl(SStmt):
    span: SourceSpan
    name: str
    ty: SType
    init: SExpr | None


@dc.dataclass(frozen=True, slots=True)
class SAssign(SStmt):
    span: SourceSpan
    target: SExpr
    value: SExpr


@dc.dataclass(frozen=True, slots=True)
class SAugAssign(SStmt):
    span: SourceSpan
    target: SExpr
    op: SBinOpKind
    value: SExpr
    common_ty: SType
    ptr_stride: int = 0


@dc.dataclass(frozen=True, slots=True)
class SDrop(SStmt):
    span: SourceSpan
    var_name: str
    ty: SType
    exit_fn: str | None = None
    exit_sig: SFuncSig | None = None


@dc.dataclass(frozen=True, slots=True)
class SReturn(SStmt):
    span: SourceSpan
    value: SExpr | None


@dc.dataclass(frozen=True, slots=True)
class SIf(SStmt):
    span: SourceSpan
    cond: SExpr
    body: tuple[SStmt, ...]
    orelse: tuple[SStmt, ...]
    hint: ta.Literal['likely', 'unlikely'] | None = None


@dc.dataclass(frozen=True, slots=True)
class SWhile(SStmt):
    span: SourceSpan
    cond: SExpr
    body: tuple[SStmt, ...]


@dc.dataclass(frozen=True, slots=True)
class SForRange(SStmt):
    span: SourceSpan
    var_name: str
    var_ty: SType
    var_is_new: bool
    start: SExpr
    stop: SExpr
    step: SExpr
    step_negative: bool
    body: tuple[SStmt, ...]


@dc.dataclass(frozen=True, slots=True)
class SMatchCase:
    values: tuple[int, ...]
    body: tuple[SStmt, ...]
    guard: SExpr | None = None


@dc.dataclass(frozen=True, slots=True)
class SMatch(SStmt):
    span: SourceSpan
    subject: SExpr
    cases: tuple[SMatchCase, ...]
    default_body: tuple[SStmt, ...] | None
    default_binding_name: str | None = None


@dc.dataclass(frozen=True, slots=True)
class SEnumMatchArm:
    variant_name: str
    tag: int
    binding_name: str | None
    binding_ty: SType | None
    payload_offset: int
    body: tuple[SStmt, ...]
    extra_tags: tuple[int, ...] = ()
    guard: SExpr | None = None
    by_ref: bool = False
    sub_bindings: tuple[tuple[str, SType, int], ...] = ()


@dc.dataclass(frozen=True, slots=True)
class SEnumMatch(SStmt):
    span: SourceSpan
    subject: SExpr
    enum_ty: StructSType
    via_ptr: bool
    arms: tuple[SEnumMatchArm, ...]
    default_body: tuple[SStmt, ...] | None


@dc.dataclass(frozen=True, slots=True)
class SWithItem:
    guard_expr: SExpr
    guard_ty: StructSType
    var_name: str | None
    var_ty: SType | None
    enter_fn: str | None
    enter_sig: SFuncSig | None
    exit_fn: str | None
    exit_sig: SFuncSig | None


@dc.dataclass(frozen=True, slots=True)
class SWith(SStmt):
    span: SourceSpan
    items: tuple[SWithItem, ...]
    body: tuple[SStmt, ...]


@dc.dataclass(frozen=True, slots=True)
class SBreak(SStmt):
    span: SourceSpan


@dc.dataclass(frozen=True, slots=True)
class SContinue(SStmt):
    span: SourceSpan


@dc.dataclass(frozen=True, slots=True)
class SBlock(SStmt):
    """Labeled lexical block; `SBreakBlock(label)` jumps cleanly to its end."""

    span: SourceSpan
    label: str
    body: tuple[SStmt, ...]


@dc.dataclass(frozen=True, slots=True)
class SBreakBlock(SStmt):
    """Jump to the end of the enclosing `SBlock` with matching `label`."""

    span: SourceSpan
    label: str


@dc.dataclass(frozen=True, slots=True)
class SDefer(SStmt):
    """Deferred cleanup call executed in LIFO order on every exit from the enclosing scope."""

    span: SourceSpan
    call: SExpr


@dc.dataclass(frozen=True, slots=True)
class SDeferStmts(SStmt):
    """Internal lowered cleanup block (from `try ... finally`) executed in LIFO order on enclosing scope exit."""

    span: SourceSpan
    stmts: tuple[SStmt, ...]


@dc.dataclass(frozen=True, slots=True)
class SRaise(SStmt):
    """Typed zero-cost `raise expr` (or bare `raise` inside an `except` handler)."""

    span: SourceSpan
    value: SExpr | None
    error_ty: SType | None


@dc.dataclass(frozen=True, slots=True)
class SExceptHandler:
    span: SourceSpan
    error_tys: tuple[SType, ...]
    catch_all: bool
    var_name: str | None
    var_ty: SType | None
    body: tuple[SStmt, ...]


@dc.dataclass(frozen=True, slots=True)
class STry(SStmt):
    """Structured `try / except / else / finally` lowered into zero-cost tagged returns & `SBlock` jumps."""

    span: SourceSpan
    body: tuple[SStmt, ...]
    handlers: tuple[SExceptHandler, ...]
    orelse: tuple[SStmt, ...] = ()
    finalbody: tuple[SStmt, ...] = ()


##
# Module-level declarations (`SParam`, `SGlobal`, `SStruct`, `SFn`, `SModule`).


@dc.dataclass(frozen=True, slots=True)
class SParam:
    name: str
    ty: SType


@dc.dataclass(frozen=True, slots=True)
class SGlobal:
    name: str
    ty: SType
    init: int | float | bool | None = None
    thread_local: bool = False
    const: bool = False
    export: bool = False
    extern: bool = False
    align: int | None = None


@dc.dataclass(frozen=True, slots=True)
class SStructField:
    name: str
    offset: int
    ty: SType


@dc.dataclass(frozen=True, slots=True)
class SStruct:
    name: str
    stype: StructSType
    size: int
    align: int
    fields: tuple[SStructField, ...]


@dc.dataclass(frozen=True, slots=True)
class SFn:
    name: str
    params: tuple[SParam, ...]
    ret_ty: SType
    body: tuple[SStmt, ...]
    span: SourceSpan
    export: bool = True
    inline: bool = False
    constructor: bool = False
    constructor_priority: int | None = None
    destructor: bool = False
    destructor_priority: int | None = None
    is_method: bool = False
    consumes_self: bool = False
    mutates_self: bool = False
    borrows_from: tuple[int, ...] = ()
    raises: tuple[SType, ...] = ()

    @property
    def sig(self) -> SFuncSig:
        return SFuncSig(
            params=tuple((p.name, p.ty) for p in self.params),
            ret=self.ret_ty,
            vararg=False,
            raises=self.raises,
        )


@dc.dataclass(frozen=True, slots=True)
class SModule:
    name: str
    target: TargetSpec
    records: RecordRegistry
    layout: LayoutCalculator
    structs: tuple[SStruct, ...]
    globals_: tuple[SGlobal, ...]
    functions: tuple[SFn, ...]
    extern_sigs: ta.Mapping[str, SFuncSig]
    extern_symbols: frozenset[str]

    def fn_by_name(self, name: str) -> SFn | None:
        for fn in self.functions:
            if fn.name == name:
                return fn
        return None

    def struct_by_name(self, name: str) -> SStruct | None:
        for st in self.structs:
            if st.name == name:
                return st
        return None
