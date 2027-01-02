"""Declarative compiled op-hoisting rules and per-loop hoisting context for `HoistInvariants`."""
import array
import types
import typing as ta

from ...ir.graphs import Block
from ...ir.graphs import Leave
from ...ir.ops import MEMBER_BYTE_SIZES
from ...ir.ops import ArrayBuf
from ...ir.ops import ArrayLen
from ...ir.ops import BoolOf
from ...ir.ops import Close
from ...ir.ops import Const
from ...ir.ops import ConstBool
from ...ir.ops import ConstFloat
from ...ir.ops import ConstInt
from ...ir.ops import Contains
from ...ir.ops import DictGet
from ...ir.ops import DictItem
from ...ir.ops import FloatAbs
from ...ir.ops import FloatBinary
from ...ir.ops import FloatCompare
from ...ir.ops import FloatNeg
from ...ir.ops import FloatSqrt
from ...ir.ops import FloatToInt
from ...ir.ops import FloatTrig
from ...ir.ops import GuardCell
from ...ir.ops import GuardCFunction
from ...ir.ops import GuardClassVersion
from ...ir.ops import GuardFunction
from ...ir.ops import GuardGlobal
from ...ir.ops import GuardIs
from ...ir.ops import GuardNoDict
from ...ir.ops import GuardType
from ...ir.ops import GuardUnshadowed
from ...ir.ops import GuardVersionSet
from ...ir.ops import IntBinary
from ...ir.ops import IntCompare
from ...ir.ops import IntToFloat
from ...ir.ops import IntWideChain
from ...ir.ops import Length
from ...ir.ops import LoadField
from ...ir.ops import LoadLocal
from ...ir.ops import LoadMember
from ...ir.ops import LoadStack
from ...ir.ops import LoadTupleItem
from ...ir.ops import ObjectLock
from ...ir.ops import Op
from ...ir.ops import ReadGlobal
from ...ir.ops import StoreField
from ...ir.ops import TupleFloatItem
from ...ir.ops import TupleIntItem
from ...ir.ops import TupleItem
from ...ir.ops import UnboxFloat
from ...ir.ops import UnboxInt
from ...ir.ops import UnboxNumber
from ...ir.optraits import NON_NULL_DEF_OPS
from ...ir.states import FrameState
from ...ir.values import Value
from ...lifting.tracking import IMMUTABLE_TYPES
from ...lifting.tracking import type_in
from ...matching import RuleBuilder
from ...matching import RuleSet
from ...matching import define_matcher
from .arraylocks import find_cond_array_field_uses
from .arraylocks import find_cond_len_field_uses
from .common import ARR
from .common import CELL_REF
from .common import HOIST_FLOAT_BINOPS
from .common import HOIST_INT_BINOPS
from .common import IMMUTABLE_LEN_KINDS
from .common import IMMUTABLE_OB_TYPE_CLASSES
from .common import MAX_ARRAY_LOCK_SLOTS
from .common import can_hoist_owned_load_field
from .common import dict_hoist_key
from .common import feeds_loop_exit
from .common import find_borrowed_tuple_unbox
from .common import find_fused_bool
from .common import find_fused_unbox
from .common import global_is_compact_prim
from .common import is_local_nonescaping_array
from .common import is_pure_dict_key
from .common import replace_state_unboxed
from .common import strip_dup
from .common import with_drop
from .loopstate import HoistAccumulator
from .loopstate import LoopEntryFacts
from .loopstate import LoopGeometry
from .loopstate import LoopMutations
from .loopstate import invariant_base


##


class HoistLoopCtx:
    """Per-loop hoisting rule dispatch surface composing geometry, mutation summary, entry facts, and accumulator."""

    __slots__ = (
        'geom',
        'muts',
        'facts',
        'acc',
    )

    def __init__(
            self,
            geom: LoopGeometry,
            muts: LoopMutations,
            facts: LoopEntryFacts,
            acc: HoistAccumulator,
    ) -> None:
        super().__init__()

        self.geom = geom
        self.muts = muts
        self.facts = facts
        self.acc = acc

    def begin_block(self, blk: Block, doms_all_be: bool) -> None:
        self.acc.cur_blk = blk
        self.acc.doms_all_be = doms_all_be

    def is_invariant(self, val: Value) -> bool:
        return self.geom.is_invariant(val)

    def invariant_base(self, val: Value) -> Value | None:
        return invariant_base(self.geom, self.muts, val)

    def len_mut_ok(self, kind: type | None) -> bool:
        return self.muts.len_mut_ok(kind)

    def _owner_needs_no_dict(self, base: Value, op: LoadField) -> bool:
        if op.valid_offset:
            return True
        return any(
            isinstance(o, StoreField) and not o.fresh and not o.slot and strip_dup(o.args[0]) is base
            for b in self.geom.body
            for o in b.ops
        )

    def can_lock_field_owner(self, arg: Value, op: LoadField) -> bool:
        """True when `LoadField(arg, ...)` can hoist under `strict` via an enclosing or new loop-scoped `ObjectLock`."""

        muts = self.muts
        if not muts.obj_lock_ok:
            return False
        base = strip_dup(arg)
        if base in muts.exit_feeding_owners:
            return False
        need_no_dict = self._owner_needs_no_dict(base, op)
        encl = muts.already_locked_owners.get(base)
        if encl is not None and (encl or not need_no_dict):
            return True
        if base in self.acc.obj_locks:
            return True
        return self.acc.next_lock_slot < MAX_ARRAY_LOCK_SLOTS

    def ensure_field_owner_locked(self, arg: Value, op: LoadField) -> None:
        """Emit `ObjectLock` into `pre.ops` right before hoisting `LoadField(arg, ...)` when under `strict`."""

        if self.muts.heap_hoist_ok:
            return
        base = strip_dup(arg)
        need_no_dict = self._owner_needs_no_dict(base, op)
        encl = self.muts.already_locked_owners.get(base)
        if encl is not None and (encl or not need_no_dict):
            return
        existing = self.acc.obj_locks.get(base)
        if existing is not None:
            if need_no_dict and not existing.check_no_dict:
                existing.check_no_dict = True
            return
        slot = self.acc.next_lock_slot
        self.acc.next_lock_slot = slot + 1
        lock_op = ta.cast(
            ObjectLock,
            self.geom.graph.add(ObjectLock(
                slot=slot,
                check_no_dict=need_no_dict,
                args=[arg],
                state=self.acc.entry,
            )),
        )
        self.geom.pre.ops.append(lock_op)
        self.geom.where[lock_op] = self.geom.pre
        self.acc.obj_locks[base] = lock_op
        self.acc.used_nc_hoist = True

    def hoist_single(
            self,
            op: Op,
            key: tuple[ta.Any, ...],
            *,
            needs_state: bool = True,
            nc_needed: bool = False,
    ) -> bool:
        geom = self.geom
        facts = self.facts
        acc = self.acc
        first = acc.made.get(key)
        if first is None:
            acc.made[key] = op
            if needs_state:
                op.state = acc.entry
            geom.pre.ops.append(op)
            geom.where[op] = geom.pre
            if type(op) in NON_NULL_DEF_OPS or (isinstance(op, LoadStack) and op.non_null):
                facts.non_null.add(op)
            if isinstance(op, GuardType):
                facts.guarded_types[op.args[0]] = (op.cls, op.version)
                if type_in(op.cls, IMMUTABLE_TYPES):
                    facts.imm_types[op.args[0]] = op.cls
            elif isinstance(op, GuardVersionSet):
                facts.guarded_vsets.add(op.args[0])
            elif isinstance(op, (UnboxInt, UnboxFloat, UnboxNumber)):
                facts.imm_types[op.args[0]] = int if isinstance(op, UnboxInt) else float
        elif op.rep is not None:
            acc.repl[op] = first

        if nc_needed:
            acc.used_nc_hoist = True
        acc.changed = True
        return True

    def hoist_fused_unbox(
            self,
            op: Op,
            u_op: Op,
            cl_op: Op,
            sops: list[Op],
            fkey: tuple[ta.Any, ...],
            *,
            set_op_state: bool = True,
            nc_needed: bool = True,
    ) -> bool:
        geom = self.geom
        acc = self.acc
        first = acc.made.get(fkey)
        if first is None:
            if set_op_state:
                op.state = acc.entry
            u_op.state = with_drop(acc.entry, op)
            new_cl = ta.cast(Op, geom.graph.add(Close(args=[op])))
            geom.pre.ops.extend((op, u_op, new_cl))
            geom.where[op] = geom.pre
            geom.where[u_op] = geom.pre
            geom.where[new_cl] = geom.pre
            acc.made[fkey] = u_op
            target_u: Value = u_op
        else:
            acc.repl[u_op] = first
            target_u = first

        for sop in sops:
            if sop.state is not None:
                sop.state = replace_state_unboxed(sop.state, {op: target_u})

        acc.skip_ops.add(u_op)
        acc.skip_ops.add(cl_op)
        if nc_needed:
            acc.used_nc_hoist = True
        acc.changed = True
        return True

    def hoist_fused_bool(
            self,
            op: Op,
            b_op: BoolOf,
            cl_b: Op | None,
            fkey: tuple[ta.Any, ...],
            *,
            nc_needed: bool = True,
    ) -> bool:
        geom = self.geom
        acc = self.acc
        first = acc.made.get(fkey)
        if first is None:
            op.state = acc.entry
            b_op.state = with_drop(acc.entry, op)
            geom.pre.ops.extend((op, b_op))
            geom.where[op] = geom.pre
            geom.where[b_op] = geom.pre
            if cl_b is not None:
                new_cl = ta.cast(Op, geom.graph.add(Close(args=[op])))
                geom.pre.ops.append(new_cl)
                geom.where[new_cl] = geom.pre
            acc.made[fkey] = b_op
        else:
            acc.repl[b_op] = first

        acc.skip_ops.add(b_op)
        if cl_b is not None:
            acc.skip_ops.add(cl_b)
        if nc_needed:
            acc.used_nc_hoist = True
        acc.changed = True
        return True

    def hoist_owned_ref(
            self,
            op: Op,
            rkey: tuple[ta.Any, ...],
            ref_kill: Op,
            *,
            nc_needed: bool = True,
    ) -> Value:
        geom = self.geom
        facts = self.facts
        acc = self.acc
        first_ref = acc.made.get(rkey)
        if first_ref is None:
            op.state = acc.entry
            geom.pre.ops.append(op)
            geom.where[op] = geom.pre
            acc.made[rkey] = op
            facts.non_null.add(op)
            acc.entry = with_drop(acc.entry, op)
            acc.hoisted_ref_fields.append((op, {op: op}))
            target_ref: Value = op
        else:
            acc.repl[op] = first_ref
            for h_op, h_map in acc.hoisted_ref_fields:
                if h_op is first_ref:
                    h_map[op] = first_ref
                    break
            target_ref = first_ref

        acc.skip_ops.add(ref_kill)
        if nc_needed:
            acc.used_nc_hoist = True
        acc.changed = True
        return target_ref


##
# Section 1: Fused hoisting rules (tuple item, field, member, global, dict)


def _h_tuple_item(ctx: HoistLoopCtx, op: LoadTupleItem | TupleItem) -> bool:
    geom, facts, acc = ctx.geom, ctx.facts, ctx.acc
    if not acc.doms_all_be:
        return False
    arg = op.args[0]
    t_ok = (
        geom.is_invariant(arg) and
        facts.imm_types.get(arg) is tuple and
        (isinstance(op, LoadTupleItem) or op.index < facts.tuple_lens.get(arg, -1))
    )
    if not t_ok:
        return False

    if op.borrowed and (bfused := find_borrowed_tuple_unbox(acc.cur_blk, acc.cur_idx, op, geom.order)) is not None:
        u_op_b, sops_b = bfused
        fkey_b: tuple[ta.Any, ...] = ('tuple_unbox', arg, op.index, type(u_op_b))
        first_b = acc.made.get(fkey_b)
        if first_b is None:
            if isinstance(op, LoadTupleItem):
                op.state = acc.entry
            u_op_b.state = acc.entry
            geom.pre.ops.extend((op, u_op_b))
            geom.where[op] = geom.pre
            geom.where[u_op_b] = geom.pre
            acc.made[fkey_b] = u_op_b
            target_ub: Value = u_op_b
        else:
            acc.repl[u_op_b] = first_b
            target_ub = first_b

        for sop in sops_b:
            if sop.state is not None:
                sop.state = replace_state_unboxed(sop.state, {op: target_ub})

        acc.skip_ops.add(u_op_b)
        acc.changed = True
        return True

    if not op.borrowed and (fused := find_fused_unbox(acc.cur_blk, acc.cur_idx, op, geom.order)) is not None:
        u_op, cl_op, sops = fused
        return ctx.hoist_fused_unbox(
            op,
            u_op,
            cl_op,
            sops,
            ('tuple_unbox', arg, op.index, type(u_op)),
            set_op_state=isinstance(op, LoadTupleItem),
            nc_needed=False,
        )

    return False


def _h_load_field_cond(ctx: HoistLoopCtx, op: LoadField) -> bool:
    geom, muts, facts, acc = ctx.geom, ctx.muts, ctx.facts, ctx.acc
    if not (
            geom.exits_ok and
            ARR.valid and
            not muts.has_array_mut and
            not muts.has_delete_field and
            op.landing is None and
            not op.cold_attr and
            not op.keys_version and
            op.valid_offset == 0 and
            not op.has_default
    ):
        return False

    arg = ctx.invariant_base(op.args[0])
    if not (
            arg is not None and
            (arg in facts.guarded_types or arg in facts.guarded_vsets) and
            arg not in acc.skipped_guard_types and
            op.offset not in muts.stored_offsets
    ):
        return False

    if not muts.heap_hoist_ok and not ctx.can_lock_field_owner(arg, op):
        return False

    if (cond_arr := find_cond_array_field_uses(acc.cur_blk, acc.cur_idx, op, geom.body, geom.order)) is not None:
        c_kill, c_gts, c_aops = cond_arr
        ctx.ensure_field_owner_locked(arg, op)
        op.args[0] = arg
        target_ref = ctx.hoist_owned_ref(op, ('field_ref', arg, op.offset), c_kill)
        gt_t = facts.guarded_types.get(target_ref)
        if not ((gt_t is not None and gt_t[0] is array.array) or target_ref.type is array.array):
            acc.cond_array_refs.add(target_ref)
            for aop in c_aops:
                aop.check_type = True
            if array.array not in geom.graph.pins:
                geom.graph.pins.append(array.array)
        acc.skip_ops.update(c_gts)
        return True

    if (
            cond_len := find_cond_len_field_uses(acc.cur_blk, acc.cur_idx, op, geom.body, geom.order, geom.idom)
    ) is not None:
        cl_gt, cl_len, cl_kill, cl_dops, cl_dleaves = cond_len
        cl_mut_ok = type_in(cl_len.kind, IMMUTABLE_LEN_KINDS) or muts.len_mut_ok(cl_len.kind)
        if cl_mut_ok and (geom.is_for_iter_loop or not feeds_loop_exit(cl_len, geom.body)):
            flkey: tuple[ta.Any, ...] = ('field_len', arg, op.offset, cl_len.kind)
            prev_fl = facts.pre_field_lens.get((strip_dup(arg), op.offset, cl_len.kind))
            first_fl = prev_fl if prev_fl is not None else acc.made.get(flkey)
            if first_fl is None:
                ctx.ensure_field_owner_locked(arg, op)
                op.args[0] = arg
                op.state = acc.entry
                cl_gt.state = with_drop(acc.entry, op)
                cl_len.state = with_drop(acc.entry, op)
                new_cl = ta.cast(Op, geom.graph.add(Close(args=[op])))
                geom.pre.ops.extend((op, cl_gt, cl_len, new_cl))
                geom.where[op] = geom.pre
                geom.where[cl_gt] = geom.pre
                geom.where[cl_len] = geom.pre
                geom.where[new_cl] = geom.pre
                acc.made[flkey] = cl_len
                facts.pre_field_lens[(strip_dup(arg), op.offset, cl_len.kind)] = cl_len
            else:
                acc.repl[cl_len] = first_fl

            for dop in cl_dops:
                if dop.state is not None and any(v is op for v in dop.state.drops):
                    dst = dop.state
                    dop.state = FrameState(
                        dst.instr,
                        dst.stack,
                        dst.pending,
                        dst.live,
                        tuple(v for v in dst.drops if v is not op),
                        dst.callee,
                    )
            for dlb in cl_dleaves:
                if isinstance(dlb.term, Leave) and any(v is op for v in dlb.term.state.drops):
                    tst = dlb.term.state
                    dlb.term.state = FrameState(
                        tst.instr,
                        tst.stack,
                        tst.pending,
                        tst.live,
                        tuple(v for v in tst.drops if v is not op),
                        tst.callee,
                    )

            acc.skip_ops.add(cl_gt)
            acc.skip_ops.add(cl_len)
            acc.skip_ops.add(cl_kill)
            acc.used_nc_hoist = True
            acc.changed = True
            return True

    return False


def _h_load_field(ctx: HoistLoopCtx, op: LoadField) -> bool:
    geom, muts, facts, acc = ctx.geom, ctx.muts, ctx.facts, ctx.acc
    if not muts.heap_hoist_ok and not muts.obj_lock_ok:
        return False

    if not acc.doms_all_be:
        return _h_load_field_cond(ctx, op)

    arg = ctx.invariant_base(op.args[0])
    if arg is None:
        return False
    is_cell_load = (
        op.cls is types.CellType and
        op.offset == CELL_REF and
        not op.attr and
        op.valid_offset == 0 and
        (
            isinstance(arg, LoadLocal) or
            (isinstance(arg, Const) and isinstance(arg.obj, types.CellType))
        )
    )
    lf_ok = (
        op.landing is None and
        not op.cold_attr and
        not op.keys_version and
        (
            (
                (arg in facts.guarded_types or arg in facts.guarded_vsets) and
                arg not in acc.skipped_guard_types
            ) or
            (is_cell_load and muts.heap_hoist_ok)
        ) and
        not muts.has_delete_field and
        op.offset not in muts.stored_offsets
    )
    if not lf_ok:
        return False

    if not muts.heap_hoist_ok and not ctx.can_lock_field_owner(arg, op):
        return False

    if (fused := find_fused_unbox(acc.cur_blk, acc.cur_idx, op, geom.order)) is not None:
        u_op, cl_op, sops = fused
        if geom.is_for_iter_loop or not feeds_loop_exit(u_op, geom.body):
            ctx.ensure_field_owner_locked(arg, op)
            op.args[0] = arg
            return ctx.hoist_fused_unbox(op, u_op, cl_op, sops, ('field_unbox', arg, op.offset, type(u_op)))

    if not op.has_default and (fb := find_fused_bool(acc.cur_blk, acc.cur_idx, op, geom.order)) is not None:
        b_op, cl_b = fb
        if geom.is_for_iter_loop or not feeds_loop_exit(b_op, geom.body):
            ctx.ensure_field_owner_locked(arg, op)
            op.args[0] = arg
            return ctx.hoist_fused_bool(op, b_op, cl_b, ('field_bool', arg, op.offset))

    if (
            geom.exits_ok and
            not op.has_default and
            (ref_kill := can_hoist_owned_load_field(
                acc.cur_blk,
                acc.cur_idx,
                op,
                geom.body,
                geom.order,
                geom.idom,
                geom.back_edge_blks,
            )) is not None
    ):
        ctx.ensure_field_owner_locked(arg, op)
        op.args[0] = arg
        ctx.hoist_owned_ref(op, ('field_ref', arg, op.offset), ref_kill)
        return True

    return False


def _h_load_member(ctx: HoistLoopCtx, op: LoadMember) -> bool:
    geom, muts, facts, acc = ctx.geom, ctx.muts, ctx.facts, ctx.acc
    if not (muts.heap_hoist_ok and acc.doms_all_be and not muts.has_call_c):
        return False
    arg = ctx.invariant_base(op.args[0])
    m_lo = op.offset
    m_hi = m_lo + MEMBER_BYTE_SIZES[op.kind]
    if not (
            arg is not None and
            (arg in facts.guarded_types or arg in facts.guarded_vsets) and
            arg not in acc.skipped_guard_types and
            not any(m_lo < s_hi and s_lo < m_hi for s_lo, s_hi in muts.stored_member_ranges) and
            (op.state is None or geom.is_for_iter_loop or not feeds_loop_exit(op, geom.body))
    ):
        return False
    mkey: tuple[ta.Any, ...] = ('member', arg, op.offset, op.kind)
    first_m = acc.made.get(mkey)
    if first_m is None:
        op.args[0] = arg
        if op.state is not None:
            op.state = acc.entry
        geom.pre.ops.append(op)
        geom.where[op] = geom.pre
        acc.made[mkey] = op
    else:
        acc.repl[op] = first_m
    acc.used_nc_hoist = True
    acc.changed = True
    return True


def _h_read_global(ctx: HoistLoopCtx, op: ReadGlobal) -> bool:
    geom, muts, acc = ctx.geom, ctx.muts, ctx.acc
    if not (muts.heap_hoist_ok and not muts.has_dict_mut):
        return False

    if (fused := find_fused_unbox(acc.cur_blk, acc.cur_idx, op, geom.order)) is not None:
        u_op, cl_op, sops = fused
        if (
                (acc.doms_all_be or global_is_compact_prim(op, u_op)) and
                (geom.is_for_iter_loop or not feeds_loop_exit(u_op, geom.body))
        ):
            fkey: tuple[ta.Any, ...] = ('global_unbox', id(op.globals), id(op.builtins), op.global_name, type(u_op))
            return ctx.hoist_fused_unbox(op, u_op, cl_op, sops, fkey)

    if acc.doms_all_be and (fb := find_fused_bool(acc.cur_blk, acc.cur_idx, op, geom.order)) is not None:
        b_op, cl_b = fb
        if geom.is_for_iter_loop or not feeds_loop_exit(b_op, geom.body):
            return ctx.hoist_fused_bool(
                op,
                b_op,
                cl_b,
                ('global_bool', id(op.globals), id(op.builtins), op.global_name),
            )

    if (
            acc.doms_all_be and
            geom.exits_ok and
            (ref_kill := can_hoist_owned_load_field(
                acc.cur_blk,
                acc.cur_idx,
                op,
                geom.body,
                geom.order,
                geom.idom,
                geom.back_edge_blks,
            )) is not None
    ):
        ctx.hoist_owned_ref(op, ('global_ref', id(op.globals), id(op.builtins), op.global_name), ref_kill)
        return True

    return False


def _h_dict_read(ctx: HoistLoopCtx, op: DictItem | DictGet) -> bool:
    geom, muts, facts, acc = ctx.geom, ctx.muts, ctx.facts, ctx.acc
    if not (acc.doms_all_be and (op.frozen or (muts.heap_hoist_ok and not muts.has_dict_mut))):
        return False

    d_arg, k_arg = op.args[0], op.args[1]
    gt_d = facts.guarded_types.get(d_arg)
    def_ok = isinstance(op, DictItem) or geom.is_invariant(op.args[2])
    d_type_ok = (
        facts.imm_types.get(d_arg) is frozendict
        if op.frozen else
        (gt_d is not None and gt_d[0] is dict and d_arg not in acc.skipped_guard_types)
    )
    if not (
            (not isinstance(op, DictItem) or op.landing is None) and
            geom.is_invariant(d_arg) and
            geom.is_invariant(k_arg) and
            d_type_ok and
            is_pure_dict_key(k_arg, op.key_type, facts.imm_types) and
            def_ok
    ):
        return False

    dk_sig = dict_hoist_key(k_arg)
    d_base: tuple[ta.Any, ...] = (
        (DictItem, d_arg, dk_sig)
        if isinstance(op, DictItem) else
        (DictGet, d_arg, dk_sig, op.args[2])
    )
    nc_flag = not op.frozen

    if (fused := find_fused_unbox(acc.cur_blk, acc.cur_idx, op, geom.order)) is not None:
        u_op, cl_op, sops = fused
        if geom.is_for_iter_loop or not feeds_loop_exit(u_op, geom.body):
            return ctx.hoist_fused_unbox(op, u_op, cl_op, sops, ('dict_unbox', d_base, type(u_op)), nc_needed=nc_flag)

    if (fb := find_fused_bool(acc.cur_blk, acc.cur_idx, op, geom.order)) is not None:
        b_op, cl_b = fb
        if geom.is_for_iter_loop or not feeds_loop_exit(b_op, geom.body):
            return ctx.hoist_fused_bool(op, b_op, cl_b, ('dict_bool', d_base), nc_needed=nc_flag)

    if (
            muts.nc_ok and
            geom.exits_ok and
            (ref_kill := can_hoist_owned_load_field(
                acc.cur_blk,
                acc.cur_idx,
                op,
                geom.body,
                geom.order,
                geom.idom,
                geom.back_edge_blks,
            )) is not None
    ):
        ctx.hoist_owned_ref(op, ('dict_ref', d_base), ref_kill, nc_needed=nc_flag)
        return True

    return False


##
# Section 2: Single-op hoisting rules


def _h_const(ctx: HoistLoopCtx, op: Const) -> bool:
    return ctx.hoist_single(op, (Const, id(op.obj)), needs_state=False)


def _h_const_int(ctx: HoistLoopCtx, op: ConstInt) -> bool:
    return ctx.hoist_single(op, (ConstInt, op.value), needs_state=False)


def _h_const_float(ctx: HoistLoopCtx, op: ConstFloat) -> bool:
    return ctx.hoist_single(op, (ConstFloat, repr(op.obj)), needs_state=False)


def _h_const_bool(ctx: HoistLoopCtx, op: ConstBool) -> bool:
    return ctx.hoist_single(op, (ConstBool, op.value), needs_state=False)


def _h_unbox(ctx: HoistLoopCtx, op: UnboxInt | UnboxFloat | UnboxNumber) -> bool:
    if ctx.acc.doms_all_be and not getattr(op, 'maybe_null', False) and ctx.geom.is_invariant(op.args[0]):
        return ctx.hoist_single(op, (type(op), op.args[0]))
    return False


def _h_guard_is(ctx: HoistLoopCtx, op: GuardIs) -> bool:
    if ctx.acc.doms_all_be and ctx.geom.is_invariant(op.args[0]):
        return ctx.hoist_single(op, (GuardIs, op.args[0], id(op.obj)))
    return False


def _h_guard_cfunction(ctx: HoistLoopCtx, op: GuardCFunction) -> bool:
    arg = op.args[0]
    if ctx.acc.doms_all_be and ctx.geom.is_invariant(arg) and arg in ctx.facts.non_null:
        return ctx.hoist_single(op, (GuardCFunction, arg, id(op.func)))
    return False


def _h_guard_type(ctx: HoistLoopCtx, op: GuardType) -> bool:
    muts, facts, acc = ctx.muts, ctx.facts, ctx.acc
    arg = op.args[0]
    base = ctx.invariant_base(arg)
    if acc.doms_all_be and type_in(op.cls, IMMUTABLE_TYPES):
        if base is not None and base in facts.non_null:
            op.args[0] = base
            return ctx.hoist_single(op, (GuardType, base, id(op.cls), op.version))
    elif (
            muts.frame_safe_ok and
            (
                (acc.doms_all_be and (muts.nc_ok or type_in(op.cls, IMMUTABLE_OB_TYPE_CLASSES))) or
                (muts.nc_ok and base is not None and facts.cond_gt_cands.get(base) == (op.cls, op.version))
            )
    ):
        prev_gt = facts.guarded_types.get(base) if base is not None else None
        if (
                base is not None and
                base in facts.non_null and
                (prev_gt is None or prev_gt == (op.cls, op.version))
        ):
            op.args[0] = base
            return ctx.hoist_single(op, (GuardType, base, id(op.cls), op.version), nc_needed=True)
        acc.skipped_guard_types.add(arg)
        if base is not None:
            acc.skipped_guard_types.add(base)
        return False

    if facts.guarded_types.get(arg) != (op.cls, op.version):
        acc.skipped_guard_types.add(arg)
    if base is not None and facts.guarded_types.get(base) != (op.cls, op.version):
        acc.skipped_guard_types.add(base)
    return False


def _h_length(ctx: HoistLoopCtx, op: Length) -> bool:
    geom, muts, facts, acc = ctx.geom, ctx.muts, ctx.facts, ctx.acc
    arg = op.args[0]
    if type_in(op.kind, IMMUTABLE_LEN_KINDS):
        if geom.is_invariant(arg) and facts.imm_types.get(arg) is op.kind:
            return ctx.hoist_single(op, (Length, arg, op.kind))
        return False

    if not (muts.heap_hoist_ok and acc.doms_all_be):
        return False

    gt_l = facts.guarded_types.get(arg)
    type_ok = (
        facts.imm_types.get(arg) is op.kind or
        (gt_l is not None and gt_l[0] is op.kind and arg not in acc.skipped_guard_types)
    )
    if muts.len_mut_ok(op.kind) and geom.is_invariant(arg) and type_ok:
        if (
                isinstance(arg, LoadField) and
                arg.landing is None and
                not arg.cold_attr and
                not arg.keys_version and
                arg.valid_offset == 0 and
                not arg.has_default and
                (prev_len := facts.pre_field_lens.get((strip_dup(arg.args[0]), arg.offset, op.kind))) is not None
        ):
            acc.repl[op] = prev_len
            acc.used_nc_hoist = True
            acc.changed = True
            return True
        return ctx.hoist_single(op, (Length, arg, op.kind), nc_needed=True)

    return False


def _h_contains(ctx: HoistLoopCtx, op: Contains) -> bool:
    geom, muts, facts, acc = ctx.geom, ctx.muts, ctx.facts, ctx.acc
    if not acc.doms_all_be:
        return False

    needle, haystack = op.args[0], op.args[1]
    if not (geom.is_invariant(needle) and geom.is_invariant(haystack)):
        return False

    if op.kind is frozendict:
        if facts.imm_types.get(haystack) is frozendict and is_pure_dict_key(needle, op.key_type, facts.imm_types):
            return ctx.hoist_single(op, (Contains, frozendict, haystack, dict_hoist_key(needle), op.negate))
        return False

    if muts.heap_hoist_ok and op.kind is dict and not muts.has_dict_mut:
        gt_h = facts.guarded_types.get(haystack)
        if (
                gt_h is not None and
                gt_h[0] is dict and
                haystack not in acc.skipped_guard_types and
                is_pure_dict_key(needle, op.key_type, facts.imm_types)
        ):
            return ctx.hoist_single(
                op,
                (Contains, dict, haystack, dict_hoist_key(needle), op.negate),
                nc_needed=True,
            )

    return False


def _h_int_to_float(ctx: HoistLoopCtx, op: IntToFloat) -> bool:
    if (not op.exact or ctx.acc.doms_all_be) and ctx.geom.is_invariant(op.args[0]):
        return ctx.hoist_single(op, (IntToFloat, op.exact, op.args[0]), needs_state=op.exact)
    return False


def _h_float_unary_pure(ctx: HoistLoopCtx, op: FloatNeg | FloatAbs) -> bool:
    if ctx.geom.is_invariant(op.args[0]):
        return ctx.hoist_single(op, (type(op), op.args[0]), needs_state=False)
    return False


def _h_float_unary_checked(ctx: HoistLoopCtx, op: FloatSqrt | FloatToInt) -> bool:
    if ctx.acc.doms_all_be and ctx.geom.is_invariant(op.args[0]):
        return ctx.hoist_single(op, (type(op), op.args[0]))
    return False


def _h_float_trig(ctx: HoistLoopCtx, op: FloatTrig) -> bool:
    if ctx.acc.doms_all_be and ctx.geom.is_invariant(op.args[0]):
        return ctx.hoist_single(op, (FloatTrig, op.op, op.args[0]))
    return False


def _h_compare(ctx: HoistLoopCtx, op: IntCompare | FloatCompare) -> bool:
    a0, a1 = op.args
    if ctx.geom.is_invariant(a0) and ctx.geom.is_invariant(a1):
        return ctx.hoist_single(op, (type(op), op.cond, a0, a1), needs_state=False)
    return False


def _h_float_binary(ctx: HoistLoopCtx, op: FloatBinary) -> bool:
    if op.op in HOIST_FLOAT_BINOPS:
        a0, a1 = op.args
        if ctx.geom.is_invariant(a0) and ctx.geom.is_invariant(a1):
            return ctx.hoist_single(op, (FloatBinary, op.op, a0, a1), needs_state=op.state is not None)
    return False


def _h_int_binary(ctx: HoistLoopCtx, op: IntBinary) -> bool:
    if ctx.acc.doms_all_be and op.op in HOIST_INT_BINOPS:
        a0, a1 = op.args
        if ctx.geom.is_invariant(a0) and ctx.geom.is_invariant(a1):
            return ctx.hoist_single(
                op,
                (IntBinary, op.op, op.checked, op.wrapping, op.u32_wrap, a0, a1),
                needs_state=op.state is not None,
            )
    return False


def _h_int_wide_chain(ctx: HoistLoopCtx, op: IntWideChain) -> bool:
    if ctx.acc.doms_all_be and all(ctx.geom.is_invariant(a) for a in op.args):
        return ctx.hoist_single(
            op,
            (IntWideChain, op.mode, op.steps, *op.args),
            needs_state=op.can_leave,
        )
    return False


def _h_tuple_int_item(ctx: HoistLoopCtx, op: TupleIntItem | TupleFloatItem) -> bool:
    if ctx.acc.doms_all_be and ctx.geom.is_invariant(op.args[0]) and ctx.geom.is_invariant(op.args[1]):
        return ctx.hoist_single(
            op,
            (type(op), op.args[0], op.args[1]),
            needs_state=op.checked,
        )
    return False


def _h_array_buf(ctx: HoistLoopCtx, op: ArrayBuf) -> bool:
    geom, muts, facts, acc = ctx.geom, ctx.muts, ctx.facts, ctx.acc
    if not (muts.frame_safe_ok and acc.doms_all_be):
        return False
    is_ba_buf = op.typecode == 'ba'
    mut_ok_b = (muts.nc_ok and not muts.has_call_c) if is_ba_buf else (not muts.has_array_mut)
    want_cls: type = bytearray if is_ba_buf else array.array
    arg = op.args[0]
    gt_info = facts.guarded_types.get(arg)
    is_arr = op.check_type or (gt_info is not None and gt_info[0] is want_cls) or arg.type is want_cls
    if (
            mut_ok_b and
            geom.is_invariant(arg) and
            is_arr and
            (
                muts.nc_ok or
                (not is_ba_buf and is_local_nonescaping_array(arg, geom.order, geom.body, geom.graph.argcount))
            )
    ):
        return ctx.hoist_single(op, (ArrayBuf, arg, op.typecode, op.fmt), needs_state=False, nc_needed=True)
    return False


def _h_array_len(ctx: HoistLoopCtx, op: ArrayLen) -> bool:
    geom, muts, facts, acc = ctx.geom, ctx.muts, ctx.facts, ctx.acc
    if not (muts.frame_safe_ok and acc.doms_all_be):
        return False
    buf = op.args[1]
    is_ba_len = isinstance(buf, ArrayBuf) and buf.typecode == 'ba'
    mut_ok_l = (muts.nc_ok and not muts.has_call_c) if is_ba_len else (not muts.has_array_mut)
    want_cls_l: type = bytearray if is_ba_len else array.array
    arg = op.args[0]
    gt_info = facts.guarded_types.get(arg)
    is_arr = (
        (isinstance(buf, ArrayBuf) and buf.check_type) or
        (gt_info is not None and gt_info[0] is want_cls_l) or
        arg.type is want_cls_l
    )
    if (
            mut_ok_l and
            geom.is_invariant(arg) and
            geom.is_invariant(buf) and
            is_arr and
            (
                muts.nc_ok or
                (not is_ba_len and is_local_nonescaping_array(arg, geom.order, geom.body, geom.graph.argcount))
            )
    ):
        return ctx.hoist_single(op, (ArrayLen, arg, buf), needs_state=False, nc_needed=True)
    return False


def _h_guard_function(ctx: HoistLoopCtx, op: GuardFunction) -> bool:
    if not ctx.muts.nc_ok:
        return False
    return ctx.hoist_single(
        op,
        (
            GuardFunction,
            id(op.func),
            op.version,
            id(op.code),
            id(op.defaults) if op.defaults is not None else 0,
            id(op.kwdefaults) if op.kwdefaults is not None else 0,
            op.own,
        ),
        nc_needed=True,
    )


def _h_guard_class_version(ctx: HoistLoopCtx, op: GuardClassVersion) -> bool:
    arg = op.args[0]
    if ctx.muts.nc_ok and ctx.geom.is_invariant(arg) and arg in ctx.facts.non_null:
        return ctx.hoist_single(op, (GuardClassVersion, arg, op.version), nc_needed=True)
    return False


def _h_guard_global(ctx: HoistLoopCtx, op: GuardGlobal) -> bool:
    muts = ctx.muts
    if muts.nc_ok and not muts.has_dict_mut and (
            muts.heap_hoist_ok or
            type_in(
                type(op.obj),
                (type, types.FunctionType, types.BuiltinFunctionType, types.ModuleType, tuple, frozenset),
            )
    ):
        return ctx.hoist_single(
            op,
            (GuardGlobal, id(op.globals), id(op.builtins), op.global_name, id(op.obj)),
            nc_needed=True,
        )
    return False


def _h_guard_cell(ctx: HoistLoopCtx, op: GuardCell) -> bool:
    muts, acc = ctx.muts, ctx.acc
    otp = type(op.obj)
    if (
            muts.nc_ok and
            not muts.has_delete_field and
            CELL_REF not in muts.stored_offsets and
            (
                muts.heap_hoist_ok or
                type_in(otp, (type, types.FunctionType, types.BuiltinFunctionType, types.ModuleType))
            ) and
            (acc.doms_all_be or type_in(otp, (type, types.FunctionType, types.BuiltinFunctionType)))
    ):
        return ctx.hoist_single(op, (GuardCell, id(op.cell), id(op.obj)), nc_needed=True)
    return False


def _h_guard_version_set(ctx: HoistLoopCtx, op: GuardVersionSet) -> bool:
    arg = op.args[0]
    if ctx.muts.nc_ok and ctx.acc.doms_all_be and ctx.geom.is_invariant(arg) and arg in ctx.facts.non_null:
        return ctx.hoist_single(
            op,
            (
                GuardVersionSet,
                arg,
                id(op.base),
                op.attr,
                op.kind,
                op.offset,
                op.member_kind,
                id(op.method_func),
                op.versions,
                op.extra_checks,
            ),
            nc_needed=True,
        )
    ctx.acc.skipped_guard_types.add(arg)
    return False


def _h_guard_unshadowed(ctx: HoistLoopCtx, op: GuardUnshadowed) -> bool:
    geom, muts, facts, acc = ctx.geom, ctx.muts, ctx.facts, ctx.acc
    if not (muts.nc_ok and acc.doms_all_be and not muts.has_delete_field):
        return False
    arg = op.args[0]
    gt_info = facts.guarded_types.get(arg)
    if (
            geom.is_invariant(arg) and
            gt_info is not None and
            gt_info[0] is op.cls and
            arg not in acc.skipped_guard_types
    ):
        return ctx.hoist_single(
            op,
            (
                GuardUnshadowed,
                arg,
                id(op.cls),
                op.keys_version,
                op.valid_offset,
                op.attr if op.managed_dict else '',
            ),
            nc_needed=True,
        )
    return False


def _h_guard_no_dict(ctx: HoistLoopCtx, op: GuardNoDict) -> bool:
    geom, muts, facts, acc = ctx.geom, ctx.muts, ctx.facts, ctx.acc
    if not (muts.nc_ok and acc.doms_all_be and not muts.has_delete_field):
        return False
    arg = op.args[0]
    if geom.is_invariant(arg) and arg in facts.guarded_types and arg not in acc.skipped_guard_types:
        return ctx.hoist_single(op, (GuardNoDict, arg, op.offset), nc_needed=True)
    return False


def _hoist_op_rules() -> RuleSet[HoistLoopCtx, bool]:
    rb: RuleBuilder[HoistLoopCtx, bool] = RuleBuilder(name='hoist_ops')
    # Section 1: Fused multi-op / field / global / dict hoisting
    rb.dispatch((LoadTupleItem, TupleItem), _h_tuple_item)
    rb.dispatch(LoadField, _h_load_field)
    rb.dispatch(LoadMember, _h_load_member)
    rb.dispatch(ReadGlobal, _h_read_global)
    rb.dispatch((DictItem, DictGet), _h_dict_read)
    # Section 2: Single-op hoisting
    rb.dispatch(Const, _h_const)
    rb.dispatch(ConstInt, _h_const_int)
    rb.dispatch(ConstFloat, _h_const_float)
    rb.dispatch(ConstBool, _h_const_bool)
    rb.dispatch((UnboxInt, UnboxFloat, UnboxNumber), _h_unbox)
    rb.dispatch(GuardIs, _h_guard_is)
    rb.dispatch(GuardCFunction, _h_guard_cfunction)
    rb.dispatch(GuardType, _h_guard_type)
    rb.dispatch(Length, _h_length)
    rb.dispatch(Contains, _h_contains)
    rb.dispatch(IntToFloat, _h_int_to_float)
    rb.dispatch((FloatNeg, FloatAbs), _h_float_unary_pure)
    rb.dispatch((FloatSqrt, FloatToInt), _h_float_unary_checked)
    rb.dispatch(FloatTrig, _h_float_trig)
    rb.dispatch((IntCompare, FloatCompare), _h_compare)
    rb.dispatch(FloatBinary, _h_float_binary)
    rb.dispatch(IntBinary, _h_int_binary)
    rb.dispatch(IntWideChain, _h_int_wide_chain)
    rb.dispatch((TupleIntItem, TupleFloatItem), _h_tuple_int_item)
    rb.dispatch(ArrayBuf, _h_array_buf)
    rb.dispatch(ArrayLen, _h_array_len)
    rb.dispatch(GuardFunction, _h_guard_function)
    rb.dispatch(GuardClassVersion, _h_guard_class_version)
    rb.dispatch(GuardGlobal, _h_guard_global)
    rb.dispatch(GuardCell, _h_guard_cell)
    rb.dispatch(GuardVersionSet, _h_guard_version_set)
    rb.dispatch(GuardUnshadowed, _h_guard_unshadowed)
    rb.dispatch(GuardNoDict, _h_guard_no_dict)
    return rb.build()


default_hoist_op_matcher = define_matcher(_hoist_op_rules, module=__name__)
