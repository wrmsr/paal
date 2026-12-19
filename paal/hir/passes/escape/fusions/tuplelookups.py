"""Tuple-pair comparison virtualization and cross-block 2-tuple dict-lookup scalar replacement."""
import typing as ta

from ....ir.graphs import Block
from ....ir.graphs import Branch
from ....ir.graphs import ForIter
from ....ir.graphs import Graph
from ....ir.graphs import Jump
from ....ir.graphs import Leave
from ....ir.graphs import dominators
from ....ir.ops import BackEdge
from ....ir.ops import BuildTuple
from ....ir.ops import Close
from ....ir.ops import Const
from ....ir.ops import Contains
from ....ir.ops import DeleteField
from ....ir.ops import DictGet
from ....ir.ops import DictItem
from ....ir.ops import DictLookupTuple2
from ....ir.ops import Generic
from ....ir.ops import GuardTupleLen
from ....ir.ops import GuardType
from ....ir.ops import LoadField
from ....ir.ops import LoadLocal
from ....ir.ops import MaterializeLocal
from ....ir.ops import Op
from ....ir.ops import Release
from ....ir.ops import StoreLocal
from ....ir.ops import SwapLocal
from ....ir.ops import TupleCompare
from ....ir.ops import VirtualTuple
from ....ir.reps import Rep
from ....ir.states import FrameState
from ....ir.values import Value
from ...guards import is_non_clobbering
from ...refcounts import classify_src
from ...refcounts import op_kills_src
from ..common import LOCAL_TOUCH_GENERICS
from ..common import VIRTUAL_OPS
from ..common import doms
from ..common import is_cold_state_op
from ..common import is_single_kill
from ..common import replace_virtual_tuple_state
from ..common import state_has_ctor_inst


##
# Tuple-pair comparison virtualization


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


def _match_tuple_compare_kills(
        b: Block,
        bt_l: BuildTuple,
        bt_r: BuildTuple,
        last_l: int,
        last_r: int,
) -> tuple[set[int], bool] | None:
    """Recognize either a paired `Release([bt_a, bt_b]) + Release([bt_b])` or two independent single kills."""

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
            return {k1_i, k2_i}, True
        if is_single_kill(k1, first_bt) and is_single_kill(k2, second_bt):
            return {k1_i, k2_i}, False
        return None

    if (
        last_l != last_r and
        is_single_kill(b.ops[last_l], bt_l) and
        is_single_kill(b.ops[last_r], bt_r)
    ):
        return {last_l, last_r}, False

    return None


def _validate_tuple_compare_span(
        b: Block,
        i_l: int,
        i_r: int,
        i_cmp: int,
        bt_l: BuildTuple,
        bt_r: BuildTuple,
        n: int,
        last_l: int,
        last_r: int,
        kill_indices: set[int],
) -> set[int] | None:
    first_i = min(i_l, i_r)
    last_kill = max(kill_indices)
    l_kinds = ['ssa' if own else classify_src(b, i_l, a) for a, own in zip(bt_l.args, bt_l.owned)]
    r_kinds = ['ssa' if own else classify_src(b, i_r, a) for a, own in zip(bt_r.args, bt_r.owned)]
    deleted_indices: set[int] = set()

    for j in range(first_i + 1, last_kill):
        if j in (i_l, i_r, i_cmp) or j in kill_indices:
            continue
        mid = b.ops[j]
        if not is_non_clobbering(mid):
            return None
        if isinstance(mid, (LoadField, DeleteField, DictItem)) and mid.landing is not None:
            return None

        if i_l < j < last_l:
            for a, kind in zip(bt_l.args, l_kinds):
                if op_kills_src(mid, a, kind):
                    return None
        if i_r < j < last_r:
            for a, kind in zip(bt_r.args, r_kinds):
                if op_kills_src(mid, a, kind):
                    return None

        if any(a is bt_l or a is bt_r for a in mid.args):
            if isinstance(mid, GuardType) and mid.cls is tuple and mid.args[0] in (bt_l, bt_r):
                deleted_indices.add(j)
                continue
            if isinstance(mid, GuardTupleLen) and mid.size == n and mid.args[0] in (bt_l, bt_r):
                deleted_indices.add(j)
                continue
            return None

        if mid.state is not None:
            if state_has_ctor_inst(mid.state, bt_l) or state_has_ctor_inst(mid.state, bt_r):
                return None
            if (
                i_l < j < last_l and
                any(bt_l.owned) and
                not any(v is bt_l for v in mid.state.values())
            ):
                return None
            if (
                i_r < j < last_r and
                any(bt_r.owned) and
                not any(v is bt_r for v in mid.state.values())
            ):
                return None

    return deleted_indices


def _emit_virtual_tuple_kills(graph: Graph, kill_op: Op, stolen: list[Value]) -> list[Op]:
    if not stolen:
        return []
    out: list[Op] = []
    if isinstance(kill_op, Close):
        for a in stolen:
            out.append(ta.cast(Op, graph.add(graph.arena.alloc(Close, args=[a]))))
    elif isinstance(kill_op, Release):
        for m in range(len(stolen)):
            out.append(ta.cast(Op, graph.add(
                graph.arena.alloc(Release, args=stolen[m:], at=kill_op.at, state=kill_op.state),
            )))
    return out


def _commit_tuple_compare_pair(
        graph: Graph,
        b: Block,
        i_l: int,
        i_r: int,
        i_cmp: int,
        cmp_op: TupleCompare,
        bt_l: BuildTuple,
        bt_r: BuildTuple,
        n: int,
        last_l: int,
        last_r: int,
        kill_indices: set[int],
        paired_release: bool,
        deleted_indices: set[int],
) -> None:
    first_i = min(i_l, i_r)
    last_kill = max(kill_indices)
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
    min_kill = min(kill_indices)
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
            if j == min_kill:
                k1 = ta.cast(Release, b.ops[j])
                all_stolen = (
                    [*stolen_l, *stolen_r] if k1.args[0] is bt_l else [*stolen_r, *stolen_l]
                )
                new_span.extend(_emit_virtual_tuple_kills(graph, k1, all_stolen))
            continue
        if j == last_l:
            new_span.extend(_emit_virtual_tuple_kills(graph, b.ops[j], stolen_l))
            continue
        if j == last_r:
            new_span.extend(_emit_virtual_tuple_kills(graph, b.ops[j], stolen_r))
            continue

        mid = b.ops[j]
        if mid.state is not None:
            mid.state = _rewrite_st(mid.state)
        new_span.append(mid)

    b.ops[first_i:last_kill + 1] = new_span
    graph.replace({cmp_op: new_cmp})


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
    last_l = last_r = -1
    for j in range(first_i + 1, len(b.ops)):
        ops_v = b.ops[j].operands()
        if any(v is bt_l for v in ops_v):
            last_l = j
        if any(v is bt_r for v in ops_v):
            last_r = j
    if last_l <= i_cmp or last_r <= i_cmp:
        return False

    matched_kills = _match_tuple_compare_kills(b, bt_l, bt_r, last_l, last_r)
    if matched_kills is None:
        return False
    kill_indices, paired_release = matched_kills

    deleted_indices = _validate_tuple_compare_span(
        b,
        i_l,
        i_r,
        i_cmp,
        bt_l,
        bt_r,
        n,
        last_l,
        last_r,
        kill_indices,
    )
    if deleted_indices is None:
        return False

    if cmp_op.state is not None and (
        state_has_ctor_inst(cmp_op.state, bt_l) or
        state_has_ctor_inst(cmp_op.state, bt_r)
    ):
        return False

    _commit_tuple_compare_pair(
        graph,
        b,
        i_l,
        i_r,
        i_cmp,
        cmp_op,
        bt_l,
        bt_r,
        n,
        last_l,
        last_r,
        kill_indices,
        paired_release,
        deleted_indices,
    )
    return True


##
# Cross-block 2-tuple dict-lookup scalar replacement


def rewrite_tuple2_dict_lookups(graph: Graph, order: list[Block]) -> bool:
    """
    Cross-block scalar replacement for non-escaping 2-tuple `BuildTuple(k0, k1)` used solely as a key to
    `DictGet` / `DictItem(landing=None)` / `Contains(dict|frozendict)` (for example `key = (name, arity)` hoisted
    before a `while env is not None: env.functions.get(key)` loop). Rewrites every lookup to zero-allocation
    `DictLookupTuple2` and replaces `BuildTuple` with `VirtualTuple` + `stolen` drops/closes.
    """

    idom = dominators(order)
    changed = False
    for b_def in order:
        if not b_def.ops:
            continue
        i = 0
        while i < len(b_def.ops):
            op = b_def.ops[i]
            if isinstance(op, BuildTuple) and len(op.args) == 2:
                if _try_virtualize_tuple2_dict_lookup(graph, order, idom, b_def, i, op):
                    changed = True
            i += 1

    return changed


def _is_bt_kill(op: Op, bt: BuildTuple) -> bool:
    if isinstance(op, Close):
        return op.args[0] is bt
    if isinstance(op, Release) and not op.observed:
        return (
            op.args[0] is bt and
            not any(a is bt for a in op.args[1:]) and
            (op.state is None or not any(sv is bt for sv in op.state.values()))
        )
    return False


def _classify_tuple2_elems(bt: BuildTuple) -> tuple[set[int], set[Value]] | None:
    if any(a.rep is not Rep.REF or isinstance(a, VIRTUAL_OPS) for a in bt.args):
        return None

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
            return None
    return watch_locals, owned_elems


def _trace_tuple2_live_span(
        idom: ta.Mapping[Block, Block | None],
        b_def: Block,
        i_def: int,
        bt: BuildTuple,
        owned_elems: set[Value],
) -> dict[Block, tuple[int, int, bool]] | None:
    """
    Trace `bt`'s live region forward from `(b_def, i_def + 1)` stopping at kills of `bt`.
    Maps each live block `lb` -> `(start_idx, stop_idx_exclusive, killed_in_block)`.
    """

    live_span: dict[Block, tuple[int, int, bool]] = {}
    work: list[tuple[Block, int]] = [(b_def, i_def + 1)]
    while work:
        lb, start_i = work.pop()
        if lb in live_span:
            continue
        if lb is not b_def and not doms(idom, b_def, lb):
            return None

        kill_i = -1
        for j in range(start_i, len(lb.ops)):
            if _is_bt_kill(lb.ops[j], bt):
                kill_i = j
                break
        if kill_i >= 0:
            live_span[lb] = (start_i, kill_i + 1, True)
            continue

        live_span[lb] = (start_i, len(lb.ops), False)
        term = lb.term
        if isinstance(term, Leave):
            if state_has_ctor_inst(term.state, bt) or any(v is bt for _, v in term.state.pending):
                return None
            if owned_elems and not any(v is bt for v in term.state.values()):
                return None
            continue

        if isinstance(term, (Jump, Branch)):
            if any(v is bt for v in term.operands()):
                return None
            for s in term.successors():
                if s is b_def:
                    return None
                if s not in live_span:
                    work.append((s, 0))
            continue

        if isinstance(term, ForIter):
            if state_has_ctor_inst(term.state, bt) or any(v is bt for _, v in term.state.pending):
                return None
            if len(term.state.stack) >= 2 and term.state.stack[-2].value is bt:
                return None
            if owned_elems and not any(v is bt for v in term.state.values()):
                return None
            for s in term.successors():
                if s is b_def:
                    return None
                if s not in live_span:
                    work.append((s, 0))
            continue

        # `Return` / `Raise` / `Yield` / `Send` / `Dispatch` while `bt` is still live.
        return None

    return live_span


def _is_supported_tuple2_lookup(op: Op, bt: BuildTuple) -> bool:
    return (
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
    )


def _validate_tuple2_live_uses(
        order: list[Block],
        b_def: Block,
        i_def: int,
        bt: BuildTuple,
        live_span: dict[Block, tuple[int, int, bool]],
        watch_locals: set[int],
        owned_elems: set[Value],
) -> list[BackEdge] | None:
    has_lookup = False
    has_kill = False
    back_edges: list[BackEdge] = []

    for b in order:
        if any(v is bt for p in b.phis for v in p.incoming):
            return None

        span = live_span.get(b)
        if span is None:
            if any(v is bt for op in b.ops for v in op.operands()):
                return None
            if b.term is not None and any(v is bt for v in b.term.operands()):
                return None
            continue

        s_lo, s_hi, killed = span
        for j in range(s_lo):
            if b is b_def and j == i_def:
                continue
            if any(v is bt for v in b.ops[j].operands()):
                return None
        for j in range(s_hi, len(b.ops)):
            if any(v is bt for v in b.ops[j].operands()):
                return None
        if killed and b.term is not None and any(v is bt for v in b.term.operands()):
            return None

        for j in range(s_lo, s_hi):
            op = b.ops[j]
            if watch_locals:
                if isinstance(op, (StoreLocal, SwapLocal, MaterializeLocal)) and op.index in watch_locals:
                    return None
                if isinstance(op, Generic) and op.instr.opinfo.name in LOCAL_TOUCH_GENERICS:
                    return None
            if owned_elems and isinstance(op, (Close, Release)) and op.args[0] in owned_elems:
                return None

            if _is_bt_kill(op, bt):
                has_kill = True
                continue

            if any(a is bt for a in op.args):
                if isinstance(op, GuardType) and op.cls is tuple and op.args[0] is bt:
                    pass
                elif isinstance(op, GuardTupleLen) and op.size == 2 and op.args[0] is bt:
                    pass
                elif _is_supported_tuple2_lookup(op, bt):
                    has_lookup = True
                elif (
                    isinstance(op, Release) and
                    not op.observed and
                    op.args[0] is not bt and
                    any(a is bt for a in op.args[1:])
                ):
                    pass
                else:
                    return None

            if op.state is not None:
                if any(v is bt for v in op.state.values()):
                    if isinstance(op, BackEdge):
                        if state_has_ctor_inst(op.state, bt) or any(v is bt for _, v in op.state.pending):
                            return None
                        back_edges.append(op)
                    elif (
                        not is_cold_state_op(op) or
                        state_has_ctor_inst(op.state, bt) or
                        any(v is bt for _, v in op.state.pending)
                    ):
                        return None
                elif owned_elems and op.LEAVES:
                    return None

    if not has_lookup or (owned_elems and not has_kill):
        return None
    return back_edges


def _rewrite_tuple2_lookup_op(
        graph: Graph,
        op: Op,
        bt: BuildTuple,
        vt: Op,
        stolen: list[Value],
        k0_cls: type | None,
        k1_cls: type | None,
) -> Op | None:
    if isinstance(op, DictGet) and op.args[1] is bt:
        tstate = replace_virtual_tuple_state(op.state, bt, vt, stolen) if op.state is not None else None
        return ta.cast(Op, graph.add(graph.arena.alloc(
            DictLookupTuple2,
            mode='get',
            frozen=op.frozen,
            k0_cls=k0_cls,
            k1_cls=k1_cls,
            args=[op.args[0], bt.args[0], bt.args[1], op.args[2]],
            state=tstate,
        )))

    if isinstance(op, DictItem) and op.landing is None and op.args[1] is bt:
        tstate = replace_virtual_tuple_state(op.state, bt, vt, stolen) if op.state is not None else None
        return ta.cast(Op, graph.add(graph.arena.alloc(
            DictLookupTuple2,
            mode='item',
            frozen=op.frozen,
            k0_cls=k0_cls,
            k1_cls=k1_cls,
            args=[op.args[0], bt.args[0], bt.args[1]],
            state=tstate,
        )))

    if isinstance(op, Contains) and op.kind in (dict, frozendict) and op.args[0] is bt:
        tstate = replace_virtual_tuple_state(op.state, bt, vt, stolen) if op.state is not None else None
        return ta.cast(Op, graph.add(graph.arena.alloc(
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

    return None


def _commit_tuple2_dict_lookup(
        graph: Graph,
        b_def: Block,
        i_def: int,
        bt: BuildTuple,
        live_span: dict[Block, tuple[int, int, bool]],
        back_edges: list[BackEdge],
) -> None:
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

            if _is_bt_kill(op, bt):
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

            dl = _rewrite_tuple2_lookup_op(graph, op, bt, vt, stolen, k0_cls, k1_cls)
            if dl is not None:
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


def _try_virtualize_tuple2_dict_lookup(
        graph: Graph,
        order: list[Block],
        idom: ta.Mapping[Block, Block | None],
        b_def: Block,
        i_def: int,
        bt: BuildTuple,
) -> bool:
    elems = _classify_tuple2_elems(bt)
    if elems is None:
        return False
    watch_locals, owned_elems = elems

    live_span = _trace_tuple2_live_span(idom, b_def, i_def, bt, owned_elems)
    if live_span is None:
        return False

    back_edges = _validate_tuple2_live_uses(order, b_def, i_def, bt, live_span, watch_locals, owned_elems)
    if back_edges is None:
        return False

    _commit_tuple2_dict_lookup(graph, b_def, i_def, bt, live_span, back_edges)
    return True
