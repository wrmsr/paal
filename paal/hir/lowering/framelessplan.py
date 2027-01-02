"""
Frameless and typed unboxed-int register-passing eligibility & signature planning.

Pure HIR graph analysis deciding:
- Whether a code object qualifies for a frameless entry (`can_frameless`, `can_frameless_coro`),
- Which cold dead-end / unprofiled blocks bail out instead of blocking frameless lowering (`frameless_active_plan`),
- Which arguments and return values qualify for raw s59 `int64_t` passing (`compute_unboxed_sig`), and
- Which callee `state_addr`s are solely blocking frameless / unboxed eligibility (`frameless_waiting_states`,
  `unboxed_waiting_states`).
"""
import ctypes as ct
import opcode
import types
import typing as ta

from ... import _rt
from ...bytecode.codeattrs import code_bytes
from ...bytecode.codeattrs import has_cellvars
from ...bytecode.codeattrs import has_freevars
from ...mir.nodes import Ty
from ...utils import check
from ...utils import dataclasses as dc
from ..ir.graphs import Block
from ..ir.graphs import Branch
from ..ir.graphs import Dispatch
from ..ir.graphs import ForIter
from ..ir.graphs import Graph
from ..ir.graphs import Jump
from ..ir.graphs import Leave
from ..ir.graphs import Raise
from ..ir.graphs import Return
from ..ir.graphs import Send
from ..ir.graphs import dominates
from ..ir.graphs import dominators
from ..ir.ops import UNBOXED_MAX_OUT
from ..ir.ops import UNBOXED_MULTI_RECORD
from ..ir.ops import UNBOXED_MULTI_TUPLE
from ..ir.ops import UNBOXED_RET_FLOAT
from ..ir.ops import UNBOXED_RET_INT
from ..ir.ops import UNBOXED_RET_MULTI
from ..ir.ops import UNBOXED_RET_OBJ
from ..ir.ops import UNBOXED_SLOT_BOOL
from ..ir.ops import UNBOXED_SLOT_FLOAT
from ..ir.ops import UNBOXED_SLOT_INT
from ..ir.ops import UNBOXED_SLOT_REF
from ..ir.ops import AllocInstance
from ..ir.ops import ArrayAppendInt
from ..ir.ops import ArrayCacheLoad
from ..ir.ops import ArrayCacheSuspend
from ..ir.ops import ArrayPopInt
from ..ir.ops import ArrayUnlock
from ..ir.ops import BoxBool
from ..ir.ops import BoxFloat
from ..ir.ops import BoxInt
from ..ir.ops import BuildIntList
from ..ir.ops import BuildTuple
from ..ir.ops import ByteArrayExtend
from ..ir.ops import ByteArrayExtendZero
from ..ir.ops import BytesItem
from ..ir.ops import Call
from ..ir.ops import CallBound
from ..ir.ops import CallBuiltin
from ..ir.ops import CallC
from ..ir.ops import CallGetter
from ..ir.ops import CallKnown
from ..ir.ops import CallLruCache
from ..ir.ops import CallRecord
from ..ir.ops import Close
from ..ir.ops import Const
from ..ir.ops import CopyFreeVars
from ..ir.ops import DictPop
from ..ir.ops import Generic
from ..ir.ops import GuardNonNull
from ..ir.ops import GuardType
from ..ir.ops import IntAbs
from ..ir.ops import IntBinary
from ..ir.ops import IntListItem
from ..ir.ops import IntListStore
from ..ir.ops import IntWideChain
from ..ir.ops import Item
from ..ir.ops import Leaf
from ..ir.ops import ListAppend
from ..ir.ops import ListExtend
from ..ir.ops import ListReversePrefix
from ..ir.ops import LoadField
from ..ir.ops import LoadLocal
from ..ir.ops import LoadMember
from ..ir.ops import LoadStack
from ..ir.ops import LoadTupleItem
from ..ir.ops import MaterializeLocal
from ..ir.ops import Op
from ..ir.ops import Release
from ..ir.ops import SetAdd
from ..ir.ops import SetDiscard
from ..ir.ops import SetFuncAttr
from ..ir.ops import SetIorSub
from ..ir.ops import StoreArrayDouble
from ..ir.ops import StoreArrayInt
from ..ir.ops import StoreByteArrayItem
from ..ir.ops import StoreDictItem
from ..ir.ops import StoreField
from ..ir.ops import StoreListInt
from ..ir.ops import StoreListSlice
from ..ir.ops import StoreLocal
from ..ir.ops import StoreMember
from ..ir.ops import StructPackInto
from ..ir.ops import StructUnpackBytes
from ..ir.ops import SwapLocal
from ..ir.ops import TupleFloatItem
from ..ir.ops import TupleIntItem
from ..ir.ops import TupleItem
from ..ir.ops import UnboxedRetShape
from ..ir.ops import UnboxFloat
from ..ir.ops import UnboxInt
from ..ir.ops import UnboxIntIndex
from ..ir.ops import UnboxNumber
from ..ir.ops import WeakrefNew
from ..ir.ops import is_exact_i64_val
from ..ir.ops import is_s59_int
from ..ir.ops import pack_unboxed_sig
from ..ir.ops import unboxed_shape_hash
from ..ir.ops import unpack_unboxed_sig_full
from ..ir.optraits import VIRTUAL_LOOP_ITER_SET
from ..ir.reps import Rep
from ..ir.states import FrameState
from ..ir.values import Phi
from ..ir.values import Value
from ..matching import CompiledMatcher
from .framelessrules import FRAMELESS_MAX_ARGS
from .framelessrules import FramelessAllowCtx
from .framelessrules import default_frameless_allow_matcher
from .framelessrules import is_despecialized_call


##
# Sentinels, localized config, and eligibility tables


# Small invalid-pointer sentinels returned by `fast_frameless_entry` so callers distinguish all three
# rare paths (`NULL == 0`, `DEOPT == 2`, `RESUME == 4`) from a valid `PyObject *` in one `u64(res) > 4` check.
FRAMELESS_DEOPT: int = 2
FRAMELESS_RESUME: int = 4
FRAMELESS_THROW_LEAF: int = -2
FRAMELESS_SOFT_DEOPT: int = -3
FRAMELESS_CTOR_RESULT: int = 1 << 28
FRAMELESS_DISCARD_RESULT: int = 1 << 29
FRAMELESS_PUSH_NULL: int = 1 << 30
FRAMELESS_BOOL_RESULT: int = 1 << 31
FRAMELESS_BOOL_NOT_RESULT: int = 1 << 32
FRAMELESS_LEN_RESULT: int = 1 << 33
FRAMELESS_GETATTR_HOOK: int = 1 << 34
FRAMELESS_POST_POP_SHIFT: int = 35


@dc.dataclass(frozen=True, kw_only=True, slots=True)
class FramelessConfig:
    """Localized tuning thresholds for frameless and unboxed register-passing entries."""

    max_locals: int = 48
    max_blocks: int = 128
    max_machine_bytes: int = 98304
    unboxed_max_machine_bytes: int = 36864
    max_args: int = FRAMELESS_MAX_ARGS


DEFAULT_FRAMELESS_CONFIG = FramelessConfig()

FRAMELESS_MAX_LOCALS: int = DEFAULT_FRAMELESS_CONFIG.max_locals
FRAMELESS_MAX_BLOCKS: int = DEFAULT_FRAMELESS_CONFIG.max_blocks
FRAMELESS_MAX_MACHINE_BYTES: int = DEFAULT_FRAMELESS_CONFIG.max_machine_bytes

# Return-value sentinels when `ret_kind == UNBOXED_RET_INT`.
# Valid HIR `Rep.INT` values lie strictly in [-2**59, 2**59 - 1], disjoint from [-2**63, -2**63 + 7].
# Callers distinguish normal s59 int64_t returns with a single signed `csgtl(res, UNBOXED_INT_OK_MIN)` check.
UNBOXED_INT_ERR: int = -(1 << 63)
UNBOXED_INT_DEOPT: int = -(1 << 63) + 2
UNBOXED_INT_RESUME: int = -(1 << 63) + 4
UNBOXED_INT_OK_MIN: int = -(1 << 63) + 7

UNBOXED_MAX_MACHINE_BYTES: int = DEFAULT_FRAMELESS_CONFIG.unboxed_max_machine_bytes

_CO_OPTIMIZED = 0x0001
_CO_NEWLOCALS = 0x0002
_CO_VARARGS = 0x0004
_CO_VARKEYWORDS = 0x0008
_CO_COROUTINE = 0x0080
_CO_GEN_FLAGS = 0x0020 | 0x0080 | 0x0100 | 0x0200
_OP_RETURN_GENERATOR = opcode.opmap['RETURN_GENERATOR']
_OP_POP_TOP = opcode.opmap['POP_TOP']

_IMPURE_CORO_OPS: tuple[type[Op], ...] = (
    StoreField,
    StoreMember,
    StoreDictItem,
    StoreListInt,
    StoreListSlice,
    StoreArrayInt,
    StoreArrayDouble,
    ArrayAppendInt,
    ArrayPopInt,
    StoreByteArrayItem,
    StructPackInto,
    ListAppend,
    ListExtend,
    ByteArrayExtend,
    ByteArrayExtendZero,
    ListReversePrefix,
    DictPop,
    SetAdd,
    SetDiscard,
    SetFuncAttr,
    SetIorSub,
    CallBound,
    CallGetter,
)

# Ops whose frameless cold exits pass `offset` / `pending_drop` / `pop_stack` or throw (cannot take the
# `not state.callee.done` fast-abort branch in `emit_resume_exit`, so `ctor_inst`/`push_null`/`discard_result`
# on `state.callee` remain disallowed on them).
_NON_LEAF_ABORT_OPS: tuple[type[Op], ...] = (
    Call,
    CallKnown,
    CallBound,
    CallGetter,
    CallC,
    CallBuiltin,
    CallRecord,
    AllocInstance,
    WeakrefNew,
    Release,
)

# Reprofilable ops that remain `Generic`/`Leaf` only on branches never taken during profiling (zero samples):
# bailing on a non-loop cold branch (that does not dominate any `Return` and is not in `graph.despecialized`)
# lets the hot path run frameless, while `hir_frameless_finish` notes & reprofiles it if ever taken later.
_COLD_BAIL_UNPROFILED_OPS: frozenset[str] = frozenset({
    'LOAD_ATTR',
    'STORE_ATTR',
    'DELETE_ATTR',
    'BINARY_OP',
    'COMPARE_OP',
    'CONTAINS_OP',
    'TO_BOOL',
    'STORE_SUBSCR',
    'UNPACK_SEQUENCE',
    'GET_ITER',
    'UNARY_NEGATIVE',
    'UNARY_INVERT',
})


##
# Reachability & active-block pruning


def _dead_end_blocks(order: ta.Sequence[Block]) -> set[Block]:
    """Blocks from which every control-flow path ends in `Raise` or `Leave` (never reaching `Return`)."""

    dead: set[Block] = {b for b in order if isinstance(b.term, (Raise, Leave))}
    changed = True
    while changed:
        changed = False
        for b in order:
            if b in dead:
                continue

            term = b.term
            if isinstance(term, (Jump, Branch)):
                succs = term.successors()
                if succs and all(s in dead for s in succs):
                    dead.add(b)
                    changed = True

    return dead


def _cold_bail_blocks(raw_order: list[Block]) -> tuple[set[Block], set[Block], set[Block]]:
    """Return `(dead_ends, cold_branches, cold_loops)` eligible for cold frameless bailout on disallowed ops."""

    dead_ends = _dead_end_blocks(raw_order)
    ret_blocks = [b for b in raw_order if isinstance(b.term, Return)]
    if not ret_blocks:
        return dead_ends, set(), set()

    idom = dominators(raw_order)
    entry = raw_order[0]
    backedges: list[tuple[Block, Block]] = []
    for u in raw_order:
        if u.term is not None:
            for v in u.term.successors():
                if v in idom and dominates(idom, v, u):
                    backedges.append((u, v))

    cold_branches: set[Block] = set()
    cold_loops: set[Block] = set()
    for b in raw_order:
        if b is entry or b in dead_ends:
            continue

        if b.loop:
            enclosing = [hdr for latch, hdr in backedges if dominates(idom, hdr, b) and dominates(idom, b, latch)]
            if enclosing:
                if all(not all(dominates(idom, hdr, rb) for rb in ret_blocks) for hdr in enclosing):
                    cold_loops.add(b)
                continue

        if not all(dominates(idom, b, rb) for rb in ret_blocks):
            cold_branches.add(b)

    return dead_ends, cold_branches, cold_loops


def _can_bail_frameless_op(
        op: Op,
        blk: Block,
        graph: Graph,
        dead_ends: set[Block],
        cold_branches: set[Block],
        cold_loops: set[Block],
) -> bool:
    if op.state is None:
        return False

    if blk in dead_ends:
        return True

    if op.state.callee is not None or op.state.instr.offset in graph.despecialized:
        return False

    if blk in cold_branches:
        if isinstance(op, (Generic, Leaf)) and op.instr.opinfo.name in _COLD_BAIL_UNPROFILED_OPS:
            return True
        return isinstance(op, Call) and op.instr.offset in graph.never_called

    if blk in cold_loops:
        if (
            isinstance(op, (Generic, Leaf)) and
            op.instr.opinfo.name in _COLD_BAIL_UNPROFILED_OPS and
            op.instr.offset in graph.never_profiled
        ):
            return True
        return isinstance(op, Call) and op.instr.offset in graph.never_called

    return False


def frameless_active_plan(
        graph: Graph,
        self_code_addr: int,
        self_state_addr: int,
) -> tuple[list[Block], dict[Block, Op]]:
    """
    Compute the pruned active block order and per-block cold bailout ops for a frameless entry.
    Any block in `dead_ends`, `cold_branches`, or unexecuted `cold_loops` that hits a disallowed bail-eligible op
    exits via `emit_resume_exit(op.state)` and does not expand its successors, pruning dead error subgraphs.
    """

    raw_order = frameless_reachable(graph)
    if not raw_order:
        return [], {}

    dead_ends, cold_branches, cold_loops = _cold_bail_blocks(raw_order)
    bailed_at: dict[Block, Op] = {}
    for blk in raw_order:
        for op in blk.ops:
            if not is_frameless_op_allowed(
                    op,
                    self_code_addr=self_code_addr,
                    self_state_addr=self_state_addr,
                    block=blk,
                    despecialized=graph.despecialized,
            ):
                if _can_bail_frameless_op(op, blk, graph, dead_ends, cold_branches, cold_loops):
                    bailed_at[blk] = op
                break

    if not bailed_at:
        return raw_order, bailed_at

    start = raw_order[0]
    seen: set[Block] = {start}
    post: list[Block] = []
    stack: list[tuple[Block, int]] = [(start, 0)]
    while stack:
        blk, idx = stack.pop()
        succs = () if blk in bailed_at else (blk.term.successors() if blk.term is not None else ())
        if idx < len(succs):
            stack.append((blk, idx + 1))
            nxt = succs[idx]
            if nxt not in seen:
                seen.add(nxt)
                stack.append((nxt, 0))
        else:
            post.append(blk)

    post.reverse()
    active_set = set(post)
    pruned_bailed = {blk: op for blk, op in bailed_at.items() if blk in active_set}
    return post, pruned_bailed


def op_never_leaves(op: Op) -> bool:
    """True for ops whose frameless lowering never leaves or consults `op.state`."""

    return (
        isinstance(op, (ArrayUnlock, ArrayCacheLoad, ArrayCacheSuspend)) or
        (isinstance(op, StoreField) and op.fresh) or
        (isinstance(op, (LoadMember, StoreMember, StructUnpackBytes)) and op.state is None) or
        (isinstance(op, (IntBinary, IntAbs)) and not op.checked) or
        (isinstance(op, BuildIntList) and not op.repeat) or
        (isinstance(op, (TupleIntItem, TupleFloatItem, BytesItem, IntListItem, IntListStore)) and not op.checked) or
        (isinstance(op, IntWideChain) and not op.can_leave)
    )


def is_frameless_op_allowed(
        op: Op,
        *,
        self_code_addr: int = 0,
        self_state_addr: int = 0,
        block: Block | None = None,
        despecialized: frozenset[int] = frozenset(),
        matcher: CompiledMatcher | None = None,
) -> bool:
    """Whether `op` can be lowered directly inside a frameless entry (outside a cold `Raise` exit tail)."""

    dispatch = (matcher or default_frameless_allow_matcher()).table
    fn = dispatch.get(type(op))
    if fn is None:
        return True

    return bool(fn(FramelessAllowCtx(self_code_addr, self_state_addr, block, despecialized), op))


##
# Eligibility checks


def _check_frameless(
        graph: Graph,
        code: types.CodeType,
        *,
        config: FramelessConfig = DEFAULT_FRAMELESS_CONFIG,
) -> tuple[bool, tuple[int, ...]]:
    """
    Check whether `graph`/`code` can emit a frameless entry.
    Returns `(eligible, waiting_state_addrs)`: when `eligible` is False ONLY because one or more `CallKnown` /
    `CallBound` callees do not yet have `state_frameless_status == 1`, `waiting_state_addrs` lists their
    `state_addr`s so the engine can retier this caller once those callees gain frameless entries.
    """

    if graph.observed:
        return False, ()

    flags = code.co_flags
    if flags & (_CO_GEN_FLAGS | _CO_VARARGS | _CO_VARKEYWORDS):
        return False, ()

    if (flags & (_CO_OPTIMIZED | _CO_NEWLOCALS)) != (_CO_OPTIMIZED | _CO_NEWLOCALS):
        return False, ()

    if has_cellvars(code):
        return False, ()

    nparams = code.co_argcount + code.co_kwonlyargcount
    if not (0 <= nparams <= config.max_args):
        return False, ()

    if code.co_nlocals > config.max_locals:
        return False, ()

    root_term = graph.entry.term
    if isinstance(root_term, Dispatch) and (root_term.resumes or graph.entry.ops):
        return False, ()

    raw_order = frameless_reachable(graph)
    if len(raw_order) > config.max_blocks:
        return False, ()

    raw_rset = set(raw_order)
    self_code_addr = id(code)
    self_state_addr = _rt.code_state_addr(code)
    order, bailed_at = frameless_active_plan(graph, self_code_addr, self_state_addr)
    for blk in order:
        if blk.phis and any(p not in raw_rset for p in blk.preds):
            return False, ()

    waits: list[int] = []
    for blk in order:
        term = blk.term
        bail_op = bailed_at.get(blk)
        if bail_op is None:
            if isinstance(term, Dispatch):
                if term.resumes:
                    return False, ()

            elif isinstance(term, ForIter):
                if not (
                    term.state.callee is None and
                    (
                        (term.viter is not None and type(term.viter) in VIRTUAL_LOOP_ITER_SET) or
                        (
                            len(term.state.stack) >= 2 and
                            type(term.state.stack[-2].value) in VIRTUAL_LOOP_ITER_SET
                        )
                    )
                ):
                    return False, ()

            elif not isinstance(term, (Jump, Branch, Return, Leave, Raise)):
                return False, ()

        states: list[tuple[Op | Leave | None, FrameState]] = []
        bailed = False
        for op in blk.ops:
            if op is bail_op:
                states.append((None, check.not_none(op.state)))
                bailed = True
                break

            if not is_frameless_op_allowed(
                op,
                self_code_addr=self_code_addr,
                self_state_addr=self_state_addr,
                block=blk,
                despecialized=graph.despecialized,
            ):
                # Check if blocked SOLELY by a callee without a frameless entry yet.
                if (
                    isinstance(op, CallKnown) and
                    is_frameless_op_allowed(
                        op,
                        self_code_addr=0,
                        self_state_addr=0,
                        block=blk,
                        despecialized=graph.despecialized,
                    ) and
                    op.code_addr != self_code_addr and
                    op.state_addr
                ):
                    waits.append(op.state_addr)
                    if op.state is not None:
                        states.append((op, op.state))
                    continue

                if (
                    isinstance(op, (CallBound, CallGetter)) and
                    is_frameless_op_allowed(
                        op,
                        self_code_addr=0,
                        self_state_addr=0,
                        block=blk,
                        despecialized=graph.despecialized,
                    ) and
                    op.state_addr != self_state_addr and
                    op.state_addr
                ):
                    waits.append(op.state_addr)
                    if op.state is not None:
                        states.append((op, op.state))
                    continue

                return False, ()

            if op.state is not None and not op_never_leaves(op):
                states.append((op, op.state))

        if not bailed and isinstance(term, (Leave, Raise, ForIter)) and term.state is not None:
            states.append((term if isinstance(term, Leave) else None, term.state))

        for src_op, st in states:
            if st.callee is not None:
                # Pure leaf-leave ops with `not st.callee.done` always abort straight to `self` at `st.instr.offset`
                # without pushing any callee frame (so `ctor_inst`/`push_null`/`discard_result` are never used).
                # Pure exception-only ops (`AllocInstance`/`WeakrefNew`) whose entire spliced callee chain has no
                # exception handlers always unwind with `FRAMELESS_THROW_LEAF` (`result=NULL`), never returning
                # normally through `ctor_inst`/`push_null`/`discard_result`.
                leaf_abort_only = (
                    not st.callee.done and
                    src_op is not None and
                    (isinstance(src_op, CallLruCache) or not isinstance(src_op, _NON_LEAF_ABORT_OPS))
                )
                throw_only = (
                    isinstance(src_op, (AllocInstance, WeakrefNew)) and
                    src_op.instr.handler is None and
                    all(cf.instr.handler is None for cf in st.callee.chain())
                )
                if not leaf_abort_only and not throw_only:
                    for cf in st.callee.chain():
                        if cf.ctor_inst is not None:
                            return False, ()

    if waits:
        return False, tuple(dict.fromkeys(waits))

    return True, ()


def can_frameless(graph: Graph, code: types.CodeType) -> bool:
    """Whether `graph`/`code` can safely emit a frameless register-passing entry alongside its normal entry."""

    return _check_frameless(graph, code)[0]


def frameless_block_overflow(
        graph: Graph,
        code: types.CodeType,
        *,
        config: FramelessConfig = DEFAULT_FRAMELESS_CONFIG,
) -> int:
    """
    Return `len(frameless_reachable(graph)) - config.max_blocks` when `code` satisfies all static frameless
    preconditions and exceeds `config.max_blocks`, else `0`. Used by post-lift splice retraction to rescue `[FL]`.
    """

    if graph.observed:
        return 0

    flags = code.co_flags
    if flags & (_CO_GEN_FLAGS | _CO_VARARGS | _CO_VARKEYWORDS):
        return 0

    if (flags & (_CO_OPTIMIZED | _CO_NEWLOCALS)) != (_CO_OPTIMIZED | _CO_NEWLOCALS):
        return 0

    if has_cellvars(code):
        return 0

    nparams = code.co_argcount + code.co_kwonlyargcount
    if not (0 <= nparams <= config.max_args):
        return 0

    if code.co_nlocals > config.max_locals:
        return 0

    root_term = graph.entry.term
    if isinstance(root_term, Dispatch) and (root_term.resumes or graph.entry.ops):
        return 0

    raw_len = len(frameless_reachable(graph))
    return raw_len - config.max_blocks if raw_len > config.max_blocks else 0


def frameless_waiting_states(graph: Graph, code: types.CodeType) -> tuple[int, ...]:
    """Callee `state_addr`s solely blocking `can_frameless(graph, code)` or coroutine sync-await elision."""

    waits = _check_frameless(graph, code)[1]
    if waits:
        return waits

    if graph.observed or (code.co_flags & _CO_GEN_FLAGS) != _CO_COROUTINE:
        return ()

    reachable = graph.reachable()
    if not any(isinstance(blk.term, Send) for blk in reachable):
        return ()

    self_state_addr = _rt.code_state_addr(code)
    coro_waits: list[int] = []
    seen: set[int] = set()
    for blk in reachable:
        for op in blk.ops:
            if (
                isinstance(op, CallKnown) and
                op.is_generator and
                not is_despecialized_call(op, graph.despecialized) and
                op.exact and
                op.self_known and
                not op.await_coro and
                op.state_addr and
                op.state_addr != self_state_addr and
                op.state_addr not in seen and
                op.args and
                isinstance(op.args[0], Const) and
                type(op.args[0].obj) is types.FunctionType and
                (op.args[0].obj.__code__.co_flags & _CO_GEN_FLAGS) == _CO_COROUTINE and
                _rt.state_frameless_status(op.state_addr) != -1
            ):
                seen.add(op.state_addr)
                coro_waits.append(op.state_addr)

    return tuple(coro_waits)


##
# Typed unboxed signature & multi-return shape planning


def _is_nofin_record_cls(cls: type) -> bool:
    return all('__del__' not in c.__dict__ for c in cls.__mro__ if c is not object)


def _natural_slot_rep(v: Value) -> Rep:
    if (
        (v.rep is Rep.INT and not is_exact_i64_val(v)) or
        (isinstance(v, BoxInt) and not is_exact_i64_val(v.args[0])) or
        (isinstance(v, Const) and is_s59_int(v.obj)) or
        (
            isinstance(v, MaterializeLocal) and
            len(v.args) == 1 and
            v.args[0].rep is Rep.INT and
            not is_exact_i64_val(v.args[0])
        )
    ):
        return Rep.INT
    if (
        v.rep is Rep.FLOAT or
        isinstance(v, BoxFloat) or
        (isinstance(v, Const) and type(v.obj) is float) or
        (isinstance(v, MaterializeLocal) and len(v.args) == 1 and v.args[0].rep is Rep.FLOAT)
    ):
        return Rep.FLOAT
    if (
        v.rep is Rep.BOOL or
        isinstance(v, BoxBool) or
        (isinstance(v, Const) and type(v.obj) is bool)
    ):
        return Rep.BOOL
    return Rep.REF


_REP_CODE: ta.Mapping[Rep, int] = frozendict({
    Rep.REF: UNBOXED_SLOT_REF,
    Rep.INT: UNBOXED_SLOT_INT,
    Rep.FLOAT: UNBOXED_SLOT_FLOAT,
    Rep.BOOL: UNBOXED_SLOT_BOOL,
})


@dc.dataclass(frozen=True, slots=True)
class MultiRetPlan:
    """Shared callee multi-return analysis result used by both `compute_unboxed_plan` and `FramelessHelper`."""

    multi_kind: int
    out_reps: tuple[Rep, ...]
    shape_hash: int
    shape: UnboxedRetShape | None
    ctor_slots: ta.Mapping[Op, tuple[Value, ...]]
    skip_ops: frozenset[Op]


def analyze_multi_ret_plan(
        order: ta.Sequence[Block],
        bailed_at: ta.Mapping[Block, Op],
        argcount: int,
        *,
        allow_record: bool = True,
        make_shape: bool = False,
) -> MultiRetPlan | None:
    """
    Recognize uniform 1..4-slot `BuildTuple` or pure dataclass `CallRecord` returns across all reachable
    non-bailed `Return` blocks in `order`. Single source of truth for `compute_unboxed_plan` and `init_slots`.
    """

    ret_blocks: list[Block] = []
    local_reads: set[int] = set()
    local_writes: dict[int, int] = {}
    val_arg_users: dict[Value, list[Op]] = {}
    val_state_users: dict[Value, list[Op | Block]] = {}
    val_phi_or_nonret_term: set[Value] = set()
    ret_val_blocks: dict[Value, list[Block]] = {}

    for blk in order:
        for phi in blk.phis:
            val_phi_or_nonret_term.update(phi.incoming)

        bail_op = bailed_at.get(blk)
        bailed = False
        for op in blk.ops:
            if op is bail_op:
                if op.state is not None:
                    for sv in op.state.values():
                        val_state_users.setdefault(sv, []).append(op)
                bailed = True
                break

            if isinstance(op, LoadLocal):
                local_reads.add(op.index)
            elif isinstance(op, (StoreLocal, SwapLocal, MaterializeLocal)):
                local_writes[op.index] = local_writes.get(op.index, 0) + 1
            elif isinstance(op, CopyFreeVars):
                for idx in range(op.base, op.base + op.count):
                    local_writes[idx] = local_writes.get(idx, 0) + 1

            for a in op.args:
                val_arg_users.setdefault(a, []).append(op)

            if op.state is not None and not op_never_leaves(op):
                for sv in op.state.values():
                    val_state_users.setdefault(sv, []).append(op)

        if not bailed and blk.term is not None:
            term = blk.term
            if isinstance(term, Return):
                ret_blocks.append(blk)
                ret_val_blocks.setdefault(term.value, []).append(blk)
            else:
                val_phi_or_nonret_term.update(term.operands())
                if isinstance(term, (Leave, Raise, ForIter)) and term.state is not None:
                    for sv in term.state.values():
                        val_state_users.setdefault(sv, []).append(blk)

    if not ret_blocks:
        return None

    # Validate each Return block and check uniform shape across all Return blocks.
    common_kind: int | None = None
    common_nout: int | None = None
    common_rec_key: tuple[ta.Any, ...] | None = None
    rec_meta: tuple[type, ta.Any, int] | None = None  # (cls, ctor, init_ver)
    per_ret: list[tuple[Block, Op, int, tuple[Value, ...], set[Op]]] = []

    for blk in ret_blocks:
        term = check.isinstance(blk.term, Return)
        ctor_op = term.value
        if not isinstance(ctor_op, (BuildTuple, CallRecord)):
            return None

        c_idx = -1
        for i, op in enumerate(blk.ops):
            if op is ctor_op:
                c_idx = i
                break
        if c_idx < 0:
            return None

        if isinstance(ctor_op, BuildTuple):
            if not (1 <= len(ctor_op.args) <= UNBOXED_MAX_OUT):
                return None
            r_kind = UNBOXED_MULTI_TUPLE
            fargs = tuple(ctor_op.args)
            r_key = None
        else:
            if not allow_record or not ctor_op.pure:
                return None
            ctor = ctor_op.ctor
            if (
                ctor.kind != 'dataclass' or
                ctor.meta_addr != 0 or
                ctor.init_fn is None or
                not ctor.stores_addr or
                not (1 <= ctor.nfields <= UNBOXED_MAX_OUT) or
                len(ctor.field_map) != ctor.nfields or
                len(ctor_op.args) != 2 + ctor.nfields or
                ctor_op.state is None or
                not isinstance(ctor_op.args[0], Const) or
                not isinstance(ctor_op.args[0].obj, type) or
                id(ctor_op.args[0].obj) != ctor.type_addr or
                sorted(idx for _, idx in ctor.field_map) != list(range(ctor.nfields))
            ):
                return None
            # Reject constant-default stores (`(e & 2) != 0`), which embed raw `PyObject *` pointers.
            stores_chk = (ct.c_uint64 * (2 * ctor.nfields)).from_address(ctor.stores_addr)
            if any(
                (stores_chk[2 * wi] & 2) != 0 or stores_chk[2 * wi + 1] >= ctor.nfields
                for wi in range(ctor.nfields)
            ):
                return None
            cls = ctor_op.args[0].obj
            if not _is_nofin_record_cls(cls):
                return None
            init_ver = _rt.code_version(ctor.init_fn.__code__)
            if not init_ver:
                return None
            if ctor.cell_addr:
                cell_raw = ctor.cell_addr & ~1
                want = object.__setattr__ if (ctor.cell_addr & 1) else object
                found_cell = None
                for c in (ctor.init_fn.__closure__ or ()):
                    if id(c) == cell_raw:
                        found_cell = c
                        break
                if found_cell is None:
                    return None
                try:
                    if found_cell.cell_contents is not want:
                        return None
                except ValueError:
                    return None
            r_kind = UNBOXED_MULTI_RECORD
            fargs = tuple(ctor_op.args[2:])
            r_key = (id(cls), ctor.version, ctor.field_map, ctor.new_fn_addr, ctor.new_code_addr, ctor.cell_addr)
            if rec_meta is None:
                rec_meta = (cls, ctor, init_ver)

        if common_kind is None:
            common_kind = r_kind
            common_nout = len(fargs)
            common_rec_key = r_key
        elif common_kind != r_kind or common_nout != len(fargs) or common_rec_key != r_key:
            return None

        # Validate every op in `blk.ops[c_idx + 1:]` (tail between `ctor_op` and `Return`).
        tail_ops = blk.ops[c_idx + 1:]
        tail_set = set(tail_ops)
        dead_tail: set[Op] = set()
        dead_swaps: set[Op] = set()
        for t_op in tail_ops:
            if isinstance(t_op, Close):
                if t_op.args and t_op.args[0] is ctor_op:
                    return None
                if t_op.args and t_op.args[0] in dead_swaps:
                    dead_tail.add(t_op)
                continue

            if (
                isinstance(t_op, StoreLocal) and
                t_op.args and t_op.args[0] is ctor_op and
                t_op.index >= argcount and
                t_op.index not in local_reads and
                local_writes.get(t_op.index, 0) == 1
            ):
                dead_tail.add(t_op)
                continue

            if (
                isinstance(t_op, SwapLocal) and
                t_op.args and t_op.args[0] is ctor_op and
                t_op.index >= argcount and
                t_op.index not in local_reads and
                local_writes.get(t_op.index, 0) == 1 and
                t_op not in val_phi_or_nonret_term and
                t_op not in ret_val_blocks and
                all(
                    u in tail_set and isinstance(u, (Close, Release)) and u.args == [t_op]
                    for u in val_arg_users.get(t_op, ())
                ) and
                not val_state_users.get(t_op)
            ):
                dead_tail.add(t_op)
                dead_swaps.add(t_op)
                continue

            if isinstance(t_op, Release) and len(t_op.args) == 1 and t_op.args[0] in dead_swaps:
                dead_tail.add(t_op)
                continue

            return None

        # Verify `ctor_op` has no uses outside `Return` of `blk` and `dead_tail`.
        if ctor_op in val_phi_or_nonret_term or ret_val_blocks.get(ctor_op) != [blk]:
            return None
        if any(u not in dead_tail for u in val_arg_users.get(ctor_op, ())):
            return None
        if any(u not in dead_tail for u in val_state_users.get(ctor_op, ())):
            return None

        per_ret.append((blk, ctor_op, c_idx, fargs, dead_tail))

    ck = check.not_none(common_kind)
    cn = check.not_none(common_nout)
    # Unify slot reps across all Return blocks.
    unified_reps: list[Rep] = []
    for k in range(cn):
        reps_k = {_natural_slot_rep(fargs[k]) for _, _, _, fargs, _ in per_ret}
        unified_reps.append(next(iter(reps_k)) if len(reps_k) == 1 else Rep.REF)
    out_reps = tuple(unified_reps)

    # Determine skipped ops: `dead_tail` plus sole-use `BoxInt`/`BoxFloat`/`BoxBool` (and their tail `Close`s)
    # for scalar output slots.
    skip_ops: set[Op] = set()
    ctor_slots: dict[Op, tuple[Value, ...]] = {}
    for blk, ctor_op, c_idx, fargs, dead_tail in per_ret:
        ctor_slots[ctor_op] = fargs
        skip_ops.update(dead_tail)
        tail_ops = blk.ops[c_idx + 1:]
        tail_set = set(tail_ops)
        blk_ops_before = set(blk.ops[:c_idx])

        box_reps: dict[Op, set[Rep]] = {}
        for k, a in enumerate(fargs):
            if isinstance(a, (BoxInt, BoxFloat, BoxBool)) and a in blk_ops_before:
                box_reps.setdefault(a, set()).add(out_reps[k])

        for bx, reps_used in box_reps.items():
            if Rep.REF in reps_used:
                continue
            if bx in val_phi_or_nonret_term or bx in ret_val_blocks:
                continue
            arg_u = val_arg_users.get(bx, ())
            if not all(
                u is ctor_op or u in dead_tail or (isinstance(u, Close) and u in tail_set)
                for u in arg_u
            ):
                continue
            st_u = val_state_users.get(bx, ())
            if not all(u is ctor_op or u in dead_tail for u in st_u):
                continue
            if ctor_op.state is not None and bx in ctor_op.state.drops:
                continue
            skip_ops.add(bx)
            for u in arg_u:
                if isinstance(u, Close) and u in tail_set:
                    skip_ops.add(u)

    rep_codes = tuple(_REP_CODE[r] for r in out_reps)
    if ck == UNBOXED_MULTI_RECORD:
        cls_r, ctor_r, init_ver_r = check.not_none(rec_meta)
        s_hash = unboxed_shape_hash(
            id(cls_r),
            ctor_r.version,
            ctor_r.field_map,
            ctor_r.new_code_addr,
            init_ver_r,
            ctor_r.cell_addr,
        )
        shape: UnboxedRetShape | None = None
        if make_shape:
            n_words = 2 * ctor_r.nfields
            rw = _rt.RawWords(n_words)
            src_arr = (ct.c_uint64 * n_words).from_address(ctor_r.stores_addr)
            for wi in range(n_words):
                rw.write_u64(wi, src_arr[wi])
            owned_ctor = ctor_r._replace(stores_addr=rw.addr)
            shape = UnboxedRetShape(
                kind='record',
                out_rep_codes=rep_codes,
                shape_hash=s_hash,
                cls=cls_r,
                ctor=owned_ctor,
                init_ver=init_ver_r,
                stores_rw=rw,
            )
    else:
        s_hash = 0
        shape = UnboxedRetShape(kind='tuple', out_rep_codes=rep_codes) if make_shape else None

    return MultiRetPlan(
        multi_kind=ck,
        out_reps=out_reps,
        shape_hash=s_hash,
        shape=shape,
        ctor_slots=ctor_slots,
        skip_ops=frozenset(skip_ops),
    )


def compute_unboxed_plan(
        graph: Graph,
        code: types.CodeType,
        *,
        allow_record: bool = True,
) -> tuple[int, UnboxedRetShape | None]:
    """
    Analyze a frameless-eligible `graph`/`code` and compute its typed unboxed calling convention signature and
    optional `UnboxedRetShape`:
    - `arg_int_mask`: strict `UnboxInt`/`UnboxIntIndex` params passed as raw s59 `int64_t`
    - `arg_float_mask`: strict `UnboxFloat` params passed as raw IEEE-754 `double` (disjoint from `arg_int_mask`)
    - `ret_kind`: priority `UNBOXED_RET_INT` -> `UNBOXED_RET_FLOAT` -> `UNBOXED_RET_MULTI` (`TUPLE`/`RECORD`) -> `OBJ`.
    """

    nparams = code.co_argcount + code.co_kwonlyargcount
    if not (0 <= nparams <= FRAMELESS_MAX_ARGS):
        return 0, None

    self_code_addr = id(code)
    self_state_addr = _rt.code_state_addr(code)
    order, bailed_at = frameless_active_plan(graph, self_code_addr, self_state_addr)

    direct_written: set[int] = set()
    param_loads: dict[Value, int] = {}
    for blk in order:
        bail_op = bailed_at.get(blk)
        for op in blk.ops:
            if op is bail_op:
                break

            if isinstance(op, (StoreLocal, SwapLocal, MaterializeLocal)):
                direct_written.add(op.index)

            elif isinstance(op, CopyFreeVars):
                for idx in range(op.base, op.base + op.count):
                    direct_written.add(idx)

            elif isinstance(op, LoadLocal) and 0 <= op.index < nparams:
                param_loads[op] = op.index

    disqualified_int: set[int] = set(direct_written)
    disqualified_flt: set[int] = set(direct_written)
    seen_unbox_int: set[int] = set()
    seen_unbox_flt: set[int] = set()

    def _check_state(st: FrameState) -> None:
        for v in st.drops:
            if (pidx := param_loads.get(v)) is not None:
                disqualified_int.add(pidx)
                disqualified_flt.add(pidx)

        for entry in st.stack:
            if entry.owned and not entry.dup and (pidx := param_loads.get(entry.value)) is not None:
                disqualified_int.add(pidx)
                disqualified_flt.add(pidx)

    n_returns = 0
    all_ret_int = True
    all_ret_float = True
    for blk in order:
        for phi in blk.phis:
            for inc in phi.incoming:
                if (pidx := param_loads.get(inc)) is not None:
                    disqualified_int.add(pidx)
                    disqualified_flt.add(pidx)

        bail_op = bailed_at.get(blk)
        bailed = False
        for op in blk.ops:
            if op is bail_op:
                if op.state is not None:
                    _check_state(op.state)
                bailed = True
                break

            for a in op.args:
                if (pidx := param_loads.get(a)) is not None:
                    if isinstance(op, (UnboxInt, UnboxIntIndex)):
                        seen_unbox_int.add(pidx)
                        disqualified_flt.add(pidx)
                    elif isinstance(op, UnboxFloat):
                        seen_unbox_flt.add(pidx)
                        disqualified_int.add(pidx)
                    elif isinstance(op, GuardType) and op.cls is int:
                        disqualified_flt.add(pidx)
                    elif isinstance(op, GuardType) and op.cls is float:
                        disqualified_int.add(pidx)
                    elif isinstance(op, GuardNonNull):
                        pass
                    else:
                        disqualified_int.add(pidx)
                        disqualified_flt.add(pidx)

            if op.state is not None and not op_never_leaves(op):
                _check_state(op.state)

        if not bailed and blk.term is not None:
            term = blk.term
            for a in term.operands():
                if (pidx := param_loads.get(a)) is not None:
                    disqualified_int.add(pidx)
                    disqualified_flt.add(pidx)

            if isinstance(term, (Leave, Raise, ForIter)) and term.state is not None:
                _check_state(term.state)

            if isinstance(term, Return):
                n_returns += 1
                v = term.value
                if not (
                    (v.rep is Rep.INT and not is_exact_i64_val(v)) or
                    (isinstance(v, Const) and is_s59_int(v.obj)) or
                    (isinstance(v, BoxInt) and not is_exact_i64_val(v.args[0])) or
                    (
                        isinstance(v, MaterializeLocal) and
                        len(v.args) == 1 and
                        v.args[0].rep is Rep.INT and
                        not is_exact_i64_val(v.args[0])
                    )
                ):
                    all_ret_int = False
                if not (
                    v.rep is Rep.FLOAT or
                    (isinstance(v, Const) and type(v.obj) is float) or
                    isinstance(v, BoxFloat) or
                    (isinstance(v, MaterializeLocal) and len(v.args) == 1 and v.args[0].rep is Rep.FLOAT)
                ):
                    all_ret_float = False

    arg_int_mask = 0
    arg_float_mask = 0
    for i in range(nparams):
        if i in seen_unbox_int and i not in disqualified_int:
            arg_int_mask |= 1 << i
        elif i in seen_unbox_flt and i not in disqualified_flt:
            arg_float_mask |= 1 << i

    if n_returns > 0 and all_ret_int:
        return pack_unboxed_sig(arg_int_mask, UNBOXED_RET_INT, nparams, arg_float_mask=arg_float_mask), None

    if n_returns > 0 and all_ret_float:
        return pack_unboxed_sig(arg_int_mask, UNBOXED_RET_FLOAT, nparams, arg_float_mask=arg_float_mask), None

    if n_returns > 0:
        mplan = analyze_multi_ret_plan(order, bailed_at, nparams, allow_record=allow_record, make_shape=True)
        if mplan is not None:
            sig = pack_unboxed_sig(
                arg_int_mask,
                UNBOXED_RET_MULTI,
                nparams,
                arg_float_mask=arg_float_mask,
                multi_kind=mplan.multi_kind,
                out_reps=mplan.out_reps,
                shape_hash=mplan.shape_hash,
            )
            return sig, mplan.shape

    return pack_unboxed_sig(arg_int_mask, UNBOXED_RET_OBJ, nparams, arg_float_mask=arg_float_mask), None


def compute_unboxed_sig(graph: Graph, code: types.CodeType, *, allow_record: bool = False) -> int:
    """Backwards-compatible wrapper returning just the packed signature (defaults `allow_record=False` for Vault)."""

    return compute_unboxed_plan(graph, code, allow_record=allow_record)[0]


def _is_int_like_call_arg(a: Value) -> bool:
    return (
        a.rep is Rep.INT or
        isinstance(a, BoxInt) or
        (isinstance(a, Const) and is_s59_int(a.obj)) or
        (isinstance(a, MaterializeLocal) and len(a.args) == 1 and a.args[0].rep is Rep.INT)
    )


def _is_float_like_call_arg(a: Value) -> bool:
    return (
        a.rep is Rep.FLOAT or
        isinstance(a, BoxFloat) or
        (isinstance(a, Const) and type(a.obj) is float) or
        (isinstance(a, MaterializeLocal) and len(a.args) == 1 and a.args[0].rep is Rep.FLOAT)
    )


def unboxed_waiting_states(graph: Graph, code: types.CodeType) -> tuple[int, ...]:
    """
    Callee `state_addr`s called via frameless-eligible `CallKnown`/`CallBound` with scalar args or an unbox/field/item
    result consumer whose unboxed readiness is still unsettled (`_rt.state_unboxed_sig == 0`), so the engine can
    retier this caller once those callees publish a `fast_unboxed_target`.
    """

    if graph.observed:
        return ()

    self_state_addr = _rt.code_state_addr(code)
    reachable = graph.reachable()
    ub_consumed: set[Value] = set()
    for blk in reachable:
        for op in blk.ops:
            if (
                isinstance(
                    op,
                    (UnboxInt, UnboxIntIndex, UnboxFloat, UnboxNumber, LoadField, TupleItem, LoadTupleItem, Item),
                ) and
                op.args
            ):
                ub_consumed.add(op.args[0])

    seen: set[int] = set()
    out: list[int] = []
    for blk in reachable:
        for op in blk.ops:
            if isinstance(op, CallKnown):
                if is_despecialized_call(op, graph.despecialized):
                    continue
                call_args = [op.args[1], *op.args[2:]] if op.has_self else list(op.args[2:])
                if (
                    not op.unboxed_sig and
                    not op.ret_ub_sig and
                    op.exact and
                    not op.is_generator and
                    op.self_known and
                    not op.observed and
                    not op.await_coro and
                    0 <= len(call_args) <= FRAMELESS_MAX_ARGS and
                    op.state_addr and
                    op.state_addr != self_state_addr and
                    op.state_addr not in seen and
                    (
                        op in ub_consumed or
                        any(_is_int_like_call_arg(a) or _is_float_like_call_arg(a) for a in call_args)
                    ) and
                    _rt.state_unboxed_sig(op.state_addr) == 0
                ):
                    seen.add(op.state_addr)
                    out.append(op.state_addr)

            elif isinstance(op, CallBound):
                call_args = list(op.args[1:])
                if (
                    not op.unboxed_sig and
                    not op.ret_ub_sig and
                    not op.ctor and
                    not op.is_generator and
                    not op.observed and
                    0 <= len(call_args) <= FRAMELESS_MAX_ARGS and
                    op.state_addr and
                    op.state_addr != self_state_addr and
                    op.state_addr not in seen and
                    (
                        op in ub_consumed or
                        any(_is_int_like_call_arg(a) or _is_float_like_call_arg(a) for a in call_args)
                    ) and
                    _rt.state_unboxed_sig(op.state_addr) == 0
                ):
                    seen.add(op.state_addr)
                    out.append(op.state_addr)

    return tuple(out)


##
# Coroutine sync-await eligibility and MIR parameter helpers


def frameless_reachable(graph: Graph) -> list[Block]:
    """Blocks reachable along normal control flow from `graph.entry` (skipping `Dispatch.handlers`)."""

    start = graph.entry.term.start if isinstance(graph.entry.term, Dispatch) else graph.entry
    return reachable_from(start)


def reachable_from(start: Block) -> list[Block]:
    """Blocks reachable from `start` in reverse postorder."""

    seen: set[Block] = set()
    post: list[Block] = []
    stack: list[tuple[Block, int]] = [(start, 0)]
    seen.add(start)
    while stack:
        blk, idx = stack.pop()
        succs = blk.term.successors() if blk.term is not None else ()
        if idx < len(succs):
            stack.append((blk, idx + 1))
            nxt = succs[idx]
            if nxt not in seen:
                seen.add(nxt)
                stack.append((nxt, 0))
        else:
            post.append(blk)

    post.reverse()
    return post


def is_reachable_const_none(val: Value, reachable_set: set[Block], phi_owner: dict[Phi, Block]) -> bool:
    """Whether `val` can only hold `Const(None)` along edges within `reachable_set`."""

    if isinstance(val, Const) and val.obj is None:
        return True

    if not isinstance(val, Phi):
        return False

    owner = phi_owner.get(val)
    if owner is None or len(owner.preds) != len(val.incoming):
        return False

    seen_edge = False
    for pred, inc in zip(owner.preds, val.incoming):
        if pred not in reachable_set:
            continue
        seen_edge = True
        if not (isinstance(inc, Const) and inc.obj is None):
            return False

    return seen_edge


def can_frameless_coro(
        graph: Graph,
        code: types.CodeType,
        *,
        config: FramelessConfig = DEFAULT_FRAMELESS_CONFIG,
) -> Block | None:
    """
    Whether a `CO_COROUTINE` `code` has a pure, non-suspending body reachable from its `@2` (`RETURN_GENERATOR;
    POP_TOP`) resume block, qualifying for a pure sync-await `fast_frameless_entry` that runs with zero
    `PyCoroObject` allocation and returns `FRAMELESS_DEOPT` on any guard miss / overflow / recursion limit.
    Returns the `@2` resume `Block` when eligible, else `None`.
    """

    if graph.observed:
        return None

    flags = code.co_flags
    if (flags & _CO_GEN_FLAGS) != _CO_COROUTINE:
        return None

    if flags & (_CO_VARARGS | _CO_VARKEYWORDS):
        return None

    if (flags & (_CO_OPTIMIZED | _CO_NEWLOCALS)) != (_CO_OPTIMIZED | _CO_NEWLOCALS):
        return None

    if code.co_kwonlyargcount != 0 or has_cellvars(code) or has_freevars(code):
        return None

    if not (0 <= code.co_argcount <= config.max_args):
        return None

    cb = code_bytes(code)
    if len(cb) < 4 or cb[0] != _OP_RETURN_GENERATOR or cb[2] != _OP_POP_TOP:
        return None

    root_term = graph.entry.term
    if not isinstance(root_term, Dispatch):
        return None

    coro_start: Block | None = None
    for rp in root_term.resumes:
        if rp.offset == 2:
            coro_start = rp.block
            break

    if coro_start is None or len(coro_start.ops) < 2:
        return None

    op0, op1 = coro_start.ops[0], coro_start.ops[1]
    if not (isinstance(op0, LoadStack) and op0.depth == 0 and isinstance(op1, Release) and op1.args == [op0]):
        return None

    order = reachable_from(coro_start)
    if len(order) > config.max_blocks:
        return None

    rset = set(order)
    phi_owner: dict[Phi, Block] = {phi: blk for blk in order for phi in blk.phis}
    self_code_addr = id(code)
    self_state_addr = _rt.code_state_addr(code)

    for blk in order:
        term = blk.term
        if not isinstance(term, (Jump, Branch, Return, Leave, Raise)):
            return None

        start_i = 2 if blk is coro_start else 0
        for op in blk.ops[start_i:]:
            if (
                isinstance(op, _IMPURE_CORO_OPS) or
                (isinstance(op, CallC) and op.mutates) or
                (isinstance(op, CallBuiltin) and op.kind == 'list_clear')
            ):
                return None

            if isinstance(op, Release) and not op.quiet:
                if not all(is_reachable_const_none(a, rset, phi_owner) for a in op.args):
                    return None

            if isinstance(op, CallKnown) and not op.await_coro:
                return None

            if type(op) is Call or isinstance(op, Generic):
                return None

            if not is_frameless_op_allowed(
                op,
                self_code_addr=self_code_addr,
                self_state_addr=self_state_addr,
                despecialized=graph.despecialized,
            ):
                return None

            if (st := op.state) is not None and st.callee is not None:
                return None

    return coro_start


def frameless_params(argcount: int, *, unboxed_sig: int = 0) -> list[tuple[Ty, str]]:
    """MIR parameter list for a frameless or typed unboxed entry of `argcount` positional arguments."""

    if not unboxed_sig:
        return [(Ty.L, 'tstate'), (Ty.L, 'func'), (Ty.L, 'tid'), *((Ty.L, f'a{i}') for i in range(argcount))]
    info = unpack_unboxed_sig_full(unboxed_sig)
    params: list[tuple[Ty, str]] = [(Ty.L, 'tstate'), (Ty.L, 'func'), (Ty.L, 'tid')]
    for i in range(argcount):
        params.append((Ty.D if ((info.arg_float_mask >> i) & 1) else Ty.L, f'a{i}'))
    if info.ret_kind in (UNBOXED_RET_FLOAT, UNBOXED_RET_MULTI):
        params.append((Ty.L, 'out_buf'))
    return params
