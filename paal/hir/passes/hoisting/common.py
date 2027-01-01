"""Shared loop analysis, CFG rewriting, and fused-use matching helpers for `hoisting`."""
import array
import typing as ta

from ....cpy.layout import array_layout
from ....cpy.layout import bytearray_layout
from ....cpy.layout import object_layout
from ...ir.graphs import NON_CLOBBERING_TERM_SET
from ...ir.graphs import Block
from ...ir.graphs import Branch
from ...ir.graphs import ForIter
from ...ir.graphs import Graph
from ...ir.graphs import Jump
from ...ir.graphs import Leave
from ...ir.graphs import Raise
from ...ir.graphs import Return
from ...ir.graphs import Send
from ...ir.ops import ArrayAppendInt
from ...ir.ops import ArrayBuf
from ...ir.ops import ArrayDoubleItem
from ...ir.ops import ArrayIntItem
from ...ir.ops import ArrayLen
from ...ir.ops import ArrayPopInt
from ...ir.ops import BackEdge
from ...ir.ops import BoolOf
from ...ir.ops import Call
from ...ir.ops import CallBuiltin
from ...ir.ops import CallC
from ...ir.ops import Close
from ...ir.ops import Const
from ...ir.ops import ConstBool
from ...ir.ops import ConstFloat
from ...ir.ops import ConstInt
from ...ir.ops import CopyFreeVars
from ...ir.ops import Dup
from ...ir.ops import FloatBinary
from ...ir.ops import FloatCompare
from ...ir.ops import Generic
from ...ir.ops import GetIter
from ...ir.ops import GuardIs
from ...ir.ops import GuardListOrTuple
from ...ir.ops import GuardNoFrameObject
from ...ir.ops import GuardType
from ...ir.ops import GuardVersionSet
from ...ir.ops import IntBinary
from ...ir.ops import IntCompare
from ...ir.ops import IntToFloat
from ...ir.ops import IsInstance
from ...ir.ops import IsInstanceKnown
from ...ir.ops import IsNone
from ...ir.ops import IsSame
from ...ir.ops import IsSubclass
from ...ir.ops import IsTypeVersion
from ...ir.ops import Length
from ...ir.ops import LoadLocal
from ...ir.ops import MaterializeLocal
from ...ir.ops import Op
from ...ir.ops import ReadGlobal
from ...ir.ops import Release
from ...ir.ops import Resumed
from ...ir.ops import SetFuncAttr
from ...ir.ops import StoreArrayDouble
from ...ir.ops import StoreArrayInt
from ...ir.ops import StoreLocal
from ...ir.ops import SwapLocal
from ...ir.ops import Truth
from ...ir.ops import TypeOf
from ...ir.ops import UnboxFloat
from ...ir.ops import UnboxInt
from ...ir.ops import UnboxNumber
from ...ir.ops import VirtualRecord
from ...ir.optraits import ARRAY_MUT_OPS
from ...ir.optraits import BORROW_ONLY_OPS
from ...ir.optraits import VIRTUAL_LOOP_ITER_SET
from ...ir.states import CalleeFrame
from ...ir.states import FrameState
from ...ir.states import StackEntry
from ...ir.values import Value
from ...lifting.tracking import type_in
from ..guards import is_non_clobbering


##


VIRTUAL_ITERS: tuple[type[Op], ...] = tuple(VIRTUAL_LOOP_ITER_SET)

ARRAY_MUT_OPS_TUPLE: tuple[type[Op], ...] = tuple(ARRAY_MUT_OPS)

CELL_REF = object_layout().cell_ref_offset

ARR = array_layout()
BA = bytearray_layout()

MAX_ARRAY_LOCK_SLOTS = 16

COMPACT_LIMIT = 1 << 59

MISSING = object()

HOIST_INT_BINOPS = frozenset({
    'add',
    'sub',
    'mul',
    'and',
    'or',
    'xor',
    'lshift',
    'rshift',
})

HOIST_FLOAT_BINOPS = frozenset({
    'add',
    'sub',
    'mul',
})

IMMUTABLE_LEN_KINDS: frozenset[type] = frozenset({
    tuple,
    str,
    bytes,
    frozenset,
    frozendict,
})

IMMUTABLE_OB_TYPE_CLASSES: frozenset[type] = frozenset({
    int,
    float,
    bool,
    str,
    bytes,
    bytearray,
    tuple,
    list,
    dict,
    frozendict,
    set,
    frozenset,
    range,
    array.array,
    type(None),
})

LOCAL_MUTATING_GENERIC_OPS: frozenset[str] = frozenset({
    'STORE_FAST',
    'STORE_FAST_LOAD_FAST',
    'STORE_FAST_STORE_FAST',
    'DELETE_FAST',
    'LOAD_LOCALS',
    'LOAD_FAST_AND_CLEAR',
    'STORE_DEREF',
    'DELETE_DEREF',
})

FRAME_SAFE_CLOBBER_BARRIER_READS: tuple[type[Op], ...] = (
    LoadLocal,
    GuardType,
    ArrayBuf,
    ArrayLen,
    ArrayIntItem,
    StoreArrayInt,
    ArrayDoubleItem,
    StoreArrayDouble,
    ArrayAppendInt,
    ArrayPopInt,
)

COND_GUARD_CONFLICT_OPS: tuple[type[Op], ...] = (
    IsNone,
    IsSame,
    GuardIs,
    Truth,
    BoolOf,
    TypeOf,
    IsInstance,
    IsInstanceKnown,
    IsSubclass,
    GuardListOrTuple,
    IsTypeVersion,
    GuardVersionSet,
)

# Pure, non-raising, non-mutating bytecodes that may precede the first state-bearing op in a loop header
# (e.g. `while i < len(s):` begins with `LOAD_FAST_BORROW i` before `LOAD_GLOBAL len`).
PURE_HEADER_PREFIX = frozenset({
    'CACHE',
    'LOAD_COMMON_CONSTANT',
    'LOAD_CONST',
    'LOAD_FAST',
    'LOAD_FAST_BORROW',
    'LOAD_FAST_BORROW_LOAD_FAST_BORROW',
    'LOAD_FAST_LOAD_FAST',
    'LOAD_SMALL_INT',
    'NOP',
    'NOT_TAKEN',
    'PUSH_NULL',
})

PURE_HEADER_OPS = (
    BoolOf,
    Const,
    ConstBool,
    ConstFloat,
    ConstInt,
    FloatBinary,
    FloatCompare,
    IntBinary,
    IntCompare,
    IntToFloat,
    IsNone,
    IsSame,
    TypeOf,
)

PURE_SUCC_SCAN_OPS = (
    *PURE_HEADER_OPS,
    LoadLocal,
)


##


def strip_dup(v: Value) -> Value:
    while isinstance(v, Dup):
        v = v.args[0]
    return v


def dominates(idom: dict[Block, Block | None], a: Block, b: Block) -> bool:
    at: Block | None = b
    while at is not None:
        if at is a:
            return True
        at = idom.get(at)

    return False


def with_drop(state: FrameState, v: Value) -> FrameState:
    return FrameState(
        state.instr,
        state.stack,
        state.pending,
        state.live,
        (*state.drops, v),
        state.callee,
    )


def strip_drop_from_state(state: FrameState, target: Value) -> FrameState:
    if not any(v is target for v in state.drops):
        return state
    return FrameState(
        state.instr,
        state.stack,
        state.pending,
        state.live,
        tuple(v for v in state.drops if v is not target),
        state.callee,
    )


def with_pending(
        state: FrameState,
        idx: int,
        val: Value,
        live_val: Value | None = None,
) -> FrameState:
    return FrameState(
        state.instr,
        state.stack,
        (*state.pending, (idx, val)),
        (*state.live, (idx, live_val)) if live_val is not None else state.live,
        state.drops,
        state.callee,
    )


def is_single_kill(op: Op, v: Value) -> bool:
    if isinstance(op, Close):
        return op.args[0] is v

    if isinstance(op, Release) and not op.observed:
        return (
            len(op.args) == 1 and
            op.args[0] is v and
            (op.state is None or not any(sv is v for sv in op.state.values()))
        )

    return False


def state_has_ctor_inst(state: FrameState, v: Value) -> bool:
    cf: CalleeFrame | None = state.callee
    while cf is not None:
        if cf.ctor_inst is v:
            return True
        cf = cf.parent

    return False


def replace_callee_unboxed(cf: CalleeFrame, repl: ta.Mapping[Value, Value]) -> CalleeFrame:
    return CalleeFrame(
        cf.func,
        cf.instr,
        tuple(repl.get(v, v) if v is not None else None for v in cf.locals),
        tuple(
            StackEntry(repl[e.value], False, None, False) if e.value in repl else e
            for e in cf.stack
        ),
        cf.resumed,
        cf.done,
        cf.window,
        cf.quiet,
        replace_callee_unboxed(cf.parent, repl) if cf.parent is not None else None,
        cf.next_offset,
        cf.push_null,
        cf.ctor_inst,
        cf.discard_result,
    )


def replace_state_unboxed(state: FrameState, repl: ta.Mapping[Value, Value]) -> FrameState:
    if not repl or not any(v in repl for v in state.values()):
        return state
    return FrameState(
        state.instr,
        tuple(
            StackEntry(repl[e.value], False, None, False) if e.value in repl else e
            for e in state.stack
        ),
        state.pending,
        state.live,
        tuple(v for v in state.drops if v not in repl),
        replace_callee_unboxed(state.callee, repl) if state.callee is not None else None,
    )


def rewrite_callee_hoisted_ref(cf: CalleeFrame, repl: ta.Mapping[Value, Value]) -> CalleeFrame:
    return CalleeFrame(
        cf.func,
        cf.instr,
        tuple(repl.get(v, v) if v is not None else None for v in cf.locals),
        tuple(
            StackEntry(repl[e.value], e.owned, e.local, True if e.owned else e.dup) if e.value in repl else e
            for e in cf.stack
        ),
        cf.resumed,
        cf.done,
        cf.window,
        cf.quiet,
        rewrite_callee_hoisted_ref(cf.parent, repl) if cf.parent is not None else None,
        cf.next_offset,
        cf.push_null,
        cf.ctor_inst,
        cf.discard_result,
    )


def rewrite_state_hoisted_ref(
        state: FrameState,
        repl: ta.Mapping[Value, Value],
        drop_val: Value,
) -> FrameState:
    new_stack = tuple(
        StackEntry(repl[e.value], e.owned, e.local, True if e.owned else e.dup) if e.value in repl else e
        for e in state.stack
    )
    new_drops = tuple(v for v in state.drops if v not in repl)
    if drop_val not in new_drops:
        new_drops = (*new_drops, drop_val)

    return FrameState(
        state.instr,
        new_stack,
        state.pending,
        state.live,
        new_drops,
        rewrite_callee_hoisted_ref(state.callee, repl) if state.callee is not None else None,
    )


##


def synth_pure_header_state(graph: Graph, header: Block, first_instr: ta.Any) -> FrameState | None:
    """
    Synthesize the entry `FrameState` at `first_instr` for a purely unboxed loop header (e.g. `while i < n:` where
    `header` contains only pure `IntCompare`/`Branch` ops with `state is None`). Requires `first_instr.stack_depth == 0`
    and recovers `(pending, live)` from an exclusive successor before any local mutation.
    """

    if first_instr.stack_depth != 0 or first_instr.opinfo.name == 'RESUME':
        return None
    if not isinstance(header.term, (Branch, Jump)) or getattr(header.term, 'state', None) is not None:
        return None
    if not all(isinstance(op, PURE_HEADER_OPS) and op.state is None for op in header.ops):
        return None

    header_ops = set(header.ops)
    cand: FrameState | None = None
    seen_ops: set[Op] = set(header_ops)
    path_blocks: list[Block] = [header]

    # Walk pure single-pred successors through both `Jump` and `Branch` (e.g. `while a < b and c < d:`) to locate
    # the first state-bearing op whose pending/live sets mirror `header`'s entry state.
    queue: list[tuple[Block, list[Block], set[Op]]] = []
    for succ in header.successors():
        if len(succ.preds) == 1 and not succ.phis:
            queue.append((succ, [header], set(header_ops)))

    visited: set[Block] = {header}
    while queue:
        cur, cur_path, cur_ops = queue.pop(0)
        if cur in visited:
            continue
        visited.add(cur)
        local_ops = set(cur_ops)
        aborted = False
        found: FrameState | None = None
        for op in cur.ops:
            if op.state is not None:
                found = op.state
                break
            if not isinstance(op, PURE_SUCC_SCAN_OPS):
                aborted = True
                break
            local_ops.add(op)
        if aborted:
            continue
        if found is None:
            tstate = getattr(cur.term, 'state', None)
            if tstate is not None:
                found = tstate
        if found is not None:
            if found.callee is None:
                cand = found
                seen_ops = local_ops
                path_blocks = cur_path
                break
            continue
        if isinstance(cur.term, (Jump, Branch)):
            next_path = [*cur_path, cur]
            for nxt in cur.successors():
                if len(nxt.preds) == 1 and not nxt.phis and nxt not in visited:
                    queue.append((nxt, next_path, local_ops))

    if cand is None:
        return None
    if (
            any(v in seen_ops for _, v in cand.pending) or
            any(v in seen_ops for _, v in cand.live) or
            any(v in seen_ops for v in cand.drops)
    ):
        return None

    # Cross-check sibling exclusive successors of every pure block on the chain so no pending local materialized
    # only on an exit arm can be missed.
    pend_idxs = {idx for idx, _ in cand.pending}
    checked_siblings: set[Block] = set(path_blocks)
    for pblk in path_blocks:
        for other in pblk.successors():
            if other in checked_siblings or len(other.preds) != 1 or other.phis:
                continue
            checked_siblings.add(other)
            mutated: set[int] = set()
            for op in other.ops:
                if isinstance(op, MaterializeLocal):
                    if op.index not in mutated and op.index not in pend_idxs:
                        return None
                    mutated.add(op.index)
                    continue
                if isinstance(op, (StoreLocal, SwapLocal)):
                    mutated.add(op.index)
                    continue
                if op.state is not None:
                    if not mutated and op.state.callee is None:
                        if {idx for idx, _ in op.state.pending} != pend_idxs:
                            return None
                    break
                if not isinstance(op, PURE_SUCC_SCAN_OPS):
                    break

    return FrameState(first_instr, (), cand.pending, cand.live, cand.drops, None)


def entry_state(graph: Graph, header: Block) -> FrameState | None:
    """The frame on arriving at the header's first state-bearing instruction (preceded only by pure loads)."""

    label = header.note
    block = next((b for b in graph.decoded.blocks if b.label == label), None)
    if block is None or not block.instrs:
        return None
    state: FrameState | None = None
    for op in header.ops:
        if op.state is not None:
            state = op.state
            break

    if state is None:
        state = getattr(header.term, 'state', None)
    if state is None:
        return synth_pure_header_state(graph, header, block.instrs[0])
    if state.callee is not None:
        return None
    target = state.instr.offset
    for instr in block.instrs:
        if instr.offset == target:
            return state
        if instr.opinfo.name not in PURE_HEADER_PREFIX:
            return None

    return None


##


def find_fused_unbox(
        b: Block,
        idx: int,
        src: Op,
        order: list[Block],
) -> tuple[Op, Op, list[Op]] | None:
    """
    If `src` (`LoadTupleItem`/`TupleItem`/`LoadField`/`ReadGlobal`) at `b.ops[idx]` is consumed ONLY by a single
    non-nullable `UnboxInt`/`UnboxFloat`/`UnboxNumber` and a single kill (`Close`/`Release`) in `b`, return
    `(unbox_op, kill_op, state_ops)`. Intervening cold `FrameState` uses in `b` between `idx` and `i_kill` are
    permitted for exact `UnboxInt`/`UnboxFloat` (rewritten via `replace_state_unboxed` to lazily box on deopt).
    """

    unbox_op: Op | None = None
    kill_op: Op | None = None
    i_unbox = -1
    i_kill = -1
    for j in range(idx + 1, len(b.ops)):
        op = b.ops[j]
        if any(a is src for a in op.args):
            if (
                unbox_op is None and
                isinstance(op, (UnboxInt, UnboxFloat, UnboxNumber)) and
                not getattr(op, 'maybe_null', False) and
                op.args[0] is src
            ):
                unbox_op = op
                i_unbox = j

            elif kill_op is None and is_single_kill(op, src):
                kill_op = op
                i_kill = j
                break

            else:
                return None

    if unbox_op is None or kill_op is None or i_unbox > i_kill:
        return None
    exact_unbox = isinstance(unbox_op, (UnboxInt, UnboxFloat))
    state_ops: list[Op] = []
    for ob in order:
        if any(v is src for phi in ob.phis for v in phi.incoming):
            return None

        for oj, op in enumerate(ob.ops):
            if op is src or op is unbox_op or op is kill_op:
                continue
            if any(a is src for a in op.args):
                return None

            if op.state is not None and any(v is src for v in op.state.values()):
                if (
                    not exact_unbox or
                    ob is not b or
                    not (idx < oj < i_kill) or
                    isinstance(op, Generic) or
                    (isinstance(op, Release) and op.observed) or
                    state_has_ctor_inst(op.state, src) or
                    any(pv is src for _, pv in op.state.pending) or
                    any(lv is src for _, lv in op.state.live) or
                    any(e.value is src and e.local is not None for e in op.state.stack)
                ):
                    return None

                state_ops.append(op)

        if ob.term is not None and any(v is src for v in ob.term.operands()):
            return None

    return unbox_op, kill_op, state_ops


def find_borrowed_tuple_unbox(
        b: Block,
        idx: int,
        src: Op,
        order: list[Block],
) -> tuple[Op, list[Op]] | None:
    """Variant of `find_fused_unbox` for a `borrowed=True` `TupleItem`/`LoadTupleItem` (no trailing `Close`)."""

    unbox_op: Op | None = None
    i_unbox = -1
    for j in range(idx + 1, len(b.ops)):
        op = b.ops[j]
        if any(a is src for a in op.args):
            if (
                unbox_op is None and
                isinstance(op, (UnboxInt, UnboxFloat, UnboxNumber)) and
                not getattr(op, 'maybe_null', False) and
                op.args[0] is src
            ):
                unbox_op = op
                i_unbox = j
            else:
                return None

    if unbox_op is None:
        return None
    exact_unbox = isinstance(unbox_op, (UnboxInt, UnboxFloat))
    state_ops: list[Op] = []
    for ob in order:
        if any(v is src for phi in ob.phis for v in phi.incoming):
            return None

        for oj, op in enumerate(ob.ops):
            if op is src or op is unbox_op:
                continue
            if any(a is src for a in op.args):
                return None
            if op.state is not None and any(v is src for v in op.state.values()):
                if (
                    not exact_unbox or
                    ob is not b or
                    oj <= idx or
                    oj > i_unbox or
                    isinstance(op, Generic) or
                    (isinstance(op, Release) and op.observed) or
                    state_has_ctor_inst(op.state, src) or
                    any(pv is src for _, pv in op.state.pending) or
                    any(lv is src for _, lv in op.state.live) or
                    any(e.value is src and e.local is not None for e in op.state.stack)
                ):
                    return None
                state_ops.append(op)

        if ob.term is not None and any(v is src for v in ob.term.operands()):
            return None

    return unbox_op, state_ops


def find_fused_bool(
        b: Block,
        idx: int,
        src: Op,
        order: list[Block],
) -> tuple[BoolOf, Op | None] | None:
    """
    If `src` (`LoadField`/`ReadGlobal`/`DictItem`/`DictGet`) at `b.ops[idx]` is consumed ONLY by a single
    `BoolOf(src)` (and optional trailing `Close`/`Release(quiet)` of `src`) in `b`, with no other uses anywhere
    in the graph (except `BoolOf.state`), return `(bool_op, kill_op)`.
    """

    bool_op: BoolOf | None = None
    kill_op: Op | None = None
    for j in range(idx + 1, len(b.ops)):
        op = b.ops[j]
        if any(a is src for a in op.args):
            if bool_op is None and isinstance(op, BoolOf) and op.args[0] is src:
                bool_op = op

            elif bool_op is not None and kill_op is None and is_single_kill(op, src):
                kill_op = op
                break

            else:
                return None

    if bool_op is None:
        return None

    for ob in order:
        if any(v is src for phi in ob.phis for v in phi.incoming):
            return None

        for op in ob.ops:
            if op is src or op is bool_op or op is kill_op:
                continue
            if any(v is src for v in op.operands()):
                return None

        if ob.term is not None and any(v is src for v in ob.term.operands()):
            return None

    return bool_op, kill_op


def dict_hoist_key(k: Value) -> tuple[ta.Any, ...]:
    if isinstance(k, Const):
        ktp = type(k.obj)
        if type_in(ktp, (str, int, bytes, bool)):
            return ('const', ktp, k.obj)
        if ktp is sentinel:
            return ('const_id', id(k.obj))
    return ('val', k)


def is_pure_dict_key(k: Value, key_type: type | None, imm_types: dict[Value, type]) -> bool:
    if isinstance(k, Const):
        return type_in(type(k.obj), (str, int, bytes, bool, sentinel))
    it = imm_types.get(k)
    return (
        key_type is str or key_type is int or key_type is sentinel or
        it is str or it is int or it is sentinel or
        k.type is str or k.type is int or k.type is sentinel
    )


def feeds_loop_exit(val: Value, body: set[Block], *, normal_only: bool = False) -> bool:
    """True if `val` (or values derived from it in `body`) feeds a `Branch` terminator that can exit `body`."""

    tainted: set[Value] = {val}
    changed = True
    while changed:
        changed = False
        for b in body:
            for phi in b.phis:
                if phi not in tainted and any(v in tainted for v in phi.incoming):
                    tainted.add(phi)
                    changed = True

            for op in b.ops:
                if op not in tainted and any(a in tainted for a in op.args):
                    tainted.add(op)
                    changed = True

    for b in body:
        term = b.term
        if isinstance(term, Branch) and term.cond in tainted:
            if any(
                s not in body and not (normal_only and isinstance(s.term, Leave))
                for s in term.successors()
            ):
                return True

    return False


def natural_loops(order: list[Block], idom: dict[Block, Block | None]) -> dict[Block, set[Block]]:
    index = {b: i for i, b in enumerate(order)}
    loops: dict[Block, set[Block]] = {}
    for b in order:
        for s in b.successors():
            if s in index and dominates(idom, s, b):
                body = loops.setdefault(s, {s})
                work = [b]
                while work:
                    at = work.pop()
                    if at in body:
                        continue
                    body.add(at)
                    work.extend(p for p in at.preds if p in index)

    return loops


def is_frame_safe_loop(body: set[Block]) -> tuple[bool, list[BackEdge]]:
    """
    True when a loop body (which may contain Python calls or loud `Release`s) is safe for frame-guarded invariant
    hoisting (`LoadLocal` of non-written bound locals, immutable-`ob_type` `GuardType`, and non-escaping local
    `ArrayBuf`/`ArrayLen`): every clobbering op that can continue in the loop is followed by `GuardNoFrameObject`
    in the same block before any barrier read, `BackEdge`, or successor block, and no op mutates locals directly.
    """

    back_edges: list[BackEdge] = []
    for b in body:
        unverified_clobber = False
        for op in b.ops:
            if isinstance(op, BackEdge):
                if unverified_clobber:
                    return False, []
                back_edges.append(op)

            elif isinstance(op, GuardNoFrameObject):
                unverified_clobber = False

            elif isinstance(op, (CopyFreeVars, SetFuncAttr)):
                return False, []

            elif isinstance(op, Generic) and op.instr.opinfo.name in LOCAL_MUTATING_GENERIC_OPS:
                return False, []

            elif is_non_clobbering(op) or (isinstance(op, Release) and op.quiet):
                if unverified_clobber and isinstance(op, FRAME_SAFE_CLOBBER_BARRIER_READS):
                    return False, []

            else:
                unverified_clobber = True

        term = b.term

        if isinstance(term, (Return, Leave, Raise)):
            continue

        if unverified_clobber:
            return False, []

        if isinstance(term, (Jump, Branch)):
            continue

        if isinstance(term, ForIter):
            if (
                term.state.callee is None and
                (
                    (term.viter is not None and isinstance(term.viter, VIRTUAL_ITERS)) or
                    (
                        len(term.state.stack) >= 2 and
                        (
                            isinstance(term.state.stack[-2].value, VIRTUAL_ITERS) or
                            (
                                isinstance(it := term.state.stack[-2].value, GetIter) and
                                type_in(it.kind, (range, list, tuple, str, bytes))
                            )
                        )
                    )
                )
            ):
                continue

        return False, []

    return True, back_edges


def is_fresh_array_ctor(val: Value) -> bool:
    return (
        isinstance(val, (Call, CallC, CallBuiltin)) and
        bool(val.args) and
        isinstance(val.args[0], Const) and
        val.args[0].obj is array.array
    )


def is_local_nonescaping_array(
        arr: Value,
        order: list[Block],
        body: set[Block],
        argcount: int,
) -> bool:
    """
    True when `arr` originates from a fresh `array.array(...)` call inside this function and never escapes to any
    call, heap store, container, phi, return, or size-mutating operation across the entire function. Under a
    `frame_safe_ok` loop, no call in `body` (and no other thread) can alias or resize `arr`.
    """

    if is_fresh_array_ctor(arr):
        def_v: Value = arr
    elif isinstance(arr, LoadLocal) and arr.index >= argcount:
        stores: list[StoreLocal] = []
        for b in order:
            for op in b.ops:
                if isinstance(op, (SwapLocal, MaterializeLocal)) and op.index == arr.index:
                    return False
                if isinstance(op, StoreLocal) and op.index == arr.index:
                    if b in body:
                        return False
                    stores.append(op)
        if len(stores) != 1 or not is_fresh_array_ctor(stores[0].args[0]):
            return False
        def_v = stores[0].args[0]
    else:
        return False

    aliases: set[Value] = {def_v}
    owned_locals: set[int] = set()
    grown = True
    while grown:
        grown = False
        for b in order:
            for op in b.ops:
                if isinstance(op, StoreLocal) and op.args[0] in aliases:
                    idx = op.index
                    if idx < argcount:
                        return False
                    if idx not in owned_locals:
                        # Ensure `idx` is never overwritten with anything outside `aliases`.
                        for b2 in order:
                            for op2 in b2.ops:
                                if isinstance(op2, (SwapLocal, MaterializeLocal)) and op2.index == idx:
                                    return False
                                if isinstance(op2, StoreLocal) and op2.index == idx and op2.args[0] not in aliases:
                                    return False
                        owned_locals.add(idx)
                        grown = True
                elif isinstance(op, LoadLocal) and op.index in owned_locals and op not in aliases:
                    aliases.add(op)
                    grown = True
                elif isinstance(op, Dup) and op.args[0] in aliases and op not in aliases:
                    aliases.add(op)
                    grown = True

    for b in order:
        for phi in b.phis:
            if any(v in aliases for v in phi.incoming):
                return False
        for op in b.ops:
            if not any(a in aliases for a in op.args):
                continue
            if isinstance(op, StoreLocal) and op.index in owned_locals and op.args[0] in aliases:
                continue
            if isinstance(op, (Dup, Close, Release)):
                continue
            if isinstance(op, GuardType) and op.cls is array.array and op.args[0] in aliases:
                continue
            if (
                isinstance(
                    op,
                    (
                        ArrayBuf,
                        ArrayLen,
                        Length,
                        ArrayIntItem,
                        ArrayDoubleItem,
                        StoreArrayInt,
                        StoreArrayDouble,
                    ),
                ) and
                op.args[0] in aliases and
                not any(x in aliases for x in op.args[1:])
            ):
                continue
            return False

        term = b.term
        if term is not None and not isinstance(term, (Jump, Leave, ForIter)):
            if any(v in aliases for v in term.operands()):
                return False

    return True


def is_non_clobbering_loop(
        body: set[Block],
        quiet_release_vals: set[Value] | None = None,
) -> tuple[bool, list[BackEdge]]:
    back_edges: list[BackEdge] = []
    for b in body:
        for op in b.ops:
            if isinstance(op, BackEdge):
                back_edges.append(op)

            elif (
                quiet_release_vals is not None and
                isinstance(op, Release) and
                not op.observed and
                bool(op.args) and
                all(a in quiet_release_vals for a in op.args)
            ):
                continue

            elif not is_non_clobbering(op):
                return False, []

        term = b.term
        if type(term) in NON_CLOBBERING_TERM_SET:
            continue

        if isinstance(term, ForIter):
            if (
                term.state.callee is None and
                (
                    (term.viter is not None and isinstance(term.viter, VIRTUAL_ITERS)) or
                    (
                        len(term.state.stack) >= 2 and
                        (
                            isinstance(term.state.stack[-2].value, VIRTUAL_ITERS) or
                            (
                                isinstance(it := term.state.stack[-2].value, GetIter) and
                                type_in(it.kind, (range, list, tuple, str, bytes))
                            )
                        )
                    )
                )
            ):
                continue

        return False, []

    return True, back_edges


def split_edge(graph: Graph, src: Block, dst: Block, note: str = 'edge') -> Block | None:
    """Insert a fresh block on the single CFG edge `src -> dst`. Returns None if unsupported or duplicate."""

    if src.successors().count(dst) != 1 or dst not in src.successors():
        return None

    t = src.term
    edge = graph.new_block(note)
    edge.loop = dst.loop
    edge.preds = [src]
    edge.term = Jump(target=dst)

    if isinstance(t, Jump):
        t.target = edge

    elif isinstance(t, Branch):
        if t.then is dst:
            t.then = edge
        elif t.orelse is dst:
            t.orelse = edge
        else:
            return None

    elif isinstance(t, ForIter):
        if t.body is dst:
            t.body = edge
        elif t.exhausted is dst:
            t.exhausted = edge
        else:
            return None

    elif isinstance(t, Send):
        if t.finished is dst:
            t.finished = edge
        elif t.yielded is dst:
            t.yielded = edge
        else:
            return None

    else:
        return None

    dst.preds[dst.preds.index(src)] = edge
    return edge


def is_loop_leave_exit(dst: Block, body: set[Block]) -> bool:
    """True if `dst` is a cold `Leave` exit block entered exclusively from `body`."""

    return (
        isinstance(dst.term, Leave) and
        bool(dst.preds) and
        all(p in body for p in dst.preds) and
        all(isinstance(o, (Resumed, Release, Close, MaterializeLocal)) for o in dst.ops)
    )


def state_safe_for_hoisted_ref(state: FrameState, lf: Value) -> bool:
    return (
        not state_has_ctor_inst(state, lf) and
        not any(pv is lf for _, pv in state.pending) and
        not any(lv is lf for _, lv in state.live) and
        not any(e.value is lf and e.local is not None for e in state.stack)
    )


def is_borrow_only_for_hoisted_lf(op: Op, body: set[Block], order: list[Block]) -> bool:
    if type(op) in BORROW_ONLY_OPS:
        return True

    if isinstance(op, VirtualRecord) and not op.owned_mask:
        for ob in order:
            if ob in body:
                continue
            if any(v is op for phi in ob.phis for v in phi.incoming):
                return False
            leave_exit = is_loop_leave_exit(ob, body)
            for uop in ob.ops:
                if any(v is op for v in uop.operands()) and not leave_exit:
                    return False
            if ob.term is not None and any(v is op for v in ob.term.operands()):
                if not leave_exit or not isinstance(ob.term, Leave):
                    return False
        return True

    return False


def can_hoist_owned_load_field(
        b: Block,
        idx: int,
        lf: Op,
        body: set[Block],
        order: list[Block],
        idom: dict[Block, Block | None],
        back_edge_blks: list[Block],
) -> Op | None:
    """
    If `lf` (`LoadField` returning an owned `Rep.REF`) is killed by a single dominating `Close`/`Release` in `body`,
    never escapes `body` (except through pure loop-local `Leave` exits), and is only passed to borrowing ops
    (`BORROW_ONLY_OPS` or loop-confined non-owning `VirtualRecord`) or safe `FrameState`s, return its kill op so `lf`
    can be hoisted to the loop preheader with `Close(lf)` on normal loop exits and `drops` on `Leave` exits.
    """

    kill_op: Op | None = None
    kb: Block | None = None
    i_kill = -1
    for ob in body:
        for j, op in enumerate(ob.ops):
            if op is lf:
                continue

            if any(a is lf for a in op.args):
                if is_single_kill(op, lf):
                    if kill_op is not None:
                        return None
                    kill_op = op
                    kb = ob
                    i_kill = j

                elif not is_borrow_only_for_hoisted_lf(op, body, order):
                    return None

    if kill_op is None or kb is None:
        return None

    if kb is b:
        if i_kill <= idx:
            return None
    else:
        if not dominates(idom, b, kb):
            return None
        if not back_edge_blks or not all(dominates(idom, kb, beb) for beb in back_edge_blks):
            return None

    for ob in order:
        if any(v is lf for phi in ob.phis for v in phi.incoming):
            return None

        in_body = ob in body
        leave_exit = (not in_body) and is_loop_leave_exit(ob, body)

        for op in ob.ops:
            if op is lf or op is kill_op:
                continue

            if any(a is lf for a in op.args):
                if not in_body or not is_borrow_only_for_hoisted_lf(op, body, order):
                    return None

            if op.state is not None and any(v is lf for v in op.state.values()):
                if (
                    (not in_body and not leave_exit) or
                    isinstance(op, Generic) or
                    (isinstance(op, Release) and op.observed) or
                    not state_safe_for_hoisted_ref(op.state, lf)
                ):
                    return None

        if ob.term is not None and any(v is lf for v in ob.term.operands()):
            if not leave_exit or not isinstance(ob.term, Leave):
                return None
            if not state_safe_for_hoisted_ref(ob.term.state, lf):
                return None

    return kill_op


def bound_locals_at(
        graph: Graph,
        idom: dict[Block, Block | None],
        block: Block,
        deleted_locals: set[int],
        non_null: set[Value],
) -> set[int]:
    """Local indices proven bound (non-null) at the end of `block`."""

    bound = {i for i in range(graph.argcount) if i not in deleted_locals}
    chain: list[Block] = []
    cur: Block | None = block
    while cur is not None:
        chain.append(cur)
        cur = idom.get(cur)

    for b in reversed(chain):
        for op in b.ops:
            if isinstance(op, (StoreLocal, SwapLocal, MaterializeLocal)) and op.index not in deleted_locals:
                bound.add(op.index)

            elif isinstance(op, LoadLocal) and op in non_null and op.index not in deleted_locals:
                bound.add(op.index)

    return bound


def global_is_compact_prim(op: ReadGlobal, u_op: Op) -> bool:
    """True if `op.global_name` currently resolves to a compact int/float matching `u_op` at compile time."""

    val = op.globals.get(op.global_name, MISSING)
    if val is MISSING:
        val = op.builtins.get(op.global_name, MISSING)
    if isinstance(u_op, UnboxInt):
        return type(val) is int and -COMPACT_LIMIT < val < COMPACT_LIMIT
    if isinstance(u_op, UnboxFloat):
        return type(val) is float
    return False
