"""Declarative compiled op-hoisting rules and per-loop hoisting context for `HoistInvariants`."""
import array
import types
import typing as ta

from ...ir.graphs import Block
from ...ir.graphs import Graph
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
from ...ir.ops import Length
from ...ir.ops import LoadField
from ...ir.ops import LoadLocal
from ...ir.ops import LoadMember
from ...ir.ops import LoadStack
from ...ir.ops import LoadTupleItem
from ...ir.ops import Op
from ...ir.ops import ReadGlobal
from ...ir.ops import TupleItem
from ...ir.ops import UnboxFloat
from ...ir.ops import UnboxInt
from ...ir.ops import UnboxNumber
from ...ir.optraits import NON_NULL_DEF_OPS
from ...ir.states import FrameState
from ...ir.values import Value
from ...lifting.tracking import IMMUTABLE_TYPES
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


##


class HoistLoopCtx:
    __slots__ = (
        'graph',
        'order',
        'idom',
        'where',
        'body',
        'pre',
        'entry',
        'back_edge_blks',
        'nc_ok',
        'heap_hoist_ok',
        'frame_safe_ok',
        'is_for_iter_loop',
        'exits_ok',
        'non_null',
        'imm_types',
        'tuple_lens',
        'guarded_types',
        'guarded_vsets',
        'has_delete_field',
        'stored_offsets',
        'stored_member_ranges',
        'has_dict_mut',
        'has_list_mut',
        'has_set_mut',
        'has_array_mut',
        'has_call_c',
        'killed_in_loop',
        'cond_gt_cands',
        'pre_field_lens',
        'made',
        'repl',
        'skip_ops',
        'skipped_guard_types',
        'hoisted_ref_fields',
        'cond_array_refs',
        'used_nc_hoist',
        'changed',
        'cur_blk',
        'cur_idx',
        'doms_all_be',
    )

    def __init__(
            self,
            *,
            graph: Graph,
            order: list[Block],
            idom: dict[Block, Block | None],
            where: dict[Value, Block],
            body: set[Block],
            pre: Block,
            entry: FrameState,
            back_edge_blks: list[Block],
            nc_ok: bool,
            heap_hoist_ok: bool,
            frame_safe_ok: bool,
            is_for_iter_loop: bool,
            exits_ok: bool,
            non_null: set[Value],
            imm_types: dict[Value, type],
            tuple_lens: dict[Value, int],
            guarded_types: dict[Value, tuple[type, int]],
            guarded_vsets: set[Value],
            has_delete_field: bool,
            stored_offsets: set[int],
            stored_member_ranges: list[tuple[int, int]],
            has_dict_mut: bool,
            has_list_mut: bool,
            has_set_mut: bool,
            has_array_mut: bool,
            has_call_c: bool,
            killed_in_loop: set[Value],
            cond_gt_cands: dict[Value, tuple[type, int]],
            pre_field_lens: dict[tuple[Value, int, type | None], Op],
            made: dict[tuple[ta.Any, ...], Op],
            used_nc_hoist: bool,
            changed: bool,
    ) -> None:
        self.graph = graph
        self.order = order
        self.idom = idom
        self.where = where
        self.body = body
        self.pre = pre
        self.entry = entry
        self.back_edge_blks = back_edge_blks
        self.nc_ok = nc_ok
        self.heap_hoist_ok = heap_hoist_ok
        self.frame_safe_ok = frame_safe_ok
        self.is_for_iter_loop = is_for_iter_loop
        self.exits_ok = exits_ok
        self.non_null = non_null
        self.imm_types = imm_types
        self.tuple_lens = tuple_lens
        self.guarded_types = guarded_types
        self.guarded_vsets = guarded_vsets
        self.has_delete_field = has_delete_field
        self.stored_offsets = stored_offsets
        self.stored_member_ranges = stored_member_ranges
        self.has_dict_mut = has_dict_mut
        self.has_list_mut = has_list_mut
        self.has_set_mut = has_set_mut
        self.has_array_mut = has_array_mut
        self.has_call_c = has_call_c
        self.killed_in_loop = killed_in_loop
        self.cond_gt_cands = cond_gt_cands
        self.pre_field_lens = pre_field_lens
        self.made = made
        self.repl: dict[Value, Value] = {}
        self.skip_ops: set[Op] = set()
        self.skipped_guard_types: set[Value] = set()
        self.hoisted_ref_fields: list[tuple[Op, dict[Value, Value]]] = []
        self.cond_array_refs: set[Value] = set()
        self.used_nc_hoist = used_nc_hoist
        self.changed = changed
        self.cur_blk: Block = pre
        self.cur_idx: int = 0
        self.doms_all_be: bool = False

    def begin_block(self, blk: Block, doms_all_be: bool) -> None:
        self.cur_blk = blk
        self.doms_all_be = doms_all_be

    def is_invariant(self, val: Value) -> bool:
        return val in self.where and self.where[val] not in self.body

    def invariant_base(self, val: Value) -> Value | None:
        if self.is_invariant(val):
            return val
        base = strip_dup(val)
        if base is not val and self.is_invariant(base) and base not in self.killed_in_loop:
            return base
        return None

    def len_mut_ok(self, kind: type | None) -> bool:
        return (
            (kind is list and not self.has_list_mut) or
            (kind is dict and not self.has_dict_mut) or
            (kind is set and not self.has_set_mut) or
            (kind is bytearray and not self.has_call_c) or
            (kind is array.array and not self.has_array_mut)
        )

    def hoist_single(
            self,
            op: Op,
            key: tuple[ta.Any, ...],
            *,
            needs_state: bool = True,
            nc_needed: bool = False,
    ) -> bool:
        first = self.made.get(key)
        if first is None:
            self.made[key] = op
            if needs_state:
                op.state = self.entry
            self.pre.ops.append(op)
            self.where[op] = self.pre
            if type(op) in NON_NULL_DEF_OPS or (isinstance(op, LoadStack) and op.non_null):
                self.non_null.add(op)
            if isinstance(op, GuardType):
                self.guarded_types[op.args[0]] = (op.cls, op.version)
                if op.cls in IMMUTABLE_TYPES:
                    self.imm_types[op.args[0]] = op.cls
            elif isinstance(op, GuardVersionSet):
                self.guarded_vsets.add(op.args[0])
            elif isinstance(op, (UnboxInt, UnboxFloat, UnboxNumber)):
                self.imm_types[op.args[0]] = int if isinstance(op, UnboxInt) else float
        elif op.rep is not None:
            self.repl[op] = first

        if nc_needed:
            self.used_nc_hoist = True
        self.changed = True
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
        first = self.made.get(fkey)
        if first is None:
            if set_op_state:
                op.state = self.entry
            u_op.state = with_drop(self.entry, op)
            new_cl = ta.cast(Op, self.graph.add(Close(args=[op])))
            self.pre.ops.extend((op, u_op, new_cl))
            self.where[op] = self.pre
            self.where[u_op] = self.pre
            self.where[new_cl] = self.pre
            self.made[fkey] = u_op
            target_u: Value = u_op
        else:
            self.repl[u_op] = first
            target_u = first

        for sop in sops:
            if sop.state is not None:
                sop.state = replace_state_unboxed(sop.state, {op: target_u})

        self.skip_ops.add(u_op)
        self.skip_ops.add(cl_op)
        if nc_needed:
            self.used_nc_hoist = True
        self.changed = True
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
        first = self.made.get(fkey)
        if first is None:
            op.state = self.entry
            b_op.state = with_drop(self.entry, op)
            self.pre.ops.extend((op, b_op))
            self.where[op] = self.pre
            self.where[b_op] = self.pre
            if cl_b is not None:
                new_cl = ta.cast(Op, self.graph.add(Close(args=[op])))
                self.pre.ops.append(new_cl)
                self.where[new_cl] = self.pre
            self.made[fkey] = b_op
        else:
            self.repl[b_op] = first

        self.skip_ops.add(b_op)
        if cl_b is not None:
            self.skip_ops.add(cl_b)
        if nc_needed:
            self.used_nc_hoist = True
        self.changed = True
        return True

    def hoist_owned_ref(
            self,
            op: Op,
            rkey: tuple[ta.Any, ...],
            ref_kill: Op,
            *,
            nc_needed: bool = True,
    ) -> Value:
        first_ref = self.made.get(rkey)
        if first_ref is None:
            op.state = self.entry
            self.pre.ops.append(op)
            self.where[op] = self.pre
            self.made[rkey] = op
            self.non_null.add(op)
            self.entry = with_drop(self.entry, op)
            self.hoisted_ref_fields.append((op, {op: op}))
            target_ref: Value = op
        else:
            self.repl[op] = first_ref
            for h_op, h_map in self.hoisted_ref_fields:
                if h_op is first_ref:
                    h_map[op] = first_ref
                    break
            target_ref = first_ref

        self.skip_ops.add(ref_kill)
        if nc_needed:
            self.used_nc_hoist = True
        self.changed = True
        return target_ref


##
# Section 1: Fused hoisting rules (tuple item, field, member, global, dict)


def _h_tuple_item(ctx: HoistLoopCtx, op: LoadTupleItem | TupleItem) -> bool:
    if not ctx.doms_all_be:
        return False
    arg = op.args[0]
    t_ok = (
        ctx.is_invariant(arg) and
        ctx.imm_types.get(arg) is tuple and
        (isinstance(op, LoadTupleItem) or op.index < ctx.tuple_lens.get(arg, -1))
    )
    if not t_ok:
        return False

    if op.borrowed and (bfused := find_borrowed_tuple_unbox(ctx.cur_blk, ctx.cur_idx, op, ctx.order)) is not None:
        u_op_b, sops_b = bfused
        fkey_b: tuple[ta.Any, ...] = ('tuple_unbox', arg, op.index, type(u_op_b))
        first_b = ctx.made.get(fkey_b)
        if first_b is None:
            if isinstance(op, LoadTupleItem):
                op.state = ctx.entry
            u_op_b.state = ctx.entry
            ctx.pre.ops.extend((op, u_op_b))
            ctx.where[op] = ctx.pre
            ctx.where[u_op_b] = ctx.pre
            ctx.made[fkey_b] = u_op_b
            target_ub: Value = u_op_b
        else:
            ctx.repl[u_op_b] = first_b
            target_ub = first_b

        for sop in sops_b:
            if sop.state is not None:
                sop.state = replace_state_unboxed(sop.state, {op: target_ub})

        ctx.skip_ops.add(u_op_b)
        ctx.changed = True
        return True

    if not op.borrowed and (fused := find_fused_unbox(ctx.cur_blk, ctx.cur_idx, op, ctx.order)) is not None:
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
    if not (
            ctx.exits_ok and
            ARR.valid and
            not ctx.has_array_mut and
            not ctx.has_delete_field and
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
            (arg in ctx.guarded_types or arg in ctx.guarded_vsets) and
            arg not in ctx.skipped_guard_types and
            op.offset not in ctx.stored_offsets
    ):
        return False

    if (cond_arr := find_cond_array_field_uses(ctx.cur_blk, ctx.cur_idx, op, ctx.body, ctx.order)) is not None:
        c_kill, c_gts, c_aops = cond_arr
        op.args[0] = arg
        target_ref = ctx.hoist_owned_ref(op, ('field_ref', arg, op.offset), c_kill)
        gt_t = ctx.guarded_types.get(target_ref)
        if not ((gt_t is not None and gt_t[0] is array.array) or target_ref.type is array.array):
            ctx.cond_array_refs.add(target_ref)
            for aop in c_aops:
                aop.check_type = True
            if array.array not in ctx.graph.pins:
                ctx.graph.pins.append(array.array)
        ctx.skip_ops.update(c_gts)
        return True

    if (cond_len := find_cond_len_field_uses(ctx.cur_blk, ctx.cur_idx, op, ctx.body, ctx.order, ctx.idom)) is not None:
        cl_gt, cl_len, cl_kill, cl_dops, cl_dleaves = cond_len
        cl_mut_ok = cl_len.kind in IMMUTABLE_LEN_KINDS or ctx.len_mut_ok(cl_len.kind)
        if cl_mut_ok and (ctx.is_for_iter_loop or not feeds_loop_exit(cl_len, ctx.body)):
            flkey: tuple[ta.Any, ...] = ('field_len', arg, op.offset, cl_len.kind)
            prev_fl = ctx.pre_field_lens.get((strip_dup(arg), op.offset, cl_len.kind))
            first_fl = prev_fl if prev_fl is not None else ctx.made.get(flkey)
            if first_fl is None:
                op.args[0] = arg
                op.state = ctx.entry
                cl_gt.state = with_drop(ctx.entry, op)
                cl_len.state = with_drop(ctx.entry, op)
                new_cl = ta.cast(Op, ctx.graph.add(Close(args=[op])))
                ctx.pre.ops.extend((op, cl_gt, cl_len, new_cl))
                ctx.where[op] = ctx.pre
                ctx.where[cl_gt] = ctx.pre
                ctx.where[cl_len] = ctx.pre
                ctx.where[new_cl] = ctx.pre
                ctx.made[flkey] = cl_len
                ctx.pre_field_lens[(strip_dup(arg), op.offset, cl_len.kind)] = cl_len
            else:
                ctx.repl[cl_len] = first_fl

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

            ctx.skip_ops.add(cl_gt)
            ctx.skip_ops.add(cl_len)
            ctx.skip_ops.add(cl_kill)
            ctx.used_nc_hoist = True
            ctx.changed = True
            return True

    return False


def _h_load_field(ctx: HoistLoopCtx, op: LoadField) -> bool:
    if not ctx.heap_hoist_ok:
        return False

    if not ctx.doms_all_be:
        return _h_load_field_cond(ctx, op)

    arg = ctx.invariant_base(op.args[0])
    if arg is None:
        return False
    is_cell_load = (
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
                (arg in ctx.guarded_types or arg in ctx.guarded_vsets) and
                arg not in ctx.skipped_guard_types
            ) or
            is_cell_load
        ) and
        not ctx.has_delete_field and
        op.offset not in ctx.stored_offsets
    )
    if not lf_ok:
        return False

    if (fused := find_fused_unbox(ctx.cur_blk, ctx.cur_idx, op, ctx.order)) is not None:
        u_op, cl_op, sops = fused
        if ctx.is_for_iter_loop or not feeds_loop_exit(u_op, ctx.body):
            op.args[0] = arg
            return ctx.hoist_fused_unbox(op, u_op, cl_op, sops, ('field_unbox', arg, op.offset, type(u_op)))

    if not op.has_default and (fb := find_fused_bool(ctx.cur_blk, ctx.cur_idx, op, ctx.order)) is not None:
        b_op, cl_b = fb
        if ctx.is_for_iter_loop or not feeds_loop_exit(b_op, ctx.body):
            op.args[0] = arg
            return ctx.hoist_fused_bool(op, b_op, cl_b, ('field_bool', arg, op.offset))

    if (
            ctx.exits_ok and
            not op.has_default and
            (ref_kill := can_hoist_owned_load_field(
                ctx.cur_blk,
                ctx.cur_idx,
                op,
                ctx.body,
                ctx.order,
                ctx.idom,
                ctx.back_edge_blks,
            )) is not None
    ):
        op.args[0] = arg
        ctx.hoist_owned_ref(op, ('field_ref', arg, op.offset), ref_kill)
        return True

    return False


def _h_load_member(ctx: HoistLoopCtx, op: LoadMember) -> bool:
    if not (ctx.heap_hoist_ok and ctx.doms_all_be and not ctx.has_call_c):
        return False
    arg = ctx.invariant_base(op.args[0])
    m_lo = op.offset
    m_hi = m_lo + MEMBER_BYTE_SIZES[op.kind]
    if not (
            arg is not None and
            (arg in ctx.guarded_types or arg in ctx.guarded_vsets) and
            arg not in ctx.skipped_guard_types and
            not any(m_lo < s_hi and s_lo < m_hi for s_lo, s_hi in ctx.stored_member_ranges) and
            (op.state is None or ctx.is_for_iter_loop or not feeds_loop_exit(op, ctx.body))
    ):
        return False
    mkey: tuple[ta.Any, ...] = ('member', arg, op.offset, op.kind)
    first_m = ctx.made.get(mkey)
    if first_m is None:
        op.args[0] = arg
        if op.state is not None:
            op.state = ctx.entry
        ctx.pre.ops.append(op)
        ctx.where[op] = ctx.pre
        ctx.made[mkey] = op
    else:
        ctx.repl[op] = first_m
    ctx.used_nc_hoist = True
    ctx.changed = True
    return True


def _h_read_global(ctx: HoistLoopCtx, op: ReadGlobal) -> bool:
    if not (ctx.heap_hoist_ok and not ctx.has_dict_mut):
        return False

    if (fused := find_fused_unbox(ctx.cur_blk, ctx.cur_idx, op, ctx.order)) is not None:
        u_op, cl_op, sops = fused
        if (
                (ctx.doms_all_be or global_is_compact_prim(op, u_op)) and
                (ctx.is_for_iter_loop or not feeds_loop_exit(u_op, ctx.body))
        ):
            fkey: tuple[ta.Any, ...] = ('global_unbox', id(op.globals), id(op.builtins), op.global_name, type(u_op))
            return ctx.hoist_fused_unbox(op, u_op, cl_op, sops, fkey)

    if ctx.doms_all_be and (fb := find_fused_bool(ctx.cur_blk, ctx.cur_idx, op, ctx.order)) is not None:
        b_op, cl_b = fb
        if ctx.is_for_iter_loop or not feeds_loop_exit(b_op, ctx.body):
            return ctx.hoist_fused_bool(
                op,
                b_op,
                cl_b,
                ('global_bool', id(op.globals), id(op.builtins), op.global_name),
            )

    if (
            ctx.doms_all_be and
            ctx.exits_ok and
            (ref_kill := can_hoist_owned_load_field(
                ctx.cur_blk,
                ctx.cur_idx,
                op,
                ctx.body,
                ctx.order,
                ctx.idom,
                ctx.back_edge_blks,
            )) is not None
    ):
        ctx.hoist_owned_ref(op, ('global_ref', id(op.globals), id(op.builtins), op.global_name), ref_kill)
        return True

    return False


def _h_dict_read(ctx: HoistLoopCtx, op: DictItem | DictGet) -> bool:
    if not (ctx.doms_all_be and (op.frozen or (ctx.heap_hoist_ok and not ctx.has_dict_mut))):
        return False

    d_arg, k_arg = op.args[0], op.args[1]
    gt_d = ctx.guarded_types.get(d_arg)
    def_ok = isinstance(op, DictItem) or ctx.is_invariant(op.args[2])
    d_type_ok = (
        ctx.imm_types.get(d_arg) is frozendict
        if op.frozen else
        (gt_d is not None and gt_d[0] is dict and d_arg not in ctx.skipped_guard_types)
    )
    if not (
            (not isinstance(op, DictItem) or op.landing is None) and
            ctx.is_invariant(d_arg) and
            ctx.is_invariant(k_arg) and
            d_type_ok and
            is_pure_dict_key(k_arg, op.key_type, ctx.imm_types) and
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

    if (fused := find_fused_unbox(ctx.cur_blk, ctx.cur_idx, op, ctx.order)) is not None:
        u_op, cl_op, sops = fused
        if ctx.is_for_iter_loop or not feeds_loop_exit(u_op, ctx.body):
            return ctx.hoist_fused_unbox(op, u_op, cl_op, sops, ('dict_unbox', d_base, type(u_op)), nc_needed=nc_flag)

    if (fb := find_fused_bool(ctx.cur_blk, ctx.cur_idx, op, ctx.order)) is not None:
        b_op, cl_b = fb
        if ctx.is_for_iter_loop or not feeds_loop_exit(b_op, ctx.body):
            return ctx.hoist_fused_bool(op, b_op, cl_b, ('dict_bool', d_base), nc_needed=nc_flag)

    if (
            ctx.nc_ok and
            ctx.exits_ok and
            (ref_kill := can_hoist_owned_load_field(
                ctx.cur_blk,
                ctx.cur_idx,
                op,
                ctx.body,
                ctx.order,
                ctx.idom,
                ctx.back_edge_blks,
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
    if ctx.doms_all_be and not getattr(op, 'maybe_null', False) and ctx.is_invariant(op.args[0]):
        return ctx.hoist_single(op, (type(op), op.args[0]))
    return False


def _h_guard_is(ctx: HoistLoopCtx, op: GuardIs) -> bool:
    if ctx.doms_all_be and ctx.is_invariant(op.args[0]):
        return ctx.hoist_single(op, (GuardIs, op.args[0], id(op.obj)))
    return False


def _h_guard_cfunction(ctx: HoistLoopCtx, op: GuardCFunction) -> bool:
    arg = op.args[0]
    if ctx.doms_all_be and ctx.is_invariant(arg) and arg in ctx.non_null:
        return ctx.hoist_single(op, (GuardCFunction, arg, id(op.func)))
    return False


def _h_guard_type(ctx: HoistLoopCtx, op: GuardType) -> bool:
    arg = op.args[0]
    base = ctx.invariant_base(arg)
    if ctx.doms_all_be and op.cls in IMMUTABLE_TYPES:
        if base is not None and base in ctx.non_null:
            op.args[0] = base
            return ctx.hoist_single(op, (GuardType, base, id(op.cls), op.version))
    elif (
            ctx.frame_safe_ok and
            (
                (ctx.doms_all_be and (ctx.nc_ok or op.cls in IMMUTABLE_OB_TYPE_CLASSES)) or
                (ctx.nc_ok and base is not None and ctx.cond_gt_cands.get(base) == (op.cls, op.version))
            )
    ):
        prev_gt = ctx.guarded_types.get(base) if base is not None else None
        if (
                base is not None and
                base in ctx.non_null and
                (prev_gt is None or prev_gt == (op.cls, op.version))
        ):
            op.args[0] = base
            return ctx.hoist_single(op, (GuardType, base, id(op.cls), op.version), nc_needed=True)
        ctx.skipped_guard_types.add(arg)
        if base is not None:
            ctx.skipped_guard_types.add(base)
        return False

    if ctx.guarded_types.get(arg) != (op.cls, op.version):
        ctx.skipped_guard_types.add(arg)
    if base is not None and ctx.guarded_types.get(base) != (op.cls, op.version):
        ctx.skipped_guard_types.add(base)
    return False


def _h_length(ctx: HoistLoopCtx, op: Length) -> bool:
    arg = op.args[0]
    if op.kind in IMMUTABLE_LEN_KINDS:
        if ctx.is_invariant(arg) and ctx.imm_types.get(arg) is op.kind:
            return ctx.hoist_single(op, (Length, arg, op.kind))
        return False

    if not (ctx.heap_hoist_ok and ctx.doms_all_be):
        return False

    gt_l = ctx.guarded_types.get(arg)
    type_ok = (
        ctx.imm_types.get(arg) is op.kind or
        (gt_l is not None and gt_l[0] is op.kind and arg not in ctx.skipped_guard_types)
    )
    if ctx.len_mut_ok(op.kind) and ctx.is_invariant(arg) and type_ok:
        if (
                isinstance(arg, LoadField) and
                arg.landing is None and
                not arg.cold_attr and
                not arg.keys_version and
                arg.valid_offset == 0 and
                not arg.has_default and
                (prev_len := ctx.pre_field_lens.get((strip_dup(arg.args[0]), arg.offset, op.kind))) is not None
        ):
            ctx.repl[op] = prev_len
            ctx.used_nc_hoist = True
            ctx.changed = True
            return True
        return ctx.hoist_single(op, (Length, arg, op.kind), nc_needed=True)

    return False


def _h_contains(ctx: HoistLoopCtx, op: Contains) -> bool:
    if not ctx.doms_all_be:
        return False

    needle, haystack = op.args[0], op.args[1]
    if not (ctx.is_invariant(needle) and ctx.is_invariant(haystack)):
        return False

    if op.kind is frozendict:
        if ctx.imm_types.get(haystack) is frozendict and is_pure_dict_key(needle, op.key_type, ctx.imm_types):
            return ctx.hoist_single(op, (Contains, frozendict, haystack, dict_hoist_key(needle), op.negate))
        return False

    if ctx.heap_hoist_ok and op.kind is dict and not ctx.has_dict_mut:
        gt_h = ctx.guarded_types.get(haystack)
        if (
                gt_h is not None and
                gt_h[0] is dict and
                haystack not in ctx.skipped_guard_types and
                is_pure_dict_key(needle, op.key_type, ctx.imm_types)
        ):
            return ctx.hoist_single(
                op,
                (Contains, dict, haystack, dict_hoist_key(needle), op.negate),
                nc_needed=True,
            )

    return False


def _h_int_to_float(ctx: HoistLoopCtx, op: IntToFloat) -> bool:
    if (not op.exact or ctx.doms_all_be) and ctx.is_invariant(op.args[0]):
        return ctx.hoist_single(op, (IntToFloat, op.exact, op.args[0]), needs_state=op.exact)
    return False


def _h_float_unary_pure(ctx: HoistLoopCtx, op: FloatNeg | FloatAbs) -> bool:
    if ctx.is_invariant(op.args[0]):
        return ctx.hoist_single(op, (type(op), op.args[0]), needs_state=False)
    return False


def _h_float_unary_checked(ctx: HoistLoopCtx, op: FloatSqrt | FloatToInt) -> bool:
    if ctx.doms_all_be and ctx.is_invariant(op.args[0]):
        return ctx.hoist_single(op, (type(op), op.args[0]))
    return False


def _h_float_trig(ctx: HoistLoopCtx, op: FloatTrig) -> bool:
    if ctx.doms_all_be and ctx.is_invariant(op.args[0]):
        return ctx.hoist_single(op, (FloatTrig, op.op, op.args[0]))
    return False


def _h_compare(ctx: HoistLoopCtx, op: IntCompare | FloatCompare) -> bool:
    a0, a1 = op.args
    if ctx.is_invariant(a0) and ctx.is_invariant(a1):
        return ctx.hoist_single(op, (type(op), op.cond, a0, a1), needs_state=False)
    return False


def _h_float_binary(ctx: HoistLoopCtx, op: FloatBinary) -> bool:
    if op.op in HOIST_FLOAT_BINOPS:
        a0, a1 = op.args
        if ctx.is_invariant(a0) and ctx.is_invariant(a1):
            return ctx.hoist_single(op, (FloatBinary, op.op, a0, a1), needs_state=op.state is not None)
    return False


def _h_int_binary(ctx: HoistLoopCtx, op: IntBinary) -> bool:
    if ctx.doms_all_be and op.op in HOIST_INT_BINOPS:
        a0, a1 = op.args
        if ctx.is_invariant(a0) and ctx.is_invariant(a1):
            return ctx.hoist_single(op, (IntBinary, op.op, a0, a1), needs_state=op.state is not None)
    return False


def _h_array_buf(ctx: HoistLoopCtx, op: ArrayBuf) -> bool:
    if not (ctx.frame_safe_ok and ctx.doms_all_be):
        return False
    is_ba_buf = op.typecode == 'ba'
    mut_ok_b = (ctx.nc_ok and not ctx.has_call_c) if is_ba_buf else (not ctx.has_array_mut)
    want_cls: type = bytearray if is_ba_buf else array.array
    arg = op.args[0]
    gt_info = ctx.guarded_types.get(arg)
    is_arr = op.check_type or (gt_info is not None and gt_info[0] is want_cls) or arg.type is want_cls
    if (
            mut_ok_b and
            ctx.is_invariant(arg) and
            is_arr and
            (ctx.nc_ok or (not is_ba_buf and is_local_nonescaping_array(arg, ctx.order, ctx.body, ctx.graph.argcount)))
    ):
        return ctx.hoist_single(op, (ArrayBuf, arg, op.typecode, op.fmt), needs_state=False, nc_needed=True)
    return False


def _h_array_len(ctx: HoistLoopCtx, op: ArrayLen) -> bool:
    if not (ctx.frame_safe_ok and ctx.doms_all_be):
        return False
    buf = op.args[1]
    is_ba_len = isinstance(buf, ArrayBuf) and buf.typecode == 'ba'
    mut_ok_l = (ctx.nc_ok and not ctx.has_call_c) if is_ba_len else (not ctx.has_array_mut)
    want_cls_l: type = bytearray if is_ba_len else array.array
    arg = op.args[0]
    gt_info = ctx.guarded_types.get(arg)
    is_arr = (
        (isinstance(buf, ArrayBuf) and buf.check_type) or
        (gt_info is not None and gt_info[0] is want_cls_l) or
        arg.type is want_cls_l
    )
    if (
            mut_ok_l and
            ctx.is_invariant(arg) and
            ctx.is_invariant(buf) and
            is_arr and
            (ctx.nc_ok or (not is_ba_len and is_local_nonescaping_array(arg, ctx.order, ctx.body, ctx.graph.argcount)))
    ):
        return ctx.hoist_single(op, (ArrayLen, arg, buf), needs_state=False, nc_needed=True)
    return False


def _h_guard_function(ctx: HoistLoopCtx, op: GuardFunction) -> bool:
    if not ctx.nc_ok:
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
    if ctx.nc_ok and ctx.is_invariant(arg) and arg in ctx.non_null:
        return ctx.hoist_single(op, (GuardClassVersion, arg, op.version), nc_needed=True)
    return False


def _h_guard_global(ctx: HoistLoopCtx, op: GuardGlobal) -> bool:
    if ctx.nc_ok and not ctx.has_dict_mut and (
            ctx.heap_hoist_ok or
            type(op.obj) in (type, types.FunctionType, types.BuiltinFunctionType, types.ModuleType)
    ):
        return ctx.hoist_single(
            op,
            (GuardGlobal, id(op.globals), id(op.builtins), op.global_name, id(op.obj)),
            nc_needed=True,
        )
    return False


def _h_guard_cell(ctx: HoistLoopCtx, op: GuardCell) -> bool:
    if (
            ctx.nc_ok and
            not ctx.has_delete_field and
            CELL_REF not in ctx.stored_offsets and
            (
                ctx.heap_hoist_ok or
                type(op.obj) in (type, types.FunctionType, types.BuiltinFunctionType, types.ModuleType)
            ) and
            (ctx.doms_all_be or type(op.obj) in (type, types.FunctionType, types.BuiltinFunctionType))
    ):
        return ctx.hoist_single(op, (GuardCell, id(op.cell), id(op.obj)), nc_needed=True)
    return False


def _h_guard_version_set(ctx: HoistLoopCtx, op: GuardVersionSet) -> bool:
    arg = op.args[0]
    if ctx.nc_ok and ctx.doms_all_be and ctx.is_invariant(arg) and arg in ctx.non_null:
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
    ctx.skipped_guard_types.add(arg)
    return False


def _h_guard_unshadowed(ctx: HoistLoopCtx, op: GuardUnshadowed) -> bool:
    if not (ctx.nc_ok and ctx.doms_all_be and not ctx.has_delete_field):
        return False
    arg = op.args[0]
    gt_info = ctx.guarded_types.get(arg)
    if (
            ctx.is_invariant(arg) and
            gt_info is not None and
            gt_info[0] is op.cls and
            arg not in ctx.skipped_guard_types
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
    if not (ctx.nc_ok and ctx.doms_all_be and not ctx.has_delete_field):
        return False
    arg = op.args[0]
    if ctx.is_invariant(arg) and arg in ctx.guarded_types and arg not in ctx.skipped_guard_types:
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
