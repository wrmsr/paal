"""`dict` / `frozendict` (direct + `.keys()`/`.values()`/`.items()`) and `set` / `frozenset` iterator virtualization."""
import typing as ta

from ....ir.graphs import Block
from ....ir.graphs import Graph
from ....ir.ops import CallC
from ....ir.ops import Const
from ....ir.ops import DictIterVal
from ....ir.ops import Dup
from ....ir.ops import GetIter
from ....ir.ops import GuardType
from ....ir.ops import Null
from ....ir.ops import Op
from ....ir.ops import VirtualBoundMethod
from ....ir.ops import VirtualDictIter
from ....ir.ops import VirtualEmptyDict
from ....ir.ops import VirtualFunc
from ....ir.ops import VirtualSetIter
from ....ir.ops import VirtualTuple
from ....ir.reps import Rep
from ....ir.values import Value
from ..common import is_single_kill
from .common import PairUnpackPlan
from .common import find_steal_kill_after
from .common import plan_pair_unpack_bodies
from .common import rewrite_iter_holders
from .common import scan_iter_uses


##


_DICT_VIEW_MODES: ta.Mapping[object, tuple[int, type, bool]] = frozendict({
    dict.keys: (0, type({}.keys()), False),
    dict.values: (1, type({}.values()), False),
    dict.items: (2, type({}.items()), False),
    frozendict.keys: (0, type({}.keys()), True),
    frozendict.values: (1, type({}.values()), True),
    frozendict.items: (2, type({}.items()), True),
})
_DICT_VIEW_MODES_BY_ID: ta.Mapping[int, tuple[int, type, bool]] = frozendict({
    id(k): v for k, v in _DICT_VIEW_MODES.items()
})


def virtualize_dict_iters(graph: Graph, order: list[Block]) -> bool:
    """
    Scalar-replace non-escaping top-level `for k in d:`, `for k in d.keys():`, `for v in d.values():`, and
    `for k, v in d.items():` with `VirtualDictIter` (+ `DictIterVal` for unpacked `.items()`), eliminating
    dict views, `dict_*iterator` objects, and per-iteration `(k, v)` 2-tuple allocations.
    """

    view_cands: list[tuple[Block, CallC, int, type, bool]] = [
        (b, op, *_DICT_VIEW_MODES_BY_ID[id(op.args[0].obj)])
        for b in order
        for op in b.ops
        if (
            isinstance(op, CallC) and
            op.pure and
            op.method and
            op.target is not None and
            len(op.args) == 2 and
            isinstance(op.args[0], Const) and
            id(op.args[0].obj) in _DICT_VIEW_MODES_BY_ID
        )
    ]
    changed = False
    for def_block, call_op, mode, view_cls, frozen in view_cands:
        if _try_virtualize_dict_view_iter(graph, order, def_block, call_op, mode, view_cls, frozen=frozen):
            changed = True

    key_cands: list[tuple[Block, GetIter]] = [
        (b, op)
        for b in order
        for op in b.ops
        if isinstance(op, GetIter) and (op.kind is dict or op.kind is frozendict)
    ]
    for def_block, gi in key_cands:
        if _try_virtualize_direct_container_iter(graph, order, def_block, gi, is_set=False):
            changed = True

    return changed


def virtualize_set_iters(graph: Graph, order: list[Block]) -> bool:
    """
    Scalar-replace non-escaping top-level `for x in s:` over exact `set` or `frozenset` with `VirtualSetIter`,
    eliminating `set_iterator` GC allocations and `setiter_iternext` C calls.
    """

    cands: list[tuple[Block, GetIter]] = [
        (b, op)
        for b in order
        for op in b.ops
        if isinstance(op, GetIter) and (op.kind is set or op.kind is frozenset)
    ]
    changed = False
    for def_block, gi in cands:
        if _try_virtualize_direct_container_iter(graph, order, def_block, gi, is_set=True):
            changed = True
    return changed


def _try_virtualize_direct_container_iter(
        graph: Graph,
        order: list[Block],
        def_block: Block,
        gi: GetIter,
        *,
        is_set: bool,
) -> bool:
    try:
        i_def = def_block.ops.index(gi)
    except ValueError:
        return False

    c_val = gi.args[0]
    if c_val.rep is not Rep.REF or isinstance(c_val, (VirtualTuple, VirtualEmptyDict, VirtualBoundMethod, VirtualFunc)):
        return False

    steal_next, steal_idx = find_steal_kill_after(def_block, i_def, c_val)
    skip_ops: set[Op] = {steal_next} if steal_next is not None else set()
    scan = scan_iter_uses(order, gi, skip_ops, kill_mode='release_only')
    if scan is None:
        return False

    frozen = gi.kind is (frozenset if is_set else frozendict)
    c_type = (frozenset if frozen else set) if is_set else (frozendict if frozen else dict)

    if steal_next is not None:
        c_own: Value = c_val
        del def_block.ops[steal_idx]
        viter = (
            ta.cast(Op, graph.add(VirtualSetIter(frozen=frozen, args=[c_own])))
            if is_set else
            ta.cast(Op, graph.add(VirtualDictIter(mode=0, frozen=frozen, args=[c_own])))
        )
        def_block.ops[i_def] = viter
    else:
        dup_op = ta.cast(Op, graph.add(Dup(args=[c_val], type=c_type)))
        c_own = dup_op
        viter = (
            ta.cast(Op, graph.add(VirtualSetIter(frozen=frozen, args=[c_own])))
            if is_set else
            ta.cast(Op, graph.add(VirtualDictIter(mode=0, frozen=frozen, args=[c_own])))
        )
        def_block.ops[i_def:i_def + 1] = [dup_op, viter]

    for kop in scan.arg_kill_ops:
        kop.args = [c_own if a is gi else a for a in kop.args]

    rewrite_iter_holders(graph, gi, viter, scan.state_holders)
    return True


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
    if d_val.rep is not Rep.REF or isinstance(d_val, (VirtualTuple, VirtualEmptyDict, VirtualBoundMethod, VirtualFunc)):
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
    if k < len(def_block.ops) and is_single_kill(def_block.ops[k], call_op):
        del_ops.add(def_block.ops[k])

    scan = scan_iter_uses(order, gi, del_ops, kill_mode='release_only', dead_val=call_op)
    if scan is None:
        return False

    body_plans: list[PairUnpackPlan] = []
    if mode == 2:
        checked_plans = plan_pair_unpack_bodies(order, scan.for_iters)
        if checked_plans is None:
            return False
        body_plans = checked_plans

    d_own = ta.cast(Op, graph.add(Dup(args=[d_val], type=frozendict if frozen else dict)))
    vdi = ta.cast(Op, graph.add(VirtualDictIter(mode=mode, frozen=frozen, args=[d_own])))
    new_def_ops: list[Op] = []
    for op in def_block.ops:
        if op is call_op:
            new_def_ops.append(d_own)
            new_def_ops.append(vdi)
        elif op not in del_ops:
            new_def_ops.append(op)
    def_block.ops = new_def_ops

    for kop in scan.arg_kill_ops:
        kop.args = [d_own if a is gi else a for a in kop.args]
    rewrite_iter_holders(graph, gi, vdi, scan.state_holders)

    if mode == 2:
        repl_items: dict[Value, Value] = {}
        for plan in body_plans:
            plan.pair_op.type = None
            dval = ta.cast(Op, graph.add(DictIterVal()))
            new_body_ops: list[Op] = [plan.pair_op, dval]
            for op in plan.body.ops[1:]:
                if op not in plan.to_del:
                    new_body_ops.append(op)
            plan.body.ops = new_body_ops
            repl_items[plan.ti0] = plan.pair_op
            repl_items[plan.ti1] = dval
        graph.replace(repl_items)

    return True
