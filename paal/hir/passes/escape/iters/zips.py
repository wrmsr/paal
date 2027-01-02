"""2..4-argument `zip(seq0, ..., strict=...)` iterator virtualization (`VirtualZipIter` + `ZipVal`)."""
import array
import typing as ta

from .....cpy.layout import array_layout
from ....ir.graphs import Block
from ....ir.graphs import ForIter
from ....ir.graphs import Graph
from ....ir.graphs import dominators
from ....ir.graphs import is_graph_immortal
from ....ir.ops import BoxBool
from ....ir.ops import BoxFloat
from ....ir.ops import BoxInt
from ....ir.ops import BuildTuple
from ....ir.ops import Call
from ....ir.ops import CallC
from ....ir.ops import CheckBreaker
from ....ir.ops import Close
from ....ir.ops import Const
from ....ir.ops import ConstFloat
from ....ir.ops import ConstInt
from ....ir.ops import Dup
from ....ir.ops import GuardListOrTuple
from ....ir.ops import GuardNoFrameObject
from ....ir.ops import GuardType
from ....ir.ops import LoadLocal
from ....ir.ops import LoadStack
from ....ir.ops import MaterializeLocal
from ....ir.ops import Null
from ....ir.ops import Op
from ....ir.ops import Release
from ....ir.ops import StoreLocal
from ....ir.ops import SwapLocal
from ....ir.ops import UnboxFloat
from ....ir.ops import UnboxInt
from ....ir.ops import UnboxNumber
from ....ir.ops import VirtualBoundMethod
from ....ir.ops import VirtualEmptyDict
from ....ir.ops import VirtualFunc
from ....ir.ops import VirtualTuple
from ....ir.ops import VirtualZipIter
from ....ir.ops import ZipVal
from ....ir.ops import is_exact_i64_val
from ....ir.ops import is_s59_int
from ....ir.reps import Rep
from ....ir.values import Value
from ...guards import is_non_clobbering
from ...refcounts import classify_src
from ...refcounts import op_kills_src
from ..common import doms
from .common import plan_tuple_unpack_bodies
from .common import rewrite_iter_holders
from .common import scan_iter_uses


##


_ARR = array_layout()

_ZIP_SEQ_TYPES: tuple[type, ...] = (
    (list, tuple, bytes, str, range, array.array)
    if _ARR.valid else
    (list, tuple, bytes, str, range)
)


def _match_zip_call(op: Op) -> tuple[int, bool] | None:
    """Return `(n_pos, strict)` if `op` is a top-level `zip(s0, ..., [strict=True|False])` call with 2..4 seqs."""

    if (
        type(op) is not Call or
        len(op.args) < 4 or
        not isinstance(op.args[0], Const) or
        op.args[0].obj is not zip or
        not isinstance(op.args[1], Null) or
        op.state is None or
        op.state.callee is not None
    ):
        return None

    if not op.kw:
        n_pos = op.instr.oparg
        if 2 <= n_pos <= 4 and len(op.args) == 2 + n_pos:
            return n_pos, False
        return None

    # `CALL_KW`: args = [Const(zip), Null, seq0..seq_{n_pos-1}, Const(bool), Const(('strict',))]
    n_pos = op.instr.oparg - 1
    if not (2 <= n_pos <= 4) or len(op.args) != 4 + n_pos:
        return None
    kw_val, kw_names = op.args[-2], op.args[-1]
    if (
        isinstance(kw_names, Const) and
        kw_names.obj == ('strict',) and
        isinstance(kw_val, Const) and
        type(kw_val.obj) is bool
    ):
        return n_pos, kw_val.obj
    return None


def virtualize_zip_iters(graph: Graph, order: list[Block]) -> bool:
    """
    Scalar-replace non-escaping top-level 2..4-argument `for a, b[, c[, d]] in zip(seq0, ...[, strict=...]):`
    (exact `list` or `tuple`, including polymorphic `list | tuple` via `GuardListOrTuple`, and PEP 709 inlined
    comprehensions) with `VirtualZipIter` + `ZipVal`, eliminating `Call zip`, `PyZipObject`, sequence iterator
    allocations, and per-iteration tuple allocations.
    """

    cands: list[tuple[Block, Call, int, bool]] = []
    for b in order:
        for op in b.ops:
            if (m := _match_zip_call(op)) is not None:
                cands.append((b, ta.cast(Call, op), m[0], m[1]))
    if not cands:
        return False

    changed = False
    for def_block, call_op, n_pos, strict in cands:
        if _try_virtualize_zip_iter(graph, order, def_block, call_op, n_pos, strict):
            changed = True
    return changed


def _is_zip_seq_type(cls: object) -> bool:
    return any(cls is t for t in _ZIP_SEQ_TYPES)


def _infer_seq_cls(
        order: list[Block],
        idom: dict[Block, Block | None],
        def_block: Block,
        call_op: Call,
        seq: Value,
) -> type | None:
    if _is_zip_seq_type(seq.type):
        return seq.type
    if isinstance(seq, Const) and _is_zip_seq_type(type(seq.obj)):
        return type(seq.obj)
    if (
        isinstance(seq, (Call, CallC)) and
        len(seq.args) >= 2 and
        isinstance(seq.args[0], Const) and
        seq.args[0].obj is range and
        isinstance(seq.args[1], Null)
    ):
        return range
    for b_gt in order:
        if not doms(idom, b_gt, def_block):
            continue
        for o_gt in b_gt.ops:
            if b_gt is def_block and o_gt is call_op:
                break
            if isinstance(o_gt, GuardType) and o_gt.args[0] is seq and _is_zip_seq_type(o_gt.cls):
                return o_gt.cls
    return None


def _rewrite_zip_iter_kills(
        graph: Graph,
        order: list[Block],
        call_op: Call,
        elems: list[Value],
        arg_kill_ops: list[Op],
) -> None:
    kill_set = set(arg_kill_ops)
    if not kill_set:
        return

    for kb in order:
        if not any(op in kill_set for op in kb.ops):
            continue
        new_ops: list[Op] = []
        for op in kb.ops:
            if op not in kill_set:
                new_ops.append(op)
                continue

            if isinstance(op, Close):
                for e in elems:
                    new_ops.append(ta.cast(Op, graph.add(Close(args=[e]))))

            elif isinstance(op, Release):
                if op.args[0] is call_op:
                    tail: list[Value] = []
                    for a in op.args[1:]:
                        if a is call_op:
                            tail.extend(elems)
                        else:
                            tail.append(a)
                    for m in range(len(elems)):
                        new_ops.append(ta.cast(Op, graph.add(
                            Release(args=[*elems[m:], *tail], at=op.at, state=op.state),
                        )))
                else:
                    new_args: list[Value] = []
                    for a in op.args:
                        if a is call_op:
                            new_args.extend(elems)
                        else:
                            new_args.append(a)
                    op.args = new_args
                    new_ops.append(op)

        kb.ops = new_ops


def _infer_zip_array_slot_rep(
        order: list[Block],
        body_plans: list[ta.Any],
        slot: int,
) -> Rep | None:
    if not _ARR.valid:
        return None
    item_vals: set[Value] = set()
    item_locals: set[int] = set()
    for plan in body_plans:
        it = plan.items[slot]
        item_vals.add(it)
        for op in plan.body.ops:
            if isinstance(op, (StoreLocal, SwapLocal)) and op.args[0] is it:
                item_locals.add(op.index)
    for b in order:
        for op in b.ops:
            if isinstance(op, Dup) and op.args[0] in item_vals:
                item_vals.add(op)
            elif isinstance(op, LoadLocal) and op.index in item_locals:
                item_vals.add(op)
    has_int = False
    has_flt = False
    for b in order:
        for op in b.ops:
            if isinstance(op, UnboxNumber) and op.args[0] in item_vals:
                return None
            if isinstance(op, UnboxInt) and op.args[0] in item_vals:
                has_int = True
            elif isinstance(op, UnboxFloat) and op.args[0] in item_vals:
                has_flt = True
    if has_flt and not has_int:
        return Rep.FLOAT
    if has_int and not has_flt and _ARR.sizeof_c_int == 4 and _ARR.sizeof_c_long_long == 8:
        return Rep.INT
    return None


def _try_virtualize_zip_iter(
        graph: Graph,
        order: list[Block],
        def_block: Block,
        call_op: Call,
        n_pos: int,
        strict: bool,
) -> bool:
    try:
        i_def = def_block.ops.index(call_op)
    except ValueError:
        return False

    st_call = call_op.state
    n_win = len(call_op.args)
    if st_call is None or len(st_call.stack) < n_win:
        return False
    win = st_call.stack[len(st_call.stack) - n_win:]
    if win[0].owned or win[1].owned:
        return False
    if call_op.kw and (win[-2].owned or win[-1].owned):
        return False

    seq_ents = win[2:2 + n_pos]
    seqs = call_op.args[2:2 + n_pos]
    owned_seqs: set[Value] = set()
    for ent, seq in zip(seq_ents, seqs):
        if (
            ent.value is not seq or
            ent.local is not None or
            ent.dup or
            seq.rep is not Rep.REF or
            isinstance(seq, (VirtualTuple, VirtualEmptyDict, VirtualBoundMethod, VirtualFunc)) or
            (seq.type is not None and seq.type not in _ZIP_SEQ_TYPES)
        ):
            return False
        if ent.owned:
            if seq in owned_seqs:
                return False
            owned_seqs.add(seq)

    # Collect post-call ops to remove: optional adjacent CheckBreaker / GuardNoFrameObject, plus
    # GuardType(zip, call_op) (which may follow SwapLocal / BuildList 0 in PEP 709 comprehensions).
    del_ops: set[Op] = {call_op}
    k = i_def + 1
    if k < len(def_block.ops) and isinstance(def_block.ops[k], CheckBreaker):
        del_ops.add(def_block.ops[k])
        k += 1
    if k < len(def_block.ops) and isinstance(def_block.ops[k], GuardNoFrameObject):
        del_ops.add(def_block.ops[k])
        k += 1
    for m in range(k, len(def_block.ops)):
        mop = def_block.ops[m]
        if isinstance(mop, GuardType) and mop.cls is zip and mop.args[0] is call_op:
            del_ops.add(mop)
            break

    all_immortal = all(isinstance(s, Const) and is_graph_immortal(graph, s.obj) for s in seqs)
    scan = scan_iter_uses(
        order,
        call_op,
        del_ops,
        kill_mode='release_or_immortal_close',
        seq_immortal=all_immortal,
    )
    if scan is None:
        return False

    body_plans = plan_tuple_unpack_bodies(order, scan.for_iters, n_pos)
    if body_plans is None:
        return False
    if any(it.borrowed for p in body_plans for it in p.items):
        return False

    need_idom = any(s.type not in _ZIP_SEQ_TYPES for s in seqs)
    idom = dominators(order) if need_idom else {}
    clss: list[type | None] = [
        s.type if s.type in _ZIP_SEQ_TYPES else _infer_seq_cls(order, idom, def_block, call_op, s)
        for s in seqs
    ]

    # Emit all type guards BEFORE any Dup so a guard miss leaves `st_call` with original ownership intact.
    insert_ops: list[Op] = []
    for seq, cls in zip(seqs, clss):
        if cls is None:
            insert_ops.append(ta.cast(Op, graph.add(GuardListOrTuple(args=[seq], state=st_call))))

    seq_owns: list[Value] = []
    for ent, seq, cls in zip(seq_ents, seqs, clss):
        if ent.owned:
            seq_owns.append(seq)
        else:
            dup_s = ta.cast(Op, graph.add(Dup(args=[seq], type=cls)))
            seq_owns.append(dup_s)
            insert_ops.append(dup_s)

    ur_list: list[Rep | None] = []
    for j, cls in enumerate(clss):
        if cls is bytes or cls is range:
            ur_list.append(Rep.INT)
        elif cls is array.array:
            ur_list.append(_infer_zip_array_slot_rep(order, body_plans, j))
        else:
            ur_list.append(None)
    vzi_ur: tuple[Rep | None, ...] = tuple(ur_list) if any(r is not None for r in ur_list) else ()
    vzi = ta.cast(Op, graph.add(VirtualZipIter(
        kinds=tuple(clss),
        strict=strict,
        unboxed_reps=vzi_ur,
        args=seq_owns,
    )))
    insert_ops.append(vzi)

    new_def_ops: list[Op] = []
    for op in def_block.ops:
        if op is call_op:
            new_def_ops.extend(insert_ops)
        elif op not in del_ops:
            new_def_ops.append(op)
    def_block.ops = new_def_ops

    _rewrite_zip_iter_kills(graph, order, call_op, seq_owns, scan.arg_kill_ops)
    rewrite_iter_holders(graph, call_op, vzi, scan.state_holders)

    repl_items: dict[Value, Value] = {}
    for plan in body_plans:
        head_ops: list[Op] = []
        if ur_list[0] is not None:
            zv0 = ta.cast(Op, graph.add(ZipVal(index=0, rep=ur_list[0])))
            box0 = ta.cast(Op, graph.add(BoxInt(args=[zv0]) if ur_list[0] is Rep.INT else BoxFloat(args=[zv0])))
            head_ops.extend((zv0, box0))
            repl_items[plan.items[0]] = box0
        else:
            plan.pair_op.type = None
            head_ops.append(plan.pair_op)
            repl_items[plan.items[0]] = plan.pair_op

        for j in range(1, n_pos):
            urj = ur_list[j]
            if urj is not None:
                zvj = ta.cast(Op, graph.add(ZipVal(index=j, rep=urj)))
                boxj = ta.cast(Op, graph.add(BoxInt(args=[zvj]) if urj is Rep.INT else BoxFloat(args=[zvj])))
                head_ops.extend((zvj, boxj))
                repl_items[plan.items[j]] = boxj
            else:
                zvj = ta.cast(Op, graph.add(ZipVal(index=j)))
                head_ops.append(zvj)
                repl_items[plan.items[j]] = zvj

        new_body_ops: list[Op] = head_ops
        for op in plan.body.ops[1:]:
            if op not in plan.to_del:
                new_body_ops.append(op)
        plan.body.ops = new_body_ops

    graph.replace(repl_items)
    return True


##
# Temporary `BuildTuple` elimination inside `VirtualZipIter`


def virtualize_zip_tuples(graph: Graph, order: list[Block]) -> bool:
    """
    Scalar-replace temporary `BuildTuple(a0..a_{k-1})` (`1 <= k <= 8`) passed directly as an operand of
    `VirtualZipIter` (e.g. `for h, v in zip(state, (a, b, c, d, e, f, g, hh)):`) with `VirtualTuple`,
    eliminating temporary tuple allocation and unwrapping dead `BoxInt`/`BoxFloat` elements (with unboxed
    `ZipVal` when every element is uniformly `Rep.INT` or `Rep.FLOAT`).
    """

    cands: list[tuple[Block, VirtualZipIter]] = [
        (b, op)
        for b in order
        for op in b.ops
        if isinstance(op, VirtualZipIter) and any(
            k is tuple and isinstance(a, BuildTuple) and 1 <= len(a.args) <= 8
            for k, a in zip(op.kinds, op.args)
        )
    ]
    if not cands:
        return False

    changed = False
    for def_block, vzi in cands:
        for slot in range(len(vzi.args)):
            if _try_virtualize_zip_tuple_slot(graph, order, def_block, vzi, slot):
                changed = True
    return changed


def _rewrite_zip_tuple_kills(
        graph: Graph,
        bt: BuildTuple,
        owned_elems: list[Value],
        bt_kills: list[tuple[Block, Op]],
) -> None:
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
                for e in owned_elems:
                    new_ops.append(ta.cast(Op, graph.add(Close(args=[e]))))

            elif isinstance(op, Release):
                if op.args[0] is bt:
                    tail: list[Value] = []
                    for a in op.args[1:]:
                        if a is bt:
                            tail.extend(owned_elems)
                        else:
                            tail.append(a)
                    if owned_elems:
                        for m in range(len(owned_elems)):
                            new_ops.append(ta.cast(Op, graph.add(
                                Release(args=[*owned_elems[m:], *tail], at=op.at, state=op.state),
                            )))
                else:
                    new_args: list[Value] = []
                    for a in op.args:
                        if a is bt:
                            new_args.extend(owned_elems)
                        else:
                            new_args.append(a)
                    if new_args:
                        op.args = new_args
                        new_ops.append(op)

        kb.ops = new_ops


def _try_virtualize_zip_tuple_slot(
        graph: Graph,
        order: list[Block],
        def_block: Block,
        vzi: VirtualZipIter,
        slot: int,
) -> bool:
    if (
        vzi.kinds[slot] is not tuple or
        (vzi.unboxed_reps and vzi.unboxed_reps[slot] is not None)
    ):
        return False

    bt = vzi.args[slot]
    if not isinstance(bt, BuildTuple) or not (1 <= len(bt.args) <= 8):
        return False
    if sum(1 for a in vzi.args if a is bt) != 1:
        return False

    try:
        i_bt = def_block.ops.index(bt)
        i_vzi = def_block.ops.index(vzi)
    except ValueError:
        return False
    if i_bt >= i_vzi:
        return False

    arg_kinds = [
        'ssa' if own else classify_src(def_block, i_bt, a)
        for a, own in zip(bt.args, bt.owned)
    ]
    guard_mids: list[Op] = []
    for mid in def_block.ops[i_bt + 1:i_vzi]:
        if not is_non_clobbering(mid):
            return False
        if any(a is bt for a in mid.args):
            return False
        for a, kind in zip(bt.args, arg_kinds):
            if op_kills_src(mid, a, kind):
                return False
        if mid.LEAVES or mid.state is not None:
            if not isinstance(mid, (GuardListOrTuple, GuardType)):
                return False
            if mid.state is not None and any(v is bt for v in mid.state.values()):
                guard_mids.append(mid)

    guard_mid_set = set(guard_mids)

    # Validate all uses of `bt`, collect `ForIter` users of `vzi`, and count external uses of owned boxes.
    owned_box_cands: set[Value] = {
        a for a, own in zip(bt.args, bt.owned)
        if own and isinstance(a, (BoxInt, BoxFloat))
    }
    box_ext_uses: dict[Value, int] = {b: 0 for b in owned_box_cands}
    box_def_block: dict[Value, Block] = {}
    bt_kills: list[tuple[Block, Op]] = []
    vzi_for_iters: list[ForIter] = []

    for b in order:
        for phi in b.phis:
            for iv in phi.incoming:
                if iv is bt:
                    return False
                if iv in box_ext_uses:
                    box_ext_uses[iv] += 1

        for op in b.ops:
            if op in owned_box_cands:
                box_def_block[op] = b
            if op is bt:
                continue
            if op is not vzi:
                if any(a is bt for a in op.args):
                    if isinstance(op, Close) and op.args[0] is bt:
                        bt_kills.append((b, op))
                    elif isinstance(op, Release) and not op.observed:
                        bt_kills.append((b, op))
                    else:
                        return False
                if op.state is not None and op not in guard_mid_set:
                    if any(v is bt for v in op.state.values()):
                        return False

            for a in op.args:
                if a in box_ext_uses:
                    box_ext_uses[a] += 1
            if op.state is not None:
                for sv in op.state.values():
                    if sv in box_ext_uses:
                        box_ext_uses[sv] += 1

        term = b.term
        if term is None:
            continue
        if any(v is bt for v in term.operands()):
            return False
        for tv in term.operands():
            if tv in box_ext_uses:
                box_ext_uses[tv] += 1
        if (
            isinstance(term, ForIter) and
            term.viter is None and
            term.state.callee is None and
            len(term.state.stack) >= 2 and
            term.state.stack[-2].value is vzi
        ):
            vzi_for_iters.append(term)

    # Identify owned single-use BoxInt/BoxFloat ops we can safely unwrap & delete (must occur once in `bt.args`).
    bt_arg_counts: dict[Value, int] = {}
    for a in bt.args:
        bt_arg_counts[a] = bt_arg_counts.get(a, 0) + 1

    del_boxes: set[Op] = set()
    for a, own in zip(bt.args, bt.owned):
        if (
            own and
            isinstance(a, (BoxInt, BoxFloat)) and
            bt_arg_counts[a] == 1 and
            box_ext_uses.get(a, 1) == 0 and
            a in box_def_block
        ):
            del_boxes.add(a)

    # If a pure guard between `bt` and `vzi` holds `bt` in its `FrameState`, disallow un-deletable owned REF
    # elements (those would need closing if the guard misses before `vzi` is reached).
    if guard_mids:
        for a, own in zip(bt.args, bt.owned):
            if own and a not in del_boxes and not (isinstance(a, Const) and is_graph_immortal(graph, a.obj)):
                return False

    # Unwrap elements where possible.
    unwrapped: list[tuple[Value, bool]] = []
    for a, own in zip(bt.args, bt.owned):
        if a in del_boxes:
            unwrapped.append((a.args[0], False))
        elif not own and isinstance(a, (BoxInt, BoxFloat)):
            if not is_exact_i64_val(a.args[0]):
                unwrapped.append((a.args[0], False))
            else:
                unwrapped.append((a, own))
        elif (
            not own and
            isinstance(a, MaterializeLocal) and
            len(a.args) == 1 and
            a.args[0].rep in (Rep.INT, Rep.FLOAT) and
            not is_exact_i64_val(a.args[0])
        ):
            unwrapped.append((a.args[0], False))
        else:
            unwrapped.append((a, own))

    # Check if all elements can form a uniform unboxed `Rep.INT` or `Rep.FLOAT` VirtualTuple.
    def _is_const_s59(v: Value, own: bool) -> bool:
        return (
            isinstance(v, Const) and
            type(v.obj) is int and
            is_s59_int(v.obj) and
            (not own or is_graph_immortal(graph, v.obj))
        )

    def _is_const_float(v: Value, own: bool) -> bool:
        return (
            isinstance(v, Const) and
            type(v.obj) is float and
            (not own or is_graph_immortal(graph, v.obj))
        )

    uniform_rep: Rep | None = None
    if all(v.rep is Rep.INT or _is_const_s59(v, own) for v, own in unwrapped):
        uniform_rep = Rep.INT
    elif all(v.rep is Rep.FLOAT or _is_const_float(v, own) for v, own in unwrapped):
        uniform_rep = Rep.FLOAT

    # Verify ForIter bodies can accept an unboxed slot upgrade before converting constants.
    body_targets: list[tuple[Block, Op]] = []
    if uniform_rep is not None and vzi_for_iters:
        can_unbox = True
        for fi in vzi_for_iters:
            body = fi.body
            if len(body.preds) != 1 or body.phis or not body.ops:
                can_unbox = False
                break
            if slot == 0:
                if isinstance(body.ops[0], LoadStack) and body.ops[0].depth == len(fi.state.stack):
                    body_targets.append((body, body.ops[0]))
                else:
                    can_unbox = False
                    break
            else:
                found_zv: Op | None = None
                for bop in body.ops[:8]:
                    if isinstance(bop, ZipVal) and bop.index == slot and bop.rep is Rep.REF:
                        found_zv = bop
                        break
                if found_zv is not None:
                    body_targets.append((body, found_zv))
                else:
                    can_unbox = False
                    break
        if not can_unbox:
            uniform_rep = None
            body_targets.clear()
    else:
        uniform_rep = None

    const_ops: list[Op] = []
    vt_pre_elems: list[Value] = []
    vt_vzi_elems: list[Value] = []
    dups: list[Op] = []

    for v, own in unwrapped:
        if uniform_rep is Rep.INT and isinstance(v, Const):
            ci = ta.cast(Op, graph.add(ConstInt(value=v.obj)))
            const_ops.append(ci)
            vt_pre_elems.append(ci)
            vt_vzi_elems.append(ci)
        elif uniform_rep is Rep.FLOAT and isinstance(v, Const):
            cf = ta.cast(Op, graph.add(ConstFloat(obj=v.obj)))
            const_ops.append(cf)
            vt_pre_elems.append(cf)
            vt_vzi_elems.append(cf)
        elif v.rep is not Rep.REF or isinstance(v, (Const, Null, BoxBool)):
            vt_pre_elems.append(v)
            vt_vzi_elems.append(v)
        elif own:
            vt_pre_elems.append(v)
            vt_vzi_elems.append(v)
        else:
            dup = ta.cast(Op, graph.add(Dup(args=[v], type=v.type)))
            dups.append(dup)
            vt_pre_elems.append(v)
            vt_vzi_elems.append(dup)

    vt_vzi = ta.cast(Op, graph.add(VirtualTuple(args=vt_vzi_elems)))
    if guard_mids and dups:
        vt_pre = ta.cast(Op, graph.add(VirtualTuple(args=vt_pre_elems)))
        at_bt_ops: list[Op] = [*const_ops, vt_pre]
        at_vzi_ops: list[Op] = [*dups, vt_vzi]
        for gm in guard_mids:
            if gm.state is not None:
                gm.state = gm.state.replaced({bt: vt_pre})
    elif guard_mids:
        at_bt_ops = [*const_ops, vt_vzi]
        at_vzi_ops = []
        for gm in guard_mids:
            if gm.state is not None:
                gm.state = gm.state.replaced({bt: vt_vzi})
    else:
        at_bt_ops = const_ops
        at_vzi_ops = [*dups, vt_vzi]

    new_def_ops: list[Op] = []
    for op in def_block.ops:
        if op in del_boxes:
            continue
        if op is bt:
            new_def_ops.extend(at_bt_ops)
        elif op is vzi:
            new_def_ops.extend(at_vzi_ops)
            new_def_ops.append(vzi)
        else:
            new_def_ops.append(op)
    def_block.ops = new_def_ops

    if del_boxes:
        for b_del in {box_def_block[bx] for bx in del_boxes}:
            if b_del is not def_block:
                b_del.ops = [op for op in b_del.ops if op not in del_boxes]

    vzi.args[slot] = vt_vzi
    owned_elems = [
        e for e in vt_vzi_elems
        if e.rep is Rep.REF and not isinstance(e, (Const, Null, BoxBool))
    ]
    _rewrite_zip_tuple_kills(graph, bt, owned_elems, bt_kills)

    if uniform_rep is not None and body_targets:
        ur: list[Rep | None] = list(vzi.unboxed_reps) if vzi.unboxed_reps else [None] * len(vzi.args)
        ur[slot] = uniform_rep
        vzi.unboxed_reps = tuple(ur)
        repl_body: dict[Value, Value] = {}
        for body, old_op in body_targets:
            idx_op = body.ops.index(old_op)
            new_zv = ta.cast(Op, graph.add(ZipVal(index=slot, rep=uniform_rep)))
            new_box = ta.cast(Op, graph.add(
                BoxInt(args=[new_zv]) if uniform_rep is Rep.INT else BoxFloat(args=[new_zv]),
            ))
            body.ops[idx_op:idx_op + 1] = [new_zv, new_box]
            repl_body[old_op] = new_box
        graph.replace(repl_body)

    return True
