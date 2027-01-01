"""Compiled keyed `FoldOp` application rules for PEA transactional commit."""
import typing as ta

from .....utils import check
from ....ir.graphs import Block
from ....ir.graphs import Branch
from ....ir.graphs import Jump
from ....ir.graphs import Leave
from ....ir.ops import BoxBool
from ....ir.ops import BoxFloat
from ....ir.ops import BoxInt
from ....ir.ops import Close
from ....ir.ops import Const
from ....ir.ops import ConstBool
from ....ir.ops import ConstInt
from ....ir.ops import DictLookupTuple2
from ....ir.ops import Dup
from ....ir.ops import GuardClassVersion
from ....ir.ops import IntCompare
from ....ir.ops import IsSame
from ....ir.ops import Op
from ....ir.ops import PolyEq
from ....ir.ops import Release
from ....ir.ops import StoreLocal
from ....ir.ops import Tuple2Eq
from ....ir.ops import TupleCompare
from ....ir.reps import Rep
from ....ir.values import Phi
from ....ir.values import Value
from ....lifting.tracking import type_in
from ....matching import RuleBuilder
from ....matching import RuleSet
from ....matching import define_matcher
from ..common import MEMBER_INT_BOUNDS
from .effects import FoldOp
from .effects import SnapshotReq
from .model import FieldKey
from .model import VId


if ta.TYPE_CHECKING:
    from .commit import _Committer


##


_VrCache: ta.TypeAlias = dict[tuple[VId, tuple[tuple[FieldKey, ta.Any], ...]], Op]
_SAFE_TUPLE2_KEY_TYPES: frozenset[type] = frozenset((str, int, bytes, bool, type(None)))


class FoldApplyCtx:
    __slots__ = ('cm', 'cur_blk', 'out_ops', 'op', 'snap', 'deleted_ops', 'blk_vr_cache')

    def __init__(
            self,
            cm: _Committer,
            cur_blk: Block,
            out_ops: list[Op],
            op: Op,
            snap: SnapshotReq | None,
            deleted_ops: set[Op],
            blk_vr_cache: _VrCache,
    ) -> None:
        self.cm = cm
        self.cur_blk = cur_blk
        self.out_ops = out_ops
        self.op = op
        self.snap = snap
        self.deleted_ops = deleted_ops
        self.blk_vr_cache = blk_vr_cache


##


def _fo_delete(ctx: FoldApplyCtx, fo: FoldOp) -> tuple[Block, list[Op]]:
    ctx.deleted_ops.add(ctx.op)
    return ctx.cur_blk, ctx.out_ops


def _fo_store_none(ctx: FoldApplyCtx, fo: FoldOp) -> tuple[Block, list[Op]]:
    g = ctx.cm._g  # noqa: SLF001
    lidx = check.isinstance(fo.extra, int)
    # Always emit a fresh `Const(None)` right here so we never reuse a `Const` from a non-dominating branch!
    c_none = ta.cast(Op, g.add(Const(obj=None, type=type(None))))
    ctx.out_ops.append(c_none)
    ctx.out_ops.append(ta.cast(Op, g.add(StoreLocal(index=lidx, args=[c_none]))))
    ctx.deleted_ops.add(ctx.op)
    return ctx.cur_blk, ctx.out_ops


def _fo_replace_val(ctx: FoldApplyCtx, fo: FoldOp) -> tuple[Block, list[Op]]:
    cm = ctx.cm
    fo_val = check.not_none(fo.val)
    rv = cm._emit_const_for_sentinel(ctx.out_ops, cm._resolve(fo_val))  # noqa: SLF001
    cm._repl[ctx.op] = rv  # noqa: SLF001
    ctx.deleted_ops.add(ctx.op)
    return ctx.cur_blk, ctx.out_ops


def _fo_const_bool(ctx: FoldApplyCtx, fo: FoldOp) -> tuple[Block, list[Op]]:
    cm = ctx.cm
    g = cm._g  # noqa: SLF001
    cb = ta.cast(Op, g.add(ConstBool(value=bool(fo.const_val))))
    ctx.out_ops.append(cb)
    cm._repl[ctx.op] = cb  # noqa: SLF001
    ctx.deleted_ops.add(ctx.op)
    return ctx.cur_blk, ctx.out_ops


def _fo_const_int(ctx: FoldApplyCtx, fo: FoldOp) -> tuple[Block, list[Op]]:
    cm = ctx.cm
    g = cm._g  # noqa: SLF001
    ci = ta.cast(Op, g.add(ConstInt(value=int(fo.const_val))))
    ctx.out_ops.append(ci)
    cm._repl[ctx.op] = ci  # noqa: SLF001
    ctx.deleted_ops.add(ctx.op)
    return ctx.cur_blk, ctx.out_ops


def _fo_const_ref(ctx: FoldApplyCtx, fo: FoldOp) -> tuple[Block, list[Op]]:
    cm = ctx.cm
    g = cm._g  # noqa: SLF001
    cr = ta.cast(Op, g.add(Const(obj=fo.const_val, type=type(fo.const_val))))
    ctx.out_ops.append(cr)
    cm._repl[ctx.op] = cr  # noqa: SLF001
    ctx.deleted_ops.add(ctx.op)
    return ctx.cur_blk, ctx.out_ops


def _fo_load_ref(ctx: FoldApplyCtx, fo: FoldOp) -> tuple[Block, list[Op]]:
    cm = ctx.cm
    g = cm._g  # noqa: SLF001
    fo_val = check.not_none(fo.val)
    rv = cm._emit_const_for_sentinel(ctx.out_ops, cm._resolve(fo_val))  # noqa: SLF001
    if isinstance(rv, Const):
        cm._repl[ctx.op] = rv  # noqa: SLF001
    else:
        dup = ta.cast(Op, g.add(Dup(args=[rv], type=rv.type or ctx.op.type)))
        ctx.out_ops.append(dup)
        cm._repl[ctx.op] = dup  # noqa: SLF001
    ctx.deleted_ops.add(ctx.op)
    return ctx.cur_blk, ctx.out_ops


def _fo_load_scalar_box(ctx: FoldApplyCtx, fo: FoldOp) -> tuple[Block, list[Op]]:
    cm = ctx.cm
    g = cm._g  # noqa: SLF001
    fo_val = check.not_none(fo.val)
    rv = cm._emit_const_for_sentinel(ctx.out_ops, cm._resolve(fo_val))  # noqa: SLF001
    # Emit a Box* op now; `_cleanup_scalar_box_loads` deletes it if only unbox/Close/cold-state uses remain!
    if rv.rep is Rep.INT:
        bx = ta.cast(Op, g.add(BoxInt(args=[rv], type=int)))
    elif rv.rep is Rep.FLOAT:
        bx = ta.cast(Op, g.add(BoxFloat(args=[rv], type=float)))
    else:
        bx = ta.cast(Op, g.add(BoxBool(args=[rv], type=bool)))
    ctx.out_ops.append(bx)
    cm._repl[ctx.op] = bx  # noqa: SLF001
    ctx.deleted_ops.add(ctx.op)
    return ctx.cur_blk, ctx.out_ops


def _fo_nested_alias(ctx: FoldApplyCtx, fo: FoldOp) -> tuple[Block, list[Op]]:
    cm = ctx.cm
    g = cm._g  # noqa: SLF001
    inner_vid, is_borrowed_read = fo.extra
    if inner_vid in cm._plan.active_vids:  # noqa: SLF001
        ctx.deleted_ops.add(ctx.op)
        return ctx.cur_blk, ctx.out_ops
    # Inner nested object aborted while outer stayed active: emit direct read of inner SSA value!
    fo_val = check.not_none(fo.val)
    rv = cm._emit_const_for_sentinel(ctx.out_ops, cm._resolve(fo_val))  # noqa: SLF001
    if is_borrowed_read or isinstance(rv, Const):
        cm._repl[ctx.op] = rv  # noqa: SLF001
    else:
        dup = ta.cast(Op, g.add(Dup(args=[rv], type=rv.type or ctx.op.type)))
        ctx.out_ops.append(dup)
        cm._repl[ctx.op] = dup  # noqa: SLF001
    ctx.deleted_ops.add(ctx.op)
    return ctx.cur_blk, ctx.out_ops


def _fo_release_dtors(ctx: FoldApplyCtx, fo: FoldOp) -> tuple[Block, list[Op]]:
    cm = ctx.cm
    g = cm._g  # noqa: SLF001
    op = ctx.op
    caps = [cm._resolve(c) for c in fo.extra]  # noqa: SLF001
    if isinstance(op, Release):
        st = op.state
        if ctx.snap is not None and st is not None:
            st = cm._build_patched_state(ctx.out_ops, st, ctx.snap, ctx.blk_vr_cache)  # noqa: SLF001
        rest = [a for a in op.args[1:] if a not in fo.strip_args]
        for m in range(len(caps)):
            rel_m = ta.cast(Op, g.add(Release(
                args=[*caps[m:], *rest],
                at=op.at,
                state=st,
                quiet=False,
                observed=op.observed,
            )))
            ctx.out_ops.append(rel_m)
            cm._consumed_at_op.setdefault(rel_m, set()).add(caps[m])  # noqa: SLF001
    else:
        for c in caps:
            cl_c = ta.cast(Op, g.add(Close(args=[c])))
            ctx.out_ops.append(cl_c)
            cm._consumed_at_op.setdefault(cl_c, set()).add(c)  # noqa: SLF001
    ctx.deleted_ops.add(op)
    return ctx.cur_blk, ctx.out_ops


def _fo_strip_release(ctx: FoldApplyCtx, fo: FoldOp) -> tuple[Block, list[Op]]:
    cm = ctx.cm
    op = ctx.op
    check.isinstance(op, Release)
    # In HIR, `Release.args[0]` is the ONLY ref decref'd on the hot path; `op.args[1:]` are ONLY dropped on
    # cold deopt if `args[0]`'s destructor triggers a leave! Therefore if `args[0]` is stripped, the entire
    # `Release` MUST be deleted (NEVER promote `args[1]` into `args[0]`, which would double-free `args[1]`!).
    if not op.args or op.args[0] in fo.strip_args:
        ctx.deleted_ops.add(op)
        return ctx.cur_blk, ctx.out_ops
    if ctx.snap is not None:
        cm._apply_snapshot(ctx.cur_blk, ctx.out_ops, op, ctx.snap, ctx.blk_vr_cache)  # noqa: SLF001
    op.args = [op.args[0], *(a for a in op.args[1:] if a not in fo.strip_args)]
    ctx.out_ops.append(op)
    return ctx.cur_blk, ctx.out_ops


def _fo_guard_cls_ver(ctx: FoldApplyCtx, fo: FoldOp) -> tuple[Block, list[Op]]:
    cm = ctx.cm
    g = cm._g  # noqa: SLF001
    op = ctx.op
    fo_vid = check.not_none(fo.vid)
    desc = cm._plan.descs[fo_vid]  # noqa: SLF001
    c_cls = ta.cast(Op, g.add(Const(obj=desc.cls, type=type)))
    ctx.out_ops.append(c_cls)
    st = op.state
    if ctx.snap is not None and st is not None:
        st = cm._build_patched_state(ctx.out_ops, st, ctx.snap, ctx.blk_vr_cache)  # noqa: SLF001
    gcv = ta.cast(Op, g.add(GuardClassVersion(
        args=[c_cls],
        version=op.version,  # type: ignore[attr-defined]
        state=st,
    )))
    ctx.out_ops.append(gcv)
    ctx.deleted_ops.add(op)
    return ctx.cur_blk, ctx.out_ops


def _fo_guard_not_none(ctx: FoldApplyCtx, fo: FoldOp) -> tuple[Block, list[Op]]:
    cm = ctx.cm
    g = cm._g  # noqa: SLF001
    op = ctx.op
    cur_blk = ctx.cur_blk
    is_none_v = cm._emit_const_for_sentinel(ctx.out_ops, cm._resolve(check.not_none(fo.val)))  # noqa: SLF001
    none_v = ta.cast(Op, g.add(Const(obj=None, type=type(None))))
    ctx.out_ops.append(none_v)
    st = op.state
    if ctx.snap is not None and st is not None:
        st = cm._build_patched_state(ctx.out_ops, st, ctx.snap, ctx.blk_vr_cache)  # noqa: SLF001
    st = check.not_none(st).replaced({op.args[0]: none_v})
    cur_blk.ops = ctx.out_ops
    b_leave = g.new_block(note='pea_none_leave')
    b_leave.term = Leave(state=st)
    b_cont = g.new_block(note='pea_not_none_ok')
    cur_blk.term = Branch(cond=is_none_v, then=b_leave, orelse=b_cont)
    b_leave.preds.append(cur_blk)
    b_cont.preds.append(cur_blk)
    cm._idom[b_leave] = cur_blk  # noqa: SLF001
    cm._idom[b_cont] = cur_blk  # noqa: SLF001
    ctx.deleted_ops.add(op)
    return b_cont, []


def _fo_checked_member(ctx: FoldApplyCtx, fo: FoldOp) -> tuple[Block, list[Op]]:
    cm = ctx.cm
    g = cm._g  # noqa: SLF001
    op = ctx.op
    cur_blk = ctx.cur_blk
    fo_val = check.not_none(fo.val)
    fo_kind = check.isinstance(fo.extra, str)
    mv = cm._resolve(fo_val)  # noqa: SLF001
    lo_b, hi_b = MEMBER_INT_BOUNDS[fo_kind]
    st = op.state
    if ctx.snap is not None and st is not None:
        st = cm._build_patched_state(ctx.out_ops, st, ctx.snap, ctx.blk_vr_cache)  # noqa: SLF001
    st = check.not_none(st)
    c_lo = ta.cast(Op, g.add(ConstInt(value=lo_b)))
    c_hi = ta.cast(Op, g.add(ConstInt(value=hi_b)))
    ctx.out_ops.append(c_lo)
    ctx.out_ops.append(c_hi)
    cmp_lo = ta.cast(Op, g.add(IntCompare(cond='ge', args=[mv, c_lo])))
    ctx.out_ops.append(cmp_lo)
    cur_blk.ops = ctx.out_ops
    b_mid = g.new_block(note='pea_range_hi')
    b_leave = g.new_block(note='pea_range_leave')
    b_leave.term = Leave(state=st)
    cur_blk.term = Branch(cond=cmp_lo, then=b_mid, orelse=b_leave)
    b_mid.preds.append(cur_blk)
    b_leave.preds.append(cur_blk)
    cm._idom[b_mid] = cur_blk  # noqa: SLF001
    cm._idom[b_leave] = cur_blk  # noqa: SLF001

    cmp_hi = ta.cast(Op, g.add(IntCompare(cond='le', args=[mv, c_hi])))
    b_mid.ops.append(cmp_hi)
    b_cont = g.new_block(note='pea_range_ok')
    b_leave2 = g.new_block(note='pea_range_leave2')
    b_leave2.term = Leave(state=st)
    b_mid.term = Branch(cond=cmp_hi, then=b_cont, orelse=b_leave2)
    b_cont.preds.append(b_mid)
    b_leave2.preds.append(b_mid)
    cm._idom[b_cont] = b_mid  # noqa: SLF001
    cm._idom[b_leave2] = b_mid  # noqa: SLF001
    ctx.deleted_ops.add(op)
    return b_cont, []


def _fo_tuple2_eq(ctx: FoldApplyCtx, fo: FoldOp) -> tuple[Block, list[Op]]:
    cm = ctx.cm
    g = cm._g  # noqa: SLF001
    op = ctx.op
    a0, a1, other = fo.extra
    st = op.state
    if ctx.snap is not None and st is not None:
        st = cm._build_patched_state(ctx.out_ops, st, ctx.snap, ctx.blk_vr_cache)  # noqa: SLF001
    t2 = ta.cast(Op, g.add(Tuple2Eq(
        args=[cm._resolve(a0), cm._resolve(a1), cm._resolve(other)],  # noqa: SLF001
        negate=op.negate,  # type: ignore[attr-defined]
        state=st,
    )))
    ctx.out_ops.append(t2)
    cm._repl[op] = t2  # noqa: SLF001
    ctx.deleted_ops.add(op)
    return ctx.cur_blk, ctx.out_ops


def _fo_tuple2_cmp(ctx: FoldApplyCtx, fo: FoldOp) -> tuple[Block, list[Op]]:
    cm = ctx.cm
    g = cm._g  # noqa: SLF001
    op = ctx.op
    ln, rn, raw_args = fo.extra
    st = op.state
    if ctx.snap is not None and st is not None:
        st = cm._build_patched_state(ctx.out_ops, st, ctx.snap, ctx.blk_vr_cache)  # noqa: SLF001
    tc = ta.cast(Op, g.add(TupleCompare(
        op=op.op,  # type: ignore[attr-defined]
        left_n=ln,
        right_n=rn,
        args=[cm._resolve(a) for a in raw_args],  # noqa: SLF001
        state=st,
    )))
    ctx.out_ops.append(tc)
    cm._repl[op] = tc  # noqa: SLF001
    ctx.deleted_ops.add(op)
    return ctx.cur_blk, ctx.out_ops


def _fo_tuple2_dict(ctx: FoldApplyCtx, fo: FoldOp) -> tuple[Block, list[Op]]:
    cm = ctx.cm
    g = cm._g  # noqa: SLF001
    op = ctx.op
    mode, dct, k0, k1, default_v, frozen, negate = fo.extra
    st = op.state
    if ctx.snap is not None and st is not None:
        st = cm._build_patched_state(ctx.out_ops, st, ctx.snap, ctx.blk_vr_cache)  # noqa: SLF001
    rk0, rk1 = cm._resolve(k0), cm._resolve(k1)  # noqa: SLF001
    dl_args = [cm._resolve(dct), rk0, rk1]  # noqa: SLF001
    if default_v is not None:
        dl_args.append(cm._resolve(default_v))  # noqa: SLF001
    dl = ta.cast(Op, g.add(DictLookupTuple2(
        mode=mode,
        frozen=frozen,
        negate=negate,
        k0_cls=rk0.type if type_in(rk0.type, _SAFE_TUPLE2_KEY_TYPES) else None,
        k1_cls=rk1.type if type_in(rk1.type, _SAFE_TUPLE2_KEY_TYPES) else None,
        args=dl_args,
        state=st,
        rep=Rep.BOOL if mode == 'contains' else Rep.REF,
    )))
    ctx.out_ops.append(dl)
    cm._repl[op] = dl  # noqa: SLF001
    ctx.deleted_ops.add(op)
    return ctx.cur_blk, ctx.out_ops


def _poly_eq_handles_identity(v: Value) -> bool:
    """True when `PolyEq` already treats `a is b` as equal (so a separate `IsSame` fast branch is redundant)."""

    if type(v.type) is type and v.type in (str, int, bool, bytes, type(None)):
        return True
    if isinstance(v, Const):
        if v.obj is None:
            return True
        otp = type(v.obj)
        return type(otp) is type and otp in (str, int, bool, bytes, type)
    return False


def _emit_poly_eq(
        g: ta.Any,
        ops: list[Op],
        needle: Value,
        elem: Value,
        st: ta.Any,
        *,
        negate: bool,
) -> Op:
    if isinstance(elem, Const) and elem.obj is None:
        pe = ta.cast(Op, g.add(PolyEq(mode='none', negate=negate, args=[needle], state=st)))
    elif elem.type is str or (isinstance(elem, Const) and type(elem.obj) is str):
        pe = ta.cast(Op, g.add(PolyEq(mode='str', negate=negate, args=[needle, elem], state=st)))
    else:
        pe = ta.cast(Op, g.add(PolyEq(mode='obj', negate=negate, args=[needle, elem], state=st)))
    ops.append(pe)
    return pe


def _fo_tuple_contains(ctx: FoldApplyCtx, fo: FoldOp) -> tuple[Block, list[Op]]:
    cm = ctx.cm
    g = cm._g  # noqa: SLF001
    op = ctx.op
    raw_needle, raw_elems, negate = fo.extra
    cur_blk = ctx.cur_blk
    entry_blk = cur_blk
    cur_ops = ctx.out_ops

    st = op.state
    if ctx.snap is not None and st is not None:
        st = cm._build_patched_state(cur_ops, st, ctx.snap, ctx.blk_vr_cache)  # noqa: SLF001
    st = check.not_none(st)
    rneedle = cm._emit_const_for_sentinel(cur_ops, cm._resolve(raw_needle))  # noqa: SLF001

    n_el = len(raw_elems)
    b_hit: Block | None = None
    b_join: Block | None = None

    for k, raw_el in enumerate(raw_elems):
        is_last = k == n_el - 1
        n_before = len(cur_ops)
        ev = cm._coerce_to_rep(cur_ops, raw_el, Rep.REF)  # noqa: SLF001
        if len(cur_ops) > n_before and isinstance(ev, (BoxInt, BoxFloat)):
            cm._owned_captures.add(ev)  # noqa: SLF001

        id_handled = _poly_eq_handles_identity(ev)
        if n_el == 1 and id_handled:
            pe0 = _emit_poly_eq(g, cur_ops, rneedle, ev, st, negate=negate)
            cm._repl[op] = pe0  # noqa: SLF001
            ctx.deleted_ops.add(op)
            return cur_blk, cur_ops

        if b_hit is None:
            b_hit = g.new_block(note='pea_in_hit')
            b_join = g.new_block(note='pea_in_join')

        if not id_handled:
            same_k = ta.cast(Op, g.add(IsSame(args=[rneedle, ev])))
            cur_ops.append(same_k)
            b_pe = g.new_block(note='pea_in_pe')
            cur_blk.ops = cur_ops
            cur_blk.term = Branch(cond=same_k, then=b_hit, orelse=b_pe)
            b_hit.preds.append(cur_blk)
            b_pe.preds.append(cur_blk)
            cm._idom[b_pe] = cur_blk  # noqa: SLF001
            cur_blk = b_pe
            cur_ops = []

        pe_k = _emit_poly_eq(g, cur_ops, rneedle, ev, st, negate=(negate if is_last else False))
        if not is_last:
            b_next = g.new_block(note='pea_in_next')
            cur_blk.ops = cur_ops
            cur_blk.term = Branch(cond=pe_k, then=b_hit, orelse=b_next)
            b_hit.preds.append(cur_blk)
            b_next.preds.append(cur_blk)
            cm._idom[b_next] = cur_blk  # noqa: SLF001
            cur_blk = b_next
            cur_ops = []
        else:
            join_blk = check.not_none(b_join)
            cur_blk.ops = cur_ops
            cur_blk.term = Jump(target=join_blk)
            c_hit = ta.cast(Op, g.add(ConstBool(value=not negate)))
            b_hit.ops.append(c_hit)
            b_hit.term = Jump(target=join_blk)
            join_blk.preds.append(b_hit)
            join_blk.preds.append(cur_blk)
            phi = ta.cast(Phi, g.add(Phi(incoming=[c_hit, pe_k], rep=Rep.BOOL, type=bool)))
            join_blk.phis.append(phi)
            cm._idom[b_hit] = entry_blk  # noqa: SLF001
            cm._idom[join_blk] = entry_blk  # noqa: SLF001
            cm._repl[op] = phi  # noqa: SLF001
            ctx.deleted_ops.add(op)
            return join_blk, []

    raise ValueError('empty tuple_contains fold')


def _fo_default(ctx: FoldApplyCtx, fo: FoldOp) -> tuple[Block, list[Op]]:
    raise ValueError(f'unknown FoldOp kind: {fo.kind!r}')


def _fold_op_rules() -> RuleSet[FoldApplyCtx, tuple[Block, list[Op]]]:
    rb: RuleBuilder[FoldApplyCtx, tuple[Block, list[Op]]] = RuleBuilder(
        name='pea_apply_fold_op',
        dispatch_by='kind',
        infallible=True,
    )
    rb.dispatch_key('delete', _fo_delete)
    rb.dispatch_key('store_none', _fo_store_none)
    rb.dispatch_key('replace_val', _fo_replace_val)
    rb.dispatch_key('const_bool', _fo_const_bool)
    rb.dispatch_key('const_int', _fo_const_int)
    rb.dispatch_key('const_ref', _fo_const_ref)
    rb.dispatch_key('load_ref', _fo_load_ref)
    rb.dispatch_key('load_scalar_box', _fo_load_scalar_box)
    rb.dispatch_key('nested_alias', _fo_nested_alias)
    rb.dispatch_key('release_dtors', _fo_release_dtors)
    rb.dispatch_key('strip_release', _fo_strip_release)
    rb.dispatch_key('guard_cls_ver', _fo_guard_cls_ver)
    rb.dispatch_key('guard_not_none', _fo_guard_not_none)
    rb.dispatch_key('checked_member', _fo_checked_member)
    rb.dispatch_key('tuple2_eq', _fo_tuple2_eq)
    rb.dispatch_key('tuple2_cmp', _fo_tuple2_cmp)
    rb.dispatch_key('tuple2_dict', _fo_tuple2_dict)
    rb.dispatch_key('tuple_contains', _fo_tuple_contains)
    rb.on_default()(_fo_default)
    return rb.build()


default_fold_op_matcher = define_matcher(_fold_op_rules, module=__name__)
