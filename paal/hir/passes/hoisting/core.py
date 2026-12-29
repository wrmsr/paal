"""
Loop-invariant checks, unboxes, pure/non-clobbering loads, self-store elimination, and loop-carried scalar field
caching hoisted to loop preheaders (docs/76, Wave 2).
"""
import array
import typing as ta

from ....utils import dataclasses as dc
from ...ir.graphs import Block
from ...ir.graphs import Branch
from ...ir.graphs import ForIter
from ...ir.graphs import Graph
from ...ir.graphs import Jump
from ...ir.graphs import Leave
from ...ir.graphs import Return
from ...ir.graphs import Send
from ...ir.graphs import dominators
from ...ir.ops import MEMBER_BYTE_SIZES
from ...ir.ops import AllocInstance
from ...ir.ops import ArrayBuf
from ...ir.ops import ArrayDoubleItem
from ...ir.ops import ArrayIntItem
from ...ir.ops import ArrayLen
from ...ir.ops import BackEdge
from ...ir.ops import BuildDict
from ...ir.ops import BuildEmptyDict
from ...ir.ops import BuildEmptySet
from ...ir.ops import BuildList
from ...ir.ops import BuildTuple
from ...ir.ops import ByteArrayExtend
from ...ir.ops import ByteArrayExtendZero
from ...ir.ops import ByteArrayNew
from ...ir.ops import CallC
from ...ir.ops import Close
from ...ir.ops import Compare
from ...ir.ops import Const
from ...ir.ops import ConstBool
from ...ir.ops import ConstFloat
from ...ir.ops import ConstInt
from ...ir.ops import Contains
from ...ir.ops import DeleteField
from ...ir.ops import DictGet
from ...ir.ops import DictItem
from ...ir.ops import Generic
from ...ir.ops import GuardCell
from ...ir.ops import GuardGlobal
from ...ir.ops import GuardType
from ...ir.ops import Item
from ...ir.ops import Length
from ...ir.ops import ListAppend
from ...ir.ops import ListExtend
from ...ir.ops import ListRepeat
from ...ir.ops import ListReversePrefix
from ...ir.ops import ListSlice
from ...ir.ops import ListSliceStep
from ...ir.ops import ListToTuple
from ...ir.ops import LoadField
from ...ir.ops import LoadLocal
from ...ir.ops import LoadMember
from ...ir.ops import MakeBoundMethod
from ...ir.ops import MakeFunction
from ...ir.ops import MakeGen1
from ...ir.ops import MaterializeLocal
from ...ir.ops import Null
from ...ir.ops import ObjectLock
from ...ir.ops import Op
from ...ir.ops import ReadGlobal
from ...ir.ops import Release
from ...ir.ops import Resumed
from ...ir.ops import StoreArrayDouble
from ...ir.ops import StoreArrayInt
from ...ir.ops import StoreField
from ...ir.ops import StoreListInt
from ...ir.ops import StoreListSlice
from ...ir.ops import StoreLocal
from ...ir.ops import StoreMember
from ...ir.ops import StructPackInto
from ...ir.ops import StructUnpackByteArray
from ...ir.ops import SwapLocal
from ...ir.optraits import ARRAY_MUT_OPS
from ...ir.optraits import DICT_MUT_OPS
from ...ir.optraits import LIST_MUT_OPS
from ...ir.optraits import SET_MUT_OPS
from ...ir.states import FrameState
from ...ir.values import Value
from ...matching import CompiledMatcher
from ..base import Pass
from ..guards import is_non_clobbering
from ..guards import is_shared_heap_for_iter
from ..guards import is_shared_heap_op
from .acache import hoist_clobber_array_caches
from .arraylocks import attach_array_locks
from .arraylocks import emit_loop_array_unlocks
from .arraylocks import first_free_lock_slot
from .arraylocks import is_object_lock_safe_body
from .boxelision import detach_loop_resumed_blocks
from .boxelision import elide_dead_materialize_locals
from .boxelision import elide_loop_scalar_local_boxes
from .boxelision import elide_range_idx_boxes
from .common import ARR
from .common import BA
from .common import CELL_REF
from .common import COND_GUARD_CONFLICT_OPS
from .common import bound_locals_at
from .common import can_hoist_owned_load_field
from .common import dominates
from .common import entry_state
from .common import feeds_loop_exit
from .common import find_fused_bool
from .common import find_fused_unbox
from .common import is_frame_safe_loop
from .common import is_local_nonescaping_array
from .common import is_loop_leave_exit
from .common import is_non_clobbering_loop
from .common import natural_loops
from .common import rewrite_state_hoisted_ref
from .common import split_edge
from .common import strip_dup
from .factrules import default_entry_fact_matcher
from .factrules import entry_facts
from .hoistrules import HoistLoopCtx
from .hoistrules import default_hoist_op_matcher
from .loopstate import HoistAccumulator
from .loopstate import LoopEntryFacts
from .loopstate import LoopGeometry
from .loopstate import LoopMutations
from .loopstate import invariant_base
from .scalarfields import cache_loop_scalar_fields
from .scalarfields import eliminate_self_stores


##
# Per-loop pre-pass and post-pass helpers


def _hoist_invariant_load_locals(
        graph: Graph,
        body: set[Block],
        pre: Block,
        idom: dict[Block, Block | None],
        index: dict[Block, int],
        deleted_locals: set[int],
        non_null: set[Value],
        where: dict[Value, Block],
        made: dict[tuple[ta.Any, ...], Op],
) -> tuple[dict[Value, Value], bool]:
    """
    Hoist loop-invariant `LoadLocal` for bound non-written locals BEFORE validating `entry` so `while`-loop headers
    whose first guard uses a header `LoadLocal` expose a valid preheader `entry` state.
    """

    written_locals = {
        op.index
        for b in body
        for op in b.ops
        if isinstance(op, (StoreLocal, SwapLocal, MaterializeLocal))
    }
    bound_at_pre = bound_locals_at(graph, idom, pre, deleted_locals, non_null)
    for pop in pre.ops:
        if isinstance(pop, LoadLocal) and pop.index not in written_locals and pop.index in bound_at_pre:
            made[(LoadLocal, pop.index)] = pop
        elif isinstance(pop, (StoreLocal, SwapLocal, MaterializeLocal)):
            made.pop((LoadLocal, pop.index), None)
        elif not is_non_clobbering(pop):
            made.clear()

    ll_repl: dict[Value, Value] = {}
    hoisted_any = False
    for b in sorted(body, key=lambda blk: index[blk]):
        kept_ll: list[Op] = []
        for op in b.ops:
            if isinstance(op, LoadLocal) and op.index not in written_locals and op.index in bound_at_pre:
                lkey: tuple[ta.Any, ...] = (LoadLocal, op.index)
                first_ll = made.get(lkey)
                if first_ll is None:
                    made[lkey] = op
                    pre.ops.append(op)
                    where[op] = pre
                    non_null.add(op)
                else:
                    ll_repl[op] = first_ll

                hoisted_any = True
                continue

            kept_ll.append(op)

        b.ops = kept_ll

    if ll_repl:
        graph.replace(ll_repl)

    return ll_repl, hoisted_any


def _drop_dead_live_pending(graph: Graph, entry: FrameState) -> FrameState:
    dead_live = {li for li, lv in entry.live if isinstance(lv, ConstBool) and not lv.value}
    if not dead_live:
        return entry
    return FrameState(
        entry.instr,
        entry.stack,
        tuple((pi, pv) for pi, pv in entry.pending if pi not in dead_live),
        tuple((li, lv) for li, lv in entry.live if li not in dead_live),
        entry.drops,
        entry.callee,
    )


def _scan_cond_guard_type_cands(
        body: set[Block],
        where: dict[Value, Block],
        non_null: set[Value],
        guarded_types: dict[Value, tuple[type, int]],
        has_delete_field: bool,
        stored_offsets: ta.AbstractSet[int],
) -> dict[Value, tuple[type, int]]:
    gt_by_arg: dict[Value, tuple[type, int] | None] = {}
    gt_conflict: set[Value] = set()
    gt_has_load: set[Value] = set()
    for cb in body:
        for cop in cb.ops:
            if isinstance(cop, GuardType):
                ca = cop.args[0]
                if ca in where and where[ca] not in body and ca in non_null and ca not in guarded_types:
                    pair_gt = (cop.cls, cop.version)
                    if ca not in gt_by_arg:
                        gt_by_arg[ca] = pair_gt
                    elif gt_by_arg[ca] != pair_gt:
                        gt_by_arg[ca] = None
            elif isinstance(cop, COND_GUARD_CONFLICT_OPS):
                for ca in cop.args:
                    gt_conflict.add(ca)
            elif (
                    isinstance(cop, LoadField) and
                    cop.landing is None and
                    not cop.cold_attr and
                    not cop.keys_version and
                    cop.valid_offset == 0 and
                    not cop.has_default and
                    not has_delete_field and
                    cop.offset not in stored_offsets
            ):
                gt_has_load.add(cop.args[0])
            elif isinstance(cop, LoadMember) or (isinstance(cop, Item) and cop.landing is None):
                gt_has_load.add(cop.args[0])
    return {
        ca: gt_val
        for ca, gt_val in gt_by_arg.items()
        if gt_val is not None and ca not in gt_conflict and ca in gt_has_load
    }


def _collect_pre_field_lens(pre: Block) -> dict[tuple[Value, int, type | None], Op]:
    pre_lf_src: dict[Value, tuple[Value, int]] = {}
    pre_field_lens: dict[tuple[Value, int, type | None], Op] = {}
    for pop in pre.ops:
        if (
                isinstance(pop, LoadField) and
                pop.landing is None and
                not pop.cold_attr and
                not pop.keys_version and
                pop.valid_offset == 0 and
                not pop.has_default
        ):
            pre_lf_src[pop] = (strip_dup(pop.args[0]), pop.offset)
        elif isinstance(pop, Length) and (lsrc := pre_lf_src.get(strip_dup(pop.args[0]))) is not None:
            pre_field_lens[(lsrc[0], lsrc[1], pop.kind)] = pop
        elif isinstance(pop, StoreField):
            for pk in [k for k in pre_field_lens if k[1] == pop.offset]:
                del pre_field_lens[pk]
        elif isinstance(pop, DeleteField) or not is_non_clobbering(pop):
            pre_field_lens.clear()
        else:
            pop_tp = type(pop)
            if pop_tp in LIST_MUT_OPS:
                for pk in [k for k in pre_field_lens if k[2] is list]:
                    del pre_field_lens[pk]
            if pop_tp in DICT_MUT_OPS:
                for pk in [k for k in pre_field_lens if k[2] is dict]:
                    del pre_field_lens[pk]
            if pop_tp in SET_MUT_OPS:
                for pk in [k for k in pre_field_lens if k[2] is set]:
                    del pre_field_lens[pk]
            if pop_tp in ARRAY_MUT_OPS:
                for pk in [k for k in pre_field_lens if k[2] is array.array]:
                    del pre_field_lens[pk]
            if isinstance(pop, (CallC, ByteArrayExtend, ByteArrayExtendZero)):
                for pk in [k for k in pre_field_lens if k[2] is bytearray]:
                    del pre_field_lens[pk]
    return pre_field_lens


def _finalize_hoisted_ref_fields(
        graph: Graph,
        body: set[Block],
        order: list[Block],
        index: dict[Block, int],
        where: dict[Value, Block],
        hoisted_ref_fields: list[tuple[Op, dict[Value, Value]]],
) -> None:
    exit_edges = [(eb, s) for eb in body for s in eb.successors() if s not in body]
    exit_targets: list[Block] = []
    leave_exits: list[Block] = []
    seen_leave_exits: set[Block] = set()
    for src_b, dst_b in exit_edges:
        if dst_b.ops and isinstance(dst_b.ops[0], Resumed) and isinstance(dst_b.term, Leave):
            continue

        if is_loop_leave_exit(dst_b, body):
            if dst_b not in seen_leave_exits:
                seen_leave_exits.add(dst_b)
                leave_exits.append(dst_b)
            continue

        if len(dst_b.preds) == 1:
            exit_targets.append(dst_b)
        else:
            edge = split_edge(graph, src_b, dst_b, 'hoist_close')
            if edge is not None:
                order.append(edge)
                index[edge] = len(order) - 1
                exit_targets.append(edge)

    for h_op, h_map in hoisted_ref_fields:
        for b in body:
            for op in b.ops:
                if op.state is not None:
                    op.state = rewrite_state_hoisted_ref(op.state, h_map, h_op)

            if b.term is not None:
                term_st: FrameState | None = getattr(b.term, 'state', None)
                if term_st is not None:
                    setattr(b.term, 'state', rewrite_state_hoisted_ref(term_st, h_map, h_op))
                if isinstance(b.term, Return) and b.term.value is not h_op:
                    cl_r = ta.cast(Op, graph.add(Close(args=[h_op])))
                    b.ops.append(cl_r)
                    where[cl_r] = b

        for r_exit in leave_exits:
            if not isinstance(r_exit.term, Leave):
                continue
            for rop in r_exit.ops:
                if rop.state is not None:
                    rop.state = rewrite_state_hoisted_ref(rop.state, h_map, h_op)
            r_exit.term.state = rewrite_state_hoisted_ref(r_exit.term.state, h_map, h_op)

        for tgt in exit_targets:
            cl_e = ta.cast(Op, graph.add(Close(args=[h_op])))
            tgt.ops.insert(0, cl_e)
            where[cl_e] = tgt


def _hoist_array_views(
        geom: LoopGeometry,
        muts: LoopMutations,
        facts: LoopEntryFacts,
        acc: HoistAccumulator,
        index: dict[Block, int],
) -> None:
    arr_int_fmts: dict[Value, set[str]] = {}
    for b in geom.body:
        for op in b.ops:
            if (
                    (
                        (isinstance(op, ArrayIntItem) and len(op.args) == 2) or
                        (isinstance(op, StoreArrayInt) and len(op.args) == 3)
                    ) and
                    op.fmt
            ):
                arr_int_fmts.setdefault(op.args[0], set()).add(op.fmt)
    unified_fmt: dict[Value, str] = {a: next(iter(fs)) for a, fs in arr_int_fmts.items() if len(fs) == 1}

    arr_views: dict[tuple[Value, str, str], tuple[Op, Op]] = {}
    pre_bufs: dict[Op, tuple[Value, str, str]] = {}
    for pop in geom.pre.ops:
        if isinstance(pop, ArrayBuf):
            pre_bufs[pop] = (pop.args[0], pop.typecode, pop.fmt)
        elif isinstance(pop, ArrayLen) and isinstance(pop.args[1], ArrayBuf) and pop.args[1] in pre_bufs:
            arr_views.setdefault(pre_bufs[pop.args[1]], (pop.args[1], pop))

    local_arr_ok: dict[Value, bool] = {}
    for b in sorted(geom.body, key=lambda blk: index[blk]):
        for op in b.ops:
            tc = ''
            op_fmt = ''
            if isinstance(op, ArrayDoubleItem) and len(op.args) == 2:
                tc = 'd'
            elif isinstance(op, StoreArrayDouble) and len(op.args) == 3:
                tc = 'd'
            elif isinstance(op, ArrayIntItem) and len(op.args) == 2 and ARR.sizeof_c_int == 4:
                tc = 'i'
                op_fmt = op.fmt or unified_fmt.get(op.args[0], '')
            elif isinstance(op, StoreArrayInt) and len(op.args) == 3 and ARR.sizeof_c_int == 4:
                tc = 'i'
                op_fmt = op.fmt or unified_fmt.get(op.args[0], '')

            if not tc:
                continue

            arr = op.args[0]
            gt = facts.guarded_types.get(arr)
            exact_arr = (gt is not None and gt[0] is array.array) or arr.type is array.array
            is_arr = exact_arr or arr in acc.cond_array_refs
            if not geom.is_invariant(arr) or not is_arr or arr in acc.skipped_guard_types:
                continue

            if not muts.nc_ok:
                ok_arr = local_arr_ok.get(arr)
                if ok_arr is None:
                    ok_arr = is_local_nonescaping_array(arr, geom.order, geom.body, geom.graph.argcount)
                    local_arr_ok[arr] = ok_arr
                if not ok_arr:
                    continue

            if isinstance(op, (ArrayIntItem, StoreArrayInt)) and op.fmt != op_fmt:
                op.fmt = op_fmt

            vkey = (arr, tc, op_fmt)
            pair = arr_views.get(vkey)
            if pair is None:
                abuf = ta.cast(
                    Op,
                    geom.graph.add(ArrayBuf(
                        typecode=tc,
                        fmt=op_fmt,
                        check_type=not exact_arr,
                        args=[arr],
                    )),
                )
                alen = ta.cast(Op, geom.graph.add(ArrayLen(args=[arr, abuf])))
                geom.pre.ops.extend((abuf, alen))
                geom.where[abuf] = geom.pre
                geom.where[alen] = geom.pre
                pair = (abuf, alen)
                arr_views[vkey] = pair

            op.args.extend(pair)
            acc.used_nc_hoist = True
            acc.changed = True


def _hoist_bytearray_views(
        geom: LoopGeometry,
        muts: LoopMutations,
        facts: LoopEntryFacts,
        acc: HoistAccumulator,
        index: dict[Block, int],
) -> None:
    ba_views: dict[Value, tuple[Op, Op]] = {}
    pre_ba_bufs: dict[Op, Value] = {}
    for pop in geom.pre.ops:
        if isinstance(pop, ArrayBuf) and pop.typecode == 'ba':
            pre_ba_bufs[pop] = pop.args[0]
        elif isinstance(pop, ArrayLen) and isinstance(pop.args[1], ArrayBuf) and pop.args[1] in pre_ba_bufs:
            ba_views.setdefault(pre_ba_bufs[pop.args[1]], (pop.args[1], pop))

    for b in sorted(geom.body, key=lambda blk: index[blk]):
        for op in b.ops:
            if not (
                    (isinstance(op, StructUnpackByteArray) and len(op.args) == 2) or
                    (isinstance(op, StructPackInto) and len(op.args) == 2 + len(op.plan.fields))
            ):
                continue

            ba = op.args[0]
            ba_base = invariant_base(geom, muts, ba)
            if ba_base is None:
                continue
            gt_ba = facts.guarded_types.get(ba_base)
            exact_ba = (gt_ba is not None and gt_ba[0] is bytearray) or ba_base.type is bytearray
            if not exact_ba or ba_base in acc.skipped_guard_types:
                continue
            if ba_base is not ba:
                op.args[0] = ba_base
                ba = ba_base

            ba_pair = ba_views.get(ba)
            if ba_pair is None:
                bbuf = ta.cast(
                    Op,
                    geom.graph.add(ArrayBuf(
                        typecode='ba',
                        fmt='',
                        check_type=False,
                        args=[ba],
                    )),
                )
                blen = ta.cast(Op, geom.graph.add(ArrayLen(args=[ba, bbuf])))
                geom.pre.ops.extend((bbuf, blen))
                geom.where[bbuf] = geom.pre
                geom.where[blen] = geom.pre
                ba_pair = (bbuf, blen)
                ba_views[ba] = ba_pair

            op.args.extend(ba_pair)
            acc.used_nc_hoist = True
            acc.changed = True


_LIST_HOIST_BLOCKING_OPS: tuple[type[Op], ...] = (
    ListAppend,
    ListExtend,
    StoreListSlice,
    ListReversePrefix,
    ListToTuple,
    ListSlice,
    ListSliceStep,
    ListRepeat,
    Compare,
    Contains,
)


def _hoist_list_views(
        geom: LoopGeometry,
        muts: LoopMutations,
        facts: LoopEntryFacts,
        acc: HoistAccumulator,
        index: dict[Block, int],
) -> bool:
    if any(
            isinstance(op, _LIST_HOIST_BLOCKING_OPS) or
            (isinstance(op, Release) and (op.observed or op.state is None or op.state.callee is not None))
            for b in geom.body
            for op in b.ops
    ):
        return False

    # Only hoist `list` views when every `StoreListInt` in the loop targets a hoistable invariant exact `list`
    # (so an unhoisted aliasing `StoreListInt` can never contend with a preheader-locked `ArrayBuf('list')`).
    list_views: dict[Value, tuple[Op, Op]] = {}
    pre_list_bufs: dict[Op, Value] = {}
    for pop in geom.pre.ops:
        if isinstance(pop, ArrayBuf) and pop.typecode == 'list':
            pre_list_bufs[pop] = pop.args[0]
        elif isinstance(pop, ArrayLen) and isinstance(pop.args[1], ArrayBuf) and pop.args[1] in pre_list_bufs:
            list_views.setdefault(pre_list_bufs[pop.args[1]], (pop.args[1], pop))

    cands: list[tuple[Op, Value]] = []
    for b in sorted(geom.body, key=lambda blk: index[blk]):
        for op in b.ops:
            if isinstance(op, StoreListInt) and len(op.args) == 3:
                lst_base = invariant_base(geom, muts, op.args[0])
                if lst_base is None or lst_base in acc.skipped_guard_types:
                    return False
                gt_l = facts.guarded_types.get(lst_base)
                if not ((gt_l is not None and gt_l[0] is list) or lst_base.type is list):
                    return False
                cands.append((op, lst_base))
            elif isinstance(op, Item) and op.kind is list and len(op.args) == 2 and op.landing is None:
                lst_base = invariant_base(geom, muts, op.args[0])
                if lst_base is None or lst_base in acc.skipped_guard_types:
                    continue
                gt_l = facts.guarded_types.get(lst_base)
                if (gt_l is not None and gt_l[0] is list) or lst_base.type is list:
                    cands.append((op, lst_base))

    if not cands:
        return False

    # Only hoist a list if it is written in the loop (`StoreListInt`) or read cleanly in a loop without
    # `UnpackList` (read-only `Item` on aliased lists is already lock-free QSBR; hoisting removes `ldarl`+`cap`).
    for op, lst_base in cands:
        if lst_base is not op.args[0]:
            op.args[0] = lst_base
        pair = list_views.get(lst_base)
        if pair is None:
            lbuf = ta.cast(
                Op,
                geom.graph.add(ArrayBuf(
                    typecode='list',
                    fmt='',
                    check_type=False,
                    args=[lst_base],
                )),
            )
            llen = ta.cast(Op, geom.graph.add(ArrayLen(args=[lst_base, lbuf])))
            geom.pre.ops.extend((lbuf, llen))
            geom.where[lbuf] = geom.pre
            geom.where[llen] = geom.pre
            pair = (lbuf, llen)
            list_views[lst_base] = pair
        op.args.extend(pair)
        acc.used_nc_hoist = True
        acc.changed = True

    return True


##


_HOISTABLE_MUT_READ_OPS = (
    LoadField,
    LoadMember,
    ReadGlobal,
    DictItem,
    DictGet,
    Length,
    Contains,
    GuardGlobal,
    GuardCell,
)
_PURE_CONST_OPS = (Const, ConstBool, ConstFloat, ConstInt, Null)
_NON_INVARIANT_HEAP_FREE_OPS = (
    LoadLocal,
    StoreLocal,
    SwapLocal,
    MaterializeLocal,
    AllocInstance,
    BuildTuple,
    BuildList,
    BuildDict,
    BuildEmptyDict,
    BuildEmptySet,
    ByteArrayNew,
    MakeBoundMethod,
    MakeFunction,
    MakeGen1,
)


def _mut_read_will_hoist(
        b: Block,
        j: int,
        op: Op,
        geom: LoopGeometry,
        muts: LoopMutations,
) -> bool:
    if isinstance(op, GuardGlobal):
        return not muts.has_dict_mut
    if isinstance(op, GuardCell):
        return not muts.has_delete_field and CELL_REF not in muts.stored_offsets
    if isinstance(op, LoadMember):
        if muts.has_call_c:
            return False
        m_lo = op.offset
        m_hi = m_lo + MEMBER_BYTE_SIZES[op.kind]
        if any(m_lo < s_hi and s_lo < m_hi for s_lo, s_hi in muts.stored_member_ranges):
            return False
        return op.state is None or geom.is_for_iter_loop or not feeds_loop_exit(op, geom.body)
    if isinstance(op, Length):
        return muts.len_mut_ok(op.kind)
    if isinstance(op, Contains):
        return op.kind is dict and not muts.has_dict_mut
    if isinstance(op, LoadField):
        if op.keys_version or muts.has_delete_field or op.offset in muts.stored_offsets:
            return False
    elif isinstance(op, (ReadGlobal, DictItem, DictGet)):
        if muts.has_dict_mut:
            return False

    if (fused := find_fused_unbox(b, j, op, geom.order)) is not None:
        return geom.is_for_iter_loop or not feeds_loop_exit(fused[0], geom.body)
    if (fb := find_fused_bool(b, j, op, geom.order)) is not None:
        return geom.is_for_iter_loop or not feeds_loop_exit(fb[0], geom.body)
    return (
        geom.exits_ok and
        can_hoist_owned_load_field(b, j, op, geom.body, geom.order, geom.idom, geom.back_edge_blks) is not None
    )


def _loop_heap_hoist_ok(geom: LoopGeometry, muts: LoopMutations) -> bool:
    """
    In `strict` memory model, mutable-heap loads may hoist into the loop preheader only when no other
    shared-heap read/write or mutable `ForIter` stays inside `geom.body` across iterations.
    """

    mut_reads: list[tuple[Block, int, Op]] = []
    for b in geom.body:
        if isinstance(b.term, ForIter) and is_shared_heap_for_iter(b.term):
            return False
        doms_all_be = bool(geom.back_edge_blks) and all(dominates(geom.idom, b, beb) for beb in geom.back_edge_blks)
        for j, op in enumerate(b.ops):
            if isinstance(op, BackEdge) or not is_shared_heap_op(op):
                continue
            tp = type(op)
            if tp not in _HOISTABLE_MUT_READ_OPS:
                return False
            if not doms_all_be:
                return False
            if getattr(op, 'landing', None) is not None or getattr(op, 'cold_attr', False):
                return False
            if tp is LoadField and getattr(op, 'has_default', False):
                return False
            mut_reads.append((b, j, op))

    if not mut_reads:
        return True

    # Fixed point of transitively loop-invariant values defined in `geom.body` (allowing chained hoists such as
    # `LoadField(logger, cache)` -> `DictItem(cache, key)` when zero shared-heap ops remain inside the loop).
    inv_in_body: set[Value] = set()

    def _arg_inv(v: Value) -> bool:
        if v in inv_in_body or geom.is_invariant(v):
            return True
        base = strip_dup(v)
        return base in inv_in_body or geom.is_invariant(base)

    fp = True
    while fp:
        fp = False
        for b in geom.body:
            for op in b.ops:
                if op in inv_in_body or isinstance(op, BackEdge):
                    continue
                tp = type(op)
                if tp in _PURE_CONST_OPS or tp in (ReadGlobal, GuardGlobal, GuardCell):
                    inv_in_body.add(op)
                    fp = True
                    continue
                if not op.args:
                    continue
                if tp in _NON_INVARIANT_HEAP_FREE_OPS:
                    continue
                if is_shared_heap_op(op) and tp not in _HOISTABLE_MUT_READ_OPS:
                    continue
                if all(_arg_inv(a) for a in op.args):
                    inv_in_body.add(op)
                    fp = True

    if not all(op in inv_in_body for _, _, op in mut_reads):
        return False

    # When 2+ mutable reads exist in `geom.body`, require every one to be genuinely hoistable so one cannot hoist
    # out while another stays behind in the loop body (e.g. a field feeding a loop Phi alongside a flag read).
    if len(mut_reads) >= 2:
        for b, j, op in mut_reads:
            if not _mut_read_will_hoist(b, j, op, geom, muts):
                return False

    return True


def _enclosing_object_locks(
        pre: Block,
        body: set[Block],
        loops: dict[Block, set[Block]],
        index: dict[Block, int],
) -> dict[Value, bool]:
    """Map `strip_dup(owner) -> check_no_dict` for any `ObjectLock` already held in `pre` or an enclosing preheader."""

    locked: dict[Value, bool] = {}
    for op in pre.ops:
        if isinstance(op, ObjectLock):
            base = strip_dup(op.args[0])
            locked[base] = locked.get(base, False) or op.check_no_dict
    for other_hdr, other_body in loops.items():
        if other_body is body or pre not in other_body:
            continue
        outside = [p for p in other_hdr.preds if p in index and p not in other_body]
        if len(outside) != 1:
            continue
        for op in outside[0].ops:
            if isinstance(op, ObjectLock):
                base = strip_dup(op.args[0])
                locked[base] = locked.get(base, False) or op.check_no_dict
    return locked


def _exit_feeding_field_owners(geom: LoopGeometry) -> frozenset[Value]:
    """
    Owners whose `LoadField` in `geom.body` controls a loop exit branch (`normal_only=True` for bounded `ForIter`
    loops so exceptional `_idx` `Leave` bounds checks still hoist, `normal_only=False` for `while` loops so a
    stop-flag object like `while not flag.stop:` is never locked across an unbounded spin).
    """

    bad: set[Value] = set()
    normal_only = geom.is_for_iter_loop
    for b in geom.body:
        for op in b.ops:
            if isinstance(op, LoadField):
                base = strip_dup(op.args[0])
                if base not in bad and feeds_loop_exit(op, geom.body, normal_only=normal_only):
                    bad.add(base)
    return frozenset(bad)


def _analyze_loop_mutations(
        geom: LoopGeometry,
        *,
        nc_ok: bool,
        frame_safe_ok: bool,
        strict_heap: bool,
        loops: dict[Block, set[Block]],
        index: dict[Block, int],
) -> LoopMutations:
    body = geom.body
    raw = LoopMutations(
        nc_ok=nc_ok,
        heap_hoist_ok=False,
        frame_safe_ok=frame_safe_ok,
        has_delete_field=any(isinstance(op, DeleteField) for b in body for op in b.ops),
        stored_offsets=frozenset(op.offset for b in body for op in b.ops if isinstance(op, StoreField)),
        stored_member_ranges=tuple(
            (op.offset, op.offset + MEMBER_BYTE_SIZES[op.kind])
            for b in body
            for op in b.ops
            if isinstance(op, StoreMember)
        ),
        has_dict_mut=any(type(op) in DICT_MUT_OPS for b in body for op in b.ops),
        has_list_mut=any(type(op) in LIST_MUT_OPS for b in body for op in b.ops),
        has_set_mut=any(type(op) in SET_MUT_OPS for b in body for op in b.ops),
        has_array_mut=any(type(op) in ARRAY_MUT_OPS for b in body for op in b.ops),
        has_call_c=any(
            isinstance(op, (CallC, ByteArrayExtend, ByteArrayExtendZero))
            for b in body for op in b.ops
        ),
        killed_in_loop=frozenset(
            a
            for b in body
            for op in b.ops
            if isinstance(op, (Close, Release))
            for a in op.args
        ),
    )
    heap_hoist_ok = nc_ok and (not strict_heap or _loop_heap_hoist_ok(geom, raw))
    obj_lock_ok = (
        strict_heap and
        nc_ok and
        not heap_hoist_ok and
        geom.exits_ok and
        not raw.has_delete_field and
        is_object_lock_safe_body(body)
    )
    already_locked_owners = _enclosing_object_locks(geom.pre, body, loops, index) if obj_lock_ok else {}
    exit_feeding_owners = _exit_feeding_field_owners(geom) if obj_lock_ok else frozenset()
    return dc.replace(
        raw,
        heap_hoist_ok=heap_hoist_ok,
        obj_lock_ok=obj_lock_ok,
        already_locked_owners=already_locked_owners,
        exit_feeding_owners=exit_feeding_owners,
    )


class HoistInvariants(Pass):
    def __init__(
            self,
            *,
            strict_heap: bool = True,
            fact_matcher: CompiledMatcher | None = None,
            hoist_matcher: CompiledMatcher | None = None,
    ) -> None:
        self._strict_heap = strict_heap
        self._fact_matcher = fact_matcher
        self._hoist_matcher = hoist_matcher

    @property
    def name(self) -> str:
        return 'hoist-invariants'

    def run(self, graph: Graph) -> bool:
        changed = eliminate_self_stores(graph)
        if detach_loop_resumed_blocks(graph):
            changed = True
        if elide_range_idx_boxes(graph):
            changed = True

        for _scl_pass in range(16):
            if elide_loop_scalar_local_boxes(graph):
                changed = True
            else:
                break

        # Run up to 2 passes so invariants hoisted from an inner loop (e.g. `self.data`, `GuardType`, `ArrayBuf`)
        # can lift cleanly out of enclosing outer loops too.
        for _pass_idx in range(2):
            if self._hoist_once(graph):
                changed = True
            else:
                break

        if cache_loop_scalar_fields(graph, strict_heap=self._strict_heap, fact_matcher=self._fact_matcher):
            changed = True
        if attach_array_locks(graph):
            changed = True
        if hoist_clobber_array_caches(graph, strict_heap=self._strict_heap):
            changed = True
        if elide_dead_materialize_locals(graph):
            changed = True
        return changed

    def _hoist_once(self, graph: Graph) -> bool:
        changed = False
        order = graph.reachable()
        idom = dominators(order)
        index = {b: i for i, b in enumerate(order)}
        loops = natural_loops(order, idom)
        deleted_locals = {
            op.instr.oparg
            for b in order
            for op in b.ops
            if isinstance(op, Generic) and op.instr.opinfo.name == 'DELETE_FAST'
        }

        where: dict[Value, Block] = {}
        for b in order:
            for phi in b.phis:
                where[phi] = b
            for op in b.ops:
                where[op] = b

        fact_matcher = self._fact_matcher or default_entry_fact_matcher()
        hoist_dispatch = (self._hoist_matcher or default_hoist_op_matcher()).table

        # Outermost first: an invariant goes as far out as it can in one step.
        for header, body in sorted(loops.items(), key=lambda kv: -len(kv[1])):
            outside = [p for p in header.preds if p in index and p not in body]
            if len(outside) != 1:
                continue
            pre = outside[0]
            if not isinstance(pre.term, Jump) or not all(dominates(idom, header, b) for b in body):
                continue
            entry = entry_state(graph, header)
            if entry is None or entry.instr.offset in graph.despecialized:
                continue

            ef = entry_facts(
                graph,
                idom,
                pre,
                deleted_locals,
                matcher=fact_matcher,
            )
            non_null = ef.non_null
            guarded_types = ef.guarded_types
            back_edge_blks = [b for b in body if header in b.successors()]
            nc_ok, back_edges = (False, []) if graph.observed else is_non_clobbering_loop(body)
            frame_safe_ok = nc_ok
            if not nc_ok and not graph.observed:
                frame_safe_ok, back_edges = is_frame_safe_loop(body)

            made: dict[tuple[ta.Any, ...], Op] = {}
            ll_repl: dict[Value, Value] = {}
            used_nc_hoist = False
            if frame_safe_ok:
                ll_repl, ll_hoisted = _hoist_invariant_load_locals(
                    graph,
                    body,
                    pre,
                    idom,
                    index,
                    deleted_locals,
                    non_null,
                    where,
                    made,
                )
                if ll_hoisted:
                    used_nc_hoist = True
                    changed = True

            way = header.preds.index(pre)
            entry = entry.replaced({phi: phi.incoming[way] for phi in header.phis})
            if ll_repl:
                entry = entry.replaced(ll_repl)
            entry = _drop_dead_live_pending(graph, entry)
            if any(where.get(v) in body or v not in where for v in entry.values()):
                if used_nc_hoist:
                    for be in back_edges:
                        be.deopt_on_pending = True
                continue

            exits_ok = all(
                b.successors().count(s) == 1 and isinstance(b.term, (Jump, Branch, ForIter, Send))
                for b in body
                for s in b.successors()
                if s not in body
            )

            geom = LoopGeometry(
                graph=graph,
                order=order,
                idom=idom,
                where=where,
                body=body,
                pre=pre,
                back_edge_blks=back_edge_blks,
                is_for_iter_loop=isinstance(header.term, ForIter),
                exits_ok=exits_ok,
            )
            muts = _analyze_loop_mutations(
                geom,
                nc_ok=nc_ok,
                frame_safe_ok=frame_safe_ok,
                strict_heap=self._strict_heap,
                loops=loops,
                index=index,
            )
            cond_gt_cands = (
                _scan_cond_guard_type_cands(
                    body,
                    where,
                    non_null,
                    guarded_types,
                    muts.has_delete_field,
                    muts.stored_offsets,
                )
                if nc_ok else
                {}
            )
            facts = LoopEntryFacts.from_entry_facts(
                ef,
                cond_gt_cands=cond_gt_cands,
                pre_field_lens=_collect_pre_field_lens(pre),
            )
            acc = HoistAccumulator(
                entry=entry,
                made=made,
                cur_blk=pre,
                used_nc_hoist=used_nc_hoist,
                changed=changed,
                next_lock_slot=first_free_lock_slot(body, pre, loops, index) if muts.obj_lock_ok else 0,
            )
            hctx = HoistLoopCtx(geom, muts, facts, acc)

            for b in sorted(body, key=lambda blk: index[blk]):
                hctx.begin_block(b, bool(back_edge_blks) and all(dominates(idom, b, beb) for beb in back_edge_blks))
                kept: list[Op] = []
                for j, op in enumerate(b.ops):
                    if op in acc.skip_ops:
                        continue

                    if acc.repl:
                        for ai, a in enumerate(op.args):
                            if a in acc.repl:
                                op.args[ai] = acc.repl[a]

                    fn = hoist_dispatch.get(type(op))
                    if fn is not None:
                        acc.cur_idx = j
                        if fn(hctx, op):
                            continue

                    kept.append(op)

                b.ops = kept

            if acc.hoisted_ref_fields:
                _finalize_hoisted_ref_fields(graph, body, order, index, where, acc.hoisted_ref_fields)

            if acc.obj_locks:
                emit_loop_array_unlocks(
                    graph,
                    body,
                    index,
                    [(lop.args[0], lop.slot) for lop in acc.obj_locks.values()],
                )
                acc.used_nc_hoist = True

            if acc.repl:
                graph.replace(acc.repl)

            if muts.frame_safe_ok and ARR.valid and not muts.has_array_mut:
                _hoist_array_views(geom, muts, facts, acc, index)

            if muts.nc_ok and BA.valid and not muts.has_call_c:
                _hoist_bytearray_views(geom, muts, facts, acc, index)

            if muts.nc_ok and not muts.has_call_c:
                _hoist_list_views(geom, muts, facts, acc, index)
            elif not graph.observed and not muts.has_call_c:
                store_rels = [
                    op
                    for b in body
                    for op in b.ops
                    if (
                        isinstance(op, Release) and
                        not op.quiet and
                        not op.observed and
                        op.state is not None and
                        op.state.callee is None and
                        isinstance(op.args[0], StoreListInt)
                    )
                ]
                if store_rels:
                    nc_list_ok, list_bes = is_non_clobbering_loop(
                        body,
                        quiet_release_vals={rel.args[0] for rel in store_rels},
                    )
                    if nc_list_ok and _hoist_list_views(geom, muts, facts, acc, index):
                        for rel in store_rels:
                            rel.quiet = True
                        for be in list_bes:
                            be.deopt_on_pending = True

            if acc.used_nc_hoist:
                for be in back_edges:
                    be.deopt_on_pending = True

            changed = acc.changed

        return changed


HoistUnboxes = HoistInvariants
