"""
Frameless register-passing compiled-to-compiled direct entries (`fast_frameless_entry`).

A qualifying optimizing-tier function gets a second entry point in its `CodeMemory`:

    fast_entry(tstate, func, tid, a0, ..., a_{n-1}) -> PyObject* | 2 (DEOPT) | 4 (RESUME) | NULL

On the hot path (normal return):
- Zero `_PyInterpreterFrame` allocation, initialization, linking, unlinking, or teardown.
- Zero `localsplus` zero-fill or `SrXClose` teardown loop: read-only argument locals live directly in
  argument registers as borrowed stackrefs (`a_i | Py_TAG_DEFERRED`), and only locals written by
  `StoreLocal`/`SwapLocal`/`MaterializeLocal` get QBE-promoted `alloc8` slots.
- Zero caller stack flush, zero `ll_local_int`/`ll_local_float` materialization, and zero
  `paal_hir_push_callee`/`paal_hir_leave_callee` when called from a spliced body.

On any cold guard miss, `Raise`, cold `Release` finalizer, `BackEdge` periodic check, or nested
frameless-miss:
- Prologue misses (before any mutation or recursion-depth decrement) return `FRAMELESS_DEOPT` (2),
  telling the caller to take the normal framed `CALL_KNOWN`/`CALL_BOUND` path.
- Body exits push the function's live locals/stack (and any spliced callee chain) onto the per-thread
  `paal_tls_frameless_deopt` stack via `paal_hir_frameless_push_deopt`, close the function's own written
  locals, restore `py_recursion_remaining`, and return `FRAMELESS_RESUME` (4). Intermediate frameless
  callers push their own frame state and propagate `4` until the outermost framed caller flushes its
  frame and invokes `paal_hir_frameless_finish`, which materializes real `_PyInterpreterFrame`s in
  outermost-to-innermost order and finishes execution in `_PyEval_EvalFrameDefault`.
"""
import array
import itertools
import opcode
import types
import typing as ta

from ... import _rt
from ...bytecode.codeattrs import code_bytes
from ...bytecode.codeattrs import has_cellvars
from ...bytecode.codeattrs import has_freevars
from ...cpy.layout import object_layout
from ...mir.nodes import Const as MirConst
from ...mir.nodes import Temp
from ...mir.nodes import Ty
from ...mir.nodes import Value as MirValue
from ...utils import check
from ..ir.graphs import Block
from ..ir.graphs import Branch
from ..ir.graphs import Dispatch
from ..ir.graphs import ForIter
from ..ir.graphs import Graph
from ..ir.graphs import Jump
from ..ir.graphs import Leave
from ..ir.graphs import Raise
from ..ir.graphs import Return
from ..ir.graphs import dominates
from ..ir.graphs import dominators
from ..ir.ops import UNBOXED_RET_INT
from ..ir.ops import UNBOXED_RET_OBJ
from ..ir.ops import AllocInstance
from ..ir.ops import ArrayAppendInt
from ..ir.ops import ArrayCacheLoad
from ..ir.ops import ArrayCacheSuspend
from ..ir.ops import ArrayPopInt
from ..ir.ops import ArrayUnlock
from ..ir.ops import BoxBool
from ..ir.ops import BoxInt
from ..ir.ops import ByteArrayExtend
from ..ir.ops import Call
from ..ir.ops import CallBound
from ..ir.ops import CallBuiltin
from ..ir.ops import CallC
from ..ir.ops import CallEx
from ..ir.ops import CallGetter
from ..ir.ops import CallKnown
from ..ir.ops import CallLruCache
from ..ir.ops import CallMapCtor
from ..ir.ops import CallRecord
from ..ir.ops import Compare
from ..ir.ops import Const
from ..ir.ops import ConstInt
from ..ir.ops import CopyFreeVars
from ..ir.ops import DeleteField
from ..ir.ops import DictPop
from ..ir.ops import Generic
from ..ir.ops import GuardNonNull
from ..ir.ops import GuardType
from ..ir.ops import IntAbs
from ..ir.ops import IntBinary
from ..ir.ops import IsInstance
from ..ir.ops import IsInstanceKnown
from ..ir.ops import IsSubclass
from ..ir.ops import Leaf
from ..ir.ops import ListAppend
from ..ir.ops import ListExtend
from ..ir.ops import ListReversePrefix
from ..ir.ops import LoadField
from ..ir.ops import LoadLocal
from ..ir.ops import LoadMember
from ..ir.ops import LoadStack
from ..ir.ops import MakeContainer
from ..ir.ops import MakeGen1
from ..ir.ops import MaterializeLocal
from ..ir.ops import Null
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
from ..ir.ops import UnboxInt
from ..ir.ops import UnboxIntIndex
from ..ir.ops import VirtualBoundMethod
from ..ir.ops import VirtualDict
from ..ir.ops import VirtualDictIter
from ..ir.ops import VirtualEmptyDict
from ..ir.ops import VirtualEnumIter
from ..ir.ops import VirtualList
from ..ir.ops import VirtualRangeIter
from ..ir.ops import VirtualRecord
from ..ir.ops import VirtualSeqIter
from ..ir.ops import VirtualSetIter
from ..ir.ops import VirtualTuple
from ..ir.ops import VirtualTupleIter
from ..ir.ops import WeakrefNew
from ..ir.ops import is_s59_int
from ..ir.ops import pack_unboxed_sig
from ..ir.ops import unpack_unboxed_sig
from ..ir.reps import Rep
from ..ir.states import CalleeFrame
from ..ir.states import FrameState
from ..ir.values import Phi
from ..ir.values import Value
from .entries import layout as entry_layout


if ta.TYPE_CHECKING:
    from .mirlowering import Lowerer


##


# Small invalid-pointer sentinels returned by `fast_frameless_entry` so callers distinguish all three
# rare paths (`NULL == 0`, `DEOPT == 2`, `RESUME == 4`) from a valid `PyObject *` in one `u64(res) > 4` check.
FRAMELESS_DEOPT: int = 2
FRAMELESS_RESUME: int = 4
FRAMELESS_THROW_LEAF: int = -2
_DISCARD_RESULT: int = 1 << 29
_PUSH_NULL: int = 1 << 30

FRAMELESS_MAX_ARGS: int = 7
FRAMELESS_MAX_LOCALS: int = 48
FRAMELESS_MAX_BLOCKS: int = 128
FRAMELESS_MAX_MACHINE_BYTES: int = 65536

# Return-value sentinels when `ret_kind == UNBOXED_RET_INT`.
# Valid HIR `Rep.INT` values lie strictly in [-2**59, 2**59 - 1], disjoint from [-2**63, -2**63 + 7].
# Callers distinguish normal s59 int64_t returns with a single signed `csgtl(res, UNBOXED_INT_OK_MIN)` check.
UNBOXED_INT_ERR: int = -(1 << 63)
UNBOXED_INT_DEOPT: int = -(1 << 63) + 2
UNBOXED_INT_RESUME: int = -(1 << 63) + 4
UNBOXED_INT_OK_MIN: int = -(1 << 63) + 7

UNBOXED_MAX_MACHINE_BYTES: int = 36864

_CO_OPTIMIZED = 0x0001
_CO_NEWLOCALS = 0x0002
_CO_VARARGS = 0x0004
_CO_VARKEYWORDS = 0x0008
_CO_COROUTINE = 0x0080
_CO_GEN_FLAGS = 0x0020 | 0x0080 | 0x0100 | 0x0200
_OP_RETURN_GENERATOR = opcode.opmap['RETURN_GENERATOR']
_OP_POP_TOP = opcode.opmap['POP_TOP']

_OBJ = object_layout()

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
    ListReversePrefix,
    DictPop,
    SetAdd,
    SetDiscard,
    SetFuncAttr,
    SetIorSub,
    CallBound,
)

_DISALLOWED_OPS: tuple[type[Op], ...] = (
    Generic,
    CallEx,
    CallGetter,
    CallMapCtor,
    DeleteField,
    Leaf,
    MakeContainer,
    MakeGen1,
)

_FRAMELESS_BUILTINS: frozenset[str] = frozenset({
    'object_init',
    'weakref_call',
    'len',
    'list_clear',
})
_FRAMELESS_BOOL_TYPES: tuple[type, ...] = (
    bool,
    int,
    float,
    str,
    bytes,
    bytearray,
    array.array,
    list,
    tuple,
    dict,
    frozendict,
    set,
    frozenset,
    type(None),
)
# Ops whose frameless cold exits pass `offset` / `pending_drop` / `pop_stack` or throw (cannot take the
# `not state.callee.done` fast-abort branch in `emit_resume_exit`, so `ctor_inst`/`push_null`/`discard_result`
# on `state.callee` remain disallowed on them).
_NON_LEAF_ABORT_OPS: tuple[type[Op], ...] = (
    Call,
    CallKnown,
    CallBound,
    CallC,
    CallBuiltin,
    CallRecord,
    AllocInstance,
    WeakrefNew,
    Release,
)

# Reprofilable ops that remain `Generic`/`Leaf` only on branches never taken during profiling (zero samples):
# bailing on a non-loop cold branch (that does not dominate any `Return` and is not in `graph.despecialized`)
# lets the hot path run frameless, while `paal_hir_frameless_finish` notes & reprofiles it if ever taken later.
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


def _cold_bail_blocks(raw_order: list[Block]) -> tuple[set[Block], set[Block]]:
    """Return `(dead_ends, cold_branches)` eligible for cold frameless bailout on disallowed ops."""

    dead_ends = _dead_end_blocks(raw_order)
    ret_blocks = [b for b in raw_order if isinstance(b.term, Return)]
    if not ret_blocks:
        return dead_ends, set()
    idom = dominators(raw_order)
    entry = raw_order[0]
    backedges: list[tuple[Block, Block]] = []
    for u in raw_order:
        if u.term is not None:
            for v in u.term.successors():
                if v in idom and dominates(idom, v, u):
                    backedges.append((u, v))
    cold_branches: set[Block] = set()
    for b in raw_order:
        if b is entry or b in dead_ends:
            continue
        if b.loop and any(dominates(idom, hdr, b) and dominates(idom, b, latch) for latch, hdr in backedges):
            continue
        if not all(dominates(idom, b, rb) for rb in ret_blocks):
            cold_branches.add(b)

    return dead_ends, cold_branches


def _can_bail_frameless_op(
        op: Op,
        blk: Block,
        graph: Graph,
        dead_ends: set[Block],
        cold_branches: set[Block],
) -> bool:
    if op.state is None:
        return False
    if blk in dead_ends:
        return True
    if blk not in cold_branches or op.state.callee is not None or op.state.instr.offset in graph.despecialized:
        return False
    if isinstance(op, (Generic, Leaf)) and op.instr.opinfo.name in _COLD_BAIL_UNPROFILED_OPS:
        return True
    return (
        isinstance(op, (Call, CallKnown, CallBound, CallC, CallEx, CallBuiltin, CallRecord)) and
        op.instr.offset in graph.never_called
    )


def frameless_active_plan(
        graph: Graph,
        self_code_addr: int,
        self_state_addr: int,
) -> tuple[list[Block], dict[Block, Op]]:
    """
    Compute the pruned active block order and per-block cold bailout ops for a frameless entry.
    Any block in `dead_ends` or `cold_branches` that hits a disallowed bail-eligible op exits via
    `emit_resume_exit(op.state)` and does not expand its successors, pruning dead error subgraphs.
    """

    raw_order = frameless_reachable(graph)
    if not raw_order:
        return [], {}
    dead_ends, cold_branches = _cold_bail_blocks(raw_order)
    bailed_at: dict[Block, Op] = {}
    for blk in raw_order:
        for op in blk.ops:
            if not is_frameless_op_allowed(
                    op,
                    self_code_addr=self_code_addr,
                    self_state_addr=self_state_addr,
                    block=blk,
            ):
                if _can_bail_frameless_op(op, blk, graph, dead_ends, cold_branches):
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


def _op_never_leaves(op: Op) -> bool:
    """True for ops whose frameless lowering never leaves or consults `op.state`."""

    return (
        isinstance(op, (ArrayUnlock, ArrayCacheLoad, ArrayCacheSuspend)) or
        (isinstance(op, StoreField) and op.fresh) or
        (isinstance(op, (LoadMember, StoreMember, StructUnpackBytes)) and op.state is None) or
        (isinstance(op, (IntBinary, IntAbs)) and not op.checked)
    )


def _is_viter_load_stack(blk: Block | None, op: LoadStack) -> bool:
    """True if `op` loads the loop item immediately in a virtual `ForIter` body block."""

    if blk is None or len(blk.preds) != 1:
        return False
    term = blk.preds[0].term
    return (
        isinstance(term, ForIter) and
        term.body is blk and
        term.state.callee is None and
        len(term.state.stack) >= 2 and
        isinstance(
            term.state.stack[-2].value,
            (VirtualSeqIter, VirtualTupleIter, VirtualEnumIter, VirtualDictIter, VirtualSetIter),
        ) and
        op.depth == term.instr.stack_depth
    )


def is_frameless_op_allowed(
        op: Op,
        *,
        self_code_addr: int = 0,
        self_state_addr: int = 0,
        block: Block | None = None,
) -> bool:
    """Whether `op` can be lowered directly inside a frameless entry (outside a cold `Raise` exit tail)."""

    if type(op) is Call or isinstance(op, _DISALLOWED_OPS):
        return False
    if isinstance(op, LoadStack):
        return _is_viter_load_stack(block, op)

    if isinstance(op, Compare):
        return (
            op.identity_side in (0, 1) and op.as_bool and op.op in (2, 3) and
            op.rep is Rep.BOOL and not op.observed and
            op.state is not None and op.state.callee is None
        )

    if isinstance(op, CallBuiltin):
        if not (op.sure and not op.observed):
            return False
        if op.kind in _FRAMELESS_BUILTINS:
            return True
        if op.kind in ('any', 'all') and len(op.args) >= 3 and op.args[2].type in (bytes, bytearray):
            return True
        if op.kind == 'bool1' and len(op.args) >= 3 and op.args[2].type in _FRAMELESS_BOOL_TYPES:
            return True
        if op.kind in ('tuple1', 'list1') and len(op.args) >= 3 and op.args[2].type in (tuple, list):
            return True
        return False
    if isinstance(op, IsSubclass):
        return False
    if isinstance(op, (IsInstance, IsInstanceKnown)) and op.abc_cached:
        # Frameless cannot invoke `paal_isinstance` to populate paal's process-wide `ABC_YES`/`ABC_NO` cache, so a
        # cold ABC cache (vault reload, fresh type, or `ABC.register()`) would otherwise deopt 100% of calls forever.
        return False
    if isinstance(op, CallC) and not op.pure:
        return False
    if isinstance(op, CallRecord) and not (op.pure and len(op.args) - 2 <= op.SCRATCH):
        return False
    if isinstance(op, StoreField) and not (op.fresh or op.keeps):
        return False
    if isinstance(op, LoadField) and op.cold_attr:
        return False

    if isinstance(op, CallKnown):
        total = op.instr.oparg + (1 if op.has_self else 0)
        if op.await_coro:
            if not (op.exact and op.self_known and 0 <= total <= FRAMELESS_MAX_ARGS):
                return False
            if self_code_addr and op.code_addr != self_code_addr and _rt.state_frameless_status(op.state_addr) != 1:
                return False
            return True

        if not (op.exact and not op.is_generator and op.self_known and 0 <= total <= FRAMELESS_MAX_ARGS):
            return False
        if self_code_addr and op.code_addr != self_code_addr and _rt.state_frameless_status(op.state_addr) != 1:
            return False

    if isinstance(op, CallBound):
        nparams = len(op.args) - 1
        if op.ctor or not (0 <= nparams <= FRAMELESS_MAX_ARGS):
            return False
        if self_state_addr and op.state_addr != self_state_addr and _rt.state_frameless_status(op.state_addr) != 1:
            return False

    return True


def _check_frameless(graph: Graph, code: types.CodeType) -> tuple[bool, tuple[int, ...]]:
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
    if not (0 <= nparams <= FRAMELESS_MAX_ARGS):
        return False, ()
    if code.co_nlocals > FRAMELESS_MAX_LOCALS:
        return False, ()
    root_term = graph.entry.term
    if isinstance(root_term, Dispatch):
        if root_term.resumes or graph.entry.ops:
            return False, ()
    raw_order = frameless_reachable(graph)
    if len(raw_order) > FRAMELESS_MAX_BLOCKS:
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
                if (
                        term.state.callee is not None or
                        len(term.state.stack) < 2 or
                        not isinstance(
                            term.state.stack[-2].value,
                            (
                                VirtualSeqIter,
                                VirtualTupleIter,
                                VirtualEnumIter,
                                VirtualDictIter,
                                VirtualSetIter,
                                VirtualRangeIter,
                            ),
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
            ):
                # Check if blocked SOLELY by a callee without a frameless entry yet.
                if (
                        isinstance(op, CallKnown) and
                        is_frameless_op_allowed(op, self_code_addr=0, self_state_addr=0, block=blk) and
                        op.code_addr != self_code_addr and op.state_addr
                ):
                    waits.append(op.state_addr)
                    if op.state is not None:
                        states.append((op, op.state))
                    continue

                if (
                        isinstance(op, CallBound) and
                        is_frameless_op_allowed(op, self_code_addr=0, self_state_addr=0, block=blk) and
                        op.state_addr != self_state_addr and op.state_addr
                ):
                    waits.append(op.state_addr)
                    if op.state is not None:
                        states.append((op, op.state))
                    continue

                return False, ()

            if op.state is not None and not _op_never_leaves(op):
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


def frameless_waiting_states(graph: Graph, code: types.CodeType) -> tuple[int, ...]:
    """Callee `state_addr`s solely blocking `can_frameless(graph, code)`, or `()` if eligible or otherwise blocked."""

    return _check_frameless(graph, code)[1]


def compute_unboxed_sig(graph: Graph, code: types.CodeType) -> int:
    """
    Analyze a frameless-eligible `graph`/`code` and compute its typed unboxed-int calling convention signature
    (`pack_unboxed_sig(arg_int_mask, ret_kind, nparams)`), or `0` when neither any argument nor the return value
    benefits from raw s59 `int64_t` passing.
    """

    nparams = code.co_argcount + code.co_kwonlyargcount
    if not (0 <= nparams <= FRAMELESS_MAX_ARGS):
        return 0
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

    disqualified: set[int] = set(direct_written)
    seen_unbox: set[int] = set()

    def _check_state(st: FrameState) -> None:
        for v in st.drops:
            if (pidx := param_loads.get(v)) is not None:
                disqualified.add(pidx)
        for entry in st.stack:
            if entry.owned and not entry.dup and (pidx := param_loads.get(entry.value)) is not None:
                disqualified.add(pidx)

    n_returns = 0
    all_ret_int = True
    for blk in order:
        for phi in blk.phis:
            for inc in phi.incoming:
                if (pidx := param_loads.get(inc)) is not None:
                    disqualified.add(pidx)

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
                        seen_unbox.add(pidx)
                    elif (isinstance(op, GuardType) and op.cls is int) or isinstance(op, GuardNonNull):
                        pass
                    else:
                        disqualified.add(pidx)

            if op.state is not None and not _op_never_leaves(op):
                _check_state(op.state)

        if not bailed and blk.term is not None:
            term = blk.term
            for a in term.operands():
                if (pidx := param_loads.get(a)) is not None:
                    disqualified.add(pidx)

            if isinstance(term, (Leave, Raise, ForIter)) and term.state is not None:
                _check_state(term.state)

            if isinstance(term, Return):
                n_returns += 1
                v = term.value
                if not (
                        v.rep is Rep.INT or
                        (isinstance(v, Const) and is_s59_int(v.obj)) or
                        isinstance(v, BoxInt) or
                        (isinstance(v, MaterializeLocal) and len(v.args) == 1 and v.args[0].rep is Rep.INT)
                ):
                    all_ret_int = False

    arg_int_mask = 0
    for i in range(nparams):
        if i in seen_unbox and i not in disqualified:
            arg_int_mask |= 1 << i

    ret_kind = UNBOXED_RET_INT if (n_returns > 0 and all_ret_int) else UNBOXED_RET_OBJ
    return pack_unboxed_sig(arg_int_mask, ret_kind, nparams)


def _is_int_like_call_arg(a: Value) -> bool:
    return (
        a.rep is Rep.INT or
        isinstance(a, BoxInt) or
        (isinstance(a, Const) and is_s59_int(a.obj)) or
        (isinstance(a, MaterializeLocal) and len(a.args) == 1 and a.args[0].rep is Rep.INT)
    )


def unboxed_waiting_states(graph: Graph, code: types.CodeType) -> tuple[int, ...]:
    """
    Callee `state_addr`s called via frameless-eligible `CallKnown`/`CallBound` with int-like args or an `UnboxInt`
    result consumer whose unboxed-int readiness is still unsettled (`_rt.state_unboxed_sig == 0`), so the engine can
    retier this caller once those callees publish a `fast_unboxed_target`.
    """

    if graph.observed:
        return ()
    self_state_addr = _rt.code_state_addr(code)
    seen: set[int] = set()
    out: list[int] = []
    for blk in graph.reachable():
        unboxed_results = {op.args[0] for op in blk.ops if isinstance(op, (UnboxInt, UnboxIntIndex))}
        for op in blk.ops:
            if isinstance(op, CallKnown):
                call_args = [op.args[1], *op.args[2:]] if op.has_self else list(op.args[2:])
                if (
                        not op.unboxed_sig and op.exact and not op.is_generator and op.self_known and
                        not op.observed and not op.await_coro and 0 <= len(call_args) <= FRAMELESS_MAX_ARGS and
                        op.state_addr and op.state_addr != self_state_addr and op.state_addr not in seen and
                        (op in unboxed_results or any(_is_int_like_call_arg(a) for a in call_args)) and
                        _rt.state_unboxed_sig(op.state_addr) == 0
                ):
                    seen.add(op.state_addr)
                    out.append(op.state_addr)
            elif isinstance(op, CallBound):
                call_args = list(op.args[1:])
                if (
                        not op.unboxed_sig and not op.ctor and not op.observed and
                        0 <= len(call_args) <= FRAMELESS_MAX_ARGS and
                        op.state_addr and op.state_addr != self_state_addr and op.state_addr not in seen and
                        (op in unboxed_results or any(_is_int_like_call_arg(a) for a in call_args)) and
                        _rt.state_unboxed_sig(op.state_addr) == 0
                ):
                    seen.add(op.state_addr)
                    out.append(op.state_addr)
    return tuple(out)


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


def can_frameless_coro(graph: Graph, code: types.CodeType) -> Block | None:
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
    if not (0 <= code.co_argcount <= FRAMELESS_MAX_ARGS):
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
    if len(order) > FRAMELESS_MAX_BLOCKS:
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
                    isinstance(op, _IMPURE_CORO_OPS)
                    or (isinstance(op, CallC) and op.mutates)
                    or (isinstance(op, CallBuiltin) and op.kind == 'list_clear')
            ):
                return None

            if isinstance(op, Release) and not op.quiet:
                if not all(is_reachable_const_none(a, rset, phi_owner) for a in op.args):
                    return None

            if isinstance(op, CallKnown) and not op.await_coro:
                return None
            if not is_frameless_op_allowed(op, self_code_addr=self_code_addr, self_state_addr=self_state_addr):
                return None
            if (st := op.state) is not None and st.callee is not None:
                return None

    return coro_start


def frameless_params(argcount: int) -> list[tuple[Ty, str]]:
    """MIR parameter list for a frameless entry of `argcount` positional arguments."""

    return [(Ty.L, 'tstate'), (Ty.L, 'func'), (Ty.L, 'tid'), *((Ty.L, f'a{i}') for i in range(argcount))]


class FramelessHelper:
    """Per-lowerer helper managing frameless register-passing entry prologue, locals, epilogue, and cold deopts."""

    def __init__(
            self,
            lowerer: Lowerer,
            *,
            coro_start: Block | None = None,
            unboxed_sig: int = 0,
    ) -> None:
        super().__init__()

        self._lo = lowerer
        b = lowerer.b
        code = lowerer.code
        self.coro_start: Block | None = coro_start
        self.coro_sync: bool = coro_start is not None
        self.argcount: int = code.co_argcount + code.co_kwonlyargcount
        self.self_code_addr: int = id(code)
        self.self_state_addr: int = _rt.code_state_addr(code)
        self.unboxed_sig: int = unboxed_sig
        if unboxed_sig:
            ub_mask, ub_ret, _ = unpack_unboxed_sig(unboxed_sig)
            self.unboxed_arg_mask: int = ub_mask
            self.unboxed_arg_set: frozenset[int] = frozenset(i for i in range(self.argcount) if (ub_mask >> i) & 1)
            self.unboxed_ret_int: bool = ub_ret == UNBOXED_RET_INT
        else:
            self.unboxed_arg_mask = 0
            self.unboxed_arg_set = frozenset()
            self.unboxed_ret_int = False
        self.skip_return_mats: set[Op] = set()
        if coro_start is not None:
            self.active_order: list[Block] = reachable_from(coro_start)
            self.bailed_at: dict[Block, Op] = {}
        else:
            self.active_order, self.bailed_at = frameless_active_plan(
                lowerer._graph, self.self_code_addr, self.self_state_addr,  # noqa: SLF001
            )
        self.func: Temp = b.param('func')
        self.arg_params: tuple[Temp, ...] = tuple(b.param(f'a{i}') for i in range(self.argcount))
        self.written_locals: tuple[int, ...] = ()
        self.local_slots: dict[int, Temp] = {}
        self.stack_slots: dict[int, Temp] = {}
        self.here: Temp = Temp('__fl_here__')
        self.deopt_buf: Temp = Temp('__fl_deopt_buf__')
        self._deopt_prologue_lbl: str | None = None
        instrs = lowerer.graph.decoded.instrs
        self._next_off: dict[int, int] = {
            a.offset: b_ins.offset for a, b_ins in itertools.pairwise(instrs)
        }

    def is_unboxed_load(self, v: Value) -> ta.TypeGuard[LoadLocal]:
        return isinstance(v, LoadLocal) and v.index in self.unboxed_arg_set

    def next_offset_of(self, offset: int) -> int:
        return self._next_off.get(offset, -1)

    def init_slots(self, order: ta.Sequence[ta.Any]) -> None:
        """Analyze written locals and allocate C-stack homes for them plus the cold deopt packing buffer."""

        lo = self._lo
        b = lo.b
        written: set[int] = set()
        stack_depths: set[int] = set()
        max_slots = lo.nlp
        for blk in order:
            bailed = False
            bail_op = self.bailed_at.get(blk)
            start_i = 2 if blk is self.coro_start else 0
            for op in blk.ops[start_i:]:
                if bail_op is not None and op is bail_op:
                    if (bst := op.state) is not None:
                        for idx, _ in bst.pending:
                            written.add(idx)
                        max_slots = max(max_slots, lo.nlp + len(bst.stack))
                        if bst.callee is not None:
                            for cf in bst.callee.chain():
                                max_slots = max(max_slots, len(cf.locals) + len(cf.stack))

                    bailed = True
                    break

                if isinstance(op, (StoreLocal, SwapLocal, MaterializeLocal)):
                    written.add(op.index)

                elif isinstance(op, CopyFreeVars):
                    for idx in range(op.base, op.base + op.count):
                        written.add(idx)

                elif isinstance(op, LoadStack):
                    stack_depths.add(lo.nlp + op.depth)

                if (st := op.state) is not None and not _op_never_leaves(op):
                    for idx, _ in st.pending:
                        written.add(idx)
                    max_slots = max(max_slots, lo.nlp + len(st.stack))
                    if st.callee is not None:
                        for cf in st.callee.chain():
                            max_slots = max(max_slots, len(cf.locals) + len(cf.stack))

            term = blk.term
            if isinstance(term, ForIter) and term.state.callee is None and len(term.state.stack) >= 2 and isinstance(
                    term.state.stack[-2].value,
                    (VirtualSeqIter, VirtualTupleIter, VirtualEnumIter, VirtualDictIter, VirtualSetIter),
            ):
                stack_depths.add(lo.nlp + term.instr.stack_depth)

            if not bailed and isinstance(term, (Leave, Raise, ForIter)) and (st := term.state) is not None:
                for idx, _ in st.pending:
                    written.add(idx)
                max_slots = max(max_slots, lo.nlp + len(st.stack))
                if st.callee is not None:
                    for cf in st.callee.chain():
                        max_slots = max(max_slots, len(cf.locals) + len(cf.stack))

        self.written_locals = tuple(sorted(written))
        self.here = b.alloc8(8)
        if not lo._use_deopt_vm:  # noqa: SLF001
            self.deopt_buf = b.alloc8(8 * max(1, max_slots))
        for idx in self.written_locals:
            self.local_slots[idx] = b.alloc8(8)
        for sidx in sorted(stack_depths):
            self.stack_slots[sidx] = b.alloc8(8)
        if self.unboxed_ret_int:
            for blk in order:
                if blk not in self.bailed_at and isinstance(blk.term, Return) and blk.ops:
                    last_op = blk.ops[-1]
                    if last_op is blk.term.value and (
                            isinstance(last_op, BoxInt) or
                            (isinstance(last_op, MaterializeLocal) and len(last_op.args) == 1 and
                             last_op.args[0].rep is Rep.INT)
                    ):
                        self.skip_return_mats.add(last_op)

    def _prologue_deopt(self) -> str:
        if self._deopt_prologue_lbl is None:
            self._deopt_prologue_lbl = self._lo.cont(cold=True)
        return self._deopt_prologue_lbl

    def emit_prologue(self) -> None:
        """Emit compact frameless guards, commit recursion depth, and initialize written local slots."""

        lo = self._lo
        b = lo.b
        lay = entry_layout()
        miss = self._prologue_deopt()

        # 1. C stack soft limit
        c_ok = lo.cont()
        b.jnz(
            b.cmp('cugel', self.here, b.load(b.add(lo.tstate, lay.tstate_c_stack_soft_limit_offset), ty=Ty.L), ty=Ty.W),
            c_ok,
            miss,
        )
        b.block(c_ok)

        # 2. Python recursion depth remaining
        depth_at = b.add(lo.tstate, lay.tstate_py_recursion_remaining_offset)
        depth = b.load(depth_at, ty=Ty.W)
        d_ok = lo.cont()
        b.jnz(b.cmp('csgtw', depth, 0, ty=Ty.W), d_ok, miss)
        b.block(d_ok)

        # 3. Local code monitoring inactive
        mon = b.load(b.copy(id(lo.code) + _OBJ.code_monitoring_offset), ty=Ty.L, op='ldarl')
        mon_ok, has_mon = lo.cont(), lo.cont(cold=True)
        b.jnz(b.cmp('ceql', mon, 0, ty=Ty.W), mon_ok, has_mon)
        b.block(has_mon, cold=True)
        tools = b.add(mon, _OBJ.monitoring_local_tools_offset)
        b.jnz(b.cmp('ceql', b.or_(b.load(tools, ty=Ty.L), b.load(b.add(tools, 8), ty=Ty.L)), 0, ty=Ty.W), mon_ok, miss)
        b.block(mon_ok)

        # 4. Watched globals/builtins match (checked on `func` directly, no `_PyInterpreterFrame`)
        if (watched := lo._watch_dicts) is not None:  # noqa: SLF001
            same_g, same_b = lo.cont(), lo.cont()
            g = b.load(b.add(self.func, lay.function_globals_offset), ty=Ty.L)
            b.jnz(b.cmp('ceql', g, watched[0], ty=Ty.W), same_g, miss)
            b.block(same_g)
            bi = b.load(b.add(self.func, lay.function_builtins_offset), ty=Ty.L)
            b.jnz(b.cmp('ceql', bi, watched[1], ty=Ty.W), same_b, miss)
            b.block(same_b)

        # 5. DepSet validity
        if lo.deps.has_deps:
            deps_ok = lo.cont()
            b.jnz(lo._deps_ok(), deps_ok, miss)  # noqa: SLF001
            b.block(deps_ok)

        # Commit: decrement py_recursion_remaining and initialize written local slots
        b.store(b.sub(depth, 1, ty=Ty.W), depth_at, ty=Ty.W)
        for idx in self.written_locals:
            slot = self.local_slots[idx]
            if idx < self.argcount and idx not in self.unboxed_arg_set:
                b.store(b.sr_borrow(self.arg_params[idx]), slot, ty=Ty.L)
            else:
                b.store(b.sr_null(), slot, ty=Ty.L)

    def emit_prologue_deopt_block(self) -> None:
        if self._deopt_prologue_lbl is not None:
            b = self._lo.b
            b.block(self._deopt_prologue_lbl, cold=True)
            b.ret(MirConst(UNBOXED_INT_DEOPT if self.unboxed_ret_int else FRAMELESS_DEOPT))

    def load_local(self, index: int) -> MirValue:
        if (slot := self.local_slots.get(index)) is not None:
            return self._lo.b.load(slot, ty=Ty.L)
        if index < self.argcount:
            return self._lo.b.sr_borrow(self.arg_params[index])
        return self._lo.b.sr_null()

    def slot(self, index: int) -> Temp:
        if index < self._lo.nlp:
            return self.local_slots[index]
        return self.stack_slots[index]

    def emit_epilogue_cleanup(self) -> None:
        """Close every written local slot and restore `tstate->py_recursion_remaining`."""

        lo = self._lo
        b = lo.b
        lay = entry_layout()
        for idx in self.written_locals:
            b.sr_xclose(b.load(self.local_slots[idx], ty=Ty.L))
        depth_at = b.add(lo.tstate, lay.tstate_py_recursion_remaining_offset)
        b.store(b.add(b.load(depth_at, ty=Ty.W), 1, ty=Ty.W), depth_at, ty=Ty.W)

    def _pack_value(self, v: Value, temps: list[MirValue]) -> MirValue:
        lo = self._lo
        b = lo.b

        if isinstance(v, (VirtualTuple, VirtualList, VirtualDict, VirtualEmptyDict, VirtualBoundMethod, VirtualRecord)):
            ref = lo.materialize_virtual(v)
            temps.append(ref)
            return ref

        if isinstance(v, VirtualSeqIter):
            raw_seq = lo.val(v.args[0])
            idx = b.load(lo._viter_idx[v], ty=Ty.L)  # noqa: SLF001
            if v.sliced:
                end_v = b.load(lo._viter_end[v], ty=Ty.L)  # noqa: SLF001
                sl_helper = (
                    'paal_make_bytes_slice_iter_steal' if v.kind is bytes else
                    'paal_make_tuple_slice_iter_steal' if v.kind is tuple else
                    'paal_make_list_slice_iter_steal'
                )
                it = check.not_none(b.call(
                    lo.helper(sl_helper),
                    [(Ty.L, b.sr_borrow(raw_seq)), (Ty.L, idx), (Ty.L, end_v)],
                    ty=Ty.L,
                ))
            else:
                helper = 'paal_make_rev_iter_steal' if v.reverse else 'paal_make_seq_iter_steal'
                it = check.not_none(b.call(lo.helper(helper), [(Ty.L, b.sr_borrow(raw_seq)), (Ty.L, idx)], ty=Ty.L))

            ok = lo.cont(cold=True)
            b.jnz_nonnull(it, ok, lo.oom())
            b.block(ok, cold=True)
            ref = b.sr_steal(it)
            temps.append(ref)
            return ref

        if isinstance(v, VirtualEnumIter):
            raw_seq = lo.val(v.args[0])
            idx = b.load(lo._viter_idx[v], ty=Ty.L)  # noqa: SLF001
            it = check.not_none(b.call(
                lo.helper('paal_make_enum_iter_steal'), [(Ty.L, b.sr_borrow(raw_seq)), (Ty.L, idx)], ty=Ty.L))
            ok = lo.cont(cold=True)
            b.jnz_nonnull(it, ok, lo.oom())
            b.block(ok, cold=True)
            ref = b.sr_steal(it)
            temps.append(ref)
            return ref

        if isinstance(v, VirtualDictIter):
            raw_d = lo.val(v.args[0])
            pos = b.load(lo._vdict_pos[v], ty=Ty.L)  # noqa: SLF001
            used = b.load(lo._vdict_used[v], ty=Ty.L)  # noqa: SLF001
            rem = b.load(lo._vdict_rem[v], ty=Ty.L)  # noqa: SLF001
            it = check.not_none(b.call(
                lo.helper('paal_make_dict_iter_steal'),
                [(Ty.L, b.sr_borrow(raw_d)), (Ty.W, MirConst(v.mode | (4 if v.frozen else 0))),
                 (Ty.L, pos), (Ty.L, used), (Ty.L, rem)],
                ty=Ty.L,
            ))
            ok = lo.cont(cold=True)
            b.jnz_nonnull(it, ok, lo.oom())
            b.block(ok, cold=True)
            ref = b.sr_steal(it)
            temps.append(ref)
            return ref

        if isinstance(v, VirtualSetIter):
            raw_s = lo.val(v.args[0])
            pos = b.load(lo._vset_pos[v], ty=Ty.L)  # noqa: SLF001
            used = b.load(lo._vset_used[v], ty=Ty.L)  # noqa: SLF001
            rem = b.load(lo._vset_rem[v], ty=Ty.L)  # noqa: SLF001
            it = check.not_none(b.call(
                lo.helper('paal_make_set_iter_steal'),
                [(Ty.L, b.sr_borrow(raw_s)), (Ty.L, pos), (Ty.L, used), (Ty.L, rem)],
                ty=Ty.L,
            ))
            ok = lo.cont(cold=True)
            b.jnz_nonnull(it, ok, lo.oom())
            b.block(ok, cold=True)
            ref = b.sr_steal(it)
            temps.append(ref)
            return ref

        if isinstance(v, VirtualTupleIter):
            idx = b.load(lo._viter_idx[v], ty=Ty.L)  # noqa: SLF001
            if v.args:
                scratch = lo.scratch
                for k, a in enumerate(v.args):
                    b.store(b.sr_borrow(lo.val(a)), b.add(scratch, 8 * k), ty=Ty.L)
                sc_arg: MirValue = scratch
            else:
                sc_arg = MirConst(0)

            tup = check.not_none(b.call(
                lo.helper('ll_make_tuple_steal'),
                [(Ty.L, sc_arg), (Ty.L, MirConst(len(v.args))), (Ty.L, b.tid)],
                ty=Ty.L,
            ))
            tup_ok = lo.cont(cold=True)
            b.jnz_nonnull(tup, tup_ok, lo.oom())
            b.block(tup_ok, cold=True)
            helper = 'paal_make_rev_iter_steal' if v.reverse else 'paal_make_seq_iter_steal'
            it = check.not_none(b.call(lo.helper(helper), [(Ty.L, b.sr_steal(tup)), (Ty.L, idx)], ty=Ty.L))
            ok = lo.cont(cold=True)
            b.jnz_nonnull(it, ok, lo.oom())
            b.block(ok, cold=True)
            ref = b.sr_steal(it)
            temps.append(ref)
            return ref

        if isinstance(v, VirtualRangeIter):
            cur = b.load(lo._vrange_cur[v], ty=Ty.L)  # noqa: SLF001
            rem = b.load(lo._vrange_rem[v], ty=Ty.L)  # noqa: SLF001
            step_v: MirValue = (
                MirConst(v.args[2].value)
                if isinstance(v.args[2], ConstInt)
                else b.load(lo._vrange_step[v], ty=Ty.L)  # noqa: SLF001
            )
            it = check.not_none(b.call(
                lo.helper('paal_make_range_iter'), [(Ty.L, cur), (Ty.L, rem), (Ty.L, step_v)], ty=Ty.L))
            ok = lo.cont(cold=True)
            b.jnz_nonnull(it, ok, lo.oom())
            b.block(ok, cold=True)
            ref = b.sr_steal(it)
            temps.append(ref)
            return ref

        if isinstance(v, LoadLocal) and v.index in self.unboxed_arg_set:
            ref = lo.box_int_sr(self.arg_params[v.index])
            temps.append(ref)
            return ref

        if v.rep is Rep.INT or v.rep is Rep.FLOAT:
            ref = b.sr_steal(lo.box(lo.val(v), v.rep))
            temps.append(ref)
            return ref

        if v.rep is Rep.BOOL:
            return lo.bool_ref(lo.val(v))
        if isinstance(v, Null):
            return b.sr_null()
        return lo.val(v)

    def _pack_and_push_callee(
            self,
            cf: CalleeFrame,
            offset: int,
            *,
            is_leaf: bool,
            next_offset: int,
            pending_drop: MirValue,
            pop_stack: int = 0,
    ) -> None:
        lo = self._lo
        b = lo.b
        buf = self.deopt_buf
        temps: list[MirValue] = []
        at = 0

        for v in cf.locals:
            if v is None:
                b.store(b.sr_null(), b.add(buf, 8 * at), ty=Ty.L)
            else:
                b.store(self._pack_value(v, temps), b.add(buf, 8 * at), ty=Ty.L)

            at += 1

        stk = cf.stack[:len(cf.stack) - pop_stack] if pop_stack else cf.stack
        for entry in stk:
            b.store(self._pack_value(entry.value, temps), b.add(buf, 8 * at), ty=Ty.L)
            at += 1

        shape = len(cf.locals) | (len(stk) << 16) | (offset << 32) | ((1 << 63) if is_leaf else 0)
        b.call(
            lo.helper('paal_hir_frameless_push_deopt'),
            [
                (Ty.L, lo.tstate),
                (Ty.L, b.copy(id(cf.func))),
                (Ty.L, buf),
                (Ty.L, MirConst(shape)),
                (Ty.L, MirConst(next_offset)),
                (Ty.L, pending_drop),
            ],
            ty=None,
        )
        for t in temps:
            b.sr_close(t)

    def _pack_and_push_self(
            self,
            state: FrameState,
            offset: int,
            *,
            is_leaf: bool,
            next_offset: int,
            pending_drop: MirValue,
            pop_stack: int = 0,
    ) -> None:
        lo = self._lo
        b = lo.b
        buf = self.deopt_buf
        temps: list[MirValue] = []
        # For unboxed int params that have a `local_slots[idx]` (solely due to `state.pending` writes), lazily seed
        # `local_slots[idx]` with the boxed initial arg before `lo.flush(state)` whenever `idx` is not unconditionally
        # overwritten by `state.pending` (closed by `emit_epilogue_cleanup` after `paal_hir_frameless_push_deopt`).
        if self.unboxed_arg_set:
            pending_set = {i for i, _ in state.pending}
            live_set = {i for i, _ in state.live}
            for idx in self.written_locals:
                if idx in self.unboxed_arg_set and (idx not in pending_set or idx in live_set):
                    b.store(lo.box_int_sr(self.arg_params[idx]), self.local_slots[idx], ty=Ty.L)
        # Flush pending numeric locals into self.local_slots first so deopt_buf[idx] has exact values.
        objects = lo.flush(state)
        for idx in range(lo.nlp):
            if idx in objects:
                b.store(objects[idx], b.add(buf, 8 * idx), ty=Ty.L)
            elif idx in self.unboxed_arg_set and idx not in self.local_slots:
                ref = lo.box_int_sr(self.arg_params[idx])
                temps.append(ref)
                b.store(ref, b.add(buf, 8 * idx), ty=Ty.L)
            else:
                b.store(self.load_local(idx), b.add(buf, 8 * idx), ty=Ty.L)

        stk = state.stack[:len(state.stack) - pop_stack] if pop_stack else state.stack
        for depth, entry in enumerate(stk):
            if entry.local is not None:
                ref = b.sr_borrow(objects[entry.local])
            else:
                ref = self._pack_value(entry.value, temps)

            b.store(ref, b.add(buf, 8 * (lo.nlp + depth)), ty=Ty.L)

        shape = lo.nlp | (len(stk) << 16) | (offset << 32) | ((1 << 63) if is_leaf else 0)
        b.call(
            lo.helper('paal_hir_frameless_push_deopt'),
            [
                (Ty.L, lo.tstate),
                (Ty.L, self.func),
                (Ty.L, buf),
                (Ty.L, MirConst(shape)),
                (Ty.L, MirConst(next_offset)),
                (Ty.L, pending_drop),
            ],
            ty=None,
        )
        for t in temps:
            b.sr_close(t)

    def emit_resume_exit(
            self,
            state: FrameState,
            *,
            offset: int | None = None,
            next_offset: int = -1,
            pending_drop: MirValue | None = None,
            pop_stack: int = 0,
            is_leaf: bool = True,
            extra_drops: ta.Sequence[MirValue] = (),
            close_popped: bool = False,
            miss_targets: ta.Sequence[tuple[str, int, MirValue, int | None, bool]] = (),
    ) -> None:
        """
        Push this frameless function's live state (and any spliced callee chain) onto `paal_tls_frameless_deopt`,
        close owned local slots and drops, restore `py_recursion_remaining`, and return `FRAMELESS_RESUME`.
        """

        lo = self._lo
        if lo._use_deopt_vm:  # noqa: SLF001
            lo._deopt_emit.emit_frameless_resume_exit(  # noqa: SLF001
                state,
                offset=offset,
                next_offset=next_offset,
                pending_drop=pending_drop,
                pop_stack=pop_stack,
                is_leaf=is_leaf,
                extra_drops=extra_drops,
                close_popped=close_popped,
                miss_targets=miss_targets,
            )
            return
        b = lo.b
        lo.emit_unlock_all_array_locks()
        if self.coro_sync:
            # Pure sync-await coroutine entry: zero heap/global mutations occurred, so close live owned values
            # on the virtual stack + drops + written locals, restore recursion depth, and return FRAMELESS_DEOPT
            # so the outermost framed caller falls back to normal coroutine creation (`CALL -> GET_AWAITABLE -> SEND`).
            seen_vr: set[int] = set()
            for entry in state.stack:
                v = entry.value
                if isinstance(v, VirtualBoundMethod):
                    b.sr_xclose(lo.val(v.args[0]))
                    if v.obj_owned:
                        b.sr_xclose(lo.val(v.args[1]))

                elif (
                        entry.owned and not entry.dup and isinstance(v, VirtualRecord) and
                        v.owned_mask and id(v) not in seen_vr
                ):
                    seen_vr.add(id(v))
                    for k, a in enumerate(v.args[1:]):
                        if v.owned_mask & (1 << k):
                            b.sr_xclose(lo.val(a))

                elif (
                        entry.owned and not entry.dup and entry.local is None and v.rep is Rep.REF and
                        not isinstance(
                            v,
                            (
                                Const, Null, BoxBool,
                                VirtualTuple, VirtualList, VirtualDict, VirtualEmptyDict, VirtualRecord,
                            ),
                        )
                ):
                    b.sr_xclose(lo.val(v))

            for _, v in state.pending:
                if isinstance(v, VirtualRecord) and v.owned_mask and id(v) not in seen_vr:
                    seen_vr.add(id(v))
                    for k, a in enumerate(v.args[1:]):
                        if v.owned_mask & (1 << k):
                            b.sr_xclose(lo.val(a))

            for v in state.drops:
                b.sr_xclose(lo.val(v))
            if pending_drop is not None:
                b.sr_xclose(pending_drop)
            for d in extra_drops:
                b.sr_xclose(d)
            self.emit_epilogue_cleanup()
            b.ret(MirConst(FRAMELESS_DEOPT))
            return

        drop_sr: MirValue = pending_drop if pending_drop is not None else b.sr_null()

        lo.begin_virt_cache()
        try:
            if (
                    state.callee is not None and
                    not state.callee.done and
                    is_leaf and
                    offset is None and
                    pending_drop is None and
                    pop_stack == 0
            ):
                # Nothing in the spliced body has taken visible effect yet: resume `self` at the call itself.
                self._pack_and_push_self(
                    state,
                    state.instr.offset,
                    is_leaf=True,
                    next_offset=-1,
                    pending_drop=b.sr_null(),
                    pop_stack=0,
                )

            elif state.callee is not None:
                chain = state.callee.chain()
                outermost = chain[0]

                # Push innermost -> outermost callee, then self (paal_hir_frameless_finish pops outermost first).
                for rev_i, cf in enumerate(reversed(chain)):
                    cf_leaf = is_leaf and rev_i == 0
                    if rev_i == 0:
                        cf_off = offset if offset is not None else cf.instr.resume_offset
                        cf_next = (
                            (next_offset | (_PUSH_NULL if cf.push_null else 0))
                            if next_offset >= 0 else next_offset
                        )
                        cf_drop = drop_sr
                        cf_pop = pop_stack
                    else:
                        cf_off = cf.instr.offset
                        cf_next = (
                            cf.next_offset |
                            (_PUSH_NULL if cf.push_null else 0) |
                            (_DISCARD_RESULT if cf.discard_result else 0)
                        ) if cf.next_offset >= 0 else -1
                        cf_drop = b.sr_null()
                        cf_pop = 0

                    self._pack_and_push_callee(
                        cf,
                        cf_off,
                        is_leaf=cf_leaf,
                        next_offset=cf_next,
                        pending_drop=cf_drop,
                        pop_stack=cf_pop,
                    )

                self_next = self.next_offset_of(state.instr.offset)
                if self_next >= 0:
                    sname = state.instr.opinfo.name
                    if sname in ('STORE_ATTR', 'STORE_SUBSCR'):
                        self_next |= _DISCARD_RESULT
                    elif sname == 'LOAD_ATTR' and bool(state.instr.oparg & 1):
                        self_next |= _PUSH_NULL
                self._pack_and_push_self(
                    state,
                    state.instr.offset,
                    is_leaf=False,
                    next_offset=self_next,
                    pending_drop=b.sr_null(),
                    pop_stack=outermost.window,
                )

            else:
                self_off = offset if offset is not None else state.instr.resume_offset
                self._pack_and_push_self(
                    state,
                    self_off,
                    is_leaf=is_leaf,
                    next_offset=next_offset,
                    pending_drop=drop_sr,
                    pop_stack=pop_stack,
                )
        finally:
            lo.end_virt_cache()

        drop_ids: set[int] = {id(v) for v in state.drops}
        stack_to_close = (
            state.stack[:len(state.stack) - pop_stack]
            if (state.callee is None and pop_stack > 0 and not close_popped) else
            state.stack
        )
        seen_vr_n: set[int] = set()
        seen_viter: set[int] = set()
        for _, v in state.pending:
            if isinstance(v, VirtualRecord) and v.owned_mask and id(v) not in seen_vr_n:
                seen_vr_n.add(id(v))
                for k, a in enumerate(v.args[1:]):
                    if (v.owned_mask & (1 << k)) and id(a) not in drop_ids:
                        b.sr_xclose(lo.val(a))

        for entry in stack_to_close:
            v = entry.value
            if isinstance(v, VirtualBoundMethod):
                if id(v.args[0]) not in drop_ids:
                    b.sr_xclose(lo.val(v.args[0]))
                if v.obj_owned and id(v.args[1]) not in drop_ids:
                    b.sr_xclose(lo.val(v.args[1]))

            elif (
                    entry.owned and
                    not entry.dup and
                    isinstance(v, VirtualRecord) and
                    v.owned_mask and
                    id(v) not in seen_vr_n
            ):
                seen_vr_n.add(id(v))
                for k, a in enumerate(v.args[1:]):
                    if (v.owned_mask & (1 << k)) and id(a) not in drop_ids:
                        b.sr_xclose(lo.val(a))

            elif (
                    entry.owned and
                    not entry.dup and
                    isinstance(v, (VirtualSeqIter, VirtualEnumIter, VirtualDictIter, VirtualSetIter)) and
                    id(v) not in seen_viter
            ):
                seen_viter.add(id(v))
                if id(v.args[0]) not in drop_ids:
                    b.sr_xclose(lo.val(v.args[0]))

            elif entry.owned and not entry.dup and isinstance(v, VirtualTupleIter) and id(v) not in seen_viter:
                seen_viter.add(id(v))
                for a in v.args:
                    if id(a) not in drop_ids:
                        b.sr_xclose(lo.val(a))

            elif (
                    entry.owned and
                    not entry.dup and
                    entry.local is None and
                    v.rep is Rep.REF and
                    id(v) not in drop_ids and
                    not (isinstance(v, LoadLocal) and v.index in self.unboxed_arg_set) and
                    not isinstance(
                        v,
                        (
                            Const,
                            Null,
                            BoxBool,
                            VirtualTuple,
                            VirtualList,
                            VirtualDict,
                            VirtualEmptyDict,
                            VirtualRecord,
                            VirtualRangeIter,
                        ),
                    )
            ):
                b.sr_xclose(lo.val(v))

        for v in state.drops:
            b.sr_xclose(lo.val(v))
        for d in extra_drops:
            b.sr_xclose(d)
        self.emit_epilogue_cleanup()
        b.ret(MirConst(UNBOXED_INT_RESUME if self.unboxed_ret_int else FRAMELESS_RESUME))
