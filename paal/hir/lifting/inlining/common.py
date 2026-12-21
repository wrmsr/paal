"""Shared constants, dataclasses, parameter-binding helpers, and lifter snapshot/rollback utilities for inlining."""
import opcode
import sys
import types
import typing as ta

from .... import _rt
from ....bytecode.codeattrs import code_bytes
from ....bytecode.codeattrs import code_varnames
from ....bytecode.codeattrs import has_cellvars
from ....bytecode.decoding import DecodedCode
from ....bytecode.decoding import DecodedInstr
from ....cpy.layout import object_layout
from ....utils import dataclasses as dc
from ...ir import ops as _ops
from ...ir.graphs import Block
from ...ir.ops import Null
from ...ir.reps import Rep
from ...ir.values import Phi
from ...ir.values import Value
from ...profiling.profile import EmptyProfile
from ...profiling.profile import Profile
from ..bigints import infer_profile_big_ints
from ..plans import CallPlans
from ..tracking import Entry
from ..tracking import Inline
from ..tracking import Local
from ..tracking import State


if ta.TYPE_CHECKING:
    from ..lifter.context import LiftContext


##


LiftInstrFn: ta.TypeAlias = ta.Callable[[DecodedInstr], None]


@dc.dataclass(frozen=True, kw_only=True, slots=True)
class InliningConfig:
    """Localized tuning knobs for CFG-level function splicing and call-out profitability."""

    max_bound_params: int = 16
    max_inline_depth: int = 4
    max_inline_depth_virtual: int = 5
    virtual_arg_extra_depth_instrs: int = 40
    max_inline_instrs: int = 84
    max_inline_instrs_virtual: int = 120
    max_inline_instrs_wrapper: int = 130
    max_inline_soft_instrs: int = 48
    max_inline_lifted_ops: int = 85
    max_inline_lifted_ops_virtual: int = 135
    tiny_inline_instrs: int = 18
    tiny_inline_lifted_ops: int = 20
    tiny_inline_eff_ops: int = 14
    max_total_spliced_ops_straight: int = 400
    max_total_spliced_ops_loop: int = 1600
    virtual_arg_budget_max_eff_ops: int = 55
    virtual_arg_budget_bonus_straight: int = 400
    virtual_arg_budget_bonus_loop: int = 800
    virtual_arg_callout_max_eff_ops: int = 40
    max_unconditional_callouts: int = 0
    max_mono_callouts: int = 1
    max_conditional_callouts: int = 2
    max_loop_callouts: int = 0
    max_varargs_wrapper_ops: int = 55


DEFAULT_INLINING_CONFIG = InliningConfig()


ITER_LOOP_KINDS: ta.Mapping[type, str] = frozendict({
    type(iter([])): 'list',
    type(iter(())): 'tuple',
    type(iter(range(0))): 'range',
    types.GeneratorType: 'generator',
})

ITER_ELEM_TYPES: ta.Mapping[type, type] = frozendict({
    type(iter(range(0))): int,
    type(iter(b'')): int,
    type(iter(bytearray())): int,
    type(iter('')): str,
})

COMPACT_LIMIT = 1 << 59

METHOD_FUNC = object_layout().method_func_offset
METHOD_SELF = object_layout().method_self_offset
CMETHOD_TYPE_ADDR = object_layout().cmethod_type_addr

NO_BOUND_SELF = object()

CO_OPTIMIZED = 0x01
CO_VARARGS = 0x04
CO_VARKEYWORDS = 0x08
CO_GENERATOR_FLAGS = 0x2A0  # CO_GENERATOR | CO_COROUTINE | CO_ASYNC_GENERATOR
CO_COROUTINE = 0x80
CO_NOT_PLAIN = 0x20 | 0x80 | 0x100 | 0x200  # generators, coroutines of each kind
RETURN_GENERATOR = opcode.opmap['RETURN_GENERATOR']
POP_TOP = opcode.opmap['POP_TOP']

# Pure read/guard/arithmetic ops whose cold exit inside a tiny zero-side-effect leaf splice can safely abort directly
# to the caller's `CALL` / `LOAD_ATTR` / `BINARY_OP` (`callee=None`, preserving `state.drops`) rather than emitting a
# `Resumed` block, `CheckBreaker`, `ran_python_at` type-fact barrier, and join-block merge.
PURE_LEAF_ABORT_OPS: tuple[type[_ops.Op], ...] = (
    # Guards
    _ops.GuardType,
    _ops.GuardClassVersion,
    _ops.GuardVersionSet,
    _ops.GuardFunction,
    _ops.GuardGlobal,
    _ops.GuardUnshadowed,
    _ops.GuardIs,
    _ops.GuardNonNull,
    _ops.GuardEmptyDict,
    _ops.GuardFieldIs,
    _ops.GuardNoDict,
    _ops.GuardListOrTuple,
    _ops.GuardTupleLen,
    _ops.GuardCFunction,
    _ops.GuardCell,
    _ops.GuardNoFrameObject,
    # Numbers, bitwise, bools, comparisons
    _ops.UnboxInt,
    _ops.UnboxFloat,
    _ops.UnboxNumber,
    _ops.UnboxIntIndex,
    _ops.BoolOf,
    _ops.BoolNot,
    _ops.BoolToInt,
    _ops.BoolBitop,
    _ops.IntBinary,
    _ops.IntUnary,
    _ops.IntAbs,
    _ops.IntCompare,
    _ops.IntCompareObj,
    _ops.IntBitop,
    _ops.IntBitCount,
    _ops.IntBitLength,
    _ops.IntMask,
    _ops.IntArithObj,
    _ops.IntToFloat,
    _ops.FloatBinary,
    _ops.FloatCompare,
    _ops.FloatNeg,
    _ops.FloatAbs,
    _ops.FloatToInt,
    _ops.FloatSqrt,
    _ops.FloatTrig,
    _ops.BoxInt,
    _ops.BoxFloat,
    _ops.BoxBool,
    _ops.Truth,
    _ops.IsNone,
    _ops.IsSame,
    _ops.IsTrue,
    _ops.IsTypeVersion,
    _ops.IsInstance,
    _ops.IsInstanceKnown,
    _ops.IsSubclass,
    _ops.IsSubclassKnown,
    _ops.AbcToken,
    _ops.Compare,
    _ops.PolyEq,
    # Pure reads (zero mutation, no dynamic __dict__ AttributeError fields)
    _ops.LoadMember,
    _ops.DictGet,
    _ops.ReadGlobal,
    _ops.LoadClass,
    _ops.LoadTypeName,
    _ops.LoadTupleItem,
    _ops.TupleItem,
    _ops.UnpackItem,
    _ops.UnpackList,
    _ops.ArrayLen,
    _ops.ArrayBuf,
    _ops.ArrayIntItem,
    _ops.ArrayDoubleItem,
    _ops.BytesItem,
    _ops.ByteArrayItem,
    _ops.StructPack,
    _ops.StructCheckOffset,
    _ops.StructUnpackBytes,
    _ops.StructUnpackByteArray,
    _ops.StrOrdItem,
    _ops.TypeOf,
    _ops.WeakrefGet,
    _ops.Ord,
    _ops.Chr,
    _ops.TupleEqual,
    _ops.Tuple2Eq,
    _ops.TupleCompare,
    _ops.StrEqual,
    _ops.BytesEqual,
    # Zero-allocation virtual wrappers
    _ops.VirtualTuple,
    _ops.VirtualEmptyDict,
    # Constants / trivial
    _ops.Const,
    _ops.ConstInt,
    _ops.ConstFloat,
    _ops.ConstBool,
    _ops.Null,
    _ops.Dup,
    _ops.Close,
)

MAX_BOUND_PARAMS = DEFAULT_INLINING_CONFIG.max_bound_params

# Zero-cost constants, ref bookkeeping, and guards that fold away or emit <=1 instruction after optimization;
# excluded when measuring effective lifted ops for caller splice budgets and tiny-inline classification.
BOOKKEEPING_INLINE_OPS: tuple[type[_ops.Op], ...] = (
    _ops.Const,
    _ops.ConstInt,
    _ops.ConstFloat,
    _ops.ConstBool,
    _ops.Null,
    _ops.Dup,
    _ops.Close,
    _ops.GuardCell,
    _ops.GuardClassVersion,
    _ops.GuardFunction,
    _ops.GuardGlobal,
    _ops.GuardUnshadowed,
    _ops.GuardNoDict,
    _ops.GuardType,
    _ops.GuardVersionSet,
    _ops.GuardIs,
)

MAX_INLINE_DEPTH = DEFAULT_INLINING_CONFIG.max_inline_depth
MAX_INLINE_DEPTH_VIRTUAL = DEFAULT_INLINING_CONFIG.max_inline_depth_virtual
VIRTUAL_ARG_EXTRA_DEPTH_INSTRS = DEFAULT_INLINING_CONFIG.virtual_arg_extra_depth_instrs
MAX_INLINE_INSTRS = DEFAULT_INLINING_CONFIG.max_inline_instrs
MAX_INLINE_INSTRS_VIRTUAL = DEFAULT_INLINING_CONFIG.max_inline_instrs_virtual
MAX_INLINE_INSTRS_WRAPPER = DEFAULT_INLINING_CONFIG.max_inline_instrs_wrapper
MAX_INLINE_SOFT_INSTRS = DEFAULT_INLINING_CONFIG.max_inline_soft_instrs
MAX_INLINE_LIFTED_OPS = DEFAULT_INLINING_CONFIG.max_inline_lifted_ops
MAX_INLINE_LIFTED_OPS_VIRTUAL = DEFAULT_INLINING_CONFIG.max_inline_lifted_ops_virtual
TINY_INLINE_INSTRS = DEFAULT_INLINING_CONFIG.tiny_inline_instrs
TINY_INLINE_LIFTED_OPS = DEFAULT_INLINING_CONFIG.tiny_inline_lifted_ops
TINY_INLINE_EFF_OPS = DEFAULT_INLINING_CONFIG.tiny_inline_eff_ops
MAX_TOTAL_SPLICED_OPS_STRAIGHT = DEFAULT_INLINING_CONFIG.max_total_spliced_ops_straight
MAX_TOTAL_SPLICED_OPS_LOOP = DEFAULT_INLINING_CONFIG.max_total_spliced_ops_loop
VIRTUAL_ARG_BUDGET_MAX_EFF_OPS = DEFAULT_INLINING_CONFIG.virtual_arg_budget_max_eff_ops
VIRTUAL_ARG_BUDGET_BONUS_STRAIGHT = DEFAULT_INLINING_CONFIG.virtual_arg_budget_bonus_straight
VIRTUAL_ARG_BUDGET_BONUS_LOOP = DEFAULT_INLINING_CONFIG.virtual_arg_budget_bonus_loop
VIRTUAL_ARG_CALLOUT_MAX_EFF_OPS = DEFAULT_INLINING_CONFIG.virtual_arg_callout_max_eff_ops

# Fresh allocation ops in a caller that PEA can virtualize when kept from escaping into a call boundary.
VIRTUAL_ARG_OPS: tuple[type[_ops.Op], ...] = (
    _ops.AllocInstance,
    _ops.CallRecord,
    _ops.BuildTuple,
    _ops.BuildList,
    _ops.BuildDict,
    _ops.BuildEmptyDict,
    _ops.VirtualTuple,
    _ops.VirtualList,
    _ops.VirtualDict,
    _ops.VirtualEmptyDict,
    _ops.VirtualRecord,
)

# Field/container ops on virtual arguments that PEA is expected to fold away after splicing.
PEA_ELIDABLE_OPS: tuple[type[_ops.Op], ...] = (
    _ops.LoadField,
    _ops.StoreField,
    _ops.LoadMember,
    _ops.StoreMember,
    _ops.TupleItem,
    _ops.LoadTupleItem,
    _ops.Item,
    _ops.ListAppend,
    _ops.StoreListInt,
    _ops.StoreDictItem,
    _ops.DictItem,
    _ops.DictGet,
    _ops.DictPop,
    _ops.Contains,
    _ops.Length,
    _ops.Truth,
)

# Callout ops that would escape any virtual argument passed as one of their operands.
ESCAPING_CALLOUT_OPS: tuple[type[_ops.Op], ...] = (
    _ops.Call,
    _ops.CallKnown,
    _ops.CallBound,
    _ops.CallC,
    _ops.CallEx,
    _ops.Generic,
    _ops.Leaf,
)

# Pure container allocations that never mutate external state when dropped on caller-side abort.
PURE_LOCAL_CONTAINER_OPS: tuple[type[_ops.Op], ...] = (
    _ops.BuildTuple,
    _ops.BuildList,
    _ops.BuildEmptyDict,
    _ops.BuildDict,
)

is_immortal: ta.Callable[[ta.Any], bool] = getattr(sys, '_is_immortal', lambda obj: False)

SLOT_WRITERS = frozenset({
    'LOAD_FAST_AND_CLEAR',
    'DELETE_FAST',
})

LOCAL_WRITERS = SLOT_WRITERS | frozenset({
    'MAKE_CELL',
    'COPY_FREE_VARS',
    'DELETE_DEREF',
})

STORES: ta.Mapping[str, ta.Callable[[int], int]] = frozendict({
    'STORE_FAST': lambda arg: arg,
    'STORE_FAST_LOAD_FAST': lambda arg: arg >> 4,
    'STORE_FAST_STORE_FAST': lambda arg: arg >> 4,
})

SPECULATED = frozenset({
    'LOAD_ATTR',
    'LOAD_SPECIAL',
    'LOAD_SUPER_ATTR',
    'STORE_ATTR',
    'DELETE_ATTR',
    'STORE_SUBSCR',
    'LOAD_GLOBAL',
    'CALL',
    'CALL_KW',
    'BINARY_OP',
    'COMPARE_OP',
    'CONTAINS_OP',
    'BUILD_MAP',
    'LIST_EXTEND',
    'TO_BOOL',
    'UNARY_INVERT',
    'UNARY_NEGATIVE',
    'UNPACK_SEQUENCE',
})

COMMON_CONSTANTS: tuple[object, ...] = tuple(opcode._common_constants)  # type: ignore[attr-defined]  # noqa: SLF001


##


@dc.dataclass(frozen=True, slots=True)
@dc.class_options(default_repr_fn='short')
class Exit:
    """One way out of a spliced body: where it returns."""

    block: Block    # the block it has got to
    state: State    # the body's state there
    held: Inline    # what the body holds there
    result: Entry


@dc.dataclass(slots=True)
class BodyArrival:
    block: Block = dc.field() | dc.field_options(repr_fn='short')
    state: State = dc.field() | dc.field_options(repr_fn='short')
    ctx: Inline = dc.field() | dc.field_options(repr_fn='short')


@dc.dataclass(slots=True)
class BodyJoin:
    arrivals: list[BodyArrival] = dc.field(default_factory=list) | dc.field_options(repr_fn='short')
    stack_phis: list[Phi | None] = dc.field(default_factory=list) | dc.field_options(repr_fn='short')
    local_phis: dict[int, Phi] = dc.field(default_factory=dict) | dc.field_options(repr_fn='short')
    deferred_phis: list[Phi | None] = dc.field(default_factory=list) | dc.field_options(repr_fn='short')
    entry_locals: list[Local] = dc.field(default_factory=list) | dc.field_options(repr_fn='short')
    opened: bool = False


@dc.dataclass(slots=True)
class SpliceBudget:
    """Mutable per-lifter spliced-op budget counter."""

    ops: int = 0


@dc.dataclass(slots=True)
class BoundParams:
    """Pre-validated compile-time positional, keyword, default, and kwdefault argument binding."""

    argcount: int
    kwonly: int
    npos: int
    kw_slots: list[tuple[int, int]]
    varkw_pairs: list[tuple[str, int]]
    pos_defaults: list[tuple[int, object]] = dc.field() | dc.field_options(repr_fn='short')
    kw_defaults: list[tuple[int, str, object]] = dc.field() | dc.field_options(repr_fn='short')


@dc.dataclass(slots=True)
class LifterSnapshot:
    """Snapshot of outer lifter state for clean commit or rollback across a splice attempt."""

    state: State = dc.field() | dc.field_options(repr_fn='short')
    code: types.CodeType
    profile: Profile = dc.field() | dc.field_options(repr_fn='short')
    inline: Inline | None = dc.field() | dc.field_options(repr_fn='short')
    at: dict[int, int] = dc.field() | dc.field_options(repr_fn='short')
    ordered: list[DecodedInstr] = dc.field() | dc.field_options(repr_fn='short')
    decoded: DecodedCode = dc.field() | dc.field_options(repr_fn='short')
    call_plans: CallPlans = dc.field() | dc.field_options(repr_fn='short')
    big_ints: frozenset[int] = dc.field() | dc.field_options(repr_fn='short')
    callee_despecialized: frozenset[int] = dc.field() | dc.field_options(repr_fn='short')
    callee_managed_dict: frozenset[int] = dc.field() | dc.field_options(repr_fn='short')
    start: Block = dc.field() | dc.field_options(repr_fn='short')
    ops_mark: int
    pins_mark: int
    assumptions_mark: int
    blocks_mark: int
    taken_mark: set[tuple[int, int]] = dc.field() | dc.field_options(repr_fn='short')


@dc.dataclass(slots=True)
class SplitSnapshot:
    """Snapshot of lifter state for clean rollback across a polymorphic or conjunction split."""

    start: Block = dc.field() | dc.field_options(repr_fn='short')
    base_state: State = dc.field() | dc.field_options(repr_fn='short')
    base_inline: Inline | None = dc.field() | dc.field_options(repr_fn='short')
    ops_mark: int
    pins_mark: int
    assumptions_mark: int
    blocks_mark: int
    saved_null_done: tuple[int, int] | None = dc.field() | dc.field_options(repr_fn='or_none')
    saved_taken: set[tuple[int, int]] = dc.field() | dc.field_options(repr_fn='short')
    saved_spliced: set[int] = dc.field() | dc.field_options(repr_fn='short')
    saved_held_back: int


##


def is_plain_code(code: types.CodeType) -> bool:
    """A function's code is of the kind whose call can be spliced at all (no generator/coroutine, no cellvars)."""

    # (a closure's is: its free variables are read from the cells of the function the body is of - which is
    # known as an object wherever a body is spliced. One that makes cells of its own is not.)
    return not (code.co_flags & CO_NOT_PLAIN or has_cellvars(code))


def is_plain_coro(code: types.CodeType) -> bool:
    """Whether `code` is a plain `CO_COROUTINE` starting with `RETURN_GENERATOR; POP_TOP` (no cellvars)."""

    cb = code_bytes(code)
    return (
        (code.co_flags & CO_NOT_PLAIN) == CO_COROUTINE and
        not has_cellvars(code) and
        len(cb) >= 4 and
        cb[0] == RETURN_GENERATOR and
        cb[2] == POP_TOP
    )


def copy_inline(c: Inline) -> Inline:
    return dc.replace(
        c,
        owned_locals=set(c.owned_locals),
        maybe_unbound=set(c.maybe_unbound),
        deferred=list(c.deferred),
    )


def phi_preserves_type(val: Value, root: Phi, want_cls: type) -> bool:
    seen: set[Value] = set()
    work: list[Value] = [val]
    while work:
        cur = work.pop()
        while isinstance(cur, _ops.Dup):
            cur = cur.args[0]
        if cur is root or cur.type is want_cls or cur in seen:
            continue
        seen.add(cur)
        if isinstance(cur, Phi) and cur.incoming:
            work.extend(cur.incoming)
        else:
            return False
    return True


def is_virtual_arg(val: Value) -> bool:
    """Whether `val` originates from a fresh PEA-virtualizable allocation in the caller."""

    cur: Value = val
    while isinstance(cur, _ops.Dup):
        cur = cur.args[0]

    if isinstance(cur, VIRTUAL_ARG_OPS):
        return True

    if isinstance(cur, Phi) and cur.incoming:
        for inc in cur.incoming:
            c = inc
            while isinstance(c, _ops.Dup):
                c = c.args[0]
            if isinstance(c, VIRTUAL_ARG_OPS):
                return True

    return False


def called_as_type(cls: type) -> bool:
    """Whether `cls`'s metaclass calls it as `type` does (no custom `__call__` above `type`)."""

    meta_mro = type(cls).__mro__
    return all('__call__' not in k.__dict__ for k in meta_mro if k is not type and k is not object)


def returns_only_none(decoded: DecodedCode, code: types.CodeType) -> bool:
    """Whether every RETURN_VALUE in `decoded` is immediately preceded by loading `None`."""

    consts = code.co_consts
    for block in decoded.blocks:
        for i, ins in enumerate(block.instrs):
            if ins.opinfo.name != 'RETURN_VALUE':
                continue
            if i == 0:
                return False
            prev = block.instrs[i - 1]
            pname = prev.opinfo.name
            if pname == 'LOAD_COMMON_CONSTANT':
                if COMMON_CONSTANTS[prev.oparg] is not None:
                    return False
            elif pname == 'LOAD_CONST':
                if consts[prev.oparg] is not None:
                    return False
            else:
                return False

    return True


def bind_call_params(
        code: types.CodeType,
        func_defaults: tuple[object, ...] | None,
        func_kwdefaults: dict[str, object] | None,
        nparams: int,
        kwnames: tuple[object, ...],
        *,
        allow_varargs: bool,
        allow_varkw: bool,
) -> BoundParams | None:
    """Validate and compute compile-time parameter bindings before touching the graph."""

    argcount = code.co_argcount
    posonly = code.co_posonlyargcount
    kwonly = code.co_kwonlyargcount
    nkw = len(kwnames)
    if (
        nkw > nparams or
        any(type(k) is not str for k in kwnames) or
        len(set(kwnames)) != nkw
    ):
        return None

    npos = nparams - nkw
    if npos > argcount and not allow_varargs:
        return None
    if allow_varargs and npos - argcount > 8:
        return None

    defaults = func_defaults or ()
    kw_slots: list[tuple[int, int]] = []
    varkw_pairs: list[tuple[str, int]] = []
    param_names = code_varnames(code)
    total_named = argcount + kwonly
    filled = [False] * total_named
    for i in range(min(npos, argcount)):
        filled[i] = True

    for j_kw, k_obj in enumerate(kwnames):
        k_name = ta.cast(str, k_obj)
        idx = -1
        for cand in range(posonly, total_named):
            if param_names[cand] == k_name:
                idx = cand
                break

        if idx < 0:
            if allow_varkw and len(varkw_pairs) < 8:
                varkw_pairs.append((k_name, j_kw))
                continue
            return None
        if filled[idx]:
            return None
        filled[idx] = True
        kw_slots.append((idx, j_kw))

    first_default = argcount - len(defaults)
    pos_defaults: list[tuple[int, object]] = []
    for i in range(argcount):
        if not filled[i]:
            if i < first_default:
                return None
            pos_defaults.append((i, defaults[i - first_default]))

    kw_defaults: list[tuple[int, str, object]] = []
    for i in range(argcount, total_named):
        if not filled[i]:
            pname = param_names[i]
            if (
                type(func_kwdefaults) is not dict or
                pname not in func_kwdefaults or
                not _rt.global_watch_available() or
                not is_immortal(pname)
            ):
                return None

            kw_val = func_kwdefaults[pname]
            if type(kw_val) is types.LazyImportType:
                return None
            kw_defaults.append((i, pname, kw_val))

    return BoundParams(
        argcount=argcount,
        kwonly=kwonly,
        npos=npos,
        kw_slots=kw_slots,
        varkw_pairs=varkw_pairs,
        pos_defaults=pos_defaults,
        kw_defaults=kw_defaults,
    )


def save_lifter_state(ctx: LiftContext) -> LifterSnapshot:
    start = ctx.cur
    return LifterSnapshot(
        state=ctx.state,
        code=ctx.code,
        profile=ctx.profile,
        inline=ctx.inline,
        at=ctx.at,
        ordered=ctx.ordered,
        decoded=ctx.decoded,
        call_plans=ctx.call_plans,
        big_ints=ctx.big_ints,
        callee_despecialized=ctx.callee_despecialized,
        callee_managed_dict=ctx.callee_managed_dict,
        start=start,
        ops_mark=len(start.ops),
        pins_mark=len(ctx.graph.pins),
        assumptions_mark=len(ctx.graph.class_assumptions),
        blocks_mark=len(ctx.graph.blocks),
        taken_mark=set(ctx.taken),
    )


def restore_lifter_outer(ctx: LiftContext, snap: LifterSnapshot) -> None:
    """Restore outer callee environment after a successful splice (caller updates `ctx.state` itself)."""

    ctx.code = snap.code
    ctx.profile = snap.profile
    ctx.inline = snap.inline
    ctx.at = snap.at
    ctx.ordered = snap.ordered
    ctx.decoded = snap.decoded
    ctx.call_plans = snap.call_plans
    ctx.big_ints = snap.big_ints
    ctx.callee_despecialized = snap.callee_despecialized
    ctx.callee_managed_dict = snap.callee_managed_dict


def rollback_lifter(ctx: LiftContext, snap: LifterSnapshot) -> None:
    """Undo every graph and lifter mutation made since `snap`."""

    ctx.cur = snap.start
    ctx.null_done = None
    snap.start.term = None
    del snap.start.ops[snap.ops_mark:]
    del ctx.graph.pins[snap.pins_mark:]
    del ctx.graph.class_assumptions[snap.assumptions_mark:]
    ctx.graph.truncate_blocks(snap.blocks_mark)
    ctx.taken = snap.taken_mark
    ctx.state = snap.state
    restore_lifter_outer(ctx, snap)


def install_callee_env(
        ctx: LiftContext,
        inner: State,
        code: types.CodeType,
        inline_ctx: Inline,
        decoded: DecodedCode,
        profile: Profile | None,
        callee_calls: CallPlans,
) -> None:
    """Switch `ctx` into a callee's code, profile, call plans, and instruction table."""

    ctx.state, ctx.code, ctx.inline = inner, code, inline_ctx
    ctx.profile = profile if profile is not None else EmptyProfile()
    ctx.big_ints = (
        profile.big_int_sites() | infer_profile_big_ints(code, decoded, profile)
        if profile is not None else
        frozenset()
    )
    ctx.callee_despecialized = profile.despecialized_sites() if profile is not None else frozenset()
    ctx.callee_managed_dict = profile.managed_dict_sites() if profile is not None else frozenset()
    ctx.call_plans = callee_calls
    ctx.ordered = sorted(decoded.instrs, key=lambda i: i.offset)
    ctx.at = {i.offset: n for n, i in enumerate(ctx.ordered)}
    ctx.decoded = decoded


def save_split_state(ctx: LiftContext) -> SplitSnapshot:
    start = ctx.cur
    return SplitSnapshot(
        start=start,
        base_state=ctx.state,
        base_inline=ctx.inline,
        ops_mark=len(start.ops),
        pins_mark=len(ctx.graph.pins),
        assumptions_mark=len(ctx.graph.class_assumptions),
        blocks_mark=len(ctx.graph.blocks),
        saved_null_done=ctx.null_done,
        saved_taken=set(ctx.taken),
        saved_spliced=set(ctx.graph.spliced),
        saved_held_back=ctx.graph.held_back,
    )


def rollback_split(ctx: LiftContext, snap: SplitSnapshot) -> bool:
    ctx.cur = snap.start
    ctx.state = snap.base_state
    ctx.inline = snap.base_inline
    snap.start.term = None
    del snap.start.ops[snap.ops_mark:]
    del ctx.graph.pins[snap.pins_mark:]
    del ctx.graph.class_assumptions[snap.assumptions_mark:]
    ctx.graph.truncate_blocks(snap.blocks_mark)
    ctx.null_done = snap.saved_null_done
    ctx.taken = snap.saved_taken
    ctx.graph.spliced = snap.saved_spliced
    ctx.graph.held_back = snap.saved_held_back
    return False


def merge_deferred_phis(
        ctx: LiftContext,
        cur: Block,
        ends: ta.Sequence[tuple[Block, State]],
        added_deferred: ta.Sequence[list[Value]],
        outer_inline: Inline,
) -> None:
    """Merge per-exit deferred releases into `outer_inline.deferred` with phis at `cur`."""

    max_def = max((len(a) for a in added_deferred), default=0)
    for j in range(max_def):
        incoming = [
            added[j] if j < len(added) else ctx.emit_at(Null(), block=end_blk)
            for (end_blk, _), added in zip(ends, added_deferred)
        ]
        if all(v is incoming[0] for v in incoming):
            outer_inline.deferred.append(incoming[0])
        else:
            phi = ta.cast(Phi, ctx.graph.add(Phi(rep=Rep.REF)))
            phi.incoming.extend(incoming)
            cur.phis.append(phi)
            outer_inline.deferred.append(phi)
