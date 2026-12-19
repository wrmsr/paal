"""Tuple rebuild elision and `BuildList -> ListToTuple` / `TupleConcat` -> `TupleSplice` fusion rules."""
import typing as ta

from .....utils import check
from .....utils import dataclasses as dc
from .....utils.cached import locked_cached_nullary
from ....ir.graphs import Block
from ....ir.ops import BoolNot
from ....ir.ops import BoolOf
from ....ir.ops import BoolToInt
from ....ir.ops import BoxBool
from ....ir.ops import BoxFloat
from ....ir.ops import BoxInt
from ....ir.ops import BuildList
from ....ir.ops import BuildTuple
from ....ir.ops import Close
from ....ir.ops import Const
from ....ir.ops import ConstBool
from ....ir.ops import ConstFloat
from ....ir.ops import ConstInt
from ....ir.ops import Dup
from ....ir.ops import FloatBinary
from ....ir.ops import FloatCompare
from ....ir.ops import GuardClassVersion
from ....ir.ops import GuardFieldIs
from ....ir.ops import GuardIs
from ....ir.ops import GuardListOrTuple
from ....ir.ops import GuardNoDict
from ....ir.ops import GuardNoFrameObject
from ....ir.ops import GuardNonNull
from ....ir.ops import GuardTupleLen
from ....ir.ops import GuardType
from ....ir.ops import IntBinary
from ....ir.ops import IntCompare
from ....ir.ops import IntUnary
from ....ir.ops import IsNone
from ....ir.ops import IsSame
from ....ir.ops import Item
from ....ir.ops import Length
from ....ir.ops import ListAppend
from ....ir.ops import ListExtend
from ....ir.ops import ListToTuple
from ....ir.ops import LoadField
from ....ir.ops import LoadLocal
from ....ir.ops import LoadTupleItem
from ....ir.ops import Null
from ....ir.ops import Op
from ....ir.ops import Release
from ....ir.ops import TupleConcat
from ....ir.ops import TupleItem
from ....ir.ops import TupleSlice
from ....ir.ops import TupleSplice
from ....ir.ops import UnboxFloat
from ....ir.ops import UnboxInt
from ....ir.ops import UnboxNumber
from ....ir.reps import Rep
from ....ir.states import FrameState
from ....ir.values import Value
from ....matching import FusionContext
from ....matching import FusionRule
from ....matching import FusionRuleSet
from ....matching import rewound_state
from ...guards import is_non_clobbering


##
# Redundant tuple unpack-and-rebuild elision


class TupleRebuildFusion(FusionRule):
    """
    Elide redundant unpack-and-rebuild of an exact tuple (`a, b = t; ...; return (a, b)`, e.g.
    `JSONDecoder.raw_decode`): when `BuildTuple(n, TupleItem(src, 0), ..., TupleItem(src, n-1))` is preceded
    in the same block by `GuardType(tuple, src)`, `GuardTupleLen(n, src)`, and a single `Close(src)` with only
    non-leaving / top-level `Release` ops between `Close(src)` and `BuildTuple`, drop `Close(src)` (registering
    `src` on any intervening `Release` leave-close list) and reuse `src` directly.
    """

    @property
    def name(self) -> str:
        return 'tuple-rebuild'

    @property
    def producer_types(self) -> tuple[type[Op], ...]:
        return (BuildTuple,)

    def try_fuse(self, ctx: FusionContext, block: Block, idx: int, op: Op) -> int | None:
        if not isinstance(op, BuildTuple) or len(op.args) < 1 or len(block.ops) < 4:
            return None

        n = len(op.args)
        src: Value | None = None
        for k, a in enumerate(op.args):
            if not isinstance(a, TupleItem) or a.index != k:
                return None
            if src is None:
                src = a.args[0]
            elif a.args[0] is not src:
                return None

        if src is None or not ctx.uses.is_block_local(src, block):
            return None

        # Verify GuardType(tuple, src), GuardTupleLen(n, src), and find the last Close(src) before `idx`.
        # Stop at `src`'s own definition in `block.ops` (SSA dominance guarantees no guard/close precedes it).
        has_type = False
        has_len = False
        i_kill = -1
        for j in range(idx - 1, -1, -1):
            prev = block.ops[j]
            if prev is src:
                break
            if isinstance(prev, GuardType) and prev.cls is tuple and prev.args[0] is src:
                has_type = True
            elif isinstance(prev, GuardTupleLen) and prev.size == n and prev.args[0] is src:
                has_len = True
            elif i_kill < 0 and isinstance(prev, Close) and prev.args[0] is src:
                i_kill = j

        if not (has_type and has_len) or i_kill < 0:
            return None

        # Ensure `src` is not used anywhere after `i_kill` in `block.ops`.
        for j in range(i_kill + 1, len(block.ops)):
            if any(v is src for v in block.ops[j].operands()):
                return None

        # Only non-leaving ops or top-level `Release` ops may sit between `i_kill` and `idx`.
        releases: list[Release] = []
        for j in range(i_kill + 1, idx):
            mid = block.ops[j]
            if isinstance(mid, Release):
                if mid.state is None or mid.state.callee is not None:
                    return None
                releases.append(mid)
            elif mid.LEAVES or not is_non_clobbering(mid):
                return None

        for rel in releases:
            rel.args.append(src)

        extra_closes = [
            ta.cast(Op, ctx.graph.add(Close(args=[a])))
            for a, own in zip(op.args, op.owned)
            if own
        ]
        block.ops[idx:idx + 1] = extra_closes
        del block.ops[i_kill]
        ctx.graph.replace({op: src})
        ctx.uses.merge_into(src, op, extra_block=block)
        return idx - 1 + len(extra_closes)


##
# Shared TupleSplice planning & commit helpers


_SAFE_SPLICE_INNER_OPS: frozenset[type[Op]] = frozenset((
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


def _is_safe_splice_inner_op(op: Op) -> bool:
    if isinstance(op, LoadField):
        return op.landing is None and not op.cold_attr
    return type(op) in _SAFE_SPLICE_INNER_OPS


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


@dc.dataclass(slots=True)
@dc.class_options(default_repr_fn='short')
class _TupleSplicePlan:
    parts: list[tuple[int, tuple[Value, ...]]]
    kept_plan: list[tuple[Op, tuple[Value, ...] | None]]
    live_inner_owned: list[Value]
    defer_close: list[Value]
    defer_release: list[tuple[Value, bool]]


def _commit_tuple_splice(
        ctx: FusionContext,
        b: Block,
        i_start: int,
        j_end: int,
        base_state: FrameState,
        old_result: Op,
        kill_post_targets: set[Value],
        post_rel_idxs: list[int],
        post_rel_op: Release | None,
        plan: _TupleSplicePlan,
        *,
        extra_closes: ta.Sequence[Value] = (),
        dropped_ops: ta.Iterable[Value] = (),
) -> int:
    graph = ctx.graph
    sp_kinds = tuple(pk for pk, _ in plan.parts)
    sp_args = [v for _, vs in plan.parts for v in vs]
    sp_state = rewound_state(base_state, plan.live_inner_owned)
    sp = ta.cast(Op, graph.add(TupleSplice(kinds=sp_kinds, args=sp_args, state=sp_state)))

    kept_ops: list[Op] = []
    for ko, snap in plan.kept_plan:
        if snap is not None:
            ko.state = rewound_state(base_state, snap)
        kept_ops.append(ko)

    after_ops: list[Op] = []
    for a in (*extra_closes, *plan.defer_close):
        after_ops.append(ta.cast(Op, graph.add(Close(args=[a]))))

    post_tail_refs = (
        [a for a in post_rel_op.args if a not in kill_post_targets]
        if post_rel_op is not None
        else []
    )
    if plan.defer_release:
        pr = check.not_none(post_rel_op)
        rel_state = check.not_none(pr.state).replaced({old_result: sp})
        rel_vals = [v for v, _ in plan.defer_release]
        for m, (_, is_quiet) in enumerate(plan.defer_release):
            after_ops.append(ta.cast(Op, graph.add(Release(
                args=[*rel_vals[m:], *post_tail_refs],
                at=pr.at,
                quiet=is_quiet,
                state=rel_state,
            ))))

    kill_post_idxs: set[int] = set()
    for pk in post_rel_idxs:
        po = b.ops[pk]
        if isinstance(po, Close):
            kill_post_idxs.add(pk)
        elif isinstance(po, Release):
            if po.args[0] in kill_post_targets:
                kill_post_idxs.add(pk)
            else:
                po.args = [po.args[0], *(a for a in po.args[1:] if a not in kill_post_targets)]

    tail = [o for idx, o in enumerate(b.ops[j_end + 1:], start=j_end + 1) if idx not in kill_post_idxs]
    b.ops[i_start:] = [*kept_ops, sp, *after_ops, *tail]

    graph.replace({old_result: sp})
    for d in dropped_ops:
        ctx.uses.drop(d)
    ctx.uses.transfer(old_result, sp)
    return i_start + len(kept_ops) + 1 + len(after_ops)


##
# Pattern 1: BuildList ... ListToTuple -> TupleSplice


def _find_killable_extend_slices(
        ctx: FusionContext,
        b: Block,
        i: int,
        j: int,
        bl: BuildList,
) -> set[Op]:
    span_set = set(b.ops[i + 1:j])
    extend_slices: dict[Op, int] = {}
    for k in range(i + 1, j):
        o = b.ops[k]
        if isinstance(o, ListExtend) and o.args[0] is bl:
            seq = o.args[1]
            if isinstance(seq, TupleSlice) and seq in span_set:
                extend_slices[seq] = -1 if seq in extend_slices else k

    kill_slices: set[Op] = set()
    for sl, ext_k in extend_slices.items():
        if ext_k < 0 or not ctx.uses.is_block_local(sl, b):
            continue

        sl_pos = b.ops.index(sl)
        sl_ok = True
        for k, o in enumerate(b.ops):
            if o is sl or k == ext_k:
                continue
            if o.state is not None and any(sv is sl for sv in o.state.values()):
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

    return kill_slices


def _plan_build_list_splice(
        b: Block,
        i: int,
        j: int,
        bl: BuildList,
        bl_state: FrameState,
        kill_slices: set[Op],
        splice_needed_vals: set[Value],
        item_vals: set[Value],
) -> _TupleSplicePlan | None:
    parts: list[tuple[int, tuple[Value, ...]]] = [(-1, (a,)) for a in bl.args]
    inner_defs: set[Value] = set()
    live_inner_owned: list[Value] = []
    defer_close: list[Value] = []
    defer_release: list[tuple[Value, bool]] = []
    kept_plan: list[tuple[Op, tuple[Value, ...] | None]] = []

    for k in range(i + 1, j):
        o = b.ops[k]
        if o in kill_slices:
            continue

        if isinstance(o, ListAppend) and o.args[0] is bl:
            item = o.args[1]
            if item is bl:
                return None
            if o.owned:
                if item not in inner_defs:
                    return None
                defer_close.append(item)
            parts.append((-1, (item,)))
            continue

        if isinstance(o, ListExtend) and o.args[0] is bl:
            seq = o.args[1]
            if seq is bl:
                return None
            if seq in kill_slices:
                sl_op = ta.cast(TupleSlice, seq)
                parts.append((sl_op.none_mask, (sl_op.args[0], sl_op.args[1], sl_op.args[2])))
            else:
                parts.append((-2, (seq,)))
            continue

        if isinstance(o, Close) or (isinstance(o, Release) and not o.observed):
            if any(a not in inner_defs and a not in kill_slices for a in o.args):
                return None
            primary = o.args[0]
            if primary in kill_slices:
                continue
            if primary in splice_needed_vals:
                if isinstance(o, Close) or primary in item_vals:
                    defer_close.append(primary)
                else:
                    defer_release.append((primary, o.quiet))
                continue
            if not isinstance(o, Close):
                return None
            if primary in live_inner_owned:
                live_inner_owned.remove(primary)
            kept_plan.append((o, None))
            continue

        if _is_safe_splice_inner_op(o) and not any(a is bl for a in o.args):
            if o.state is not None:
                if o.state.callee is not None or o.state.instr.handler != bl_state.instr.handler:
                    return None
                kept_plan.append((o, tuple(live_inner_owned)))
            else:
                kept_plan.append((o, None))
            inner_defs.add(o)
            if o.rep is Rep.REF and not isinstance(o, (Const, Null, LoadLocal, BoxBool)):
                live_inner_owned.append(o)
            continue

        return None

    if not (1 <= len(parts) <= 8):
        return None
    return _TupleSplicePlan(
        parts=parts,
        kept_plan=kept_plan,
        live_inner_owned=live_inner_owned,
        defer_close=defer_close,
        defer_release=defer_release,
    )


class BuildListToTupleFusion(FusionRule):
    """
    Fuse `BuildList ... (ListAppend | ListExtend(TupleSlice | exact tuple))+ ... ListToTuple` into a
    single-allocation `TupleSplice` (e.g. `(*t[:i], v, *t[i+1:])`, `(*t, x)`, `(x, *t)`, `(*a, *b)`).
    """

    @property
    def name(self) -> str:
        return 'build-list-to-tuple-splice'

    @property
    def producer_types(self) -> tuple[type[Op], ...]:
        return (BuildList,)

    def try_fuse(self, ctx: FusionContext, block: Block, idx: int, op: Op) -> int | None:
        if not isinstance(op, BuildList):
            return None
        bl_state = op.state
        if bl_state is None or bl_state.callee is not None or not ctx.uses.is_block_local(op, block):
            return None

        j = -1
        for k in range(idx + 1, len(block.ops)):
            cand = block.ops[k]
            if isinstance(cand, ListToTuple) and cand.args[0] is op:
                j = k
                break
        if j < 0:
            return None

        ltt = ta.cast(ListToTuple, block.ops[j])
        if ltt.state is None or ltt.state.callee is not None:
            return None
        if bl_state.instr.handler != ltt.state.instr.handler:
            return None

        post_bl_rel_idxs: list[int] = []
        post_rel_op: Release | None = None
        for k in range(j + 1, len(block.ops)):
            o = block.ops[k]
            if o.state is not None and any(sv is op for sv in o.state.values()):
                return None
            if any(a is op for a in o.args):
                if isinstance(o, Close) or (isinstance(o, Release) and not o.observed):
                    post_bl_rel_idxs.append(k)
                    if (
                        k == j + 1 and
                        isinstance(o, Release) and
                        o.state is not None and
                        o.state.callee is None
                    ):
                        post_rel_op = o
                else:
                    return None

        kill_slices = _find_killable_extend_slices(ctx, block, idx, j, op)
        splice_needed_vals: set[Value] = set(op.args)
        item_vals: set[Value] = set(op.args)
        for k in range(idx + 1, j):
            o = block.ops[k]
            if isinstance(o, ListAppend) and o.args[0] is op:
                splice_needed_vals.add(o.args[1])
                item_vals.add(o.args[1])
            elif isinstance(o, ListExtend) and o.args[0] is op:
                seq = o.args[1]
                if seq in kill_slices:
                    splice_needed_vals.update(seq.args)
                else:
                    splice_needed_vals.add(seq)

        plan = _plan_build_list_splice(
            block,
            idx,
            j,
            op,
            bl_state,
            kill_slices,
            splice_needed_vals,
            item_vals,
        )
        if plan is None or (plan.defer_release and post_rel_op is None):
            return None

        stolen_bl_items = [a for a, own in zip(op.args, op.owned, strict=True) if own]
        return _commit_tuple_splice(
            ctx,
            block,
            idx,
            j,
            bl_state,
            ltt,
            {op},
            post_bl_rel_idxs,
            post_rel_op,
            plan,
            extra_closes=stolen_bl_items,
            dropped_ops=(op, *kill_slices),
        )


##
# Pattern 2: TupleConcat of TupleSlice / TupleSplice -> TupleSplice


def _is_killable_concat_side(
        ctx: FusionContext,
        b: Block,
        j: int,
        tc_state: FrameState,
        op_index: dict[Op, int],
        v: Value,
) -> bool:
    if not isinstance(v, (TupleSlice, TupleSplice)):
        return False
    if v not in op_index or v.state is None or v.state.callee is not None:
        return False
    if v.state.instr.handler != tc_state.instr.handler:
        return False
    if not ctx.uses.is_block_local(v, b):
        return False

    v_pos = op_index[v]
    for k, o in enumerate(b.ops):
        if o is v or k == j:
            continue
        if o.state is not None and any(sv is v for sv in o.state.values()):
            if not (v_pos < k < j):
                return False
        if any(a is v for a in o.args):
            if k > j and (isinstance(o, Close) or (isinstance(o, Release) and not o.observed)):
                continue
            return False

    return True


def _plan_concat_splice(
        b: Block,
        i_first: int,
        j: int,
        first_state: FrameState,
        kill_set: set[Op],
        parts: list[tuple[int, tuple[Value, ...]]],
        splice_needed_vals: set[Value],
        item_vals: set[Value],
) -> _TupleSplicePlan | None:
    inner_defs: set[Value] = set()
    live_inner_owned: list[Value] = []
    defer_close: list[Value] = []
    defer_release: list[tuple[Value, bool]] = []
    kept_plan: list[tuple[Op, tuple[Value, ...] | None]] = []

    # Allow releasing a value defined before `i_first` inside `(i_first, j)` only when it is needed by `parts`
    # AND held owned on `first_state.stack` (so rewind leaves CPython owning it and post-splice defer closes it).
    first_stack_owned = {e.value for e in first_state.stack if e.owned}

    for k in range(i_first + 1, j):
        o = b.ops[k]
        if o in kill_set:
            continue

        if isinstance(o, Close) or (isinstance(o, Release) and not o.observed):
            if any(
                a not in kill_set and
                a not in inner_defs and
                a not in first_stack_owned
                for a in o.args
            ):
                return None
            primary = o.args[0]
            if primary in kill_set:
                continue
            if primary in splice_needed_vals:
                if primary not in inner_defs and primary not in first_stack_owned:
                    return None
                if isinstance(o, Close) or primary in item_vals:
                    defer_close.append(primary)
                else:
                    defer_release.append((primary, o.quiet))
                continue
            if primary in inner_defs:
                if not isinstance(o, Close):
                    return None
                if primary in live_inner_owned:
                    live_inner_owned.remove(primary)
                kept_plan.append((o, None))
                continue
            return None

        if _is_safe_splice_inner_op(o) and not any(a in kill_set for a in o.args):
            if o.state is not None:
                if o.state.callee is not None or o.state.instr.handler != first_state.instr.handler:
                    return None
                kept_plan.append((o, tuple(live_inner_owned)))
            else:
                kept_plan.append((o, None))
            inner_defs.add(o)
            if o.rep is Rep.REF and not isinstance(o, (Const, Null, LoadLocal, BoxBool)):
                live_inner_owned.append(o)
            continue

        return None

    return _TupleSplicePlan(
        parts=parts,
        kept_plan=kept_plan,
        live_inner_owned=live_inner_owned,
        defer_close=defer_close,
        defer_release=defer_release,
    )


class TupleConcatFusion(FusionRule):
    """
    Fuse `TupleConcat` combining at least one single-use `TupleSlice` or `TupleSplice` into a single-allocation
    `TupleSplice` (chaining automatically across `a[:i] + b[j:k] + c[m:]` in one forward sweep).
    """

    @property
    def name(self) -> str:
        return 'tuple-concat-splice'

    @property
    def producer_types(self) -> tuple[type[Op], ...]:
        return (TupleConcat,)

    def try_fuse(self, ctx: FusionContext, block: Block, idx: int, op: Op) -> int | None:
        if not isinstance(op, TupleConcat):
            return None
        tc_state = op.state
        if tc_state is None or tc_state.callee is not None:
            return None

        lhs, rhs = op.args[0], op.args[1]
        op_index = {o: pos for pos, o in enumerate(block.ops[:idx])}
        kill_lhs = _is_killable_concat_side(ctx, block, idx, tc_state, op_index, lhs)
        kill_rhs = (rhs is not lhs) and _is_killable_concat_side(ctx, block, idx, tc_state, op_index, rhs)
        if not kill_lhs and not kill_rhs:
            return None

        kill_set: set[Op] = set()
        if kill_lhs:
            kill_set.add(ta.cast(Op, lhs))
        if kill_rhs:
            kill_set.add(ta.cast(Op, rhs))

        parts: list[tuple[int, tuple[Value, ...]]] = []
        for side, kill_s in ((lhs, kill_lhs), (rhs, kill_rhs)):
            if kill_s:
                parts.extend(_extract_splice_parts(ta.cast(TupleSlice | TupleSplice, side)))
            else:
                parts.append((-2, (side,)))
        if not (1 <= len(parts) <= 8):
            return None

        i_first = min(op_index[v] for v in kill_set)
        first_state = check.not_none(block.ops[i_first].state)

        splice_needed_vals: set[Value] = {v for _, vs in parts for v in vs}
        item_vals: set[Value] = {vs[0] for pk, vs in parts if pk == -1}

        post_rel_idxs: list[int] = []
        post_rel_op: Release | None = None
        for k in range(idx + 1, len(block.ops)):
            o = block.ops[k]
            if any(a in kill_set for a in o.args):
                post_rel_idxs.append(k)
                if (
                    k == idx + 1 and
                    isinstance(o, Release) and
                    o.state is not None and
                    o.state.callee is None
                ):
                    post_rel_op = o

        plan = _plan_concat_splice(
            block,
            i_first,
            idx,
            first_state,
            kill_set,
            parts,
            splice_needed_vals,
            item_vals,
        )
        if plan is None or (plan.defer_release and post_rel_op is None):
            return None

        return _commit_tuple_splice(
            ctx,
            block,
            i_first,
            idx,
            first_state,
            op,
            ta.cast(set[Value], kill_set),
            post_rel_idxs,
            post_rel_op,
            plan,
            dropped_ops=kill_set,
        )


@locked_cached_nullary
def default_tuple_splice_fusions() -> FusionRuleSet:
    return FusionRuleSet.of(
        BuildListToTupleFusion(),
        TupleConcatFusion(),
        name='tuple_splice_fusions',
    )
