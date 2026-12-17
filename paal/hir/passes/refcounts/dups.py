"""Guard-field fusion, borrowed `Dup` elimination, and borrowed tuple item promotion."""
import typing as ta

from ....utils import check
from ...ir.graphs import Block
from ...ir.graphs import Branch
from ...ir.graphs import Graph
from ...ir.graphs import Leave
from ...ir.ops import Close
from ...ir.ops import Const
from ...ir.ops import Dup
from ...ir.ops import GuardFieldIs
from ...ir.ops import GuardIs
from ...ir.ops import IsNone
from ...ir.ops import Item
from ...ir.ops import LoadField
from ...ir.ops import LoadTupleItem
from ...ir.ops import Op
from ...ir.ops import Release
from ...ir.ops import TupleItem
from ...ir.ops import VirtualRecord
from ...ir.reps import Rep
from ...ir.states import CalleeFrame
from ...ir.states import FrameState
from ...ir.values import Value
from ...lifting.tracking import fixed_type
from ..guards import is_non_clobbering
from .common import PURE_NO_LEAVE
from .common import classify_src
from .common import collect_use_blocks
from .common import is_immortal
from .common import is_kill_op
from .common import op_borrows_arg
from .common import op_kills_src
from .common import rewrite_op_dup
from .common import state_has_ctor_inst
from .common import state_has_live_stack_use


##


def fuse_guard_field_is(graph: Graph, order: list[Block]) -> bool:
    """
    Fuse `lf = LoadField(obj, off, voff)` + `GuardIs(lf, target)` + `Close(lf)`/`Release(lf)` into a single
    zero-refcount `GuardFieldIs(obj, off, voff, target)`.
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

    changed = False
    for b in order:
        i = 0
        while i < len(b.ops):
            lf = b.ops[i]
            if not (
                    isinstance(lf, LoadField) and
                    not lf.has_default and
                    lf.landing is None and
                    not lf.cold_attr and
                    lf.state is not None
            ):
                i += 1
                continue

            if lf in phi_or_term_uses or use_blocks.get(lf) != {b}:
                i += 1
                continue

            # Scan across pure non-leaving, non-`lf`-using ops to find `GuardIs(lf, target)`.
            j = i + 1
            while (
                    j < len(b.ops) and
                    isinstance(b.ops[j], PURE_NO_LEAVE) and
                    not any(v is lf for v in b.ops[j].operands())
            ):
                j += 1

            if j >= len(b.ops) or not (isinstance(b.ops[j], GuardIs) and b.ops[j].args[0] is lf):
                i += 1
                continue

            gi = ta.cast(GuardIs, b.ops[j])
            target = gi.obj
            imm = is_immortal(target)

            # Verify all uses of `lf` after `gi` are only FrameState / Release.args[1:] up to a single kill op.
            kill_idx = -1
            safe = True
            need_const = False
            for m in range(j + 1, len(b.ops)):
                mop = b.ops[m]
                if not any(v is lf for v in mop.operands()):
                    continue

                if kill_idx >= 0:
                    safe = False
                    break
                if is_kill_op(mop, lf):
                    kill_idx = m
                    continue
                if state_has_ctor_inst(mop, lf):
                    safe = False
                    break
                if isinstance(mop, Release):
                    if mop.args[0] is lf:
                        safe = False
                        break
                elif any(a is lf for a in mop.args):
                    safe = False
                    break

                if mop.state is not None and (
                        any(e.value is lf for e in mop.state.stack) or
                        (mop.state.callee is not None and any(v is lf for v in mop.state.callee.values()))
                ):
                    need_const = True

            if not safe or (kill_idx < 0 and not imm):
                i += 1
                continue

            gfi = ta.cast(Op, graph.add(graph.arena.alloc(
                GuardFieldIs,
                args=[lf.args[0]],
                offset=lf.offset,
                valid_offset=lf.valid_offset,
                obj=target,
                state=lf.state,
            )))
            graph.pins.append(target)
            const_val: Value = lf
            if need_const:
                const_val = graph.add(graph.arena.alloc(Const, obj=target, type=fixed_type(target)))
            end_scan = kill_idx if kill_idx >= 0 else len(b.ops)
            for m in range(j + 1, end_scan):
                mop = b.ops[m]
                if isinstance(mop, Release) and any(a is lf for a in mop.args[1:]):
                    mop.args = [mop.args[0], *(a for a in mop.args[1:] if a is not lf)]
                if mop.state is not None:
                    mop.state = mop.state.replace_borrowed_dup(lf, const_val, graph.arena)

            if kill_idx >= 0:
                del b.ops[kill_idx]
            del b.ops[j]
            b.ops[i] = gfi
            if need_const:
                b.ops.insert(i + 1, ta.cast(Op, const_val))
                i += 2
            else:
                i += 1

            use_blocks.pop(lf, None)
            changed = True

    return changed


def eliminate_borrowed_dups(order: list[Block]) -> bool:
    """
    Eliminate `d = Dup(src)` + matching `Close(d)`/`Release(d)` pairs when `d` only has read-only borrowing uses
    and `src` remains strictly alive across `d`'s lifetime.
    """

    use_blocks = collect_use_blocks(order)
    changed = False
    for b in order:
        if not b.ops:
            continue
        i = 0
        while i < len(b.ops):
            op = b.ops[i]
            if not isinstance(op, Dup):
                i += 1
                continue

            d = op
            src = d.args[0]
            if src is d or src.rep is not Rep.REF:
                i += 1
                continue

            ub = use_blocks.get(d)
            if not ub:
                i += 1
                continue

            if _try_elim_transfer_dup(b, i, d, src, use_blocks):
                changed = True
                continue

            if ub == {b}:
                if _try_elim_intra_block(b, i, d, src, use_blocks):
                    changed = True
                    continue

            elif len(ub) <= 3 and b in ub and isinstance(b.term, Branch):
                if _try_elim_branch_dup(b, i, d, src, ub, use_blocks):
                    changed = True
                    continue

            i += 1

    return changed


def _try_elim_transfer_dup(
        b: Block,
        i_def: int,
        d: Dup,
        src: Value,
        use_blocks: dict[Value, set[Block]],
) -> bool:
    """
    Eliminate a trivial SSA ownership transfer `d = Dup(src); ...non-leaving...; Close(src)/Release(quiet, src)`
    where `src` is a fresh SSA-owned value in `b` with no remaining uses after the kill: deleting both `Dup` and
    the kill of `src` and replacing `d -> src` transfers `src`'s single owned reference directly to `d`'s uses.
    """

    if d.type is not None and d.type is not src.type:
        return False
    if use_blocks.get(src) != {b}:
        return False
    if any(v is src for phi in b.phis for v in phi.incoming):
        return False
    if b.term is not None and any(v is src for v in b.term.operands()):
        return False
    if classify_src(b, i_def, src) != 'ssa':
        return False

    i_src_kill = -1
    mid_drop_ops: list[Op] = []
    for k in range(i_def + 1, len(b.ops)):
        mid = b.ops[k]
        if (
                (isinstance(mid, Close) and len(mid.args) == 1 and mid.args[0] is src) or
                (
                    isinstance(mid, Release) and
                    mid.quiet and
                    not mid.observed and
                    len(mid.args) == 1 and
                    is_kill_op(mid, src)
                )
        ):
            i_src_kill = k
            break

        if is_kill_op(mid, d):
            return False

        if not mid.LEAVES and mid.state is None:
            if any(v is src for v in mid.operands()):
                return False
            continue

        if not is_non_clobbering(mid) or mid.state is None:
            return False
        if any(a is src or a is d for a in mid.args):
            return False

        st = mid.state
        if sum(1 for v in st.drops if v is d) != 1:
            return False

        if (
                any(e.value is d for e in st.stack) or
                any(pv is d for _, pv in st.pending) or
                any(lv is d for _, lv in st.live) or
                (st.callee is not None and any(cv is d for cv in st.callee.values()))
        ):
            return False

        # Ensure `mid` does not leave with an already-constructed virtual wrapper holding `d` while `src` is live.
        if any(isinstance(e.value, VirtualRecord) and any(a is d for a in e.value.args) for e in st.stack):
            return False

        mid_drop_ops.append(mid)

    if i_src_kill < 0:
        return False

    for k in range(i_src_kill + 1, len(b.ops)):
        if any(v is src for v in b.ops[k].operands()):
            return False

    for mid in mid_drop_ops:
        st = check.not_none(mid.state)
        mid.state = FrameState(
            st.instr,
            st.stack,
            st.pending,
            st.live,
            tuple(v for v in st.drops if v is not d),
            st.callee,
        )

    del b.ops[i_src_kill]
    del b.ops[i_def]

    repl: dict[Value, Value] = {d: src}
    d_blocks = use_blocks.pop(d, set())
    for ub_blk in d_blocks:
        for phi in ub_blk.phis:
            phi.replace_operands(repl)
        for uop in ub_blk.ops:
            uop.replace_operands(repl)
        if ub_blk.term is not None:
            ub_blk.term.replace_operands(repl)

    use_blocks.setdefault(src, set()).update(d_blocks)
    return True


def _try_elim_intra_block(
        b: Block,
        i_def: int,
        d: Dup,
        src: Value,
        use_blocks: dict[Value, set[Block]],
) -> bool:
    if any(v is d for phi in b.phis for v in phi.incoming):
        return False
    if b.term is not None and any(v is d for v in b.term.operands()):
        return False

    i_kill = -1
    for j in range(i_def + 1, len(b.ops)):
        if any(v is d for v in b.ops[j].operands()):
            i_kill = j

    if i_kill < 0 or not is_kill_op(b.ops[i_kill], d):
        return False

    src_kind = classify_src(b, i_def, src)
    for j in range(i_def + 1, i_kill):
        mid = b.ops[j]
        if op_kills_src(mid, src, src_kind):
            # Allow `Close(src)` after the last non-kill use of `d` when only pure `Close` ops precede `Close(d)`.
            if (
                    isinstance(mid, Close) and
                    len(mid.args) == 1 and
                    mid.args[0] is src and
                    isinstance(b.ops[i_kill], Close) and
                    all(
                        isinstance(b.ops[k], Close) and not any(a is d for a in b.ops[k].args)
                        for k in range(j + 1, i_kill)
                    )
            ):
                break
            return False

        if not is_non_clobbering(mid):
            if src_kind != 'ssa':
                return False
            if isinstance(mid, Release):
                if mid.args[0] is d or state_has_live_stack_use(mid, d):
                    return False
            elif any(a is d for a in mid.args) or state_has_live_stack_use(mid, d):
                return False
            if state_has_ctor_inst(mid, d):
                return False
            continue

        if any(a is d for a in mid.args) and not op_borrows_arg(mid, d):
            return False
        if state_has_ctor_inst(mid, d):
            return False

    for j in range(i_def + 1, i_kill):
        mid = b.ops[j]
        if isinstance(mid, Release) and any(a is d for a in mid.args[1:]):
            mid.args = [mid.args[0], *(a for a in mid.args[1:] if a is not d)]
            if mid.state is not None:
                mid.state = mid.state.replace_borrowed_dup(d, src)
        else:
            rewrite_op_dup(mid, d, src)

    del b.ops[i_kill]
    del b.ops[i_def]
    use_blocks.pop(d, None)
    use_blocks.setdefault(src, set()).add(b)
    return True


def _try_elim_branch_dup(
        b: Block,
        i_def: int,
        d: Dup,
        src: Value,
        ub: set[Block],
        use_blocks: dict[Value, set[Block]],
) -> bool:
    """
    Handle the `POP_JUMP_IF_NONE` / 2-arm diamond pattern: `d = Dup(src)` in `b` ending in `Branch(cond, t, f)`
    where `t` and `f` have `preds == [b]`, `d` is never used outside `{b, t, f}`, and each arm either closes `d`
    within a non-clobbering prefix or proves `d is None` (immortal) via `cond = IsNone(d)`.
    """

    term = b.term
    if not isinstance(term, Branch):
        return False
    t_blk, f_blk = term.then, term.orelse
    if t_blk is b or f_blk is b or t_blk is f_blk:
        return False
    if not (ub <= {b, t_blk, f_blk}):
        return False
    if any(v is d for phi in b.phis for v in phi.incoming):
        return False
    if term.cond is d:
        return False

    src_kind = classify_src(b, i_def, src)
    for j in range(i_def + 1, len(b.ops)):
        mid = b.ops[j]
        if not is_non_clobbering(mid):
            return False
        if op_kills_src(mid, src, src_kind):
            return False
        if any(a is d for a in mid.args) and not op_borrows_arg(mid, d):
            return False
        if state_has_ctor_inst(mid, d):
            return False

    is_none_on_then = isinstance(term.cond, IsNone) and (term.cond.args[0] is d or term.cond.args[0] is src)

    def check_mid(mid: Op) -> bool:
        if op_kills_src(mid, src, src_kind):
            return False
        if not is_non_clobbering(mid):
            if src_kind != 'ssa':
                return False
            if isinstance(mid, Release):
                if mid.args[0] is d or state_has_live_stack_use(mid, d):
                    return False
            elif any(a is d for a in mid.args) or state_has_live_stack_use(mid, d):
                return False
            return not state_has_ctor_inst(mid, d)
        if any(a is d for a in mid.args) and not op_borrows_arg(mid, d):
            return False
        return not state_has_ctor_inst(mid, d)

    def check_arm(arm: Block, allow_none_skip: bool) -> tuple[int, int] | None:
        if arm.preds != [b]:
            return None
        if any(v is d for phi in arm.phis for v in phi.incoming):
            return None

        if isinstance(arm.term, Leave):
            for mid in arm.ops:
                if not check_mid(mid):
                    return None
            if any(v is d for v in arm.term.state.values()) and arm.term.state.callee is not None:
                cf: CalleeFrame | None = arm.term.state.callee
                while cf is not None:
                    if cf.ctor_inst is d:
                        return None
                    cf = cf.parent
            return (-1, -1)

        if arm.term is not None and any(v is d for v in arm.term.operands()):
            return None
        last_use = -1
        for j, aop in enumerate(arm.ops):
            if any(v is d for v in aop.operands()):
                last_use = j

        if last_use < 0:
            return (-1, -1) if allow_none_skip else None
        if not is_kill_op(arm.ops[last_use], d):
            return None
        early_src_close = -1
        for j in range(last_use):
            mid = arm.ops[j]
            if src_kind == 'ssa' and early_src_close < 0 and isinstance(mid, Close) and mid.args[0] is src:
                can_sink = True
                for k in range(j + 1, last_use):
                    between = arm.ops[k]
                    if op_kills_src(between, src, src_kind):
                        can_sink = False
                        break
                    if isinstance(between, Release):
                        if between.observed or between.args[0] is d or not any(a is d for a in between.args[1:]):
                            can_sink = False
                            break
                        if state_has_live_stack_use(between, d) or state_has_ctor_inst(between, d):
                            can_sink = False
                            break
                    elif (
                            between.state is not None or
                            not is_non_clobbering(between) or
                            any(a is d for a in between.args)
                    ):
                        can_sink = False
                        break
                if can_sink:
                    early_src_close = j
                    continue

            if early_src_close >= 0:
                continue
            if not check_mid(mid):
                return None

        return (last_use, early_src_close)

    def rewrite_arm(arm: Block, kill_idx: int, early_src_close: int) -> None:
        end = kill_idx if kill_idx >= 0 else len(arm.ops)
        for j in range(end):
            if j == early_src_close:
                continue
            mid = arm.ops[j]
            if isinstance(mid, Release) and any(a is d for a in mid.args[1:]):
                if early_src_close >= 0 and j > early_src_close:
                    mid.args = [mid.args[0], *(src if a is d else a for a in mid.args[1:])]
                else:
                    mid.args = [mid.args[0], *(a for a in mid.args[1:] if a is not d)]
                if mid.state is not None:
                    mid.state = mid.state.replace_borrowed_dup(d, src)
            else:
                rewrite_op_dup(mid, d, src)

        if early_src_close >= 0:
            arm.ops[kill_idx] = arm.ops[early_src_close]
            del arm.ops[early_src_close]
        elif kill_idx >= 0:
            del arm.ops[kill_idx]
        elif isinstance(arm.term, Leave):
            arm.term.state = arm.term.state.replace_borrowed_dup(d, src)

        use_blocks.setdefault(src, set()).add(arm)

    t_res = check_arm(t_blk, allow_none_skip=is_none_on_then)
    if t_res is None:
        return False
    f_res = check_arm(f_blk, allow_none_skip=False)
    if f_res is None:
        return False

    for j in range(i_def + 1, len(b.ops)):
        rewrite_op_dup(b.ops[j], d, src)
    rewrite_arm(t_blk, t_res[0], t_res[1])
    rewrite_arm(f_blk, f_res[0], f_res[1])
    del b.ops[i_def]
    use_blocks.pop(d, None)
    use_blocks.setdefault(src, set()).add(b)
    return True


def borrow_tuple_items(order: list[Block]) -> bool:
    """
    Mark intra-block `Item(tuple)`, `TupleItem`, and `LoadTupleItem` as `borrowed=True` and delete their matching
    `Close`/`Release` when all uses before the kill are strictly borrowing and the immutable parent tuple stays
    alive across the entire lifetime (zero INCREF/DECREF on the hot path; cold leaves materialize via `sr_dup`).
    """

    use_blocks = collect_use_blocks(order)
    changed = False
    for b in order:
        if not b.ops:
            continue
        i = 0
        while i < len(b.ops):
            op = b.ops[i]
            if not (
                    (isinstance(op, (TupleItem, LoadTupleItem)) and not op.borrowed) or
                    (isinstance(op, Item) and op.kind is tuple and not op.borrowed)
            ):
                i += 1
                continue

            tup = op.args[0]
            if tup is op or tup.rep is not Rep.REF or use_blocks.get(op) != {b}:
                i += 1
                continue
            if any(v is op for phi in b.phis for v in phi.incoming) or (
                    b.term is not None and any(v is op for v in b.term.operands())
            ):
                i += 1
                continue

            i_kill = -1
            for j in range(i + 1, len(b.ops)):
                if any(v is op for v in b.ops[j].operands()):
                    i_kill = j

            if i_kill < 0:
                i += 1
                continue
            kill_op = b.ops[i_kill]
            if not is_kill_op(kill_op, op) or (isinstance(kill_op, Release) and len(kill_op.args) > 1):
                i += 1
                continue

            tup_kind = classify_src(b, i, tup)
            ok = True
            for j in range(i + 1, i_kill):
                mid = b.ops[j]
                if op_kills_src(mid, tup, tup_kind):
                    ok = False
                    break

                if not is_non_clobbering(mid):
                    if tup_kind != 'ssa':
                        ok = False
                        break
                    if isinstance(mid, Release):
                        if mid.args[0] is op or state_has_live_stack_use(mid, op):
                            ok = False
                            break
                    elif any(a is op for a in mid.args) or state_has_live_stack_use(mid, op):
                        ok = False
                        break
                    if state_has_ctor_inst(mid, op):
                        ok = False
                        break
                    if mid.state is not None and (
                            any(v is op for _, v in mid.state.pending) or
                            any(v is op for _, v in mid.state.live)
                    ):
                        ok = False
                        break
                    continue

                if any(a is op for a in mid.args) and not op_borrows_arg(mid, op):
                    ok = False
                    break
                if state_has_ctor_inst(mid, op):
                    ok = False
                    break
                if mid.state is not None and (
                        any(v is op for _, v in mid.state.pending) or
                        any(v is op for _, v in mid.state.live)
                ):
                    ok = False
                    break

            if not ok:
                i += 1
                continue

            op.borrowed = True
            for j in range(i + 1, i_kill):
                mid = b.ops[j]
                if isinstance(mid, Release) and any(a is op for a in mid.args[1:]):
                    mid.args = [mid.args[0], *(a for a in mid.args[1:] if a is not op)]
                if mid.state is not None:
                    mid.state = mid.state.replace_borrowed_dup(op, op)

            del b.ops[i_kill]
            changed = True
            i += 1

    return changed
