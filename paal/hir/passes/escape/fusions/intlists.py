"""
Local non-escaping `list[int]` and `list[float]` unboxing (`BuildList` / `ListRepeat` -> `BuildIntList` /
`IntListAppend` / `IntListItem` / `IntListStore` / `IntListLen` / `IntListPop` / `IntListReduce` /
`IntListCheckLen`, plus `VirtualSeqIter` / `VirtualZipIter`).

Converts a function-private `BuildList` or `ListRepeat(BuildList([val]), count)` whose elements are all compact
s59 `int`s (or all `float`s) and whose uses are confined to `ListAppend`, `StoreListInt` (discarded old value),
`Item(list, ...)` (non-landing), `Length(list)`, 0-arg `list.pop()`, `sum()` (int only), `min()`/`max()`,
`UnpackList`, `VirtualSeqIter` (forward/reversed), `VirtualZipIter`, guards, kills, and at most one never-loaded
non-argument local variable into a stack-resident 64-element `RawIntList` / `RawFloatList` (spilling to
`PyMem_Malloc` above 64 elements).

When the local variable remains live across an enclosing loop back-edge to the allocation site (e.g. a
per-iteration buffer reassigned on every outer-loop pass), uses standard IDF SSA phi placement with a 2-slot
ping-pong buffer (`slot` / `alt_slot`) so the previous iteration's list stays intact for cold deopts while the
new list is built.
"""
import typing as ta

from .....opinfo.intrinsics import StoreLocal as IntrinsicStoreLocal
from .....utils import check
from ....ir.graphs import STATE_TERM_TYPES
from ....ir.graphs import Block
from ....ir.graphs import Dispatch
from ....ir.graphs import ForIter
from ....ir.graphs import Graph
from ....ir.graphs import Leave
from ....ir.graphs import Raise
from ....ir.graphs import Send
from ....ir.graphs import Yield
from ....ir.graphs import dominates
from ....ir.graphs import dominators
from ....ir.ops import BackEdge
from ....ir.ops import BoxFloat
from ....ir.ops import BoxInt
from ....ir.ops import BuildIntList
from ....ir.ops import BuildList
from ....ir.ops import Call
from ....ir.ops import CallBound
from ....ir.ops import CallBuiltin
from ....ir.ops import CallC
from ....ir.ops import CallEx
from ....ir.ops import CallKnown
from ....ir.ops import CheckBreaker
from ....ir.ops import Close
from ....ir.ops import Const
from ....ir.ops import ConstFloat
from ....ir.ops import ConstInt
from ....ir.ops import Dup
from ....ir.ops import FloatIterVal
from ....ir.ops import Generic
from ....ir.ops import GuardNoFrameObject
from ....ir.ops import GuardNonNull
from ....ir.ops import GuardType
from ....ir.ops import IntListAppend
from ....ir.ops import IntListCheckLen
from ....ir.ops import IntListItem
from ....ir.ops import IntListLen
from ....ir.ops import IntListPop
from ....ir.ops import IntListReduce
from ....ir.ops import IntListStore
from ....ir.ops import Item
from ....ir.ops import Length
from ....ir.ops import ListAppend
from ....ir.ops import ListExtend
from ....ir.ops import ListRepeat
from ....ir.ops import LoadLocal
from ....ir.ops import LoadStack
from ....ir.ops import MaterializeLocal
from ....ir.ops import Null
from ....ir.ops import Op
from ....ir.ops import RangeIdx
from ....ir.ops import Release
from ....ir.ops import StoreListInt
from ....ir.ops import StoreLocal
from ....ir.ops import SwapLocal
from ....ir.ops import UnboxFloat
from ....ir.ops import UnboxInt
from ....ir.ops import UnboxNumber
from ....ir.ops import UnpackItem
from ....ir.ops import UnpackList
from ....ir.ops import VirtualList
from ....ir.ops import VirtualSeqIter
from ....ir.ops import VirtualZipIter
from ....ir.ops import ZipVal
from ....ir.ops import is_exact_i64_val
from ....ir.ops import is_s59_int
from ....ir.reps import Rep
from ....ir.states import FrameState
from ....ir.states import StackEntry
from ....ir.values import Phi
from ....ir.values import Value
from ..common import LOCAL_TOUCH_GENERICS
from ..common import is_cold_state_op
from ..common import is_single_kill
from ..common import replace_state_unboxed
from ..common import state_has_ctor_inst


##


MAX_RAW_INT_LIST_SLOTS: int = 6
_RAW_INT_LIST_INLINE_CAP: int = 64

_ElemSpec: ta.TypeAlias = tuple[Value | None, int | float | None]


def _extract_elem_arg(v: Value, is_float: bool) -> _ElemSpec | None:
    """
    Return `(raw_val, None)` for `BoxInt`/`BoxFloat`/1-arg `MaterializeLocal` or `(None, const)` for
    `Const(s59)` / `Const(float)`, else `None`.
    """

    if is_float:
        if isinstance(v, BoxFloat) and v.args[0].rep is Rep.FLOAT:
            return v.args[0], None
        if isinstance(v, MaterializeLocal) and len(v.args) == 1 and v.args[0].rep is Rep.FLOAT:
            return v.args[0], None
        if isinstance(v, Const) and type(v.obj) is float:
            return None, v.obj
        return None

    if isinstance(v, BoxInt) and v.args[0].rep is Rep.INT and not is_exact_i64_val(v.args[0]):
        return v.args[0], None
    if (
        isinstance(v, MaterializeLocal) and
        len(v.args) == 1 and
        v.args[0].rep is Rep.INT and
        not is_exact_i64_val(v.args[0])
    ):
        return v.args[0], None
    if isinstance(v, Const) and is_s59_int(v.obj):
        return None, int(v.obj)
    return None


def _state_mentions_local(st: FrameState, idx: int) -> bool:
    return (
        any(e.local == idx for e in st.stack) or
        any(pi == idx for pi, _ in st.pending) or
        any(li == idx for li, _ in st.live)
    )


def _op_allows_pending(op: Op) -> bool:
    if isinstance(op, Release) and op.observed:
        return False
    if isinstance(op, Generic):
        return op.instr.opinfo.name == 'JUMP_BACKWARD' or (
            op.instr.opinfo.control == 'next' and
            op.state is not None and
            op.state.callee is None and
            not any(isinstance(s, IntrinsicStoreLocal) for s in op.instr.opinfo.recipe)
        )
    return True


def _add_pending_ref(st: FrameState, idx: int, v_il: Value) -> FrameState:
    if any(pi == idx for pi, _ in st.pending):
        return st
    new_pend = tuple(sorted((*st.pending, (idx, v_il)), key=lambda p: p[0]))
    return FrameState(st.instr, st.stack, new_pend, st.live, st.drops, st.callee)


def _replace_borrowed_in_state(st: FrameState, target: Value, raw: Value) -> FrameState:
    if not any(e.value is target and not e.owned and not e.dup and e.local is None for e in st.stack):
        return st
    return FrameState(
        st.instr,
        tuple(
            StackEntry(raw, False, None, False)
            if (e.value is target and not e.owned and not e.dup and e.local is None) else e
            for e in st.stack
        ),
        st.pending,
        st.live,
        st.drops,
        st.callee,
    )


def _dominance_frontiers(
        order: list[Block],
        idom: dict[Block, Block | None],
) -> dict[Block, set[Block]]:
    in_order = set(order)
    df: dict[Block, set[Block]] = {b: set() for b in order}
    for b in order:
        valid_preds = [p for p in b.preds if p in in_order]
        if len(valid_preds) < 2:
            continue
        ib = idom.get(b)
        for p in valid_preds:
            runner: Block | None = p
            while runner is not None and runner is not ib:
                df[runner].add(b)
                runner = idom.get(runner)
    return df


def _iterated_df(seed: Block, df: dict[Block, set[Block]]) -> set[Block]:
    idf: set[Block] = set()
    work: list[Block] = [seed]
    while work:
        cur = work.pop()
        for y in df.get(cur, ()):
            if y not in idf:
                idf.add(y)
                work.append(y)
    return idf


def _reachable_from_succs(start: Block) -> set[Block]:
    seen: set[Block] = set()
    work: list[Block] = list(start.successors())
    while work:
        b = work.pop()
        if b in seen:
            continue
        seen.add(b)
        work.extend(b.successors())
    return seen


def _find_or_insert_null(graph: Graph, start_blk: Block) -> Value:
    for op in start_blk.ops:
        if isinstance(op, Null):
            return op
    nv = ta.cast(Op, graph.add(Null()))
    start_blk.ops.insert(0, nv)
    return nv


def _invalid_raw_list_state(st: FrameState, target: Value) -> bool:
    return (
        any(dv is target for dv in st.drops) or
        any(pv is target for _, pv in st.pending) or
        any(lv is target for _, lv in st.live) or
        state_has_ctor_inst(st, target) or
        any(e.value is target and e.local is not None for e in st.stack)
    )


def _unbox_one_list(
        graph: Graph,
        order: list[Block],
        idom: dict[Block, Block | None],
        df: dict[Block, set[Block]],
        start_blk: Block,
        b_def: Block,
        cand: BuildList | ListRepeat,
        next_slot: int,
        *,
        is_float: bool,
) -> int:
    """Try to unbox `cand` (`BuildList` or `ListRepeat`). Returns slots consumed (`0`, `1`, or `2`)."""

    if not dominates(idom, start_blk, b_def):
        return 0

    is_repeat = isinstance(cand, ListRepeat)
    seed: BuildList | None = None
    b_seed: Block | None = None
    seed_del_ops: set[Op] = set()
    seed_box_to_del: Op | None = None
    fill_spec: _ElemSpec | None = None
    fill_vl_arg: Value | None = None
    init_specs: list[_ElemSpec] = []

    if is_repeat:
        if cand.state is None or len(cand.args) != 2:
            return 0
        if not isinstance(cand.args[0], BuildList) or len(cand.args[0].args) != 1:
            return 0
        if cand.args[1].rep is not Rep.INT or is_exact_i64_val(cand.args[1]):
            return 0
        seed = cand.args[0]
        fill_spec = _extract_elem_arg(seed.args[0], is_float)
        if fill_spec is None:
            return 0
        for sb in order:
            if seed in sb.ops:
                b_seed = sb
                break
        if b_seed is None or not dominates(idom, start_blk, b_seed) or not dominates(idom, b_seed, b_def):
            return 0
        fill_vl_arg = fill_spec[0] if fill_spec[0] is not None else seed.args[0]
    else:
        if len(cand.args) > _RAW_INT_LIST_INLINE_CAP:
            return 0
        for a in cand.args:
            spec = _extract_elem_arg(a, is_float)
            if spec is None:
                return 0
            init_specs.append(spec)

    # Build use lists to inspect `StoreListInt`, `SwapLocal`, `Item`, and `seed` consumers cleanly.
    op_arg_users: dict[Value, list[Op]] = {}
    phi_used: set[Value] = set()
    term_nonstate_used: set[Value] = set()

    for b in order:
        for phi in b.phis:
            for iv in phi.incoming:
                phi_used.add(iv)
        for op in b.ops:
            for a in op.args:
                op_arg_users.setdefault(a, []).append(op)
        if b.term is not None:
            tst = getattr(b.term, 'state', None)
            st_set: set[Value] = set(tst.values()) if tst is not None else set()
            for v in b.term.operands():
                if v not in st_set:
                    term_nonstate_used.add(v)

    if cand in phi_used or cand in term_nonstate_used:
        return 0

    # Validate the 1-element `BuildList` seed when unboxing `ListRepeat(BuildList([val]), count)`.
    seed_in_states = False
    if seed is not None:
        if seed in phi_used or seed in term_nonstate_used:
            return 0
        seed_elem = seed.args[0]
        if seed.owned and seed.owned[0] and not isinstance(seed_elem, Const):
            if not isinstance(seed_elem, (BoxInt, BoxFloat)):
                return 0
            if seed_elem in phi_used or seed_elem in term_nonstate_used:
                return 0
            se_users = op_arg_users.get(seed_elem, [])
            if se_users != [seed]:
                return 0
            for ob in order:
                for oop in ob.ops:
                    if oop.state is not None and any(v is seed_elem for v in oop.state.values()):
                        return 0
                if ob.term is not None:
                    otst = getattr(ob.term, 'state', None)
                    if otst is not None and any(v is seed_elem for v in otst.values()):
                        return 0
            seed_box_to_del = seed_elem

        for ob in order:
            for oop in ob.ops:
                if oop is seed:
                    continue
                if oop.state is not None and any(v is seed for v in oop.state.values()):
                    if oop is not cand and not is_cold_state_op(oop):
                        return 0
                    if _invalid_raw_list_state(oop.state, seed):
                        return 0
                    seed_in_states = True
                if any(a is seed for a in oop.args):
                    if oop is cand and cand.args[0] is seed and cand.args[1] is not seed:
                        continue
                    if isinstance(oop, GuardType) and oop.cls is list and oop.args[0] is seed:
                        seed_del_ops.add(oop)
                    elif isinstance(oop, GuardNonNull) and oop.args[0] is seed:
                        seed_del_ops.add(oop)
                    elif is_single_kill(oop, seed):
                        seed_del_ops.add(oop)
                    else:
                        return 0
            if ob.term is not None:
                otst = getattr(ob.term, 'state', None)
                if otst is not None and any(v is seed for v in otst.values()):
                    if not isinstance(ob.term, Leave) or _invalid_raw_list_state(otst, seed):
                        return 0
                    seed_in_states = True

    # Collect all `ForIter` terminators keyed by their virtual iterator value for fast `VirtualSeqIter`/`VirtualZipIter`
    # body validation.
    viter_for_iters: dict[Value, list[ForIter]] = {}
    for b in order:
        if (
            isinstance(b.term, ForIter) and
            b.term.viter is None and
            b.term.state.callee is None and
            len(b.term.state.stack) >= 2
        ):
            viter_for_iters.setdefault(b.term.state.stack[-2].value, []).append(b.term)

    def _validate_vseq(vsi: VirtualSeqIter) -> list[tuple[Block, LoadStack]] | None:
        if vsi.sliced or vsi.unboxed_int or vsi.unboxed_float or (vsi.kind is not list and vsi.kind is not None):
            return None
        out_t: list[tuple[Block, LoadStack]] = []
        for fi in viter_for_iters.get(vsi, ()):
            fb = fi.body
            if len(fb.preds) != 1 or fb.phis or not fb.ops:
                return None
            if not (isinstance(fb.ops[0], LoadStack) and fb.ops[0].depth == len(fi.state.stack)):
                return None
            out_t.append((fb, fb.ops[0]))
        return out_t

    def _validate_vzip(vzi: VirtualZipIter, slot: int) -> list[tuple[Block, Op]] | None:
        if (vzi.kinds[slot] is not list and vzi.kinds[slot] is not None):
            return None
        if vzi.unboxed_reps and vzi.unboxed_reps[slot] is not None:
            return None
        out_t: list[tuple[Block, Op]] = []
        for fi in viter_for_iters.get(vzi, ()):
            fb = fi.body
            if len(fb.preds) != 1 or fb.phis or not fb.ops:
                return None
            if slot == 0:
                if not (isinstance(fb.ops[0], LoadStack) and fb.ops[0].depth == len(fi.state.stack)):
                    return None
                out_t.append((fb, fb.ops[0]))
            else:
                found_zv: Op | None = None
                for bop in fb.ops[:8]:
                    if isinstance(bop, ZipVal) and bop.index == slot and bop.rep is Rep.REF:
                        found_zv = bop
                        break
                if found_zv is None:
                    return None
                out_t.append((fb, found_zv))
        return out_t

    # Scan all uses of `cand` across `order`.
    append_ops: dict[Op, _ElemSpec] = {}
    extend_ops: dict[ListExtend, tuple[int | float, ...]] = {}
    store_ops: dict[StoreListInt, tuple[Value | None, int | float | None, Op | None]] = {}
    item_ops: list[Item] = []
    len_ops: list[Length] = []
    pop_ops: list[CallC] = []
    reduce_ops: dict[CallBuiltin, str] = {}
    unpack_ops: dict[UnpackList, list[UnpackItem]] = {}
    vseq_ops: list[tuple[VirtualSeqIter, list[tuple[Block, LoadStack]]]] = []
    vzip_ops: list[tuple[VirtualZipIter, int, list[tuple[Block, Op]]]] = []
    dup_to_del: set[Op] = set()
    dup_strip_releases: dict[Release, set[Value]] = {}
    extra_del_ops: set[Op] = set()
    kill_ops: set[Op] = set()
    fold_guards: set[Op] = set()
    sw_op: SwapLocal | StoreLocal | None = None
    b_sw: Block | None = None
    i_sw: int = -1

    _reduce_kind_map: dict[str, str] = {'min1': 'min', 'max1': 'max'}
    if not is_float:
        _reduce_kind_map['sum1'] = 'sum'

    for b in order:
        for j, op in enumerate(b.ops):
            if op is cand:
                continue

            if op.state is not None and _invalid_raw_list_state(op.state, cand):
                return 0

            if not any(a is cand for a in op.args):
                continue

            if isinstance(op, ListAppend):
                if op.args[0] is not cand or op.args[1] is cand:
                    return 0
                spec = _extract_elem_arg(op.args[1], is_float)
                if spec is None:
                    return 0
                append_ops[op] = spec

            elif (
                isinstance(op, ListExtend) and
                len(op.args) == 2 and
                op.args[0] is cand and
                isinstance(op.args[1], Const) and
                type(op.args[1].obj) is tuple and
                1 <= len(op.args[1].obj) <= _RAW_INT_LIST_INLINE_CAP
            ):
                tup_ext = op.args[1].obj
                if is_float:
                    if not all(type(x) is float for x in tup_ext):
                        return 0
                elif not all(type(x) is int and is_s59_int(x) for x in tup_ext):
                    return 0
                extend_ops[op] = tup_ext

            elif isinstance(op, StoreListInt):
                if len(op.args) != 3 or op.args[0] is not cand or op.args[2] is cand:
                    return 0
                spec = _extract_elem_arg(op.args[2], is_float)
                if spec is None:
                    return 0
                if op in phi_used or op in term_nonstate_used:
                    return 0
                s_users = op_arg_users.get(op, [])
                old_kill: Op | None = None
                if len(s_users) == 1 and is_single_kill(s_users[0], op):
                    old_kill = s_users[0]
                elif s_users:
                    return 0
                for ob in order:
                    for oop in ob.ops:
                        if oop is not old_kill and oop.state is not None and any(v is op for v in oop.state.values()):
                            return 0
                    if ob.term is not None:
                        otst = getattr(ob.term, 'state', None)
                        if otst is not None and any(v is op for v in otst.values()):
                            return 0
                store_ops[op] = (spec[0], spec[1], old_kill)

            elif isinstance(op, Item):
                if op.kind is not list or len(op.args) != 2 or op.args[0] is not cand or op.landing is not None:
                    return 0
                item_ops.append(op)

            elif isinstance(op, Length):
                if op.kind is not list or op.args[0] is not cand:
                    return 0
                len_ops.append(op)

            elif (
                isinstance(op, CallC) and
                op.method and
                len(op.args) == 2 and
                isinstance(op.args[0], Const) and
                op.args[0].obj is list.pop and
                op.args[1] is cand and
                op.landing is None and
                not op.observed and
                op.state is not None and
                op.state.callee is None
            ):
                pop_ops.append(op)
                k_nxt = j + 1
                if (
                    k_nxt < len(b.ops) and
                    isinstance((nxt_op := b.ops[k_nxt]), CheckBreaker) and
                    nxt_op.instr is op.state.instr
                ):
                    extra_del_ops.add(nxt_op)
                    k_nxt += 1
                    if k_nxt < len(b.ops) and isinstance(b.ops[k_nxt], GuardNoFrameObject):
                        extra_del_ops.add(b.ops[k_nxt])

            elif (
                isinstance(op, CallBuiltin) and
                op.kind in _reduce_kind_map and
                op.sure and
                len(op.args) == 3 and
                isinstance(op.args[1], Null) and
                op.args[2] is cand and
                op.landing is None and
                not op.observed and
                op.state is not None and
                op.state.callee is None
            ):
                reduce_ops[op] = _reduce_kind_map[op.kind]
                k_nxt = j + 1
                if (
                    k_nxt < len(b.ops) and
                    isinstance((nxt_op := b.ops[k_nxt]), CheckBreaker) and
                    nxt_op.instr is op.state.instr
                ):
                    extra_del_ops.add(nxt_op)
                    k_nxt += 1
                    if k_nxt < len(b.ops) and isinstance(b.ops[k_nxt], GuardNoFrameObject):
                        extra_del_ops.add(b.ops[k_nxt])

            elif isinstance(op, UnpackList) and op.args[0] is cand and op.state is not None:
                n_up = op.size
                if j + 1 + n_up > len(b.ops):
                    return 0
                u_items: list[UnpackItem] = []
                for ui_idx in range(n_up):
                    uop = b.ops[j + 1 + ui_idx]
                    if not (isinstance(uop, UnpackItem) and uop.index == ui_idx):
                        return 0
                    u_items.append(uop)
                unpack_ops[op] = u_items

            elif isinstance(op, VirtualSeqIter) and op.args[0] is cand:
                vt = _validate_vseq(op)
                if vt is None:
                    return 0
                vseq_ops.append((op, vt))

            elif isinstance(op, VirtualZipIter):
                for zslot, za in enumerate(op.args):
                    if za is cand:
                        vzt = _validate_vzip(op, zslot)
                        if vzt is None:
                            return 0
                        vzip_ops.append((op, zslot, vzt))

            elif isinstance(op, Dup) and op.args[0] is cand:
                if op in phi_used or op in term_nonstate_used:
                    return 0
                d_users = op_arg_users.get(op, [])
                non_kill_u: list[Op] = []
                d_closes: list[Op] = []
                d_rels: list[Release] = []
                for du in d_users:
                    if isinstance(du, Close) and du.args[0] is op:
                        d_closes.append(du)
                    elif isinstance(du, Release) and not du.observed:
                        d_rels.append(du)
                    else:
                        non_kill_u.append(du)
                if len(non_kill_u) != 1:
                    return 0
                # Ensure `op` is never referenced in any `FrameState`.
                for ob in order:
                    for oop in ob.ops:
                        if oop.state is not None and any(v is op for v in oop.state.values()):
                            return 0
                    if ob.term is not None:
                        otst = getattr(ob.term, 'state', None)
                        if otst is not None and any(v is op for v in otst.values()):
                            return 0
                nu = non_kill_u[0]
                if isinstance(nu, VirtualSeqIter) and nu.args[0] is op:
                    vt = _validate_vseq(nu)
                    if vt is None:
                        return 0
                    vseq_ops.append((nu, vt))
                elif isinstance(nu, VirtualZipIter) and sum(1 for a in nu.args if a is op) == 1:
                    zslot = nu.args.index(op)
                    vzt = _validate_vzip(nu, zslot)
                    if vzt is None:
                        return 0
                    vzip_ops.append((nu, zslot, vzt))
                else:
                    return 0
                dup_to_del.add(op)
                extra_del_ops.update(d_closes)
                for dr in d_rels:
                    dup_strip_releases.setdefault(dr, set()).add(op)

            elif isinstance(op, GuardType) and op.cls is list and op.args[0] is cand:
                fold_guards.add(op)

            elif isinstance(op, GuardNonNull) and op.args[0] is cand:
                fold_guards.add(op)

            elif is_single_kill(op, cand):
                kill_ops.add(op)

            elif isinstance(op, (SwapLocal, StoreLocal)) and op.args[0] is cand:
                if sw_op is not None:
                    return 0
                sw_op = op
                b_sw = b
                i_sw = j

            else:
                return 0

        if b.term is not None:
            tst = getattr(b.term, 'state', None)
            if tst is not None and _invalid_raw_list_state(tst, cand):
                return 0

    # Must actually do something useful (at least one list op or non-empty/repeat init).
    if not (
        append_ops or extend_ops or store_ops or item_ops or len_ops or pop_ops or
        reduce_ops or unpack_ops or vseq_ops or vzip_ops or init_specs or is_repeat
    ):
        return 0

    # For empty `BuildList([])` in float mode, require at least one float append/extend/store so empty lists with
    # only `len()` stay on `is_float=False`.
    if not is_repeat and not init_specs and is_float and not (append_ops or extend_ops or store_ops):
        return 0

    # Validate local slot if `sw_op` is present, and plan SSA phi placement for local `k`.
    sw_kill: Op | None = None
    k_idx: int = -1
    idf: set[Block] = set()
    post_store: set[Block] = set()
    is_ping_pong = False
    n_slots_needed = 1

    if sw_op is not None:
        b_sw = check.not_none(b_sw)
        k_idx = sw_op.index
        if not (graph.argcount <= k_idx < graph.nlocalsplus):
            return 0
        if not dominates(idom, b_def, b_sw):
            return 0

        if isinstance(sw_op, SwapLocal):
            if sw_op in phi_used or sw_op in term_nonstate_used:
                return 0
            sw_users = op_arg_users.get(sw_op, [])
            if len(sw_users) == 1 and is_single_kill(sw_users[0], sw_op):
                sw_kill = sw_users[0]
            elif sw_users:
                return 0
            for ob in order:
                for oop in ob.ops:
                    if oop is not sw_kill and oop.state is not None and any(v is sw_op for v in oop.state.values()):
                        return 0
                if ob.term is not None:
                    otst = getattr(ob.term, 'state', None)
                    if otst is not None and any(v is sw_op for v in otst.values()):
                        return 0

        post_store = _reachable_from_succs(b_sw)
        idf = _iterated_df(b_sw, df)

        # Local `k_idx` must have zero LoadLocal, zero other writes, zero LOCAL_TOUCH_GENERICS, and zero mentions
        # in any FrameState anywhere in the graph - EXCEPT earlier in the same non-loop block `b_sw` when `sw_op`
        # is a `StoreLocal` (e.g. PEA-sunk `VirtualList` pending entries before `BuildList` + `StoreLocal`).
        for b in order:
            for j, op in enumerate(b.ops):
                if op is sw_op:
                    continue
                if isinstance(op, (LoadLocal, StoreLocal, SwapLocal, MaterializeLocal)) and op.index == k_idx:
                    return 0
                if isinstance(op, Generic) and op.instr.opinfo.name in LOCAL_TOUCH_GENERICS:
                    return 0
                if op.state is not None and _state_mentions_local(op.state, k_idx):
                    if not (b is b_sw and j < i_sw and b_sw not in post_store and isinstance(sw_op, StoreLocal)):
                        return 0
            if b.term is not None and isinstance(b.term, STATE_TERM_TYPES):
                tst = b.term.state
                if tst is not None and _state_mentions_local(tst, k_idx):
                    return 0

        in_order = set(order)
        for yb in idf:
            if not dominates(idom, start_blk, yb):
                return 0
            if any(len(p.successors()) != 1 for p in yb.preds if p in in_order):
                return 0

        is_ping_pong = (b_def in post_store) or (b_def is b_sw and b_def in post_store)
        n_slots_needed = 2 if is_ping_pong else 1

        pop_set: set[Op] = set(pop_ops)
        reduce_set: set[Op] = set(reduce_ops)
        pending_blocks = post_store | {b_sw}
        for pb in pending_blocks:
            start_j = (i_sw + 1) if (pb is b_sw and pb not in post_store) else 0
            for j in range(start_j, len(pb.ops)):
                pop = pb.ops[j]
                if (
                    pop is sw_op or
                    pop is sw_kill or
                    pop in kill_ops or
                    pop in fold_guards or
                    pop in seed_del_ops or
                    pop in extra_del_ops or
                    pop in pop_set or
                    pop in reduce_set
                ):
                    continue
                if pop.state is not None and not _op_allows_pending(pop):
                    return 0
                if pb.loop and isinstance(pop, (Call, CallKnown, CallBound, CallEx, CallC, Generic)):
                    return 0
            if isinstance(pb.term, (Raise, Yield, Send)):
                return 0

    if next_slot + n_slots_needed > MAX_RAW_INT_LIST_SLOTS:
        return 0

    # Plan rewriting for every element/reduction-producing op (`Item`, `list.pop()`, `sum`/`min`/`max`,
    # `UnpackItem`): check whether it needs a `BoxInt`/`BoxFloat` for any non-unbox REF use or exact-frame mention.
    unpack_item_ops: list[UnpackItem] = [u for us in unpack_ops.values() for u in us]
    val_prod_ops: list[Op] = [*item_ops, *pop_ops, *reduce_ops, *unpack_item_ops]
    val_prod_set: set[Value] = set(val_prod_ops)
    exact_state_items: set[Value] = set()
    for b in order:
        for op in b.ops:
            if op in extra_del_ops:
                continue
            if op.state is not None and not is_cold_state_op(op):
                for sv in op.state.values():
                    if sv in val_prod_set:
                        exact_state_items.add(sv)
        if b.term is not None and not isinstance(b.term, Leave):
            tst = getattr(b.term, 'state', None)
            if tst is not None:
                for sv in tst.values():
                    if sv in val_prod_set:
                        exact_state_items.add(sv)

    unbox_types: tuple[type[Op], ...] = (UnboxFloat, UnboxNumber) if is_float else (UnboxInt,)
    val_plans: dict[Op, tuple[list[Op], list[Op], bool]] = {}
    for vp in val_prod_ops:
        if vp in phi_used or vp in term_nonstate_used or vp in exact_state_items:
            need_box = True
            unboxes: list[Op] = []
            it_kills: list[Op] = []
        else:
            unboxes = []
            it_kills = []
            need_box = False
            for u in op_arg_users.get(vp, []):
                if isinstance(u, unbox_types) and u.args[0] is vp:
                    unboxes.append(u)
                elif is_single_kill(u, vp):
                    it_kills.append(u)
                else:
                    need_box = True
        val_plans[vp] = (unboxes, it_kills, need_box)

    # All checks passed! Commit the transformation.
    null_v: Value | None = None
    phi_k: dict[Block, Phi] = {}
    k_val_in: dict[Block, Value] = {}
    k_val_out: dict[Block, Value] = {}

    if sw_op is not None:
        b_sw = check.not_none(b_sw)
        null_v = _find_or_insert_null(graph, start_blk)
        in_order = set(order)
        for yb in idf:
            ph = ta.cast(Phi, graph.add(Phi(incoming=[null_v for _ in yb.preds], rep=Rep.REF)))
            yb.phis.append(ph)
            phi_k[yb] = ph

    slot0 = next_slot
    slot1 = (next_slot + 1) if is_ping_pong else -1

    def _materialize_elem_arg(spec: _ElemSpec, emit_into: list[Op]) -> Value:
        raw_v, cval = spec
        if raw_v is not None:
            return raw_v
        if is_float:
            cf = ta.cast(Op, graph.add(ConstFloat(obj=float(check.not_none(cval)))))
            emit_into.append(cf)
            return cf
        ci = ta.cast(Op, graph.add(ConstInt(value=int(check.not_none(cval)))))
        emit_into.append(ci)
        return ci

    v_il = ta.cast(BuildIntList, graph.add(BuildIntList(
        slot=slot0,
        alt_slot=slot1,
        is_float=is_float,
        repeat=is_repeat,
        state=cand.state if is_repeat else None,
        args=[],
    )))

    if sw_op is not None:
        b_sw = check.not_none(b_sw)
        null_v = check.not_none(null_v)
        for b in order:
            if b is start_blk or not dominates(idom, start_blk, b):
                k_val_in[b] = null_v
            elif b in phi_k:
                k_val_in[b] = phi_k[b]
            else:
                parent = idom.get(b)
                k_val_in[b] = k_val_out[parent] if (parent is not None and parent in k_val_out) else null_v
            k_val_out[b] = v_il if b is b_sw else k_val_in[b]

        in_order = set(order)
        for yb, ph in phi_k.items():
            ph.incoming = [k_val_out[p] if (p in in_order and p in k_val_out) else null_v for p in yb.preds]

    del_ops: set[Op] = set(kill_ops) | set(fold_guards) | seed_del_ops | dup_to_del | extra_del_ops
    if seed_box_to_del is not None:
        del_ops.add(seed_box_to_del)
    if sw_op is not None:
        del_ops.add(sw_op)
    if sw_kill is not None:
        del_ops.add(sw_kill)
    for _, _, old_k in store_ops.values():
        if old_k is not None:
            del_ops.add(old_k)

    unpack_item_to_elem_idx: dict[UnpackItem, int] = {}
    for up_op, u_items in unpack_ops.items():
        for ui_idx, u_op in enumerate(u_items):
            unpack_item_to_elem_idx[u_op] = up_op.size - 1 - ui_idx

    repl: dict[Value, Value] = {cand: v_il}
    seed_vl: Op | None = None
    if seed is not None and seed_in_states:
        seed_vl = ta.cast(Op, graph.add(VirtualList(args=[check.not_none(fill_vl_arg)])))
        repl[seed] = seed_vl

    unbox_state_repl: dict[Value, Value] = {}
    borrowed_state_repl: dict[Value, Value] = {}
    before_sw_ops: set[Op] = set()
    elem_rep = Rep.FLOAT if is_float else Rep.INT

    def _emit_val_prod(orig_op: Op, raw_op: Op, emit_into: list[Op]) -> None:
        unboxes, it_kills, need_box = val_plans[orig_op]
        emit_into.append(raw_op)
        for u in unboxes:
            repl[u] = raw_op
            del_ops.add(u)
        if need_box:
            box_op = ta.cast(Op, graph.add(
                BoxFloat(args=[raw_op]) if is_float else BoxInt(args=[raw_op]),
            ))
            emit_into.append(box_op)
            repl[orig_op] = box_op
            borrowed_state_repl[orig_op] = raw_op
        else:
            for k_op in it_kills:
                del_ops.add(k_op)
            unbox_state_repl[orig_op] = raw_op

    pop_op_set: set[Op] = set(pop_ops)

    for b in order:
        new_ops: list[Op] = []
        seen_sw = b is not b_sw
        for op in b.ops:
            if op is sw_op:
                seen_sw = True
                continue
            if op in del_ops:
                continue

            start_len = len(new_ops)
            if isinstance(op, Release) and op in dup_strip_releases:
                drop_dups = dup_strip_releases[op]
                if op.args[0] not in drop_dups:
                    op.args = [op.args[0], *(a for a in op.args[1:] if a not in drop_dups)]
                    new_ops.append(op)

            elif seed is not None and op is seed:
                if seed_vl is not None:
                    new_ops.append(seed_vl)

            elif op is cand:
                bl_args: list[Value] = []
                if is_ping_pong:
                    check.not_none(null_v)
                    bl_args.append(k_val_in[b_def])
                if is_repeat:
                    bl_args.append(_materialize_elem_arg(check.not_none(fill_spec), new_ops))
                    bl_args.append(cand.args[1])
                else:
                    for spec in init_specs:
                        bl_args.append(_materialize_elem_arg(spec, new_ops))
                v_il.args = bl_args
                new_ops.append(v_il)

            elif op in append_ops:
                raw_v = _materialize_elem_arg(append_ops[op], new_ops)
                new_ops.append(ta.cast(Op, graph.add(IntListAppend(args=[v_il, raw_v], is_float=is_float))))

            elif isinstance(op, ListExtend) and op in extend_ops:
                for cv in extend_ops[op]:
                    raw_ev = _materialize_elem_arg((None, cv), new_ops)
                    new_ops.append(ta.cast(Op, graph.add(IntListAppend(args=[v_il, raw_ev], is_float=is_float))))

            elif isinstance(op, StoreListInt) and op in store_ops:
                raw_spec = store_ops[op]
                raw_v = _materialize_elem_arg((raw_spec[0], raw_spec[1]), new_ops)
                new_ops.append(ta.cast(Op, graph.add(IntListStore(
                    args=[v_il, op.args[1], raw_v],
                    is_float=is_float,
                    state=op.state,
                ))))

            elif isinstance(op, Item) and op in val_plans:
                it_raw = ta.cast(Op, graph.add(IntListItem(
                    args=[v_il, op.args[1]],
                    non_neg=op.non_neg,
                    is_float=is_float,
                    rep=elem_rep,
                    state=op.state,
                )))
                _emit_val_prod(op, it_raw, new_ops)

            elif op in pop_op_set:
                pop_raw = ta.cast(Op, graph.add(IntListPop(
                    args=[v_il],
                    is_float=is_float,
                    rep=elem_rep,
                    state=op.state,
                )))
                _emit_val_prod(op, pop_raw, new_ops)

            elif isinstance(op, CallBuiltin) and op in reduce_ops:
                red_raw = ta.cast(Op, graph.add(IntListReduce(
                    kind=reduce_ops[op],
                    is_float=is_float,
                    rep=elem_rep,
                    args=[v_il],
                    state=op.state,
                )))
                _emit_val_prod(op, red_raw, new_ops)

            elif isinstance(op, UnpackList) and op in unpack_ops:
                new_ops.append(ta.cast(Op, graph.add(IntListCheckLen(
                    size=op.size,
                    args=[v_il],
                    state=op.state,
                ))))

            elif isinstance(op, UnpackItem) and op in unpack_item_to_elem_idx:
                ci_u = ta.cast(Op, graph.add(ConstInt(value=unpack_item_to_elem_idx[op])))
                new_ops.append(ci_u)
                u_raw = ta.cast(Op, graph.add(IntListItem(
                    args=[v_il, ci_u],
                    checked=False,
                    non_neg=True,
                    is_float=is_float,
                    rep=elem_rep,
                    state=None,
                )))
                _emit_val_prod(op, u_raw, new_ops)

            elif isinstance(op, Length) and op in len_ops:
                len_op = ta.cast(Op, graph.add(IntListLen(args=[v_il])))
                new_ops.append(len_op)
                repl[op] = len_op

            else:
                new_ops.append(op)

            if not seen_sw:
                for added_op in new_ops[start_len:]:
                    before_sw_ops.add(added_op)

        b.ops = [op for op in new_ops if op not in del_ops]

    # Rewrite matched `VirtualSeqIter` and `VirtualZipIter` consumers onto `v_il` with unboxed body yields.
    for vsi, vseq_targets in vseq_ops:
        vsi.args[0] = v_il
        vsi.kind = list
        if not is_float:
            vsi.unboxed_int = True
        for fb, old_ls in vseq_targets:
            idx_ls = fb.ops.index(old_ls)
            raw_it = ta.cast(Op, graph.add(FloatIterVal() if is_float else RangeIdx()))
            box_it = ta.cast(Op, graph.add(BoxFloat(args=[raw_it]) if is_float else BoxInt(args=[raw_it])))
            fb.ops[idx_ls:idx_ls + 1] = [raw_it, box_it]
            repl[old_ls] = box_it

    for vzi, zslot, vzip_targets in vzip_ops:
        vzi.args[zslot] = v_il
        ks = list(vzi.kinds)
        ks[zslot] = list
        vzi.kinds = tuple(ks)
        ur: list[Rep | None] = list(vzi.unboxed_reps) if vzi.unboxed_reps else [None] * len(vzi.args)
        ur[zslot] = elem_rep
        vzi.unboxed_reps = tuple(ur)
        for fb, old_op in vzip_targets:
            idx_z = fb.ops.index(old_op)
            new_zv = ta.cast(Op, graph.add(ZipVal(index=zslot, rep=elem_rep)))
            new_box = ta.cast(Op, graph.add(BoxFloat(args=[new_zv]) if is_float else BoxInt(args=[new_zv])))
            fb.ops[idx_z:idx_z + 1] = [new_zv, new_box]
            repl[old_op] = new_box

    # Second cleanup pass for `del_ops` discovered during iteration (e.g. UnboxInt/UnboxFloat/Close).
    for b in order:
        if any(op in del_ops for op in b.ops):
            b.ops = [op for op in b.ops if op not in del_ops]

    # Update cold-state `FrameState`s for unboxed items (before `graph.replace` rewrites `op -> box_op`).
    if unbox_state_repl or borrowed_state_repl:
        for b in order:
            for op in b.ops:
                if op.state is not None and is_cold_state_op(op):
                    st = op.state
                    if unbox_state_repl:
                        st = replace_state_unboxed(st, unbox_state_repl)
                    for target, raw in borrowed_state_repl.items():
                        st = _replace_borrowed_in_state(st, target, raw)
                    op.state = st
            if isinstance(b.term, Leave) and b.term.state is not None:
                tst = b.term.state
                if unbox_state_repl:
                    tst = replace_state_unboxed(tst, unbox_state_repl)
                for target, raw in borrowed_state_repl.items():
                    tst = _replace_borrowed_in_state(tst, target, raw)
                b.term.state = tst

    # Apply SSA replacements (`cand -> v_il`, `seed -> VirtualList`, `Unbox -> IntListItem`, `Length -> IntListLen`).
    graph.replace(repl)

    # Stamp `(k_idx, k_val)` into `state.pending` wherever `k_val` is not `null_v`.
    if sw_op is not None:
        b_sw = check.not_none(b_sw)
        null_v = check.not_none(null_v)
        for b in order:
            in_kv = k_val_in[b]
            out_kv = k_val_out[b]
            if b is b_sw:
                for op in b.ops:
                    if op.state is not None:
                        kv = in_kv if op in before_sw_ops else v_il
                        if kv is not null_v:
                            op.state = _add_pending_ref(op.state, k_idx, kv)
                            if isinstance(op, BackEdge):
                                op.deopt_on_pending = True
                if b.term is not None:
                    tst = getattr(b.term, 'state', None)
                    if tst is not None:
                        setattr(b.term, 'state', _add_pending_ref(tst, k_idx, v_il))
            elif in_kv is not null_v:
                for op in b.ops:
                    if op.state is not None:
                        op.state = _add_pending_ref(op.state, k_idx, in_kv)
                        if isinstance(op, BackEdge):
                            op.deopt_on_pending = True
                if b.term is not None:
                    tst = getattr(b.term, 'state', None)
                    if tst is not None:
                        setattr(b.term, 'state', _add_pending_ref(tst, k_idx, out_kv))

    return n_slots_needed


def unbox_local_int_lists(graph: Graph, order: list[Block]) -> bool:
    """Unbox non-escaping local `BuildList`/`ListRepeat`s of compact s59 `int`s or `float`s into `RawIntList`s."""

    if graph.observed:
        return False
    if any(isinstance(b.term, (Yield, Send)) for b in order):
        return False

    lr_seeds: set[BuildList] = {
        op.args[0]
        for b in order
        for op in b.ops
        if isinstance(op, ListRepeat) and len(op.args) == 2 and isinstance(op.args[0], BuildList)
    }
    cands: list[tuple[Block, BuildList | ListRepeat]] = [
        (b, op)
        for b in order
        for op in b.ops
        if (
            (isinstance(op, ListRepeat) and len(op.args) == 2 and isinstance(op.args[0], BuildList)) or
            (isinstance(op, BuildList) and op not in lr_seeds)
        )
    ]
    if not cands:
        return False

    next_slot = max(
        (max(op.slot, op.alt_slot) for b in order for op in b.ops if isinstance(op, BuildIntList)),
        default=-1,
    ) + 1
    if next_slot >= MAX_RAW_INT_LIST_SLOTS:
        return False

    idom = dominators(order)
    df = _dominance_frontiers(order, idom)
    start_blk = graph.entry.term.start if isinstance(graph.entry.term, Dispatch) else graph.entry

    changed = False
    for b_def, cand in cands:
        if cand not in b_def.ops:
            continue
        if isinstance(cand, ListRepeat):
            seed = ta.cast(BuildList, cand.args[0])
            if len(seed.args) != 1:
                continue
            if _extract_elem_arg(seed.args[0], False) is not None:
                modes: tuple[bool, ...] = (False,)
            elif _extract_elem_arg(seed.args[0], True) is not None:
                modes = (True,)
            else:
                continue
        elif cand.args:
            if all(_extract_elem_arg(a, False) is not None for a in cand.args):
                modes = (False,)
            elif all(_extract_elem_arg(a, True) is not None for a in cand.args):
                modes = (True,)
            else:
                continue
        else:
            modes = (False, True)

        for is_float in modes:
            used_slots = _unbox_one_list(
                graph,
                order,
                idom,
                df,
                start_blk,
                b_def,
                cand,
                next_slot,
                is_float=is_float,
            )
            if used_slots > 0:
                next_slot += used_slots
                changed = True
                break
        if next_slot >= MAX_RAW_INT_LIST_SLOTS:
            break

    return changed
