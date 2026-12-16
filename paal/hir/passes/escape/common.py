"""Shared helpers, invariants, and bytecode-liveness utilities for `escape` (`pea`, `iters`, `fusions`)."""
import sys
import typing as ta

from .... import _rt
from ....bytecode.decoding import DecodedCode
from ...ir.graphs import Block
from ...ir.graphs import Branch
from ...ir.graphs import ForIter
from ...ir.graphs import Graph
from ...ir.graphs import Jump
from ...ir.graphs import Leave
from ...ir.graphs import Raise
from ...ir.graphs import Return
from ...ir.graphs import Send
from ...ir.graphs import Yield
from ...ir.ops import AllocInstance
from ...ir.ops import BoxBool
from ...ir.ops import BoxFloat
from ...ir.ops import BoxInt
from ...ir.ops import Call
from ...ir.ops import CallBound
from ...ir.ops import CallKnown
from ...ir.ops import CallRecord
from ...ir.ops import CheckBreaker
from ...ir.ops import Close
from ...ir.ops import Const
from ...ir.ops import ConstInt
from ...ir.ops import Dup
from ...ir.ops import Generic
from ...ir.ops import Item
from ...ir.ops import Leaf
from ...ir.ops import LoadTupleItem
from ...ir.ops import MaterializeLocal
from ...ir.ops import Null
from ...ir.ops import Op
from ...ir.ops import Release
from ...ir.ops import StoreLocal
from ...ir.ops import SwapLocal
from ...ir.ops import TupleItem
from ...ir.ops import VirtualBoundMethod
from ...ir.ops import VirtualDict
from ...ir.ops import VirtualDictIter
from ...ir.ops import VirtualEmptyDict
from ...ir.ops import VirtualEnumIter
from ...ir.ops import VirtualList
from ...ir.ops import VirtualRangeIter
from ...ir.ops import VirtualRecord
from ...ir.ops import VirtualSeqIter
from ...ir.ops import VirtualSetIter
from ...ir.ops import VirtualTuple
from ...ir.ops import VirtualTupleIter
from ...ir.reps import Rep
from ...ir.states import CalleeFrame
from ...ir.states import FrameState
from ...ir.states import StackEntry
from ...ir.values import Phi
from ...ir.values import Value
from ...lifting.tracking import NO_FINALIZER
from ..guards import is_non_clobbering


##


is_immortal: ta.Callable[[ta.Any], bool] = getattr(sys, '_is_immortal', lambda obj: False)

COMPACT_INT_LIMIT: int = 1 << 59

MEMBER_INT_BOUNDS: ta.Mapping[str, tuple[int, int]] = {
    'i8': (-128, 127),
    'u8': (0, 255),
    'i16': (-32768, 32767),
    'u16': (0, 65535),
    'i32': (-(1 << 31), (1 << 31) - 1),
    'u32': (0, (1 << 32) - 1),
    'u64': (0, COMPACT_INT_LIMIT - 1),
}

DEEP_STACK_GENERICS: frozenset[str] = frozenset({
    'LIST_APPEND',
    'LIST_EXTEND',
    'SET_ADD',
    'MAP_ADD',
    'COPY',
    'SWAP',
})

LOCAL_TOUCH_GENERICS: frozenset[str] = frozenset({
    'LOAD_LOCALS',
    'DELETE_FAST',
    'LOAD_FAST_AND_CLEAR',
    'LOAD_FAST',
    'LOAD_FAST_BORROW',
    'LOAD_FAST_CHECK',
    'STORE_FAST',
    'STORE_FAST_LOAD_FAST',
    'STORE_FAST_STORE_FAST',
    'LOAD_FAST_LOAD_FAST',
    'LOAD_FAST_BORROW_LOAD_FAST_BORROW',
})

VIRTUAL_OPS: tuple[type[Op], ...] = (
    VirtualTuple,
    VirtualList,
    VirtualDict,
    VirtualEmptyDict,
    VirtualBoundMethod,
    VirtualRecord,
    VirtualSeqIter,
    VirtualTupleIter,
    VirtualEnumIter,
    VirtualDictIter,
    VirtualSetIter,
    VirtualRangeIter,
)

VIRTUAL_LOOP_ITERS: tuple[type[Op], ...] = (
    VirtualSeqIter,
    VirtualRangeIter,
    VirtualTupleIter,
    VirtualEnumIter,
    VirtualDictIter,
    VirtualSetIter,
)

FRAMELESS_MAX_ARGS: int = 7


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


def replace_virtual_state(
        state: FrameState,
        targets: ta.AbstractSet[Value],
        vr: Value,
        add_pending: tuple[int, Value] | None = None,
        extra_drops: ta.Sequence[Value] = (),
        add_live: tuple[int, Value] | None = None,
) -> FrameState:
    has_t = any(v in targets for v in state.values())
    need_pend = add_pending is not None and all(i != add_pending[0] for i, _ in state.pending)
    need_live = need_pend and add_live is not None and all(i != add_live[0] for i, _ in state.live)
    need_drops = bool(extra_drops) and any(d not in state.drops for d in extra_drops)
    if not has_t and not need_pend and not need_drops:
        return state
    repl: dict[Value, Value] = {t: vr for t in targets}
    new_stack = (
        tuple(
            e
            if e.value not in targets else
            StackEntry(vr, e.owned, e.local, e.dup)
            for e in state.stack
        )
        if has_t else state.stack
    )
    new_pending = tuple((i, vr if v in targets else v) for i, v in state.pending) if has_t else state.pending
    if need_pend and add_pending is not None:
        new_pending = tuple(sorted((*new_pending, add_pending), key=lambda p: p[0]))
    new_live = (
        tuple(sorted((*state.live, add_live), key=lambda p: p[0]))
        if (need_live and add_live is not None) else state.live
    )
    kept_drops = [v for v in state.drops if v not in targets] if has_t else list(state.drops)
    if extra_drops:
        seen_d = set(kept_drops)
        for sv in extra_drops:
            if sv not in seen_d:
                kept_drops.append(sv)
                seen_d.add(sv)
    new_drops = tuple(kept_drops)
    new_callee = state.callee.replaced(repl) if (has_t and state.callee is not None) else state.callee
    return FrameState(
        state.instr,
        new_stack,
        new_pending,
        new_live,
        new_drops,
        new_callee,
    )


def is_cold_state_op(op: Op) -> bool:
    if isinstance(op, Generic):
        return False
    if isinstance(op, Release):
        return not op.observed
    if isinstance(op, CheckBreaker):
        return True
    if isinstance(op, CallRecord) and op.pure:
        return True
    return is_non_clobbering(op)


def compress_repl(repl: dict[Value, Value]) -> None:
    """Resolve transitive `a -> b -> c` chains in `repl` in place."""

    if not repl:
        return
    for k in list(repl):
        v = repl[k]
        seen: set[Value] | None = None
        while v in repl and repl[v] is not v:
            if seen is None:
                seen = {k, v}
            elif repl[v] in seen:
                break
            else:
                seen.add(repl[v])
            v = repl[v]
        repl[k] = v


def local_dead_at_offset(
        decoded: DecodedCode,
        local_idx: int,
        start_offset: int,
        *,
        by_label: dict[str, ta.Any] | None = None,
        offset_map: dict[int, tuple[str, int]] | None = None,
        cache: dict[int, bool] | None = None,
) -> bool:
    """
    Conservative bytecode CFG check: True iff along every path (normal and exception-handler) from `start_offset` to
    function exit, `local_idx` is never read/deleted/inspected before being unconditionally overwritten.
    """

    if cache is not None and (cached := cache.get(start_offset)) is not None:
        return cached
    if by_label is None:
        by_label = {b.label: b for b in decoded.blocks}
    start_entry: tuple[str, int] | None = None
    if offset_map is not None:
        start_entry = offset_map.get(start_offset)
    else:
        for b in decoded.blocks:
            for idx_i, ins in enumerate(b.instrs):
                if ins.offset == start_offset or ins.resume_offset == start_offset:
                    start_entry = (b.label, idx_i)
                    break
            if start_entry is not None:
                break
    if start_entry is None:
        if cache is not None:
            cache[start_offset] = False
        return False

    work: list[tuple[str, int]] = [start_entry]
    visited: set[tuple[str, int]] = set()

    while work:
        bl, si = work.pop()
        if (bl, si) in visited:
            continue

        visited.add((bl, si))
        blk = by_label.get(bl)
        if blk is None:
            if cache is not None:
                cache[start_offset] = False
            return False

        killed = False

        for ins in blk.instrs[si:]:
            if ins.handler is not None:
                h_lbl = f'bb{ins.handler.target}'
                if (h_lbl, 0) not in visited:
                    work.append((h_lbl, 0))

            name = ins.opinfo.name
            arg = ins.oparg

            if name in ('LOAD_LOCALS', 'YIELD_VALUE', 'SEND'):
                if cache is not None:
                    cache[start_offset] = False
                return False

            if name in ('LOAD_FAST', 'LOAD_FAST_BORROW', 'LOAD_FAST_CHECK', 'LOAD_FAST_AND_CLEAR', 'DELETE_FAST'):
                if arg == local_idx:
                    if cache is not None:
                        cache[start_offset] = False
                    return False

            elif name in ('LOAD_FAST_LOAD_FAST', 'LOAD_FAST_BORROW_LOAD_FAST_BORROW'):
                if (arg >> 4) == local_idx or (arg & 15) == local_idx:
                    if cache is not None:
                        cache[start_offset] = False
                    return False

            elif name == 'STORE_FAST_LOAD_FAST':
                if (arg >> 4) == local_idx:
                    killed = True
                    break
                if (arg & 15) == local_idx:
                    if cache is not None:
                        cache[start_offset] = False
                    return False

            elif name == 'STORE_FAST':
                if arg == local_idx:
                    killed = True
                    break

            elif name == 'STORE_FAST_STORE_FAST':
                if (arg >> 4) == local_idx or (arg & 15) == local_idx:
                    killed = True
                    break

        if not killed:
            for succ in blk.successors:
                if (succ, 0) not in visited:
                    work.append((succ, 0))

    if cache is not None:
        cache[start_offset] = True

    return True


def make_local_dead_checker(decoded: DecodedCode | None, local_idx: int) -> ta.Callable[[FrameState], bool]:
    if decoded is None:
        return lambda state: any(p_idx == local_idx for p_idx, _ in state.pending)
    by_label = {b.label: b for b in decoded.blocks}
    offset_map: dict[int, tuple[str, int]] = {}
    for b in decoded.blocks:
        for idx_i, ins in enumerate(b.instrs):
            offset_map.setdefault(ins.offset, (b.label, idx_i))
            if ins.resume_offset != ins.offset:
                offset_map.setdefault(ins.resume_offset, (b.label, idx_i))
    cache: dict[int, bool] = {}

    def _check(state: FrameState) -> bool:
        if any(p_idx == local_idx for p_idx, _ in state.pending):
            return True
        if any(e.local == local_idx for e in state.stack):
            return False
        return local_dead_at_offset(
            decoded,
            local_idx,
            state.instr.offset,
            by_label=by_label,
            offset_map=offset_map,
            cache=cache,
        )

    return _check


def is_nofin_cls(c: type | None) -> bool:
    """True iff `c` has no Python `__del__` in its MRO (safe to virtualize fresh unescaped allocations)."""

    if c is None:
        return False
    if c in NO_FINALIZER:
        return True
    return not any('__del__' in base.__dict__ for base in c.__mro__)


def is_nofin_noweakref_cls(c: type | None) -> bool:
    """True iff `c` has no `__del__` and no `__weakref__` slot (so releasing an arbitrary ref runs no Python)."""

    if c is None:
        return False
    if c in NO_FINALIZER:
        return True
    return c.__weakrefoffset__ == 0 and not any('__del__' in base.__dict__ for base in c.__mro__)


def val_guaranteed_nofin(v: Value) -> bool:
    """True iff SSA value `v` is guaranteed to have no `__del__` and no weakref callbacks."""

    if v.rep in (Rep.INT, Rep.FLOAT, Rep.BOOL):
        return True
    if isinstance(v, (Const, Null, BoxBool, BoxInt, BoxFloat, VirtualRecord, VirtualTuple)):
        return True
    if is_nofin_noweakref_cls(v.type):
        return True
    if isinstance(v, AllocInstance):
        return is_nofin_noweakref_cls(v.cls)
    if isinstance(v, Dup):
        return val_guaranteed_nofin(v.args[0])
    return False


def is_pending_safe_call(
        op: Op,
        *,
        allow_framed: bool,
        targets: ta.AbstractSet[Value] = frozenset(),
) -> str | None:
    """
    Classify a side-effecting op (`CallKnown`, `CallBound`, `Call`, `Leaf`, or next-control `Generic`) that can safely
    carry a pending virtual object in `state.pending`:
    - `'fl'`: `CallKnown`/`CallBound` eligible for the frameless fast path (cold fallback flushes + checks `frame_obj`).
    - `'framed'`: side-effecting op whose lowering flushes `state.pending` before running and checks
      `frame->frame_obj != NULL` after returning (leaving via `emit_leave_after_op` if `f_locals` was inspected).
    """

    if isinstance(op, (CallKnown, CallBound)):
        if op.observed or op.state is None or op.state.callee is not None:
            return None
        if targets and (any(a in targets for a in op.args) or any(v in targets for v in op.state.values())):
            return None
        if isinstance(op, CallKnown):
            if op.await_coro:
                return None
            total_args = op.instr.oparg + (1 if op.has_self else 0)
            is_fl = (
                (op.unboxed_sig != 0 and op.rep is Rep.INT) or
                (
                    op.exact and
                    not op.is_generator and
                    op.self_known and
                    0 <= total_args <= FRAMELESS_MAX_ARGS and
                    _rt.state_frameless_status(op.state_addr) != -1
                )
            )
        else:
            if op.ctor:
                return None
            nparams = len(op.args) - 1
            is_fl = (
                (op.unboxed_sig != 0 and op.rep is Rep.INT) or
                (
                    0 <= nparams <= FRAMELESS_MAX_ARGS and
                    _rt.state_frameless_status(op.state_addr) != -1
                )
            )
        if is_fl:
            return 'fl'
        return 'framed' if allow_framed else None

    if not allow_framed:
        return None
    if type(op) is Call or isinstance(op, Leaf):
        if op.observed or op.state is None or op.state.callee is not None:
            return None
        if targets and (any(a in targets for a in op.args) or any(v in targets for v in op.state.values())):
            return None
        return 'framed'
    if isinstance(op, Generic):
        if (
            op.instr.opinfo.control != 'next' or
            op.instr.opinfo.name in LOCAL_TOUCH_GENERICS or
            op.state is None or
            op.state.callee is not None
        ):
            return None
        if targets and (any(a in targets for a in op.args) or any(v in targets for v in op.state.values())):
            return None
        return 'framed'
    return None


def state_has_ctor_inst(state: FrameState, v: Value) -> bool:
    cf = state.callee
    while cf is not None:
        if cf.ctor_inst is v:
            return True
        cf = cf.parent
    return False


def extract_tuple_index(op: Op, target: Value, size: int = -1) -> int | None:
    if isinstance(op, (TupleItem, LoadTupleItem)) and op.args[0] is target:
        return op.index
    if (
            isinstance(op, Item) and op.kind is tuple and op.args[0] is target and
            isinstance(op.args[1], ConstInt)
    ):
        idx = op.args[1].value
        if idx >= 0:
            return idx
        if size >= 0 and -size <= idx < 0:
            return idx + size
    return None


def build_use_blocks(order: list[Block]) -> dict[Value, set[Block]]:
    use_blocks: dict[Value, set[Block]] = {}
    for b in order:
        for phi in b.phis:
            for v in phi.incoming:
                use_blocks.setdefault(v, set()).add(b)
        for op in b.ops:
            for v in op.operands():
                use_blocks.setdefault(v, set()).add(b)
        if b.term is not None:
            for v in b.term.operands():
                use_blocks.setdefault(v, set()).add(b)
    return use_blocks


def is_single_kill(op: Op, v: Value) -> bool:
    if isinstance(op, Close):
        return op.args[0] is v
    if isinstance(op, Release) and not op.observed and len(op.args) == 1 and op.args[0] is v:
        if op.state is None or not any(sv is v for sv in op.state.values()):
            return True
    return False


def op_instrs(op: Op) -> tuple[ta.Any, ...]:
    out: list[ta.Any] = []
    if hasattr(op, 'instr') and op.instr is not None:
        out.append(op.instr)
    st = op.state
    if st is not None:
        out.append(st.instr)
        cf = st.callee
        while cf is not None:
            out.append(cf.instr)
            cf = cf.parent
    return tuple(out)


def has_deeper_handler(depth: int, instrs: ta.Iterable[ta.Any]) -> bool:
    for ins in instrs:
        h = getattr(ins, 'handler', None)
        if h is not None and h.level > depth:
            return True
    return False


def same_phi_obj(v: Value, target: Phi, seen: set[Value]) -> bool:
    if v is target:
        return True
    if isinstance(v, Phi) and v not in seen:
        seen.add(v)
        return all(same_phi_obj(inc, target, seen) for inc in v.incoming)
    return False


def replace_virtual_tuple_state(state: FrameState, bt: Value, vt: Value, stolen: list[Value]) -> FrameState:
    repl = {bt: vt}
    new_stack = tuple(
        e if e.value is not bt else StackEntry(vt, e.owned, e.local, e.dup)
        for e in state.stack
    )
    new_pending = tuple((i, vt if v is bt else v) for i, v in state.pending)
    new_drops = tuple(v for v in state.drops if v is not bt) + tuple(
        s
        for s in stolen
        if s not in state.drops
    )
    new_callee = state.callee.replaced(repl) if state.callee is not None else None
    return FrameState(state.instr, new_stack, new_pending, state.live, new_drops, new_callee)


def compute_rpo(graph: Graph) -> list[Block]:
    """Return reachable blocks in reverse post-order (entry block first)."""

    visited: set[Block] = set()
    post: list[Block] = []

    def _dfs(start: Block) -> None:
        stack: list[tuple[Block, int, list[Block]]] = [(start, 0, list(start.successors()))]
        visited.add(start)
        while stack:
            blk, idx, succs = stack[-1]
            if idx < len(succs):
                stack[-1] = (blk, idx + 1, succs)
                nxt = succs[idx]
                if nxt not in visited:
                    visited.add(nxt)
                    stack.append((nxt, 0, list(nxt.successors())))
            else:
                stack.pop()
                post.append(blk)

    _dfs(graph.entry)
    post.reverse()
    return post


def find_natural_loops(order: list[Block], idom: dict[Block, Block | None]) -> dict[Block, set[Block]]:
    """Return `{loop_header: set_of_blocks_in_loop}` for all natural loops in `order`."""

    idx_map = {b: i for i, b in enumerate(order)}

    def _doms(a: Block, b: Block) -> bool:
        at: Block | None = b
        while at is not None:
            if at is a:
                return True
            at = idom.get(at)
        return False

    loops: dict[Block, set[Block]] = {}
    for b in order:
        for s in b.successors():
            if s in idx_map and _doms(s, b):
                body = loops.setdefault(s, {s})
                work = [b]
                while work:
                    cur = work.pop()
                    if cur in body:
                        continue
                    body.add(cur)
                    work.extend(p for p in cur.preds if p in idx_map)
    return loops


def local_stores_nofin(order: ta.Iterable[Block], local_idx: int) -> bool:
    """True iff every `StoreLocal`/`SwapLocal`/`MaterializeLocal` to `local_idx` stores a guaranteed no-fin value."""

    for b in order:
        for op in b.ops:
            if isinstance(op, (StoreLocal, SwapLocal)) and op.index == local_idx:
                if not val_guaranteed_nofin(op.args[0]):
                    return False
            elif isinstance(op, MaterializeLocal) and op.index == local_idx:
                if not op.args or not val_guaranteed_nofin(op.args[0]):
                    return False
            elif isinstance(op, Generic) and op.instr.opinfo.name in LOCAL_TOUCH_GENERICS:
                return False
    return True


def is_term_cold_only(term: ta.Any) -> bool:
    return term is None or isinstance(term, (Jump, Branch, Return, Leave))


def term_state_of(term: ta.Any) -> FrameState | None:
    if isinstance(term, (Leave, Raise, ForIter, Yield, Send)):
        return term.state
    return None
