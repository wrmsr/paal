"""
Escape analysis and scalar replacement pass (skipped for `graph.observed`):

1. Non-escaping `BuildTuple` -> `VirtualTuple` (intra-block non-clobbering spans):
   - Folds `GuardType(tuple)`, `GuardTupleLen(k)`, `Length`, `Truth`, `IsNone`, and constant-index element reads
     (`TupleItem`, `LoadTupleItem`, `Item`).
   - Moves uniquely extracted owned elements directly (zero `Dup`, zero `Close`) when no leaving use follows;
     otherwise emits `Dup(a_i)` (cleaned up by the subsequent `OptimizeRefcounts` pass) and appends originally-stolen
     elements to `FrameState.drops` on cold leaving ops in the span.
   - Completely eliminates tuple allocation/deallocation for inlined multi-value returns (`x, y = f()`).

2. Non-escaping top-level `GetIter(tuple|list)` -> `VirtualSeqIter`:
   - Replaces `GetIter(seq)` + `ForIter` over exact `tuple` or `list` with a zero-allocation `VirtualSeqIter` whose
     index lives in a QBE-promotable register alloca (zero `PyTupleIterObject`/`PyListIterObject` alloc/GC-free, zero
     per-step frame sync or type/uniqueness checks).
   - Steals `seq` directly from an immediately-following `Close(seq)`/`Release(seq)` (or `Dup(seq)` if borrowed) and
     rewrites loop-exit `Release(it)`/`Close(it)` to release `seq`.
   - Rejects any iterator that escapes to Phis/returns/calls/callees/Yield/Send or stays live beneath an exception
     handler with `handler.level > iter_depth`.
"""
import array
import sys
import typing as ta

from ... import _rt
from ...bytecode.decoding import DecodedCode
from ...cpy.layout import array_layout
from ...utils import check
from ..ir.graphs import Block
from ..ir.graphs import Branch
from ..ir.graphs import ForIter
from ..ir.graphs import Graph
from ..ir.graphs import Jump
from ..ir.graphs import Leave
from ..ir.graphs import Raise
from ..ir.graphs import Return
from ..ir.graphs import Send
from ..ir.graphs import Yield
from ..ir.graphs import dominates
from ..ir.graphs import dominators
from ..ir.ops import AllocInstance
from ..ir.ops import BackEdge
from ..ir.ops import BoolNot
from ..ir.ops import BoolOf
from ..ir.ops import BoolToInt
from ..ir.ops import BoxBool
from ..ir.ops import BoxFloat
from ..ir.ops import BoxInt
from ..ir.ops import BuildList
from ..ir.ops import BuildTuple
from ..ir.ops import BytesSlice
from ..ir.ops import Call
from ..ir.ops import CallBound
from ..ir.ops import CallC
from ..ir.ops import CallKnown
from ..ir.ops import CallMapCtor
from ..ir.ops import CallRecord
from ..ir.ops import CheckBreaker
from ..ir.ops import Close
from ..ir.ops import Const
from ..ir.ops import ConstBool
from ..ir.ops import ConstFloat
from ..ir.ops import ConstInt
from ..ir.ops import Contains
from ..ir.ops import CopyFreeVars
from ..ir.ops import DeleteField
from ..ir.ops import DictGet
from ..ir.ops import DictItem
from ..ir.ops import DictIterVal
from ..ir.ops import DictLookupTuple2
from ..ir.ops import Dup
from ..ir.ops import EnumIdx
from ..ir.ops import FloatBinary
from ..ir.ops import FloatCompare
from ..ir.ops import Generic
from ..ir.ops import GetIter
from ..ir.ops import GuardCell
from ..ir.ops import GuardCFunction
from ..ir.ops import GuardClassVersion
from ..ir.ops import GuardFieldIs
from ..ir.ops import GuardFunction
from ..ir.ops import GuardGlobal
from ..ir.ops import GuardIs
from ..ir.ops import GuardListOrTuple
from ..ir.ops import GuardNoDict
from ..ir.ops import GuardNoFrameObject
from ..ir.ops import GuardNonNull
from ..ir.ops import GuardTupleLen
from ..ir.ops import GuardType
from ..ir.ops import GuardUnshadowed
from ..ir.ops import IntBinary
from ..ir.ops import IntCompare
from ..ir.ops import IntUnary
from ..ir.ops import IsInstance
from ..ir.ops import IsInstanceKnown
from ..ir.ops import IsNone
from ..ir.ops import IsSame
from ..ir.ops import Item
from ..ir.ops import Leaf
from ..ir.ops import Length
from ..ir.ops import ListAppend
from ..ir.ops import ListExtend
from ..ir.ops import ListReversePrefix
from ..ir.ops import ListSlice
from ..ir.ops import ListSliceStep
from ..ir.ops import ListToTuple
from ..ir.ops import LoadField
from ..ir.ops import LoadLocal
from ..ir.ops import LoadMember
from ..ir.ops import LoadStack
from ..ir.ops import LoadTupleItem
from ..ir.ops import MaterializeLocal
from ..ir.ops import Null
from ..ir.ops import Op
from ..ir.ops import RangeIdx
from ..ir.ops import Release
from ..ir.ops import Resumed
from ..ir.ops import SetAndLen
from ..ir.ops import SetBinop
from ..ir.ops import SetIorSub
from ..ir.ops import StoreField
from ..ir.ops import StoreListInt
from ..ir.ops import StoreListSlice
from ..ir.ops import StoreLocal
from ..ir.ops import StoreMember
from ..ir.ops import SwapLocal
from ..ir.ops import Truth
from ..ir.ops import Tuple2Eq
from ..ir.ops import TupleCompare
from ..ir.ops import TupleConcat
from ..ir.ops import TupleEqual
from ..ir.ops import TupleItem
from ..ir.ops import TupleSlice
from ..ir.ops import TupleSplice
from ..ir.ops import TypeOf
from ..ir.ops import UnboxFloat
from ..ir.ops import UnboxInt
from ..ir.ops import UnboxIntIndex
from ..ir.ops import UnboxNumber
from ..ir.ops import VirtualBoundMethod
from ..ir.ops import VirtualDictIter
from ..ir.ops import VirtualEmptyDict
from ..ir.ops import VirtualEnumIter
from ..ir.ops import VirtualRangeIter
from ..ir.ops import VirtualRecord
from ..ir.ops import VirtualSeqIter
from ..ir.ops import VirtualSetIter
from ..ir.ops import VirtualTuple
from ..ir.ops import VirtualTupleIter
from ..ir.reps import Rep
from ..ir.states import CalleeFrame
from ..ir.states import FrameState
from ..ir.states import StackEntry
from ..ir.values import Phi
from ..ir.values import Value
from ..lifting.tracking import NO_FINALIZER
from .base import Pass
from .guards import is_non_clobbering
from .refcounts import OptimizeRefcounts
from .refcounts import classify_src
from .refcounts import op_kills_src


##


_is_immortal: ta.Callable[[ta.Any], bool] = getattr(sys, '_is_immortal', lambda obj: False)
_LIST_REV_ITER_TYPE: type = type(reversed([]))
_COMPACT_INT_LIMIT = 1 << 59
_ARR = array_layout()

_MEMBER_INT_BOUNDS: ta.Mapping[str, tuple[int, int]] = {
    'i8': (-128, 127),
    'u8': (0, 255),
    'i16': (-32768, 32767),
    'u16': (0, 65535),
    'i32': (-(1 << 31), (1 << 31) - 1),
    'u32': (0, (1 << 32) - 1),
    'u64': (0, _COMPACT_INT_LIMIT - 1),
}

_DEEP_STACK_GENERICS = frozenset({
    'LIST_APPEND',
    'LIST_EXTEND',
    'SET_ADD',
    'MAP_ADD',
    'COPY',
    'SWAP',
})
_LOCAL_TOUCH_GENERICS = frozenset({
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
_VIRTUAL_OPS: tuple[type[Op], ...] = (
    VirtualTuple,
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


def _replace_callee_unboxed(cf: CalleeFrame, repl: ta.Mapping[Value, Value]) -> CalleeFrame:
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
        _replace_callee_unboxed(cf.parent, repl) if cf.parent is not None else None,
        cf.next_offset,
        cf.push_null,
        cf.ctor_inst,
        cf.discard_result,
    )


def _replace_state_unboxed(state: FrameState, repl: ta.Mapping[Value, Value]) -> FrameState:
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
        _replace_callee_unboxed(state.callee, repl) if state.callee is not None else None,
    )


def _replace_virtual_record_state(
        state: FrameState,
        targets: ta.AbstractSet[Value],
        vr: Value,
        add_pending: tuple[int, Value] | None = None,
        stolen_drops: ta.Sequence[Value] = (),
        add_live: tuple[int, Value] | None = None,
) -> FrameState:
    has_t = any(v in targets for v in state.values())
    need_pend = add_pending is not None and all(i != add_pending[0] for i, _ in state.pending)
    need_live = need_pend and add_live is not None and all(i != add_live[0] for i, _ in state.live)
    if not has_t and not need_pend:
        return state
    repl: dict[Value, Value] = {t: vr for t in targets}
    new_stack = (
        tuple(
            e if e.value not in targets else StackEntry(vr, e.owned, e.local, e.dup)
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
    if has_t and any(v in targets for v in state.drops):
        kept_drops = [v for v in state.drops if v not in targets]
        if stolen_drops:
            seen_d = set(kept_drops)
            for sv in stolen_drops:
                if sv not in seen_d:
                    kept_drops.append(sv)
                    seen_d.add(sv)
        new_drops = tuple(kept_drops)
    else:
        new_drops = state.drops
    new_callee = (
        state.callee.replaced(repl) if (has_t and state.callee is not None) else state.callee
    )
    return FrameState(
        state.instr,
        new_stack,
        new_pending,
        new_live,
        new_drops,
        new_callee,
    )


def _is_cold_state_op(op: Op) -> bool:
    if isinstance(op, Generic):
        return False
    if isinstance(op, Release):
        return not op.observed
    if isinstance(op, CheckBreaker):
        return True
    if isinstance(op, CallRecord) and op.pure:
        return True
    return is_non_clobbering(op)


def _compress_repl(repl: dict[Value, Value]) -> None:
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


def _local_dead_at_offset(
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


def _make_local_dead_checker(decoded: DecodedCode | None, local_idx: int) -> ta.Callable[[FrameState], bool]:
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
        return _local_dead_at_offset(
            decoded, local_idx, state.instr.offset, by_label=by_label, offset_map=offset_map, cache=cache,
        )

    return _check


def _local_dead_at_state(decoded: DecodedCode | None, local_idx: int, state: FrameState) -> bool:
    if any(p_idx == local_idx for p_idx, _ in state.pending):
        return True
    if decoded is None:
        return False
    if any(e.local == local_idx for e in state.stack):
        return False
    return _local_dead_at_offset(decoded, local_idx, state.instr.offset)


_VIRTUAL_LOOP_ITERS: tuple[type[Op], ...] = (
    VirtualSeqIter,
    VirtualRangeIter,
    VirtualTupleIter,
    VirtualEnumIter,
    VirtualDictIter,
    VirtualSetIter,
)


def _is_nofin_noweakref_cls(c: type | None) -> bool:
    if c is None:
        return False
    if c in NO_FINALIZER:
        return True
    return c.__weakrefoffset__ == 0 and not any('__del__' in base.__dict__ for base in c.__mro__)


def _store_val_guaranteed_nofin(ob: Block, oj: int, v: Value, *, allow_guarded: bool = True) -> bool:
    """True iff `v` stored at `(ob, oj)` is guaranteed to have no `__del__` and no weakref support past `ob`."""

    if isinstance(v, (Const, Null, BoxBool, BoxInt, BoxFloat, VirtualRecord)):
        return True
    if _is_nofin_noweakref_cls(v.type):
        return True
    if isinstance(v, AllocInstance):
        return _is_nofin_noweakref_cls(v.cls)
    if isinstance(v, Dup):
        return _store_val_guaranteed_nofin(ob, oj, v.args[0], allow_guarded=allow_guarded)
    if allow_guarded:
        st_op = ob.ops[oj]
        for nxt in ob.ops[oj + 1:]:
            if isinstance(nxt, GuardType) and (
                    nxt.args[0] is v or (isinstance(nxt.args[0], Dup) and nxt.args[0].args[0] is v)
            ):
                if _is_nofin_noweakref_cls(nxt.cls):
                    return True
            if isinstance(nxt, Release) and not nxt.observed and nxt.args[0] is st_op:
                continue
            if not is_non_clobbering(nxt):
                break
    return False


_FRAMELESS_MAX_ARGS: int = 7


def _is_pending_safe_call(
        op: Op,
        blk: Block,
        hot_dom: ta.AbstractSet[Block],
        targets: ta.AbstractSet[Value],
) -> str | None:
    """
    Classify a side-effecting op (`CallKnown`, `CallBound`, `Call`, `Leaf`, or next-control `Generic`) that can safely
    carry a pending `VirtualRecord` local:
    - `'fl'`: `CallKnown`/`CallBound` eligible for the zero-alloc frameless fast path (cold fallback flushes + checks
      `frame_obj`). Allowed even in `hot_dom` blocks.
    - `'framed'`: conditional (`blk not in hot_dom`) side-effecting op whose lowering flushes `state.pending` before
      running and checks `frame->frame_obj != NULL` after returning (leaving via `emit_leave_after_op` if `f_locals`
      was inspected).
    """

    if isinstance(op, (CallKnown, CallBound)):
        if op.observed or op.state is None or op.state.callee is not None:
            return None
        if any(a in targets for a in op.args) or any(v in targets for v in op.state.values()):
            return None
        if isinstance(op, CallKnown):
            if op.await_coro:
                return None
            total_args = op.instr.oparg + (1 if op.has_self else 0)
            is_fl = (
                (op.unboxed_sig != 0 and op.rep is Rep.INT) or (
                    op.exact and not op.is_generator and op.self_known and
                    0 <= total_args <= _FRAMELESS_MAX_ARGS and
                    _rt.state_frameless_status(op.state_addr) != -1
                )
            )
        else:
            if op.ctor:
                return None
            nparams = len(op.args) - 1
            is_fl = (
                (op.unboxed_sig != 0 and op.rep is Rep.INT) or (
                    0 <= nparams <= _FRAMELESS_MAX_ARGS and
                    _rt.state_frameless_status(op.state_addr) != -1
                )
            )
        if is_fl:
            return 'fl'
        return 'framed' if blk not in hot_dom else None

    if blk in hot_dom:
        return None
    if type(op) is Call or isinstance(op, Leaf):
        if op.observed or op.state is None or op.state.callee is not None:
            return None
        if any(a in targets for a in op.args) or any(v in targets for v in op.state.values()):
            return None
        return 'framed'
    if isinstance(op, Generic):
        if (
                op.instr.opinfo.control != 'next' or
                op.instr.opinfo.name in _LOCAL_TOUCH_GENERICS or
                op.state is None or op.state.callee is not None
        ):
            return None
        if any(a in targets for a in op.args) or any(v in targets for v in op.state.values()):
            return None
        return 'framed'
    return None


def _materialize_val_nofin(op: MaterializeLocal) -> bool:
    if not op.args:
        return False
    mv = op.args[0]
    if mv.rep in (Rep.INT, Rep.FLOAT):
        return True
    return isinstance(mv, VirtualRecord) and _is_nofin_noweakref_cls(mv.type)


def _local_stores_nofin(order: ta.Iterable[Block], local_idx: int) -> bool:
    """True iff every `StoreLocal`/`SwapLocal`/`MaterializeLocal` to `local_idx` stores a guaranteed no-fin value."""

    for b in order:
        for j, op in enumerate(b.ops):
            if isinstance(op, (StoreLocal, SwapLocal)) and op.index == local_idx:
                if not _store_val_guaranteed_nofin(b, j, op.args[0]):
                    return False
            elif isinstance(op, MaterializeLocal) and op.index == local_idx:
                if not _materialize_val_nofin(op):
                    return False
            elif isinstance(op, Generic) and op.instr.opinfo.name in _LOCAL_TOUCH_GENERICS:
                return False
    return True


def _blocks_reaching(target: Block, extra: ta.Iterable[Block] = ()) -> list[Block]:
    """All blocks that can reach `target` (or any block in `extra`), inclusive, via reverse BFS on `preds`."""

    seen: set[Block] = {target, *extra}
    work: list[Block] = list(seen)
    while work:
        cur = work.pop()
        for p in cur.preds:
            if p not in seen:
                seen.add(p)
                work.append(p)
    return list(seen)


def _dominated_multi_store_ok(
        graph: Graph,
        order: list[Block],
        b_st: Block,
        st_op: Op,
        local_idx: int,
        skip_blks: set[Block],
) -> tuple[set[Block], list[BackEdge]] | None:
    """
    Validate a dominated single-branch/sub-region `SwapLocal(local_idx)` when `local_idx` is reused by other
    `SwapLocal`/`StoreLocal` ops outside `b_st`'s dominated region (e.g. `if a: tm = tmps[a]; ...; if b: tm = tmps[b]`).
    Returns `(dom_post, exit_back_edges)` if 100% sound, else `None`.
    """

    if graph.observed or graph.decoded is None:
        return None
    idom = dominators(order)
    dom_post: set[Block] = set()
    dw = list(b_st.term.successors()) if b_st.term is not None else []
    while dw:
        nb = dw.pop()
        if nb in skip_blks or not dominates(idom, b_st, nb):
            continue
        if nb is b_st:
            return None
        if nb in dom_post:
            continue
        dom_post.add(nb)
        if nb.term is not None:
            dw.extend(nb.term.successors())

    dom_region = {b_st} | dom_post
    boundary: set[Block] = {
        s for db in dom_region if db.term is not None for s in db.term.successors()
        if s not in dom_region and s not in skip_blks
    }
    if not boundary:
        return None

    # Inside `dom_region`: no other write/materialize/generic local touch on `local_idx`.
    for db in dom_region:
        for op in db.ops:
            if op is st_op:
                continue
            if isinstance(op, (StoreLocal, SwapLocal, MaterializeLocal)) and op.index == local_idx:
                return None
            if isinstance(op, Generic) and op.instr.opinfo.name in _LOCAL_TOUCH_GENERICS:
                return None

    # Outside `dom_region`: every other store to `local_idx` must store a guaranteed no-fin/no-weakref value,
    # and no `MaterializeLocal(local_idx)` / `_LOCAL_TOUCH_GENERICS` may exist anywhere.
    for b in order:
        if b in dom_region or b in skip_blks:
            continue
        for j, op in enumerate(b.ops):
            if isinstance(op, (StoreLocal, SwapLocal)) and op.index == local_idx:
                if not _store_val_guaranteed_nofin(b, j, op.args[0]):
                    return None
            elif isinstance(op, MaterializeLocal) and op.index == local_idx:
                if not _materialize_val_nofin(op):
                    return None
            elif isinstance(op, Generic) and op.instr.opinfo.name in _LOCAL_TOUCH_GENERICS:
                return None

    # Forward DFS from `boundary`: before `local_idx` is unconditionally overwritten, it must never be read,
    # no arbitrary Python may run, and every leaving op / `Leave` / `BackEdge` / `ForIter` must have `local_idx` dead.
    nofin_cache: dict[int, bool] = {}

    def _swap_rel_nofin(rel: Release) -> bool:
        if rel.observed or not isinstance(rel.args[0], SwapLocal):
            return False
        lidx = rel.args[0].index
        if lidx < graph.argcount:
            return False
        res = nofin_cache.get(lidx)
        if res is None:
            res = nofin_cache[lidx] = _local_stores_nofin(order, lidx)
        return res

    work = list(boundary)
    visited: set[Block] = set()
    exit_bes: list[BackEdge] = []
    is_dead = _make_local_dead_checker(graph.decoded, local_idx)
    while work:
        eb = work.pop()
        if eb in visited or eb in skip_blks:
            continue
        visited.add(eb)
        is_cold_resumed = (
            len(eb.preds) == 1 and
            isinstance(eb.preds[0].term, Branch) and
            isinstance(eb.preds[0].term.cond, ConstBool) and
            eb.preds[0].term.cond.value is True and
            eb.preds[0].term.orelse is eb and
            bool(eb.ops) and isinstance(eb.ops[0], Resumed)
        )
        killed = False
        for op in eb.ops:
            if op is st_op:
                killed = True
                break
            if isinstance(op, (LoadLocal, MaterializeLocal)) and op.index == local_idx:
                return None
            if isinstance(op, Generic) and op.instr.opinfo.name in _LOCAL_TOUCH_GENERICS:
                return None
            if isinstance(op, (StoreLocal, SwapLocal)) and op.index == local_idx:
                killed = True
                break
            if isinstance(op, BackEdge):
                if op.state is None or not is_dead(op.state):
                    return None
                exit_bes.append(op)
                continue
            if isinstance(op, Release) and _swap_rel_nofin(op):
                if op.state is not None and not is_dead(op.state):
                    return None
                continue
            if is_cold_resumed and (
                    isinstance(
                        op,
                        (Resumed, CheckBreaker, GuardNoFrameObject, Close, GuardType, UnboxInt, UnboxFloat, BoolOf),
                    ) or
                    (isinstance(op, Release) and not op.observed)
            ):
                if op.state is not None and not is_dead(op.state):
                    return None
                continue
            if not is_non_clobbering(op):
                return None
            if op.LEAVES and op.state is not None:
                if not is_dead(op.state):
                    return None

        if not killed:
            term = eb.term
            if isinstance(term, (Jump, Branch, Return)):
                pass
            elif isinstance(term, Leave):
                if term.state is None or not is_dead(term.state):
                    return None
            elif (
                    isinstance(term, ForIter) and term.state.callee is None and
                    len(term.state.stack) >= 2 and
                    isinstance(term.state.stack[-2].value, _VIRTUAL_LOOP_ITERS) and
                    is_dead(term.state)
            ):
                pass
            else:
                return None
            if term is not None:
                for s in term.successors():
                    if s not in visited and s not in skip_blks:
                        work.append(s)

    return dom_post, exit_bes


def _classify_src_in_graph(
        order: list[Block],
        b: Block,
        i_def: int,
        src: Value,
        skip_blks: set[Block] | None = None,
        skip_swap: Op | None = None,
        safe_calls: ta.AbstractSet[Op] | None = None,
) -> str | tuple[str, int]:
    """
    Like `classify_src(b, i_def, src)`, plus cross-block tracking when `src` is defined in a strictly dominating
    block `b_src` and moved into `local[idx]` (e.g. `ins = b.ins` before an inner loop) with no intervening
    mutation of `local[idx]` or unguarded Python execution between `b_src` and `b`.
    """

    kind = classify_src(b, i_def, src)
    if kind != 'any_local' or not isinstance(src, Op):
        return kind

    b_src: Block | None = None
    j_src = -1
    for blk in order:
        for j, op in enumerate(blk.ops):
            if op is src:
                b_src = blk
                j_src = j
                break
        if b_src is not None:
            break

    if b_src is None or b_src is b:
        return kind

    idom = dominators(order)
    if not dominates(idom, b_src, b):
        return kind

    # Scan `b_src` after `src` to find a local slot `idx` storing `src` (tolerating quiet releases).
    loc_kind: str | tuple[str, int] = 'ssa'
    st_pos = -1
    for k in range(j_src + 1, len(b_src.ops)):
        mid = b_src.ops[k]
        if isinstance(mid, Release) and mid.quiet and not mid.observed:
            if any(a is src for a in mid.args):
                return 'any_local'
            continue
        if isinstance(mid, (StoreLocal, SwapLocal)) and mid.args[0] is src:
            loc_kind = ('local', mid.index)
            st_pos = k
            break
        if not is_non_clobbering(mid) or op_kills_src(mid, src, loc_kind):
            return 'any_local'

    if not isinstance(loc_kind, tuple) or st_pos < 0:
        return 'any_local'
    loc_idx = loc_kind[1]

    def _step_ops(ops: ta.Sequence[Op], unverified: bool) -> tuple[bool, bool]:
        for op in ops:
            if isinstance(op, GuardNoFrameObject):
                unverified = False
                continue
            if isinstance(op, (StoreLocal, SwapLocal, MaterializeLocal)) and op.index == loc_idx:
                return False, True
            if isinstance(op, CopyFreeVars) and op.base <= loc_idx < op.base + op.count:
                return False, True
            if isinstance(op, Generic) and op.instr.opinfo.name in (
                    'DELETE_FAST',
                    'LOAD_FAST_AND_CLEAR',
                    'STORE_FAST',
                    'STORE_FAST_LOAD_FAST',
                    'STORE_FAST_STORE_FAST',
            ):
                return False, True
            if isinstance(op, BackEdge):
                continue
            if isinstance(op, Release):
                if not op.observed and (
                        op.quiet or
                        (skip_swap is not None and len(op.args) == 1 and op.args[0] is skip_swap) or
                        (op.state is not None and op.state.callee is None)
                ):
                    continue
                unverified = True
                continue
            if safe_calls is not None and op in safe_calls:
                continue
            if not is_non_clobbering(op):
                unverified = True
        return True, unverified

    def _step_term(term: ta.Any, unverified: bool) -> tuple[bool, bool]:
        if isinstance(term, (Jump, Branch, Return, Leave, Raise)):
            return True, unverified
        if isinstance(term, ForIter):
            if (
                    term.state.callee is None and
                    len(term.state.stack) >= 2 and
                    isinstance(term.state.stack[-2].value, _VIRTUAL_LOOP_ITERS)
            ):
                return True, unverified
            return True, True
        if isinstance(term, Send):
            return True, True
        return False, True

    ok_src, b_src_unv = _step_ops(b_src.ops[st_pos + 1:], False)
    if not ok_src:
        return 'any_local'
    ok_st, b_src_unv = _step_term(b_src.term, b_src_unv)
    if not ok_st:
        return 'any_local'

    # Collect all blocks on paths from `b_src` to `b` (reverse walk from `b.preds`, stopping at `b_src`).
    sblks = skip_blks if skip_blks is not None else set()
    between: set[Block] = set()
    bw = [p for p in b.preds if p is not b_src and p not in sblks]
    while bw:
        cur = bw.pop()
        if cur in between or cur is b_src or cur in sblks:
            continue
        between.add(cur)
        for p in cur.preds:
            if p is not b_src and p not in sblks and p not in between:
                bw.append(p)

    # Monotone forward dataflow over `between`: any clobbering op/terminator sets `unverified=True`, and any
    # `GuardNoFrameObject` proves `frame->frame_obj == NULL` since function entry (clearing `unverified=False`).
    between_rpo = [mb for mb in order if mb in between and not isinstance(mb.term, (Leave, Raise))]
    out_unv: dict[Block, bool] = {b_src: b_src_unv}
    for mb in between_rpo:
        out_unv[mb] = False

    fp_changed = True
    first_pass = True
    while fp_changed:
        fp_changed = False
        for mb in between_rpo:
            in_u = any(out_unv[p] for p in mb.preds if p in out_unv)
            ok_m, u_m = _step_ops(mb.ops, in_u)
            if not ok_m:
                return 'any_local'
            ok_t, u_m = _step_term(mb.term, u_m)
            if not ok_t:
                return 'any_local'
            if u_m != out_unv[mb]:
                out_unv[mb] = u_m
                fp_changed = True
        if first_pass:
            first_pass = False

    in_b = any(out_unv[p] for p in b.preds if p in out_unv)
    ok_b, end_u = _step_ops(b.ops[:i_def], in_b)
    if not ok_b or end_u:
        return 'any_local'

    return loc_kind


def _is_unwritten_arg_dup_release(
        graph: Graph,
        order: list[Block],
        rel: Release,
        skip_blks: set[Block],
        skip_swap: Op | None,
) -> bool:
    """
    True if `rel` releases a `Dup(LoadLocal idx)` of an unwritten/undeleted function parameter `idx < graph.argcount`
    and no unguarded Python call/release in `order` (outside `skip_blks`, `Leave`/`Raise` blocks, and `skip_swap`'s
    release) can materialize a frame object to mutate `f_locals[idx]`. Such a release is guaranteed `ob_refcnt >= 2`
    (cannot run `__del__`/weakrefs or observe any local).
    """

    if rel.observed or not isinstance(rel.args[0], Dup):
        return False
    dsrc = rel.args[0].args[0]
    if not isinstance(dsrc, LoadLocal) or dsrc.index >= graph.argcount:
        return False
    arg_idx = dsrc.index
    for b in order:
        if b in skip_blks or isinstance(b.term, (Leave, Raise)):
            continue
        unverified = False
        for op in b.ops:
            if isinstance(op, GuardNoFrameObject):
                unverified = False
                continue
            if isinstance(op, (StoreLocal, SwapLocal, MaterializeLocal)) and op.index == arg_idx:
                return False
            if isinstance(op, CopyFreeVars) and op.base <= arg_idx < op.base + op.count:
                return False
            if isinstance(op, Generic) and op.instr.opinfo.name == 'DELETE_FAST' and op.instr.oparg == arg_idx:
                return False
            if isinstance(op, BackEdge):
                continue
            if isinstance(op, Release):
                if op is rel or (op.quiet and not op.observed):
                    continue
                if skip_swap is not None and not op.observed and len(op.args) == 1 and op.args[0] is skip_swap:
                    continue
                unverified = True
                continue
            if not is_non_clobbering(op):
                unverified = True
        if unverified:
            return False
        term = b.term
        if isinstance(term, (Jump, Branch, Return)):
            continue
        if (
                isinstance(term, ForIter) and term.state.callee is None and
                len(term.state.stack) >= 2 and
                isinstance(term.state.stack[-2].value, _VIRTUAL_LOOP_ITERS)
        ):
            continue
        return False
    return True


def _loop_exits_ok(
        graph: Graph,
        order: list[Block],
        exits: set[Block],
        pre_st_blk: Block,
        local_idx: int,
        skip_blks: set[Block] | None = None,
        skip_swap: Op | None = None,
) -> list[BackEdge] | None:
    """
    Validate blocks outside a loop body reachable from it so eliminating `SwapLocal(local_idx, ...)` in the loop is
    unobservable. Blocks strictly dominated by `pre_st_blk` belong to `post_blocks` and materialize `vr` into
    `local_idx` on leave; all other exit blocks must never read `local_idx`, must not run arbitrary Python, and any
    leaving op/`Leave`/virtual-iter `ForIter` must have `local_idx` provably dead in `graph.decoded`.
    Returns outer `BackEdge`s in `exits` to mark `deopt_on_pending`, or `None` if unsafe.
    """

    idom = dominators(order)
    sblks = skip_blks if skip_blks is not None else set()
    is_dead = _make_local_dead_checker(graph.decoded, local_idx)
    exit_back_edges: list[BackEdge] = []
    for eb in exits:
        if dominates(idom, pre_st_blk, eb):
            continue
        for o in eb.ops:
            if isinstance(o, (LoadLocal, MaterializeLocal)) and o.index == local_idx:
                return None
            if isinstance(o, Generic) and o.instr.opinfo.name in _LOCAL_TOUCH_GENERICS:
                return None
            if isinstance(o, BackEdge):
                if o.state is None or not is_dead(o.state):
                    return None
                exit_back_edges.append(o)
                continue
            if isinstance(o, Release) and not o.observed and (
                    o.quiet or _is_unwritten_arg_dup_release(graph, order, o, sblks, skip_swap)
            ):
                continue
            if not is_non_clobbering(o):
                return None
            if o.LEAVES:
                if o.state is None or not is_dead(o.state):
                    return None

        term = eb.term
        if isinstance(term, (Jump, Branch, Return)):
            continue
        if isinstance(term, Leave):
            if term.state is None or not is_dead(term.state):
                return None
            continue
        if (
                isinstance(term, ForIter) and term.state.callee is None and
                len(term.state.stack) >= 2 and
                isinstance(term.state.stack[-2].value, _VIRTUAL_LOOP_ITERS) and
                is_dead(term.state)
        ):
            continue
        return None
    return exit_back_edges


def _local_relevant_blocks(
        order: list[Block],
        b_st: Block,
        post_blocks: set[Block],
        skip_blks: set[Block],
        *,
        is_loop: bool,
) -> set[Block] | None:
    """
    Blocks that can reach `b_st` or are reachable from `b_st` (excluding `skip_blks`), provided `b_st` dominates every
    non-skipped block in `post_blocks`. Returns `None` if `post_blocks` is not dominated by `b_st`.
    For loop-local records (`is_loop=True`), conservatively returns all non-skipped blocks in `order`.
    """

    idom = dominators(order)
    for pb in post_blocks:
        if pb not in skip_blks and not dominates(idom, b_st, pb):
            return None
    if is_loop:
        return {b for b in order if b not in skip_blks}
    pre_blocks: set[Block] = set()
    pw = [p for p in b_st.preds if p not in skip_blks]
    while pw:
        pr = pw.pop()
        if pr in pre_blocks or pr is b_st:
            continue
        pre_blocks.add(pr)
        pw.extend(p for p in pr.preds if p not in skip_blks)
    return (pre_blocks | {b_st} | post_blocks) - skip_blks


_THREAD_PREAMBLE_OPS = (
    Const,
    ConstInt,
    ConstFloat,
    ConstBool,
    Null,
    LoadLocal,
    SwapLocal,
    StoreLocal,
    Close,
    Release,
    GuardType,
    GuardFunction,
    GuardCell,
    GuardGlobal,
    GuardClassVersion,
    GuardNoDict,
    GuardNoFrameObject,
    GuardIs,
    GuardNonNull,
)


def _clone_thread_op(graph: Graph, op: Op, repl: dict[Value, Value]) -> Op:
    args = [repl.get(a, a) for a in op.args]
    st = op.state.replaced(repl, graph.arena) if (op.state is not None and repl) else op.state
    if isinstance(op, Const):
        return ta.cast(Op, graph.add(graph.arena.alloc(Const, obj=op.obj, type=op.type)))
    if isinstance(op, ConstInt):
        return ta.cast(Op, graph.add(graph.arena.alloc(ConstInt, value=op.value)))
    if isinstance(op, ConstFloat):
        return ta.cast(Op, graph.add(graph.arena.alloc(ConstFloat, obj=op.obj)))
    if isinstance(op, ConstBool):
        return ta.cast(Op, graph.add(graph.arena.alloc(ConstBool, value=op.value)))
    if isinstance(op, Null):
        return ta.cast(Op, graph.add(graph.arena.alloc(Null)))
    if isinstance(op, LoadLocal):
        return ta.cast(Op, graph.add(graph.arena.alloc(LoadLocal, index=op.index, state=st)))
    if isinstance(op, SwapLocal):
        return ta.cast(Op, graph.add(graph.arena.alloc(SwapLocal, index=op.index, args=args)))
    if isinstance(op, StoreLocal):
        return ta.cast(Op, graph.add(graph.arena.alloc(StoreLocal, index=op.index, args=args)))
    if isinstance(op, Close):
        return ta.cast(Op, graph.add(graph.arena.alloc(Close, args=args)))
    if isinstance(op, Release):
        return ta.cast(Op, graph.add(graph.arena.alloc(
            Release, args=args, at=op.at, quiet=op.quiet, observed=op.observed, state=st,
        )))
    if isinstance(op, GuardType):
        return ta.cast(Op, graph.add(graph.arena.alloc(
            GuardType, cls=op.cls, version=op.version, args=args, state=st,
        )))
    if isinstance(op, GuardFunction):
        return ta.cast(Op, graph.add(graph.arena.alloc(
            GuardFunction,
            func=op.func,
            version=op.version,
            code=op.code,
            defaults=op.defaults,
            kwdefaults=op.kwdefaults,
            own=op.own,
            state=st,
        )))
    if isinstance(op, GuardCell):
        return ta.cast(Op, graph.add(graph.arena.alloc(GuardCell, cell=op.cell, obj=op.obj, state=st)))
    if isinstance(op, GuardGlobal):
        return ta.cast(Op, graph.add(graph.arena.alloc(
            GuardGlobal,
            global_name=op.global_name,
            obj=op.obj,
            globals=op.globals,
            builtins=op.builtins,
            own=op.own,
            state=st,
        )))
    if isinstance(op, GuardClassVersion):
        return ta.cast(Op, graph.add(graph.arena.alloc(
            GuardClassVersion, version=op.version, args=args, state=st,
        )))
    if isinstance(op, GuardNoDict):
        return ta.cast(Op, graph.add(graph.arena.alloc(GuardNoDict, offset=op.offset, args=args, state=st)))
    if isinstance(op, GuardNoFrameObject):
        return ta.cast(Op, graph.add(graph.arena.alloc(GuardNoFrameObject, state=st)))
    if isinstance(op, GuardIs):
        return ta.cast(Op, graph.add(graph.arena.alloc(GuardIs, obj=op.obj, args=args, state=st)))
    if isinstance(op, GuardNonNull):
        return ta.cast(Op, graph.add(graph.arena.alloc(GuardNonNull, args=args, state=st)))
    raise AssertionError(f'unexpected op in _clone_thread_op: {type(op).__name__}')


def _state_has_ctor_inst(state: FrameState, v: Value) -> bool:
    cf: CalleeFrame | None = state.callee
    while cf is not None:
        if cf.ctor_inst is v:
            return True
        cf = cf.parent

    return False


def _replace_virtual_tuple_state(state: FrameState, bt: BuildTuple, vt: Value, stolen: list[Value]) -> FrameState:
    if not any(v is bt for v in state.values()):
        return state
    repl: dict[Value, Value] = {bt: vt}
    new_stack = tuple(
        e if e.value is not bt else type(e)(vt, e.owned, e.local, e.dup)
        for e in state.stack
    )
    new_drops = tuple(v for v in state.drops if v is not bt) + tuple(stolen)
    new_callee = state.callee.replaced(repl) if state.callee is not None else None
    return FrameState(
        state.instr,
        new_stack,
        state.pending,
        state.live,
        new_drops,
        new_callee,
    )


def _extract_index(op: Op, bt: BuildTuple) -> int | None:
    n = len(bt.args)
    if isinstance(op, (TupleItem, LoadTupleItem)) and op.args[0] is bt:
        return op.index if 0 <= op.index < n else None

    if isinstance(op, Item) and op.args[0] is bt and isinstance(op.args[1], ConstInt):
        k = op.args[1].value
        if -n <= k < n:
            return k + n if k < 0 else k

    return None


def _build_use_blocks(order: list[Block]) -> dict[Value, set[Block]]:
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


def _is_single_kill(op: Op, v: Value) -> bool:
    if isinstance(op, Close):
        return op.args[0] is v

    if isinstance(op, Release) and not op.observed:
        return (
            len(op.args) == 1 and op.args[0] is v and
            (op.state is None or not any(sv is v for sv in op.state.values()))
        )

    return False


def _op_instrs(op: Op) -> tuple[ta.Any, ...]:
    out: list[ta.Any] = []
    if op.state is not None:
        out.append(op.state.instr)
    instr = getattr(op, 'instr', None)
    if instr is not None:
        out.append(instr)
    at = getattr(op, 'at', None)
    if at is not None:
        out.append(at)
    if isinstance(op, LoadField) and op.cold_instr is not None:
        out.append(op.cold_instr)
    return tuple(out)


def _has_deeper_handler(depth: int, instrs: ta.Iterable[ta.Any]) -> bool:
    for instr in instrs:
        h = instr.handler
        if h is not None and h.level > depth:
            return True

    return False


def _same_phi_obj(v: Value, target: Phi, seen: set[Value]) -> bool:
    if v is target:
        return True
    if isinstance(v, Dup):
        return _same_phi_obj(v.args[0], target, seen)

    if isinstance(v, Phi) and v not in seen:
        seen.add(v)
        return bool(v.incoming) and all(_same_phi_obj(inc, target, seen) for inc in v.incoming)

    return False


class EscapeAnalysis(Pass):
    @property
    def name(self) -> str:
        return 'escape-analysis'

    def run(self, graph: Graph) -> bool:
        if graph.observed:
            return False

        order = graph.reachable()

        changed = False
        if self._thread_nullable_alloc_joins(graph, order):
            changed = True
            order = graph.reachable()

        if self._virtualize_records(graph):
            changed = True
            order = graph.reachable()

        if self._elide_dead_box_locals(graph, order):
            changed = True
            order = graph.reachable()

        if self._virtualize_tuples(graph, order):
            changed = True
            if self._virtualize_records(graph):
                order = graph.reachable()

        if self._rewrite_tuple2_dict_lookups(graph, order):
            changed = True

        if any(isinstance(op, AllocInstance) and not op.args for b in order for op in b.ops):
            scalar_nf: set[Value] = set()
            if OptimizeRefcounts._demote_and_elide_immortal(graph, order, scalar_nf):  # noqa: SLF001
                changed = True
            if not graph.observed and OptimizeRefcounts._mark_quiet_releases(graph, order, scalar_nf):  # noqa: SLF001
                changed = True
        if self._virtualize_alloc_instances(graph, order):
            changed = True
            order = graph.reachable()

        if self._virtualize_phi_tuples(graph, order):
            changed = True

        iter_changed = False
        if self._virtualize_seq_iters(graph, order):
            changed = True
            iter_changed = True

        if self._virtualize_list_slice_iters(graph, order):
            changed = True
            iter_changed = True
            order = graph.reachable()

        if self._simplify_dup_loop_phis(graph, order):
            changed = True

        if self._virtualize_enum_iters(graph, order):
            changed = True
            iter_changed = True

        if self._virtualize_dict_iters(graph, order):
            changed = True
            iter_changed = True

        if self._virtualize_set_iters(graph, order):
            changed = True
            iter_changed = True

        if self._virtualize_range_iters(graph, order):
            changed = True
            iter_changed = True

        if self._virtualize_reversed_iters(graph, order):
            changed = True
            iter_changed = True

        if self._virtualize_tuple_iters(graph, order):
            changed = True
            iter_changed = True

        if iter_changed:
            if self._virtualize_records(graph):
                order = graph.reachable()
            if any(isinstance(op, AllocInstance) and not op.args for b in order for op in b.ops):
                scalar_nf2: set[Value] = set()
                if OptimizeRefcounts._demote_and_elide_immortal(graph, order, scalar_nf2):  # noqa: SLF001
                    changed = True
                if not graph.observed and OptimizeRefcounts._mark_quiet_releases(  # noqa: SLF001
                        graph, order, scalar_nf2,
                ):
                    changed = True
            if self._virtualize_alloc_instances(graph, order):
                order = graph.reachable()

        if self._elide_empty_list_extend(order):
            changed = True

        if self._elide_tuple_rebuild(graph, order):
            changed = True

        if self._fuse_map_ctor(graph, order):
            changed = True

        if self._fuse_list_reverse_prefix(graph, order):
            changed = True

        if self._fuse_tuple_splices(graph, order):
            changed = True

        if self._fuse_set_ops(graph, order):
            changed = True

        # Clear temporary BuildList rewind states on any non-fused BuildList before the second OptimizeRefcounts.
        for b in order:
            for op in b.ops:
                if isinstance(op, BuildList) and op.state is not None:
                    op.state = None

        return changed

    @staticmethod
    def _virtualize_records(graph: Graph) -> bool:
        changed = False

        # Iterate to fixpoint (bounded) so chains of temporary records (e.g. `d = normal.scale(...); self - d.scale(2)`)
        # scalar-replace from producer to consumer in one pass.
        for _ in range(6):
            round_changed = False
            cur_order = graph.reachable()
            for b in cur_order:
                i = 0
                while i < len(b.ops):
                    op = b.ops[i]
                    if isinstance(op, CallRecord) and op.pure:
                        if (
                                EscapeAnalysis._try_virtualize_record(graph, cur_order, b, i, op) or
                                EscapeAnalysis._try_virtualize_mutable_record(graph, cur_order, b, i, op)
                        ):
                            round_changed = True
                            changed = True
                            break

                    i += 1

                if round_changed:
                    break

            if not round_changed:
                break

        return changed

    @staticmethod
    def _elide_dead_box_locals(graph: Graph, order: list[Block]) -> bool:
        """
        Elide `BoxInt`/`BoxFloat` -> `SwapLocal`/`StoreLocal` into a never-loaded non-argument local whose post-store
        region is strictly cold-state-only, moving `(local_idx, raw)` into cold `FrameState.pending` and unboxing
        borrowed `&box` stack entries in `FrameState`.
        """

        idom = dominators(order)

        def _doms(a: Block, x: Block) -> bool:
            at: Block | None = x
            while at is not None:
                if at is a:
                    return True
                at = idom.get(at)

            return False

        def _add_pending_unboxed(st: FrameState, box: Value, raw: Value, idx: int) -> FrameState:
            st2 = _replace_state_unboxed(st, {box: raw})
            if any(pi == idx for pi, _ in st2.pending):
                return st2

            new_pend = tuple(sorted((*st2.pending, (idx, raw)), key=lambda p: p[0]))
            return graph.arena.alloc(FrameState, st2.instr, st2.stack, new_pend, st2.live, st2.drops, st2.callee)

        changed = False
        for b_sw in order:
            i_sw = 0
            while i_sw < len(b_sw.ops):
                sw = b_sw.ops[i_sw]
                if (
                        not isinstance(sw, (SwapLocal, StoreLocal)) or
                        not (graph.argcount <= sw.index < graph.nlocalsplus)
                ):
                    i_sw += 1
                    continue

                box = sw.args[0]
                if not isinstance(box, (BoxInt, BoxFloat)):
                    i_sw += 1
                    continue

                raw = box.args[0]
                if raw.rep not in (Rep.INT, Rep.FLOAT):
                    i_sw += 1
                    continue

                i_box = -1
                for m in range(i_sw):
                    if b_sw.ops[m] is box:
                        i_box = m
                        break

                if i_box < 0 or any(any(v is box for v in b_sw.ops[m].operands()) for m in range(i_box + 1, i_sw)):
                    i_sw += 1
                    continue

                # Collect acyclic post-store blocks, requiring every block reachable after `b_sw` to be dominated
                # by `b_sw` (so `raw` dominates all cold states and no external edge bypasses the store).
                post_blocks: set[Block] = set()
                pw = list(b_sw.term.successors()) if b_sw.term is not None else []
                post_ok = True
                while pw:
                    nb = pw.pop()
                    if nb is b_sw:
                        post_ok = False
                        break

                    if nb in post_blocks:
                        continue

                    if not _doms(b_sw, nb):
                        post_ok = False
                        break

                    post_blocks.add(nb)
                    if nb.term is not None:
                        pw.extend(nb.term.successors())

                if not post_ok:
                    i_sw += 1
                    continue

                idx = sw.index
                box_kills: set[Op] = set()
                swap_kill: Op | None = None
                ok = True
                for b in order:
                    for phi in b.phis:
                        if any(v is box or v is sw for v in phi.incoming):
                            ok = False
                            break

                    if not ok:
                        break

                    for j, op in enumerate(b.ops):
                        if op is box or op is sw:
                            continue

                        if isinstance(op, (LoadLocal, StoreLocal, SwapLocal, MaterializeLocal)) and op.index == idx:
                            ok = False
                            break

                        if isinstance(op, Generic) and op.instr.opinfo.name in _LOCAL_TOUCH_GENERICS:
                            ok = False
                            break

                        if op.state is not None:
                            if (
                                    any(e.local == idx for e in op.state.stack) or
                                    any(pi == idx for pi, _ in op.state.pending) or
                                    any(li == idx for li, _ in op.state.live)
                            ):
                                ok = False
                                break

                        if any(a is box for a in op.args):
                            if _is_single_kill(op, box):
                                box_kills.add(op)
                            else:
                                ok = False
                                break

                        elif op.state is not None and any(v is box for v in op.state.values()):
                            in_post = b in post_blocks or (b is b_sw and j > i_sw)
                            if (
                                    not in_post or
                                    not _is_cold_state_op(op) or
                                    _state_has_ctor_inst(op.state, box) or
                                    any(pv is box for _, pv in op.state.pending) or
                                    any(lv is box for _, lv in op.state.live)
                            ):
                                ok = False
                                break

                        if isinstance(sw, SwapLocal) and any(v is sw for v in op.operands()):
                            if swap_kill is None and _is_single_kill(op, sw):
                                swap_kill = op
                            else:
                                ok = False
                                break

                    if not ok:
                        break

                    term = b.term
                    if term is not None:
                        if isinstance(term, (Leave, Raise, ForIter, Yield, Send)) and term.state is not None:
                            if (
                                    any(e.local == idx for e in term.state.stack) or
                                    any(pi == idx for pi, _ in term.state.pending) or
                                    any(li == idx for li, _ in term.state.live)
                            ):
                                ok = False
                                break

                        if any(v is sw for v in term.operands()):
                            ok = False
                            break

                        if any(v is box for v in term.operands()):
                            if (
                                    not isinstance(term, Leave) or
                                    term.state is None or
                                    (b is not b_sw and b not in post_blocks) or
                                    _state_has_ctor_inst(term.state, box) or
                                    any(pv is box for _, pv in term.state.pending) or
                                    any(lv is box for _, lv in term.state.live)
                            ):
                                ok = False
                                break

                if not ok:
                    i_sw += 1
                    continue

                # Verify every op & terminator in `b_sw[i_sw+1:]` and `post_blocks` is cold-state-safe.
                del_set: set[Op] = {box, sw, *box_kills}
                if swap_kill is not None:
                    del_set.add(swap_kill)

                def _post_region_ok(blk: Block, start: int) -> bool:
                    for m in range(start, len(blk.ops)):
                        pop = blk.ops[m]
                        if pop in del_set:
                            continue

                        if isinstance(pop, Generic) or (isinstance(pop, Release) and pop.observed):
                            return False

                        if pop.state is not None and not _is_cold_state_op(pop):
                            return False

                    return blk.term is None or isinstance(blk.term, (Jump, Branch, Return, Leave))

                if not _post_region_ok(b_sw, i_sw + 1) or not all(_post_region_ok(pb, 0) for pb in post_blocks):
                    i_sw += 1
                    continue

                # Commit: delete box/swap/kills and move `(idx, raw)` into cold post-store FrameStates.
                for m in range(i_sw + 1, len(b_sw.ops)):
                    pop = b_sw.ops[m]
                    if pop not in del_set and pop.state is not None:
                        pop.state = _add_pending_unboxed(pop.state, box, raw, idx)

                if isinstance(b_sw.term, Leave) and b_sw.term.state is not None:
                    b_sw.term.state = _add_pending_unboxed(b_sw.term.state, box, raw, idx)

                for pb in post_blocks:
                    for pop in pb.ops:
                        if pop not in del_set and pop.state is not None:
                            pop.state = _add_pending_unboxed(pop.state, box, raw, idx)

                    if isinstance(pb.term, Leave) and pb.term.state is not None:
                        pb.term.state = _add_pending_unboxed(pb.term.state, box, raw, idx)

                for b in order:
                    if any(op in del_set for op in b.ops):
                        b.ops = [op for op in b.ops if op not in del_set]

                changed = True
                i_sw = 0

        return changed

    @staticmethod
    def _find_dead_virtual_record_boxes(
            order: list[Block],
            skip_cold: Block | None,
            b_def: Block,
            i_def: int,
            cr: CallRecord,
            unwrapped_boxes: ta.Sequence[Op],
    ) -> tuple[set[tuple[Block, int]], dict[Value, Value]]:
        box_delete: set[tuple[Block, int]] = set()
        box_state_repl: dict[Value, Value] = {}
        seen_boxes: set[Value] = set()
        for bf in unwrapped_boxes:
            if bf in seen_boxes:
                continue
            seen_boxes.add(bf)
            bf_idx = -1
            for m in range(i_def):
                if b_def.ops[m] is bf:
                    bf_idx = m
                    break

            if bf_idx < 0:
                continue
            if any(b_def.ops[m].LEAVES for m in range(bf_idx + 1, i_def)):
                continue
            bf_other_uses = False
            bf_kill_idx = -1
            for b in order:
                if b is skip_cold:
                    continue

                if any(v is bf for phi in b.phis for v in phi.incoming):
                    bf_other_uses = True
                    break

                for j, op in enumerate(b.ops):
                    if op is bf or op is cr:
                        continue

                    if any(v is bf for v in op.operands()):
                        if b is b_def and j > i_def and _is_single_kill(op, bf) and bf_kill_idx < 0:
                            bf_kill_idx = j
                        else:
                            bf_other_uses = True
                            break

                if bf_other_uses:
                    break

                if b.term is not None and any(v is bf for v in b.term.operands()):
                    bf_other_uses = True
                    break

            if not bf_other_uses:
                box_delete.add((b_def, bf_idx))
                if bf_kill_idx >= 0:
                    box_delete.add((b_def, bf_kill_idx))
                box_state_repl[bf] = bf.args[0]

        return box_delete, box_state_repl

    @staticmethod
    def _plan_virtual_record_field_loads(
            order: list[Block],
            skip_cold: Block | None,
            field_loads: list[tuple[Block, int, LoadField, int]],
            field_vals: list[Value],
    ) -> tuple[
        dict[LoadField, tuple[str, Value, list[Op], list[Op]]],
        set[Op],
        dict[Value, Value],
        dict[Value, Value],
    ]:
        lf_plans: dict[LoadField, tuple[str, Value, list[Op], list[Op]]] = {}
        lf_delete_ops: set[Op] = set()
        lf_state_unbox: dict[Value, Value] = {}
        val_repl: dict[Value, Value] = {}

        for _, _, lf, arg_idx in field_loads:
            fv = field_vals[arg_idx]
            if fv.rep in (Rep.FLOAT, Rep.INT, Rep.BOOL):
                unboxes: list[Op] = []
                lf_kills: list[Op] = []
                needs_box = False
                exact_state_use = False
                for b in order:
                    if b is skip_cold:
                        continue
                    if any(v is lf for phi in b.phis for v in phi.incoming):
                        needs_box = True

                    for op in b.ops:
                        if op is lf:
                            continue

                        if any(a is lf for a in op.args):
                            if fv.rep is Rep.FLOAT and isinstance(op, (UnboxFloat, UnboxNumber)) and op.args[0] is lf:
                                unboxes.append(op)

                            elif fv.rep is Rep.INT and isinstance(op, UnboxInt) and op.args[0] is lf:
                                unboxes.append(op)

                            elif fv.rep is Rep.BOOL and isinstance(op, BoolOf) and op.args[0] is lf:
                                unboxes.append(op)

                            elif _is_single_kill(op, lf):
                                lf_kills.append(op)

                            else:
                                needs_box = True

                        elif op.state is not None and any(v is lf for v in op.state.values()):
                            if (
                                    isinstance(op, Generic) or (isinstance(op, Release) and op.observed) or
                                    _state_has_ctor_inst(op.state, lf) or
                                    any(pv is lf for _, pv in op.state.pending) or
                                    any(lv is lf for _, lv in op.state.live)
                            ):
                                exact_state_use = True

                    if b.term is not None and any(v is lf for v in b.term.operands()):
                        if isinstance(b.term, Leave) and b.term.state is not None:
                            if (
                                    _state_has_ctor_inst(b.term.state, lf) or
                                    any(pv is lf for _, pv in b.term.state.pending) or
                                    any(lv is lf for _, lv in b.term.state.live)
                            ):
                                exact_state_use = True
                        else:
                            needs_box = True

                for u in unboxes:
                    val_repl[u] = fv
                    lf_delete_ops.add(u)

                if not needs_box and not exact_state_use:
                    lf_plans[lf] = ('unbox_direct', fv, unboxes, lf_kills)
                    lf_delete_ops.add(lf)
                    for k in lf_kills:
                        lf_delete_ops.add(k)
                    lf_state_unbox[lf] = fv
                else:
                    lf_plans[lf] = ('box', fv, unboxes, [])

            elif isinstance(fv, Const):
                lf_plans[lf] = ('const', fv, [], [])
                val_repl[lf] = fv
                lf_delete_ops.add(lf)

            else:
                lf_plans[lf] = ('dup', fv, [], [])

        return lf_plans, lf_delete_ops, lf_state_unbox, val_repl

    @staticmethod
    def _thread_nullable_alloc_joins(graph: Graph, order: list[Block]) -> bool:
        """
        Jump-thread nullable inline-field joins `v_phi = phi(Const(None), CallRecord|AllocInstance, [Resumed])`
        through `IsNone(v_phi)` + `Branch(b_is_none, b_not_none)` (including 1-block `SwapLocal; Release` preambles
        and 2-block spliced-setter chains `Branch(True, b_spl2, b_res2)`).

        Detaches the cold `Resumed` predecessor to `Leave`, threads `b_none -> b_is_none` (substituting `Const(None)`),
        and threads `b_some -> b_not_none` (substituting `v_some` directly), exposing straight-line single-predecessor
        uses so `_virtualize_records` / `_virtualize_alloc_instances` eliminate the temporary allocation completely.
        """

        def _try_one(cur_order: list[Block]) -> bool:
            idom = dominators(cur_order)

            def _dom_set(root: Block) -> set[Block]:
                return {b for b in cur_order if dominates(idom, root, b)}

            def _op_uses_any(op: Op, vs: set[Value]) -> bool:
                if any(a in vs for a in op.args):
                    return True
                return op.state is not None and any(sv in vs for sv in op.state.values())

            def _term_uses_any(b: Block, vs: set[Value]) -> bool:
                return b.term is not None and any(tv in vs for tv in b.term.operands())

            def _replace_block(blk: Block, repl: dict[Value, Value], *, strip_const_none: Value | None = None) -> None:
                for phi in blk.phis:
                    phi.incoming = [repl.get(v, v) for v in phi.incoming]
                new_ops: list[Op] = []
                for op in blk.ops:
                    op.args = [repl.get(a, a) for a in op.args]
                    if op.state is not None:
                        op.state = op.state.replaced(repl, graph.arena)
                    if (
                            strip_const_none is not None and isinstance(op, Release) and
                            not op.observed and strip_const_none in op.args
                    ):
                        rem = [a for a in op.args if a is not strip_const_none]
                        if not rem:
                            continue
                        op.args = rem
                    new_ops.append(op)
                blk.ops = new_ops
                if blk.term is not None:
                    blk.term.replace_operands(repl)
                    if (
                            isinstance(blk.term, (Leave, Raise, ForIter, Yield, Send)) and
                            blk.term.state is not None
                    ):
                        blk.term.state = blk.term.state.replaced(repl, graph.arena)

            for b_join in cur_order:
                if b_join is cur_order[0] or len(b_join.phis) != 1:
                    continue
                v_phi = b_join.phis[0]
                if len(b_join.preds) not in (2, 3) or len(set(b_join.preds)) != len(b_join.preds):
                    continue
                if not all(isinstance(p.term, Jump) and p.term.target is b_join for p in b_join.preds):
                    continue

                b_none: Block | None = None
                v_none: Const | None = None
                b_some: Block | None = None
                v_some: Op | None = None
                b_cold: Block | None = None
                v_res: Resumed | None = None
                bad_pred = False
                for p, inc in zip(b_join.preds, v_phi.incoming):
                    if isinstance(inc, Const) and inc.obj is None:
                        if b_none is not None:
                            bad_pred = True
                            break
                        b_none = p
                        v_none = inc
                    elif isinstance(inc, (CallRecord, AllocInstance)):
                        if b_some is not None:
                            bad_pred = True
                            break
                        b_some = p
                        v_some = inc
                    elif (
                            isinstance(inc, Resumed) and len(p.preds) == 1 and
                            isinstance(p.preds[0].term, Branch) and
                            isinstance(p.preds[0].term.cond, ConstBool) and
                            p.preds[0].term.cond.value is True and
                            p.preds[0].term.orelse is p and
                            len(p.ops) >= 1 and p.ops[0] is inc
                    ):
                        if b_cold is not None:
                            bad_pred = True
                            break
                        b_cold = p
                        v_res = inc
                    else:
                        bad_pred = True
                        break

                if bad_pred or b_none is None or v_none is None or b_some is None or v_some is None:
                    continue
                if len(b_join.preds) == 3 and (b_cold is None or v_res is None):
                    continue
                if any(v is v_phi for b in cur_order for phi in b.phis for v in phi.incoming):
                    continue

                # Fast Case 0: `b_join` starts with pure prefix + `GuardType(cls != NoneType, v_phi)` (e.g.
                # `rec.dst.name` after `if rec.dst is not None:`). Redirect `b_none` (`Const None` fails the guard!)
                # and `b_cold` (`Resumed`) straight to `Leave`, collapsing `b_join` to single-pred `[b_some]`.
                gt0_pref: list[Op] = []
                gt0_op: GuardType | None = None
                for op in b_join.ops:
                    if (isinstance(op, LoadLocal) and op.state is None) or isinstance(op, (Const, Null)):
                        gt0_pref.append(op)
                        continue
                    if isinstance(op, GuardType) and op.args[0] is v_phi and op.cls is not type(None):
                        gt0_op = op
                    break
                if (
                        gt0_op is not None and gt0_op.state is not None and
                        gt0_op.state.callee is None and not gt0_op.state.pending and
                        not any(v is v_some for v in gt0_op.state.values())
                ):
                    join_def_set0: set[Value] = set(b_join.ops)
                    gt0_pref_set: set[Value] = set(gt0_pref)
                    if all(v not in join_def_set0 or v in gt0_pref_set for v in gt0_op.state.values()):
                        cold0_ok = True
                        cold0_cut = -1
                        if b_cold is not None and v_res is not None:
                            for k_c in range(1, len(b_cold.ops)):
                                cop = b_cold.ops[k_c]
                                if isinstance(cop, CheckBreaker) or (
                                        isinstance(cop, GuardType) and cop.args[0] is v_res
                                ):
                                    if (
                                            cop.state is not None and
                                            not any(v is v_some for v in cop.state.values()) and
                                            all(
                                                isinstance(t_op, (CheckBreaker, GuardNoFrameObject)) or
                                                (isinstance(t_op, GuardType) and t_op.args[0] is v_res)
                                                for t_op in b_cold.ops[k_c:]
                                            )
                                    ):
                                        cold0_cut = k_c
                                    break
                                if not (isinstance(cop, Close) or (isinstance(cop, Release) and not cop.observed)):
                                    break
                            if cold0_cut < 1 and not all(
                                    isinstance(cop, Close) or (isinstance(cop, Release) and not cop.observed)
                                    for cop in b_cold.ops[1:]
                            ):
                                cold0_ok = False
                        if cold0_ok:
                            repl_n0: dict[Value, Value] = {v_phi: v_none}
                            for p_op in gt0_pref:
                                c_op = _clone_thread_op(graph, p_op, repl_n0)
                                repl_n0[p_op] = c_op
                                b_none.ops.append(c_op)
                            b_none.term = graph.arena.alloc(
                                Leave, state=gt0_op.state.replaced(repl_n0, graph.arena),
                            )
                            if b_cold is not None and v_res is not None:
                                if cold0_cut >= 1:
                                    cut_st0 = check.not_none(b_cold.ops[cold0_cut].state)
                                    b_cold.ops = b_cold.ops[:cold0_cut]
                                    b_cold.term = graph.arena.alloc(Leave, state=cut_st0)
                                else:
                                    repl_c0: dict[Value, Value] = {v_phi: v_res}
                                    for p_op in gt0_pref:
                                        c_op = _clone_thread_op(graph, p_op, repl_c0)
                                        repl_c0[p_op] = c_op
                                        b_cold.ops.append(c_op)
                                    b_cold.term = graph.arena.alloc(
                                        Leave, state=gt0_op.state.replaced(repl_c0, graph.arena),
                                    )
                            b_join.preds = [b_some]
                            b_join.phis = []
                            graph.replace({v_phi: v_some})
                            return True

                # Match 1-block (`b_join`) or 2-block (`b_join -> Branch(True, b_spl2, b_res2)`) chain to `IsNone`.
                b_spl2: Block | None = None
                b_res2: Block | None = None
                b_term_blk = b_join
                if (
                        isinstance(b_join.term, Branch) and isinstance(b_join.term.cond, ConstBool) and
                        b_join.term.cond.value is True and
                        b_join.term.then.preds == [b_join] and not b_join.term.then.phis and
                        b_join.term.orelse.preds == [b_join] and not b_join.term.orelse.phis and
                        b_join.term.orelse.ops and isinstance(b_join.term.orelse.ops[0], Resumed)
                ):
                    b_spl2 = b_join.term.then
                    b_res2 = b_join.term.orelse
                    b_term_blk = b_spl2

                if not isinstance(b_term_blk.term, Branch):
                    continue
                v_cond = b_term_blk.term.cond
                b_then = b_term_blk.term.then
                b_else = b_term_blk.term.orelse
                if b_then is b_else or b_then in (b_join, b_spl2) or b_else in (b_join, b_spl2):
                    continue

                cond_ops: set[Op]
                if isinstance(v_cond, IsNone) and v_cond in b_term_blk.ops and v_cond.args[0] is v_phi:
                    b_is_none, b_not_none = b_then, b_else
                    cond_ops = {v_cond}
                elif (
                        isinstance(v_cond, BoolNot) and v_cond in b_term_blk.ops and
                        isinstance(v_cond.args[0], IsNone) and v_cond.args[0] in b_term_blk.ops and
                        v_cond.args[0].args[0] is v_phi
                ):
                    b_is_none, b_not_none = b_else, b_then
                    cond_ops = {v_cond, v_cond.args[0]}
                else:
                    continue

                if b_not_none.preds != [b_term_blk] or b_not_none.phis:
                    continue
                if b_is_none.preds != [b_term_blk] or b_is_none.phis:
                    continue

                chain_blks: set[Block] = {b_join} if b_spl2 is None else {b_join, b_spl2}
                all_chain_ops = list(b_join.ops) + (list(b_spl2.ops) if b_spl2 is not None else [])
                preamble_ops = [op for op in all_chain_ops if op not in cond_ops]
                if len(preamble_ops) > 12:
                    continue

                # Validate every preamble op is safe to clone and has no spliced callee frame.
                preamble_ok = True
                for op in preamble_ops:
                    if not isinstance(op, _THREAD_PREAMBLE_OPS):
                        preamble_ok = False
                        break
                    if isinstance(op, LoadLocal) and op.state is not None:
                        preamble_ok = False
                        break
                    if isinstance(op, Release) and op.observed:
                        preamble_ok = False
                        break
                    if op.state is not None and op.state.callee is not None:
                        preamble_ok = False
                        break
                if not preamble_ok:
                    continue

                # Check `cond_ops` have no external uses outside `b_term_blk`.
                cond_val_set: set[Value] = set(cond_ops)
                cond_ext_use = False
                for b in cur_order:
                    if any(v in cond_val_set for phi in b.phis for v in phi.incoming):
                        cond_ext_use = True
                        break
                    for op in b.ops:
                        if b is b_term_blk and op in cond_ops:
                            continue
                        if _op_uses_any(op, cond_val_set):
                            cond_ext_use = True
                            break
                    if cond_ext_use:
                        break
                    if b is not b_term_blk and _term_uses_any(b, cond_val_set):
                        cond_ext_use = True
                        break
                if cond_ext_use:
                    continue

                dom_none = _dom_set(b_is_none)
                dom_some = _dom_set(b_not_none)
                # Verify `b_res2` (if 2-block) is referenced only inside `dom_some` / `dom_none` (clone if both).
                res2_in_some = False
                res2_in_none = False
                res2_bad = False
                if b_res2 is not None:
                    for b in cur_order:
                        has_ref = False
                        for op in b.ops:
                            cf = op.state.callee if op.state is not None else None
                            while cf is not None:
                                if cf.resumed is b_res2:
                                    has_ref = True
                                    break
                                cf = cf.parent
                            if has_ref:
                                break
                        if not has_ref and isinstance(b.term, (Leave, Raise, ForIter, Yield, Send)) and \
                                b.term.state is not None:
                            cf = b.term.state.callee
                            while cf is not None:
                                if cf.resumed is b_res2:
                                    has_ref = True
                                    break
                                cf = cf.parent
                        if has_ref:
                            if b in dom_some:
                                res2_in_some = True
                            elif b in dom_none:
                                res2_in_none = True
                            else:
                                res2_bad = True
                                break
                if res2_bad:
                    continue
                if res2_in_some and res2_in_none:
                    r2 = check.not_none(b_res2)
                    can_clone_res2 = (
                        len(r2.ops) >= 1 and isinstance(r2.ops[0], Resumed) and
                        all(
                            isinstance(cop, Close) or (isinstance(cop, Release) and not cop.observed)
                            for cop in r2.ops[1:]
                        ) and (
                            (isinstance(r2.term, Jump) and not r2.term.target.phis) or
                            isinstance(r2.term, Leave)
                        )
                    )
                    if not can_clone_res2:
                        continue

                allowed_none = dom_none | (
                    {b_res2} if (b_res2 is not None and res2_in_none and not res2_in_some) else set()
                )
                allowed_some = dom_some | ({b_res2} if (b_res2 is not None and res2_in_some) else set())
                allowed_ext = allowed_none | allowed_some

                # Check every use of `v_phi` and `preamble_ops` outside `chain_blks` stays strictly inside
                # `allowed_none` or `allowed_some` (never escaping into a post-reconvergence merge block).
                tracked_defs: set[Value] = {v_phi, *preamble_ops}
                ext_bad = False
                for b in cur_order:
                    if b in chain_blks or b in allowed_ext:
                        continue
                    if any(v in tracked_defs for phi in b.phis for v in phi.incoming):
                        ext_bad = True
                        break
                    if any(_op_uses_any(op, tracked_defs) for op in b.ops) or _term_uses_any(b, tracked_defs):
                        ext_bad = True
                        break
                if ext_bad:
                    continue

                # Validate how `b_cold` (if present) will be detached cleanly to `Leave`.
                cold_plan: tuple[ta.Any, ...] | None = None
                if b_cold is not None and v_res is not None:
                    # Cold Mode 1: cut inside `b_cold` at `CheckBreaker` or `GuardType(v_res)`.
                    cut_idx = -1
                    for k_c in range(1, len(b_cold.ops)):
                        cop = b_cold.ops[k_c]
                        if isinstance(cop, CheckBreaker) or (isinstance(cop, GuardType) and cop.args[0] is v_res):
                            if (
                                    cop.state is not None and
                                    not any(v is v_some for v in cop.state.values()) and
                                    all(
                                        isinstance(t_op, (CheckBreaker, GuardNoFrameObject)) or
                                        (isinstance(t_op, GuardType) and t_op.args[0] is v_res)
                                        for t_op in b_cold.ops[k_c:]
                                    )
                            ):
                                cut_idx = k_c
                            break
                        if not (isinstance(cop, Close) or (isinstance(cop, Release) and not cop.observed)):
                            break

                    if cut_idx >= 1:
                        cold_plan = ('cut', cut_idx, check.not_none(b_cold.ops[cut_idx].state))
                    elif all(
                            isinstance(cop, Close) or (isinstance(cop, Release) and not cop.observed)
                            for cop in b_cold.ops[1:]
                    ):
                        join_def_set: set[Value] = set(b_join.ops)

                        # Cold Mode 2a: pure prefix in `b_join` + leaving non-Release op `gt`.
                        p_pure: list[Op] = []
                        gt_op: Op | None = None
                        for op in b_join.ops:
                            if (isinstance(op, LoadLocal) and op.state is None) or isinstance(op, (Const, Null)):
                                p_pure.append(op)
                                continue
                            if not isinstance(op, Release) and op.state is not None:
                                gt_op = op
                            break
                        if (
                                gt_op is not None and gt_op.state is not None and
                                gt_op.state.callee is None and not gt_op.state.pending and
                                not any(v is v_some for v in gt_op.state.values())
                        ):
                            p_pure_set: set[Value] = set(p_pure)
                            if all(v not in join_def_set or v in p_pure_set for v in gt_op.state.values()):
                                cold_plan = ('join_leave_before', tuple(p_pure), gt_op.state)

                        # Cold Mode 2b: `SwapLocal`/`StoreLocal` prefix in `b_join` + non-observed `Release` -> Leave.
                        if cold_plan is None:
                            p_st: list[Op] = []
                            rel_op: Release | None = None
                            for op in b_join.ops:
                                if (
                                        (isinstance(op, LoadLocal) and op.state is None) or
                                        isinstance(op, (Const, Null, SwapLocal, StoreLocal, Close))
                                ):
                                    p_st.append(op)
                                    continue
                                if isinstance(op, Release) and not op.observed:
                                    rel_op = op
                                break
                            if (
                                    rel_op is not None and rel_op.state is not None and
                                    rel_op.state.callee is None and not rel_op.state.pending and
                                    not any(v is v_some or v is v_phi for v in rel_op.state.values())
                            ):
                                p_st_set: set[Value] = set(p_st)
                                if all(v not in join_def_set or v in p_st_set for v in rel_op.state.values()):
                                    cold_plan = ('join_leave_after_release', tuple(p_st), rel_op, rel_op.state)

                        # Cold Mode 3: empty preamble (`IsNone` directly in `b_join`), `dom_none` never uses `v_phi`,
                        # and `b_not_none` starts with `Release(v_phi)` or pure prefix + leaving op.
                        if cold_plan is None and b_spl2 is None and not preamble_ops:
                            none_uses_phi = any(
                                any(v is v_phi for phi in db.phis for v in phi.incoming) or
                                any(_op_uses_any(op, {v_phi}) for op in db.ops) or
                                _term_uses_any(db, {v_phi})
                                for db in dom_none
                            )
                            if not none_uses_phi and b_not_none.ops:
                                first_nn = b_not_none.ops[0]
                                nn_defs: set[Value] = set(b_not_none.ops)
                                if (
                                        isinstance(first_nn, Release) and not first_nn.observed and
                                        first_nn.args == [v_phi] and first_nn.state is not None and
                                        first_nn.state.callee is None and not first_nn.state.pending and
                                        not any(v is v_some or v is v_phi or v in nn_defs
                                                for v in first_nn.state.values())
                                ):
                                    cold_plan = ('branch_leave_rel', first_nn, first_nn.state)
                                else:
                                    nn_pref: list[Op] = []
                                    nn_gt: Op | None = None
                                    for op in b_not_none.ops:
                                        if (isinstance(op, LoadLocal) and op.state is None) or isinstance(
                                                op, (Const, Null)):
                                            nn_pref.append(op)
                                            continue
                                        if not isinstance(op, Release) and op.state is not None:
                                            nn_gt = op
                                        break
                                    if (
                                            nn_gt is not None and nn_gt.state is not None and
                                            nn_gt.state.callee is None and not nn_gt.state.pending and
                                            not any(v is v_some for v in nn_gt.state.values())
                                    ):
                                        nn_pref_set: set[Value] = set(nn_pref)
                                        if all(v not in nn_defs or v in nn_pref_set for v in nn_gt.state.values()):
                                            cold_plan = ('branch_leave_before', tuple(nn_pref), nn_gt.state)

                    if cold_plan is None:
                        continue

                # Commit!
                # 1. Detach `b_cold` (if present).
                cold_joins_is_none = False
                if b_cold is not None and v_res is not None and cold_plan is not None:
                    mode = cold_plan[0]
                    if mode == 'cut':
                        b_cold.ops = b_cold.ops[:cold_plan[1]]
                        b_cold.term = graph.arena.alloc(Leave, state=cold_plan[2])
                    elif mode == 'join_leave_before':
                        repl_c: dict[Value, Value] = {v_phi: v_res}
                        for p_op in cold_plan[1]:
                            c_op = _clone_thread_op(graph, p_op, repl_c)
                            repl_c[p_op] = c_op
                            b_cold.ops.append(c_op)
                        b_cold.term = graph.arena.alloc(Leave, state=cold_plan[2].replaced(repl_c, graph.arena))
                    elif mode == 'join_leave_after_release':
                        repl_c = {v_phi: v_res}
                        for p_op in (*cold_plan[1], cold_plan[2]):
                            c_op = _clone_thread_op(graph, p_op, repl_c)
                            repl_c[p_op] = c_op
                            b_cold.ops.append(c_op)
                        b_cold.term = graph.arena.alloc(Leave, state=cold_plan[3].replaced(repl_c, graph.arena))
                    elif mode in ('branch_leave_rel', 'branch_leave_before'):
                        b_cold_nn = graph.new_block('cold_not_none')
                        b_cold_nn.preds = [b_cold]
                        c_is_none = ta.cast(Op, graph.add(graph.arena.alloc(IsNone, args=[v_res])))
                        b_cold.ops.append(c_is_none)
                        b_cold.term = graph.arena.alloc(Branch, cond=c_is_none, then=b_is_none, orelse=b_cold_nn)
                        repl_c = {v_phi: v_res}
                        if mode == 'branch_leave_rel':
                            c_rel = _clone_thread_op(graph, cold_plan[1], repl_c)
                            b_cold_nn.ops.append(c_rel)
                            b_cold_nn.term = graph.arena.alloc(Leave, state=cold_plan[2])
                        else:
                            for p_op in cold_plan[1]:
                                c_op = _clone_thread_op(graph, p_op, repl_c)
                                repl_c[p_op] = c_op
                                b_cold_nn.ops.append(c_op)
                            b_cold_nn.term = graph.arena.alloc(
                                Leave, state=cold_plan[2].replaced(repl_c, graph.arena),
                            )
                        cold_joins_is_none = True

                # 2. Clone preamble onto `b_none` and `b_some` and rewire terminators directly to targets.
                repl_none: dict[Value, Value] = {v_phi: v_none}
                for p_op in preamble_ops:
                    c_n = _clone_thread_op(graph, p_op, repl_none)
                    repl_none[p_op] = c_n
                    b_none.ops.append(c_n)

                repl_some: dict[Value, Value] = {v_phi: v_some}
                for p_op in preamble_ops:
                    c_s = _clone_thread_op(graph, p_op, repl_some)
                    repl_some[p_op] = c_s
                    b_some.ops.append(c_s)

                b_res2_none: Block | None = None
                if b_res2 is not None and res2_in_none and res2_in_some:
                    # Clone `b_res2` for the `none` side and retarget `callee.resumed` inside `dom_none`.
                    orig_r2 = ta.cast(Resumed, b_res2.ops[0])
                    b_res2_none = graph.new_block('resumed_none')
                    b_res2_none.preds = [b_none]
                    c_r2 = ta.cast(Op, graph.add(graph.arena.alloc(
                        Resumed, depth=orig_r2.depth, observed=orig_r2.observed,
                    )))
                    b_res2_none.ops.append(c_r2)
                    repl_r2: dict[Value, Value] = {**repl_none, orig_r2: c_r2}
                    for r_op in b_res2.ops[1:]:
                        c_rop = _clone_thread_op(graph, r_op, repl_r2)
                        if isinstance(c_rop, Release) and not c_rop.observed and v_none in c_rop.args:
                            rem = [a for a in c_rop.args if a is not v_none]
                            if not rem:
                                continue
                            c_rop.args = rem
                        repl_r2[r_op] = c_rop
                        b_res2_none.ops.append(c_rop)
                    if isinstance(b_res2.term, Jump):
                        b_res2_none.term = graph.arena.alloc(Jump, target=b_res2.term.target)
                        b_res2.term.target.preds.append(b_res2_none)
                    else:
                        r2_leave = check.isinstance(b_res2.term, Leave)
                        b_res2_none.term = graph.arena.alloc(
                            Leave, state=r2_leave.state.replaced(repl_r2, graph.arena),
                        )

                    def _retarget_cf(cf: CalleeFrame) -> CalleeFrame:
                        new_parent = _retarget_cf(cf.parent) if cf.parent is not None else None
                        new_res = b_res2_none if cf.resumed is b_res2 else cf.resumed
                        if new_parent is cf.parent and new_res is cf.resumed:
                            return cf
                        return graph.arena.alloc(
                            CalleeFrame,
                            cf.func,
                            cf.instr,
                            cf.locals,
                            cf.stack,
                            check.not_none(new_res),
                            cf.done,
                            cf.window,
                            cf.quiet,
                            new_parent,
                            cf.next_offset,
                            cf.push_null,
                            cf.ctor_inst,
                            cf.discard_result,
                        )

                    for db in dom_none:
                        for op in db.ops:
                            if op.state is not None and op.state.callee is not None:
                                new_cf = _retarget_cf(op.state.callee)
                                if new_cf is not op.state.callee:
                                    op.state = graph.arena.alloc(
                                        FrameState,
                                        op.state.instr,
                                        op.state.stack,
                                        op.state.pending,
                                        op.state.live,
                                        op.state.drops,
                                        new_cf,
                                    )
                        if (
                                isinstance(db.term, (Leave, Raise, ForIter, Yield, Send)) and
                                db.term.state is not None and db.term.state.callee is not None
                        ):
                            new_cf = _retarget_cf(db.term.state.callee)
                            if new_cf is not db.term.state.callee:
                                db.term.state = graph.arena.alloc(
                                    FrameState,
                                    db.term.state.instr,
                                    db.term.state.stack,
                                    db.term.state.pending,
                                    db.term.state.live,
                                    db.term.state.drops,
                                    new_cf,
                                )

                if b_res2 is not None and res2_in_none:
                    j_br_n = check.isinstance(b_join.term, Branch)
                    target_r2_n = b_res2_none if b_res2_none is not None else b_res2
                    b_none.term = graph.arena.alloc(
                        Branch, cond=j_br_n.cond, then=b_is_none, orelse=target_r2_n,
                    )
                    target_r2_n.preds = [b_none]
                else:
                    b_none.term = graph.arena.alloc(Jump, target=b_is_none)

                if b_res2 is not None and res2_in_some:
                    j_br_s = check.isinstance(b_join.term, Branch)
                    b_some.term = graph.arena.alloc(
                        Branch, cond=j_br_s.cond, then=b_not_none, orelse=b_res2,
                    )
                    b_res2.preds = [b_some]
                else:
                    b_some.term = graph.arena.alloc(Jump, target=b_not_none)

                b_is_none.preds = [b_none, b_cold] if (cold_joins_is_none and b_cold is not None) else [b_none]
                b_not_none.preds = [b_some]

                # 3. Substitute `repl_none` inside `allowed_none` and `repl_some` inside `allowed_some`.
                for db in allowed_none:
                    _replace_block(db, repl_none, strip_const_none=v_none)
                for db in allowed_some:
                    _replace_block(db, repl_some)

                # Clear detached join block(s).
                b_join.preds = []
                b_join.phis = []
                if b_spl2 is not None:
                    b_spl2.preds = []
                    b_spl2.phis = []
                if b_res2 is not None and not res2_in_none and not res2_in_some:
                    b_res2.preds = []
                    b_res2.phis = []

                return True

            return False

        any_changed = False
        cur_order = order
        while _try_one(cur_order):
            any_changed = True
            cur_order = graph.reachable()
        return any_changed

    @staticmethod
    def _find_virtual_record_join(
            order: list[Block],
            b_def: Block,
            cr: CallRecord,
    ) -> tuple[
        bool,
        tuple[str, Block, int, Block, Phi, int, Op | None, tuple[Op, ...]] | None,
    ]:
        """
        Detect optional spliced-call join `phi(cr, Resumed)` whose cold `resumed` predecessor can be redirected
        straight to `Leave(state)`:
          - Mode `'cut'`: at `CheckBreaker` or trailing `GuardType(cold_v)` inside `p_cold`.
          - Mode `'join_leave'`: `p_cold` has only `[Resumed, (Close|Release)*]` and `b_join` starts with pure
            `(LoadLocal(state=None), Const, Null)*` followed by an op `gt` with top-level `gt.state`
            (`callee is None`, no `pending`, no reference to `cr`).
        Returns `(ok, join_info)`.
        """

        phi_uses: list[tuple[Block, Phi]] = [
            (b, phi)
            for b in order
            for phi in b.phis
            if any(v is cr for v in phi.incoming)
        ]
        if not phi_uses:
            return True, None
        if len(phi_uses) > 1:
            return False, None

        b_join, join_phi = phi_uses[0]
        if not (
                len(b_join.preds) == 2 and b_def in b_join.preds and
                isinstance(b_def.term, Jump) and b_def.term.target is b_join
        ):
            return False, None

        hot_idx = b_join.preds.index(b_def)
        cold_idx = 1 - hot_idx
        p_cold = b_join.preds[cold_idx]
        cold_v = join_phi.incoming[cold_idx]
        if not (
                join_phi.incoming[hot_idx] is cr and
                isinstance(cold_v, Resumed) and
                isinstance(p_cold.term, Jump) and p_cold.term.target is b_join and
                len(p_cold.ops) >= 1 and
                p_cold.ops[0] is cold_v and
                not any(v is join_phi for b in order for p in b.phis for v in p.incoming)
        ):
            return False, None

        # Mode 1: cut inside `p_cold` at `CheckBreaker` or `GuardType(cold_v)`.
        cut_idx = -1
        for k_c in range(1, len(p_cold.ops)):
            cop = p_cold.ops[k_c]
            if isinstance(cop, CheckBreaker) or (isinstance(cop, GuardType) and cop.args[0] is cold_v):
                if (
                        cop.state is not None and
                        not any(v is cr for v in cop.state.values()) and
                        all(
                            isinstance(tail_op, (CheckBreaker, GuardNoFrameObject)) or
                            (isinstance(tail_op, GuardType) and tail_op.args[0] is cold_v)
                            for tail_op in p_cold.ops[k_c:]
                        )
                ):
                    cut_idx = k_c
                break

            if not (isinstance(cop, Close) or (isinstance(cop, Release) and not cop.observed)):
                break

        if cut_idx >= 1:
            return True, ('cut', b_join, hot_idx, p_cold, join_phi, cut_idx, None, ())

        # Mode 2: `p_cold` has only `[Resumed, (Close|Release)*]` and `b_join` starts with pure prefix + leaving op.
        if all(
                isinstance(cop, Close) or (isinstance(cop, Release) and not cop.observed)
                for cop in p_cold.ops[1:]
        ):
            prefix: list[Op] = []
            gt: Op | None = None
            for op in b_join.ops:
                if (isinstance(op, LoadLocal) and op.state is None) or isinstance(op, (Const, Null)):
                    prefix.append(op)
                    continue
                if op.state is not None and not isinstance(op, Release):
                    gt = op
                break

            if (
                    gt is not None and gt.state is not None and
                    gt.state.callee is None and not gt.state.pending and
                    not any(v is cr for v in gt.state.values()) and
                    not any(q.incoming[cold_idx] is cr for q in b_join.phis)
            ):
                join_defs: set[Value] = set(b_join.ops)
                prefix_set: set[Value] = set(prefix)
                if all(v not in join_defs or v in prefix_set for v in gt.state.values()):
                    return True, ('join_leave', b_join, hot_idx, p_cold, join_phi, len(p_cold.ops), gt, tuple(prefix))

        return False, None

    @staticmethod
    def _try_virtualize_record(graph: Graph, order: list[Block], b_def: Block, i_def: int, cr: CallRecord) -> bool:
        ctor = cr.ctor
        if (
                ctor.kind != 'dataclass' or ctor.meta_addr != 0 or
                ctor.init_fn is None or not (1 <= ctor.nfields <= 8) or
                len(ctor.field_map) != ctor.nfields or len(cr.args) != 2 + ctor.nfields or
                cr.state is None or not isinstance(cr.args[0], Const) or
                not isinstance(cr.args[0].obj, type) or id(cr.args[0].obj) != ctor.type_addr or
                not isinstance(cr.args[1], Null)
        ):
            return False

        cls = cr.args[0].obj
        init_fn = ctor.init_fn
        init_ver = _rt.code_version(init_fn.__code__)
        if not init_ver:
            return False
        cell_obj: ta.Any = None
        cell_want: ta.Any = None
        if ctor.cell_addr:
            cell_raw = ctor.cell_addr & ~1
            cell_want = object.__setattr__ if (ctor.cell_addr & 1) else object
            for c in (init_fn.__closure__ or ()):
                if id(c) == cell_raw:
                    cell_obj = c
                    break
            if cell_obj is None:
                return False
            try:
                if cell_obj.cell_contents is not cell_want:
                    return False
            except ValueError:
                return False
        offset_to_arg = dict(ctor.field_map)
        if len(offset_to_arg) != ctor.nfields:
            return False

        join_ok, join_info = EscapeAnalysis._find_virtual_record_join(order, b_def, cr)
        if not join_ok:
            return False
        primary_targets: set[Value] = {cr}
        if join_info is not None:
            primary_targets.add(join_info[4])

        # Collect dead/redundant `Dup(cr)` aliases (e.g. `mustBeVector()` returning `self`).
        dup_aliases: set[Op] = set()
        targets: set[Value] = set(primary_targets)
        while True:
            added = False
            for b in order:
                for op in b.ops:
                    if isinstance(op, Dup) and op not in dup_aliases and op.args[0] in targets:
                        dup_aliases.add(op)
                        targets.add(op)
                        added = True

            if not added:
                break

        if dup_aliases and any(v in dup_aliases for b in order for p in b.phis for v in p.incoming):
            return False

        # Unwrap BoxFloat/BoxInt/BoxBool inputs to pure machine SSA values so field values outlive Close(box).
        # Identify owned REF fields closed right after `cr` in `b_def` so `VirtualRecord` can steal their ownership.
        field_vals: list[Value] = []
        unwrapped_boxes: list[BoxFloat | BoxInt | BoxBool] = []
        owned_mask = 0
        stolen_list: list[Value] = []
        stolen_set: set[Value] = set()
        stolen_closes: set[tuple[Block, int]] = set()
        stolen_release_strip: dict[tuple[Block, int], list[Value]] = {}
        has_borrowed_ref_fields = False

        # Map every SSA value to its defining block so post-Close reachability stops on redefinition across loop edges.
        def_block: dict[Value, Block] = {}
        for db in order:
            for dp in db.phis:
                def_block[dp] = db
            for dop in db.ops:
                def_block[dop] = db

        def _reach_until_redef(stop_blk: Block | None) -> set[Block]:
            reached: set[Block] = set()
            rw = list(b_def.term.successors()) if b_def.term is not None else []
            while rw:
                rb = rw.pop()
                if rb in reached or rb is stop_blk:
                    continue
                reached.add(rb)
                if rb.term is not None:
                    rw.extend(rb.term.successors())

            return reached

        for k_f, a in enumerate(cr.args[2:]):
            if isinstance(a, (BoxFloat, BoxInt, BoxBool)):
                field_vals.append(a.args[0])
                unwrapped_boxes.append(a)

            elif isinstance(a, Const):
                field_vals.append(a)

            elif a.rep is Rep.REF and not isinstance(a, _VIRTUAL_OPS):
                field_vals.append(a)
                if a in stolen_set:
                    continue

                # Check if `a` is an owned REF temp killed once right after `cr` in `b_def` via `Close(a)`
                # (or via non-observed `Release(a, ...)` for a pure no-`__del__` `CallRecord`, enabling nested
                # `VirtualRecord` chains like `Seg(Pt(...), Pt(...))`).
                a_nofin_record = (
                    isinstance(a, CallRecord) and a.pure and
                    isinstance(a.args[0], Const) and isinstance(a.args[0].obj, type) and
                    not any('__del__' in base.__dict__ for base in a.args[0].obj.__mro__)
                )
                k_close = -1
                for m in range(i_def + 1, len(b_def.ops)):
                    mid_m = b_def.ops[m]
                    if isinstance(mid_m, Close) and mid_m.args[0] is a:
                        k_close = m
                        break

                    if (
                            isinstance(mid_m, Release) and (a_nofin_record or mid_m.quiet) and not mid_m.observed and
                            mid_m.args[0] is a and
                            (mid_m.state is None or not any(sv is a for sv in mid_m.state.values()))
                    ):
                        k_close = m
                        break

                    if (
                            mid_m.LEAVES and not (isinstance(mid_m, Release) and mid_m.quiet and not mid_m.observed) and
                            (mid_m.state is None or not any(sv is a for sv in mid_m.state.drops))
                    ):
                        break

                can_steal = False
                if k_close > i_def:
                    close_op = b_def.ops[k_close]
                    bad_use = False
                    if any(v is a for b in order for p in b.phis for v in p.incoming):
                        bad_use = True

                    if not bad_use:
                        reach_a = _reach_until_redef(def_block.get(a))
                        for b in order:
                            for j, op in enumerate(b.ops):
                                if op is close_op:
                                    continue

                                if isinstance(op, Close) and op.args[0] is a:
                                    bad_use = True
                                    break

                                if isinstance(op, Release) and op.args[0] is a:
                                    bad_use = True
                                    break

                                if b is b_def and j > k_close and any(v is a for v in op.operands()):
                                    bad_use = True
                                    break

                                if b in reach_a and b is not b_def and any(v is a for v in op.operands()):
                                    bad_use = True
                                    break

                            if bad_use:
                                break

                            if b.term is not None and any(v is a for v in b.term.operands()):
                                if b is b_def or b in reach_a or isinstance(b.term, Return):
                                    bad_use = True
                                    break

                    if not bad_use:
                        can_steal = True
                        owned_mask |= 1 << k_f
                        stolen_list.append(a)
                        stolen_set.add(a)
                        stolen_closes.add((b_def, k_close))
                        for m in range(i_def + 1, k_close):
                            mid_m = b_def.ops[m]
                            if isinstance(mid_m, Release) and not mid_m.observed and any(
                                    ra is a for ra in mid_m.args[1:]
                            ):
                                stolen_release_strip.setdefault((b_def, m), []).append(a)

                if not can_steal:
                    has_borrowed_ref_fields = True

            else:
                return False

        # Scan all uses of `targets` across reachable blocks (excluding redirected `p_cold`).
        skip_cold = join_info[3] if join_info is not None else None

        # Pre-locate unique `StoreLocal`/`SwapLocal` on `primary_targets` so post-store `LoadLocal(local_idx)` reads
        # of a never-reassigned local (e.g. after a spliced call's `resumed` block) can be aliased to `targets` too.
        allowed_st_blocks = {b_def, join_info[1]} if join_info is not None else {b_def}
        pre_st: tuple[Block, int, int, Op] | None = None
        for b in order:
            if b is skip_cold or b not in allowed_st_blocks:
                continue

            for j, op in enumerate(b.ops):
                if isinstance(op, (StoreLocal, SwapLocal)) and op.args[0] in primary_targets:
                    if pre_st is None and not (b is b_def and j <= i_def):
                        pre_st = (b, j, op.index, op)

        # Collect natural loops so loop-local `SwapLocal` records can stop post-store analysis at their loop header.
        loop_info_for_def: tuple[Block, set[Block]] | None = None
        exit_back_edges: list[BackEdge] = []
        if pre_st is not None and isinstance(pre_st[3], SwapLocal):
            idom_r = dominators(order)
            idx_r = {b: k for k, b in enumerate(order)}

            def _doms_r(a: Block, b: Block) -> bool:
                at: Block | None = b
                while at is not None:
                    if at is a:
                        return True
                    at = idom_r.get(at)

                return False

            loops_by_hdr: dict[Block, set[Block]] = {}
            for b in order:
                for s in b.successors():
                    if s in idx_r and _doms_r(s, b):
                        lbody = loops_by_hdr.setdefault(s, {s})
                        lw = [b]
                        while lw:
                            at = lw.pop()
                            if at in lbody:
                                continue
                            lbody.add(at)
                            lw.extend(p for p in at.preds if p in idx_r)

            best_loop: tuple[Block, set[Block]] | None = None
            for s, lbody in loops_by_hdr.items():
                if b_def in lbody and pre_st[0] in lbody and pre_st[0] is not s:
                    if best_loop is None or len(lbody) < len(best_loop[1]):
                        best_loop = (s, lbody)

            if best_loop is not None:
                lhdr, lbody = best_loop

                # Require virtual-iter `ForIter` or non-clobbering header, plus pure non-leaving post-loop exits
                # so the dead loop-local variable can never be observed after the loop finishes.
                hdr_ok = (
                    (
                        isinstance(lhdr.term, ForIter) and lhdr.term.state.callee is None and
                        len(lhdr.term.state.stack) >= 2 and
                        isinstance(
                            lhdr.term.state.stack[-2].value,
                            (
                                VirtualSeqIter,
                                VirtualRangeIter,
                                VirtualTupleIter,
                                VirtualEnumIter,
                                VirtualDictIter,
                                VirtualSetIter,
                            ),
                        )
                    ) or (
                        isinstance(lhdr.term, Branch) and all(is_non_clobbering(o) for o in lhdr.ops)
                    )
                )
                if hdr_ok:
                    exits: set[Block] = set()
                    ew = [s for lb in lbody if lb.term is not None for s in lb.term.successors() if s not in lbody]
                    while ew:
                        eb = ew.pop()
                        if eb in exits or eb in lbody:
                            continue
                        exits.add(eb)
                        if eb.term is not None:
                            ew.extend(eb.term.successors())

                    ex_bes = _loop_exits_ok(
                        graph, order, exits, pre_st[0], pre_st[2],
                        skip_blks=({skip_cold} if skip_cold is not None else None),
                        skip_swap=pre_st[3] if isinstance(pre_st[3], SwapLocal) else None,
                    )
                    if ex_bes is not None:
                        loop_info_for_def = best_loop
                        exit_back_edges = ex_bes

        local_load_aliases: set[Op] = set()
        post_resumed_redirects: list[tuple[Block, Block, int, int]] = []  # (resumed_blk, join_blk, hot_idx, cut_idx)
        if pre_st is not None:
            ps_blk, _, ps_idx, ps_op = pre_st
            if graph.argcount <= ps_idx < graph.nlocalsplus:
                # Collect post-store blocks reachable from ps_blk (stopping at loop header if loop-local).
                ps_stop = loop_info_for_def[0] if loop_info_for_def is not None else None
                ps_post: set[Block] = set()
                pw = list(ps_blk.term.successors()) if ps_blk.term is not None else []
                loops_back = False
                while pw:
                    nb = pw.pop()
                    if nb is ps_stop:
                        continue

                    if nb is b_def or nb is ps_blk:
                        loops_back = True
                        break

                    if nb in ps_post:
                        continue
                    ps_post.add(nb)
                    if nb.term is not None:
                        pw.extend(nb.term.successors())

                ps_rel = (
                    _local_relevant_blocks(
                        order,
                        ps_blk,
                        ps_post,
                        {skip_cold} if skip_cold is not None else set(),
                        is_loop=loop_info_for_def is not None,
                    )
                    if not loops_back
                    else None
                )
                # Only alias LoadLocal(ps_idx) if no other op writes/deletes/materializes ps_idx in relevant blocks.
                other_write = ps_rel is None
                if ps_rel is not None:
                    for b in ps_rel:
                        for op in b.ops:
                            if op is ps_op:
                                continue

                            if isinstance(op, (StoreLocal, SwapLocal, MaterializeLocal)) and op.index == ps_idx:
                                other_write = True
                                break

                            if isinstance(op, Generic) and op.instr.opinfo.name in _LOCAL_TOUCH_GENERICS:
                                other_write = True
                                break

                        if other_write:
                            break

                if not other_write:
                    if not loops_back:
                        has_ll = any(
                            isinstance(op, LoadLocal) and op.index == ps_idx
                            for pb in ps_post for op in pb.ops
                        )
                        if has_ll:
                            # Redirect any cold `resumed` blocks inside `ps_post` to `Leave` so no Python can run
                            # between `ps_op` and `LoadLocal(ps_idx)` on the hot path.
                            redir_ok = True
                            resumed_blks: set[Block] = set()
                            for pb in ps_post:
                                if any(isinstance(op, Resumed) for op in pb.ops):
                                    cut_i = -1
                                    if (
                                            len(pb.ops) >= 2 and isinstance(pb.ops[0], Resumed) and
                                            isinstance(pb.term, Jump) and len(pb.term.target.preds) == 2 and
                                            pb in pb.term.target.preds
                                    ):
                                        res_v = pb.ops[0]
                                        for k_c in range(1, len(pb.ops)):
                                            cop = pb.ops[k_c]
                                            if (
                                                    isinstance(cop, (CheckBreaker, GuardNoFrameObject)) or
                                                    (
                                                        isinstance(cop, (GuardType, UnboxInt, UnboxFloat, BoolOf)) and
                                                        cop.args[0] is res_v
                                                    )
                                            ):
                                                if (
                                                        cop.state is not None and
                                                        not any(v in targets for v in cop.state.values()) and
                                                        not any(e.local == ps_idx for e in cop.state.stack)
                                                ):
                                                    cut_i = k_c
                                                break

                                            if (
                                                    not (isinstance(cop, Close) or
                                                         (isinstance(cop, Release) and not cop.observed)) or
                                                    any(v in targets for v in cop.operands())
                                            ):
                                                break

                                    if cut_i >= 1 and isinstance(pb.term, Jump):
                                        jb = pb.term.target
                                        c_i = jb.preds.index(pb)
                                        post_resumed_redirects.append((pb, jb, 1 - c_i, cut_i))
                                        resumed_blks.add(pb)
                                    else:
                                        redir_ok = False
                                        break

                            if redir_ok:
                                for pb in ps_post:
                                    if pb in resumed_blks:
                                        continue

                                    for op in pb.ops:
                                        if isinstance(op, LoadLocal) and op.index == ps_idx:
                                            local_load_aliases.add(op)
                                            targets.add(op)

                                # Also absorb any `Dup` of those `LoadLocal` aliases!
                                while True:
                                    added2 = False
                                    for pb in ps_post:
                                        if pb in resumed_blks:
                                            continue

                                        for op in pb.ops:
                                            if isinstance(op, Dup) and op not in dup_aliases and op.args[0] in targets:
                                                dup_aliases.add(op)
                                                targets.add(op)
                                                added2 = True

                                    if not added2:
                                        break

                                if any(
                                        v in local_load_aliases or v in dup_aliases
                                        for b in order for p in b.phis for v in p.incoming
                                ):
                                    return False

        extra_skip_cold = {rb for rb, _, _, _ in post_resumed_redirects}
        real_kills: set[tuple[Block, int]] = set()
        alias_kills: set[tuple[Block, int]] = set()
        release_strip: set[tuple[Block, int]] = set()
        delete_ops: set[tuple[Block, int]] = set()
        guard_types: dict[tuple[Block, int], GuardType] = {}
        const_bools: dict[tuple[Block, int], bool] = {}
        field_loads: list[tuple[Block, int, LoadField, int]] = []
        outer_vrs: list[VirtualRecord | VirtualTuple] = []
        state_ops: set[tuple[Block, int]] = set()
        state_leave_blocks: set[Block] = set()
        store_local: tuple[Block, int, int, Op, tuple[Block, int] | None] | None = None

        for b in order:
            if b is skip_cold or b in extra_skip_cold:
                continue

            for j, op in enumerate(b.ops):
                if op is cr or op in dup_aliases or op in local_load_aliases or (b, j) in stolen_closes:
                    continue
                uses_arg = any(a in targets for a in op.args)
                if uses_arg:
                    if isinstance(op, Close) and op.args[0] in targets:
                        if op.args[0] in primary_targets:
                            real_kills.add((b, j))
                        else:
                            alias_kills.add((b, j))

                        continue

                    if isinstance(op, Release) and not op.observed:
                        if op.args[0] in targets:
                            if op.state is not None and any(sv in targets for sv in op.state.values()):
                                return False

                            if op.args[0] in primary_targets:
                                real_kills.add((b, j))
                            else:
                                alias_kills.add((b, j))

                            continue

                        if any(a in targets for a in op.args[1:]):
                            if op.state is not None and any(_state_has_ctor_inst(op.state, t) for t in targets):
                                return False
                            release_strip.add((b, j))
                            if op.state is not None and any(v in targets for v in op.state.values()):
                                state_ops.add((b, j))
                            continue

                    if isinstance(op, (StoreLocal, SwapLocal)) and op.args[0] in primary_targets:
                        if store_local is not None or b not in allowed_st_blocks or (b is b_def and j <= i_def):
                            return False
                        swap_kill: tuple[Block, int] | None = None
                        if isinstance(op, SwapLocal):
                            # SwapLocal on a never-previously-written local slot always returns NULL; allow if its
                            # return value is only consumed by a single Close/non-observed Release (or unused).
                            bad_swap = any(v is op for sb in order for sp in sb.phis for v in sp.incoming)
                            if not bad_swap:
                                for sb in order:
                                    if sb is skip_cold:
                                        continue

                                    for sj, sop in enumerate(sb.ops):
                                        if sop is op:
                                            continue

                                        if any(v is op for v in sop.operands()):
                                            if swap_kill is None and _is_single_kill(sop, op):
                                                swap_kill = (sb, sj)
                                            else:
                                                bad_swap = True
                                                break

                                    if bad_swap or (sb.term is not None and any(v is op for v in sb.term.operands())):
                                        bad_swap = True
                                        break

                            if bad_swap:
                                return False

                        store_local = (b, j, op.index, op, swap_kill)
                        continue

                    if isinstance(op, GuardType) and op.args[0] in targets and op.cls is cls:
                        guard_types[(b, j)] = op
                        continue

                    if (
                            isinstance(op, GuardUnshadowed) and op.args[0] in targets and
                            op.cls is cls and op.attr and op.attr not in ctor.field_names
                    ):
                        delete_ops.add((b, j))
                        continue

                    if isinstance(op, GuardNoDict) and op.args[0] in targets:
                        delete_ops.add((b, j))
                        continue

                    if isinstance(op, IsNone) and op.args[0] in targets:
                        const_bools[(b, j)] = False
                        continue

                    if (
                            isinstance(op, (IsInstance, IsInstanceKnown)) and op.args[0] in targets and
                            isinstance(op.args[1], Const) and type(op.args[1].obj) is type
                    ):
                        const_bools[(b, j)] = issubclass(cls, op.args[1].obj)
                        continue

                    if (
                            isinstance(op, LoadField) and op.args[0] in targets and
                            op.landing is None and not op.keys_version and op.offset in offset_to_arg
                    ):
                        field_loads.append((b, j, op, offset_to_arg[op.offset]))
                        continue

                    if (
                            not owned_mask and
                            ((isinstance(op, VirtualRecord) and op.args[0] not in targets) or
                             isinstance(op, VirtualTuple))
                    ):
                        outer_vrs.append(op)
                        continue

                    return False

                if op.state is not None and any(v in targets for v in op.state.values()):
                    if any(_state_has_ctor_inst(op.state, t) for t in targets) or not _is_cold_state_op(op):
                        return False
                    state_ops.add((b, j))

            term = b.term
            if term is not None and any(v in targets for v in term.operands()):
                if isinstance(term, Leave) and term.state is not None:
                    if any(_state_has_ctor_inst(term.state, t) for t in targets):
                        return False
                    state_leave_blocks.add(b)
                else:
                    return False

        if owned_mask and store_local is None and not real_kills:
            return False

        # If `cr` is stored into a plain local variable via `StoreLocal`, verify slot safety & post-store coldness.
        post_blocks: set[Block] = set()
        loop_back_edges: list[BackEdge] = []
        if store_local is not None:
            b_st, i_st, local_idx, st_op, swap_kill_loc = store_local
            if not (graph.argcount <= local_idx < graph.nlocalsplus):
                return False
            if swap_kill_loc is not None:
                delete_ops.add(swap_kill_loc)

            # Reachable blocks after `b_st`: must not loop back to `b_def`/`b_st` and must have no hot call-outs.
            # For loop-local `SwapLocal` records, stop at `loop_hdr` and mark loop `BackEdge`s `deopt_on_pending`.
            loop_stop = loop_info_for_def[0] if loop_info_for_def is not None else None
            work = list(b_st.term.successors()) if b_st.term is not None else []
            while work:
                nb = work.pop()
                if nb is loop_stop:
                    continue
                if nb is b_def or nb is b_st:
                    return False
                if nb in post_blocks:
                    continue
                post_blocks.add(nb)
                if nb not in extra_skip_cold and nb.term is not None:
                    work.extend(nb.term.successors())

            st_skip = extra_skip_cold | ({skip_cold} if skip_cold is not None else set())
            st_rel = _local_relevant_blocks(
                order,
                b_st,
                post_blocks,
                st_skip,
                is_loop=loop_info_for_def is not None,
            )
            if st_rel is None:
                return False

            for b in st_rel:
                for op in b.ops:
                    if op is st_op or op in local_load_aliases:
                        continue
                    if isinstance(op, (LoadLocal, StoreLocal, SwapLocal, MaterializeLocal)) and op.index == local_idx:
                        return False
                    if isinstance(op, Generic) and op.instr.opinfo.name in _LOCAL_TOUCH_GENERICS:
                        return False
                    if op.state is not None and any(e.local == local_idx for e in op.state.stack):
                        return False

                if isinstance(b.term, (Leave, Raise, ForIter, Yield, Send)) and b.term.state is not None:
                    if any(e.local == local_idx for e in b.term.state.stack):
                        return False

            def _check_post_op(blk: Block, idx: int, op: Op) -> bool:
                if (blk, idx) in real_kills or (blk, idx) in alias_kills or (blk, idx) in delete_ops or \
                        (blk, idx) in guard_types or (blk, idx) in const_bools or op in dup_aliases or \
                        op in local_load_aliases or \
                        any(fb is blk and fj == idx for fb, fj, _, _ in field_loads):
                    return True

                if loop_stop is not None and isinstance(op, BackEdge):
                    loop_back_edges.append(op)
                    return True

                if op.state is not None and not _is_cold_state_op(op):
                    return False
                if isinstance(op, Generic) or (isinstance(op, Release) and op.observed):
                    return False
                return True

            for j in range(i_st + 1, len(b_st.ops)):
                if not _check_post_op(b_st, j, b_st.ops[j]):
                    return False

            if b_st.term is not None and not isinstance(b_st.term, (Jump, Branch, Return, Leave)):
                return False

            for pb in post_blocks:
                if pb in extra_skip_cold:
                    continue

                for j, op in enumerate(pb.ops):
                    if not _check_post_op(pb, j, op):
                        return False

                if pb.term is not None and not isinstance(pb.term, (Jump, Branch, Return, Leave)):
                    return False

        # For borrowed (non-stolen) non-Const REF fields, ensure every field source remains live and unclobbered
        # across every path from `cr` to its uses/kills (intra-block fast path, plus acyclic non-clobbering spans).
        if has_borrowed_ref_fields:
            if join_info is not None:
                return False
            all_use_blks = (
                {b for b, _ in real_kills} | {b for b, _ in alias_kills} | {b for b, _ in delete_ops} |
                {b for b, _ in guard_types} | {b for b, _ in const_bools} |
                {b for b, _, _, _ in field_loads} | {b for b, _ in state_ops} |
                {b for b, _ in release_strip} | state_leave_blocks
            )
            if outer_vrs:
                ovr_set = set(outer_vrs)
                for ob in order:
                    if any(op in ovr_set for op in ob.ops) or any(
                            v in ovr_set for op in ob.ops for v in op.operands()
                    ) or (ob.term is not None and any(v in ovr_set for v in ob.term.operands())):
                        all_use_blks.add(ob)

            if store_local is not None:
                all_use_blks.add(store_local[0])
            ref_fields = [
                fv for fv in field_vals
                if fv.rep is Rep.REF and not isinstance(fv, Const) and fv not in stolen_set
            ]
            ref_kinds = [classify_src(b_def, i_def, fv) for fv in ref_fields]
            if store_local is None and not state_leave_blocks and not dup_aliases and all_use_blks == {b_def}:
                use_idxs = (
                    {j for _, j in real_kills} | {j for _, j in delete_ops} | {j for _, j in guard_types} |
                    {j for _, j in const_bools} | {j for _, j, _, _ in field_loads} | {j for _, j in state_ops} |
                    {j for _, j in release_strip}
                )
                i_kill = max(use_idxs)
                if (b_def, i_kill) not in real_kills:
                    return False

                for m in range(i_def + 1, i_kill):
                    mid = b_def.ops[m]
                    for fv, kind in zip(ref_fields, ref_kinds):
                        if op_kills_src(mid, fv, kind):
                            return False
                        if kind != 'ssa' and not is_non_clobbering(mid):
                            return False
            else:
                if not all_use_blks:
                    return False

                # Collect acyclic blocks reachable from `b_def` (excluding `skip_cold`/`extra_skip_cold` and
                # kill-only dead `Resumed` blocks, which can never be entered when no hot op clobbers).
                non_kill_use_blks = (
                    {b for b, _ in delete_ops} | {b for b, _ in guard_types} | {b for b, _ in const_bools} |
                    {b for b, _, _, _ in field_loads} | {b for b, _ in state_ops} |
                    {b for b, _ in release_strip} | state_leave_blocks
                )
                if store_local is not None:
                    non_kill_use_blks.add(store_local[0])
                real_kill_blks = {kb for kb, _ in real_kills} if store_local is None else set()
                span_stop = (
                    loop_info_for_def[0]
                    if (store_local is not None and loop_info_for_def is not None)
                    else None
                )
                span_blks: set[Block] = set()
                dead_resumed_blks: set[Block] = set()
                bw = (
                    list(b_def.term.successors())
                    if (b_def.term is not None and b_def not in real_kill_blks)
                    else []
                )
                while bw:
                    nb = bw.pop()
                    if nb is span_stop:
                        continue
                    if nb is b_def:
                        return False
                    if nb in span_blks or nb in dead_resumed_blks or nb is skip_cold or nb in extra_skip_cold:
                        continue

                    if nb.ops and isinstance(nb.ops[0], Resumed) and nb not in non_kill_use_blks:
                        dead_resumed_blks.add(nb)
                        continue

                    span_blks.add(nb)
                    if nb not in real_kill_blks and nb.term is not None:
                        bw.extend(nb.term.successors())

                if not (all_use_blks <= (span_blks | dead_resumed_blks | {b_def})):
                    return False

                # Every checked block in `b_def` + `span_blks` must keep all borrowed REF fields live & unclobbered.
                # Require every op in `b_def` after `i_def` and in `span_blks` (up to a terminal kill if no later
                # block uses `cr`) to be non-clobbering whenever `dead_resumed_blks` is non-empty or `kind != 'ssa'`.
                need_pure = bool(dead_resumed_blks) or any(k != 'ssa' for k in ref_kinds)

                def _check_borrowed_op(mid: Op) -> bool:
                    for fv, kind in zip(ref_fields, ref_kinds):
                        if op_kills_src(mid, fv, kind):
                            return False

                    if need_pure and not is_non_clobbering(mid):
                        return False
                    return True

                b_def_kills = [j for kb, j in real_kills if kb is b_def and j > i_def]
                b_def_has_succ_use = False
                if b_def_kills and store_local is None and b_def.term is not None:
                    sw = list(b_def.term.successors())
                    seen_s = set()
                    while sw:
                        sn = sw.pop()
                        if sn in seen_s or sn is b_def or sn is skip_cold or sn in extra_skip_cold:
                            continue
                        seen_s.add(sn)
                        if sn in all_use_blks:
                            b_def_has_succ_use = True
                            break
                        if sn.term is not None:
                            sw.extend(sn.term.successors())
                if b_def_kills and store_local is None and not b_def_has_succ_use and b_def not in state_leave_blocks:
                    fl_set_bd = {fj for fb, fj, _, _ in field_loads if fb is b_def}
                    ovr_set_bd = set(outer_vrs)
                    live_idxs_bd = [
                        j for j in range(i_def + 1, len(b_def.ops))
                        if (
                            (b_def, j) in delete_ops or (b_def, j) in guard_types or (b_def, j) in const_bools or
                            (b_def, j) in state_ops or j in fl_set_bd or b_def.ops[j] in dup_aliases or
                            b_def.ops[j] in local_load_aliases or b_def.ops[j] in ovr_set_bd
                        )
                    ]
                    def_limit = (max(live_idxs_bd) + 1) if live_idxs_bd else (i_def + 1)
                else:
                    def_limit = len(b_def.ops)

                for m in range(i_def + 1, def_limit):
                    if (
                            (b_def, m) in delete_ops or (b_def, m) in alias_kills or
                            ((b_def, m) in real_kills and (not stolen_list or getattr(b_def.ops[m], 'quiet', False))) or
                            (loop_info_for_def is not None and isinstance(b_def.ops[m], BackEdge))
                    ):
                        continue
                    if not _check_borrowed_op(b_def.ops[m]):
                        return False

                if (
                        (
                            b_def_has_succ_use or b_def in state_leave_blocks or
                            not b_def_kills or store_local is not None
                        ) and
                        b_def.term is not None and not isinstance(b_def.term, (Jump, Branch, Return, Leave))
                ):
                    return False

                for sb in span_blks:
                    sb_kills = [j for kb, j in real_kills if kb is sb]
                    sb_has_succ_use = False
                    if sb_kills and store_local is None and sb.term is not None:
                        sw = list(sb.term.successors())
                        seen_s = set()
                        while sw:
                            sn = sw.pop()
                            if sn in seen_s or sn is b_def or sn is skip_cold or sn in extra_skip_cold:
                                continue
                            seen_s.add(sn)
                            if sn in all_use_blks:
                                sb_has_succ_use = True
                                break

                            if sn.term is not None:
                                sw.extend(sn.term.successors())

                    if sb_kills and store_local is None and not sb_has_succ_use and sb not in state_leave_blocks:
                        # Once every observable/non-kill use of `cr` in this terminal kill block has passed, trailing
                        # `Release`/`Close` teardown only strips dead references to `cr` and never materializes it.
                        fl_set = {fj for fb, fj, _, _ in field_loads if fb is sb}
                        ovr_set_sb = set(outer_vrs)
                        live_idxs = [
                            j for j, sop in enumerate(sb.ops)
                            if (
                                (sb, j) in delete_ops or (sb, j) in guard_types or (sb, j) in const_bools or
                                (sb, j) in state_ops or j in fl_set or sop in dup_aliases or
                                sop in local_load_aliases or sop in ovr_set_sb
                            )
                        ]
                        limit = (max(live_idxs) + 1) if live_idxs else 0
                    else:
                        limit = len(sb.ops)

                    for m in range(limit):
                        if (
                                (sb, m) in delete_ops or (sb, m) in alias_kills or
                                ((sb, m) in real_kills and (not stolen_list or getattr(sb.ops[m], 'quiet', False))) or
                                (loop_info_for_def is not None and isinstance(sb.ops[m], BackEdge))
                        ):
                            continue
                        if not _check_borrowed_op(sb.ops[m]):
                            return False

                    if sb.term is not None and not isinstance(sb.term, (Jump, Branch, Return, Leave)):
                        return False

        # Identify dead BoxFloat/BoxInt/BoxBool inputs that only existed to feed `cr` (plus their single Close).
        box_delete, box_state_repl = EscapeAnalysis._find_dead_virtual_record_boxes(
            order, skip_cold, b_def, i_def, cr, unwrapped_boxes,
        )

        # Analyze each `LoadField(cr, off)` to see if it can fold directly to raw `fv` without boxing.
        lf_plans, lf_delete_ops, lf_state_unbox, val_repl = EscapeAnalysis._plan_virtual_record_field_loads(
            order, skip_cold, field_loads, field_vals,
        )

        # Commit: redirect cold `resumed` predecessor(s) to `Leave` and collapse their join Phis.
        if join_info is not None:
            j_mode, b_join, hot_idx, p_cold, join_phi, cut_idx, gt_join, join_prefix = join_info
            if j_mode == 'cut':
                cb_op = p_cold.ops[cut_idx]
                p_cold.ops = p_cold.ops[:cut_idx]
                p_cold.term = graph.arena.alloc(Leave, state=check.not_none(cb_op.state))
            else:
                cold_idx_j = 1 - hot_idx
                repl_c: dict[Value, Value] = {q: q.incoming[cold_idx_j] for q in b_join.phis}
                for pref_op in join_prefix:
                    c_op = _clone_thread_op(graph, pref_op, repl_c)
                    repl_c[pref_op] = c_op
                    p_cold.ops.append(c_op)
                gt_st = check.not_none(check.not_none(gt_join).state)
                p_cold.term = graph.arena.alloc(Leave, state=gt_st.replaced(repl_c, graph.arena))
            b_join.preds = [b_def]
            for q in b_join.phis:
                if q is not join_phi:
                    val_repl[q] = q.incoming[hot_idx]

            b_join.phis = []

        for rb, jb, h_idx, cut_i in post_resumed_redirects:
            cb_r = rb.ops[cut_i] if cut_i < len(rb.ops) else rb.ops[-1]
            rb.ops = rb.ops[:cut_i]
            rb.term = graph.arena.alloc(Leave, state=check.not_none(cb_r.state))
            jb.preds = [jb.preds[h_idx]]
            for q in jb.phis:
                val_repl[q] = q.incoming[h_idx]
            jb.phis = []

        # Emit GuardClassVersion + GuardFunction + [GuardCell] + VirtualRecord at `(b_def, i_def)`.
        g_state = _replace_state_unboxed(cr.state, box_state_repl)
        g_cls = ta.cast(Op, graph.add(graph.arena.alloc(
            GuardClassVersion, args=[cr.args[0]], version=ctor.version, state=g_state,
        )))
        g_fn = ta.cast(Op, graph.add(graph.arena.alloc(
            GuardFunction,
            func=init_fn,
            version=init_ver,
            code=init_fn.__code__,
            defaults=init_fn.__defaults__,
            kwdefaults=init_fn.__kwdefaults__,
            state=g_state,
            own=True,
        )))
        g_cell: Op | None = None
        if cell_obj is not None:
            g_cell = ta.cast(Op, graph.add(graph.arena.alloc(
                GuardCell, cell=cell_obj, obj=cell_want, state=g_state,
            )))
            graph.pins.extend([cell_obj, cell_want])
        vr = ta.cast(Op, graph.add(graph.arena.alloc(
            VirtualRecord,
            ctor=ctor,
            owned_mask=owned_mask,
            type=cls,
            args=[cr.args[0], *field_vals],
        )))
        graph.pins.extend([cls, init_fn, init_fn.__code__])
        if init_fn.__defaults__ is not None:
            graph.pins.append(init_fn.__defaults__)
        if init_fn.__kwdefaults__ is not None:
            graph.pins.append(init_fn.__kwdefaults__)

        add_pend: tuple[int, Value] | None = (store_local[2], vr) if store_local is not None else None
        b_st_blk = store_local[0] if store_local is not None else None
        st_idx = store_local[1] if store_local is not None else -1
        post_ops: set[Op] = set()

        # Rewrite blocks.
        for b in order:
            if b is skip_cold:
                continue
            if b in extra_skip_cold:
                if lf_delete_ops:
                    b.ops = [op for op in b.ops if op not in lf_delete_ops]
                continue
            in_post_block = b in post_blocks
            new_ops: list[Op] = []
            for j, op in enumerate(b.ops):
                in_post = in_post_block or (b is b_st_blk and st_idx >= 0 and j > st_idx)
                if op is cr:
                    if g_cell is not None:
                        new_ops.extend((g_cls, g_fn, g_cell, vr))
                    else:
                        new_ops.extend((g_cls, g_fn, vr))
                    continue

                if op in dup_aliases or op in local_load_aliases or (b, j) in alias_kills or (b, j) in delete_ops or \
                        (b, j) in box_delete or (b, j) in stolen_closes:
                    continue

                if (b, j) in real_kills:
                    if store_local is None and stolen_list:
                        for sv in stolen_list:
                            new_ops.append(ta.cast(Op, graph.add(graph.arena.alloc(Close, args=[sv]))))

                    continue

                if store_local is not None and op is store_local[3]:
                    continue
                if op in lf_delete_ops:
                    continue
                if (b, j) in release_strip:
                    op.args = [a for a in op.args if a not in targets]
                if (strip_vs := stolen_release_strip.get((b, j))) is not None:
                    op.args = [a for a in op.args if a not in strip_vs]

                if (gt := guard_types.get((b, j))) is not None:
                    if gt.version != ctor.version:
                        gcv = ta.cast(Op, graph.add(
                            graph.arena.alloc(
                                GuardClassVersion, args=[cr.args[0]], version=gt.version, state=gt.state,
                            )))
                        if in_post:
                            post_ops.add(gcv)
                        new_ops.append(gcv)

                    continue

                if (cb_val := const_bools.get((b, j))) is not None:
                    cb = ta.cast(Op, graph.add(graph.arena.alloc(ConstBool, value=cb_val)))
                    val_repl[op] = cb
                    new_ops.append(cb)
                    continue

                if isinstance(op, LoadField) and op in lf_plans:
                    kind_p, fv_p, _, _ = lf_plans[op]
                    if kind_p == 'box':
                        if fv_p.rep is Rep.FLOAT:
                            rep_op = ta.cast(Op, graph.add(graph.arena.alloc(BoxFloat, args=[fv_p])))

                        elif fv_p.rep is Rep.INT:
                            rep_op = ta.cast(Op, graph.add(graph.arena.alloc(BoxInt, args=[fv_p])))

                        else:
                            rep_op = ta.cast(Op, graph.add(graph.arena.alloc(BoxBool, args=[fv_p])))

                        val_repl[op] = rep_op
                        new_ops.append(rep_op)

                    elif kind_p == 'dup':
                        rep_op = ta.cast(Op, graph.add(graph.arena.alloc(Dup, args=[fv_p])))
                        val_repl[op] = rep_op
                        new_ops.append(rep_op)

                    continue

                if in_post:
                    post_ops.add(op)
                new_ops.append(op)

            if store_local is not None and stolen_list and (
                    b is b_st_blk or b in post_blocks
            ):
                loop_stop_c = loop_info_for_def[0] if loop_info_for_def is not None else None
                need_close_stolen = isinstance(b.term, Return) or (
                    loop_stop_c is not None and isinstance(b.term, Jump) and b.term.target is loop_stop_c
                )
                if need_close_stolen:
                    for sv in stolen_list:
                        new_ops.append(ta.cast(Op, graph.add(graph.arena.alloc(Close, args=[sv]))))

            b.ops = new_ops

        if store_local is not None and loop_info_for_def is not None:
            for be in loop_back_edges:
                be.deopt_on_pending = True
            for be in exit_back_edges:
                be.deopt_on_pending = True

        # Rewrite outer nested `VirtualRecord` / `VirtualTuple` args to reference `vr` directly.
        for ovr in outer_vrs:
            if isinstance(ovr, VirtualRecord):
                for k_o in range(1, len(ovr.args)):
                    if ovr.args[k_o] in targets:
                        ovr.args[k_o] = vr
                        ovr.owned_mask &= ~(1 << (k_o - 1))
            else:
                ovr.args = [vr if a in targets else a for a in ovr.args]

        _compress_repl(val_repl)

        # Update all value references and FrameStates across the graph (including redirected post-store `Resumed`
        # blocks in `extra_skip_cold` so they also receive `val_repl`, `lf_state_unbox`, and `add_pend`).
        for b in order:
            if b is skip_cold:
                continue
            is_extra_cold = b in extra_skip_cold

            for phi in b.phis:
                if val_repl:
                    phi.incoming = [val_repl.get(v, v) for v in phi.incoming]

            for op in b.ops:
                if val_repl:
                    op.args = [val_repl.get(a, a) for a in op.args]

                if op.state is not None:
                    st = op.state
                    if val_repl:
                        st = st.replaced(val_repl, graph.arena)
                    if lf_state_unbox:
                        st = _replace_state_unboxed(st, lf_state_unbox)
                    if op is not g_cls and op is not g_fn and op is not g_cell:
                        st = _replace_virtual_record_state(
                            st, targets, vr, add_pend if (op in post_ops or is_extra_cold) else None,
                        )
                    op.state = st

            term = b.term
            if term is not None:
                if val_repl:
                    term.replace_operands(val_repl)

                if isinstance(term, (Leave, Raise, ForIter, Yield, Send)) and term.state is not None:
                    st = term.state
                    if lf_state_unbox:
                        st = _replace_state_unboxed(st, lf_state_unbox)

                    if isinstance(term, Leave):
                        in_post_t = (b is b_st_blk and st_idx >= 0) or (b in post_blocks) or is_extra_cold
                        st = _replace_virtual_record_state(st, targets, vr, add_pend if in_post_t else None)

                    term.state = st

        return True

    @staticmethod
    def _try_virtualize_mutable_record(
            graph: Graph,
            order: list[Block],
            b_def: Block,
            i_def: int,
            cr: CallRecord,
    ) -> bool:
        """
        Intra-block scalar replacement for non-escaping `CallRecord`s that undergo `StoreField` mutations
        (e.g. `p = Point(x, y); p.x = x + 1; return p.x + p.y`, including spliced mutating methods).
        Emits SSA `VirtualRecord` snapshots at each mutation point so every cold `Leave` materializes the
        exact field values active at that program point with zero heap allocation on the hot path.
        """

        ctor = cr.ctor
        if (
                ctor.kind != 'dataclass' or ctor.meta_addr != 0 or ctor.cell_addr != 0 or
                ctor.init_fn is None or not (1 <= ctor.nfields <= 8) or
                len(ctor.field_map) != ctor.nfields or len(cr.args) != 2 + ctor.nfields or
                cr.state is None or not isinstance(cr.args[0], Const) or
                not isinstance(cr.args[0].obj, type) or id(cr.args[0].obj) != ctor.type_addr or
                not isinstance(cr.args[1], Null)
        ):
            return False

        cls = cr.args[0].obj
        init_fn = ctor.init_fn
        init_ver = _rt.code_version(init_fn.__code__)
        if not init_ver:
            return False
        offset_to_arg = dict(ctor.field_map)
        if len(offset_to_arg) != ctor.nfields:
            return False

        # Initial fields may be unboxed scalars (`BoxFloat`/`BoxInt`/`BoxBool`), `Const`, or unclobbered `LoadLocal`s.
        init_fields: list[Value] = []
        borrowed_locals: set[int] = set()
        for a in cr.args[2:]:
            if isinstance(a, (BoxFloat, BoxInt, BoxBool)):
                init_fields.append(a.args[0])

            elif isinstance(a, Const):
                init_fields.append(a)

            elif isinstance(a, LoadLocal):
                init_fields.append(a)
                borrowed_locals.add(a.index)

            else:
                return False

        # Collect intra-block `Dup` aliases and verify NO uses exist outside `b_def` (no Phis, no terminators).
        dup_aliases: set[Op] = set()
        targets: set[Value] = {cr}
        for op in b_def.ops[i_def + 1:]:
            if isinstance(op, Dup) and op.args[0] in targets:
                dup_aliases.add(op)
                targets.add(op)

        for b in order:
            if any(v in targets for phi in b.phis for v in phi.incoming):
                return False

            if b is not b_def:
                if any(v in targets for op in b.ops for v in op.operands()):
                    return False
                if b.term is not None and any(v in targets for v in b.term.operands()):
                    return False
            else:
                if b.term is not None and any(v in targets for v in b.term.operands()):
                    return False

                for op in b.ops[:i_def]:
                    if any(v in targets for v in op.operands()):
                        return False

        # Walk `b_def.ops[i_def + 1:]` to find kill `i_kill` (or single `StoreLocal` in a `Return` block)
        # and validate every op on `targets`.
        cur_fields = list(init_fields)
        i_kill = -1
        store_local_info: tuple[int, int] | None = None  # (idx, local_idx)
        has_store = False
        alias_kills: set[int] = set()
        delete_idxs: set[int] = set()
        guard_types: dict[int, GuardType] = {}
        const_bools: dict[int, bool] = {}
        field_loads: list[tuple[int, LoadField, Value]] = []
        field_stores: list[tuple[int, StoreField, int, Value]] = []  # (idx, sf, arg_idx, new_fv)
        sf_old_kills: set[Op] = set()
        sf_old_strips: list[tuple[Op, StoreField]] = []
        sf_old_vals: set[StoreField] = set()

        for j in range(i_def + 1, len(b_def.ops)):
            op = b_def.ops[j]
            if i_kill >= 0:
                if any(v in targets for v in op.operands()):
                    return False
                continue

            if op in dup_aliases:
                continue

            if borrowed_locals and (
                    (isinstance(op, (StoreLocal, SwapLocal)) and op.index in borrowed_locals) or
                    isinstance(op, Generic) or
                    (isinstance(op, Release) and op.observed)
            ):
                return False

            uses_arg = any(a in targets for a in op.args)
            if uses_arg:
                if _is_single_kill(op, cr):
                    i_kill = j
                    continue

                if (
                        isinstance(op, StoreLocal) and op.args[0] is cr and
                        store_local_info is None and isinstance(b_def.term, Return) and
                        graph.argcount <= op.index < graph.nlocalsplus
                ):
                    store_local_info = (j, op.index)
                    continue

                if (
                        isinstance(op, (Close, Release)) and not getattr(op, 'observed', False) and
                        op.args[0] in dup_aliases
                ):
                    if op.state is not None and any(v in targets for v in op.state.values()):
                        return False

                    if isinstance(op, Close) or len(op.args) == 1:
                        alias_kills.add(j)
                        continue

                    return False

                if isinstance(op, GuardType) and op.args[0] in targets and op.cls is cls:
                    guard_types[j] = op
                    continue

                if (
                        isinstance(op, GuardUnshadowed) and op.args[0] in targets and
                        op.cls is cls and op.attr and op.attr not in ctor.field_names
                ):
                    delete_idxs.add(j)
                    continue

                if isinstance(op, GuardNoDict) and op.args[0] in targets:
                    delete_idxs.add(j)
                    continue

                if isinstance(op, IsNone) and op.args[0] in targets:
                    const_bools[j] = False
                    continue

                if (
                        isinstance(op, (IsInstance, IsInstanceKnown)) and op.args[0] in targets and
                        isinstance(op.args[1], Const) and type(op.args[1].obj) is type
                ):
                    const_bools[j] = issubclass(cls, op.args[1].obj)
                    continue

                if (
                        isinstance(op, LoadField) and op.args[0] in targets and
                        op.landing is None and not op.keys_version and not op.cold_attr and
                        op.offset in offset_to_arg
                ):
                    arg_idx = offset_to_arg[op.offset]
                    field_loads.append((j, op, cur_fields[arg_idx]))
                    continue

                if (
                        isinstance(op, StoreField) and op.args[0] in targets and
                        not op.fresh and op.offset in offset_to_arg
                ):
                    val = op.args[1]
                    if isinstance(val, (BoxFloat, BoxInt, BoxBool)):
                        new_fv: Value = val.args[0]

                    elif isinstance(val, Const):
                        new_fv = val

                    else:
                        return False

                    if op.keeps:
                        # Validate returned old value `op` is ONLY released/closed/dropped.
                        ok_old = True
                        for ob in order:
                            if any(v is op for phi in ob.phis for v in phi.incoming):
                                ok_old = False
                                break

                            for mop in ob.ops:
                                if mop is op:
                                    continue

                                if any(a is op for a in mop.args):
                                    if isinstance(mop, Close) and mop.args[0] is op:
                                        sf_old_kills.add(mop)

                                    elif isinstance(mop, Release) and not mop.observed:
                                        if mop.state is not None and any(v is op for v in mop.state.values()):
                                            ok_old = False
                                            break

                                        if mop.args[0] is op:
                                            sf_old_kills.add(mop)
                                        else:
                                            sf_old_strips.append((mop, op))

                                    else:
                                        ok_old = False
                                        break

                                if mop.state is not None:
                                    if (
                                            any(e.value is op for e in mop.state.stack) or
                                            any(v is op for _, v in mop.state.pending) or
                                            any(v is op for _, v in mop.state.live) or
                                            (mop.state.callee is not None and any(
                                                v is op for v in mop.state.callee.values()))
                                    ):
                                        ok_old = False
                                        break

                            if not ok_old or (ob.term is not None and any(v is op for v in ob.term.operands())):
                                ok_old = False
                                break

                        if not ok_old:
                            return False
                        sf_old_vals.add(op)

                    arg_idx = offset_to_arg[op.offset]
                    cur_fields[arg_idx] = new_fv
                    field_stores.append((j, op, arg_idx, new_fv))
                    has_store = True
                    continue

                return False

            if op.state is not None and any(v in targets for v in op.state.values()):
                if any(_state_has_ctor_inst(op.state, t) for t in targets) or not _is_cold_state_op(op):
                    return False

        if (i_kill < 0 and store_local_info is None) or not has_store:
            return False

        if store_local_info is not None:
            st_j, st_lidx = store_local_info
            st_op_m = b_def.ops[st_j]

            # Verify `st_lidx` is untouched anywhere else and every op after `st_j` in `b_def` is cold/non-clobbering.
            for ob in order:
                for mop in ob.ops:
                    if mop is st_op_m:
                        continue
                    if isinstance(mop, (LoadLocal, StoreLocal, SwapLocal, MaterializeLocal)) and mop.index == st_lidx:
                        return False
                    if isinstance(mop, Generic) and mop.instr.opinfo.name in _LOCAL_TOUCH_GENERICS:
                        return False
                    if mop.state is not None and any(e.local == st_lidx for e in mop.state.stack):
                        return False

                if isinstance(ob.term, (Leave, Raise, ForIter, Yield, Send)) and ob.term.state is not None:
                    if any(e.local == st_lidx for e in ob.term.state.stack):
                        return False

            for j_p in range(st_j + 1, len(b_def.ops)):
                mop = b_def.ops[j_p]
                if mop.state is not None and not _is_cold_state_op(mop):
                    if not (isinstance(mop, StoreField) and mop.args[0] in targets):
                        return False

                if isinstance(mop, Generic) or (isinstance(mop, Release) and mop.observed):
                    return False

        span_end = i_kill if i_kill >= 0 else len(b_def.ops)

        # Plan folding for every `LoadField` using the exact SSA field value `fv` active at that load.
        lf_plans: dict[LoadField, tuple[str, Value]] = {}
        lf_delete_ops: set[Op] = set()
        lf_state_unbox: dict[Value, Value] = {}
        val_repl: dict[Value, Value] = {}
        for _, lf, fv in field_loads:
            if fv.rep in (Rep.FLOAT, Rep.INT, Rep.BOOL):
                unboxes: list[Op] = []
                lf_kills: list[Op] = []
                needs_box = False
                exact_state = False
                for ob in order:
                    if any(v is lf for phi in ob.phis for v in phi.incoming):
                        needs_box = True

                    for mop in ob.ops:
                        if mop is lf:
                            continue

                        if any(a is lf for a in mop.args):
                            if fv.rep is Rep.FLOAT and isinstance(mop, (UnboxFloat, UnboxNumber)) and mop.args[0] is lf:
                                unboxes.append(mop)

                            elif fv.rep is Rep.INT and isinstance(mop, UnboxInt) and mop.args[0] is lf:
                                unboxes.append(mop)

                            elif fv.rep is Rep.BOOL and isinstance(mop, BoolOf) and mop.args[0] is lf:
                                unboxes.append(mop)

                            elif _is_single_kill(mop, lf):
                                lf_kills.append(mop)

                            else:
                                needs_box = True

                        elif mop.state is not None and any(v is lf for v in mop.state.values()):
                            if (
                                    isinstance(mop, Generic) or (isinstance(mop, Release) and mop.observed) or
                                    _state_has_ctor_inst(mop.state, lf) or
                                    any(pv is lf for _, pv in mop.state.pending) or
                                    any(lv is lf for _, lv in mop.state.live)
                            ):
                                exact_state = True

                    if ob.term is not None and any(v is lf for v in ob.term.operands()):
                        if isinstance(ob.term, Leave) and ob.term.state is not None:
                            if (
                                    _state_has_ctor_inst(ob.term.state, lf) or
                                    any(pv is lf for _, pv in ob.term.state.pending) or
                                    any(lv is lf for _, lv in ob.term.state.live)
                            ):
                                exact_state = True
                        else:
                            needs_box = True

                for u in unboxes:
                    val_repl[u] = fv
                    lf_delete_ops.add(u)

                if not needs_box and not exact_state:
                    lf_plans[lf] = ('unbox_direct', fv)
                    lf_delete_ops.add(lf)
                    lf_delete_ops.update(lf_kills)
                    lf_state_unbox[lf] = fv
                else:
                    lf_plans[lf] = ('box', fv)

            elif isinstance(fv, Const):
                lf_plans[lf] = ('const', fv)
                val_repl[lf] = fv
                lf_delete_ops.add(lf)

            else:
                lf_plans[lf] = ('dup', fv)

        # Commit: emit GuardClassVersion + GuardFunction + initial `VirtualRecord`, and SSA snapshot `VirtualRecord`
        # at each `StoreField`!
        g_cls = ta.cast(Op, graph.add(graph.arena.alloc(
            GuardClassVersion, args=[cr.args[0]], version=ctor.version, state=cr.state,
        )))
        g_fn = ta.cast(Op, graph.add(graph.arena.alloc(
            GuardFunction,
            func=init_fn,
            version=init_ver,
            code=init_fn.__code__,
            defaults=init_fn.__defaults__,
            kwdefaults=init_fn.__kwdefaults__,
            state=cr.state,
            own=True,
        )))
        cur_vals = list(init_fields)
        cur_vr = ta.cast(Op, graph.add(graph.arena.alloc(
            VirtualRecord,
            ctor=ctor,
            owned_mask=0,
            type=cls,
            args=[cr.args[0], *cur_vals],
        )))
        graph.pins.extend([cls, init_fn, init_fn.__code__])
        if init_fn.__defaults__ is not None:
            graph.pins.append(init_fn.__defaults__)
        if init_fn.__kwdefaults__ is not None:
            graph.pins.append(init_fn.__kwdefaults__)

        store_by_idx = {j: (sf, arg_idx, new_fv) for j, sf, arg_idx, new_fv in field_stores}
        for rel_op, sf_old in sf_old_strips:
            rel_op.args = [a for a in rel_op.args if a is not sf_old]

        st_j_del = store_local_info[0] if store_local_info is not None else -1
        st_lidx_pend = store_local_info[1] if store_local_info is not None else -1
        new_ops: list[Op] = []
        op_vr: dict[Op, tuple[Op, bool]] = {}
        for j, op in enumerate(b_def.ops):
            in_post_st = st_j_del >= 0 and j > st_j_del
            if j == i_def:
                new_ops.extend((g_cls, g_fn, cur_vr))
                continue

            if (
                    j in (i_kill, st_j_del) or j in alias_kills or j in delete_idxs or
                    op in dup_aliases or op in lf_delete_ops or op in sf_old_kills
            ):
                continue

            if j in store_by_idx:
                sf, arg_idx, new_fv = store_by_idx[j]
                if sf.owned and not isinstance(sf.args[1], Const):
                    new_ops.append(ta.cast(Op, graph.add(graph.arena.alloc(Close, args=[sf.args[1]]))))
                cur_vals[arg_idx] = new_fv
                cur_vr = ta.cast(Op, graph.add(graph.arena.alloc(
                    VirtualRecord,
                    ctor=ctor,
                    owned_mask=0,
                    type=cls,
                    args=[cr.args[0], *cur_vals],
                )))
                new_ops.append(cur_vr)
                continue

            if (gt := guard_types.get(j)) is not None:
                if gt.version != ctor.version:
                    gcv = ta.cast(Op, graph.add(
                        graph.arena.alloc(GuardClassVersion, args=[cr.args[0]], version=gt.version, state=gt.state)))
                    op_vr[gcv] = (cur_vr, in_post_st)
                    new_ops.append(gcv)

                continue

            if (cb_val := const_bools.get(j)) is not None:
                cb = ta.cast(Op, graph.add(graph.arena.alloc(ConstBool, value=cb_val)))
                val_repl[op] = cb
                new_ops.append(cb)
                continue

            if isinstance(op, LoadField) and op in lf_plans:
                kind_p, fv_p = lf_plans[op]
                if kind_p == 'box':
                    if fv_p.rep is Rep.FLOAT:
                        rep_op = ta.cast(Op, graph.add(graph.arena.alloc(BoxFloat, args=[fv_p])))

                    elif fv_p.rep is Rep.INT:
                        rep_op = ta.cast(Op, graph.add(graph.arena.alloc(BoxInt, args=[fv_p])))

                    else:
                        rep_op = ta.cast(Op, graph.add(graph.arena.alloc(BoxBool, args=[fv_p])))

                    val_repl[op] = rep_op
                    new_ops.append(rep_op)

                elif kind_p == 'dup':
                    rep_op = ta.cast(Op, graph.add(graph.arena.alloc(Dup, args=[fv_p])))
                    val_repl[op] = rep_op
                    new_ops.append(rep_op)

                continue

            if i_def < j < span_end:
                op_vr[op] = (cur_vr, in_post_st)
            new_ops.append(op)

        b_def.ops = new_ops

        # Remove sf_old_kills from any other block and rewrite values/FrameStates across the graph.
        for ob in order:
            if ob is not b_def and sf_old_kills:
                ob.ops = [mop for mop in ob.ops if mop not in sf_old_kills]

            for phi in ob.phis:
                if val_repl:
                    phi.incoming = [val_repl.get(v, v) for v in phi.incoming]

            for mop in ob.ops:
                if val_repl:
                    mop.args = [val_repl.get(a, a) for a in mop.args]

                if mop.state is not None:
                    st = mop.state
                    if sf_old_vals and any(v in sf_old_vals for v in st.drops):
                        st = graph.arena.alloc(
                            FrameState,
                            st.instr, st.stack, st.pending, st.live,
                            tuple(v for v in st.drops if v not in sf_old_vals), st.callee,
                        )

                    if val_repl:
                        st = st.replaced(val_repl, graph.arena)
                    if lf_state_unbox:
                        st = _replace_state_unboxed(st, lf_state_unbox)

                    if mop in op_vr:
                        vr_m, is_post_m = op_vr[mop]
                        ap_m = (st_lidx_pend, vr_m) if (is_post_m and st_lidx_pend >= 0) else None
                        st = _replace_virtual_record_state(st, targets, vr_m, ap_m)

                    mop.state = st

            if ob.term is not None:
                if val_repl:
                    ob.term.replace_operands(val_repl)

                if isinstance(ob.term, (Leave, Raise, ForIter, Yield, Send)) and ob.term.state is not None:
                    if lf_state_unbox:
                        ob.term.state = _replace_state_unboxed(ob.term.state, lf_state_unbox)

        return True

    @staticmethod
    def _find_alloc_join(
            order: list[Block],
            b_init: Block,
            ai: AllocInstance,
            expected_cold: Block | None = None,
    ) -> tuple[
        bool,
        tuple[str, Block, int, Block, Phi, int, Op | None, tuple[Op, ...]] | None,
    ]:
        """
        Detect optional spliced-call/property/ctor join `phi(ai, Resumed)` whose cold `resumed` predecessor can be
        redirected straight to `Leave(state)`:
          - Mode `'cut'`: `p_cold` has `CheckBreaker` or `GuardType(cold_v)` inside `p_cold` (same as
            `_find_virtual_record_join`).
          - Mode `'join_leave'`: `p_cold` has only `[Resumed, (Close|Release)*]` and `b_join` starts with pure
            `(LoadLocal(state=None), Const, Null)*` followed by an op `gt` with top-level `gt.state` (`callee is None`,
            no `pending`, no reference to `ai`).
        """

        phi_uses: list[tuple[Block, Phi]] = [
            (b, phi)
            for b in order
            for phi in b.phis
            if any(v is ai for v in phi.incoming)
        ]
        if not phi_uses:
            return (expected_cold is None), None
        if len(phi_uses) > 1:
            return False, None

        b_join, join_phi = phi_uses[0]
        if not (
                len(b_join.preds) == 2 and b_init in b_join.preds and
                isinstance(b_init.term, Jump) and b_init.term.target is b_join
        ):
            return False, None

        hot_idx = b_join.preds.index(b_init)
        cold_idx = 1 - hot_idx
        p_cold = b_join.preds[cold_idx]
        cold_v = join_phi.incoming[cold_idx]
        if expected_cold is not None and p_cold is not expected_cold:
            return False, None

        if not (
                join_phi.incoming[hot_idx] is ai and
                isinstance(cold_v, Resumed) and
                isinstance(p_cold.term, Jump) and p_cold.term.target is b_join and
                len(p_cold.ops) >= 1 and p_cold.ops[0] is cold_v and
                not any(v is join_phi for b in order for p in b.phis for v in p.incoming)
        ):
            return False, None

        # Mode 1: cut inside `p_cold` at `CheckBreaker` or `GuardType(cold_v)`.
        cut_idx = -1
        for k_c in range(1, len(p_cold.ops)):
            cop = p_cold.ops[k_c]
            if isinstance(cop, CheckBreaker) or (isinstance(cop, GuardType) and cop.args[0] is cold_v):
                if (
                        cop.state is not None and
                        not any(v is ai for v in cop.state.values()) and
                        all(
                            isinstance(tail_op, (CheckBreaker, GuardNoFrameObject)) or
                            (isinstance(tail_op, GuardType) and tail_op.args[0] is cold_v)
                            for tail_op in p_cold.ops[k_c:]
                        )
                ):
                    cut_idx = k_c
                break

            if not (isinstance(cop, Close) or (isinstance(cop, Release) and not cop.observed)):
                break

        if cut_idx >= 1:
            return True, ('cut', b_join, hot_idx, p_cold, join_phi, cut_idx, None, ())

        # Mode 2: `p_cold` has only `[Resumed, (Close|Release)*]` and `b_join` starts with pure prefix + leaving op.
        if all(
                isinstance(cop, Close) or (isinstance(cop, Release) and not cop.observed)
                for cop in p_cold.ops[1:]
        ):
            prefix: list[Op] = []
            gt: Op | None = None
            for op in b_join.ops:
                if (isinstance(op, LoadLocal) and op.state is None) or isinstance(op, (Const, Null)):
                    prefix.append(op)
                    continue
                if op.state is not None:
                    gt = op
                break

            if (
                    gt is not None and gt.state is not None and
                    gt.state.callee is None and not gt.state.pending and
                    not any(v is ai for v in gt.state.values()) and
                    not any(q.incoming[cold_idx] is ai for q in b_join.phis)
            ):
                join_defs: set[Value] = set(b_join.ops)
                prefix_set: set[Value] = set(prefix)
                if all(v not in join_defs or v in prefix_set for v in gt.state.values()):
                    return True, ('join_leave', b_join, hot_idx, p_cold, join_phi, len(p_cold.ops), gt, tuple(prefix))

            # Mode 2b: `SwapLocal`/`StoreLocal` prefix in `b_join` + non-observed `Release` -> Leave.
            p_st: list[Op] = []
            rel_op: Release | None = None
            for op in b_join.ops:
                if (
                        (isinstance(op, LoadLocal) and op.state is None) or
                        isinstance(op, (Const, Null, SwapLocal, StoreLocal, Close))
                ):
                    p_st.append(op)
                    continue
                if isinstance(op, Release) and not op.observed:
                    rel_op = op
                break

            if (
                    rel_op is not None and rel_op.state is not None and
                    rel_op.state.callee is None and
                    not any(v is ai or v is join_phi for v in rel_op.state.values()) and
                    not any(q.incoming[cold_idx] is ai for q in b_join.phis)
            ):
                join_defs2: set[Value] = set(b_join.ops)
                p_st_set: set[Value] = set(p_st)
                if (
                        all(v not in join_defs2 or v in p_st_set for op_s in p_st for v in op_s.operands()) and
                        all(v not in join_defs2 or v in p_st_set for v in (*rel_op.args, *rel_op.state.values()))
                ):
                    return True, (
                        'join_leave_after_release',
                        b_join,
                        hot_idx,
                        p_cold,
                        join_phi,
                        len(p_cold.ops),
                        rel_op,
                        (*p_st, rel_op),
                    )

        return False, None

    @staticmethod
    def _try_virtualize_alloc_instance(
            graph: Graph,
            order: list[Block],
            b_def: Block,
            i_def: int,
            ai: AllocInstance,
    ) -> bool:
        """
        Scalar-replace a non-escaping `AllocInstance(cls, version)` across intra-block, spliced-call/property/ctor
        `phi(ai, Resumed)` diamonds, single-def `StoreLocal`/`SwapLocal`, and cold `FrameState`s (emitting a lazy
        `VirtualRecord(ctor=None, alloc_stores=...)` only when `ai` survives into a kept post-init `FrameState`).
        """

        if ai.args:
            return False

        cls = ai.cls
        ver = ai.version

        # Detect Shape 2 (ctor-splice init: `b_def` ends in `Branch(True, b_init, p_cold)` after pre-init guards).
        pre_init_ops_allowed = (
            Const, ConstInt, ConstFloat, ConstBool, Null,
            GuardFunction, GuardCell, GuardGlobal, GuardClassVersion, GuardType, GuardNoDict, GuardNoFrameObject,
        )
        is_shape2 = False
        b_init = b_def
        init_start = i_def + 1
        expected_cold: Block | None = None
        pre_init_ops: list[Op] = []
        if (
                isinstance(b_def.term, Branch) and isinstance(b_def.term.cond, ConstBool) and
                b_def.term.cond.value is True and
                b_def.term.then is not b_def and
                b_def.term.then.preds == [b_def] and
                b_def.term.orelse.preds == [b_def] and
                all(
                    isinstance(op, pre_init_ops_allowed) and not any(a is ai for a in op.args)
                    for op in b_def.ops[i_def + 1:]
                )
        ):
            is_shape2 = True
            pre_init_ops = list(b_def.ops[i_def + 1:])
            b_init = b_def.term.then
            init_start = 0
            expected_cold = b_def.term.orelse

        join_ok, join_info = EscapeAnalysis._find_alloc_join(order, b_init, ai, expected_cold)
        if not join_ok:
            return False

        skip_cold = join_info[3] if join_info is not None else None
        primary_targets: set[Value] = {ai}
        if join_info is not None:
            primary_targets.add(join_info[4])

        # Collect `Dup` aliases of `primary_targets`.
        dup_aliases: set[Op] = set()
        targets: set[Value] = set(primary_targets)
        while True:
            added = False
            for b in order:
                if b is skip_cold:
                    continue
                for op in b.ops:
                    if isinstance(op, Dup) and op not in dup_aliases and op.args[0] in targets:
                        dup_aliases.add(op)
                        targets.add(op)
                        added = True
            if not added:
                break

        # Determine the initialization window in `b_init`: from `init_start` through the last `StoreField`/`StoreMember`
        # on `targets` in `b_init`. Forbid any `StoreField`/`StoreMember` on `targets` outside this window.
        init_end = init_start - 1
        for j in range(init_start, len(b_init.ops)):
            op = b_init.ops[j]
            if isinstance(op, (StoreField, StoreMember)) and op.args[0] in targets:
                init_end = j

        for b in order:
            if b is skip_cold:
                continue
            for j, op in enumerate(b.ops):
                if b is b_init and init_start <= j <= init_end:
                    continue
                if isinstance(op, (StoreField, StoreMember)) and op.args[0] in targets:
                    return False

        # Validate the init window (`pre_init_ops` + `b_init.ops[init_start : init_end + 1]`).
        init_pure_ops = (
            Const, ConstInt, ConstFloat, ConstBool, Null, BoxBool, LoadLocal,
            GuardFunction, GuardCell, GuardGlobal, GuardClassVersion, GuardType, GuardNoDict,
            GuardNoFrameObject, GuardNonNull, GuardIs, GuardCFunction, GuardFieldIs,
            UnboxInt, UnboxIntIndex, UnboxFloat, UnboxNumber,
            BoolOf, BoolNot, BoolToInt, IntBinary, IntCompare, FloatBinary, FloatCompare,
            IsSame, IsNone, LoadMember,
        )
        init_rewind_clean = ai.state is not None
        pre_init_rewind: list[Op] = []
        for op in pre_init_ops:
            if op.state is not None and any(v in targets for v in op.state.values()):
                if not init_rewind_clean:
                    return False
                pre_init_rewind.append(op)

        cur_fields: dict[int, tuple[Value, str, bool, StoreField]] = {}
        cur_members: dict[tuple[int, str], tuple[Value, str]] = {}
        member_offsets: set[int] = set()
        field_stores: list[tuple[int, StoreField, Value]] = []
        checked_member_stores: list[tuple[int, StoreMember, Value]] = []
        init_rewind_ops: list[Op] = []
        init_field_loads: list[tuple[Block, int, LoadField, Value]] = []
        init_member_loads: list[tuple[Block, int, LoadMember, Value]] = []
        unwrapped_boxes: list[Op] = []
        delete_ops: set[tuple[Block, int]] = set()
        guard_types: dict[tuple[Block, int], GuardType] = {}
        const_bools: dict[tuple[Block, int], bool] = {}
        typeof_ops: dict[tuple[Block, int], Op] = {}
        sf_old_kills: set[Op] = set()
        sf_old_strips: list[tuple[Op, StoreField]] = []
        sf_old_vals: set[StoreField] = set()

        for j in range(init_start, init_end + 1):
            op = b_init.ops[j]
            if op in dup_aliases:
                continue
            if any(a in targets for a in op.args):
                if (
                        isinstance(op, StoreField) and op.args[0] in targets and
                        (not ver or not op.version or op.version == ver)
                ):
                    if op.offset in member_offsets:
                        return False
                    val = op.args[1]
                    if isinstance(val, (BoxFloat, BoxInt, BoxBool)):
                        fv: Value = val.args[0]
                        unwrapped_boxes.append(val)
                    elif (
                            isinstance(val, Null) or
                            (isinstance(val, _VIRTUAL_OPS) and not isinstance(val, VirtualRecord))
                    ):
                        return False
                    elif isinstance(val, VirtualRecord) and val.owned_mask:
                        return False
                    else:
                        fv = val

                    if op.keeps:
                        for ob in order:
                            if ob is skip_cold:
                                continue
                            if any(v is op for phi in ob.phis for v in phi.incoming):
                                return False
                            for mop in ob.ops:
                                if mop is op:
                                    continue
                                if any(a is op for a in mop.args):
                                    if isinstance(mop, Close) and mop.args[0] is op:
                                        sf_old_kills.add(mop)
                                    elif isinstance(mop, Release) and not mop.observed:
                                        if mop.state is not None and any(v is op for v in mop.state.values()):
                                            return False
                                        if mop.args[0] is op:
                                            sf_old_kills.add(mop)
                                        else:
                                            sf_old_strips.append((mop, op))
                                    else:
                                        return False
                                if mop.state is not None and (
                                        any(e.value is op for e in mop.state.stack) or
                                        any(v is op for _, v in mop.state.pending) or
                                        any(v is op for _, v in mop.state.live) or
                                        (
                                            mop.state.callee is not None and
                                            any(v is op for v in mop.state.callee.values())
                                        )
                                ):
                                    return False
                            if ob.term is not None and any(v is op for v in ob.term.operands()):
                                return False
                        sf_old_vals.add(op)

                    cur_fields[op.offset] = (fv, op.attr, op.slot, op)
                    field_stores.append((j, op, fv))
                    continue

                if isinstance(op, StoreMember) and op.args[0] in targets:
                    if op.offset in cur_fields:
                        return False
                    mv = op.args[1]
                    if isinstance(mv, _VIRTUAL_OPS):
                        return False
                    m_infallible = (not op.checked) or op.kind in ('i64', 'f64', 'bool')
                    if not m_infallible and (bounds := _MEMBER_INT_BOUNDS.get(op.kind)) is not None:
                        m_infallible = (
                            (isinstance(mv, ConstInt) and bounds[0] <= mv.value <= bounds[1]) or
                            (isinstance(mv, LoadMember) and mv.kind == op.kind)
                        )
                    if not m_infallible:
                        if op.kind not in _MEMBER_INT_BOUNDS or not init_rewind_clean:
                            return False
                        checked_member_stores.append((j, op, mv))
                    cur_members[(op.offset, op.kind)] = (mv, op.attr)
                    member_offsets.add(op.offset)
                    delete_ops.add((b_init, j))
                    continue

                if (
                        isinstance(op, LoadField) and op.args[0] in targets and
                        op.landing is None and not op.keys_version and not op.cold_attr and
                        op.offset in cur_fields
                ):
                    init_field_loads.append((b_init, j, op, cur_fields[op.offset][0]))
                    continue

                if (
                        isinstance(op, LoadMember) and op.args[0] in targets and
                        (op.offset, op.kind) in cur_members and
                        cur_members[(op.offset, op.kind)][0].rep is op.rep
                ):
                    init_member_loads.append((b_init, j, op, cur_members[(op.offset, op.kind)][0]))
                    delete_ops.add((b_init, j))
                    continue

                if isinstance(op, GuardType) and op.args[0] in targets and op.cls is cls:
                    guard_types[(b_init, j)] = op
                    continue

                if isinstance(op, GuardNoDict) and op.args[0] in targets and cls.__dictoffset__ == 0:
                    delete_ops.add((b_init, j))
                    continue

                if isinstance(op, IsNone) and op.args[0] in targets:
                    const_bools[(b_init, j)] = False
                    continue

                if isinstance(op, IsSame):
                    const_bools[(b_init, j)] = (op.args[0] in targets and op.args[1] in targets)
                    continue

                if isinstance(op, TypeOf) and op.args[0] in targets:
                    typeof_ops[(b_init, j)] = op
                    continue

                if (
                        isinstance(op, (IsInstance, IsInstanceKnown)) and op.args[0] in targets and
                        isinstance(op.args[1], Const) and type(op.args[1].obj) is type
                ):
                    const_bools[(b_init, j)] = issubclass(cls, op.args[1].obj)
                    continue

                return False

            # Non-target op inside the init window.
            is_clean_op = (
                isinstance(op, init_pure_ops) and
                (
                    op.rep is not Rep.REF or
                    isinstance(op, (Const, Null, BoxBool)) or
                    (isinstance(op, LoadLocal) and op.state is None)
                )
            )
            if not is_clean_op:
                init_rewind_clean = False
            if op.state is not None and any(v in targets for v in op.state.values()):
                if not init_rewind_clean:
                    return False
                init_rewind_ops.append(op)

        if checked_member_stores and not init_rewind_clean:
            return False

        # Build canonical store layout `(offset, kind, attr)` and value list for optional `VirtualRecord(ctor=None)`.
        store_items: list[tuple[int, str, str, Value, StoreField | None]] = []
        for off, (fv, attr, _, sf_op) in cur_fields.items():
            store_items.append((off, 'obj', attr, fv, sf_op))
        for (off, kind), (mv, attr) in cur_members.items():
            store_items.append((off, kind, attr, mv, None))
        store_items.sort(key=lambda it: it[0])

        # Determine owned_mask / stolen REF fields vs borrowed REF fields.
        def_block: dict[Value, Block] = {}
        for b in order:
            for phi in b.phis:
                def_block[phi] = b
            for op in b.ops:
                def_block[op] = b

        def _reach_until_redef(start: Block | None) -> set[Block]:
            seen_r: set[Block] = set()
            if b_init.term is None:
                return seen_r
            rw = list(b_init.term.successors())
            while rw:
                nb = rw.pop()
                if nb is start or nb is skip_cold or nb in seen_r:
                    continue
                seen_r.add(nb)
                if nb.term is not None:
                    rw.extend(nb.term.successors())
            return seen_r

        owned_mask = 0
        stolen_list: list[Value] = []
        stolen_set: set[Value] = set()
        stolen_closes: set[tuple[Block, int]] = set()
        stolen_release_strip: dict[tuple[Block, int], list[Value]] = {}
        has_borrowed_ref_fields = False
        # Track `StoreField`s whose `owned` ref was NOT stolen into `vr` (only when `op.args[1]` was unwrapped Box*).
        owned_box_stores: list[StoreField] = []
        for _, sf_op, _fv in field_stores:
            if sf_op.owned and isinstance(sf_op.args[1], (BoxFloat, BoxInt, BoxBool)):
                owned_box_stores.append(sf_op)

        # Reject if two different offsets store the exact same `owned=True` StoreField value or if an overwritten
        # `StoreField` had `owned=True` (handle non-final `StoreField`s cleanly).
        final_sf_ops = {sf_op for _, _, _, _, sf_op in store_items if sf_op is not None}
        for _, sf_op, _ in field_stores:
            if (
                    sf_op not in final_sf_ops and sf_op.owned and
                    not isinstance(sf_op.args[1], (Const, BoxFloat, BoxInt, BoxBool))
            ):
                return False

        for k_f, (_, kind, _, a, sf_opt) in enumerate(store_items):
            if kind != 'obj':
                continue
            if a.rep in (Rep.FLOAT, Rep.INT, Rep.BOOL) or isinstance(a, (Const, VirtualRecord)):
                continue
            if a.rep is not Rep.REF or sf_opt is None:
                return False

            if sf_opt.owned:
                if a in stolen_set:
                    return False
                owned_mask |= 1 << k_f
                stolen_list.append(a)
                stolen_set.add(a)
                continue

            # Try to steal a `Close(a)` / non-observed `Release(a)` right after `init_end` in `b_init`.
            can_steal = False
            if a not in stolen_set:
                k_close = -1
                for m in range(init_end + 1, len(b_init.ops)):
                    mid_m = b_init.ops[m]
                    if isinstance(mid_m, Close) and mid_m.args[0] is a:
                        k_close = m
                        break
                    if (
                            isinstance(mid_m, Release) and not mid_m.observed and
                            mid_m.args[0] is a and
                            (mid_m.state is None or not any(sv is a for sv in mid_m.state.values()))
                    ):
                        k_close = m
                        break
                    # Don't cross an op that leaves without dropping `a` (unless `a` is in its drops).
                    if mid_m.LEAVES and (mid_m.state is None or not any(sv is a for sv in mid_m.state.drops)):
                        break

                if k_close > init_end:
                    close_op = b_init.ops[k_close]
                    bad_use = any(v is a for b in order if b is not skip_cold for p in b.phis for v in p.incoming)
                    if not bad_use:
                        reach_a = _reach_until_redef(def_block.get(a))
                        for b in order:
                            if b is skip_cold:
                                continue
                            for j, op in enumerate(b.ops):
                                if op is close_op:
                                    continue
                                if isinstance(op, Close) and op.args[0] is a:
                                    bad_use = True
                                    break
                                if isinstance(op, Release) and op.args[0] is a:
                                    bad_use = True
                                    break
                                if b is b_init and j > k_close and any(v is a for v in op.operands()):
                                    bad_use = True
                                    break
                                if b in reach_a and b is not b_init and any(v is a for v in op.operands()):
                                    bad_use = True
                                    break
                            if bad_use:
                                break
                            if b.term is not None and any(v is a for v in b.term.operands()):
                                if b is b_init or b in reach_a or isinstance(b.term, Return):
                                    bad_use = True
                                    break

                    if not bad_use:
                        can_steal = True
                        owned_mask |= 1 << k_f
                        stolen_list.append(a)
                        stolen_set.add(a)
                        stolen_closes.add((b_init, k_close))
                        for m in range(init_end + 1, k_close):
                            mid_m = b_init.ops[m]
                            if isinstance(mid_m, Release) and not mid_m.observed and any(
                                    ra is a for ra in mid_m.args[1:]
                            ):
                                stolen_release_strip.setdefault((b_init, m), []).append(a)

            if not can_steal:
                has_borrowed_ref_fields = True

        # Optional single-def `StoreLocal`/`SwapLocal` local tracking (e.g. `s = c.sym; return s.type + s.id`).
        allowed_st_blocks = {b_init, join_info[1]} if join_info is not None else {b_init}
        pre_st: tuple[Block, int, int, Op] | None = None
        for b in order:
            if b is skip_cold or b not in allowed_st_blocks:
                continue
            for j, op in enumerate(b.ops):
                if b is b_init and j <= init_end:
                    continue
                if isinstance(op, (StoreLocal, SwapLocal)) and op.args[0] in primary_targets:
                    if pre_st is None:
                        pre_st = (b, j, op.index, op)

        loop_info_for_def: tuple[Block, set[Block]] | None = None
        # Loop-exit materialization info when `_loop_exits_ok` rejects post-loop calls/reuses:
        # `(lhdr, lbody, pre_lbody, post_in_loop, dom_cold_leaves, exit_edges, inv_items, phi_items)`
        lem_info: tuple[
            Block,
            set[Block],
            set[Block],
            set[Block],
            set[Block],
            list[tuple[Block, Block, bool]],
            list[bool],
            list[int],
        ] | None = None
        exit_back_edges: list[BackEdge] = []
        if pre_st is not None and isinstance(pre_st[3], SwapLocal):
            idom_r = dominators(order)
            idx_r = {b: k for k, b in enumerate(order)}
            loops_by_hdr_rec: dict[Block, set[Block]] = {}
            for b in order:
                for s in b.successors():
                    if s in idx_r and dominates(idom_r, s, b):
                        lbody = loops_by_hdr_rec.setdefault(s, {s})
                        lw = [b]
                        while lw:
                            at = lw.pop()
                            if at in lbody:
                                continue
                            lbody.add(at)
                            lw.extend(p for p in at.preds if p in idx_r)

            best_loop: tuple[Block, set[Block]] | None = None
            for s, lbody in loops_by_hdr_rec.items():
                if b_def in lbody and b_init in lbody and pre_st[0] in lbody and pre_st[0] is not s:
                    if best_loop is None or len(lbody) < len(best_loop[1]):
                        best_loop = (s, lbody)

            if best_loop is not None:
                lhdr, lbody = best_loop
                hdr_ok = (
                    (
                        isinstance(lhdr.term, ForIter) and lhdr.term.state.callee is None and
                        len(lhdr.term.state.stack) >= 2 and
                        isinstance(
                            lhdr.term.state.stack[-2].value,
                            (
                                VirtualSeqIter,
                                VirtualRangeIter,
                                VirtualTupleIter,
                                VirtualEnumIter,
                                VirtualDictIter,
                                VirtualSetIter,
                            ),
                        )
                    ) or (
                        isinstance(lhdr.term, Branch) and all(is_non_clobbering(o) for o in lhdr.ops)
                    )
                )
                if hdr_ok:
                    exits: set[Block] = set()
                    ew = [s for lb in lbody if lb.term is not None for s in lb.term.successors() if s not in lbody]
                    while ew:
                        eb = ew.pop()
                        if eb in exits or eb in lbody:
                            continue
                        exits.add(eb)
                        if eb.term is not None:
                            ew.extend(eb.term.successors())
                    ex_bes = _loop_exits_ok(
                        graph, order, exits, pre_st[0], pre_st[2],
                        skip_blks=({skip_cold} if skip_cold is not None else None),
                        skip_swap=pre_st[3] if isinstance(pre_st[3], SwapLocal) else None,
                    )
                    if ex_bes is not None:
                        loop_info_for_def = best_loop
                        exit_back_edges = ex_bes
                    elif (
                            join_info is None and not graph.observed and graph.decoded is not None and
                            not stolen_list and lhdr is not order[0] and
                            graph.argcount <= pre_st[2] < graph.nlocalsplus and
                            _is_nofin_noweakref_cls(cls) and
                            _local_stores_nofin(_blocks_reaching(lhdr, lbody), pre_st[2]) and
                            len(store_items) <= 32 and
                            all(kind != 'obj' or (sf_opt is not None and sf_opt.slot)
                                for _, kind, _, _, sf_opt in store_items) and
                            all(dominates(idom_r, lhdr, lb) for lb in lbody) and
                            all(p in lbody for lb in lbody if lb is not lhdr for p in lb.preds)
                    ):
                        lem_b_st = pre_st[0]
                        entry_preds = [p for p in lhdr.preds if p not in lbody]
                        back_preds = [p for p in lhdr.preds if p in lbody]
                        if entry_preds and back_preds:
                            reach_st: set[Block] = set()
                            rw = (
                                [s for s in lem_b_st.term.successors() if s in lbody and s is not lhdr]
                                if lem_b_st.term is not None
                                else []
                            )
                            lem_ok = True
                            while rw:
                                rb = rw.pop()
                                if rb is lem_b_st:
                                    lem_ok = False
                                    break
                                if rb in reach_st:
                                    continue
                                reach_st.add(rb)
                                if rb.term is not None:
                                    for rs in rb.term.successors():
                                        if rs in lbody and rs is not lhdr and rs not in reach_st:
                                            rw.append(rs)
                            post_in_loop = {rb for rb in reach_st if dominates(idom_r, lem_b_st, rb)}
                            if lem_ok and reach_st == post_in_loop:
                                pre_lbody = lbody - {lem_b_st} - post_in_loop
                                inv_items: list[bool] = []
                                phi_items: list[int] = []
                                for k_si, (_, _, _, a_si, _) in enumerate(store_items):
                                    if isinstance(a_si, (Const, Null, ConstInt, ConstFloat, ConstBool)):
                                        inv_items.append(True)
                                    else:
                                        da_si = def_block.get(a_si)
                                        if da_si is not None and da_si not in lbody and dominates(idom_r, da_si, lhdr):
                                            if a_si.rep is Rep.REF and isinstance(a_si, VirtualRecord):
                                                lem_ok = False
                                                break
                                            inv_items.append(True)
                                        elif (
                                                a_si.rep in (Rep.INT, Rep.FLOAT, Rep.BOOL) and
                                                da_si is not None and
                                                (da_si is lem_b_st or dominates(idom_r, da_si, lem_b_st))
                                        ):
                                            inv_items.append(False)
                                            phi_items.append(k_si)
                                        else:
                                            lem_ok = False
                                            break
                                dom_cold_leaves: set[Block] = set()
                                pre_cold_leaves: set[Block] = set()
                                lem_exit_edges: list[tuple[Block, Block, bool]] = []
                                if lem_ok:
                                    post_set_lem = {lem_b_st} | post_in_loop
                                    for lb in lbody:
                                        lterm = lb.term
                                        if lterm is None:
                                            continue
                                        if not (
                                                isinstance(lterm, (Jump, Branch, Return, Leave)) or
                                                (lb is lhdr and isinstance(lterm, ForIter))
                                        ):
                                            lem_ok = False
                                            break
                                        if isinstance(lterm, Branch) and lterm.then is lterm.orelse:
                                            lem_ok = False
                                            break
                                        is_post_lb = lb in post_set_lem
                                        for eb in lterm.successors():
                                            if eb in lbody:
                                                continue
                                            if (
                                                    is_post_lb and dominates(idom_r, lem_b_st, eb) and
                                                    isinstance(eb.term, Leave) and
                                                    all(p in post_set_lem for p in eb.preds)
                                            ):
                                                dom_cold_leaves.add(eb)
                                            elif (
                                                    not is_post_lb and
                                                    isinstance(eb.term, Leave) and
                                                    eb.term.state is not None and
                                                    eb.term.state.callee is None and
                                                    all(p in pre_lbody for p in eb.preds) and
                                                    all(
                                                        isinstance(o, (Resumed, Release, Close, MaterializeLocal))
                                                        for o in eb.ops
                                                    )
                                            ):
                                                pre_cold_leaves.add(eb)
                                            else:
                                                lem_exit_edges.append((lb, eb, is_post_lb))
                                if lem_ok:
                                    lem_info = (
                                        lhdr,
                                        lbody,
                                        pre_lbody | pre_cold_leaves,
                                        post_in_loop,
                                        dom_cold_leaves,
                                        lem_exit_edges,
                                        inv_items,
                                        phi_items,
                                    )
                                    loop_info_for_def = best_loop

        local_load_aliases: set[Op] = set()
        post_resumed_redirects: list[tuple[Block, Block, int, int]] = []
        dom_multi_post: set[Block] | None = None
        if pre_st is not None:
            ps_blk, _, ps_idx, ps_op = pre_st
            if graph.argcount <= ps_idx < graph.nlocalsplus:
                if lem_info is not None:
                    ps_post = lem_info[3] | lem_info[4]
                    loops_back = False
                    ps_rel: set[Block] | None = (lem_info[1] | lem_info[2] | lem_info[4]) - (
                        {skip_cold} if skip_cold is not None else set()
                    )
                else:
                    ps_stop = loop_info_for_def[0] if loop_info_for_def is not None else None
                    ps_post = set()
                    pw = list(ps_blk.term.successors()) if ps_blk.term is not None else []
                    loops_back = False
                    while pw:
                        nb = pw.pop()
                        if nb is ps_stop:
                            continue
                        if nb is b_def or nb is b_init or nb is ps_blk:
                            loops_back = True
                            break
                        if nb in ps_post:
                            continue
                        ps_post.add(nb)
                        if nb.term is not None:
                            pw.extend(nb.term.successors())

                    ps_rel = (
                        _local_relevant_blocks(
                            order,
                            ps_blk,
                            ps_post,
                            {skip_cold} if skip_cold is not None else set(),
                            is_loop=loop_info_for_def is not None,
                        )
                        if not loops_back
                        else None
                    )
                other_write = ps_rel is None
                if ps_rel is not None:
                    for b in ps_rel:
                        for op in b.ops:
                            if op is ps_op:
                                continue
                            if isinstance(op, (StoreLocal, SwapLocal, MaterializeLocal)) and op.index == ps_idx:
                                other_write = True
                                break
                            if isinstance(op, Generic) and op.instr.opinfo.name in _LOCAL_TOUCH_GENERICS:
                                other_write = True
                                break
                        if other_write:
                            break

                if other_write and lem_info is not None:
                    lem_info = None
                    loop_info_for_def = None

                if other_write and not stolen_list and isinstance(ps_op, SwapLocal):
                    dm_res = _dominated_multi_store_ok(
                        graph,
                        order,
                        ps_blk,
                        ps_op,
                        ps_idx,
                        {skip_cold} if skip_cold is not None else set(),
                    )
                    if dm_res is not None:
                        dom_multi_post, exit_back_edges = dm_res
                        ps_post = dom_multi_post
                        other_write = False
                        loops_back = False

                if not other_write:
                    if not loops_back:
                        has_ll = any(
                            isinstance(op, LoadLocal) and op.index == ps_idx
                            for pb in ps_post for op in pb.ops
                        )
                        if has_ll:
                            redir_ok = True
                            resumed_blks: set[Block] = set()
                            for pb in ps_post:
                                if any(isinstance(op, Resumed) for op in pb.ops):
                                    cut_i = -1
                                    if (
                                            len(pb.ops) >= 2 and isinstance(pb.ops[0], Resumed) and
                                            isinstance(pb.term, Jump) and len(pb.term.target.preds) == 2 and
                                            pb in pb.term.target.preds
                                    ):
                                        res_v = pb.ops[0]
                                        for k_c in range(1, len(pb.ops)):
                                            cop = pb.ops[k_c]
                                            if (
                                                    isinstance(cop, (CheckBreaker, GuardNoFrameObject)) or
                                                    (
                                                        isinstance(cop, (GuardType, UnboxInt, UnboxFloat, BoolOf)) and
                                                        cop.args[0] is res_v
                                                    )
                                            ):
                                                if (
                                                        cop.state is not None and
                                                        not any(v in targets for v in cop.state.values()) and
                                                        not any(e.local == ps_idx for e in cop.state.stack)
                                                ):
                                                    cut_i = k_c
                                                break
                                            if not (
                                                    isinstance(cop, Close) or
                                                    (isinstance(cop, Release) and not cop.observed)
                                            ):
                                                break
                                        if (
                                                cut_i < 1 and
                                                all(
                                                    (
                                                        isinstance(cop, Close) or
                                                        (isinstance(cop, Release) and not cop.observed)
                                                    ) and not any(v in targets for v in cop.operands())
                                                    for cop in pb.ops[1:]
                                                ) and
                                                isinstance(pb.ops[-1], Release) and not pb.ops[-1].observed and
                                                pb.ops[-1].state is not None and
                                                not any(v in targets for v in pb.ops[-1].state.values()) and
                                                not any(e.local == ps_idx for e in pb.ops[-1].state.stack) and
                                                any(
                                                    isinstance(cop, (Close, Release)) and cop.args[0] is res_v
                                                    for cop in pb.ops[1:]
                                                ) and
                                                not any(v is res_v for phi in pb.term.target.phis for v in phi.incoming)
                                        ):
                                            cut_i = len(pb.ops)
                                    if cut_i < 1:
                                        redir_ok = False
                                        break
                                    jb = ta.cast(Jump, pb.term).target
                                    h_idx = 1 - jb.preds.index(pb)
                                    post_resumed_redirects.append((pb, jb, h_idx, cut_i))
                                    resumed_blks.add(pb)

                            if redir_ok:
                                for pb in ps_post:
                                    if pb in resumed_blks:
                                        continue
                                    for op in pb.ops:
                                        if isinstance(op, LoadLocal) and op.index == ps_idx:
                                            local_load_aliases.add(op)
                                            targets.add(op)

                                while True:
                                    added = False
                                    for b in order:
                                        if b is skip_cold or b in resumed_blks:
                                            continue
                                        for op in b.ops:
                                            if isinstance(op, Dup) and op not in dup_aliases and op.args[0] in targets:
                                                dup_aliases.add(op)
                                                targets.add(op)
                                                added = True
                                    if not added:
                                        break

        extra_skip_cold: set[Block] = {rb for rb, _, _, _ in post_resumed_redirects}

        # Scan all post-init uses of `targets` across all reachable blocks.
        real_kills: set[tuple[Block, int]] = set()
        alias_kills: set[tuple[Block, int]] = set()
        release_strip: set[tuple[Block, int]] = set()
        field_loads: list[tuple[Block, int, LoadField, Value]] = list(init_field_loads)
        member_loads: list[tuple[Block, int, LoadMember, Value]] = list(init_member_loads)
        state_ops: set[tuple[Block, int]] = set()
        state_back_edges: list[BackEdge] = []
        state_leave_blocks: set[Block] = set()
        outer_vrs: list[VirtualRecord | VirtualTuple] = []
        store_local: tuple[Block, int, int, Op, tuple[Block, int] | None] | None = None
        needs_vr = False

        for b in order:
            if b is skip_cold or b in extra_skip_cold:
                continue
            for phi in b.phis:
                if join_info is not None and phi is join_info[4]:
                    continue
                if any(v in targets for v in phi.incoming):
                    return False

            for j, op in enumerate(b.ops):
                if b is b_def and j <= i_def:
                    continue
                if is_shape2 and b is b_def and j > i_def:
                    continue
                if b is b_init and init_start <= j <= init_end:
                    continue
                if (b, j) in stolen_closes:
                    continue
                if op in dup_aliases or op in local_load_aliases:
                    continue

                if any(a in targets for a in op.args):
                    if isinstance(op, Close) and op.args[0] in targets:
                        if op.args[0] in dup_aliases:
                            alias_kills.add((b, j))
                        elif op.args[0] in primary_targets:
                            real_kills.add((b, j))
                        else:
                            return False
                        continue

                    if isinstance(op, Release) and not op.observed:
                        if op.args[0] in dup_aliases:
                            alias_kills.add((b, j))
                            continue
                        if op.args[0] in targets:
                            if op.state is not None and any(v in targets for v in op.state.values()):
                                return False
                            if any(a in targets for a in op.args[1:]):
                                return False
                            if op.args[0] in primary_targets:
                                real_kills.add((b, j))
                            else:
                                return False
                            continue
                        if op.state is not None and any(v in targets for v in op.state.values()):
                            if (
                                    any(_state_has_ctor_inst(op.state, t) for t in targets) or
                                    not _is_cold_state_op(op) or
                                    (stolen_list and any(a in primary_targets for a in op.args[1:]))
                            ):
                                return False
                            state_ops.add((b, j))
                            needs_vr = True
                        release_strip.add((b, j))
                        continue

                    if (
                            isinstance(op, (StoreLocal, SwapLocal)) and op.args[0] in primary_targets and
                            store_local is None and pre_st is not None and op is pre_st[3] and
                            (op.state is None or not any(v in targets for v in op.state.values()))
                    ):
                        swap_kill: tuple[Block, int] | None = None
                        if isinstance(op, SwapLocal):
                            bad_swap = any(
                                v is op for sb in order if sb is not skip_cold
                                for sp in sb.phis for v in sp.incoming
                            )
                            if not bad_swap:
                                for sb in order:
                                    if sb is skip_cold:
                                        continue
                                    for sj, sop in enumerate(sb.ops):
                                        if sop is op:
                                            continue
                                        if any(v is op for v in sop.operands()):
                                            if swap_kill is None and _is_single_kill(sop, op):
                                                swap_kill = (sb, sj)
                                            else:
                                                bad_swap = True
                                                break
                                    if bad_swap or (sb.term is not None and any(v is op for v in sb.term.operands())):
                                        bad_swap = True
                                        break
                            if bad_swap:
                                return False
                        store_local = (b, j, op.index, op, swap_kill)
                        continue

                    if isinstance(op, GuardType) and op.args[0] in targets and op.cls is cls:
                        guard_types[(b, j)] = op
                        if ver and op.version != ver and op.state is not None and any(
                                v in targets for v in op.state.values()
                        ):
                            if any(_state_has_ctor_inst(op.state, t) for t in targets):
                                return False
                            state_ops.add((b, j))
                            needs_vr = True
                        continue

                    if isinstance(op, GuardNoDict) and op.args[0] in targets and cls.__dictoffset__ == 0:
                        delete_ops.add((b, j))
                        continue

                    if isinstance(op, IsNone) and op.args[0] in targets:
                        const_bools[(b, j)] = False
                        continue

                    if isinstance(op, IsSame):
                        const_bools[(b, j)] = (op.args[0] in targets and op.args[1] in targets)
                        continue

                    if isinstance(op, TypeOf) and op.args[0] in targets:
                        typeof_ops[(b, j)] = op
                        continue

                    if (
                            isinstance(op, (IsInstance, IsInstanceKnown)) and op.args[0] in targets and
                            isinstance(op.args[1], Const) and type(op.args[1].obj) is type
                    ):
                        const_bools[(b, j)] = issubclass(cls, op.args[1].obj)
                        continue

                    if (
                            isinstance(op, LoadMember) and op.args[0] in targets and
                            (op.offset, op.kind) in cur_members and
                            cur_members[(op.offset, op.kind)][0].rep is op.rep
                    ):
                        member_loads.append((b, j, op, cur_members[(op.offset, op.kind)][0]))
                        delete_ops.add((b, j))
                        continue

                    if (
                            isinstance(op, LoadField) and op.args[0] in targets and
                            op.landing is None and not op.keys_version and not op.cold_attr and
                            op.offset in cur_fields
                    ):
                        field_loads.append((b, j, op, cur_fields[op.offset][0]))
                        continue

                    if (
                            not owned_mask and store_local is None and
                            ((isinstance(op, VirtualRecord) and op.args[0] not in targets) or
                             isinstance(op, VirtualTuple))
                    ):
                        outer_vrs.append(op)
                        needs_vr = True
                        continue

                    return False

                if op.state is not None and any(v in targets for v in op.state.values()):
                    if any(_state_has_ctor_inst(op.state, t) for t in targets):
                        return False
                    if isinstance(op, BackEdge):
                        if stolen_list:
                            return False
                        state_back_edges.append(op)
                        state_ops.add((b, j))
                        needs_vr = True
                    elif _is_cold_state_op(op):
                        state_ops.add((b, j))
                        needs_vr = True
                    else:
                        return False

            term = b.term
            if term is not None and any(v in targets for v in term.operands()):
                if isinstance(term, Leave) and term.state is not None:
                    if any(_state_has_ctor_inst(term.state, t) for t in targets):
                        return False
                    state_leave_blocks.add(b)
                    needs_vr = True
                else:
                    return False

        if store_local is None and not real_kills:
            return False

        # Validate `store_local` post-store safety (same rules as `_try_virtualize_record`).
        post_blocks: set[Block] = set()
        loop_back_edges: list[BackEdge] = []
        safe_pending_calls: set[Op] = set()
        crossed_check_breaker = False
        pending_call_ok = False
        if store_local is not None:
            b_st, i_st, local_idx, st_op, swap_kill_loc = store_local
            if not (graph.argcount <= local_idx < graph.nlocalsplus):
                return False
            if swap_kill_loc is not None:
                delete_ops.add(swap_kill_loc)

            reach_nofin_blks = (
                _blocks_reaching(lem_info[0], lem_info[1])
                if lem_info is not None
                else (
                    _blocks_reaching(loop_info_for_def[0], loop_info_for_def[1])
                    if loop_info_for_def is not None
                    else _blocks_reaching(b_st)
                )
            )
            pending_call_ok = (
                not graph.observed and not stolen_list and
                _is_nofin_noweakref_cls(cls) and _local_stores_nofin(reach_nofin_blks, local_idx)
            )
            st_skip = extra_skip_cold | ({skip_cold} if skip_cold is not None else set())
            if dom_multi_post is not None:
                if stolen_list:
                    return False
                dm_res2 = _dominated_multi_store_ok(graph, order, b_st, st_op, local_idx, st_skip)
                if dm_res2 is None:
                    return False
                post_blocks, exit_back_edges = dm_res2
                st_rel: set[Block] | None = {b_st} | post_blocks
            elif lem_info is not None:
                lem_lhdr, lem_lbody, lem_pre_lbody, lem_post_in, lem_cold_leaves, lem_exits, _, _ = lem_info
                lem_back_preds = {p for p in lem_lhdr.preds if p in lem_lbody}
                if any(
                        rb in lem_back_preds or any(lb is rb for lb, _, _ in lem_exits)
                        for rb, _, _, _ in post_resumed_redirects
                ):
                    return False
                post_blocks = lem_post_in | lem_cold_leaves
                st_rel = (lem_lbody | lem_pre_lbody | lem_cold_leaves) - st_skip
            else:
                loop_stop = loop_info_for_def[0] if loop_info_for_def is not None else None
                work = list(b_st.term.successors()) if b_st.term is not None else []
                while work:
                    nb = work.pop()
                    if nb is loop_stop:
                        continue
                    if nb is b_def or nb is b_init or nb is b_st:
                        return False
                    if nb in post_blocks:
                        continue
                    post_blocks.add(nb)
                    if nb not in extra_skip_cold and nb.term is not None:
                        work.extend(nb.term.successors())

                st_rel = _local_relevant_blocks(
                    order,
                    b_st,
                    post_blocks,
                    st_skip,
                    is_loop=loop_info_for_def is not None,
                )
            loop_stop = loop_info_for_def[0] if (loop_info_for_def is not None and dom_multi_post is None) else None
            if st_rel is None:
                return False

            for b in st_rel:
                for op in b.ops:
                    if op is st_op or op in local_load_aliases:
                        continue
                    if isinstance(op, (LoadLocal, StoreLocal, SwapLocal, MaterializeLocal)) and op.index == local_idx:
                        return False
                    if isinstance(op, Generic) and op.instr.opinfo.name in _LOCAL_TOUCH_GENERICS:
                        return False
                    if op.state is not None:
                        if any(e.local == local_idx for e in op.state.stack):
                            return False
                        if lem_info is not None and (
                                any(pi == local_idx for pi, _ in op.state.pending) or
                                any(li == local_idx for li, _ in op.state.live)
                        ):
                            return False
                if isinstance(b.term, (Leave, Raise, ForIter, Yield, Send)) and b.term.state is not None:
                    if any(e.local == local_idx for e in b.term.state.stack):
                        return False
                    if lem_info is not None and (
                            any(pi == local_idx for pi, _ in b.term.state.pending) or
                            any(li == local_idx for li, _ in b.term.state.live)
                    ):
                        return False

            fl_post_set = {(fb, fj) for fb, fj, _, _ in field_loads}
            hot_dom: set[Block] = {b_st}
            if loop_info_for_def is not None and dom_multi_post is None:
                hd_lhdr, hd_lbody = loop_info_for_def
                hot_dom.add(hd_lhdr)
                hd_idom = dominators(order)
                hd_bp = [p for p in hd_lhdr.preds if p in hd_lbody]
                if hd_bp:
                    for lb in hd_lbody:
                        if all(dominates(hd_idom, lb, bp) for bp in hd_bp):
                            hot_dom.add(lb)

            def _check_post_op(blk: Block, idx: int, op: Op) -> bool:
                nonlocal needs_vr, crossed_check_breaker
                if (blk, idx) in real_kills or (blk, idx) in alias_kills or (blk, idx) in delete_ops or \
                        (blk, idx) in guard_types or (blk, idx) in const_bools or (blk, idx) in typeof_ops or \
                        op in dup_aliases or op in local_load_aliases or (blk, idx) in fl_post_set:
                    return True
                if (
                        (loop_stop is not None or dom_multi_post is not None or not stolen_list) and
                        isinstance(op, BackEdge)
                ):
                    loop_back_edges.append(op)
                    needs_vr = True
                    return True
                if isinstance(op, CheckBreaker):
                    if op.state is None or op.state.callee is not None or not pending_call_ok:
                        return False
                    crossed_check_breaker = True
                    needs_vr = True
                    return True
                if pending_call_ok and isinstance(op, (CallKnown, CallBound, Call, Leaf, Generic)):
                    ck_kind = _is_pending_safe_call(op, blk, hot_dom, targets)
                    if ck_kind is not None:
                        safe_pending_calls.add(op)
                        needs_vr = True
                        return True
                    if isinstance(op, (CallKnown, CallBound)):
                        return False
                if op.state is not None:
                    if not _is_cold_state_op(op):
                        return False
                    needs_vr = True
                if isinstance(op, Generic) or (isinstance(op, Release) and op.observed):
                    return False
                return True

            if lem_info is not None:
                lem_lhdr, _, lem_pre_lbody, _, _, _, _, _ = lem_info
                if ai.state is not None and (
                        any(e.local == local_idx for e in ai.state.stack) or
                        any(pi == local_idx for pi, _ in ai.state.pending) or
                        any(li == local_idx for li, _ in ai.state.live)
                ):
                    return False
                init_store_idxs = (
                    {j_sf for j_sf, _, _ in field_stores} |
                    {j_cm for j_cm, _, _ in checked_member_stores}
                )

                def _check_pre_op(blk: Block, idx: int, op: Op) -> bool:
                    nonlocal crossed_check_breaker
                    if blk is b_st and (
                            op is ai or idx in init_store_idxs or (blk, idx) in delete_ops or
                            (blk, idx) in alias_kills or (blk, idx) in guard_types or
                            (blk, idx) in const_bools or (blk, idx) in typeof_ops or
                            (blk, idx) in fl_post_set or op in dup_aliases or op in local_load_aliases
                    ):
                        return True
                    if isinstance(op, BackEdge):
                        loop_back_edges.append(op)
                        return True
                    if isinstance(op, CheckBreaker):
                        if op.state is None or op.state.callee is not None or not pending_call_ok:
                            return False
                        crossed_check_breaker = True
                        return True
                    if pending_call_ok and isinstance(op, (CallKnown, CallBound, Call, Leaf, Generic)):
                        ck_kind = _is_pending_safe_call(op, blk, hot_dom, targets)
                        if ck_kind is not None and not (blk is b_st and ck_kind != 'fl'):
                            safe_pending_calls.add(op)
                            return True
                        if isinstance(op, (CallKnown, CallBound)):
                            return False
                    if op.state is not None and not _is_cold_state_op(op):
                        return False
                    if isinstance(op, Generic) or (isinstance(op, Release) and op.observed):
                        return False
                    if (
                            not is_non_clobbering(op) and
                            not (
                                isinstance(op, Release) and not op.observed and
                                op.state is not None and op.state.callee is None and
                                (op.quiet or pending_call_ok)
                            )
                    ):
                        return False
                    return True

                for pb_pre in lem_pre_lbody:
                    if pb_pre in st_skip:
                        continue
                    for j_pre, op_pre in enumerate(pb_pre.ops):
                        if not _check_pre_op(pb_pre, j_pre, op_pre):
                            return False
                for j_pre in range(i_st):
                    if not _check_pre_op(b_st, j_pre, b_st.ops[j_pre]):
                        return False
                needs_vr = True

            for j in range(i_st + 1, len(b_st.ops)):
                if not _check_post_op(b_st, j, b_st.ops[j]):
                    return False
            if b_st.term is not None:
                if not isinstance(b_st.term, (Jump, Branch, Return, Leave)):
                    return False
                if isinstance(b_st.term, Leave):
                    needs_vr = True

            for pb in post_blocks:
                if pb in extra_skip_cold:
                    continue
                for j, op in enumerate(pb.ops):
                    if not _check_post_op(pb, j, op):
                        return False
                if pb.term is not None:
                    if not isinstance(pb.term, (Jump, Branch, Return, Leave)):
                        return False
                    if isinstance(pb.term, Leave):
                        needs_vr = True
            if post_resumed_redirects:
                needs_vr = True

        # Validate `TypeOf(t)` uses (and transitive `Dup`s of them) so they fold to `Const(cls)` with zero RC drift.
        typeof_set: set[Op] = set(typeof_ops.values())
        if typeof_set:
            while True:
                added_to = False
                for b in order:
                    if b is skip_cold or b in extra_skip_cold:
                        continue
                    for j, op in enumerate(b.ops):
                        if isinstance(op, Dup) and op not in typeof_set and op.args[0] in typeof_set:
                            typeof_set.add(op)
                            typeof_ops[(b, j)] = op
                            added_to = True
                if not added_to:
                    break
        typeof_kills: set[tuple[Block, int]] = set()
        typeof_rel_strip: set[tuple[Block, int]] = set()
        if typeof_set:
            for b in order:
                if b is skip_cold or b in extra_skip_cold:
                    continue
                if any(v in typeof_set for phi in b.phis for v in phi.incoming):
                    return False
                for j, op in enumerate(b.ops):
                    if op in typeof_set:
                        continue
                    if any(a in typeof_set for a in op.args):
                        if isinstance(op, Close) and op.args[0] in typeof_set:
                            typeof_kills.add((b, j))
                            continue
                        if isinstance(op, Release) and not op.observed:
                            if op.state is not None and any(v in typeof_set for v in op.state.values()):
                                return False
                            if op.args[0] in typeof_set:
                                typeof_kills.add((b, j))
                            else:
                                typeof_rel_strip.add((b, j))
                            continue
                        if not isinstance(op, (IsSame, GuardIs, GuardClassVersion)):
                            return False
                    if op.state is not None and any(v in typeof_set for v in op.state.values()):
                        if (
                                any(_state_has_ctor_inst(op.state, tv) for tv in typeof_set) or
                                any(v in typeof_set for _, v in op.state.pending) or
                                any(v in typeof_set for _, v in op.state.live)
                        ):
                            return False
                if b.term is not None and any(v in typeof_set for v in b.term.operands()):
                    if isinstance(b.term, Leave) and b.term.state is not None:
                        if (
                                any(_state_has_ctor_inst(b.term.state, tv) for tv in typeof_set) or
                                any(v in typeof_set for _, v in b.term.state.pending) or
                                any(v in typeof_set for _, v in b.term.state.live)
                        ):
                            return False
                    else:
                        return False

        # Validate `VirtualRecord(ctor=None)` requirements if cold materialization is needed.
        if needs_vr:
            if len(store_items) > 32:
                return False
            for _off, kind, _, _, sf_opt in store_items:
                if kind == 'obj' and (sf_opt is None or not sf_opt.slot):
                    return False

        # Validate borrowed (non-stolen) non-Const REF fields stay live and unclobbered across all uses/kills.
        if has_borrowed_ref_fields:
            all_use_blks = (
                {b for b, _ in real_kills} | {b for b, _ in alias_kills} | {b for b, _ in delete_ops} |
                {b for b, _ in guard_types} | {b for b, _ in const_bools} | {b for b, _ in typeof_ops} |
                {b for b, _, _, _ in field_loads} | {b for b, _, _, _ in member_loads} |
                {b for b, _ in state_ops} | {b for b, _ in release_strip} | state_leave_blocks
            )
            if outer_vrs:
                ovr_set = set(outer_vrs)
                for ob in order:
                    if any(op in ovr_set for op in ob.ops) or any(
                            v in ovr_set for op in ob.ops for v in op.operands()
                    ) or (ob.term is not None and any(v in ovr_set for v in ob.term.operands())):
                        all_use_blks.add(ob)
            if store_local is not None:
                all_use_blks.add(store_local[0])

            ref_fields = [
                a for _, kind, _, a, _ in store_items
                if (
                    kind == 'obj' and a.rep is Rep.REF and
                    not isinstance(a, (Const, VirtualRecord)) and a not in stolen_set
                )
            ]
            sk_blks = {skip_cold} if skip_cold is not None else set()
            sk_blks.update(extra_skip_cold)
            sk_swap = store_local[3] if (store_local is not None and isinstance(store_local[3], SwapLocal)) else None
            ref_kinds = [
                _classify_src_in_graph(
                    order, b_init, max(init_end, 0), fv, sk_blks, sk_swap,
                    safe_calls=safe_pending_calls if pending_call_ok else None,
                )
                for fv in ref_fields
            ]
            non_kill_use_blks = (
                {b for b, _ in delete_ops} | {b for b, _ in guard_types} | {b for b, _ in const_bools} |
                {b for b, _ in typeof_ops} | {b for b, _, _, _ in field_loads} |
                {b for b, _, _, _ in member_loads} | {b for b, _ in state_ops} |
                {b for b, _ in release_strip} | state_leave_blocks
            )
            if store_local is not None:
                non_kill_use_blks.add(store_local[0])
            real_kill_blks = {kb for kb, _ in real_kills} if store_local is None else set()
            span_stop = (
                loop_info_for_def[0]
                if (store_local is not None and loop_info_for_def is not None and dom_multi_post is None)
                else None
            )
            if store_local is not None and dom_multi_post is not None:
                dom_boundary: set[Block] = {
                    s for db in ({store_local[0]} | post_blocks)
                    if db.term is not None for s in db.term.successors()
                    if s not in ({store_local[0]} | post_blocks)
                }
            elif store_local is not None and lem_info is not None:
                dom_boundary = {eb for _, eb, _ in lem_info[5]}
            else:
                dom_boundary = set()
            span_blks: set[Block] = set()
            dead_resumed_blks: set[Block] = set()
            bw = (
                list(b_init.term.successors())
                if (b_init.term is not None and b_init not in real_kill_blks)
                else []
            )
            while bw:
                nb = bw.pop()
                if nb is span_stop or nb in dom_boundary:
                    continue
                if nb is b_def or nb is b_init:
                    return False
                if nb in span_blks or nb in dead_resumed_blks or nb is skip_cold or nb in extra_skip_cold:
                    continue
                if nb.ops and isinstance(nb.ops[0], Resumed) and nb not in non_kill_use_blks:
                    dead_resumed_blks.add(nb)
                    continue
                span_blks.add(nb)
                if nb not in real_kill_blks and nb.term is not None:
                    bw.extend(nb.term.successors())

            if not (all_use_blks <= (span_blks | dead_resumed_blks | {b_init})):
                return False

            need_pure = bool(dead_resumed_blks) or any(k != 'ssa' for k in ref_kinds)
            pending_calls_safe = (
                pending_call_ok and
                all(k == 'const' or isinstance(k, tuple) for k in ref_kinds)
            )
            if (safe_pending_calls or crossed_check_breaker) and not pending_calls_safe:
                return False
            if lem_info is not None and any(k == 'any_local' for k in ref_kinds):
                return False

            def _check_borrowed_op(mid: Op) -> bool:
                if mid in safe_pending_calls:
                    return pending_calls_safe
                if isinstance(mid, CheckBreaker) and mid.state is not None and mid.state.callee is None:
                    return pending_calls_safe
                if (
                        isinstance(mid, Release) and not mid.observed and
                        mid.state is not None and mid.state.callee is None and
                        not any(a is fv_b for fv_b in ref_fields for a in mid.args)
                ):
                    return True if mid.quiet else pending_calls_safe
                for fv_b, kind_b in zip(ref_fields, ref_kinds):
                    if op_kills_src(mid, fv_b, kind_b):
                        return False
                if need_pure and not is_non_clobbering(mid):
                    return False
                return True

            for db in dead_resumed_blks:
                if isinstance(db.term, Leave):
                    continue
                for m_d in range(1, len(db.ops)):
                    op_d = db.ops[m_d]
                    if (
                            (db, m_d) in delete_ops or (db, m_d) in alias_kills or
                            (db, m_d) in typeof_kills or isinstance(op_d, BackEdge)
                    ):
                        continue
                    if not _check_borrowed_op(op_d):
                        return False

            if lem_info is not None:
                lem_pre_b = lem_info[2]
                init_store_idxs_b = (
                    {j_sf for j_sf, _, _ in field_stores} |
                    {j_cm for j_cm, _, _ in checked_member_stores}
                )
                for pb_pre in lem_pre_b:
                    if pb_pre is skip_cold or pb_pre in extra_skip_cold:
                        continue
                    for m_pre, op_pre in enumerate(pb_pre.ops):
                        if (
                                (pb_pre, m_pre) in delete_ops or (pb_pre, m_pre) in alias_kills or
                                (pb_pre, m_pre) in typeof_kills or isinstance(op_pre, BackEdge)
                        ):
                            continue
                        if not _check_borrowed_op(op_pre):
                            return False
                for m_pre in range(init_end + 1):
                    op_pre = b_init.ops[m_pre]
                    if (
                            op_pre is ai or m_pre in init_store_idxs_b or (b_init, m_pre) in delete_ops or
                            (b_init, m_pre) in alias_kills or (b_init, m_pre) in typeof_kills or
                            isinstance(op_pre, BackEdge)
                    ):
                        continue
                    if not _check_borrowed_op(op_pre):
                        return False

            b_init_kills = [j for kb, j in real_kills if kb is b_init and j > init_end]
            b_init_has_succ_use = False
            if b_init_kills and store_local is None and b_init.term is not None:
                sw = list(b_init.term.successors())
                seen_s: set[Block] = set()
                while sw:
                    sn = sw.pop()
                    if sn in seen_s or sn is b_def or sn is b_init or sn is skip_cold or sn in extra_skip_cold:
                        continue
                    seen_s.add(sn)
                    if sn in all_use_blks:
                        b_init_has_succ_use = True
                        break
                    if sn.term is not None:
                        sw.extend(sn.term.successors())
            if b_init_kills and store_local is None and not b_init_has_succ_use and b_init not in state_leave_blocks:
                fl_set_bi = {fj for fb, fj, _, _ in field_loads if fb is b_init}
                ml_set_bi = {mj for mb, mj, _, _ in member_loads if mb is b_init}
                ovr_set_bi = set(outer_vrs)
                live_idxs_bi = [
                    j for j in range(init_end + 1, len(b_init.ops))
                    if (
                        (b_init, j) in delete_ops or (b_init, j) in guard_types or (b_init, j) in const_bools or
                        (b_init, j) in typeof_ops or (b_init, j) in state_ops or j in fl_set_bi or j in ml_set_bi or
                        b_init.ops[j] in dup_aliases or b_init.ops[j] in local_load_aliases or
                        b_init.ops[j] in ovr_set_bi
                    )
                ]
                init_limit = (max(live_idxs_bi) + 1) if live_idxs_bi else (init_end + 1)
            else:
                init_limit = len(b_init.ops)

            for m in range(init_end + 1, init_limit):
                if (
                        (b_init, m) in stolen_closes or (b_init, m) in delete_ops or (b_init, m) in alias_kills or
                        (b_init, m) in typeof_kills or
                        (store_local is not None and b_init is store_local[0] and m == store_local[1]) or
                        ((b_init, m) in real_kills and (not stolen_list or getattr(b_init.ops[m], 'quiet', False))) or
                        (
                            (loop_info_for_def is not None or dom_multi_post is not None or not stolen_list) and
                            isinstance(b_init.ops[m], BackEdge)
                        )
                ):
                    if isinstance(b_init.ops[m], BackEdge) and not stolen_list:
                        state_back_edges.append(ta.cast(BackEdge, b_init.ops[m]))
                    continue
                if not _check_borrowed_op(b_init.ops[m]):
                    return False
            if (
                    (
                        b_init_has_succ_use or b_init in state_leave_blocks or
                        not b_init_kills or store_local is not None
                    ) and
                    b_init.term is not None and not isinstance(b_init.term, (Jump, Branch, Return, Leave))
            ):
                return False

            for sb in span_blks:
                sb_kills = [j for kb, j in real_kills if kb is sb]
                sb_has_succ_use = False
                if sb_kills and store_local is None and sb.term is not None:
                    sw = list(sb.term.successors())
                    seen_s = set()
                    while sw:
                        sn = sw.pop()
                        if sn in seen_s or sn is b_def or sn is b_init or sn is skip_cold or sn in extra_skip_cold:
                            continue
                        seen_s.add(sn)
                        if sn in all_use_blks:
                            sb_has_succ_use = True
                            break
                        if sn.term is not None:
                            sw.extend(sn.term.successors())
                if sb_kills and store_local is None and not sb_has_succ_use and sb not in state_leave_blocks:
                    fl_set_sb = {fj for fb, fj, _, _ in field_loads if fb is sb}
                    ml_set_sb = {mj for mb, mj, _, _ in member_loads if mb is sb}
                    ovr_set_sb = set(outer_vrs)
                    live_idxs = [
                        j for j, sop in enumerate(sb.ops)
                        if (
                            (sb, j) in delete_ops or (sb, j) in guard_types or (sb, j) in const_bools or
                            (sb, j) in typeof_ops or (sb, j) in state_ops or j in fl_set_sb or j in ml_set_sb or
                            sop in dup_aliases or sop in local_load_aliases or sop in ovr_set_sb
                        )
                    ]
                    limit = (max(live_idxs) + 1) if live_idxs else 0
                else:
                    limit = len(sb.ops)
                for m in range(limit):
                    if (
                            (sb, m) in delete_ops or (sb, m) in alias_kills or (sb, m) in typeof_kills or
                            (store_local is not None and sb is store_local[0] and m == store_local[1]) or
                            ((sb, m) in real_kills and (not stolen_list or getattr(sb.ops[m], 'quiet', False))) or
                            (
                                (loop_info_for_def is not None or dom_multi_post is not None or not stolen_list) and
                                isinstance(sb.ops[m], BackEdge)
                            )
                    ):
                        if isinstance(sb.ops[m], BackEdge) and not stolen_list:
                            state_back_edges.append(ta.cast(BackEdge, sb.ops[m]))
                        continue
                    if not _check_borrowed_op(sb.ops[m]):
                        return False
                if sb.term is not None and not isinstance(sb.term, (Jump, Branch, Return, Leave)):
                    return False

        # Plan `LoadField` folding using the same logic as `_plan_virtual_record_field_loads`.
        fl_vals = [fv for _, _, _, fv in field_loads]
        fl_indexed = [(fb, fj, lf, idx) for idx, (fb, fj, lf, _) in enumerate(field_loads)]
        lf_plans, lf_delete_ops, lf_state_unbox, val_repl = EscapeAnalysis._plan_virtual_record_field_loads(
            order, skip_cold, fl_indexed, fl_vals,
        )
        for _, _, lm, mv in member_loads:
            while mv in val_repl:
                mv = val_repl[mv]
            val_repl[lm] = mv

        # Identify dead BoxFloat/BoxInt/BoxBool inputs that only existed to feed `ai`'s `StoreField`s.
        box_delete: set[tuple[Block, int]] = set()
        box_state_repl: dict[Value, Value] = {}
        sf_set = {sf_op for _, sf_op, _ in field_stores}
        seen_boxes: set[Value] = set()
        for bf in unwrapped_boxes:
            if bf in seen_boxes:
                continue
            seen_boxes.add(bf)
            bf_blk = def_block.get(bf)
            if bf_blk is None or bf_blk is not b_init:
                continue
            bf_idx = b_init.ops.index(bf)
            if any(b_init.ops[m].LEAVES for m in range(bf_idx + 1, init_end + 1)):
                continue
            bf_other_uses = False
            bf_kill_idx = -1
            for ob in order:
                if ob is skip_cold:
                    continue
                if any(v is bf for phi in ob.phis for v in phi.incoming):
                    bf_other_uses = True
                    break
                for j, op in enumerate(ob.ops):
                    if op is bf or op in sf_set:
                        continue
                    if any(v is bf for v in op.operands()):
                        if ob is b_init and j > bf_idx and _is_single_kill(op, bf) and bf_kill_idx < 0:
                            bf_kill_idx = j
                        else:
                            bf_other_uses = True
                            break
                if bf_other_uses or (ob.term is not None and any(v is bf for v in ob.term.operands())):
                    bf_other_uses = True
                    break
            if not bf_other_uses:
                box_delete.add((b_init, bf_idx))
                if bf_kill_idx >= 0:
                    box_delete.add((b_init, bf_kill_idx))
                box_state_repl[bf] = bf.args[0]

        # === COMMIT ===

        # 1. Redirect cold `resumed` join predecessor to `Leave` and collapse `b_join.phis`.
        if join_info is not None:
            j_mode, b_join, hot_idx, p_cold, join_phi, cut_idx, gt_join, join_prefix = join_info
            cold_idx = 1 - hot_idx
            if j_mode == 'cut':
                cb_op = p_cold.ops[cut_idx]
                p_cold.ops = p_cold.ops[:cut_idx]
                p_cold.term = graph.arena.alloc(Leave, state=check.not_none(cb_op.state))
            else:
                cold_repl: dict[Value, Value] = {q: q.incoming[cold_idx] for q in b_join.phis}
                for p_op in join_prefix:
                    cl_op = _clone_thread_op(graph, p_op, cold_repl)
                    p_cold.ops.append(cl_op)
                    cold_repl[p_op] = cl_op
                p_cold.term = graph.arena.alloc(
                    Leave,
                    state=check.not_none(check.not_none(gt_join).state).replaced(cold_repl, graph.arena),
                )
            b_join.preds = [b_init]
            for q in b_join.phis:
                if q is not join_phi:
                    val_repl[q] = q.incoming[hot_idx]
            b_join.phis = []

        for rb, jb, h_idx, cut_i in post_resumed_redirects:
            cb_r = rb.ops[cut_i] if cut_i < len(rb.ops) else rb.ops[-1]
            rb.ops = rb.ops[:cut_i]
            rb.term = graph.arena.alloc(Leave, state=check.not_none(cb_r.state))
            jb.preds = [jb.preds[h_idx]]
            for q in jb.phis:
                val_repl[q] = q.incoming[h_idx]
            jb.phis = []

        _compress_repl(val_repl)

        # 2. Rewind pre-init / during-init leaving ops to `ai.state` (unboxed-repl applied if any box was deleted).
        rewound_ai_state = (
            _replace_state_unboxed(ai.state, box_state_repl)
            if (ai.state is not None and box_state_repl)
            else ai.state
        )
        for rop in pre_init_rewind:
            rop.state = rewound_ai_state
        for rop in init_rewind_ops:
            rop.state = rewound_ai_state

        # 3. Create `Const(cls)` and `VirtualRecord(ctor=None)` if needed (for cold exits, GuardClassVersion, TypeOf).
        need_c_cls = needs_vr or bool(typeof_ops) or any(
            ver and gt.version != ver for gt in guard_types.values()
        )
        c_cls: Op | None = None
        if need_c_cls:
            c_cls = ta.cast(Op, graph.add(graph.arena.alloc(Const, obj=cls)))
            graph.pins.append(cls)

        vr: Op | None = None
        vr_hdr: Op | None = None
        ran_phi: Phi | None = None
        entry_extra_ops: list[Op] = []
        if needs_vr:
            alloc_stores = tuple((off, kind, attr) for off, kind, attr, _, _ in store_items)
            vr_vals = [val_repl.get(a, a) for _, _, _, a, _ in store_items]
            vr = ta.cast(Op, graph.add(graph.arena.alloc(
                VirtualRecord,
                ctor=None,
                alloc_stores=alloc_stores,
                owned_mask=owned_mask,
                type=cls,
                args=[check.not_none(c_cls), *vr_vals],
            )))
            if lem_info is not None:
                lem_lhdr, lem_lbody, _, lem_post_in, _, _, lem_inv_items, _ = lem_info
                lem_post_set = {check.not_none(store_local)[0]} | lem_post_in
                entry_extra_ops.append(check.not_none(c_cls))
                ex_false = ta.cast(Op, graph.add(graph.arena.alloc(ConstBool, value=False)))
                ex_true = ta.cast(Op, graph.add(graph.arena.alloc(ConstBool, value=True)))
                entry_extra_ops.extend((ex_false, ex_true))
                ran_phi = ta.cast(Phi, graph.add(graph.arena.alloc(Phi, incoming=[], rep=Rep.BOOL)))
                ran_phi.incoming = [
                    ex_false if p not in lem_lbody else (ex_true if p in lem_post_set else ran_phi)
                    for p in lem_lhdr.preds
                ]
                zero_by_rep: dict[Rep, Op] = {Rep.BOOL: ex_false}
                hdr_vals: list[Value] = []
                lem_new_phis: list[Phi] = [ran_phi]
                for k_si, a_v in enumerate(vr_vals):
                    if lem_inv_items[k_si]:
                        if (
                                isinstance(a_v, (Const, Null, ConstInt, ConstFloat, ConstBool)) and
                                def_block.get(a_v) in lem_lbody
                        ):
                            a_cl = _clone_thread_op(graph, a_v, {})
                            if isinstance(a_cl, Const):
                                graph.pins.append(a_cl.obj)
                            elif isinstance(a_cl, ConstFloat):
                                graph.pins.append(a_cl.obj)
                            entry_extra_ops.append(a_cl)
                            hdr_vals.append(a_cl)
                        else:
                            hdr_vals.append(a_v)
                    else:
                        a_rep = check.not_none(a_v.rep)
                        zc = zero_by_rep.get(a_rep)
                        if zc is None:
                            if a_rep is Rep.INT:
                                zc = ta.cast(Op, graph.add(graph.arena.alloc(ConstInt, value=0)))
                            else:
                                zf = 0.0
                                graph.pins.append(zf)
                                zc = ta.cast(Op, graph.add(graph.arena.alloc(ConstFloat, obj=zf)))
                            zero_by_rep[a_rep] = zc
                            entry_extra_ops.append(zc)
                        f_phi = ta.cast(Phi, graph.add(graph.arena.alloc(Phi, incoming=[], rep=a_rep)))
                        f_phi.incoming = [
                            zc if p not in lem_lbody else (a_v if p in lem_post_set else f_phi)
                            for p in lem_lhdr.preds
                        ]
                        lem_new_phis.append(f_phi)
                        hdr_vals.append(f_phi)
                lem_lhdr.phis.extend(lem_new_phis)
                vr_hdr = ta.cast(Op, graph.add(graph.arena.alloc(
                    VirtualRecord,
                    ctor=None,
                    alloc_stores=alloc_stores,
                    owned_mask=0,
                    type=cls,
                    args=[check.not_none(c_cls), *hdr_vals],
                )))

        typeof_state_repl: dict[Value, Value] = {}
        if typeof_ops:
            c_cls_v = check.not_none(c_cls)
            for top in typeof_ops.values():
                val_repl[top] = c_cls_v
                typeof_state_repl[top] = c_cls_v

        for rel_op, sf_old in sf_old_strips:
            rel_op.args = [a for a in rel_op.args if a is not sf_old]

        add_pend: tuple[int, Value] | None = (
            (store_local[2], check.not_none(vr)) if (store_local is not None and vr is not None) else None
        )
        add_pend_pre: tuple[int, Value] | None = (
            (store_local[2], check.not_none(vr_hdr))
            if (store_local is not None and lem_info is not None and vr_hdr is not None)
            else None
        )
        add_live_pre: tuple[int, Value] | None = (
            (store_local[2], check.not_none(ran_phi))
            if (store_local is not None and lem_info is not None and ran_phi is not None)
            else None
        )
        b_st_blk = store_local[0] if store_local is not None else None
        st_idx = store_local[1] if store_local is not None else -1
        post_ops: set[Op] = set()
        pre_ops: set[Op] = set()
        pre_term_blks: set[Block] = set()
        lem_pre_lbody_set = lem_info[2] if lem_info is not None else set()
        lem_lhdr_blk = lem_info[0] if lem_info is not None else None
        store_by_idx = {j: sf_op for j, sf_op, _ in field_stores}
        checked_by_idx = {j: (op, mv) for j, op, mv in checked_member_stores}
        owned_box_set = set(owned_box_stores)
        box_delete_vals: set[Value] = {blk_bd.ops[idx_bd] for blk_bd, idx_bd in box_delete}

        # 4. Rewrite all blocks (splitting `b_init` if `checked_member_stores` emits range guards).
        b_init_tail = b_init
        blk_tail: dict[Block, Block] = {}
        extra_new_blocks: list[Block] = []
        for b in order:
            if b is skip_cold:
                continue
            if b in extra_skip_cold:
                if lf_delete_ops or sf_old_kills:
                    b.ops = [op for op in b.ops if op not in lf_delete_ops and op not in sf_old_kills]
                continue
            in_post_block = b in post_blocks
            in_pre_block = b in lem_pre_lbody_set
            cur_blk = b
            cur_ops: list[Op] = []
            orig_term = b.term
            vr_emitted = False

            def _maybe_emit_vr(ops_out: list[Op]) -> None:
                nonlocal vr_emitted
                if vr_emitted:
                    return
                vr_emitted = True
                if vr is not None and b is b_init:
                    ops_out.append(vr)

            if b is b_init and init_end < init_start and is_shape2:
                _maybe_emit_vr(cur_ops)

            for j, op in enumerate(b.ops):
                in_post = in_post_block or (b is b_st_blk and st_idx >= 0 and j > st_idx)
                in_pre = in_pre_block or (lem_info is not None and b is b_st_blk and st_idx >= 0 and j < st_idx)
                if op is ai:
                    if c_cls is not None and lem_info is None:
                        cur_ops.append(c_cls)
                    if not is_shape2 and init_end < init_start:
                        _maybe_emit_vr(cur_ops)
                    continue

                if (
                        op in dup_aliases or op in local_load_aliases or
                        (b, j) in alias_kills or (b, j) in box_delete or
                        (b, j) in stolen_closes or (b, j) in typeof_kills or
                        op in lf_delete_ops or op in sf_old_kills
                ):
                    if b is b_init and j == init_end:
                        _maybe_emit_vr(cur_ops)
                    continue

                if b is b_init and j in checked_by_idx:
                    cm_op, cm_mv = checked_by_idx[j]
                    lo_b, hi_b = _MEMBER_INT_BOUNDS[cm_op.kind]
                    # Emit `lo_b <= mv <= hi_b` range checks, leaving to `rewound_ai_state` on overflow.
                    c_lo = ta.cast(Op, graph.add(graph.arena.alloc(ConstInt, value=lo_b)))
                    cmp_lo = ta.cast(Op, graph.add(graph.arena.alloc(IntCompare, cond='ge', args=[cm_mv, c_lo])))
                    cur_ops.extend((c_lo, cmp_lo))
                    fail_lo = graph.new_block('member_range_lo')
                    fail_lo.preds = [cur_blk]
                    fail_lo.term = graph.arena.alloc(Leave, state=check.not_none(rewound_ai_state))
                    if lem_info is not None:
                        pre_term_blks.add(fail_lo)
                    nxt_lo = graph.new_block('member_range_ok')
                    nxt_lo.preds = [cur_blk]
                    cur_blk.ops = cur_ops
                    cur_blk.term = graph.arena.alloc(Branch, cond=cmp_lo, then=nxt_lo, orelse=fail_lo)
                    extra_new_blocks.extend((fail_lo, nxt_lo))
                    cur_blk = nxt_lo
                    cur_ops = []

                    if hi_b < _COMPACT_INT_LIMIT - 1:
                        c_hi = ta.cast(Op, graph.add(graph.arena.alloc(ConstInt, value=hi_b)))
                        cmp_hi = ta.cast(Op, graph.add(graph.arena.alloc(IntCompare, cond='le', args=[cm_mv, c_hi])))
                        cur_ops.extend((c_hi, cmp_hi))
                        fail_hi = graph.new_block('member_range_hi')
                        fail_hi.preds = [cur_blk]
                        fail_hi.term = graph.arena.alloc(Leave, state=check.not_none(rewound_ai_state))
                        if lem_info is not None:
                            pre_term_blks.add(fail_hi)
                        nxt_hi = graph.new_block('member_range_ok')
                        nxt_hi.preds = [cur_blk]
                        cur_blk.ops = cur_ops
                        cur_blk.term = graph.arena.alloc(Branch, cond=cmp_hi, then=nxt_hi, orelse=fail_hi)
                        extra_new_blocks.extend((fail_hi, nxt_hi))
                        cur_blk = nxt_hi
                        cur_ops = []

                    if j == init_end:
                        _maybe_emit_vr(cur_ops)
                    continue

                if (b, j) in delete_ops:
                    if b is b_init and j == init_end:
                        _maybe_emit_vr(cur_ops)
                    continue

                if b is b_init and j in store_by_idx:
                    sf_op = store_by_idx[j]
                    if sf_op in owned_box_set and sf_op.args[1] not in box_delete_vals:
                        cur_ops.append(ta.cast(Op, graph.add(graph.arena.alloc(Close, args=[sf_op.args[1]]))))
                    if j == init_end:
                        _maybe_emit_vr(cur_ops)
                    continue

                if (b, j) in real_kills:
                    if store_local is None and stolen_list:
                        if isinstance(op, Release) and len(op.args) > 1:
                            extra_rel = [
                                a for a in op.args[1:]
                                if a not in targets and a not in typeof_set
                            ]
                            for k_s, sv in enumerate(stolen_list):
                                rel_s = ta.cast(Op, graph.add(graph.arena.alloc(
                                    Release,
                                    args=[sv, *stolen_list[k_s + 1:], *extra_rel],
                                    at=op.at,
                                    state=op.state,
                                    quiet=op.quiet,
                                    observed=False,
                                )))
                                if in_post:
                                    post_ops.add(rel_s)
                                elif in_pre:
                                    pre_ops.add(rel_s)
                                cur_ops.append(rel_s)
                        else:
                            for sv in stolen_list:
                                cur_ops.append(ta.cast(Op, graph.add(graph.arena.alloc(Close, args=[sv]))))
                    continue

                if store_local is not None and op is store_local[3]:
                    continue

                if (b, j) in typeof_ops:
                    continue

                if (b, j) in release_strip or (b, j) in typeof_rel_strip:
                    new_args: list[Value] = [op.args[0]]
                    seen_ra = {op.args[0]}
                    for a in op.args[1:]:
                        if a in typeof_set:
                            continue
                        if a in targets:
                            if store_local is None and a in primary_targets and (b, j) not in state_ops:
                                for sv in stolen_list:
                                    if sv not in seen_ra:
                                        new_args.append(sv)
                                        seen_ra.add(sv)
                            continue
                        if a not in seen_ra:
                            new_args.append(a)
                            seen_ra.add(a)
                    op.args = new_args

                if (strip_vs := stolen_release_strip.get((b, j))) is not None:
                    op.args = [a for a in op.args if a not in strip_vs]

                if (gt := guard_types.get((b, j))) is not None:
                    if ver and gt.version != ver:
                        gcv = ta.cast(Op, graph.add(graph.arena.alloc(
                            GuardClassVersion,
                            args=[check.not_none(c_cls)],
                            version=gt.version,
                            state=gt.state,
                        )))
                        if in_post:
                            post_ops.add(gcv)
                        elif in_pre:
                            pre_ops.add(gcv)
                        cur_ops.append(gcv)
                    continue

                if (cb_val := const_bools.get((b, j))) is not None:
                    cb = ta.cast(Op, graph.add(graph.arena.alloc(ConstBool, value=cb_val)))
                    val_repl[op] = cb
                    cur_ops.append(cb)
                    continue

                if isinstance(op, LoadField) and op in lf_plans:
                    kind_p, fv_p, _, _ = lf_plans[op]
                    if kind_p == 'box':
                        if fv_p.rep is Rep.FLOAT:
                            rep_op = ta.cast(Op, graph.add(graph.arena.alloc(BoxFloat, args=[fv_p])))
                        elif fv_p.rep is Rep.INT:
                            rep_op = ta.cast(Op, graph.add(graph.arena.alloc(BoxInt, args=[fv_p])))
                        else:
                            rep_op = ta.cast(Op, graph.add(graph.arena.alloc(BoxBool, args=[fv_p])))
                        val_repl[op] = rep_op
                        cur_ops.append(rep_op)
                    elif kind_p == 'dup':
                        rep_op = ta.cast(Op, graph.add(graph.arena.alloc(Dup, args=[fv_p])))
                        val_repl[op] = rep_op
                        cur_ops.append(rep_op)
                    continue

                if in_post:
                    post_ops.add(op)
                elif in_pre:
                    pre_ops.add(op)
                cur_ops.append(op)

            if b is lem_lhdr_blk and vr_hdr is not None:
                ins_pos = 0
                while ins_pos < len(cur_ops) and isinstance(cur_ops[ins_pos], (LoadStack, Resumed)):
                    ins_pos += 1
                cur_ops.insert(ins_pos, vr_hdr)

            if store_local is not None and stolen_list and (b is b_st_blk or b in post_blocks):
                loop_stop_c = loop_info_for_def[0] if loop_info_for_def is not None else None
                need_close_stolen = isinstance(orig_term, Return) or (
                    loop_stop_c is not None and isinstance(orig_term, Jump) and orig_term.target is loop_stop_c
                )
                if need_close_stolen:
                    for sv in stolen_list:
                        cur_ops.append(ta.cast(Op, graph.add(graph.arena.alloc(Close, args=[sv]))))

            cur_blk.ops = cur_ops
            blk_tail[b] = cur_blk
            if in_pre_block:
                pre_term_blks.add(cur_blk)
            if cur_blk is not b:
                cur_blk.term = orig_term
                if orig_term is not None:
                    for succ in orig_term.successors():
                        succ.preds = [cur_blk if p is b else p for p in succ.preds]
                if b is b_init:
                    b_init_tail = cur_blk

        if entry_extra_ops:
            order[0].ops.extend(entry_extra_ops)

        for be in loop_back_edges:
            be.deopt_on_pending = True
        for be in exit_back_edges:
            be.deopt_on_pending = True
        for be in state_back_edges:
            be.deopt_on_pending = True

        # 5. Rewrite outer nested `VirtualRecord` / `VirtualTuple` consumers.
        if vr is not None:
            for ovr in outer_vrs:
                if isinstance(ovr, VirtualRecord):
                    for k_o in range(1, len(ovr.args)):
                        if ovr.args[k_o] in targets:
                            ovr.args[k_o] = vr
                            ovr.owned_mask &= ~(1 << (k_o - 1))
                else:
                    ovr.args = [vr if a in targets else a for a in ovr.args]

        _compress_repl(val_repl)

        # 6. Update all operand references and FrameStates across the graph (including redirected post-store
        # `Resumed` blocks in `extra_skip_cold` so they also receive `val_repl`, `lf_state_unbox`, `typeof_state_repl`,
        # `box_state_repl`, `sf_old_vals` drop-stripping, and `add_pend`).
        b_st_tail = blk_tail.get(b_st_blk, b_st_blk) if b_st_blk is not None else None
        all_update_blks = [b for b in order if b is not skip_cold] + extra_new_blocks
        for ob in all_update_blks:
            is_extra_cold = ob in extra_skip_cold
            for phi in ob.phis:
                if val_repl:
                    phi.incoming = [val_repl.get(v, v) for v in phi.incoming]

            for mop in ob.ops:
                if val_repl:
                    mop.args = [val_repl.get(a, a) for a in mop.args]

                if mop.state is not None:
                    st = mop.state
                    if sf_old_vals and any(v in sf_old_vals for v in st.drops):
                        st = graph.arena.alloc(
                            FrameState,
                            st.instr, st.stack, st.pending, st.live,
                            tuple(v for v in st.drops if v not in sf_old_vals), st.callee,
                        )
                    if vr is not None:
                        if add_pend is not None and (mop in post_ops or is_extra_cold):
                            mop_pend, mop_live = add_pend, None
                        elif add_pend_pre is not None and mop in pre_ops:
                            mop_pend, mop_live = add_pend_pre, add_live_pre
                        else:
                            mop_pend, mop_live = None, None
                        st = _replace_virtual_record_state(
                            st,
                            targets,
                            vr,
                            mop_pend,
                            stolen_list,
                            mop_live,
                        )
                    if typeof_state_repl:
                        st = _replace_state_unboxed(st, typeof_state_repl)
                    if val_repl:
                        st = st.replaced(val_repl, graph.arena)
                    if box_state_repl:
                        st = _replace_state_unboxed(st, box_state_repl)
                    if lf_state_unbox:
                        st = _replace_state_unboxed(st, lf_state_unbox)
                    mop.state = st

            if ob.term is not None:
                if val_repl:
                    ob.term.replace_operands(val_repl)
                if isinstance(ob.term, (Leave, Raise, ForIter, Yield, Send)) and ob.term.state is not None:
                    tst = ob.term.state
                    if sf_old_vals and any(v in sf_old_vals for v in tst.drops):
                        tst = graph.arena.alloc(
                            FrameState,
                            tst.instr, tst.stack, tst.pending, tst.live,
                            tuple(v for v in tst.drops if v not in sf_old_vals), tst.callee,
                        )
                    if vr is not None:
                        if add_pend is not None and (ob is b_st_tail or ob in post_blocks or is_extra_cold):
                            term_pend, term_live = add_pend, None
                        elif add_pend_pre is not None and ob in pre_term_blks:
                            term_pend, term_live = add_pend_pre, add_live_pre
                        else:
                            term_pend, term_live = None, None
                        tst = _replace_virtual_record_state(
                            tst,
                            targets,
                            vr,
                            term_pend,
                            stolen_list,
                            term_live,
                        )
                    if typeof_state_repl:
                        tst = _replace_state_unboxed(tst, typeof_state_repl)
                    if box_state_repl:
                        tst = _replace_state_unboxed(tst, box_state_repl)
                    if lf_state_unbox:
                        tst = _replace_state_unboxed(tst, lf_state_unbox)
                    ob.term.state = tst

        # 7. Emit loop-exit `MaterializeLocal` trampolines for `lem_info`.
        if lem_info is not None and store_local is not None:
            lem_local_idx = store_local[2]
            for lb_ex, eb_ex, is_post_ex in lem_info[5]:
                src_ex = blk_tail.get(lb_ex, lb_ex)
                tramp = graph.new_block('vr_loop_exit')
                tramp.preds = [src_ex]
                mat_args: list[Value] = (
                    [check.not_none(vr)]
                    if is_post_ex
                    else [check.not_none(vr_hdr), check.not_none(ran_phi)]
                )
                tramp.ops = [ta.cast(Op, graph.add(graph.arena.alloc(
                    MaterializeLocal,
                    index=lem_local_idx,
                    args=mat_args,
                )))]
                tramp.term = graph.arena.alloc(Jump, target=eb_ex)
                sterm = src_ex.term
                if isinstance(sterm, Jump):
                    sterm.target = tramp
                elif isinstance(sterm, Branch):
                    if sterm.then is eb_ex:
                        sterm.then = tramp
                    else:
                        sterm.orelse = tramp
                elif isinstance(sterm, ForIter):
                    sterm.exhausted = tramp
                eb_ex.preds[eb_ex.preds.index(src_ex)] = tramp

        _ = b_init_tail
        return True

    @staticmethod
    def _virtualize_alloc_instances(graph: Graph, order: list[Block] | None = None) -> bool:
        """Fixpoint scalar replacement for non-escaping `AllocInstance` ops."""

        changed = False
        cur_order = order if order is not None else graph.reachable()
        for _ in range(12):
            pass_changed = False
            failed: set[Op] = set()
            for _ in range(256):
                round_changed = False
                for b in cur_order:
                    i = 0
                    while i < len(b.ops):
                        op = b.ops[i]
                        if isinstance(op, AllocInstance) and not op.args and op not in failed:
                            if EscapeAnalysis._try_virtualize_alloc_instance(graph, cur_order, b, i, op):
                                round_changed = True
                                pass_changed = True
                                changed = True
                                break
                            failed.add(op)
                        i += 1
                    if round_changed:
                        break
                if not round_changed:
                    break
                cur_order = graph.reachable()
            if not pass_changed:
                break
        return changed

    @staticmethod
    def _fuse_list_reverse_prefix(graph: Graph, order: list[Block]) -> bool:
        """
        Fuse `lst[:k + 1] = lst[k::-1]` (`ListSliceStep(lst, k, _, -1, mask=2)` -> `IntBinary add k, 1` ->
        `StoreListSlice(lst, _, k+1, tmp, mask=1)` -> `Close(tmp)`) into zero-allocation in-place
        `ListReversePrefix(lst, k)`.
        """

        use_blocks = _build_use_blocks(order)
        changed = False
        for b in order:
            i = 0
            while i < len(b.ops):
                op = b.ops[i]
                if (
                        isinstance(op, ListSliceStep) and op.none_mask == 2 and
                        isinstance(op.args[3], ConstInt) and op.args[3].value == -1 and
                        op.state is not None and use_blocks.get(op) == {b}
                ):
                    lst, k_val = op.args[0], op.args[1]
                    if any(v is op for phi in b.phis for v in phi.incoming):
                        i += 1
                        continue

                    if b.term is not None and any(v is op for v in b.term.operands()):
                        i += 1
                        continue

                    store_idx = -1
                    kill_idx = -1
                    add_op: IntBinary | None = None
                    add_idx = -1
                    bad = False
                    for j in range(i + 1, len(b.ops)):
                        mid = b.ops[j]
                        if any(a is op for a in mid.args):
                            if (
                                    store_idx < 0 and isinstance(mid, StoreListSlice) and mid.none_mask == 1 and
                                    mid.args[0] is lst and mid.args[3] is op
                            ):
                                stop_v = mid.args[2]
                                if (
                                        isinstance(stop_v, IntBinary) and stop_v.op == 'add' and
                                        ((stop_v.args[0] is k_val and isinstance(stop_v.args[1], ConstInt) and
                                          stop_v.args[1].value == 1) or
                                         (stop_v.args[1] is k_val and isinstance(stop_v.args[0], ConstInt) and
                                          stop_v.args[0].value == 1))
                                ):
                                    store_idx = j
                                    add_op = stop_v
                                else:
                                    bad = True
                                    break

                            elif store_idx >= 0 and kill_idx < 0 and _is_single_kill(mid, op):
                                kill_idx = j

                            else:
                                bad = True
                                break

                        elif mid.state is not None and any(v is op for v in mid.state.values()):
                            if store_idx >= 0 or not is_non_clobbering(mid):
                                bad = True
                                break

                            # Only allow `mid` to be the `k + 1` IntBinary or a pure GuardType(lst, list).
                            if not (isinstance(mid, IntBinary) or (isinstance(mid, GuardType) and mid.args[0] is lst)):
                                bad = True
                                break

                        elif store_idx < 0 and not is_non_clobbering(mid):
                            bad = True
                            break

                    if not bad and store_idx > i and kill_idx > store_idx and add_op is not None:
                        # Check `add_op` has no other uses anywhere (only StoreListSlice).
                        for m in range(i + 1, store_idx):
                            if b.ops[m] is add_op:
                                add_idx = m
                                break

                        add_only = (
                            add_idx > i and use_blocks.get(add_op) == {b} and
                            not any(v is add_op for phi in b.phis for v in phi.incoming) and
                            not (b.term is not None and any(v is add_op for v in b.term.operands())) and
                            all(
                                m == store_idx or not any(v is add_op for v in b.ops[m].operands())
                                for m in range(len(b.ops))
                            )
                        )
                        if add_only:
                            # Ensure no other op between `i` and `kill_idx` leaves referencing `op` except `add_op`
                            # and `StoreListSlice`.
                            ok_mid = True
                            for m in range(i + 1, kill_idx):
                                if m in (add_idx, store_idx):
                                    continue

                                if (mst := b.ops[m].state) is not None and any(v is op for v in mst.values()):
                                    ok_mid = False
                                    break

                            if ok_mid:
                                rev = ta.cast(Op, graph.add(graph.arena.alloc(
                                    ListReversePrefix, args=[lst, k_val], state=op.state,
                                )))
                                drop_idxs = {i, add_idx, store_idx, kill_idx}
                                new_ops = [o for m, o in enumerate(b.ops) if m not in drop_idxs]
                                # Insert `rev` at `i` (shifted: all dropped indices >= i).
                                new_ops.insert(i, rev)
                                b.ops = new_ops
                                use_blocks.pop(op, None)
                                use_blocks.pop(add_op, None)
                                changed = True
                                i += 1
                                continue

                i += 1

        return changed

    @staticmethod
    def _virtualize_tuples(graph: Graph, order: list[Block]) -> bool:
        use_blocks = _build_use_blocks(order)
        changed = False
        for b in order:
            if not b.ops:
                continue
            i = 0
            while i < len(b.ops):
                op = b.ops[i]
                if (
                        isinstance(op, TupleCompare) and op.left_n == 0 and op.right_n == 0 and
                        isinstance(op.args[0], BuildTuple) and isinstance(op.args[1], BuildTuple) and
                        use_blocks.get(op.args[0]) == {b} and use_blocks.get(op.args[1]) == {b}
                ):
                    if EscapeAnalysis._try_virtualize_tuple_compare_pair(graph, b, i, op):
                        changed = True
                        use_blocks.pop(op.args[0], None)
                        use_blocks.pop(op.args[1], None)
                        i = 0
                        continue

                if isinstance(op, BuildTuple) and use_blocks.get(op) == {b}:
                    if EscapeAnalysis._try_virtualize_tuple(graph, b, i, op):
                        changed = True
                        use_blocks.pop(op, None)
                        continue

                i += 1

        return changed

    @staticmethod
    def _try_virtualize_tuple_compare_pair(graph: Graph, b: Block, i_cmp: int, cmp_op: TupleCompare) -> bool:
        bt_l = cmp_op.args[0]
        bt_r = cmp_op.args[1]
        if not isinstance(bt_l, BuildTuple) or not isinstance(bt_r, BuildTuple) or bt_l is bt_r:
            return False
        n = len(bt_l.args)
        if n not in (2, 3) or len(bt_r.args) != n:
            return False
        for bt in (bt_l, bt_r):
            if any(v is bt for phi in b.phis for v in phi.incoming):
                return False
            if b.term is not None and any(v is bt for v in b.term.operands()):
                return False

        i_l = i_r = -1
        for j in range(i_cmp):
            if b.ops[j] is bt_l:
                i_l = j
            elif b.ops[j] is bt_r:
                i_r = j
        if i_l < 0 or i_r < 0:
            return False

        first_i = min(i_l, i_r)
        # Find last uses of bt_l and bt_r in `b`.
        last_l = last_r = -1
        for j in range(first_i + 1, len(b.ops)):
            ops_v = b.ops[j].operands()
            if any(v is bt_l for v in ops_v):
                last_l = j
            if any(v is bt_r for v in ops_v):
                last_r = j
        if last_l <= i_cmp or last_r <= i_cmp:
            return False

        # Recognize either a paired Release([bt_a, bt_b]) + Release([bt_b]) or two independent single kills.
        paired_release = False
        kill_indices: set[int]
        if last_l == last_r - 1 or last_r == last_l - 1:
            k1_i = min(last_l, last_r)
            k2_i = max(last_l, last_r)
            k1, k2 = b.ops[k1_i], b.ops[k2_i]
            first_bt = bt_l if k1_i == last_l else bt_r
            second_bt = bt_r if first_bt is bt_l else bt_l
            if (
                    isinstance(k1, Release) and not k1.observed and
                    k1.args == [first_bt, second_bt] and
                    (k1.state is None or not any(sv in (bt_l, bt_r) for sv in k1.state.values())) and
                    isinstance(k2, Release) and not k2.observed and
                    k2.args == [second_bt] and
                    (k2.state is None or not any(sv in (bt_l, bt_r) for sv in k2.state.values()))
            ):
                paired_release = True
                kill_indices = {k1_i, k2_i}
            elif _is_single_kill(k1, first_bt) and _is_single_kill(k2, second_bt):
                kill_indices = {k1_i, k2_i}
            else:
                return False
        elif last_l != last_r and _is_single_kill(b.ops[last_l], bt_l) and _is_single_kill(b.ops[last_r], bt_r):
            kill_indices = {last_l, last_r}
        else:
            return False

        last_kill = max(kill_indices)
        l_kinds = ['ssa' if own else classify_src(b, i_l, a) for a, own in zip(bt_l.args, bt_l.owned)]
        r_kinds = ['ssa' if own else classify_src(b, i_r, a) for a, own in zip(bt_r.args, bt_r.owned)]
        deleted_indices: set[int] = set()

        for j in range(first_i + 1, last_kill):
            if j in (i_l, i_r, i_cmp) or j in kill_indices:
                continue
            mid = b.ops[j]
            if not is_non_clobbering(mid):
                return False
            if isinstance(mid, (LoadField, DeleteField, DictItem)) and mid.landing is not None:
                return False
            if j > i_l and j < last_l:
                for a, kind in zip(bt_l.args, l_kinds):
                    if op_kills_src(mid, a, kind):
                        return False
            if j > i_r and j < last_r:
                for a, kind in zip(bt_r.args, r_kinds):
                    if op_kills_src(mid, a, kind):
                        return False

            if any(a is bt_l or a is bt_r for a in mid.args):
                if isinstance(mid, GuardType) and mid.cls is tuple and mid.args[0] in (bt_l, bt_r):
                    deleted_indices.add(j)
                    continue
                if isinstance(mid, GuardTupleLen) and mid.size == n and mid.args[0] in (bt_l, bt_r):
                    deleted_indices.add(j)
                    continue
                return False

            if mid.state is not None:
                if _state_has_ctor_inst(mid.state, bt_l) or _state_has_ctor_inst(mid.state, bt_r):
                    return False
                if j > i_l and j < last_l and any(bt_l.owned) and not any(v is bt_l for v in mid.state.values()):
                    return False
                if j > i_r and j < last_r and any(bt_r.owned) and not any(v is bt_r for v in mid.state.values()):
                    return False

        if cmp_op.state is not None and (
                _state_has_ctor_inst(cmp_op.state, bt_l) or _state_has_ctor_inst(cmp_op.state, bt_r)
        ):
            return False

        vt_l = ta.cast(Op, graph.add(graph.arena.alloc(VirtualTuple, args=list(bt_l.args))))
        vt_r = ta.cast(Op, graph.add(graph.arena.alloc(VirtualTuple, args=list(bt_r.args))))
        stolen_l = [a for a, own in zip(bt_l.args, bt_l.owned) if own]
        stolen_r = [a for a, own in zip(bt_r.args, bt_r.owned) if own]

        def _rewrite_st(st: FrameState | None) -> FrameState | None:
            if st is None:
                return None
            if any(v is bt_l for v in st.values()):
                st = _replace_virtual_tuple_state(st, bt_l, vt_l, stolen_l)
            if any(v is bt_r for v in st.values()):
                st = _replace_virtual_tuple_state(st, bt_r, vt_r, stolen_r)
            return st

        new_cmp = ta.cast(Op, graph.add(graph.arena.alloc(
            TupleCompare,
            op=cmp_op.op,
            left_n=n,
            right_n=n,
            args=[*bt_l.args, *bt_r.args],
            state=_rewrite_st(cmp_op.state),
        )))

        new_span: list[Op] = []
        for j in range(first_i, last_kill + 1):
            if j in deleted_indices:
                continue
            if j == i_l:
                new_span.append(vt_l)
                continue
            if j == i_r:
                new_span.append(vt_r)
                continue
            if j == i_cmp:
                new_span.append(new_cmp)
                continue
            if paired_release and j in kill_indices:
                if j == min(kill_indices):
                    k1 = ta.cast(Release, b.ops[j])
                    all_stolen = (
                        [*stolen_l, *stolen_r] if k1.args[0] is bt_l else [*stolen_r, *stolen_l]
                    )
                    for m in range(len(all_stolen)):
                        new_span.append(ta.cast(Op, graph.add(
                            graph.arena.alloc(Release, args=all_stolen[m:], at=k1.at, state=k1.state),
                        )))
                continue
            if j == last_l:
                kl = b.ops[j]
                if isinstance(kl, Close):
                    for a in stolen_l:
                        new_span.append(ta.cast(Op, graph.add(graph.arena.alloc(Close, args=[a]))))
                elif isinstance(kl, Release):
                    for m in range(len(stolen_l)):
                        new_span.append(ta.cast(Op, graph.add(
                            graph.arena.alloc(Release, args=stolen_l[m:], at=kl.at, state=kl.state),
                        )))
                continue
            if j == last_r:
                kr = b.ops[j]
                if isinstance(kr, Close):
                    for a in stolen_r:
                        new_span.append(ta.cast(Op, graph.add(graph.arena.alloc(Close, args=[a]))))
                elif isinstance(kr, Release):
                    for m in range(len(stolen_r)):
                        new_span.append(ta.cast(Op, graph.add(
                            graph.arena.alloc(Release, args=stolen_r[m:], at=kr.at, state=kr.state),
                        )))
                continue

            mid = b.ops[j]
            if mid.state is not None:
                mid.state = _rewrite_st(mid.state)
            new_span.append(mid)

        b.ops[first_i:last_kill + 1] = new_span
        graph.replace({cmp_op: new_cmp})
        return True

    @staticmethod
    def _try_virtualize_tuple(graph: Graph, b: Block, i_def: int, bt: BuildTuple) -> bool:
        if any(v is bt for phi in b.phis for v in phi.incoming):
            return False
        if b.term is not None and any(v is bt for v in b.term.operands()):
            return False

        # Find the final use of `bt` in `b`; it must be a clean single Close/Release.
        i_kill = -1
        for j in range(i_def + 1, len(b.ops)):
            if any(v is bt for v in b.ops[j].operands()):
                i_kill = j

        if i_kill < 0 or not _is_single_kill(b.ops[i_kill], bt):
            return False

        n = len(bt.args)
        arg_kinds = [
            'ssa' if own else classify_src(b, i_def, a)
            for a, own in zip(bt.args, bt.owned)
        ]

        deleted_indices: set[int] = set()
        extracts: dict[int, list[int]] = {}
        last_leaving_idx = -1

        for j in range(i_def + 1, i_kill):
            mid = b.ops[j]
            if not is_non_clobbering(mid):
                return False
            if isinstance(mid, (LoadField, DeleteField, DictItem)) and mid.landing is not None:
                return False

            for a, kind in zip(bt.args, arg_kinds):
                if op_kills_src(mid, a, kind):
                    return False

            uses_bt_arg = any(a is bt for a in mid.args)
            if uses_bt_arg:
                if isinstance(mid, GuardType) and mid.cls is tuple and mid.args[0] is bt:
                    deleted_indices.add(j)
                    continue

                if isinstance(mid, GuardTupleLen) and mid.size == n and mid.args[0] is bt:
                    deleted_indices.add(j)
                    continue

                if isinstance(mid, (Length, Truth, IsNone)) and mid.args[0] is bt:
                    pass

                elif (
                        isinstance(mid, TupleEqual) and n == 2 and
                        ((mid.args[0] is bt and mid.args[1] is not bt) or
                         (mid.args[1] is bt and mid.args[0] is not bt))
                ):
                    pass

                elif (
                        isinstance(mid, TupleCompare) and n == 2 and mid.left_n == 0 and mid.right_n == 0 and
                        ((mid.args[0] is bt and mid.args[1] is not bt) or
                         (mid.args[1] is bt and mid.args[0] is not bt))
                ):
                    pass

                elif (
                        n == 2 and
                        all(a.rep is Rep.REF and not isinstance(a, _VIRTUAL_OPS) for a in bt.args) and
                        (
                            (isinstance(mid, DictGet) and mid.args[1] is bt and
                             mid.args[0] is not bt and mid.args[2] is not bt) or
                            (isinstance(mid, DictItem) and mid.landing is None and mid.args[1] is bt and
                             mid.args[0] is not bt) or
                            (isinstance(mid, Contains) and mid.kind in (dict, frozendict) and mid.args[0] is bt and
                             mid.args[1] is not bt)
                        )
                ):
                    pass

                elif (k := _extract_index(mid, bt)) is not None:
                    extracts.setdefault(k, []).append(j)

                else:
                    return False

            if mid.state is not None:
                if _state_has_ctor_inst(mid.state, bt) or any(v is bt for _, v in mid.state.pending):
                    return False

                if any(v is bt for v in mid.state.values()):
                    if isinstance(mid, LoadTupleItem) and mid.args[0] is bt:
                        # Replaced with non-leaving Dup/move below (its state disappears).
                        continue

                    if isinstance(mid, Item) and mid.args[0] is bt:
                        continue
                    if isinstance(mid, Length) and mid.args[0] is bt:
                        continue
                    last_leaving_idx = j

                elif any(bt.owned):
                    # Conservatively require any leaving op in the span to carry `bt` in its state.
                    return False

        # Determine which stolen elements can be moved directly into a single extraction with zero Dup/Close.
        elem_counts: dict[Value, int] = {}
        for a in bt.args:
            elem_counts[a] = elem_counts.get(a, 0) + 1

        movable: set[int] = set()
        for k, (a, own) in enumerate(zip(bt.args, bt.owned)):
            if not own or elem_counts[a] != 1:
                continue
            js = extracts.get(k)
            if not js or len(js) != 1 or js[0] <= last_leaving_idx:
                continue
            # Ensure `a` is not independently referenced anywhere else in `(i_def, i_kill)`.
            if any(v is a for m in range(i_def + 1, i_kill) for v in b.ops[m].operands()):
                continue
            movable.add(k)

        vt = ta.cast(Op, graph.add(graph.arena.alloc(VirtualTuple, args=list(bt.args))))
        stolen = [a for a, own in zip(bt.args, bt.owned) if own]
        unmoved_stolen = [a for k, (a, own) in enumerate(zip(bt.args, bt.owned)) if own and k not in movable]

        repl: dict[Value, Value] = {}
        new_span: list[Op] = [vt]
        for j in range(i_def + 1, i_kill):
            if j in deleted_indices:
                continue
            mid = b.ops[j]
            if isinstance(mid, Length) and mid.args[0] is bt:
                ci = ta.cast(Op, graph.add(graph.arena.alloc(ConstInt, value=n)))
                new_span.append(ci)
                repl[mid] = ci
                continue

            if isinstance(mid, Truth) and mid.args[0] is bt:
                cb = ta.cast(Op, graph.add(graph.arena.alloc(ConstBool, value=bool(n))))
                new_span.append(cb)
                repl[mid] = cb
                continue

            if isinstance(mid, IsNone) and mid.args[0] is bt:
                cb = ta.cast(Op, graph.add(graph.arena.alloc(ConstBool, value=False)))
                new_span.append(cb)
                repl[mid] = cb
                continue

            if isinstance(mid, TupleEqual) and n == 2 and (mid.args[0] is bt or mid.args[1] is bt):
                other = mid.args[1] if mid.args[0] is bt else mid.args[0]
                tstate = (
                    _replace_virtual_tuple_state(mid.state, bt, vt, stolen)
                    if mid.state is not None else None
                )
                t2 = ta.cast(Op, graph.add(graph.arena.alloc(
                    Tuple2Eq,
                    args=[bt.args[0], bt.args[1], other],
                    negate=mid.negate,
                    state=tstate,
                )))
                new_span.append(t2)
                repl[mid] = t2
                continue

            if (
                    isinstance(mid, TupleCompare) and n == 2 and mid.left_n == 0 and mid.right_n == 0 and
                    (mid.args[0] is bt or mid.args[1] is bt)
            ):
                tstate = (
                    _replace_virtual_tuple_state(mid.state, bt, vt, stolen)
                    if mid.state is not None else None
                )
                if mid.args[0] is bt:
                    tc = ta.cast(Op, graph.add(graph.arena.alloc(
                        TupleCompare,
                        op=mid.op,
                        left_n=2,
                        right_n=0,
                        args=[bt.args[0], bt.args[1], mid.args[1]],
                        state=tstate,
                    )))
                else:
                    tc = ta.cast(Op, graph.add(graph.arena.alloc(
                        TupleCompare,
                        op=mid.op,
                        left_n=0,
                        right_n=2,
                        args=[mid.args[0], bt.args[0], bt.args[1]],
                        state=tstate,
                    )))
                new_span.append(tc)
                repl[mid] = tc
                continue

            if isinstance(mid, DictGet) and n == 2 and mid.args[1] is bt:
                tstate = (
                    _replace_virtual_tuple_state(mid.state, bt, vt, stolen)
                    if mid.state is not None else None
                )
                dl = ta.cast(Op, graph.add(graph.arena.alloc(
                    DictLookupTuple2,
                    mode='get',
                    frozen=mid.frozen,
                    k0_cls=bt.args[0].type if bt.args[0].type in (str, int, bytes, bool, type(None)) else None,
                    k1_cls=bt.args[1].type if bt.args[1].type in (str, int, bytes, bool, type(None)) else None,
                    args=[mid.args[0], bt.args[0], bt.args[1], mid.args[2]],
                    state=tstate,
                )))
                new_span.append(dl)
                repl[mid] = dl
                continue

            if isinstance(mid, DictItem) and n == 2 and mid.landing is None and mid.args[1] is bt:
                tstate = (
                    _replace_virtual_tuple_state(mid.state, bt, vt, stolen)
                    if mid.state is not None else None
                )
                dl = ta.cast(Op, graph.add(graph.arena.alloc(
                    DictLookupTuple2,
                    mode='item',
                    frozen=mid.frozen,
                    k0_cls=bt.args[0].type if bt.args[0].type in (str, int, bytes, bool, type(None)) else None,
                    k1_cls=bt.args[1].type if bt.args[1].type in (str, int, bytes, bool, type(None)) else None,
                    args=[mid.args[0], bt.args[0], bt.args[1]],
                    state=tstate,
                )))
                new_span.append(dl)
                repl[mid] = dl
                continue

            if isinstance(mid, Contains) and n == 2 and mid.kind in (dict, frozendict) and mid.args[0] is bt:
                tstate = (
                    _replace_virtual_tuple_state(mid.state, bt, vt, stolen)
                    if mid.state is not None else None
                )
                dl = ta.cast(Op, graph.add(graph.arena.alloc(
                    DictLookupTuple2,
                    mode='contains',
                    frozen=mid.kind is frozendict,
                    negate=mid.negate,
                    k0_cls=bt.args[0].type if bt.args[0].type in (str, int, bytes, bool, type(None)) else None,
                    k1_cls=bt.args[1].type if bt.args[1].type in (str, int, bytes, bool, type(None)) else None,
                    args=[mid.args[1], bt.args[0], bt.args[1]],
                    state=tstate,
                    rep=Rep.BOOL,
                )))
                new_span.append(dl)
                repl[mid] = dl
                continue

            if (k := _extract_index(mid, bt)) is not None:
                if k in movable:
                    repl[mid] = bt.args[k]
                else:
                    elem = bt.args[k]
                    dup = ta.cast(Op, graph.add(graph.arena.alloc(Dup, args=[elem], type=elem.type)))
                    new_span.append(dup)
                    repl[mid] = dup

                continue

            if mid.state is not None and any(v is bt for v in mid.state.values()):
                mid.state = _replace_virtual_tuple_state(mid.state, bt, vt, stolen)
            new_span.append(mid)

        kill = b.ops[i_kill]
        if unmoved_stolen:
            if isinstance(kill, Close):
                for a in unmoved_stolen:
                    new_span.append(ta.cast(Op, graph.add(graph.arena.alloc(Close, args=[a]))))

            elif isinstance(kill, Release):
                for m in range(len(unmoved_stolen)):
                    new_span.append(ta.cast(Op, graph.add(
                        graph.arena.alloc(Release, args=unmoved_stolen[m:], at=kill.at, state=kill.state),
                    )))

        b.ops[i_def:i_kill + 1] = new_span
        if repl:
            graph.replace(repl)
        return True

    @staticmethod
    def _rewrite_tuple2_dict_lookups(graph: Graph, order: list[Block]) -> bool:
        """
        Cross-block scalar replacement for non-escaping 2-tuple `BuildTuple(k0, k1)` used solely as a key to
        `DictGet` / `DictItem(landing=None)` / `Contains(dict|frozendict)` (for example `key = (name, arity)` hoisted
        before a `while env is not None: env.functions.get(key)` loop). Rewrites every lookup to zero-allocation
        `DictLookupTuple2` and replaces `BuildTuple` with `VirtualTuple` + `stolen` drops/closes.
        """

        idom = dominators(order)

        def _doms(a: Block, b: Block) -> bool:
            at: Block | None = b
            while at is not None:
                if at is a:
                    return True
                at = idom.get(at)

            return False

        changed = False
        for b_def in order:
            if not b_def.ops:
                continue
            i = 0
            while i < len(b_def.ops):
                op = b_def.ops[i]
                if isinstance(op, BuildTuple) and len(op.args) == 2:
                    if EscapeAnalysis._try_virtualize_tuple2_dict_lookup(graph, order, _doms, b_def, i, op):
                        changed = True
                i += 1

        return changed

    @staticmethod
    def _try_virtualize_tuple2_dict_lookup(
            graph: Graph,
            order: list[Block],
            _doms: ta.Callable[[Block, Block], bool],
            b_def: Block,
            i_def: int,
            bt: BuildTuple,
    ) -> bool:
        if any(a.rep is not Rep.REF or isinstance(a, _VIRTUAL_OPS) for a in bt.args):
            return False

        # Elements must remain valid & unclobbered across blocks: either stolen-owned by `bt`, `Const`,
        # or a `LoadLocal(idx)` never overwritten inside `bt`'s live region.
        watch_locals: set[int] = set()
        owned_elems: set[Value] = set()
        for a, own in zip(bt.args, bt.owned):
            if own:
                owned_elems.add(a)
            elif isinstance(a, Const):
                pass
            elif isinstance(a, LoadLocal):
                watch_locals.add(a.index)
            else:
                return False

        def _is_bt_kill(op: Op) -> bool:
            if isinstance(op, Close):
                return op.args[0] is bt
            if isinstance(op, Release) and not op.observed:
                return (
                    op.args[0] is bt and
                    not any(a is bt for a in op.args[1:]) and
                    (op.state is None or not any(sv is bt for sv in op.state.values()))
                )
            return False

        # Trace `bt`'s live region forward from `(b_def, i_def + 1)` stopping at kills of `bt`.
        # Map each live block `lb` -> `(start_idx, stop_idx_exclusive, killed_in_block)`.
        live_span: dict[Block, tuple[int, int, bool]] = {}
        work: list[tuple[Block, int]] = [(b_def, i_def + 1)]
        while work:
            lb, start_i = work.pop()
            if lb in live_span:
                continue
            if lb is not b_def and not _doms(b_def, lb):
                return False
            kill_i = -1
            for j in range(start_i, len(lb.ops)):
                if _is_bt_kill(lb.ops[j]):
                    kill_i = j
                    break
            if kill_i >= 0:
                live_span[lb] = (start_i, kill_i + 1, True)
                continue

            live_span[lb] = (start_i, len(lb.ops), False)
            term = lb.term
            if isinstance(term, Leave):
                if _state_has_ctor_inst(term.state, bt) or any(v is bt for _, v in term.state.pending):
                    return False
                if owned_elems and not any(v is bt for v in term.state.values()):
                    return False
                continue

            if isinstance(term, (Jump, Branch)):
                if any(v is bt for v in term.operands()):
                    return False
                for s in term.successors():
                    if s is b_def:
                        return False
                    if s not in live_span:
                        work.append((s, 0))
                continue

            if isinstance(term, ForIter):
                if _state_has_ctor_inst(term.state, bt) or any(v is bt for _, v in term.state.pending):
                    return False
                if len(term.state.stack) >= 2 and term.state.stack[-2].value is bt:
                    return False
                if owned_elems and not any(v is bt for v in term.state.values()):
                    return False
                for s in term.successors():
                    if s is b_def:
                        return False
                    if s not in live_span:
                        work.append((s, 0))
                continue

            # `Return` / `Raise` / `Yield` / `Send` / `Dispatch` while `bt` is still live.
            return False

        # Validate every block/op in `order`: zero uses of `bt` outside `live_span`, and only supported uses inside.
        has_lookup = False
        has_kill = False
        back_edges: list[BackEdge] = []
        for b in order:
            if any(v is bt for p in b.phis for v in p.incoming):
                return False

            span = live_span.get(b)
            if span is None:
                for op in b.ops:
                    if any(v is bt for v in op.operands()):
                        return False
                if b.term is not None and any(v is bt for v in b.term.operands()):
                    return False
                continue

            s_lo, s_hi, killed = span
            # Ensure no uses of `bt` outside `[s_lo, s_hi)` in `b` (except `b_def.ops[i_def]` itself).
            for j in range(s_lo):
                if b is b_def and j == i_def:
                    continue
                if any(v is bt for v in b.ops[j].operands()):
                    return False
            for j in range(s_hi, len(b.ops)):
                if any(v is bt for v in b.ops[j].operands()):
                    return False
            if killed and b.term is not None and any(v is bt for v in b.term.operands()):
                return False

            for j in range(s_lo, s_hi):
                op = b.ops[j]
                if watch_locals:
                    if isinstance(op, (StoreLocal, SwapLocal, MaterializeLocal)) and op.index in watch_locals:
                        return False
                    if isinstance(op, Generic) and op.instr.opinfo.name in _LOCAL_TOUCH_GENERICS:
                        return False
                if owned_elems and isinstance(op, (Close, Release)) and op.args[0] in owned_elems:
                    return False

                if _is_bt_kill(op):
                    has_kill = True
                    continue

                if any(a is bt for a in op.args):
                    if isinstance(op, GuardType) and op.cls is tuple and op.args[0] is bt:
                        pass
                    elif isinstance(op, GuardTupleLen) and op.size == 2 and op.args[0] is bt:
                        pass
                    elif (
                            (isinstance(op, DictGet) and op.args[1] is bt and
                             op.args[0] is not bt and op.args[2] is not bt) or
                            (isinstance(op, DictItem) and op.landing is None and op.args[1] is bt and
                             op.args[0] is not bt) or
                            (isinstance(op, Contains) and op.kind in (dict, frozendict) and op.args[0] is bt and
                             op.args[1] is not bt)
                    ):
                        has_lookup = True
                    elif (
                            isinstance(op, Release) and not op.observed and
                            op.args[0] is not bt and any(a is bt for a in op.args[1:])
                    ):
                        pass
                    else:
                        return False

                if op.state is not None:
                    if any(v is bt for v in op.state.values()):
                        if isinstance(op, BackEdge):
                            if _state_has_ctor_inst(op.state, bt) or any(v is bt for _, v in op.state.pending):
                                return False
                            back_edges.append(op)
                        elif (
                                not _is_cold_state_op(op) or
                                _state_has_ctor_inst(op.state, bt) or
                                any(v is bt for _, v in op.state.pending)
                        ):
                            return False
                    elif owned_elems and op.LEAVES:
                        return False

        if not has_lookup or (owned_elems and not has_kill):
            return False

        # All checks passed: replace `bt` with `VirtualTuple` and rewrite all lookups, kills, and cold FrameStates.
        vt = ta.cast(Op, graph.add(graph.arena.alloc(VirtualTuple, args=list(bt.args))))
        stolen = [a for a, own in zip(bt.args, bt.owned) if own]
        k0_cls = bt.args[0].type if bt.args[0].type in (str, int, bytes, bool, type(None)) else None
        k1_cls = bt.args[1].type if bt.args[1].type in (str, int, bytes, bool, type(None)) else None
        repl: dict[Value, Value] = {}

        b_def.ops[i_def] = vt

        for lb, (s_lo, s_hi, killed) in live_span.items():
            new_mid: list[Op] = []
            for j in range(s_lo, s_hi):
                op = lb.ops[j]
                if isinstance(op, GuardType) and op.cls is tuple and op.args[0] is bt:
                    continue
                if isinstance(op, GuardTupleLen) and op.size == 2 and op.args[0] is bt:
                    continue
                if _is_bt_kill(op):
                    if stolen:
                        if isinstance(op, Close):
                            for a in stolen:
                                new_mid.append(ta.cast(Op, graph.add(graph.arena.alloc(Close, args=[a]))))
                        elif isinstance(op, Release):
                            rest = op.args[1:]
                            for m in range(len(stolen)):
                                new_mid.append(ta.cast(Op, graph.add(
                                    graph.arena.alloc(Release, args=[*stolen[m:], *rest], at=op.at, state=op.state),
                                )))
                    continue

                if isinstance(op, DictGet) and op.args[1] is bt:
                    tstate = (
                        _replace_virtual_tuple_state(op.state, bt, vt, stolen)
                        if op.state is not None else None
                    )
                    dl = ta.cast(Op, graph.add(graph.arena.alloc(
                        DictLookupTuple2,
                        mode='get',
                        frozen=op.frozen,
                        k0_cls=k0_cls,
                        k1_cls=k1_cls,
                        args=[op.args[0], bt.args[0], bt.args[1], op.args[2]],
                        state=tstate,
                    )))
                    new_mid.append(dl)
                    repl[op] = dl
                    continue

                if isinstance(op, DictItem) and op.landing is None and op.args[1] is bt:
                    tstate = (
                        _replace_virtual_tuple_state(op.state, bt, vt, stolen)
                        if op.state is not None else None
                    )
                    dl = ta.cast(Op, graph.add(graph.arena.alloc(
                        DictLookupTuple2,
                        mode='item',
                        frozen=op.frozen,
                        k0_cls=k0_cls,
                        k1_cls=k1_cls,
                        args=[op.args[0], bt.args[0], bt.args[1]],
                        state=tstate,
                    )))
                    new_mid.append(dl)
                    repl[op] = dl
                    continue

                if isinstance(op, Contains) and op.kind in (dict, frozendict) and op.args[0] is bt:
                    tstate = (
                        _replace_virtual_tuple_state(op.state, bt, vt, stolen)
                        if op.state is not None else None
                    )
                    dl = ta.cast(Op, graph.add(graph.arena.alloc(
                        DictLookupTuple2,
                        mode='contains',
                        frozen=op.kind is frozendict,
                        negate=op.negate,
                        k0_cls=k0_cls,
                        k1_cls=k1_cls,
                        args=[op.args[1], bt.args[0], bt.args[1]],
                        state=tstate,
                        rep=Rep.BOOL,
                    )))
                    new_mid.append(dl)
                    repl[op] = dl
                    continue

                if isinstance(op, Release) and not op.observed and any(a is bt for a in op.args[1:]):
                    new_rargs: list[Value] = [op.args[0]]
                    for a in op.args[1:]:
                        if a is bt:
                            new_rargs.extend(stolen)
                        else:
                            new_rargs.append(a)
                    op.args = new_rargs

                if op.state is not None and any(v is bt for v in op.state.values()):
                    op.state = _replace_virtual_tuple_state(op.state, bt, vt, stolen)
                new_mid.append(op)

            lb.ops[s_lo:s_hi] = new_mid

            if not killed and lb.term is not None:
                if isinstance(lb.term, Leave) and lb.term.state is not None and any(
                        v is bt for v in lb.term.state.values()
                ):
                    lb.term.state = _replace_virtual_tuple_state(lb.term.state, bt, vt, stolen)
                elif isinstance(lb.term, ForIter) and any(v is bt for v in lb.term.state.values()):
                    lb.term.state = _replace_virtual_tuple_state(lb.term.state, bt, vt, stolen)

        if repl:
            graph.replace(repl)
        for be in back_edges:
            be.deopt_on_pending = True
        return True

    @staticmethod
    def _virtualize_phi_tuples(graph: Graph, order: list[Block]) -> bool:
        """
        Scalar-replace `BuildTuple` flowing across an inlined-call join phi `phi(BuildTuple(...), Resumed)` whose
        join block immediately unpacks and closes the tuple (`GuardType tuple`, `GuardTupleLen k`, `TupleItem`,
        `Close`/`Release`): sinks the unpack onto the cold `resumed` arm and passes tuple elements through Phis on
        the hot `spliced` arm with zero tuple allocation.
        """

        use_blocks = _build_use_blocks(order)
        changed = False
        for b in order:
            if len(b.preds) != 2 or not b.phis:
                continue
            if not all(isinstance(p.term, Jump) and p.term.target is b for p in b.preds):
                continue

            for phi in list(b.phis):
                if EscapeAnalysis._try_virtualize_phi_tuple(graph, b, phi, use_blocks):
                    changed = True

        return changed

    @staticmethod
    def _try_virtualize_phi_tuple(
            graph: Graph,
            b: Block,
            phi: Phi,
            use_blocks: dict[Value, set[Block]],
    ) -> bool:
        if use_blocks.get(phi) != {b} or any(v is phi for p in b.phis for v in p.incoming):
            return False
        if b.term is not None and any(v is phi for v in b.term.operands()):
            return False

        # Identify which predecessor supplies a `BuildTuple` used solely in its own block + `phi`.
        hot_idx = -1
        for idx, (pred, inc) in enumerate(zip(b.preds, phi.incoming)):
            ub = use_blocks.get(inc)
            if isinstance(inc, BuildTuple) and inc in pred.ops and ub is not None and b in ub and ub <= {pred, b}:
                hot_idx = idx
                break

        if hot_idx < 0:
            return False
        cold_idx = 1 - hot_idx
        p_hot, p_cold = b.preds[hot_idx], b.preds[cold_idx]
        bt = ta.cast(BuildTuple, phi.incoming[hot_idx])
        v_other = phi.incoming[cold_idx]
        if v_other is bt or v_other is phi:
            return False

        n = len(bt.args)
        i_bt = p_hot.ops.index(bt)
        if any(v is bt for hp in p_hot.phis for v in hp.incoming):
            return False
        if p_hot.term is not None and any(v is bt for v in p_hot.term.operands()):
            return False

        # Validate ops in `p_hot` between `bt` and `jump b`: only non-observed Releases (e.g. closing the callee
        # function ref) or pure non-clobbering ops that do not touch `bt` in args or kill `bt`'s elements.
        arg_kinds = [
            'ssa' if own else classify_src(p_hot, i_bt, a)
            for a, own in zip(bt.args, bt.owned)
        ]
        hot_releases_with_bt: list[Release] = []
        for mid in p_hot.ops[i_bt + 1:]:
            if any(a is bt for a in mid.args):
                return False

            if isinstance(mid, Release) and not mid.observed:
                if any(k not in ('ssa', 'const') for k in arg_kinds):
                    return False

                for a, kind in zip(bt.args, arg_kinds):
                    if op_kills_src(mid, a, kind):
                        return False

                if mid.state is not None and any(v is bt for v in mid.state.values()):
                    if mid.state.callee is not None or any(v is bt for v in mid.state.drops):
                        return False
                    hot_releases_with_bt.append(mid)

            elif is_non_clobbering(mid):
                if mid.state is not None and any(v is bt for v in mid.state.values()):
                    return False

                for a, kind in zip(bt.args, arg_kinds):
                    if op_kills_src(mid, a, kind):
                        return False

            else:
                return False

        # Validate prefix of `b.ops` up to `i_kill`: `phi` is only guarded as exact tuple of length `n`, unpacked
        # via `TupleItem`, and closed via a single `Close(phi)` / non-observed `Release(phi)`.
        i_kill = -1
        for j, op in enumerate(b.ops):
            if any(v is phi for v in op.operands()):
                i_kill = j

        if i_kill < 0 or not _is_single_kill(b.ops[i_kill], phi):
            return False

        gt_op: GuardType | None = None
        gtl_op: GuardTupleLen | None = None
        ti_ops: list[TupleItem] = []
        sink_indices: set[int] = set()
        for j in range(i_kill):
            op = b.ops[j]
            if not is_non_clobbering(op):
                return False
            if not any(v is phi for v in op.operands()):
                continue

            if isinstance(op, GuardType) and op.cls is tuple and op.args[0] is phi and gt_op is None:
                gt_op = op
                sink_indices.add(j)

            elif isinstance(op, GuardTupleLen) and op.size == n and op.args[0] is phi and gtl_op is None:
                gtl_op = op
                sink_indices.add(j)

            elif isinstance(op, TupleItem) and op.args[0] is phi and 0 <= op.index < n:
                ti_ops.append(op)
                sink_indices.add(j)

            else:
                return False

        if (gt_op is None and phi.type is not tuple) or gtl_op is None or len({ti.index for ti in ti_ops}) != n:
            return False

        # Require `gt_op` and `gtl_op` states to only reference values defined in `p_cold` (dominated) or `phi`.
        # The standard post-call unpack state has `stack = [StackEntry(phi, owned=True)]` (plus any earlier slots
        # dominating `b`, hence dominating `p_cold`). Verify nothing defined inside `b` is in their states!
        b_defs = set(b.phis) | set(b.ops)
        gt_state = gt_op.state if gt_op is not None else None
        gtl_state = gtl_op.state
        if (gt_op is not None and gt_state is None) or gtl_state is None:
            return False

        for st_check in (gt_state, gtl_state):
            if st_check is not None and any(v in b_defs and v is not phi for v in st_check.values()):
                return False

        kill_op = b.ops[i_kill]
        if isinstance(kill_op, Release) and kill_op.state is not None:
            if any(v in b_defs and v is not phi for v in kill_op.state.values()):
                return False

        # Compute movable elements on `p_hot`.
        elem_counts: dict[Value, int] = {}
        for a in bt.args:
            elem_counts[a] = elem_counts.get(a, 0) + 1
        ti_by_index: dict[int, list[TupleItem]] = {}
        for ti in ti_ops:
            ti_by_index.setdefault(ti.index, []).append(ti)

        movable: set[int] = set()
        for k, (a, own) in enumerate(zip(bt.args, bt.owned)):
            if own and elem_counts[a] == 1 and len(ti_by_index.get(k, ())) == 1:
                if not any(v is a for m in p_hot.ops[i_bt + 1:] for v in m.operands()):
                    movable.add(k)

        # 1. Rewrite `p_hot`: delete or virtualize `bt`, materialize `h_vals` for each `TupleItem`, close unmoved.
        stolen = [a for a, own in zip(bt.args, bt.owned) if own]
        if any(own and k not in movable for k, own in enumerate(bt.owned)):
            return False

        if hot_releases_with_bt:
            vt = ta.cast(Op, graph.add(graph.arena.alloc(VirtualTuple, args=list(bt.args))))
            p_hot.ops[i_bt] = vt
            for rel in hot_releases_with_bt:
                if rel.state is not None:
                    rel.state = rel.state.replaced({bt: vt}, graph.arena)
                if stolen:
                    rel.args = [*rel.args, *stolen]
        else:
            del p_hot.ops[i_bt]

        hot_vals: dict[TupleItem, Value] = {}
        for ti in ti_ops:
            k = ti.index
            a = bt.args[k]
            if k in movable:
                hot_vals[ti] = a
            else:
                dup = ta.cast(Op, graph.add(graph.arena.alloc(Dup, args=[a], type=a.type)))
                p_hot.ops.append(dup)
                hot_vals[ti] = dup

        # 2. Sink unpack onto `p_cold` before `jump b`.
        cold_repl: dict[Value, Value] = {phi: v_other}
        if gt_op is not None and gt_state is not None:
            p_cold.ops.append(ta.cast(Op, graph.add(graph.arena.alloc(
                GuardType,
                args=[v_other], cls=tuple, version=gt_op.version, state=gt_state.replaced(cold_repl, graph.arena),
            ))))
        p_cold.ops.append(ta.cast(Op, graph.add(graph.arena.alloc(
            GuardTupleLen,
            args=[v_other], size=n, state=gtl_state.replaced(cold_repl, graph.arena),
        ))))
        cold_vals: dict[TupleItem, Value] = {}
        for ti in ti_ops:
            cti = ta.cast(Op, graph.add(graph.arena.alloc(TupleItem, args=[v_other], index=ti.index, type=ti.type)))
            p_cold.ops.append(cti)
            cold_vals[ti] = cti

        if isinstance(kill_op, Close):
            p_cold.ops.append(ta.cast(Op, graph.add(graph.arena.alloc(Close, args=[v_other]))))

        elif isinstance(kill_op, Release):
            p_cold.ops.append(ta.cast(Op, graph.add(graph.arena.alloc(
                Release,
                args=[v_other],
                at=kill_op.at,
                state=kill_op.state.replaced(cold_repl, graph.arena) if kill_op.state is not None else None,
            ))))

        # 3. Replace `phi` + sunk ops in `b` with per-element Phis.
        b.phis.remove(phi)
        repl: dict[Value, Value] = {}
        for ti in ti_ops:
            hv = hot_vals[ti]
            cv = cold_vals[ti]
            inc_pair = [hv, cv] if hot_idx == 0 else [cv, hv]
            new_phi = ta.cast(Phi, graph.add(graph.arena.alloc(
                Phi, incoming=inc_pair, rep=Rep.REF, type=ti.type or hv.type,
            )))
            b.phis.append(new_phi)
            repl[ti] = new_phi

        sink_indices.add(i_kill)
        b.ops = [op for j, op in enumerate(b.ops) if j not in sink_indices]
        graph.replace(repl)
        use_blocks.pop(phi, None)
        use_blocks.pop(bt, None)
        return True

    @staticmethod
    def _virtualize_seq_iters(graph: Graph, order: list[Block]) -> bool:
        cands: list[tuple[Block, GetIter]] = [
            (b, op)
            for b in order
            for op in b.ops
            if isinstance(op, GetIter) and op.kind in (tuple, list, bytes, array.array)
        ]
        if not cands:
            return False

        changed = False
        for def_block, gi in cands:
            if EscapeAnalysis._try_virtualize_seq_iter(graph, order, def_block, gi):
                changed = True

        return changed

    @staticmethod
    def _try_virtualize_seq_iter(graph: Graph, order: list[Block], def_block: Block, gi: GetIter) -> bool:
        try:
            i_def = def_block.ops.index(gi)
        except ValueError:
            return False

        seq = gi.args[0]
        seq_immortal = isinstance(seq, Const) and _is_immortal(seq.obj)

        # Check if an immediately-following single-arg non-observed Close(seq)/Release(seq) lets us steal `seq`
        # (skipping the 2nd-slot `Null()` emitted by 3.15 `GET_ITER` when still adjacent).
        steal_next: Op | None = None
        steal_idx = -1
        k_st = i_def + 1
        if k_st < len(def_block.ops) and isinstance(def_block.ops[k_st], Null):
            k_st += 1
        if k_st < len(def_block.ops):
            nxt = def_block.ops[k_st]
            if _is_single_kill(nxt, seq):
                steal_next = nxt
                steal_idx = k_st

        # Validate every single use of `gi` across the entire reachable graph.
        for_iters: list[ForIter] = []
        arg_kill_ops: list[Op] = []
        state_holders: list[Op | ForIter | Leave | Raise] = []

        for b in order:
            for phi in b.phis:
                if any(v is gi for v in phi.incoming):
                    return False

            for op in b.ops:
                if op is steal_next:
                    # Will be deleted when we steal `seq`; skip its `state.stack` check.
                    continue

                if any(a is gi for a in op.args):
                    if isinstance(op, Release) and not op.observed:
                        if op.state is not None and any(v is gi for v in op.state.values()):
                            return False
                        arg_kill_ops.append(op)

                    elif isinstance(op, Close) and seq_immortal:
                        arg_kill_ops.append(op)

                    else:
                        return False

                st = op.state
                if st is not None and any(v is gi for v in st.values()):
                    if any(v is gi for v in st.drops):
                        return False
                    if any(v is gi for _, v in st.pending) or any(v is gi for _, v in st.live):
                        return False
                    if st.callee is not None and any(v is gi for v in st.callee.values()):
                        return False
                    depths = [d for d, e in enumerate(st.stack) if e.value is gi]
                    if len(depths) != 1:
                        return False
                    d = depths[0]
                    ent = st.stack[d]
                    if not ent.owned or ent.local is not None or ent.dup:
                        return False

                    if st.callee is not None:
                        base = len(st.stack) - st.callee.chain()[0].window
                        if d >= base or _has_deeper_handler(d, [st.instr]):
                            return False
                    else:
                        if isinstance(op, Generic):
                            pops = op.instr.opinfo.pops(op.instr.oparg)
                            if d >= len(st.stack) - pops:
                                return False

                            if (
                                    op.instr.opinfo.name in _DEEP_STACK_GENERICS and
                                    d >= len(st.stack) - op.instr.oparg - 2
                            ):
                                return False

                        if isinstance(op, (LoadField, DeleteField, DictItem)) and op.landing is not None:
                            if op.landing.level > d:
                                return False

                        if _has_deeper_handler(d, _op_instrs(op)):
                            return False

                    state_holders.append(op)

            term = b.term
            if term is None:
                continue
            if not any(v is gi for v in term.operands()):
                continue
            if isinstance(term, (Return, Yield, Send)):
                return False

            if isinstance(term, (ForIter, Leave, Raise)):
                st = term.state
                if any(v is gi for v in st.drops):
                    return False
                if any(v is gi for _, v in st.pending) or any(v is gi for _, v in st.live):
                    return False
                if st.callee is not None and any(v is gi for v in st.callee.values()):
                    return False
                depths = [d for d, e in enumerate(st.stack) if e.value is gi]
                if len(depths) != 1:
                    return False
                d = depths[0]
                ent = st.stack[d]
                if not ent.owned or ent.local is not None or ent.dup:
                    return False

                if st.callee is not None:
                    base = len(st.stack) - st.callee.chain()[0].window
                    if d >= base or _has_deeper_handler(d, [st.instr]):
                        return False
                else:
                    instrs = [st.instr]
                    if isinstance(term, (ForIter, Raise)):
                        instrs.append(term.instr)
                    if _has_deeper_handler(d, instrs):
                        return False
                    if isinstance(term, ForIter) and d == len(st.stack) - 2 and isinstance(st.stack[-1].value, Null):
                        for_iters.append(term)

                state_holders.append(term)
            else:
                return False

        if not for_iters:
            return False

        array_body_loads: list[tuple[Block, LoadStack]] = []
        if gi.kind is array.array:
            if not (_ARR.valid and _ARR.sizeof_c_int == 4 and _ARR.sizeof_c_long_long == 8):
                return False
            item_vals: set[Value] = set()
            item_locals: set[int] = set()
            for fi in for_iters:
                body = fi.body
                if len(body.preds) != 1 or body.phis or not body.ops:
                    return False
                item_op = body.ops[0]
                if not isinstance(item_op, LoadStack) or item_op.depth != len(fi.state.stack):
                    return False
                array_body_loads.append((body, item_op))
                item_vals.add(item_op)
                if (
                        len(body.ops) >= 2 and
                        isinstance(body.ops[1], (StoreLocal, SwapLocal)) and
                        body.ops[1].args[0] is item_op
                ):
                    item_locals.add(body.ops[1].index)

            # Expand to Dup / LoadLocal aliases of the yielded element and require int (not float) consumption.
            for b in order:
                for op in b.ops:
                    if isinstance(op, Dup) and op.args[0] in item_vals:
                        item_vals.add(op)
                    elif isinstance(op, LoadLocal) and op.index in item_locals:
                        item_vals.add(op)
            has_unbox_int = False
            for b in order:
                for op in b.ops:
                    if isinstance(op, (UnboxFloat, UnboxNumber)) and op.args[0] in item_vals:
                        return False
                    if isinstance(op, UnboxInt) and op.args[0] in item_vals:
                        has_unbox_int = True
            if not has_unbox_int:
                return False

        unboxed_int = gi.kind is array.array

        # Commit rewrite:
        # 1. Obtain owned `seq_own` (stealing from `steal_next` if present, else emitting `Dup(seq)`).
        if steal_next is not None:
            seq_own = seq
            del def_block.ops[steal_idx]
            vsi = ta.cast(Op, graph.add(graph.arena.alloc(
                VirtualSeqIter, kind=gi.kind, unboxed_int=unboxed_int, args=[seq_own],
            )))
            def_block.ops[i_def] = vsi
        else:
            seq_own = ta.cast(Op, graph.add(graph.arena.alloc(Dup, args=[seq], type=gi.kind)))
            vsi = ta.cast(Op, graph.add(graph.arena.alloc(
                VirtualSeqIter, kind=gi.kind, unboxed_int=unboxed_int, args=[seq_own],
            )))
            def_block.ops[i_def:i_def + 1] = [seq_own, vsi]

        # 2. Rewrite `Release(gi, ...)` / `Close(gi)` args -> `seq_own`.
        for kop in arg_kill_ops:
            kop.args = [seq_own if a is gi else a for a in kop.args]

        # 3. Rewrite `FrameState.stack` occurrences of `gi` -> `vsi`.
        repl_state: dict[Value, Value] = {gi: vsi}
        for holder in state_holders:
            if holder.state is not None:
                holder.state = holder.state.replaced(repl_state, graph.arena)

        # 4. For unboxed integer `array.array` iteration, hand the yielded int through `RangeIdx -> BoxInt`.
        if array_body_loads:
            repl_items: dict[Value, Value] = {}
            for body, item_op in array_body_loads:
                ridx = ta.cast(Op, graph.add(graph.arena.alloc(RangeIdx)))
                rbox = ta.cast(Op, graph.add(graph.arena.alloc(BoxInt, args=[ridx])))
                body.ops[0:1] = [ridx, rbox]
                repl_items[item_op] = rbox
            graph.replace(repl_items)

        return True

    @staticmethod
    def _virtualize_list_slice_iters(graph: Graph, order: list[Block]) -> bool:
        """
        Eliminate `ListSlice` / `BytesSlice` / `tuple` `BINARY_SLICE` copy when immediately consumed by a
        `VirtualSeqIter(list|bytes|tuple)` whose loop body is non-clobbering and (for `list`) never mutates any
        list (`for x in xs[a:b]:`). Marks list-loop `BackEdge`s `deopt_on_pending` so signal handlers cannot mutate
        `xs` mid-loop, and redirects cold spliced `resumed` blocks inside the loop to `Leave` (materializing the
        exact pre-mutation slice on cold exits).
        """

        list_mut_ops = (ListAppend, ListExtend, StoreListInt, StoreListSlice, ListReversePrefix, CallC)
        cands: list[tuple[Block, VirtualSeqIter]] = [
            (b, op)
            for b in order
            for op in b.ops
            if (
                isinstance(op, VirtualSeqIter) and not op.reverse and not op.sliced and (
                    (op.kind is list and isinstance(op.args[0], ListSlice)) or
                    (op.kind is bytes and isinstance(op.args[0], BytesSlice)) or
                    (op.kind is tuple and isinstance(op.args[0], TupleSlice)) or
                    (
                        op.kind is tuple and isinstance(op.args[0], Leaf) and (
                            (op.args[0].instr.opinfo.name == 'BINARY_SLICE' and len(op.args[0].args) == 3) or
                            (
                                op.args[0].instr.opinfo.name == 'BINARY_OP' and op.args[0].instr.oparg == 26 and
                                len(op.args[0].args) == 2
                            )
                        )
                    )
                )
            )
        ]
        if not cands:
            return False

        idom = dominators(order)
        index = {b: i for i, b in enumerate(order)}

        def doms(a: Block, b: Block) -> bool:
            at: Block | None = b
            while at is not None:
                if at is a:
                    return True
                at = idom.get(at)

            return False

        changed = False
        for def_block, vsi in cands:
            if def_block not in index:
                continue
            sl = vsi.args[0]
            if not isinstance(sl, (ListSlice, BytesSlice, TupleSlice, Leaf)):
                continue
            is_tuple_sl = isinstance(sl, Leaf)
            is_immut_sl = isinstance(sl, (BytesSlice, TupleSlice, Leaf))

            try:
                i_sl = def_block.ops.index(sl)
                i_vsi = def_block.ops.index(vsi)
            except ValueError:
                continue

            if i_sl >= i_vsi:
                continue

            gt_sl: GuardType | None = None
            need_seq_gt = False
            tuple_bounds: tuple[int, int, int] | None = None
            if is_tuple_sl:
                seq_v = sl.args[0]
                if len(sl.args) == 3:
                    start_v, stop_v = sl.args[1], sl.args[2]
                    if not isinstance(start_v, Const) or not isinstance(stop_v, Const):
                        continue
                    s_obj, e_obj = start_v.obj, stop_v.obj
                else:
                    slc_v = sl.args[1]
                    if not isinstance(slc_v, Const) or type(slc_v.obj) is not slice or slc_v.obj.step is not None:
                        continue
                    s_obj, e_obj = slc_v.obj.start, slc_v.obj.stop
                has_seq_gt = (
                    seq_v.type is tuple or
                    any(
                        isinstance(o, GuardType) and o.cls is tuple and o.args[0] is seq_v and doms(b_gt, def_block)
                        for b_gt in order for o in b_gt.ops
                    )
                )
                if not has_seq_gt:
                    if sl.state is None:
                        continue
                    need_seq_gt = True
                if s_obj is not None and not (type(s_obj) is int and -_COMPACT_INT_LIMIT < s_obj < _COMPACT_INT_LIMIT):
                    continue
                if e_obj is not None and not (type(e_obj) is int and -_COMPACT_INT_LIMIT < e_obj < _COMPACT_INT_LIMIT):
                    continue
                none_mask_t = (1 if s_obj is None else 0) | (2 if e_obj is None else 0)
                tuple_bounds = (0 if s_obj is None else s_obj, 0 if e_obj is None else e_obj, none_mask_t)
                if i_sl + 1 < i_vsi:
                    cand_gt = def_block.ops[i_sl + 1]
                    if isinstance(cand_gt, GuardType) and cand_gt.cls is tuple and cand_gt.args[0] is sl:
                        gt_sl = cand_gt
                if need_seq_gt and gt_sl is None:
                    continue

            if any(
                mid is not gt_sl and (not is_non_clobbering(mid) or (not is_immut_sl and isinstance(mid, list_mut_ops)))
                for mid in def_block.ops[i_sl + 1:i_vsi]
            ):
                continue

            # `sl` must be used ONLY by `vsi`, optional `gt_sl`, and non-observed kills (`Close(sl)` / `Release(sl)`).
            sl_kills: list[Op] = []
            sl_bad = False
            for b in order:
                if any(v is sl for phi in b.phis for v in phi.incoming):
                    sl_bad = True
                    break

                for op in b.ops:
                    if op is sl or op is vsi or op is gt_sl:
                        continue

                    if op.state is not None and any(v is sl for v in op.state.values()):
                        sl_bad = True
                        break

                    if any(a is sl for a in op.args):
                        if (
                                isinstance(op, Close) or
                                (isinstance(op, Release) and not op.observed)
                        ):
                            sl_kills.append(op)
                        else:
                            sl_bad = True
                            break

                if sl_bad:
                    break

                if b.term is not None and any(v is sl for v in b.term.operands()):
                    sl_bad = True
                    break

            if sl_bad:
                continue

            # Locate the unique `ForIter` header driven by `vsi`.
            headers = [
                b for b in order
                if (
                    isinstance(b.term, ForIter) and b.term.state.callee is None and
                    len(b.term.state.stack) >= 2 and b.term.state.stack[-2].value is vsi
                )
            ]
            if len(headers) != 1:
                continue
            header = headers[0]
            if not (isinstance(def_block.term, Jump) and def_block.term.target is header):
                continue

            # Collect natural loop body of `header`.
            body: set[Block] = {header}
            for b in order:
                if header in b.successors() and doms(header, b):
                    work = [b]
                    while work:
                        at = work.pop()
                        if at in body:
                            continue
                        body.add(at)
                        work.extend(p for p in at.preds if p in index)

            if def_block in body or not all(doms(header, b) for b in body):
                continue

            # Identify redirectable cold `resumed` blocks inside `body`.
            resumed_redirs: list[tuple[Block, Block, int]] = []
            resumed_set: set[Block] = set()
            loop_ok = True
            for b in body:
                if any(isinstance(op, Resumed) for op in b.ops):
                    if (
                            len(b.ops) in (2, 3) and isinstance(b.ops[0], Resumed) and
                            (
                                isinstance(b.ops[1], CheckBreaker) or
                                (isinstance(b.ops[1], GuardType) and b.ops[1].args[0] is b.ops[0])
                            ) and
                            b.ops[1].state is not None and
                            (
                                len(b.ops) == 2 or
                                (isinstance(b.ops[2], GuardType) and b.ops[2].args[0] is b.ops[0])
                            ) and
                            isinstance(b.term, Jump) and b in b.term.target.preds and
                            len(b.term.target.preds) >= 2
                    ):
                        jb = b.term.target
                        c_i = jb.preds.index(b)
                        res_v = b.ops[0]
                        # Ensure `res_v` is not used outside `b` except in `jb.phis[*].incoming[c_i]`.
                        bad_res = False
                        for ob in order:
                            if ob is b:
                                continue

                            for op in ob.ops:
                                if any(v is res_v for v in op.operands()):
                                    bad_res = True
                                    break

                            if bad_res or (ob.term is not None and any(v is res_v for v in ob.term.operands())):
                                bad_res = True
                                break

                            for phi in ob.phis:
                                for pi, pv in enumerate(phi.incoming):
                                    if pv is res_v and not (ob is jb and pi == c_i):
                                        bad_res = True
                                        break

                        if not bad_res:
                            resumed_redirs.append((b, jb, c_i))
                            resumed_set.add(b)
                            continue

                    loop_ok = False
                    break

            if not loop_ok:
                continue

            # Check every non-resumed block in `body` is non-clobbering and (for `list`) non-list-mutating.
            back_edges: list[BackEdge] = []
            quiet_rels: list[Release] = []
            for b in body:
                if b in resumed_set:
                    continue

                for op in b.ops:
                    if isinstance(op, BackEdge):
                        back_edges.append(op)

                    elif isinstance(op, Release) and not op.observed and op.state is not None and \
                            op.state.callee is None:
                        if not is_immut_sl and not op.quiet:
                            # Promote SwapLocal / non-fresh releases to quiet (deopts before any __del__ runs).
                            if isinstance(op.args[0], (AllocInstance, CallRecord)):
                                loop_ok = False
                                break

                            quiet_rels.append(op)

                    elif not is_non_clobbering(op) or (not is_immut_sl and isinstance(op, list_mut_ops)):
                        loop_ok = False
                        break

                if not loop_ok:
                    break
                term = b.term
                if isinstance(term, (Jump, Branch, Return, Leave)):
                    pass

                elif isinstance(term, ForIter):
                    if b is not header:
                        it_ok = (
                            term.state.callee is None and len(term.state.stack) >= 2 and
                            isinstance(
                                term.state.stack[-2].value,
                                (
                                    VirtualSeqIter,
                                    VirtualRangeIter,
                                    VirtualTupleIter,
                                    VirtualEnumIter,
                                    VirtualDictIter,
                                    VirtualSetIter,
                                ),
                            )
                        )
                        if not it_ok:
                            loop_ok = False
                            break

                else:
                    loop_ok = False
                    break

            if not loop_ok:
                continue

            # Verify `vsi` is never held in any `FrameState` outside `body` (except cold `Leave` targets of `body`,
            # or non-clobbering preheader ops hoisted into `def_block` after `vsi`).
            for b in order:
                if b in body:
                    continue

                if b is def_block:
                    if (
                            any(v is vsi for op in b.ops[:i_vsi] for v in op.operands()) or
                            any(
                                (
                                    any(v is vsi for v in op.args) or
                                    not is_non_clobbering(op) or
                                    (not is_immut_sl and isinstance(op, list_mut_ops))
                                )
                                for op in b.ops[i_vsi + 1:]
                            ) or
                            (b.term is not None and any(v is vsi for v in b.term.operands()))
                    ):
                        loop_ok = False
                        break
                    continue

                if any(v is vsi for op in b.ops for v in op.operands()) or (
                        b.term is not None and any(v is vsi for v in b.term.operands())
                ):
                    if not (isinstance(b.term, Leave) and not b.ops):
                        loop_ok = False
                        break

            if not loop_ok:
                continue

            # Commit!
            dup = ta.cast(Op, graph.add(graph.arena.alloc(Dup, args=[sl.args[0]], type=vsi.kind)))
            if isinstance(sl, Leaf):
                st_i, sp_i, nm_t = check.not_none(tuple_bounds)
                c_start = ta.cast(Op, graph.add(graph.arena.alloc(ConstInt, value=st_i)))
                c_stop = ta.cast(Op, graph.add(graph.arena.alloc(ConstInt, value=sp_i)))
                rep_ops: list[Op] = []
                if need_seq_gt:
                    rep_ops.append(ta.cast(Op, graph.add(graph.arena.alloc(
                        GuardType,
                        cls=tuple,
                        version=check.not_none(gt_sl).version,
                        args=[sl.args[0]],
                        state=sl.state,
                    ))))
                rep_ops.extend((c_start, c_stop, dup))
                def_block.ops[i_sl:i_sl + 1] = rep_ops
                if gt_sl is not None:
                    def_block.ops.remove(gt_sl)
                vsi.sliced = True
                vsi.none_mask = nm_t
                vsi.args = [dup, c_start, c_stop]
            else:
                def_block.ops[i_sl] = dup
                vsi.sliced = True
                vsi.none_mask = sl.none_mask
                vsi.args = [dup, sl.args[1], sl.args[2]]

            for kop in sl_kills:
                kop.args = [dup if a is sl else a for a in kop.args]
            if not is_immut_sl:
                for be in back_edges:
                    be.deopt_on_pending = True
                for rel in quiet_rels:
                    rel.quiet = True

            # Redirect cold `resumed` blocks to `Leave` and prune their pred edges from join blocks.
            val_repl: dict[Value, Value] = {}
            by_jb: dict[Block, list[Block]] = {}
            for rb, jb, _ in resumed_redirs:
                cb = rb.ops[1]
                rb.ops = rb.ops[:1]
                rb.term = graph.arena.alloc(Leave, state=check.not_none(cb.state))
                by_jb.setdefault(jb, []).append(rb)

            for jb, rbs in by_jb.items():
                keep_i = [pi for pi, p in enumerate(jb.preds) if p not in rbs]
                jb.preds = [jb.preds[pi] for pi in keep_i]
                if len(jb.preds) == 1:
                    for q in jb.phis:
                        val_repl[q] = q.incoming[keep_i[0]]
                    jb.phis = []
                else:
                    for q in jb.phis:
                        q.incoming = [q.incoming[pi] for pi in keep_i]

            if val_repl:
                graph.replace(val_repl)
            changed = True
            break

        return changed

    @staticmethod
    def _simplify_dup_loop_phis(graph: Graph, order: list[Block]) -> bool:
        """
        Simplify purely-borrowed loop-invariant object Phis `v = phi(init, Dup(v))` (or `phi(init, phi(Dup(v), ...))`)
        to `init` (e.g. `next = next.maximize(p)` returning `self`), exposing `init` as loop-invariant for hoisting.
        """

        idom = dominators(order)
        where: dict[Value, Block] = {}
        for b in order:
            for phi in b.phis:
                where[phi] = b
            for op in b.ops:
                where[op] = b

        def doms(a: Block, b: Block) -> bool:
            at: Block | None = b
            while at is not None:
                if at is a:
                    return True
                at = idom.get(at)

            return False

        # Collect values used in an owned position anywhere in the graph.
        owned_vals: set[Value] = set()
        for b in order:
            for op in b.ops:
                if isinstance(op, (Close, Release, StoreLocal, SwapLocal)):
                    owned_vals.update(op.args)

                elif isinstance(op, StoreField) and op.owned:
                    owned_vals.add(op.args[1])

                elif isinstance(op, (BuildTuple, BuildList)):
                    for a, own in zip(op.args, op.owned):
                        if own:
                            owned_vals.add(a)

                elif isinstance(op, ListAppend) and op.owned:
                    owned_vals.add(op.args[1])

                elif isinstance(op, (VirtualSeqIter, VirtualEnumIter)):
                    owned_vals.add(op.args[0])

                elif isinstance(op, VirtualTupleIter):
                    owned_vals.update(op.args)

                if op.state is not None:
                    for e in op.state.stack:
                        if e.owned and not e.dup:
                            owned_vals.add(e.value)

                    owned_vals.update(op.state.drops)
                    for _, pv in op.state.pending:
                        owned_vals.add(pv)
                    for _, lv in op.state.live:
                        owned_vals.add(lv)

                    if op.state.callee is not None:
                        for cf in op.state.callee.chain():
                            for e in cf.stack:
                                if e.owned and not e.dup:
                                    owned_vals.add(e.value)

                            if cf.ctor_inst is not None:
                                owned_vals.add(cf.ctor_inst)

            term = b.term
            if isinstance(term, Return) and term.owned:
                owned_vals.add(term.value)

            elif isinstance(term, (ForIter, Leave, Raise, Yield, Send)) and term.state is not None:
                for e in term.state.stack:
                    if e.owned and not e.dup:
                        owned_vals.add(e.value)

                owned_vals.update(term.state.drops)
                for _, pv in term.state.pending:
                    owned_vals.add(pv)
                for _, lv in term.state.live:
                    owned_vals.add(lv)

        repl: dict[Value, Value] = {}
        changed = False
        for b in order:
            kept_phis: list[Phi] = []
            for phi in b.phis:
                if phi.rep is not Rep.REF or phi in owned_vals:
                    kept_phis.append(phi)
                    continue

                inits = [inc for inc in phi.incoming if not _same_phi_obj(inc, phi, set())]
                if len(inits) == 1 and inits[0] in where and doms(where[inits[0]], b):
                    # Verify `inits[0]` is stored into a local or otherwise kept alive (not killed before loop).
                    repl[phi] = inits[0]
                    changed = True
                    continue

                kept_phis.append(phi)

            b.phis = kept_phis

        if repl:
            graph.replace(repl)
        return changed

    @staticmethod
    def _virtualize_enum_iters(graph: Graph, order: list[Block]) -> bool:
        """
        Scalar-replace non-escaping top-level `for i, c in enumerate(seq):` (exact `list` or `tuple`, including
        polymorphic `list | tuple` via `GuardListOrTuple`) with `VirtualEnumIter` + `EnumIdx`, eliminating
        `PyEnumerateObject`, sequence iterator allocation, and per-iteration `(i, c)` 2-tuple allocation.
        """

        cands: list[tuple[Block, Call]] = [
            (b, op)
            for b in order
            for op in b.ops
            if (
                type(op) is Call and not op.kw and op.instr.oparg == 1 and len(op.args) == 3 and
                isinstance(op.args[0], Const) and op.args[0].obj is enumerate and
                isinstance(op.args[1], Null) and op.state is not None and op.state.callee is None
            )
        ]
        if not cands:
            return False

        changed = False
        for def_block, call_op in cands:
            if EscapeAnalysis._try_virtualize_enum_iter(graph, order, def_block, call_op):
                changed = True

        return changed

    @staticmethod
    def _try_virtualize_enum_iter(graph: Graph, order: list[Block], def_block: Block, call_op: Call) -> bool:
        try:
            i_def = def_block.ops.index(call_op)
        except ValueError:
            return False

        st_call = call_op.state
        if st_call is None or len(st_call.stack) < 3:
            return False
        fn_ent, null_ent, seq_ent = st_call.stack[-3], st_call.stack[-2], st_call.stack[-1]
        seq = call_op.args[2]
        if (
                fn_ent.owned or null_ent.owned or seq_ent.value is not seq or
                seq_ent.local is not None or seq_ent.dup or
                isinstance(seq, (VirtualTuple, VirtualEmptyDict, VirtualBoundMethod))
        ):
            return False

        if seq.rep is not Rep.REF:
            return False

        # Skip optional immediately-following CheckBreaker, GuardNoFrameObject, and GuardType(enumerate, call_op).
        skip_ops: set[Op] = set()
        k = i_def + 1
        if k < len(def_block.ops) and isinstance(def_block.ops[k], CheckBreaker):
            skip_ops.add(def_block.ops[k])
            k += 1

        if k < len(def_block.ops) and isinstance(def_block.ops[k], GuardNoFrameObject):
            skip_ops.add(def_block.ops[k])
            k += 1

        if k < len(def_block.ops):
            maybe_gt = def_block.ops[k]
            if isinstance(maybe_gt, GuardType) and maybe_gt.cls is enumerate and maybe_gt.args[0] is call_op:
                skip_ops.add(maybe_gt)

        seq_immortal = isinstance(seq, Const) and _is_immortal(seq.obj)
        for_iters: list[ForIter] = []
        arg_kill_ops: list[Op] = []
        state_holders: list[Op | ForIter | Leave | Raise] = []

        for b in order:
            for phi in b.phis:
                if any(v is call_op for v in phi.incoming):
                    return False

            for op in b.ops:
                if op is call_op or op in skip_ops:
                    continue

                if any(a is call_op for a in op.args):
                    if isinstance(op, Release) and not op.observed:
                        if op.state is not None and any(v is call_op for v in op.state.values()):
                            return False
                        arg_kill_ops.append(op)

                    elif isinstance(op, Close) and seq_immortal:
                        arg_kill_ops.append(op)

                    else:
                        return False

                st = op.state
                if st is not None and any(v is call_op for v in st.values()):
                    if any(v is call_op for v in st.drops):
                        return False
                    if any(v is call_op for _, v in st.pending) or any(v is call_op for _, v in st.live):
                        return False
                    if st.callee is not None and any(v is call_op for v in st.callee.values()):
                        return False
                    depths = [d for d, e in enumerate(st.stack) if e.value is call_op]
                    if len(depths) != 1:
                        return False
                    d = depths[0]
                    ent = st.stack[d]
                    if not ent.owned or ent.local is not None or ent.dup:
                        return False

                    if st.callee is not None:
                        base = len(st.stack) - st.callee.chain()[0].window
                        if d >= base or _has_deeper_handler(d, [st.instr]):
                            return False
                    else:
                        if isinstance(op, Generic):
                            pops = op.instr.opinfo.pops(op.instr.oparg)
                            if d >= len(st.stack) - pops:
                                return False

                            if (
                                    op.instr.opinfo.name in _DEEP_STACK_GENERICS and
                                    d >= len(st.stack) - op.instr.oparg - 2
                            ):
                                return False

                        if isinstance(op, (LoadField, DeleteField, DictItem)) and op.landing is not None:
                            if op.landing.level > d:
                                return False

                        if _has_deeper_handler(d, _op_instrs(op)):
                            return False

                    state_holders.append(op)

            term = b.term
            if term is None or not any(v is call_op for v in term.operands()):
                continue
            if isinstance(term, (Return, Yield, Send)):
                return False

            if isinstance(term, (ForIter, Leave, Raise)):
                st = term.state
                if any(v is call_op for v in st.drops):
                    return False
                if any(v is call_op for _, v in st.pending) or any(v is call_op for _, v in st.live):
                    return False
                if st.callee is not None and any(v is call_op for v in st.callee.values()):
                    return False
                depths = [d for d, e in enumerate(st.stack) if e.value is call_op]
                if len(depths) != 1:
                    return False
                d = depths[0]
                ent = st.stack[d]
                if not ent.owned or ent.local is not None or ent.dup:
                    return False

                if st.callee is not None:
                    base = len(st.stack) - st.callee.chain()[0].window
                    if d >= base or _has_deeper_handler(d, [st.instr]):
                        return False
                else:
                    instrs = [st.instr]
                    if isinstance(term, (ForIter, Raise)):
                        instrs.append(term.instr)
                    if _has_deeper_handler(d, instrs):
                        return False
                    if isinstance(term, ForIter) and d == len(st.stack) - 2 and isinstance(st.stack[-1].value, Null):
                        for_iters.append(term)

                state_holders.append(term)
            else:
                return False

        if not for_iters:
            return False

        # Validate every `ForIter` body unpacks the yielded `(i, c)` 2-tuple immediately via `UNPACK_SEQUENCE 2`
        # and drops the pair cleanly (`LoadStack -> GuardType tuple -> GuardTupleLen 2 -> TupleItem [0|1] -> Close`).
        use_blocks = _build_use_blocks(order)
        body_plans: list[tuple[Block, LoadStack, set[Op], TupleItem, TupleItem]] = []
        for fi in for_iters:
            body = fi.body
            if len(body.preds) != 1 or body.phis or not body.ops:
                return False
            pair_op = body.ops[0]
            if not isinstance(pair_op, LoadStack) or pair_op.depth != len(fi.state.stack):
                return False
            if use_blocks.get(pair_op) != {body}:
                return False
            if body.term is not None and any(v is pair_op for v in body.term.operands()):
                return False

            i_close = -1
            for j in range(1, len(body.ops)):
                if any(v is pair_op for v in body.ops[j].operands()):
                    i_close = j

            if i_close < 0 or not _is_single_kill(body.ops[i_close], pair_op):
                return False

            gt_op: GuardType | None = None
            gtl_op: GuardTupleLen | None = None
            ti0: TupleItem | None = None
            ti1: TupleItem | None = None
            to_del: set[Op] = {body.ops[i_close]}
            for j in range(1, i_close):
                mid = body.ops[j]
                if not is_non_clobbering(mid):
                    return False

                if any(a is pair_op for a in mid.args):
                    if isinstance(mid, GuardType) and mid.cls is tuple and mid.args[0] is pair_op and gt_op is None:
                        gt_op = mid
                        to_del.add(mid)
                        continue

                    if isinstance(mid, GuardTupleLen) and mid.size == 2 and mid.args[0] is pair_op and gtl_op is None:
                        gtl_op = mid
                        to_del.add(mid)
                        continue

                    if isinstance(mid, TupleItem) and mid.args[0] is pair_op and mid.index == 0 and ti0 is None:
                        ti0 = mid
                        to_del.add(mid)
                        continue

                    if isinstance(mid, TupleItem) and mid.args[0] is pair_op and mid.index == 1 and ti1 is None:
                        ti1 = mid
                        to_del.add(mid)
                        continue

                    return False

                if mid.state is not None and any(v is pair_op for v in mid.state.values()):
                    return False

            if ti0 is None or ti1 is None:
                return False
            body_plans.append((body, pair_op, to_del, ti0, ti1))

        # Commit rewrite:
        cls = seq.type if seq.type in (list, tuple) else None
        insert_ops: list[Op] = []
        if cls is None:
            insert_ops.append(ta.cast(Op, graph.add(graph.arena.alloc(GuardListOrTuple, args=[seq], state=st_call))))

        if seq_ent.owned:
            seq_own: Value = seq
        else:
            dup_op = ta.cast(Op, graph.add(graph.arena.alloc(Dup, args=[seq], type=cls)))
            seq_own = dup_op
            insert_ops.append(dup_op)

        vei = ta.cast(Op, graph.add(graph.arena.alloc(VirtualEnumIter, kind=cls, args=[seq_own])))
        insert_ops.append(vei)

        end_del = i_def + 1 + len(skip_ops)
        def_block.ops[i_def:end_del] = insert_ops

        for kop in arg_kill_ops:
            kop.args = [seq_own if a is call_op else a for a in kop.args]

        repl_state: dict[Value, Value] = {call_op: vei}
        for holder in state_holders:
            if holder.state is not None:
                holder.state = holder.state.replaced(repl_state, graph.arena)

        repl_items: dict[Value, Value] = {}
        for body, pair_op, to_del, ti0, ti1 in body_plans:
            pair_op.type = None
            eidx = ta.cast(Op, graph.add(graph.arena.alloc(EnumIdx)))
            ebox = ta.cast(Op, graph.add(graph.arena.alloc(BoxInt, args=[eidx])))
            new_body_ops: list[Op] = [pair_op, eidx, ebox]
            for op in body.ops[1:]:
                if op not in to_del:
                    new_body_ops.append(op)

            body.ops = new_body_ops
            repl_items[ti0] = ebox
            repl_items[ti1] = pair_op

        graph.replace(repl_items)
        return True

    @staticmethod
    def _virtualize_dict_iters(graph: Graph, order: list[Block]) -> bool:
        """
        Scalar-replace non-escaping top-level `for k in d:`, `for k in d.keys():`, `for v in d.values():`, and
        `for k, v in d.items():` with `VirtualDictIter` (+ `DictIterVal` for unpacked `.items()`), eliminating
        dict views, `dict_*iterator` objects, and per-iteration `(k, v)` 2-tuple allocations.
        """

        dict_view_modes: dict[object, tuple[int, type, bool]] = {
            dict.keys: (0, type({}.keys()), False),
            dict.values: (1, type({}.values()), False),
            dict.items: (2, type({}.items()), False),
            frozendict.keys: (0, type({}.keys()), True),
            frozendict.values: (1, type({}.values()), True),
            frozendict.items: (2, type({}.items()), True),
        }
        view_cands: list[tuple[Block, CallC, int, type, bool]] = [
            (b, op, *dict_view_modes[op.args[0].obj])
            for b in order
            for op in b.ops
            if (
                isinstance(op, CallC) and op.pure and op.method and op.target is not None and
                len(op.args) == 2 and isinstance(op.args[0], Const) and op.args[0].obj in dict_view_modes
            )
        ]
        changed = False
        for def_block, call_op, mode, view_cls, frozen in view_cands:
            if EscapeAnalysis._try_virtualize_dict_view_iter(
                    graph, order, def_block, call_op, mode, view_cls, frozen=frozen,
            ):
                changed = True

        key_cands: list[tuple[Block, GetIter]] = [
            (b, op)
            for b in order
            for op in b.ops
            if isinstance(op, GetIter) and op.kind in (dict, frozendict)
        ]
        for def_block, gi in key_cands:
            if EscapeAnalysis._try_virtualize_dict_iter(graph, order, def_block, gi):
                changed = True

        return changed

    @staticmethod
    def _virtualize_set_iters(graph: Graph, order: list[Block]) -> bool:
        """
        Scalar-replace non-escaping top-level `for x in s:` over exact `set` or `frozenset` with `VirtualSetIter`,
        eliminating `set_iterator` GC allocations and `setiter_iternext` C calls.
        """

        cands: list[tuple[Block, GetIter]] = [
            (b, op)
            for b in order
            for op in b.ops
            if isinstance(op, GetIter) and op.kind in (set, frozenset)
        ]
        changed = False
        for def_block, gi in cands:
            if EscapeAnalysis._try_virtualize_set_iter(graph, order, def_block, gi):
                changed = True
        return changed

    @staticmethod
    def _try_virtualize_set_iter(graph: Graph, order: list[Block], def_block: Block, gi: GetIter) -> bool:
        try:
            i_def = def_block.ops.index(gi)
        except ValueError:
            return False

        s_val = gi.args[0]
        if s_val.rep is not Rep.REF or isinstance(s_val, (VirtualTuple, VirtualEmptyDict, VirtualBoundMethod)):
            return False
        steal_next: Op | None = None
        null_op: Op | None = None
        k_st = i_def + 1
        if k_st < len(def_block.ops) and isinstance(def_block.ops[k_st], Null):
            null_op = def_block.ops[k_st]
            k_st += 1
        if k_st < len(def_block.ops) and _is_single_kill(def_block.ops[k_st], s_val):
            steal_next = def_block.ops[k_st]
        skip_ops: set[Op] = {steal_next} if steal_next is not None else set()
        checked = EscapeAnalysis._check_dict_iter_uses(order, gi, skip_ops)
        if checked is None:
            return False
        _, arg_kill_ops, state_holders = checked
        insert_ops: list[Op] = []
        frozen = gi.kind is frozenset
        if steal_next is not None:
            s_own: Value = s_val
            end_del = k_st + 1
        else:
            dup_op = ta.cast(Op, graph.add(graph.arena.alloc(Dup, args=[s_val], type=frozenset if frozen else set)))
            s_own = dup_op
            insert_ops.append(dup_op)
            end_del = i_def + 1
            null_op = None

        vsi = ta.cast(Op, graph.add(graph.arena.alloc(VirtualSetIter, frozen=frozen, args=[s_own])))
        insert_ops.append(vsi)
        if null_op is not None:
            insert_ops.append(null_op)
        def_block.ops[i_def:end_del] = insert_ops
        for kop in arg_kill_ops:
            kop.args = [s_own if a is gi else a for a in kop.args]
        repl_state: dict[Value, Value] = {gi: vsi}
        for holder in state_holders:
            if holder.state is not None:
                holder.state = holder.state.replaced(repl_state, graph.arena)

        return True

    @staticmethod
    def _check_dict_iter_uses(
            order: list[Block],
            it_op: Op,
            skip_ops: set[Op],
    ) -> tuple[list[ForIter], list[Op], list[Op | ForIter | Leave | Raise]] | None:
        for_iters: list[ForIter] = []
        arg_kill_ops: list[Op] = []
        state_holders: list[Op | ForIter | Leave | Raise] = []

        for b in order:
            for phi in b.phis:
                if any(v is it_op for v in phi.incoming):
                    return None

            for op in b.ops:
                if op is it_op or op in skip_ops:
                    continue

                if any(a is it_op for a in op.args):
                    if isinstance(op, Release) and not op.observed:
                        if op.state is not None and any(v is it_op for v in op.state.values()):
                            return None
                        arg_kill_ops.append(op)
                    else:
                        return None

                st = op.state
                if st is not None and any(v is it_op for v in st.values()):
                    if any(v is it_op for v in st.drops):
                        return None
                    if any(v is it_op for _, v in st.pending) or any(v is it_op for _, v in st.live):
                        return None
                    if st.callee is not None and any(v is it_op for v in st.callee.values()):
                        return None
                    depths = [d for d, e in enumerate(st.stack) if e.value is it_op]
                    if len(depths) != 1:
                        return None
                    d = depths[0]
                    ent = st.stack[d]
                    if not ent.owned or ent.local is not None or ent.dup:
                        return None

                    if st.callee is not None:
                        base = len(st.stack) - st.callee.chain()[0].window
                        if d >= base or _has_deeper_handler(d, [st.instr]):
                            return None
                    else:
                        if isinstance(op, Generic):
                            pops = op.instr.opinfo.pops(op.instr.oparg)
                            if d >= len(st.stack) - pops:
                                return None

                            if (
                                    op.instr.opinfo.name in _DEEP_STACK_GENERICS and
                                    d >= len(st.stack) - op.instr.oparg - 2
                            ):
                                return None

                        if isinstance(op, (LoadField, DeleteField, DictItem)) and op.landing is not None:
                            if op.landing.level > d:
                                return None

                        if _has_deeper_handler(d, _op_instrs(op)):
                            return None

                    state_holders.append(op)

            term = b.term
            if term is None or not any(v is it_op for v in term.operands()):
                continue
            if isinstance(term, (Return, Yield, Send)):
                return None

            if isinstance(term, (ForIter, Leave, Raise)):
                st = term.state
                if any(v is it_op for v in st.drops):
                    return None
                if any(v is it_op for _, v in st.pending) or any(v is it_op for _, v in st.live):
                    return None
                if st.callee is not None and any(v is it_op for v in st.callee.values()):
                    return None
                depths = [d for d, e in enumerate(st.stack) if e.value is it_op]
                if len(depths) != 1:
                    return None
                d = depths[0]
                ent = st.stack[d]
                if not ent.owned or ent.local is not None or ent.dup:
                    return None

                if st.callee is not None:
                    base = len(st.stack) - st.callee.chain()[0].window
                    if d >= base or _has_deeper_handler(d, [st.instr]):
                        return None
                else:
                    instrs = [st.instr]
                    if isinstance(term, (ForIter, Raise)):
                        instrs.append(term.instr)
                    if _has_deeper_handler(d, instrs):
                        return None
                    if isinstance(term, ForIter) and d == len(st.stack) - 2 and isinstance(st.stack[-1].value, Null):
                        for_iters.append(term)

                state_holders.append(term)
            else:
                return None

        if not for_iters:
            return None
        return for_iters, arg_kill_ops, state_holders

    @staticmethod
    def _try_virtualize_dict_iter(graph: Graph, order: list[Block], def_block: Block, gi: GetIter) -> bool:
        try:
            i_def = def_block.ops.index(gi)
        except ValueError:
            return False

        d_val = gi.args[0]
        if d_val.rep is not Rep.REF or isinstance(d_val, (VirtualTuple, VirtualEmptyDict, VirtualBoundMethod)):
            return False
        steal_next: Op | None = None
        null_op: Op | None = None
        k_st = i_def + 1
        if k_st < len(def_block.ops) and isinstance(def_block.ops[k_st], Null):
            null_op = def_block.ops[k_st]
            k_st += 1
        if k_st < len(def_block.ops) and _is_single_kill(def_block.ops[k_st], d_val):
            steal_next = def_block.ops[k_st]
        skip_ops: set[Op] = {steal_next} if steal_next is not None else set()
        checked = EscapeAnalysis._check_dict_iter_uses(order, gi, skip_ops)
        if checked is None:
            return False
        _, arg_kill_ops, state_holders = checked
        insert_ops: list[Op] = []
        frozen = gi.kind is frozendict
        if steal_next is not None:
            d_own: Value = d_val
            end_del = k_st + 1
        else:
            dup_op = ta.cast(Op, graph.add(graph.arena.alloc(Dup, args=[d_val], type=frozendict if frozen else dict)))
            d_own = dup_op
            insert_ops.append(dup_op)
            end_del = i_def + 1
            null_op = None

        vdi = ta.cast(Op, graph.add(graph.arena.alloc(VirtualDictIter, mode=0, frozen=frozen, args=[d_own])))
        insert_ops.append(vdi)
        if null_op is not None:
            insert_ops.append(null_op)
        def_block.ops[i_def:end_del] = insert_ops
        for kop in arg_kill_ops:
            kop.args = [d_own if a is gi else a for a in kop.args]
        repl_state: dict[Value, Value] = {gi: vdi}
        for holder in state_holders:
            if holder.state is not None:
                holder.state = holder.state.replaced(repl_state, graph.arena)

        return True

    @staticmethod
    def _try_virtualize_dict_view_iter(
            graph: Graph,
            order: list[Block],
            def_block: Block,
            call_op: CallC,
            mode: int,
            view_cls: type,
            *,
            frozen: bool = False,
    ) -> bool:
        try:
            i_call = def_block.ops.index(call_op)
        except ValueError:
            return False

        d_val = call_op.args[1]
        if d_val.rep is not Rep.REF or isinstance(d_val, (VirtualTuple, VirtualEmptyDict, VirtualBoundMethod)):
            return False

        del_ops: set[Op] = {call_op}
        k = i_call + 1
        if k < len(def_block.ops):
            maybe_gt = def_block.ops[k]
            if isinstance(maybe_gt, GuardType) and maybe_gt.cls is view_cls and maybe_gt.args[0] is call_op:
                del_ops.add(maybe_gt)
                k += 1

        if k >= len(def_block.ops):
            return False
        gi = def_block.ops[k]
        if not isinstance(gi, GetIter) or gi.args[0] is not call_op or gi.kind not in (view_cls, None):
            return False
        del_ops.add(gi)
        k += 1
        if k < len(def_block.ops) and isinstance(def_block.ops[k], Null):
            k += 1
        if k < len(def_block.ops) and _is_single_kill(def_block.ops[k], call_op):
            del_ops.add(def_block.ops[k])

        # Verify `call_op` (the dict view) has zero uses anywhere outside `del_ops`.
        for b in order:
            for phi in b.phis:
                if any(v is call_op for v in phi.incoming):
                    return False

            for op in b.ops:
                if op in del_ops:
                    continue
                if any(v is call_op for v in op.operands()):
                    return False

            if b.term is not None and any(v is call_op for v in b.term.operands()):
                return False

        checked = EscapeAnalysis._check_dict_iter_uses(order, gi, del_ops)
        if checked is None:
            return False
        for_iters, arg_kill_ops, state_holders = checked

        body_plans: list[tuple[Block, LoadStack, set[Op], TupleItem, TupleItem]] = []
        if mode == 2:
            use_blocks = _build_use_blocks(order)
            for fi in for_iters:
                body = fi.body
                if len(body.preds) != 1 or body.phis or not body.ops:
                    return False
                pair_op = body.ops[0]
                if not isinstance(pair_op, LoadStack) or pair_op.depth != len(fi.state.stack):
                    return False
                if use_blocks.get(pair_op) != {body}:
                    return False
                if body.term is not None and any(v is pair_op for v in body.term.operands()):
                    return False
                i_close = -1
                for j in range(1, len(body.ops)):
                    if any(v is pair_op for v in body.ops[j].operands()):
                        i_close = j

                if i_close < 0 or not _is_single_kill(body.ops[i_close], pair_op):
                    return False
                gt_op: GuardType | None = None
                gtl_op: GuardTupleLen | None = None
                ti0: TupleItem | None = None
                ti1: TupleItem | None = None
                to_del: set[Op] = {body.ops[i_close]}
                for j in range(1, i_close):
                    mid = body.ops[j]
                    if not is_non_clobbering(mid):
                        return False

                    if any(a is pair_op for a in mid.args):
                        if isinstance(mid, GuardType) and mid.cls is tuple and mid.args[0] is pair_op and gt_op is None:
                            gt_op = mid
                            to_del.add(mid)
                            continue

                        if (
                                isinstance(mid, GuardTupleLen) and mid.size == 2 and
                                mid.args[0] is pair_op and gtl_op is None
                        ):
                            gtl_op = mid
                            to_del.add(mid)
                            continue

                        if isinstance(mid, TupleItem) and mid.args[0] is pair_op and mid.index == 0 and ti0 is None:
                            ti0 = mid
                            to_del.add(mid)
                            continue

                        if isinstance(mid, TupleItem) and mid.args[0] is pair_op and mid.index == 1 and ti1 is None:
                            ti1 = mid
                            to_del.add(mid)
                            continue

                        return False

                    if mid.state is not None and any(v is pair_op for v in mid.state.values()):
                        return False

                if ti0 is None or ti1 is None:
                    return False
                body_plans.append((body, pair_op, to_del, ti0, ti1))

        # Commit rewrite:
        d_own = ta.cast(Op, graph.add(graph.arena.alloc(Dup, args=[d_val], type=frozendict if frozen else dict)))
        vdi = ta.cast(Op, graph.add(graph.arena.alloc(VirtualDictIter, mode=mode, frozen=frozen, args=[d_own])))
        new_def_ops: list[Op] = []
        for op in def_block.ops:
            if op is call_op:
                new_def_ops.append(d_own)
                new_def_ops.append(vdi)

            elif op not in del_ops:
                new_def_ops.append(op)

        def_block.ops = new_def_ops

        for kop in arg_kill_ops:
            kop.args = [d_own if a is gi else a for a in kop.args]
        repl_state: dict[Value, Value] = {gi: vdi}
        for holder in state_holders:
            if holder.state is not None:
                holder.state = holder.state.replaced(repl_state, graph.arena)

        if mode == 2:
            repl_items: dict[Value, Value] = {}
            for body, pair_op, to_del, ti0, ti1 in body_plans:
                pair_op.type = None
                dval = ta.cast(Op, graph.add(graph.arena.alloc(DictIterVal)))
                new_body_ops: list[Op] = [pair_op, dval]
                for op in body.ops[1:]:
                    if op not in to_del:
                        new_body_ops.append(op)

                body.ops = new_body_ops
                repl_items[ti0] = pair_op
                repl_items[ti1] = dval

            graph.replace(repl_items)

        return True

    @staticmethod
    def _virtualize_range_iters(graph: Graph, order: list[Block]) -> bool:
        """
        Scalar-replace non-escaping top-level `for i in range(a[, b[, c]]):` and constant global `range`
        loops (`for i in RANGE_CONST:`) with `VirtualRangeIter` + `RangeIdx`, eliminating `PyRangeObject`,
        `PyRangeIterObject`, `CheckBreaker`, `GuardType(range)`, `GetIter`, and per-iteration `_unique` /
        unboxing overhead.
        """

        cands: list[tuple[Block, Call | CallC]] = [
            (b, op)
            for b in order
            for op in b.ops
            if (
                ((type(op) is Call and not op.kw) or (type(op) is CallC and op.pure)) and
                op.instr.oparg in (1, 2, 3) and
                len(op.args) == op.instr.oparg + 2 and
                isinstance(op.args[0], Const) and op.args[0].obj is range and
                isinstance(op.args[1], Null) and op.state is not None and op.state.callee is None
            )
        ]
        const_cands: list[tuple[Block, GetIter]] = [
            (b, op)
            for b in order
            for op in b.ops
            if (
                type(op) is GetIter and op.kind is range and len(op.args) == 1 and
                isinstance(op.args[0], Const) and type(op.args[0].obj) is range and
                op.args[0].obj.step != 0 and
                -_COMPACT_INT_LIMIT < op.args[0].obj.start < _COMPACT_INT_LIMIT and
                -_COMPACT_INT_LIMIT < op.args[0].obj.stop < _COMPACT_INT_LIMIT and
                -_COMPACT_INT_LIMIT < op.args[0].obj.step < _COMPACT_INT_LIMIT and
                (op.state is None or op.state.callee is None)
            )
        ]
        if not cands and not const_cands:
            return False

        changed = False
        for def_block, call_op in cands:
            if EscapeAnalysis._try_virtualize_range_iter(graph, order, def_block, call_op):
                changed = True

        for def_block, gi_op in const_cands:
            if EscapeAnalysis._try_virtualize_const_range_iter(graph, order, def_block, gi_op):
                changed = True

        return changed

    @staticmethod
    def _validate_range_iter_uses(
            order: list[Block],
            gi: GetIter,
            replaced_ops: set[Op],
            *,
            dead_val: Value | None = None,
    ) -> tuple[
        list[tuple[Block, Op]],
        list[Op | ForIter | Leave | Raise],
        list[tuple[Block, LoadStack]],
    ] | None:
        """Validate every use of range iterator `gi` (and optional eliminated `dead_val`) across `order`."""

        for_iters: list[ForIter] = []
        kill_locs: list[tuple[Block, Op]] = []
        state_holders: list[Op | ForIter | Leave | Raise] = []

        for b in order:
            for phi in b.phis:
                if any((dead_val is not None and v is dead_val) or v is gi for v in phi.incoming):
                    return None

            for op in b.ops:
                if op in replaced_ops:
                    continue
                if dead_val is not None and any(v is dead_val for v in op.operands()):
                    return None

                if any(a is gi for a in op.args):
                    if _is_single_kill(op, gi):
                        kill_locs.append((b, op))
                        continue

                    return None

                st = op.state
                if st is not None and any(v is gi for v in st.values()):
                    if any(v is gi for v in st.drops):
                        return None
                    if any(v is gi for _, v in st.pending) or any(v is gi for _, v in st.live):
                        return None
                    if st.callee is not None and any(v is gi for v in st.callee.values()):
                        return None
                    depths = [d for d, e in enumerate(st.stack) if e.value is gi]
                    if len(depths) != 1:
                        return None
                    d = depths[0]
                    ent = st.stack[d]
                    if not ent.owned or ent.local is not None or ent.dup:
                        return None

                    if st.callee is not None:
                        base = len(st.stack) - st.callee.chain()[0].window
                        if d >= base or _has_deeper_handler(d, [st.instr]):
                            return None
                    else:
                        if isinstance(op, Generic):
                            pops = op.instr.opinfo.pops(op.instr.oparg)
                            if d >= len(st.stack) - pops:
                                return None

                            if (
                                    op.instr.opinfo.name in _DEEP_STACK_GENERICS and
                                    d >= len(st.stack) - op.instr.oparg - 2
                            ):
                                return None

                        if isinstance(op, (LoadField, DeleteField, DictItem)) and op.landing is not None:
                            if op.landing.level > d:
                                return None

                        if _has_deeper_handler(d, _op_instrs(op)):
                            return None

                    state_holders.append(op)

            term = b.term
            if term is None:
                continue
            if dead_val is not None and any(v is dead_val for v in term.operands()):
                return None
            if not any(v is gi for v in term.operands()):
                continue
            if isinstance(term, (Return, Yield, Send)):
                return None

            if isinstance(term, (ForIter, Leave, Raise)):
                st = term.state
                if any(v is gi for v in st.drops):
                    return None
                if any(v is gi for _, v in st.pending) or any(v is gi for _, v in st.live):
                    return None
                if st.callee is not None and any(v is gi for v in st.callee.values()):
                    return None
                depths = [d for d, e in enumerate(st.stack) if e.value is gi]
                if len(depths) != 1:
                    return None
                d = depths[0]
                ent = st.stack[d]
                if not ent.owned or ent.local is not None or ent.dup:
                    return None

                if st.callee is not None:
                    base = len(st.stack) - st.callee.chain()[0].window
                    if d >= base or _has_deeper_handler(d, [st.instr]):
                        return None
                else:
                    instrs = [st.instr]
                    if isinstance(term, (ForIter, Raise)):
                        instrs.append(term.instr)
                    if _has_deeper_handler(d, instrs):
                        return None
                    if isinstance(term, ForIter) and d == len(st.stack) - 2 and isinstance(st.stack[-1].value, Null):
                        for_iters.append(term)

                state_holders.append(term)
            else:
                return None

        if not for_iters:
            return None

        # Validate every `ForIter` body begins with `LoadStack(depth)` for the yielded int.
        body_loads: list[tuple[Block, LoadStack]] = []
        for fi in for_iters:
            body = fi.body
            if len(body.preds) != 1 or body.phis or not body.ops:
                return None
            item_op = body.ops[0]
            if not isinstance(item_op, LoadStack) or item_op.depth != len(fi.state.stack):
                return None
            body_loads.append((body, item_op))

        return (kill_locs, state_holders, body_loads)

    @staticmethod
    def _try_virtualize_const_range_iter(graph: Graph, order: list[Block], def_block: Block, gi: GetIter) -> bool:
        try:
            i_gi = def_block.ops.index(gi)
        except ValueError:
            return False

        r = ta.cast(range, ta.cast(Const, gi.args[0]).obj)
        validated = EscapeAnalysis._validate_range_iter_uses(order, gi, {gi})
        if validated is None:
            return False
        kill_locs, state_holders, body_loads = validated

        c_start = ta.cast(Op, graph.add(graph.arena.alloc(ConstInt, value=r.start)))
        c_stop = ta.cast(Op, graph.add(graph.arena.alloc(ConstInt, value=r.stop)))
        c_step = ta.cast(Op, graph.add(graph.arena.alloc(ConstInt, value=r.step)))
        vri = ta.cast(Op, graph.add(graph.arena.alloc(VirtualRangeIter, args=[c_start, c_stop, c_step], state=None)))
        def_block.ops[i_gi:i_gi + 1] = [c_start, c_stop, c_step, vri]

        kills_by_block: dict[Block, set[Op]] = {}
        for kb, kop in kill_locs:
            kills_by_block.setdefault(kb, set()).add(kop)
        for kb, kset in kills_by_block.items():
            kb.ops = [op for op in kb.ops if op not in kset]

        repl_state: dict[Value, Value] = {gi: vri}
        for holder in state_holders:
            if holder.state is not None:
                holder.state = holder.state.replaced(repl_state, graph.arena)

        repl_items: dict[Value, Value] = {}
        for body, item_op in body_loads:
            ridx = ta.cast(Op, graph.add(graph.arena.alloc(RangeIdx)))
            rbox = ta.cast(Op, graph.add(graph.arena.alloc(BoxInt, args=[ridx])))
            body.ops[0:1] = [ridx, rbox]
            repl_items[item_op] = rbox

        graph.replace(repl_items)
        return True

    @staticmethod
    def _try_virtualize_range_iter(
            graph: Graph,
            order: list[Block],
            def_block: Block,
            call_op: Call | CallC,
    ) -> bool:
        try:
            i_def = def_block.ops.index(call_op)
        except ValueError:
            return False

        nargs = call_op.instr.oparg
        st_call = call_op.state
        if st_call is None or len(st_call.stack) < nargs + 2:
            return False
        fn_ent = st_call.stack[-(nargs + 2)]
        null_ent = st_call.stack[-(nargs + 1)]
        arg_ents = st_call.stack[-nargs:]
        if fn_ent.owned or null_ent.owned:
            return False

        for ent, arg_v in zip(arg_ents, call_op.args[2:]):
            if (
                    ent.value is not arg_v or ent.local is not None or ent.dup or
                    arg_v.rep is not Rep.REF or
                    isinstance(arg_v, (VirtualTuple, VirtualEmptyDict, VirtualBoundMethod))
            ):
                return False

        # Match `Call/CallC(range, ...) -> [Close/Release(owned args) for CallC] -> [CheckBreaker]
        # -> [GuardNoFrameObject] -> [GuardType(range)] -> GetIter(range) -> [Null] -> Close/Release(call_op)`
        # consecutively inside `def_block`.
        k = i_def + 1
        if type(call_op) is CallC:
            rem_closes: dict[Value, int] = {}
            for ent in arg_ents:
                if ent.owned and not (isinstance(ent.value, Const) and _is_immortal(ent.value.obj)):
                    rem_closes[ent.value] = rem_closes.get(ent.value, 0) + 1
            while k < len(def_block.ops) and rem_closes:
                op_k = def_block.ops[k]
                if (
                        (isinstance(op_k, Close) or (isinstance(op_k, Release) and len(op_k.args) == 1)) and
                        rem_closes.get(op_k.args[0], 0) > 0
                ):
                    v_k = op_k.args[0]
                    if rem_closes[v_k] == 1:
                        del rem_closes[v_k]
                    else:
                        rem_closes[v_k] -= 1
                    k += 1
                else:
                    break
            if rem_closes:
                return False
        if k < len(def_block.ops) and isinstance(def_block.ops[k], CheckBreaker):
            k += 1
        if k < len(def_block.ops) and isinstance(def_block.ops[k], GuardNoFrameObject):
            k += 1

        if k < len(def_block.ops):
            maybe_gt = def_block.ops[k]
            if isinstance(maybe_gt, GuardType) and maybe_gt.cls is range and maybe_gt.args[0] is call_op:
                k += 1

        if k >= len(def_block.ops):
            return False
        gi = def_block.ops[k]
        if not (isinstance(gi, GetIter) and gi.kind is range and gi.args[0] is call_op):
            return False
        k += 1
        null_op: Op | None = None
        if k < len(def_block.ops) and isinstance(def_block.ops[k], Null):
            null_op = def_block.ops[k]
            k += 1
        if k >= len(def_block.ops) or not _is_single_kill(def_block.ops[k], call_op):
            return False
        end_del = k + 1
        replaced_ops = {op for op in def_block.ops[i_def:end_del] if op is not null_op}

        validated = EscapeAnalysis._validate_range_iter_uses(order, gi, replaced_ops, dead_val=call_op)
        if validated is None:
            return False
        kill_locs, state_holders, body_loads = validated

        # Commit rewrite: unbox range args, emit `VirtualRangeIter(start, stop, step)`, close owned args.
        insert_ops: list[Op] = []

        def _unbox_arg(v: Value) -> Value:
            if isinstance(v, Const) and type(v.obj) is int and -_COMPACT_INT_LIMIT < v.obj < _COMPACT_INT_LIMIT:
                ci = ta.cast(Op, graph.add(graph.arena.alloc(ConstInt, value=v.obj)))
                insert_ops.append(ci)
                return ci

            u = ta.cast(Op, graph.add(graph.arena.alloc(UnboxInt, args=[v], state=st_call)))
            insert_ops.append(u)
            return u

        raw_args = call_op.args[2:]
        start_v: Value
        stop_v: Value
        step_v: Value
        if nargs == 1:
            c0 = ta.cast(Op, graph.add(graph.arena.alloc(ConstInt, value=0)))
            insert_ops.append(c0)
            start_v = c0
            stop_v = _unbox_arg(raw_args[0])
            c1 = ta.cast(Op, graph.add(graph.arena.alloc(ConstInt, value=1)))
            insert_ops.append(c1)
            step_v = c1

        elif nargs == 2:
            start_v = _unbox_arg(raw_args[0])
            stop_v = _unbox_arg(raw_args[1])
            c1 = ta.cast(Op, graph.add(graph.arena.alloc(ConstInt, value=1)))
            insert_ops.append(c1)
            step_v = c1

        else:
            start_v = _unbox_arg(raw_args[0])
            stop_v = _unbox_arg(raw_args[1])
            step_v = _unbox_arg(raw_args[2])

        const_nonzero_step = isinstance(step_v, ConstInt) and step_v.value != 0
        vri = ta.cast(Op, graph.add(graph.arena.alloc(
            VirtualRangeIter,
            args=[start_v, stop_v, step_v],
            state=None if const_nonzero_step else st_call,
        )))
        insert_ops.append(vri)
        if null_op is not None:
            insert_ops.append(null_op)
        for ent in arg_ents:
            if ent.owned and not (isinstance(ent.value, Const) and _is_immortal(ent.value.obj)):
                insert_ops.append(ta.cast(Op, graph.add(graph.arena.alloc(Close, args=[ent.value]))))

        def_block.ops[i_def:end_del] = insert_ops

        # Delete loop-exit `Close(gi)` / `Release(gi)` (VirtualRangeIter owns no heap object).
        kills_by_block: dict[Block, set[Op]] = {}
        for kb, kop in kill_locs:
            kills_by_block.setdefault(kb, set()).add(kop)
        for kb, kset in kills_by_block.items():
            kb.ops = [op for op in kb.ops if op not in kset]

        repl_state: dict[Value, Value] = {gi: vri}
        for holder in state_holders:
            if holder.state is not None:
                holder.state = holder.state.replaced(repl_state, graph.arena)

        repl_items: dict[Value, Value] = {}
        for body, item_op in body_loads:
            ridx = ta.cast(Op, graph.add(graph.arena.alloc(RangeIdx)))
            rbox = ta.cast(Op, graph.add(graph.arena.alloc(BoxInt, args=[ridx])))
            body.ops[0:1] = [ridx, rbox]
            repl_items[item_op] = rbox

        graph.replace(repl_items)
        return True

    @staticmethod
    def _virtualize_reversed_iters(graph: Graph, order: list[Block]) -> bool:
        """
        Scalar-replace non-escaping top-level `for x in reversed(seq):` (exact `list` or `tuple`, including
        polymorphic `list | tuple` via `GuardListOrTuple`) with `VirtualSeqIter(reverse=True)`.
        """

        cands: list[tuple[Block, Call]] = [
            (b, op)
            for b in order
            for op in b.ops
            if (
                type(op) is Call and not op.kw and op.instr.oparg == 1 and len(op.args) == 3 and
                isinstance(op.args[0], Const) and op.args[0].obj is reversed and
                isinstance(op.args[1], Null) and op.state is not None and op.state.callee is None
            )
        ]
        if not cands:
            return False

        changed = False
        for def_block, call_op in cands:
            if EscapeAnalysis._try_virtualize_reversed_iter(graph, order, def_block, call_op):
                changed = True

        return changed

    @staticmethod
    def _try_virtualize_reversed_iter(graph: Graph, order: list[Block], def_block: Block, call_op: Call) -> bool:
        try:
            i_def = def_block.ops.index(call_op)
        except ValueError:
            return False

        st_call = call_op.state
        if st_call is None or len(st_call.stack) < 3:
            return False
        fn_ent, null_ent, seq_ent = st_call.stack[-3], st_call.stack[-2], st_call.stack[-1]
        seq = call_op.args[2]
        if (
                fn_ent.owned or null_ent.owned or seq_ent.value is not seq or
                seq_ent.local is not None or seq_ent.dup or
                seq.rep is not Rep.REF or
                isinstance(seq, (VirtualTuple, VirtualEmptyDict, VirtualBoundMethod))
        ):
            return False

        if seq.type is not None and seq.type not in (list, tuple):
            return False

        skip_ops: set[Op] = set()
        k = i_def + 1
        if k < len(def_block.ops) and isinstance(def_block.ops[k], CheckBreaker):
            skip_ops.add(def_block.ops[k])
            k += 1

        if k < len(def_block.ops) and isinstance(def_block.ops[k], GuardNoFrameObject):
            skip_ops.add(def_block.ops[k])
            k += 1

        iter_val: Value = call_op
        if k < len(def_block.ops):
            nxt = def_block.ops[k]
            if (
                    isinstance(nxt, GuardType) and
                    nxt.cls in (_LIST_REV_ITER_TYPE, reversed) and
                    nxt.args[0] is call_op
            ):
                skip_ops.add(nxt)

            elif (
                    isinstance(nxt, Leaf) and nxt.instr.opinfo.name == 'GET_ITER' and
                    len(nxt.args) == 1 and nxt.args[0] is call_op
            ):
                skip_ops.add(nxt)
                iter_val = nxt

        replaced_ops = skip_ops | {call_op}

        seq_immortal = isinstance(seq, Const) and _is_immortal(seq.obj)
        has_for_iter = False
        arg_kill_ops: list[Op] = []
        state_holders: list[Op | ForIter | Leave | Raise] = []

        for b in order:
            for phi in b.phis:
                if any(v is call_op or v is iter_val for v in phi.incoming):
                    return False

            for op in b.ops:
                if op in replaced_ops:
                    continue
                if iter_val is not call_op and any(v is call_op for v in op.operands()):
                    return False

                if any(a is iter_val for a in op.args):
                    if isinstance(op, Release) and not op.observed:
                        if op.state is not None and any(v is iter_val for v in op.state.values()):
                            return False
                        arg_kill_ops.append(op)

                    elif isinstance(op, Close) and seq_immortal:
                        arg_kill_ops.append(op)

                    else:
                        return False

                st = op.state
                if st is not None and any(v is iter_val for v in st.values()):
                    if any(v is iter_val for v in st.drops):
                        return False
                    if any(v is iter_val for _, v in st.pending) or any(v is iter_val for _, v in st.live):
                        return False
                    if st.callee is not None and any(v is iter_val for v in st.callee.values()):
                        return False
                    depths = [d for d, e in enumerate(st.stack) if e.value is iter_val]
                    if len(depths) != 1:
                        return False
                    d = depths[0]
                    ent = st.stack[d]
                    if not ent.owned or ent.local is not None or ent.dup:
                        return False

                    if st.callee is not None:
                        base = len(st.stack) - st.callee.chain()[0].window
                        if d >= base or _has_deeper_handler(d, [st.instr]):
                            return False
                    else:
                        if isinstance(op, Generic):
                            pops = op.instr.opinfo.pops(op.instr.oparg)
                            if d >= len(st.stack) - pops:
                                return False

                            if (
                                    op.instr.opinfo.name in _DEEP_STACK_GENERICS and
                                    d >= len(st.stack) - op.instr.oparg - 2
                            ):
                                return False

                        if isinstance(op, (LoadField, DeleteField, DictItem)) and op.landing is not None:
                            if op.landing.level > d:
                                return False

                        if _has_deeper_handler(d, _op_instrs(op)):
                            return False

                    state_holders.append(op)

            term = b.term
            if term is None:
                continue
            if iter_val is not call_op and any(v is call_op for v in term.operands()):
                return False
            if not any(v is iter_val for v in term.operands()):
                continue
            if isinstance(term, (Return, Yield, Send)):
                return False

            if isinstance(term, (ForIter, Leave, Raise)):
                st = term.state
                if any(v is iter_val for v in st.drops):
                    return False
                if any(v is iter_val for _, v in st.pending) or any(v is iter_val for _, v in st.live):
                    return False
                if st.callee is not None and any(v is iter_val for v in st.callee.values()):
                    return False
                depths = [d for d, e in enumerate(st.stack) if e.value is iter_val]
                if len(depths) != 1:
                    return False
                d = depths[0]
                ent = st.stack[d]
                if not ent.owned or ent.local is not None or ent.dup:
                    return False

                if st.callee is not None:
                    base = len(st.stack) - st.callee.chain()[0].window
                    if d >= base or _has_deeper_handler(d, [st.instr]):
                        return False
                else:
                    instrs = [st.instr]
                    if isinstance(term, (ForIter, Raise)):
                        instrs.append(term.instr)
                    if _has_deeper_handler(d, instrs):
                        return False
                    if isinstance(term, ForIter) and d == len(st.stack) - 2 and isinstance(st.stack[-1].value, Null):
                        has_for_iter = True

                state_holders.append(term)
            else:
                return False

        if not has_for_iter:
            return False

        cls = seq.type if seq.type in (list, tuple) else None
        insert_ops: list[Op] = []
        if cls is None:
            insert_ops.append(ta.cast(Op, graph.add(graph.arena.alloc(GuardListOrTuple, args=[seq], state=st_call))))

        if seq_ent.owned:
            seq_own: Value = seq
        else:
            dup_op = ta.cast(Op, graph.add(graph.arena.alloc(Dup, args=[seq], type=cls)))
            seq_own = dup_op
            insert_ops.append(dup_op)

        vsi = ta.cast(Op, graph.add(graph.arena.alloc(VirtualSeqIter, kind=cls, reverse=True, args=[seq_own])))
        insert_ops.append(vsi)

        end_del = i_def + 1 + len(skip_ops)
        def_block.ops[i_def:end_del] = insert_ops

        for kop in arg_kill_ops:
            kop.args = [seq_own if a is iter_val else a for a in kop.args]

        repl_state: dict[Value, Value] = {iter_val: vsi}
        for holder in state_holders:
            if holder.state is not None:
                holder.state = holder.state.replaced(repl_state, graph.arena)

        return True

    @staticmethod
    def _virtualize_tuple_iters(graph: Graph, order: list[Block]) -> bool:
        """
        Scalar-replace `VirtualSeqIter(tuple, BuildTuple(a0..a_{k-1}))` (`1 <= k <= 4`, forward or reversed, e.g.
        `for r in (a0, a1):`) with `VirtualTupleIter(e0..e_{k-1})`, eliminating the temporary `PyTupleObject`
        allocation/deallocation while keeping elements in SSA registers.
        """

        cands: list[tuple[Block, VirtualSeqIter]] = [
            (b, op)
            for b in order
            for op in b.ops
            if (
                isinstance(op, VirtualSeqIter) and op.kind is tuple and
                isinstance(op.args[0], BuildTuple) and 1 <= len(op.args[0].args) <= 4
            )
        ]
        if not cands:
            return False

        changed = False
        for def_block, vsi in cands:
            if EscapeAnalysis._try_virtualize_tuple_iter(graph, order, def_block, vsi):
                changed = True

        return changed

    @staticmethod
    def _try_virtualize_tuple_iter(
            graph: Graph,
            order: list[Block],
            def_block: Block,
            vsi: VirtualSeqIter,
    ) -> bool:
        try:
            i_vsi = def_block.ops.index(vsi)
        except ValueError:
            return False

        bt = vsi.args[0]
        if not isinstance(bt, BuildTuple):
            return False

        try:
            i_bt = def_block.ops.index(bt)
        except ValueError:
            return False

        if i_bt >= i_vsi:
            return False

        # Validate ops between `bt` and `vsi`: non-clobbering, non-leaving, not touching `bt` or killing borrowed args.
        arg_kinds = [
            'ssa' if own else classify_src(def_block, i_bt, a)
            for a, own in zip(bt.args, bt.owned)
        ]
        for mid in def_block.ops[i_bt + 1:i_vsi]:
            if mid.LEAVES or mid.state is not None or not is_non_clobbering(mid):
                return False
            if any(v is bt for v in mid.operands()):
                return False

            for a, kind in zip(bt.args, arg_kinds):
                if op_kills_src(mid, a, kind):
                    return False

        # Verify `bt` has NO uses anywhere outside `vsi` and non-observed `Close`/`Release` kill ops,
        # and collect every `FrameState` holder referencing `vsi`.
        bt_kills: list[tuple[Block, Op]] = []
        vsi_holders: list[Op | ForIter | Leave | Raise] = []
        for b in order:
            for phi in b.phis:
                if any(v is bt or v is vsi for v in phi.incoming):
                    return False

            for op in b.ops:
                if op is bt or op is vsi:
                    continue
                if any(a is vsi for a in op.args):
                    return False
                if op.state is not None and any(v is bt for v in op.state.values()):
                    return False

                if any(a is bt for a in op.args):
                    if isinstance(op, Close) and op.args[0] is bt:
                        bt_kills.append((b, op))

                    elif isinstance(op, Release) and not op.observed:
                        bt_kills.append((b, op))

                    else:
                        return False

                if op.state is not None and any(v is vsi for v in op.state.values()):
                    vsi_holders.append(op)

            term = b.term
            if term is None:
                continue
            if any(v is bt for v in term.operands()):
                return False

            if any(v is vsi for v in term.operands()):
                if isinstance(term, (ForIter, Leave, Raise)):
                    vsi_holders.append(term)
                else:
                    return False

        # Commit rewrite: take owned refs for every tuple element (stealing owned, Duping borrowed).
        dups: list[Op] = []
        elems: list[Value] = []
        for a, own in zip(bt.args, bt.owned):
            if own:
                elems.append(a)
            else:
                dup = ta.cast(Op, graph.add(graph.arena.alloc(Dup, args=[a], type=a.type)))
                dups.append(dup)
                elems.append(dup)

        vti = ta.cast(Op, graph.add(graph.arena.alloc(VirtualTupleIter, reverse=vsi.reverse, args=elems)))
        # Replace `vsi` with `[...dups, vti]` and remove `bt` (i_vsi > i_bt).
        def_block.ops[i_vsi:i_vsi + 1] = [*dups, vti]
        del def_block.ops[i_bt]

        # Rewrite all `Close(bt)` / `Release(..., bt, ...)` to close every owned element.
        kills_by_block: dict[Block, set[Op]] = {}
        for kb, kop in bt_kills:
            kills_by_block.setdefault(kb, set()).add(kop)

        for kb, kset in kills_by_block.items():
            new_ops: list[Op] = []
            for op in kb.ops:
                if op not in kset:
                    new_ops.append(op)
                    continue

                if isinstance(op, Close):
                    for e in elems:
                        new_ops.append(ta.cast(Op, graph.add(graph.arena.alloc(Close, args=[e]))))

                elif isinstance(op, Release):
                    if op.args[0] is bt:
                        tail: list[Value] = []
                        for a in op.args[1:]:
                            if a is bt:
                                tail.extend(elems)
                            else:
                                tail.append(a)

                        for m in range(len(elems)):
                            new_ops.append(ta.cast(Op, graph.add(
                                graph.arena.alloc(Release, args=[*elems[m:], *tail], at=op.at, state=op.state),
                            )))
                    else:
                        new_args: list[Value] = []
                        for a in op.args:
                            if a is bt:
                                new_args.extend(elems)
                            else:
                                new_args.append(a)

                        op.args = new_args
                        new_ops.append(op)

            kb.ops = new_ops

        repl_state: dict[Value, Value] = {vsi: vti}
        for holder in vsi_holders:
            if holder.state is not None:
                holder.state = holder.state.replaced(repl_state, graph.arena)

        return True

    @staticmethod
    def _elide_empty_list_extend(order: list[Block]) -> bool:
        """Delete no-op `ListExtend(lst, BuildList 0)` when the empty list has no other uses."""

        use_blocks = _build_use_blocks(order)
        changed = False
        for b in order:
            if not b.ops:
                continue
            i = 0
            while i < len(b.ops):
                op = b.ops[i]
                if isinstance(op, BuildList) and not op.args and use_blocks.get(op) == {b}:
                    if EscapeAnalysis._try_elide_empty_list_extend(b, i, op):
                        changed = True
                        use_blocks.pop(op, None)
                        continue

                i += 1

        return changed

    @staticmethod
    def _try_elide_empty_list_extend(b: Block, i_bl: int, bl: BuildList) -> bool:
        if any(v is bl for phi in b.phis for v in phi.incoming):
            return False
        if b.term is not None and any(v is bl for v in b.term.operands()):
            return False

        uses = [j for j in range(i_bl + 1, len(b.ops)) if any(v is bl for v in b.ops[j].operands())]
        if len(uses) != 2:
            return False
        j_ext, j_kill = uses
        ext = b.ops[j_ext]
        kill = b.ops[j_kill]
        if not isinstance(ext, ListExtend) or ext.args[1] is not bl or ext.args[0] is bl:
            return False
        if not _is_single_kill(kill, bl):
            return False
        # Delete highest index first to preserve indices.
        del b.ops[j_kill]
        del b.ops[j_ext]
        del b.ops[i_bl]
        return True

    @staticmethod
    def _elide_tuple_rebuild(graph: Graph, order: list[Block]) -> bool:
        """
        Elide redundant unpack-and-rebuild of an exact tuple (`a, b = t; ...; return (a, b)`, e.g.
        `JSONDecoder.raw_decode`): when `BuildTuple(n, TupleItem(src, 0), ..., TupleItem(src, n-1))` is preceded
        in the same block by `GuardType(tuple, src)`, `GuardTupleLen(n, src)`, and a single `Close(src)` with only
        non-leaving / top-level `Release` ops between `Close(src)` and `BuildTuple`, drop `Close(src)` (registering
        `src` on any intervening `Release` leave-close list) and reuse `src` directly.
        """

        use_blocks = _build_use_blocks(order)
        changed = False
        for b in order:
            if len(b.ops) < 4:
                continue
            i = 0
            while i < len(b.ops):
                op = b.ops[i]
                if isinstance(op, BuildTuple) and len(op.args) >= 1:
                    if EscapeAnalysis._try_elide_tuple_rebuild(graph, b, i, op, use_blocks):
                        changed = True
                        continue

                i += 1

        return changed

    @staticmethod
    def _try_elide_tuple_rebuild(
            graph: Graph,
            b: Block,
            i_bt: int,
            bt: BuildTuple,
            use_blocks: dict[Value, set[Block]],
    ) -> bool:
        n = len(bt.args)
        src: Value | None = None
        for k, a in enumerate(bt.args):
            if not isinstance(a, TupleItem) or a.index != k:
                return False

            if src is None:
                src = a.args[0]

            elif a.args[0] is not src:
                return False

        if src is None or use_blocks.get(src) != {b}:
            return False
        if any(v is src for phi in b.phis for v in phi.incoming):
            return False
        if b.term is not None and any(v is src for v in b.term.operands()):
            return False

        # Verify GuardType(tuple, src), GuardTupleLen(n, src), and find the single Close(src) before `i_bt`.
        has_type = False
        has_len = False
        i_kill = -1
        for j in range(i_bt):
            prev = b.ops[j]
            if isinstance(prev, GuardType) and prev.cls is tuple and prev.args[0] is src:
                has_type = True

            elif isinstance(prev, GuardTupleLen) and prev.size == n and prev.args[0] is src:
                has_len = True

            if isinstance(prev, Close) and prev.args[0] is src:
                i_kill = j

        if not (has_type and has_len) or i_kill < 0:
            return False

        # Ensure `src` is not used anywhere after `i_kill` in `b.ops`.
        for j in range(i_kill + 1, len(b.ops)):
            if any(v is src for v in b.ops[j].operands()):
                return False

        # Only non-leaving ops or top-level `Release` ops may sit between `i_kill` and `i_bt`.
        releases: list[Release] = []
        for j in range(i_kill + 1, i_bt):
            mid = b.ops[j]
            if isinstance(mid, Release):
                if mid.state is None or mid.state.callee is not None:
                    return False
                releases.append(mid)

            elif mid.LEAVES or not is_non_clobbering(mid):
                return False

        for rel in releases:
            rel.args.append(src)

        # Any operands that `bt` owned (stole) must now be explicitly closed since `src` replaces `bt`.
        extra_closes = [
            ta.cast(Op, graph.add(graph.arena.alloc(Close, args=[a])))
            for a, own in zip(bt.args, bt.owned)
            if own
        ]
        b.ops[i_bt:i_bt + 1] = extra_closes
        del b.ops[i_kill]
        graph.replace({bt: src})
        use_blocks[src] = set(use_blocks.get(bt, set())) | {b}
        return True

    @staticmethod
    def _fuse_map_ctor(graph: Graph, order: list[Block]) -> bool:
        """
        Fuse `ctor(map(fn, seq))` (`Call 2 map` immediately followed by `Call 1 ctor` consuming the map iterator)
        into `CallMapCtor(ctor, fn, seq)` so `paal_rt_call_map_ctor` can loop directly over exact `list`/`tuple`
        inputs and invoke compiled functions (including `functools.partial` / bound methods) via direct frames.
        """

        use_blocks = _build_use_blocks(order)
        changed = False
        for b in order:
            if len(b.ops) < 2:
                continue
            i = 0
            while i < len(b.ops):
                op = b.ops[i]
                if (
                        type(op) is Call and not op.kw and not op.observed and
                        op.instr.oparg == 2 and len(op.args) == 4 and
                        isinstance(op.args[0], Const) and op.args[0].obj is map and
                        isinstance(op.args[1], Null) and
                        op.state is not None and op.state.callee is None and
                        len(op.state.stack) >= 6 and
                        use_blocks.get(op) == {b}
                ):
                    if EscapeAnalysis._try_fuse_map_ctor(graph, b, i, op):
                        changed = True
                        use_blocks.pop(op, None)
                        continue

                i += 1

        return changed

    @staticmethod
    def _try_fuse_map_ctor(graph: Graph, b: Block, i_map: int, map_op: Call) -> bool:
        if any(v is map_op for phi in b.phis for v in phi.incoming):
            return False
        if b.term is not None and any(v is map_op for v in b.term.operands()):
            return False

        k = i_map + 1
        if k < len(b.ops) and isinstance(b.ops[k], CheckBreaker):
            k += 1
        if k >= len(b.ops):
            return False
        ctor_op = b.ops[k]
        if (
                type(ctor_op) is not Call or ctor_op.kw or ctor_op.observed or
                ctor_op.instr.oparg != 1 or len(ctor_op.args) != 3 or
                not isinstance(ctor_op.args[1], Null) or ctor_op.args[2] is not map_op or
                ctor_op.state is None or ctor_op.state.callee is not None
        ):
            return False

        if map_op.instr.handler != ctor_op.instr.handler:
            return False

        # Ensure `map_op` has no uses after `ctor_op` (or anywhere else in `b.ops`).
        for j, other in enumerate(b.ops):
            if j in (i_map, k) or (k == i_map + 2 and j == i_map + 1):
                continue
            if any(v is map_op for v in other.operands()):
                return False

        st_map = map_op.state
        if st_map is None or len(st_map.stack) < 6:
            return False
        ctor_e, null0_e, map_e, null1_e, fn_e, seq_e = st_map.stack[-6:]
        if (
                ctor_e.value is not ctor_op.args[0] or
                null0_e.value is not ctor_op.args[1] or
                map_e.value is not map_op.args[0] or
                null1_e.value is not map_op.args[1] or
                fn_e.value is not map_op.args[2] or
                seq_e.value is not map_op.args[3]
        ):
            return False

        if null0_e.owned or map_e.owned or null1_e.owned:
            return False

        for ent in (ctor_e, fn_e, seq_e):
            if (
                    ent.local is not None or ent.dup or ent.value.rep is not Rep.REF or
                    isinstance(ent.value, (VirtualTuple, VirtualEmptyDict, VirtualBoundMethod))
            ):
                return False

        fused = ta.cast(Op, graph.add(graph.arena.alloc(
            CallMapCtor,
            args=[ctor_e.value, fn_e.value, seq_e.value],
            owned=(ctor_e.owned, fn_e.owned, seq_e.owned),
            instr=ctor_op.instr,
            state=st_map,
        )))
        b.ops[i_map:k + 1] = [fused]
        graph.replace({ctor_op: fused})
        return True

    @staticmethod
    def _is_safe_splice_inner_op(op: Op) -> bool:
        if isinstance(op, LoadField):
            return op.landing is None and not op.cold_attr
        return isinstance(op, (
            Const,
            ConstInt,
            ConstBool,
            ConstFloat,
            Null,
            LoadLocal,
            TupleItem,
            LoadTupleItem,
            Item,
            Length,
            GuardType,
            GuardIs,
            GuardFieldIs,
            GuardNonNull,
            GuardClassVersion,
            GuardTupleLen,
            GuardListOrTuple,
            GuardNoFrameObject,
            GuardNoDict,
            UnboxInt,
            UnboxFloat,
            UnboxNumber,
            BoxInt,
            BoxFloat,
            BoxBool,
            BoolOf,
            BoolToInt,
            BoolNot,
            IntBinary,
            IntUnary,
            IntCompare,
            FloatBinary,
            FloatCompare,
            IsNone,
            IsSame,
            Dup,
            TupleSlice,
            TupleSplice,
        ))

    @staticmethod
    def _rewound_state(base: FrameState, extra_drops: ta.Sequence[Value]) -> FrameState:
        if not extra_drops:
            return base
        return FrameState(
            base.instr,
            base.stack,
            base.pending,
            base.live,
            (*base.drops, *extra_drops),
            base.callee,
        )

    @staticmethod
    def _extract_splice_parts(op: TupleSlice | TupleSplice) -> list[tuple[int, tuple[Value, ...]]]:
        if isinstance(op, TupleSlice):
            return [(op.none_mask, (op.args[0], op.args[1], op.args[2]))]
        out: list[tuple[int, tuple[Value, ...]]] = []
        ai = 0
        for kind in op.kinds:
            if kind < 0:
                out.append((kind, (op.args[ai],)))
                ai += 1
            else:
                out.append((kind, (op.args[ai], op.args[ai + 1], op.args[ai + 2])))
                ai += 3
        return out

    @staticmethod
    def _fuse_tuple_splices(graph: Graph, order: list[Block]) -> bool:
        """
        Fuse single-block non-escaping tuple-building sequences into a single-allocation `TupleSplice`:
        1. `BuildList ... (ListAppend | ListExtend(TupleSlice | exact tuple))+ ... ListToTuple`
           (e.g. `(*t[:i], v, *t[i+1:])`, `(*t, x)`, `(x, *t)`, `(*a, *b)`).
        2. `TupleConcat` combining at least one single-use `TupleSlice` or `TupleSplice`
           (e.g. `t[:i] + t[i+1:]`, `a[:i] + b[j:k] + c[m:]`).
        """

        changed = False
        for b in order:
            # Pattern 1: BuildList ... ListToTuple -> TupleSplice
            i = 0
            while i < len(b.ops):
                op = b.ops[i]
                if isinstance(op, BuildList) and op.state is not None and op.state.callee is None:
                    if EscapeAnalysis._try_fuse_build_list_to_tuple(graph, order, b, i, op):
                        changed = True
                        continue
                i += 1

            # Pattern 2: TupleConcat of TupleSlice / TupleSplice -> TupleSplice (fixpoint for chained `+`)
            while True:
                round_c = False
                for j in range(len(b.ops)):
                    op = b.ops[j]
                    if isinstance(op, TupleConcat) and op.state is not None and op.state.callee is None:
                        if EscapeAnalysis._try_fuse_tuple_concat(graph, order, b, j, op):
                            changed = True
                            round_c = True
                            break
                if not round_c:
                    break

        return changed

    @staticmethod
    def _try_fuse_build_list_to_tuple(
            graph: Graph,
            order: list[Block],
            b: Block,
            i: int,
            bl: BuildList,
    ) -> bool:
        bl_state = bl.state
        if bl_state is None or bl_state.callee is not None:
            return False

        # Find unique ListToTuple(bl) in this block.
        j = -1
        for k in range(i + 1, len(b.ops)):
            ok_op = b.ops[k]
            if isinstance(ok_op, ListToTuple) and ok_op.args[0] is bl:
                j = k
                break
        if j < 0:
            return False

        ltt = ta.cast(ListToTuple, b.ops[j])
        if ltt.state is None or ltt.state.callee is not None:
            return False
        if bl_state.instr.handler != ltt.state.instr.handler:
            return False

        # Verify `bl` never escapes: no uses in Phis, terminators, other blocks, or after `j` except Close/Release.
        for ob in order:
            for phi in ob.phis:
                if any(v is bl for v in phi.incoming):
                    return False
            if ob.term is not None and any(v is bl for v in ob.term.operands()):
                return False
            if ob is not b:
                for o in ob.ops:
                    if any(v is bl for v in o.operands()):
                        return False

        post_bl_rel_idxs: list[int] = []
        post_rel_op: Release | None = None
        for k in range(j + 1, len(b.ops)):
            o = b.ops[k]
            if o.state is not None and any(sv is bl for sv in o.state.values()):
                return False
            if any(a is bl for a in o.args):
                if isinstance(o, Close) or (isinstance(o, Release) and not o.observed):
                    post_bl_rel_idxs.append(k)
                    if k == j + 1 and isinstance(o, Release) and o.state is not None and o.state.callee is None:
                        post_rel_op = o
                else:
                    return False

        # Identify single-use TupleSlice ops inside (i, j) consumed solely by ListExtend(bl, sl).
        span_set = set(b.ops[i + 1:j])
        extend_slices: dict[Op, int] = {}
        for k in range(i + 1, j):
            o = b.ops[k]
            if isinstance(o, ListExtend) and o.args[0] is bl:
                seq = o.args[1]
                if isinstance(seq, TupleSlice) and seq in span_set:
                    if seq in extend_slices:
                        extend_slices[seq] = -1  # used twice -> keep materialized
                    else:
                        extend_slices[seq] = k

        kill_slices: set[Op] = set()
        for sl, ext_k in extend_slices.items():
            if ext_k < 0:
                continue
            sl_ok = True
            for ob in order:
                for phi in ob.phis:
                    if any(v is sl for v in phi.incoming):
                        sl_ok = False
                        break
                if not sl_ok:
                    break
                if ob.term is not None and any(v is sl for v in ob.term.operands()):
                    sl_ok = False
                    break
                if ob is not b:
                    for o in ob.ops:
                        if any(v is sl for v in o.operands()):
                            sl_ok = False
                            break
                    if not sl_ok:
                        break
            if not sl_ok:
                continue
            sl_pos = b.ops.index(sl)
            for k, o in enumerate(b.ops):
                if o is sl or k == ext_k:
                    continue
                if o.state is not None and any(sv is sl for sv in o.state.values()):
                    # Ops strictly between `sl` and `ext_k` are either deferred/deleted or rewound to `bl_state`.
                    if not (sl_pos < k < ext_k):
                        sl_ok = False
                        break
                if any(a is sl for a in o.args):
                    if i < k < j and (isinstance(o, Close) or (isinstance(o, Release) and not o.observed)):
                        continue
                    sl_ok = False
                    break
            if sl_ok:
                kill_slices.add(sl)

        # Collect all values needed by the eventual TupleSplice so inner releases of them are deferred past TupleSplice.
        splice_needed_vals: set[Value] = set(bl.args)
        item_vals: set[Value] = set(bl.args)
        for k in range(i + 1, j):
            o = b.ops[k]
            if isinstance(o, ListAppend) and o.args[0] is bl:
                splice_needed_vals.add(o.args[1])
                item_vals.add(o.args[1])
            elif isinstance(o, ListExtend) and o.args[0] is bl:
                seq = o.args[1]
                if seq in kill_slices:
                    splice_needed_vals.update(seq.args)
                else:
                    splice_needed_vals.add(seq)

        # Linearly validate the span and plan kept ops + rewound states + deferred releases.
        parts: list[tuple[int, tuple[Value, ...]]] = [(-1, (a,)) for a in bl.args]
        stolen_bl_items: list[Value] = [a for a, own in zip(bl.args, bl.owned, strict=True) if own]
        inner_defs: set[Value] = set()
        live_inner_owned: list[Value] = []
        defer_close: list[Value] = []
        defer_release: list[Value] = []
        kept_plan: list[tuple[Op, tuple[Value, ...] | None]] = []

        for k in range(i + 1, j):
            o = b.ops[k]
            if o in kill_slices:
                continue

            if isinstance(o, ListAppend) and o.args[0] is bl:
                item = o.args[1]
                if item is bl:
                    return False
                if o.owned:
                    if item not in inner_defs:
                        return False
                    defer_close.append(item)
                parts.append((-1, (item,)))
                continue

            if isinstance(o, ListExtend) and o.args[0] is bl:
                seq = o.args[1]
                if seq is bl:
                    return False
                if seq in kill_slices:
                    sl_op = ta.cast(TupleSlice, seq)
                    parts.append((sl_op.none_mask, (sl_op.args[0], sl_op.args[1], sl_op.args[2])))
                else:
                    parts.append((-2, (seq,)))
                continue

            if isinstance(o, Close) or (isinstance(o, Release) and not o.observed):
                if any(a not in inner_defs and a not in kill_slices for a in o.args):
                    return False
                rem_args: list[Value] = []
                for a in o.args:
                    if a in kill_slices:
                        continue
                    if a in splice_needed_vals:
                        if isinstance(o, Close) or a in item_vals:
                            defer_close.append(a)
                        else:
                            defer_release.append(a)
                    else:
                        rem_args.append(a)
                if rem_args:
                    # Only allow side-effect-free `Close` in place inside the rewound span.
                    if not isinstance(o, Close):
                        return False
                    for a in rem_args:
                        if a in live_inner_owned:
                            live_inner_owned.remove(a)
                    kept_plan.append((o, None))
                continue

            if EscapeAnalysis._is_safe_splice_inner_op(o) and not any(a is bl for a in o.args):
                if o.state is not None:
                    if o.state.callee is not None or o.state.instr.handler != bl_state.instr.handler:
                        return False
                    kept_plan.append((o, tuple(live_inner_owned)))
                else:
                    kept_plan.append((o, None))
                inner_defs.add(o)
                if o.rep is Rep.REF and not isinstance(o, (Const, Null, LoadLocal, BoxBool)):
                    live_inner_owned.append(o)
                continue

            return False

        if not (1 <= len(parts) <= 8):
            return False
        if defer_release and post_rel_op is None:
            return False

        sp_kinds = tuple(pk for pk, _ in parts)
        sp_args = [v for _, vs in parts for v in vs]
        sp_state = EscapeAnalysis._rewound_state(bl_state, live_inner_owned)
        sp = ta.cast(Op, graph.add(graph.arena.alloc(TupleSplice, kinds=sp_kinds, args=sp_args, state=sp_state)))

        kept_ops: list[Op] = []
        for ko, snap in kept_plan:
            if snap is not None:
                ko.state = EscapeAnalysis._rewound_state(bl_state, snap)
            kept_ops.append(ko)

        after_ops: list[Op] = []
        for a in (*stolen_bl_items, *defer_close):
            after_ops.append(ta.cast(Op, graph.add(graph.arena.alloc(Close, args=[a]))))
        if defer_release:
            pr = check.not_none(post_rel_op)
            after_ops.append(ta.cast(Op, graph.add(graph.arena.alloc(
                Release,
                args=list(defer_release),
                at=pr.at,
                quiet=True,
                state=check.not_none(pr.state).replaced({ltt: sp}, graph.arena),
            ))))

        # Update post-j releases of `bl` before slicing `b.ops[i:j + 1]`.
        kill_post_idxs: set[int] = set()
        for pk in post_bl_rel_idxs:
            po = b.ops[pk]
            new_args = [a for a in po.args if a is not bl]
            if new_args:
                po.args = new_args
            else:
                kill_post_idxs.add(pk)

        tail = [o for idx, o in enumerate(b.ops[j + 1:], start=j + 1) if idx not in kill_post_idxs]
        b.ops[i:] = [*kept_ops, sp, *after_ops, *tail]
        graph.replace({ltt: sp})
        return True

    @staticmethod
    def _try_fuse_tuple_concat(
            graph: Graph,
            order: list[Block],
            b: Block,
            j: int,
            tc: TupleConcat,
    ) -> bool:
        tc_state = tc.state
        if tc_state is None or tc_state.callee is not None:
            return False

        lhs, rhs = tc.args[0], tc.args[1]
        op_index = {o: idx for idx, o in enumerate(b.ops[:j])}

        def _is_killable_side(v: Value) -> bool:
            if not isinstance(v, (TupleSlice, TupleSplice)):
                return False
            if v not in op_index or v.state is None or v.state.callee is not None:
                return False
            if v.state.instr.handler != tc_state.instr.handler:
                return False
            for ob in order:
                for phi in ob.phis:
                    if any(pv is v for pv in phi.incoming):
                        return False
                if ob.term is not None and any(tv is v for tv in ob.term.operands()):
                    return False
                if ob is not b:
                    for o in ob.ops:
                        if any(av is v for av in o.operands()):
                            return False
            for k, o in enumerate(b.ops):
                if o is v or k == j:
                    continue
                if o.state is not None and any(sv is v for sv in o.state.values()):
                    if not (op_index[v] < k < j):
                        return False
                    # Intermediate leaving ops will be rewound to first_op.state (before `v` existed).
                if any(a is v for a in o.args):
                    if k > j and (isinstance(o, Close) or (isinstance(o, Release) and not o.observed)):
                        continue
                    return False
            return True

        kill_lhs = _is_killable_side(lhs)
        kill_rhs = (rhs is not lhs) and _is_killable_side(rhs)
        if not kill_lhs and not kill_rhs:
            return False

        kill_set: set[Op] = set()
        if kill_lhs:
            kill_set.add(ta.cast(Op, lhs))
        if kill_rhs:
            kill_set.add(ta.cast(Op, rhs))

        parts: list[tuple[int, tuple[Value, ...]]] = []
        for side, kill_s in ((lhs, kill_lhs), (rhs, kill_rhs)):
            if kill_s:
                parts.extend(EscapeAnalysis._extract_splice_parts(ta.cast(TupleSlice | TupleSplice, side)))
            else:
                parts.append((-2, (side,)))
        if not (1 <= len(parts) <= 8):
            return False

        i_first = min(op_index[v] for v in kill_set)
        first_op = b.ops[i_first]
        first_state = check.not_none(first_op.state)

        # Ensure all operands referenced by `parts` dominate `j` and aren't killed.
        splice_needed_vals: set[Value] = {v for _, vs in parts for v in vs}
        item_vals: set[Value] = {vs[0] for pk, vs in parts if pk == -1}

        # Check post-j releases of killed operands (also locate post_rel_op at j + 1 if needed).
        post_rel_idxs: list[int] = []
        post_rel_op: Release | None = None
        for k in range(j + 1, len(b.ops)):
            o = b.ops[k]
            if any(a in kill_set for a in o.args):
                post_rel_idxs.append(k)
                if k == j + 1 and isinstance(o, Release) and o.state is not None and o.state.callee is None:
                    post_rel_op = o

        # Check span (i_first + 1 .. j - 1): must be pure ops + kill_set + releases of inner defs.
        inner_defs: set[Value] = set()
        live_inner_owned: list[Value] = []
        defer_close: list[Value] = []
        defer_release: list[Value] = []
        kept_plan: list[tuple[Op, tuple[Value, ...] | None]] = []

        # Also check if any op in (i_first + 1 .. j - 1) releases a value defined BEFORE i_first that is needed by parts
        # (e.g. `s1 = c[:idx]; Release c; s2 = c[idx+1:]; s1 + s2` — `c` was defined before `i_first`; if `Release c`
        # was inside `(i_first, j)` then deferring it keeps `c` owned on `first_state.stack` on rewind).
        # Specifically: if `a` is released in `(i_first, j)` and `a` was defined BEFORE `i_first`, we only allow it if
        # `a` is in `splice_needed_vals` AND `a` is on `first_state.stack` with `owned=True` (so rewinding to
        # `first_state` leaves CPython owning `a`, and after `sp` we defer `Close`/`Release(a)`!).
        first_stack_owned = {e.value for e in first_state.stack if e.owned}

        for k in range(i_first + 1, j):
            o = b.ops[k]
            if o in kill_set:
                continue

            if isinstance(o, Close) or (isinstance(o, Release) and not o.observed):
                rem_args: list[Value] = []
                for a in o.args:
                    if a in kill_set:
                        continue
                    if a in splice_needed_vals:
                        if a not in inner_defs and a not in first_stack_owned:
                            return False
                        if isinstance(o, Close) or a in item_vals:
                            defer_close.append(a)
                        else:
                            defer_release.append(a)
                    elif a in inner_defs:
                        rem_args.append(a)
                    else:
                        return False
                if rem_args:
                    if not isinstance(o, Close):
                        return False
                    for a in rem_args:
                        if a in live_inner_owned:
                            live_inner_owned.remove(a)
                    kept_plan.append((o, None))
                continue

            if EscapeAnalysis._is_safe_splice_inner_op(o) and not any(a in kill_set for a in o.args):
                if o.state is not None:
                    if o.state.callee is not None or o.state.instr.handler != first_state.instr.handler:
                        return False
                    kept_plan.append((o, tuple(live_inner_owned)))
                else:
                    kept_plan.append((o, None))
                inner_defs.add(o)
                if o.rep is Rep.REF and not isinstance(o, (Const, Null, LoadLocal, BoxBool)):
                    live_inner_owned.append(o)
                continue

            return False

        if defer_release and post_rel_op is None:
            return False

        sp_kinds = tuple(pk for pk, _ in parts)
        sp_args = [v for _, vs in parts for v in vs]
        sp_state = EscapeAnalysis._rewound_state(first_state, live_inner_owned)
        sp = ta.cast(Op, graph.add(graph.arena.alloc(TupleSplice, kinds=sp_kinds, args=sp_args, state=sp_state)))

        kept_ops: list[Op] = []
        for ko, snap in kept_plan:
            if snap is not None:
                ko.state = EscapeAnalysis._rewound_state(first_state, snap)
            kept_ops.append(ko)

        after_ops: list[Op] = []
        for a in defer_close:
            after_ops.append(ta.cast(Op, graph.add(graph.arena.alloc(Close, args=[a]))))
        if defer_release:
            pr = check.not_none(post_rel_op)
            after_ops.append(ta.cast(Op, graph.add(graph.arena.alloc(
                Release,
                args=list(defer_release),
                at=pr.at,
                quiet=True,
                state=check.not_none(pr.state).replaced({tc: sp}, graph.arena),
            ))))

        kill_post_idxs: set[int] = set()
        for pk in post_rel_idxs:
            po = b.ops[pk]
            new_args = [a for a in po.args if a not in kill_set]
            if new_args:
                po.args = new_args
            else:
                kill_post_idxs.add(pk)

        tail = [o for idx, o in enumerate(b.ops[j + 1:], start=j + 1) if idx not in kill_post_idxs]
        b.ops[i_first:] = [*kept_ops, sp, *after_ops, *tail]
        graph.replace({tc: sp})
        return True

    @staticmethod
    def _fuse_set_ops(graph: Graph, order: list[Block]) -> bool:
        """
        Fuse ephemeral `SetBinop` temporaries within a block:
        1. `sub = SetBinop('sub', [a, b])` -> `ior = SetBinop('ior', [dst, sub])` + `Close(sub)`
           -> `SetIorSub(dst, a, b)` (eliminating the temp `a - b` set alloc/resize/dealloc on `dst |= a - b`).
        2. `inter = SetBinop('and', [a, b])` -> `Length(set, [inter])` + `Close(inter)` -> `SetAndLen(a, b)`
           (eliminating the temporary `a & b` set allocation on `len(a & b)`).
        """

        use_blocks: dict[Value, set[Block]] = {}
        phi_or_term_uses: set[Value] = set()
        for b in order:
            for phi in b.phis:
                for v in phi.incoming:
                    use_blocks.setdefault(v, set()).add(b)
                    phi_or_term_uses.add(v)
            for op in b.ops:
                for v in op.operands():
                    use_blocks.setdefault(v, set()).add(b)
            if b.term is not None:
                for v in b.term.operands():
                    use_blocks.setdefault(v, set()).add(b)
                    phi_or_term_uses.add(v)

        pure_between = (Const, ConstInt, ConstFloat, ConstBool, Null, LoadLocal, Dup)
        changed = False
        for b in order:
            i = 0
            while i < len(b.ops):
                op = b.ops[i]
                if not (
                        isinstance(op, SetBinop) and
                        op.op in ('sub', 'and') and
                        op.state is not None and
                        op.state.callee is None
                ):
                    i += 1
                    continue

                if op in phi_or_term_uses or use_blocks.get(op) != {b}:
                    i += 1
                    continue

                # Scan forward across pure non-leaving ops to find the sole consumer (`SetBinop('ior')` or `Length`).
                j = -1
                del_between: set[int] = set()
                hoist_gt: list[int] = []
                defined_between: set[Value] = set()
                safe = True
                for m in range(i + 1, len(b.ops)):
                    mop = b.ops[m]
                    if (
                            op.op == 'sub' and
                            isinstance(mop, SetBinop) and
                            mop.op == 'ior' and
                            mop.args[1] is op and
                            mop.args[0] is not op and
                            mop.args[0] not in defined_between
                    ):
                        j = m
                        break

                    if (
                            op.op == 'and' and
                            isinstance(mop, Length) and
                            mop.kind is set and
                            mop.args[0] is op
                    ):
                        j = m
                        break

                    if isinstance(mop, GuardType) and mop.cls is set and mop.args[0] is op:
                        del_between.add(m)
                        continue

                    if (
                            op.op == 'sub' and
                            isinstance(mop, GuardType) and
                            mop.cls is set and
                            mop.args[0] not in defined_between and
                            mop.args[0] is not op
                    ):
                        hoist_gt.append(m)
                        continue

                    if isinstance(mop, Close) and mop.args[0] is not op:
                        continue

                    if (
                            isinstance(mop, pure_between) and
                            mop.state is None and
                            not any(a is op for a in mop.args)
                    ):
                        defined_between.add(mop)
                        continue

                    safe = False
                    break

                if not safe or j < 0:
                    i += 1
                    continue

                consumer = b.ops[j]
                if op.op == 'sub':
                    dst = consumer.args[0]
                    # Reject if any `Close(dst)` sits between `i` and `j`, or a hoisted `GuardType` isn't for `dst`.
                    if any(
                            isinstance(b.ops[m], Close) and b.ops[m].args[0] is dst
                            for m in range(i + 1, j)
                    ):
                        i += 1
                        continue
                    if any(b.ops[m].args[0] is not dst for m in hoist_gt):
                        i += 1
                        continue

                # Verify all uses of `op` after `j` are solely `Release.args[1:]` / `state.drops` up to one kill op.
                kill_idx = -1
                for m in range(j + 1, len(b.ops)):
                    mop = b.ops[m]
                    if not any(v is op for v in mop.operands()):
                        continue

                    if kill_idx >= 0:
                        safe = False
                        break

                    if isinstance(mop, Close) and mop.args[0] is op:
                        kill_idx = m
                        continue

                    if (
                            isinstance(mop, Release) and
                            not mop.observed and
                            mop.args[0] is op and
                            not any(a is op for a in mop.args[1:]) and
                            (mop.state is None or not any(v is op for v in mop.state.values()))
                    ):
                        kill_idx = m
                        continue

                    if isinstance(mop, Release) and mop.args[0] is op:
                        safe = False
                        break

                    if not isinstance(mop, Release) and any(a is op for a in mop.args):
                        safe = False
                        break

                    if mop.state is not None and (
                            any(e.value is op for e in mop.state.stack) or
                            any(v is op for _, v in mop.state.pending) or
                            any(v is op for _, v in mop.state.live) or
                            (mop.state.callee is not None and any(v is op for v in mop.state.callee.values()))
                    ):
                        safe = False
                        break

                if not safe or kill_idx < 0:
                    i += 1
                    continue

                fused: Op
                if op.op == 'sub':
                    fused = ta.cast(Op, graph.add(graph.arena.alloc(
                        SetIorSub,
                        args=[consumer.args[0], op.args[0], op.args[1]],
                        state=op.state,
                    )))
                else:
                    fused = ta.cast(Op, graph.add(graph.arena.alloc(
                        SetAndLen,
                        args=[op.args[0], op.args[1]],
                        state=op.state,
                    )))

                for m in range(j + 1, kill_idx):
                    mop = b.ops[m]
                    if isinstance(mop, Release) and any(a is op for a in mop.args[1:]):
                        mop.args = [mop.args[0], *(a for a in mop.args[1:] if a is not op)]
                    if mop.state is not None and any(v is op for v in mop.state.drops):
                        mop.state = graph.arena.alloc(
                            FrameState,
                            mop.state.instr,
                            mop.state.stack,
                            mop.state.pending,
                            mop.state.live,
                            tuple(v for v in mop.state.drops if v is not op),
                            mop.state.callee,
                        )

                hoisted_ops: list[Op] = []
                hoist_set = set(hoist_gt)
                for m in hoist_gt:
                    gt_op = b.ops[m]
                    gt_op.state = op.state
                    hoisted_ops.append(gt_op)

                mid_ops = [
                    b.ops[m] for m in range(i + 1, j)
                    if m not in del_between and m not in hoist_set
                ]
                after_ops = [b.ops[m] for m in range(j + 1, len(b.ops)) if m != kill_idx]
                b.ops[i:] = [*hoisted_ops, fused, *mid_ops, *after_ops]

                graph.replace({consumer: fused})
                use_blocks.pop(op, None)
                if consumer in use_blocks:
                    use_blocks[fused] = use_blocks.pop(consumer)
                changed = True
                i += len(hoisted_ops) + 1

        return changed
