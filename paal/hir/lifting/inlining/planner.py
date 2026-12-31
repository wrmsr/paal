"""
Pre-lift value-ranked splice planner and post-lift exact retraction (`#5`).

Decouples PAAL's single-pass lifter from lexical-order greedy budget consumption:
1. Before lifting, computes exact natural-loop nesting depth and conditional-branch nesting depth for every block in
   the caller's decoded CFG, estimates candidate callee sizes, ranks sites by `(loop_depth, -cond_depth,
   is_virtual_or_ctor, -est_ops)`, and reserves budget for higher-priority sites so pre-loop or cold-branch calls
   cannot starve hot inner loops.
2. After lifting, checks rare overflow conditions (e.g. a frameless-eligible function whose spliced blocks pushed it
   past `FRAMELESS_MAX_BLOCKS`, or extreme nested/PIC spliced-op overshoot) and selects the minimal lowest-ranked
   outer splice offsets to retract in a single bounded re-lift.
"""
import sys
import types
import typing as ta

from ....bytecode.decoding import Block as DecodedBlock
from ....bytecode.decoding import DecodedCode
from ....bytecode.decoding import UnsupportedError
from ....bytecode.decoding import decode
from ...ir.graphs import Graph
from ...ir.graphs import SplicedSiteRecord
from ...profiling.kinds.callees import Callees
from ...profiling.kinds.receivers import Receivers
from ...profiling.profile import EmptyProfile
from ...profiling.profile import Profile
from ..capabilities.constants import _COMPARE
from ..capabilities.constants import _DUNDER_BINOPS
from ..capabilities.constants import _DUNDER_COMPARES
from ..capabilities.inliningstate import InliningConfig
from ..capabilities.inliningstate import InliningState
from ..capabilities.inliningstate import SpliceSitePlan
from ..plans import CallPlans
from ..plans import plan_dunder_method
from ..plans import plan_property
from .common import is_plain_code
from .splicecfg import body_of
from .splicecfg import only_raises


##


def compute_block_depths(
        order: ta.Sequence[DecodedBlock],
        by_label: ta.Mapping[str, DecodedBlock],
) -> tuple[dict[str, int], dict[str, int]]:
    """
    Compute `(block_loop_depth, block_cond_depth)` for every reachable block in `order`.

    - `loop_depth`: number of distinct enclosing natural loops (deduplicated by loop header offset so multiple
      `continue` backedges to the same header count once).
    - `cond_depth`: number of enclosing forward multi-successor branch spans within the same or outer scope, plus
      a cold penalty (`+4`) for blocks whose every path raises (`only_raises`).
    """

    header_max_back: dict[int, int] = {}
    for blk in order:
        for ins in blk.instrs:
            tgt = ins.target
            if tgt is not None and tgt <= ins.offset:
                prev = header_max_back.get(tgt)
                if prev is None or ins.offset > prev:
                    header_max_back[tgt] = ins.offset

    loop_spans = tuple(header_max_back.items())

    # Forward conditional spans `(branch_offset, max_forward_succ_offset)` for multi-successor non-loop branches.
    cond_spans: list[tuple[int, int]] = []
    for blk in order:
        tail = blk.instrs[-1]
        if len(blk.successors) > 1 and tail.opinfo.control != 'for_iter':
            tail_off = tail.offset
            max_fwd = -1
            for s_lbl in blk.successors:
                s_blk = by_label.get(s_lbl)
                if s_blk is not None and s_blk.offset > tail_off and s_blk.offset > max_fwd:
                    max_fwd = s_blk.offset
            if max_fwd > tail_off:
                cond_spans.append((tail_off, max_fwd))

    loop_depths: dict[str, int] = {}
    cond_depths: dict[str, int] = {}
    for blk in order:
        off = blk.offset
        loop_depths[blk.label] = sum(1 for lo, hi in loop_spans if lo <= off <= hi)
        cd = sum(1 for lo, hi in cond_spans if lo < off < hi)
        if only_raises(by_label, blk):
            cd += 4
        cond_depths[blk.label] = cd

    return loop_depths, cond_depths


def _resolve_candidate_callee(
        code: types.CodeType,
        instr_name: str,
        instr_oparg: int,
        instr_offset: int,
        profile: Profile,
        call_plans: CallPlans,
) -> tuple[types.CodeType | None, bool]:
    """Return `(callee_code, is_virtual_or_ctor)` for a candidate outer splice site, or `(None, False)`."""

    if instr_name in ('CALL', 'CALL_KW'):
        if (dunder := call_plans.dunder.get(instr_offset)) is not None:
            return dunder[2].__code__, False

        cal = profile.read(Callees, instr_offset)
        if cal is None:
            return None, False

        if cal.kind in ('function', 'bound') and cal.code is not None:
            return cal.code, False

        if cal.kind == 'class' and cal.cls is not None:
            for k in cal.cls.__mro__:
                init = k.__dict__.get('__init__')
                if init is not None:
                    if type(init) is types.FunctionType:
                        return init.__code__, True
                    return None, False
            return None, False

        return None, False

    if instr_name == 'LOAD_ATTR' and not (instr_oparg & 1):
        recv = profile.read(Receivers, instr_offset)
        if recv is not None and recv.one is not None:
            attr_name = sys.intern(code.co_names[instr_oparg >> 1])
            prop = plan_property(recv.one, attr_name)
            if prop is not None:
                return prop.getter.__code__, False
        return None, False

    if instr_name == 'BINARY_OP' and instr_oparg in _DUNDER_BINOPS:
        ot = profile.operand_types(instr_offset)
        if ot is not None and len(ot) == 2 and ot[0] is not None:
            dm = plan_dunder_method(ot[0], _DUNDER_BINOPS[instr_oparg])
            if dm is not None:
                return dm.func.__code__, False
        return None, False

    if instr_name == 'COMPARE_OP':
        cmp_op = _COMPARE.get(instr_oparg >> 5)
        dname = _DUNDER_COMPARES.get(cmp_op) if cmp_op is not None else None
        if dname is not None:
            ot = profile.operand_types(instr_offset)
            if ot is not None and len(ot) == 2 and ot[0] is not None:
                dm = plan_dunder_method(ot[0], dname)
                if dm is not None:
                    return dm.func.__code__, False
        return None, False

    return None, False


def _estimate_callee_live_instrs(
        callee_code: types.CodeType,
        max_instrs: int,
        state: InliningState,
        *,
        allow_instrumented: bool,
) -> int | None:
    cache_key = (callee_code, False)
    if cache_key in state.decoded_callees:
        decoded = state.decoded_callees[cache_key]
    else:
        try:
            decoded = decode(callee_code, refuse_instrumented=not allow_instrumented)
        except UnsupportedError:
            decoded = None
        state.decoded_callees[cache_key] = decoded

    if decoded is None:
        return None

    order = body_of(decoded, handlers=True, max_instrs=max_instrs)
    if order is None:
        return None

    by_lbl = {b.label: b for b in decoded.blocks}
    return sum(len(b.instrs) for b in order if not only_raises(by_lbl, b))


def plan_caller_splices(
        code: types.CodeType,
        decoded: DecodedCode,
        order: ta.Sequence[DecodedBlock],
        profile: Profile,
        call_plans: CallPlans,
        config: InliningConfig,
        state: InliningState,
        *,
        despecialized: ta.AbstractSet[int] = frozenset(),
        no_splice: ta.AbstractSet[int] = frozenset(),
        allow_instrumented: bool = False,
) -> None:
    """
    Populate `state` with exact block loop/branch depths and value-ranked splice reservations prior to lifting.

    Cost is O(len(order) + candidate_sites); decoded callee bodies are cached in `state.decoded_callees` so
    `_prepare_splice_plan` reuses them without decoding twice.
    """

    by_label = {b.label: b for b in decoded.blocks}
    loop_depths, cond_depths = compute_block_depths(order, by_label)

    caller_instrs = 0
    caller_has_loop = False
    for blk in order:
        ld = loop_depths[blk.label]
        cd = cond_depths[blk.label]
        if ld > 0:
            caller_has_loop = True
        caller_instrs += len(blk.instrs)
        for ins in blk.instrs:
            state.site_loop_depth[ins.offset] = ld
            state.site_cond_depth[ins.offset] = cd

    state.caller_instrs = caller_instrs
    state.caller_has_loop = caller_has_loop

    if isinstance(profile, EmptyProfile) and not call_plans.dunder:
        return

    skip = set(despecialized) | set(no_splice)
    compact_caller = caller_instrs <= config.nested_loop_caller_max_instrs

    # `(priority_key, offset, loop_depth, cond_depth, is_virtual_or_ctor, est_ops)`
    candidates: list[tuple[tuple[int, int, int, int], int, int, int, bool, int]] = []
    for blk in order:
        ld = loop_depths[blk.label]
        cd = cond_depths[blk.label]
        for ins in blk.instrs:
            off = ins.offset
            if off in skip:
                continue

            nm = ins.opinfo.name
            if nm not in ('CALL', 'CALL_KW', 'LOAD_ATTR', 'BINARY_OP', 'COMPARE_OP'):
                continue

            callee_code, is_virt = _resolve_candidate_callee(
                code,
                nm,
                ins.oparg,
                off,
                profile,
                call_plans,
            )
            if callee_code is None or callee_code is code or not is_plain_code(callee_code):
                continue

            if is_virt:
                cap = config.max_inline_instrs_virtual
                op_cap = config.max_inline_lifted_ops_virtual
            elif ld >= 2 and compact_caller:
                cap = config.max_inline_instrs_nested_loop
                op_cap = config.max_inline_lifted_ops_nested_loop
            elif ld >= 1:
                cap = config.max_inline_instrs_loop
                op_cap = config.max_inline_lifted_ops_loop
            else:
                cap = config.max_inline_instrs
                op_cap = config.max_inline_lifted_ops

            live = _estimate_callee_live_instrs(
                callee_code,
                cap,
                state,
                allow_instrumented=allow_instrumented,
            )
            if live is None:
                continue

            est_ops = min(op_cap, max(8, (live * 23) // 20))
            prio = (ld, -cd, 1 if is_virt else 0, -est_ops)
            candidates.append((prio, off, ld, cd, is_virt, est_ops))

    if len(candidates) < 2:
        return

    # Sort descending by value priority, breaking ties deterministically by lower bytecode offset.
    candidates.sort(key=lambda item: (item[0], -item[1]), reverse=True)

    total_pool = (
        config.max_total_spliced_ops_loop
        if caller_has_loop else
        config.max_total_spliced_ops_straight
    )
    reserved_so_far = 0
    for rank, (prio, off, ld, cd, is_virt, est_ops) in enumerate(candidates):
        site_pool = total_pool
        if is_virt:
            site_pool += (
                config.virtual_arg_budget_bonus_loop
                if ld > 0 else
                config.virtual_arg_budget_bonus_straight
            )
        if reserved_so_far + est_ops <= site_pool:
            res = est_ops
            reserved_so_far += res
        else:
            res = 0

        state.site_plans[off] = SpliceSitePlan(
            offset=off,
            loop_depth=ld,
            cond_depth=cd,
            is_virtual_or_ctor=is_virt,
            est_ops=est_ops,
            rank=rank,
            reserved_ops=res,
        )
        if res > 0:
            state.unvisited_reserved[off] = (prio, res)


##
# Post-lift exact retraction


def _retract_sort_key(rec: SplicedSiteRecord) -> tuple[int, int, int, int, int, int, int]:
    """Lowest value first: shallowest loop, deepest branch, non-PEA, fewest PEA savings, biggest bloat."""

    return (
        rec.loop_depth,
        -rec.cond_depth,
        1 if rec.has_virtual_arg else 0,
        rec.pea_saved_ops,
        -rec.lifted_blocks,
        -rec.lifted_ops,
        -rec.offset,
    )


def choose_retracted_splices(
        graph: Graph,
        config: InliningConfig,
        *,
        frameless_overflow_blocks: int = 0,
) -> frozenset[int]:
    """
    Choose the minimal set of lowest-ranked outer spliced call offsets to retract on a bounded re-lift.

    Triggered only in two rare cases (no-op on ~95%+ of compiles):
    1. Frameless block rescue: `frameless_overflow_blocks > 0` and retracting a prefix of lower-ranked splices
       (without sacrificing innermost `loop_depth >= 2` sites unless only depth >= 2 sites exist) brings the
       estimated reachable block count back within `FRAMELESS_MAX_BLOCKS`.
    2. Extreme spliced-op overshoot: nested splices or polymorphic PICs pushed total spliced ops past
       `overshoot_factor * target_budget` while lower-ranked sites exist.
    """

    records = graph.spliced_records
    if len(records) < 2:
        return frozenset()

    ordered = sorted(records, key=_retract_sort_key)

    if frameless_overflow_blocks > 0:
        saved = 0
        chosen: list[int] = []
        # Never retract the sole highest-ranked site if it is inside a hot nested loop (`loop_depth >= 2`).
        max_drop = len(ordered) - (1 if ordered[-1].loop_depth >= 2 else 0)
        for rec in ordered[:max_drop]:
            gain = max(0, rec.lifted_blocks - 1)
            if gain <= 0:
                continue
            chosen.append(rec.offset)
            saved += gain
            if saved >= frameless_overflow_blocks:
                return frozenset(chosen)

    has_loop = any(b.loop for b in graph.blocks)
    target = (
        config.max_total_spliced_ops_loop
        if has_loop else
        config.max_total_spliced_ops_straight
    )
    soft_max = (target * config.retract_overshoot_factor_num) // max(1, config.retract_overshoot_factor_den)
    total_ops = sum(r.lifted_ops for r in records)
    if total_ops > soft_max:
        chosen_ops: list[int] = []
        cur = total_ops
        # Always preserve at least the #1 highest-ranked splice.
        for rec in ordered[:-1]:
            chosen_ops.append(rec.offset)
            cur -= rec.lifted_ops
            if cur <= target:
                break
        if chosen_ops:
            return frozenset(chosen_ops)

    return frozenset()
