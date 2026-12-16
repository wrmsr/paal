"""Container, sequence, and dead-box-local peephole fusions."""
import typing as ta

from ....utils import check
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
from ...ir.graphs import dominators
from ...ir.ops import BackEdge
from ...ir.ops import BoolNot
from ...ir.ops import BoolOf
from ...ir.ops import BoolToInt
from ...ir.ops import BoxBool
from ...ir.ops import BoxFloat
from ...ir.ops import BoxInt
from ...ir.ops import BuildList
from ...ir.ops import BuildTuple
from ...ir.ops import Call
from ...ir.ops import CallMapCtor
from ...ir.ops import CheckBreaker
from ...ir.ops import Close
from ...ir.ops import Const
from ...ir.ops import ConstBool
from ...ir.ops import ConstFloat
from ...ir.ops import ConstInt
from ...ir.ops import Contains
from ...ir.ops import DeleteField
from ...ir.ops import DictGet
from ...ir.ops import DictItem
from ...ir.ops import DictLookupTuple2
from ...ir.ops import Dup
from ...ir.ops import FloatBinary
from ...ir.ops import FloatCompare
from ...ir.ops import Generic
from ...ir.ops import GuardClassVersion
from ...ir.ops import GuardFieldIs
from ...ir.ops import GuardIs
from ...ir.ops import GuardListOrTuple
from ...ir.ops import GuardNoDict
from ...ir.ops import GuardNoFrameObject
from ...ir.ops import GuardNonNull
from ...ir.ops import GuardTupleLen
from ...ir.ops import GuardType
from ...ir.ops import IntBinary
from ...ir.ops import IntCompare
from ...ir.ops import IntUnary
from ...ir.ops import IsNone
from ...ir.ops import IsSame
from ...ir.ops import Item
from ...ir.ops import Length
from ...ir.ops import ListAppend
from ...ir.ops import ListExtend
from ...ir.ops import ListReversePrefix
from ...ir.ops import ListSliceStep
from ...ir.ops import ListToTuple
from ...ir.ops import LoadField
from ...ir.ops import LoadLocal
from ...ir.ops import LoadTupleItem
from ...ir.ops import MaterializeLocal
from ...ir.ops import Null
from ...ir.ops import Op
from ...ir.ops import Release
from ...ir.ops import SetAndLen
from ...ir.ops import SetBinop
from ...ir.ops import SetIorSub
from ...ir.ops import StoreListSlice
from ...ir.ops import StoreLocal
from ...ir.ops import SwapLocal
from ...ir.ops import TupleCompare
from ...ir.ops import TupleConcat
from ...ir.ops import TupleItem
from ...ir.ops import TupleSlice
from ...ir.ops import TupleSplice
from ...ir.ops import UnboxFloat
from ...ir.ops import UnboxInt
from ...ir.ops import UnboxNumber
from ...ir.ops import VirtualBoundMethod
from ...ir.ops import VirtualEmptyDict
from ...ir.ops import VirtualTuple
from ...ir.reps import Rep
from ...ir.states import FrameState
from ...ir.values import Value
from ..guards import is_non_clobbering
from ..refcounts import classify_src
from ..refcounts import op_kills_src
from .common import LOCAL_TOUCH_GENERICS
from .common import VIRTUAL_OPS
from .common import build_use_blocks
from .common import is_cold_state_op
from .common import is_single_kill
from .common import replace_state_unboxed
from .common import replace_virtual_tuple_state
from .common import state_has_ctor_inst


##


def elide_dead_box_locals(graph: Graph, order: list[Block]) -> bool:
    return _elide_dead_box_locals(graph, order)


def fuse_tuple_compare_pairs(graph: Graph, order: list[Block]) -> bool:
    changed = False
    for b in order:
        i = 0
        while i < len(b.ops):
            op = b.ops[i]
            if isinstance(op, TupleCompare) and op.left_n == 0 and op.right_n == 0:
                if _try_virtualize_tuple_compare_pair(graph, b, i, op):
                    changed = True
                    continue
            i += 1
    return changed


def rewrite_tuple2_dict_lookups(graph: Graph, order: list[Block]) -> bool:
    return _rewrite_tuple2_dict_lookups(graph, order)


def run_container_fusions(graph: Graph, order: list[Block]) -> bool:
    """Run all container and sequence peephole fusions."""

    changed = False
    if _elide_empty_list_extend(order):
        changed = True
    if _elide_tuple_rebuild(graph, order):
        changed = True
    if _fuse_map_ctor(graph, order):
        changed = True
    if _fuse_list_reverse_prefix(graph, order):
        changed = True
    if _fuse_tuple_splices(graph, order):
        changed = True
    if _fuse_set_ops(graph, order):
        changed = True
    return changed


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
        st2 = replace_state_unboxed(st, {box: raw})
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

                    if isinstance(op, Generic) and op.instr.opinfo.name in LOCAL_TOUCH_GENERICS:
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
                        if is_single_kill(op, box):
                            box_kills.add(op)
                        else:
                            ok = False
                            break

                    elif op.state is not None and any(v is box for v in op.state.values()):
                        in_post = b in post_blocks or (b is b_sw and j > i_sw)
                        if (
                            not in_post or
                            not is_cold_state_op(op) or
                            state_has_ctor_inst(op.state, box) or
                            any(pv is box for _, pv in op.state.pending) or
                            any(lv is box for _, lv in op.state.live)
                        ):
                            ok = False
                            break

                    if isinstance(sw, SwapLocal) and any(v is sw for v in op.operands()):
                        if swap_kill is None and is_single_kill(op, sw):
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
                            state_has_ctor_inst(term.state, box) or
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

                    if pop.state is not None and not is_cold_state_op(pop):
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


def _fuse_list_reverse_prefix(graph: Graph, order: list[Block]) -> bool:
    """
    Fuse `lst[:k + 1] = lst[k::-1]` (`ListSliceStep(lst, k, _, -1, mask=2)` -> `IntBinary add k, 1` ->
    `StoreListSlice(lst, _, k+1, tmp, mask=1)` -> `Close(tmp)`) into zero-allocation in-place
    `ListReversePrefix(lst, k)`.
    """

    use_blocks = build_use_blocks(order)
    changed = False
    for b in order:
        i = 0
        while i < len(b.ops):
            op = b.ops[i]
            if (
                isinstance(op, ListSliceStep) and
                op.none_mask == 2 and
                isinstance(op.args[3], ConstInt) and
                op.args[3].value == -1 and
                op.state is not None and
                use_blocks.get(op) == {b}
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
                            store_idx < 0 and
                            isinstance(mid, StoreListSlice) and
                            mid.none_mask == 1 and
                            mid.args[0] is lst and
                            mid.args[3] is op
                        ):
                            stop_v = mid.args[2]
                            if (
                                isinstance(stop_v, IntBinary) and
                                stop_v.op == 'add' and
                                (
                                    (
                                        stop_v.args[0] is k_val and
                                        isinstance(stop_v.args[1], ConstInt) and
                                        stop_v.args[1].value == 1
                                    )
                                    or (
                                        stop_v.args[1] is k_val and
                                        isinstance(stop_v.args[0], ConstInt) and
                                        stop_v.args[0].value == 1
                                    )
                                )
                            ):
                                store_idx = j
                                add_op = stop_v
                            else:
                                bad = True
                                break

                        elif store_idx >= 0 and kill_idx < 0 and is_single_kill(mid, op):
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
                        add_idx > i and
                        use_blocks.get(add_op) == {b} and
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
            isinstance(k1, Release) and
            not k1.observed and
            k1.args == [first_bt, second_bt] and
            (k1.state is None or not any(sv in (bt_l, bt_r) for sv in k1.state.values())) and
            isinstance(k2, Release) and
            not k2.observed and
            k2.args == [second_bt] and
            (k2.state is None or not any(sv in (bt_l, bt_r) for sv in k2.state.values()))
        ):
            paired_release = True
            kill_indices = {k1_i, k2_i}
        elif is_single_kill(k1, first_bt) and is_single_kill(k2, second_bt):
            kill_indices = {k1_i, k2_i}
        else:
            return False
    elif last_l != last_r and is_single_kill(b.ops[last_l], bt_l) and is_single_kill(b.ops[last_r], bt_r):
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
            if state_has_ctor_inst(mid.state, bt_l) or state_has_ctor_inst(mid.state, bt_r):
                return False
            if j > i_l and j < last_l and any(bt_l.owned) and not any(v is bt_l for v in mid.state.values()):
                return False
            if j > i_r and j < last_r and any(bt_r.owned) and not any(v is bt_r for v in mid.state.values()):
                return False

    if cmp_op.state is not None and (
            state_has_ctor_inst(cmp_op.state, bt_l) or state_has_ctor_inst(cmp_op.state, bt_r)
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
            st = replace_virtual_tuple_state(st, bt_l, vt_l, stolen_l)
        if any(v is bt_r for v in st.values()):
            st = replace_virtual_tuple_state(st, bt_r, vt_r, stolen_r)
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
                if _try_virtualize_tuple2_dict_lookup(graph, order, _doms, b_def, i, op):
                    changed = True
            i += 1

    return changed


def _try_virtualize_tuple2_dict_lookup(
        graph: Graph,
        order: list[Block],
        _doms: ta.Callable[[Block, Block], bool],
        b_def: Block,
        i_def: int,
        bt: BuildTuple,
) -> bool:
    if any(a.rep is not Rep.REF or isinstance(a, VIRTUAL_OPS) for a in bt.args):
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
            if state_has_ctor_inst(term.state, bt) or any(v is bt for _, v in term.state.pending):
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
            if state_has_ctor_inst(term.state, bt) or any(v is bt for _, v in term.state.pending):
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
                if isinstance(op, Generic) and op.instr.opinfo.name in LOCAL_TOUCH_GENERICS:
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
                    (
                        isinstance(op, DictGet) and
                        op.args[1] is bt and
                        op.args[0] is not bt and
                        op.args[2] is not bt
                    ) or
                    (
                        isinstance(op, DictItem) and
                        op.landing is None and
                        op.args[1] is bt and
                        op.args[0] is not bt
                    ) or
                    (
                        isinstance(op, Contains) and
                        op.kind in (dict, frozendict) and
                        op.args[0] is bt and
                        op.args[1] is not bt
                    )
                ):
                    has_lookup = True
                elif (
                    isinstance(op, Release) and
                    not op.observed and
                    op.args[0] is not bt and
                    any(a is bt for a in op.args[1:])
                ):
                    pass
                else:
                    return False

            if op.state is not None:
                if any(v is bt for v in op.state.values()):
                    if isinstance(op, BackEdge):
                        if state_has_ctor_inst(op.state, bt) or any(v is bt for _, v in op.state.pending):
                            return False
                        back_edges.append(op)
                    elif (
                        not is_cold_state_op(op) or
                        state_has_ctor_inst(op.state, bt) or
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
                    replace_virtual_tuple_state(op.state, bt, vt, stolen)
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
                    replace_virtual_tuple_state(op.state, bt, vt, stolen)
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
                    replace_virtual_tuple_state(op.state, bt, vt, stolen)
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
                op.state = replace_virtual_tuple_state(op.state, bt, vt, stolen)
            new_mid.append(op)

        lb.ops[s_lo:s_hi] = new_mid

        if not killed and lb.term is not None:
            if (
                isinstance(lb.term, Leave) and
                lb.term.state is not None and
                any(v is bt for v in lb.term.state.values())
            ):
                lb.term.state = replace_virtual_tuple_state(lb.term.state, bt, vt, stolen)
            elif isinstance(lb.term, ForIter) and any(v is bt for v in lb.term.state.values()):
                lb.term.state = replace_virtual_tuple_state(lb.term.state, bt, vt, stolen)

    if repl:
        graph.replace(repl)
    for be in back_edges:
        be.deopt_on_pending = True
    return True


def _elide_empty_list_extend(order: list[Block]) -> bool:
    """Delete no-op `ListExtend(lst, BuildList 0)` when the empty list has no other uses."""

    use_blocks = build_use_blocks(order)
    changed = False
    for b in order:
        if not b.ops:
            continue
        i = 0
        while i < len(b.ops):
            op = b.ops[i]
            if isinstance(op, BuildList) and not op.args and use_blocks.get(op) == {b}:
                if _try_elide_empty_list_extend(b, i, op):
                    changed = True
                    use_blocks.pop(op, None)
                    continue

            i += 1

    return changed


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
    if not is_single_kill(kill, bl):
        return False
    # Delete highest index first to preserve indices.
    del b.ops[j_kill]
    del b.ops[j_ext]
    del b.ops[i_bl]
    return True


def _elide_tuple_rebuild(graph: Graph, order: list[Block]) -> bool:
    """
    Elide redundant unpack-and-rebuild of an exact tuple (`a, b = t; ...; return (a, b)`, e.g.
    `JSONDecoder.raw_decode`): when `BuildTuple(n, TupleItem(src, 0), ..., TupleItem(src, n-1))` is preceded
    in the same block by `GuardType(tuple, src)`, `GuardTupleLen(n, src)`, and a single `Close(src)` with only
    non-leaving / top-level `Release` ops between `Close(src)` and `BuildTuple`, drop `Close(src)` (registering
    `src` on any intervening `Release` leave-close list) and reuse `src` directly.
    """

    use_blocks = build_use_blocks(order)
    changed = False
    for b in order:
        if len(b.ops) < 4:
            continue
        i = 0
        while i < len(b.ops):
            op = b.ops[i]
            if isinstance(op, BuildTuple) and len(op.args) >= 1:
                if _try_elide_tuple_rebuild(graph, b, i, op, use_blocks):
                    changed = True
                    continue

            i += 1

    return changed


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


def _fuse_map_ctor(graph: Graph, order: list[Block]) -> bool:
    """
    Fuse `ctor(map(fn, seq))` (`Call 2 map` immediately followed by `Call 1 ctor` consuming the map iterator)
    into `CallMapCtor(ctor, fn, seq)` so `paal_rt_call_map_ctor` can loop directly over exact `list`/`tuple`
    inputs and invoke compiled functions (including `functools.partial` / bound methods) via direct frames.
    """

    use_blocks = build_use_blocks(order)
    changed = False
    for b in order:
        if len(b.ops) < 2:
            continue
        i = 0
        while i < len(b.ops):
            op = b.ops[i]
            if (
                type(op) is Call and
                not op.kw and
                not op.observed and
                op.instr.oparg == 2 and
                len(op.args) == 4 and
                isinstance(op.args[0], Const) and
                op.args[0].obj is map and
                isinstance(op.args[1], Null) and
                op.state is not None and
                op.state.callee is None and
                len(op.state.stack) >= 6 and
                use_blocks.get(op) == {b}
            ):
                if _try_fuse_map_ctor(graph, b, i, op):
                    changed = True
                    use_blocks.pop(op, None)
                    continue

            i += 1

    return changed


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
        type(ctor_op) is not Call or
        ctor_op.kw or
        ctor_op.observed or
        ctor_op.instr.oparg != 1 or
        len(ctor_op.args) != 3 or
        not isinstance(ctor_op.args[1], Null) or
        ctor_op.args[2] is not map_op or
        ctor_op.state is None or
        ctor_op.state.callee is not None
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
            ent.local is not None or
            ent.dup or
            ent.value.rep is not Rep.REF or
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
                if _try_fuse_build_list_to_tuple(graph, order, b, i, op):
                    changed = True
                    continue
            i += 1

        # Pattern 2: TupleConcat of TupleSlice / TupleSplice -> TupleSplice (fixpoint for chained `+`)
        while True:
            round_c = False
            for j in range(len(b.ops)):
                op = b.ops[j]
                if isinstance(op, TupleConcat) and op.state is not None and op.state.callee is None:
                    if _try_fuse_tuple_concat(graph, order, b, j, op):
                        changed = True
                        round_c = True
                        break
            if not round_c:
                break

    return changed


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

        if _is_safe_splice_inner_op(o) and not any(a is bl for a in o.args):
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
    sp_state = _rewound_state(bl_state, live_inner_owned)
    sp = ta.cast(Op, graph.add(graph.arena.alloc(TupleSplice, kinds=sp_kinds, args=sp_args, state=sp_state)))

    kept_ops: list[Op] = []
    for ko, snap in kept_plan:
        if snap is not None:
            ko.state = _rewound_state(bl_state, snap)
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
            parts.extend(_extract_splice_parts(ta.cast(TupleSlice | TupleSplice, side)))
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

        if _is_safe_splice_inner_op(o) and not any(a in kill_set for a in o.args):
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
    sp_state = _rewound_state(first_state, live_inner_owned)
    sp = ta.cast(Op, graph.add(graph.arena.alloc(TupleSplice, kinds=sp_kinds, args=sp_args, state=sp_state)))

    kept_ops: list[Op] = []
    for ko, snap in kept_plan:
        if snap is not None:
            ko.state = _rewound_state(first_state, snap)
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
                    isinstance(b.ops[m], Close) and
                    b.ops[m].args[0] is dst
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

                if (
                    mop.state is not None and
                    (
                        any(e.value is op for e in mop.state.stack) or
                        any(v is op for _, v in mop.state.pending) or
                        any(v is op for _, v in mop.state.live) or
                        (mop.state.callee is not None and any(v is op for v in mop.state.callee.values()))
                    )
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
