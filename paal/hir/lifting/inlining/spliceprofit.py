"""Post-splice profitability checks, dunder exit validation, and pure-leaf resumed-block elimination."""
import itertools
import typing as ta

from ....bytecode.decoding import DecodedCode
from ....bytecode.decoding import DecodedInstr
from ....utils import check
from ....utils import dataclasses as dc
from ...ir import ops as _ops
from ...ir.graphs import Block
from ...ir.graphs import Branch
from ...ir.graphs import ForIter
from ...ir.graphs import Leave
from ...ir.graphs import Raise
from ...ir.ops import BackEdge
from ...ir.ops import Call
from ...ir.ops import CallBound
from ...ir.ops import CallKnown
from ...ir.ops import Close
from ...ir.ops import Compare
from ...ir.ops import Const
from ...ir.ops import ConstInt
from ...ir.ops import Generic
from ...ir.ops import IntCompare
from ...ir.ops import Leaf
from ...ir.ops import Length
from ...ir.ops import PolyEq
from ...ir.ops import UnboxInt
from ...ir.reps import Rep
from ...ir.states import FrameState
from ...ir.values import Value
from ..capabilities.graphemit import GraphEmitter
from ..capabilities.inliningstate import InliningState
from ..capabilities.inliningstate import SpliceBudget
from ..capabilities.policy import CompilePolicy
from ..tracking import Entry
from ..tracking import Inline
from ..tracking import NotInlinedError
from .common import BOOKKEEPING_INLINE_OPS
from .common import ESCAPING_CALLOUT_OPS
from .common import PEA_ELIDABLE_OPS
from .common import PURE_LEAF_ABORT_OPS
from .common import PURE_LOCAL_CONTAINER_OPS
from .common import SPECULATED
from .common import Exit


##


def _check_pure_leaf_op(
        op: _ops.Op,
        local_allocs: set[Value],
        written_slots: set[tuple[Value, int]],
        ext_mut_ops: set[_ops.Op],
        ctor_inst: Value | None,
) -> bool:
    if isinstance(op, BackEdge):
        return False

    if isinstance(op, _ops.AllocInstance):
        cls_a = op.cls
        if cls_a.__weakrefoffset__ != 0 or any('__del__' in base.__dict__ for base in cls_a.__mro__):
            return False
        local_allocs.add(op)
        return True

    if isinstance(op, _ops.CallRecord) and op.pure:
        cls_r = op.type
        if (
            cls_r is None or
            cls_r.__weakrefoffset__ != 0 or
            any('__del__' in base.__dict__ for base in cls_r.__mro__)
        ):
            return False
        local_allocs.add(op)
        return True

    if isinstance(op, PURE_LOCAL_CONTAINER_OPS) and op.state is None:
        local_allocs.add(op)
        return True

    if isinstance(op, (_ops.ByteArrayNew, _ops.BytesNew)):
        local_allocs.add(op)
        return True

    if isinstance(op, _ops.StoreField) and op.slot:
        if op.args[0] in local_allocs:
            if op.args[1] in local_allocs or (op.args[0], op.offset) in written_slots:
                return False
            written_slots.add((op.args[0], op.offset))
            return True
        if op.keeps and op.args[1] not in local_allocs and ctor_inst is None:
            ext_mut_ops.add(op)
            return True
        return False

    if isinstance(op, _ops.ListAppend) and op.args[0] in local_allocs and op.args[1] not in local_allocs:
        return True

    if isinstance(op, (_ops.StoreArrayInt, _ops.StoreArrayDouble, _ops.StructPackInto)):
        if ctor_inst is not None:
            return False
        ext_mut_ops.add(op)
        return True

    if isinstance(op, _ops.StoreMember):
        if op.args[0] not in local_allocs:
            if ctor_inst is not None:
                return False
            ext_mut_ops.add(op)
        return True

    return (
        isinstance(op, PURE_LEAF_ABORT_OPS) or
        (
            isinstance(op, _ops.LoadField) and
            op.landing is None and
            not op.cold_attr and
            not op.keys_version
        ) or
        (isinstance(op, _ops.Item) and op.landing is None) or
        (isinstance(op, _ops.Length) and op.kind is not None)
    )


def _has_post_mutation_exit(blocks: list[Block], ext_mut_ops: set[_ops.Op]) -> bool:
    """
    Atomic-on-deopt primitive stores validate bounds and range BEFORE writing memory, so aborting to the caller call
    is sound iff each path executes at most one such store and zero deopting ops/leaves can follow it.
    """

    blk_set = set(blocks)
    mutated_in: set[Block] = set()
    changed = True
    while changed:
        changed = False
        for b in blocks:
            mutated = b in mutated_in
            for op in b.ops:
                if mutated:
                    if op in ext_mut_ops or op.state is not None:
                        return True
                elif op in ext_mut_ops:
                    mutated = True

            term = b.term
            if mutated:
                if isinstance(term, (Leave, Raise, ForIter)):
                    return True
                if term is not None:
                    for succ in term.successors():
                        if succ in blk_set and succ not in mutated_in:
                            mutated_in.add(succ)
                            changed = True

    return False


def try_drop_pure_leaf_resumed(
        graph: GraphEmitter,
        resumed_at: Block,
        live_instrs: int,
        eff_ops: int,
        decoded: DecodedCode,
        exits: ta.Sequence[Exit],
        ctx: Inline,
        ctor_inst: Value | None,
        only_raises_blks: set[Block],
) -> None:
    """
    For tiny pure leaf/constructor splices (zero side effects, zero exception handlers, zero call-outs, zero
    loops/speculative cold branches), convert any pure guard/read/arith/fresh-alloc `op.state` and non-speculative
    `only_raises` `Leave.state` from a `CalleeFrame` resume into a direct caller-side abort (`callee=None`,
    preserving `state.drops`). When all references to `resumed_at` are stripped, the caller omits the entire
    `Resumed` block, `CheckBreaker`, `ran_python_at` type-fact barrier, and join-block overhead.
    """

    if (live_instrs > 96 and eff_ops > 64) or ctx.quiet or ctx.counting:
        return
    if any(i.handler is not None for i in decoded.instrs):
        return
    if any(w.held.ran_python or w.held.callouts > 0 for w in exits):
        return

    local_allocs: set[Value] = set()
    if ctor_inst is not None:
        if not isinstance(ctor_inst, _ops.AllocInstance):
            return
        cls_c = ctor_inst.cls
        if cls_c.__weakrefoffset__ != 0 or any('__del__' in base.__dict__ for base in cls_c.__mro__):
            return
        local_allocs.add(ctor_inst)

    written_slots: set[tuple[Value, int]] = set()
    ext_mut_ops: set[_ops.Op] = set()
    to_strip_ops: list[_ops.Op] = []
    to_strip_leaves: list[Leave] = []
    blocks = graph.graph.blocks[resumed_at.number:]

    for b in blocks:
        for op in b.ops:
            if not _check_pure_leaf_op(op, local_allocs, written_slots, ext_mut_ops, ctor_inst):
                return
            st = op.state
            if st is not None and st.callee is not None and st.callee.resumed is resumed_at:
                if any(
                    cf.done or
                    (
                        cf.ctor_inst is not None and
                        (cf.ctor_inst not in local_allocs or cf.ctor_inst not in st.drops)
                    )
                    for cf in st.callee.chain()
                ):
                    return
                to_strip_ops.append(op)

        term = b.term
        if isinstance(term, Raise):
            return

        if isinstance(term, ForIter):
            tst = term.state
            if tst is not None and tst.callee is not None and tst.callee.resumed is resumed_at:
                return

        elif isinstance(term, Leave):
            tst = term.state
            if tst is not None and tst.callee is not None and tst.callee.resumed is resumed_at:
                if b not in only_raises_blks:
                    return
                if any(
                    cf.done or
                    (
                        cf.ctor_inst is not None and
                        (cf.ctor_inst not in local_allocs or cf.ctor_inst not in tst.drops)
                    )
                    for cf in tst.callee.chain()
                ):
                    return
                to_strip_leaves.append(term)

    if ext_mut_ops and _has_post_mutation_exit(blocks, ext_mut_ops):
        return

    for op in to_strip_ops:
        st = check.not_none(op.state)
        op.state = FrameState(st.instr, st.stack, st.pending, st.live, st.drops, None)
    for lv in to_strip_leaves:
        st = check.not_none(lv.state)
        lv.state = FrameState(st.instr, st.stack, st.pending, st.live, st.drops, None)


##


def check_forbid_not_implemented(
        graph: GraphEmitter,
        instr: DecodedInstr,
        exits: list[Exit],
        blocks_mark: int,
) -> None:
    if any(w.held.ran_python or w.held.done for w in exits) or any(
        (
            isinstance(b.term, Leave) and
            b.term.state is not None and
            b.term.state.callee is not None and
            b.term.state.callee.done
        ) or any(
            op.state is not None and op.state.callee is not None and op.state.callee.done
            for op in b.ops
        )
        for b in graph.graph.blocks[blocks_mark:]
    ):
        raise NotInlinedError('dunder binop ran python / done leave')

    require_bool = (
        (instr.opinfo.name == 'COMPARE_OP' and bool(instr.oparg & 16)) or
        instr.opinfo.name == 'CONTAINS_OP'
    )
    for way in exits:
        val = way.result.value
        if val.rep is Rep.BOOL:
            continue

        if require_bool:
            if isinstance(val, Const) and type(val.obj) is bool:
                continue
            vtype_b = val.type
            if vtype_b is None:
                tf_b = way.state.types.get(val)
                if tf_b is not None:
                    vtype_b = tf_b.cls
            if vtype_b is not bool:
                raise NotInlinedError('dunder compare may return non-bool')
            continue

        if val.rep in (Rep.INT, Rep.FLOAT):
            continue
        if isinstance(val, Const) and val.obj is not NotImplemented:
            continue

        vtype = val.type
        if vtype is None:
            tf = way.state.types.get(val)
            if tf is not None:
                vtype = tf.cls
        if vtype is None or vtype is type(NotImplemented):
            raise NotInlinedError('dunder binop may return NotImplemented')


def enforce_nonneg_int_exits(
        graph: GraphEmitter,
        exits: list[Exit],
        blocks_mark: int,
        call_state: FrameState,
) -> None:
    has_side_effect = (
        any(w.held.ran_python or w.held.done for w in exits) or
        any(
            isinstance(b.term, Leave) and
            b.term.state is not None and
            b.term.state.callee is not None and
            b.term.state.callee.done
            for b in graph.graph.blocks[blocks_mark:]
        )
    )
    saved_cur = graph.cur
    try:
        for wi, way in enumerate(exits):
            val = way.result.value
            if isinstance(val, Length):
                continue

            if isinstance(val, ConstInt):
                if val.value < 0:
                    raise NotInlinedError('dunder __len__ returns negative int')
                continue

            if isinstance(val, Const):
                if type(val.obj) is int and 0 <= val.obj < (1 << 59) and not way.result.owned:
                    graph.cur = way.block
                    ci = graph.emit_at(ConstInt(value=val.obj))
                    exits[wi] = Exit(way.block, way.state, way.held, Entry(ci))
                    continue
                raise NotInlinedError('dunder __len__ returns invalid const')

            if has_side_effect:
                raise NotInlinedError('side-effecting __len__ needs nonneg check')

            way_leftovers = tuple(
                v
                for v in (
                    *way.held.deferred,
                    *(way.state.locals[i] for i in sorted(way.held.owned_locals)),
                )
                if isinstance(v, Value) and v.rep is Rep.REF
            )
            graph.cur = way.block
            if val.rep is Rep.REF:
                pre_drops = (
                    *call_state.drops,
                    *way_leftovers,
                    *((val,) if way.result.owned else ()),
                )
                unboxed = graph.emit_at(UnboxInt(
                    args=[val],
                    state=dc.replace(call_state, drops=pre_drops),
                ))
                if way.result.owned:
                    graph.emit_at(Close(args=[val]))
                int_val: Value = unboxed
            elif val.rep is Rep.INT:
                int_val = val
            else:
                raise NotInlinedError('dunder __len__ returns non-int')

            zero = graph.emit_at(ConstInt(value=0))
            is_neg = graph.emit_at(IntCompare(cond='lt', args=[int_val, zero]))
            bail_blk = graph.graph.new_block('len_neg')
            ok_blk = graph.graph.new_block('len_ok')
            bail_blk.preds = [way.block]
            ok_blk.preds = [way.block]
            bail_blk.loop = ok_blk.loop = way.block.loop
            bail_blk.term = Leave(
                state=dc.replace(call_state, drops=(*call_state.drops, *way_leftovers)),
            )
            way.block.term = Branch(cond=is_neg, then=bail_blk, orelse=ok_blk)
            exits[wi] = Exit(ok_blk, way.state, way.held, Entry(int_val))
    finally:
        graph.cur = saved_cur


def check_unprofiled_callee(
        graph: GraphEmitter,
        body_cur: Block,
        body_ops_mark: int,
        body_blocks_mark: int,
) -> None:
    """
    Callee has not profiled yet: if lifting with `EmptyProfile` left any speculative Leave trap, unspecialized loop,
    or generic op that a profile could specialize, abort the splice and hold back so the real call stays alive to
    profile and optimize the callee (which then wakes this caller).
    """

    spliced_blocks = graph.graph.blocks[body_blocks_mark:]
    if any(
        (
            isinstance(term, Leave) and
            term.state is not None and
            term.state.callee is not None and
            term.state.callee.instr.opinfo.name in SPECULATED
        ) or
        (isinstance(term, ForIter) and not term.kind)
        for term in (b.term for b in itertools.chain((body_cur,), spliced_blocks))
    ) or any(
        (isinstance(op, (Leaf, Generic)) and op.instr.opinfo.name in SPECULATED) or
        isinstance(op, (Compare, PolyEq)) or
        (type(op) is Call and not op.vectorcall)
        for op in itertools.chain(
            body_cur.ops[body_ops_mark:],
            *(b.ops for b in spliced_blocks),
        )
    ):
        raise NotInlinedError('unprofiled callee needs profile')


def check_splice_budget(
        graph: GraphEmitter,
        policy: CompilePolicy,
        inlining_state: InliningState,
        outer_inline: Inline | None,
        exits: list[Exit],
        blocks_mark: int,
        *,
        instr_offset: int,
        loop_depth: int,
        cond_depth: int,
        live_instrs: int,
        virtual_arg_roots: set[Value],
        has_varargs: bool,
        has_varkw: bool,
        is_await_coro: bool,
        cfg_loop_callouts: int,
        cfg_mono: bool,
) -> tuple[int, int, int]:
    budget: SpliceBudget = inlining_state.budget
    spliced_all_ops = [op for b in graph.graph.blocks[blocks_mark:] for op in b.ops]
    lifted_ops = len(spliced_all_ops)
    eff_ops = sum(1 for op in spliced_all_ops if not isinstance(op, BOOKKEEPING_INLINE_OPS))
    has_virtual_arg = bool(virtual_arg_roots)

    pea_eff_ops = eff_ops
    virt_aliases: set[Value] = set()
    if has_virtual_arg:
        virt_aliases = set(virtual_arg_roots)
        for op in spliced_all_ops:
            if isinstance(op, _ops.Dup) and op.args[0] in virt_aliases:
                virt_aliases.add(op)

        pea_eff_ops = sum(
            1
            for op in spliced_all_ops
            if (
                not isinstance(op, BOOKKEEPING_INLINE_OPS) and
                not (
                    isinstance(op, PEA_ELIDABLE_OPS) and
                    (
                        (isinstance(op, _ops.Contains) and len(op.args) >= 2 and op.args[1] in virt_aliases) or
                        (not isinstance(op, _ops.Contains) and bool(op.args) and op.args[0] in virt_aliases)
                    )
                )
            )
        )

    cfg = policy.inlining
    compact_caller = inlining_state.caller_instrs <= cfg.nested_loop_caller_max_instrs
    if has_virtual_arg:
        soft_lifted_cap = cfg.max_inline_lifted_ops_virtual
    elif outer_inline is None and cfg.enable_value_ranking and loop_depth >= 2 and compact_caller:
        soft_lifted_cap = cfg.max_inline_lifted_ops_nested_loop
    elif outer_inline is None and cfg.enable_value_ranking and loop_depth >= 1:
        soft_lifted_cap = cfg.max_inline_lifted_ops_loop
    else:
        soft_lifted_cap = cfg.max_inline_lifted_ops

    soft_ops_val = pea_eff_ops if has_virtual_arg else lifted_ops
    if live_instrs > cfg.max_inline_soft_instrs and soft_ops_val > soft_lifted_cap:
        raise NotInlinedError('body too large after folding')

    if outer_inline is not None:
        if cfg_loop_callouts > cfg.max_loop_callouts:
            raise NotInlinedError('nested loop call-outs')
        if max(w.held.callouts for w in exits) > cfg.max_conditional_callouts:
            raise NotInlinedError('nested too many call-outs')
        return lifted_ops, eff_ops, pea_eff_ops

    max_co = max(w.held.callouts for w in exits)
    callee_has_loop = any(isinstance(op, BackEdge) for op in spliced_all_ops)
    callee_mutates_fields = any(
        isinstance(op, (_ops.StoreField, _ops.StoreMember, _ops.DeleteField))
        for op in spliced_all_ops
    )
    if (
        live_instrs > cfg.max_inline_instrs and
        not has_virtual_arg and
        not (has_varargs or has_varkw) and
        (callee_has_loop or max_co > 0 or callee_mutates_fields)
    ):
        raise NotInlinedError('widened loop splice has loops, call-outs, or field mutations')

    op_budget = cfg.max_total_spliced_ops_loop if graph.cur.loop else cfg.max_total_spliced_ops_straight
    if has_virtual_arg and pea_eff_ops <= cfg.virtual_arg_budget_max_eff_ops:
        op_budget += (
            cfg.virtual_arg_budget_bonus_loop
            if graph.cur.loop else
            cfg.virtual_arg_budget_bonus_straight
        )

    is_tiny = (
        live_instrs <= cfg.tiny_inline_instrs or
        lifted_ops <= cfg.tiny_inline_lifted_ops or
        eff_ops <= cfg.tiny_inline_eff_ops
    )
    if not is_tiny:
        reserved_higher = (
            inlining_state.reserved_for_higher(instr_offset, loop_depth, cond_depth, has_virtual_arg, lifted_ops)
            if cfg.enable_value_ranking else
            0
        )
        if reserved_higher > 0:
            if loop_depth > 0:
                eff_limit = max(0, op_budget - reserved_higher)
            else:
                pool = cfg.max_total_spliced_ops_loop if inlining_state.caller_has_loop else op_budget
                eff_limit = min(op_budget, max(0, pool - reserved_higher))
            if budget.ops + lifted_ops > eff_limit:
                raise NotInlinedError('caller splice budget reserved for higher-value site')
        elif budget.ops >= op_budget:
            raise NotInlinedError('caller splice budget exceeded')

    max_uncond, max_mono, max_cond, max_loop, max_varargs = policy.inlining_limits()
    if is_await_coro and any(w.held.ran_python or w.held.done or w.held.callouts > 0 for w in exits):
        raise NotInlinedError('await coro not pure')
    if policy.observed and any(w.held.ran_python for w in exits):
        raise NotInlinedError('observed')
    if cfg_loop_callouts > max_loop:
        raise NotInlinedError('loop call-outs')
    if cfg_loop_callouts > 0 and any(
        type(op) is Call and not op.vectorcall
        for b in graph.graph.blocks[blocks_mark:]
        if b.loop
        for op in b.ops
    ):
        raise NotInlinedError('unspecialized call inside spliced loop')

    if max_co > 0:
        any_mono = cfg_mono or any(w.held.monomorphized for w in exits)
        varargs_wrapper = (has_varargs or has_varkw) and lifted_ops <= max_varargs
        if all(w.held.callouts > 0 for w in exits):
            has_unspec_call = any(type(op) is Call and not op.vectorcall for op in spliced_all_ops)
            mono_ok = any_mono and not has_unspec_call
            fl_calls = [op for op in spliced_all_ops if isinstance(op, (CallKnown, CallBound))]
            fl_wrapper = (
                max_co == 1 and
                lifted_ops <= 20 and
                not has_unspec_call and
                bool(fl_calls) and
                all(policy.is_state_frameless(op.state_addr) for op in fl_calls)
            )
            pea_non_escaping_wrapper = (
                has_virtual_arg and
                not callee_has_loop and
                max_co == 1 and
                pea_eff_ops <= cfg.virtual_arg_callout_max_eff_ops and
                not has_unspec_call and
                not any(
                    isinstance(op, ESCAPING_CALLOUT_OPS) and
                    any(a in virt_aliases for a in op.args)
                    for op in spliced_all_ops
                )
            )
            limit = max(
                max_uncond,
                max_mono if mono_ok else 0,
                1 if (varargs_wrapper or fl_wrapper or pea_non_escaping_wrapper) else 0,
            )
            if max_co > limit:
                raise NotInlinedError('unconditional call-outs')
        elif max_co > max_cond:
            raise NotInlinedError('too many call-outs')

    return lifted_ops, eff_ops, pea_eff_ops
