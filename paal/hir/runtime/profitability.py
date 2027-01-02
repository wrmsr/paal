"""
Breakeven profitability gating for HIR compilation (`#4`).

Two-stage cost model deciding whether compiling a function is expected to beat CPython 3.15's adaptive specializing
interpreter (and pay back compile time + `.text` / L1i footprint):

1. Stage 1 (`check_pre_tier1_profitability`): conservative bytecode-only triage before Tier-1 (`hir_first`). Only
   refuses loop-free `<module>` bodies, import/class-def setup glue, and oversized (`>= 96` instr) call-dominated
   dispatch wrappers that can never be spliced into callers or become frameless. Small/medium helpers always enter
   Tier-1 so they collect a `ProfileStore` for caller splicing and `[FL]`/`[UB]` direct calls.
2. Stage 2 (`evaluate_graph_profitability`): post-optimization HIR graph breakeven score run right after
   `build_graph` + `default_passes` and BEFORE `Lowerer` / `QBE` / `ASM` (saving ~70-85% of Tier-2 compile time and
   100% of permanent `optimized` code memory when refused). Protects `[FL]`/`[UB]` fast callees, positive-body
   loops, and callers waiting on uncompiled callees (`held_back` / `fl_wait_states`).
"""
import types
import typing as ta

from ... import _rt
from ..ir import ops as _ops
from ..ir.graphs import Block
from ..ir.graphs import ForIter
from ..ir.graphs import Graph
from ..ir.graphs import Leave
from ..ir.graphs import Raise
from ..ir.graphs import Send
from ..ir.graphs import Yield
from ..ir.graphs import dominates
from ..ir.graphs import dominators
from ..ir.ops import Call
from ..ir.ops import CallBound
from ..ir.ops import CallEx
from ..ir.ops import CallKnown
from ..ir.ops import Const
from ..ir.ops import IsInstance
from ..ir.ops import LoadField
from ..ir.ops import Op
from ..ir.ops import Resumed
from ..ir.ops import StoreField
from ..ir.optraits import VIRTUAL_LOOP_ITER_SET
from ..lowering.framelessplan import _dead_end_blocks
from ..lowering.framelessplan import can_frameless
from ..lowering.framelessplan import can_frameless_coro
from ..lowering.framelessplan import compute_unboxed_plan
from ..lowering.framelessplan import frameless_waiting_states
from .profitconfig import DEFAULT_PROFITABILITY_CONFIG
from .profitconfig import ProfitabilityConfig
from .profitconfig import ProfitabilityVerdict


##
# Stage 2: post-pass HIR breakeven cost model


_CO_GEN_FLAGS = 0x20 | 0x80 | 0x100 | 0x200

# Per-op static net-gain weights (positive: faster than CPython 3.15 adaptive interpreter; negative: slower).
_OP_WEIGHTS: ta.Mapping[type[Op], int] = frozendict({
    # Specialized binary search / struct / bit / scalar / array / locked / member ops (+5..+8)
    _ops.BisectInt: 8,
    _ops.StructPack: 8,
    _ops.StructPackInto: 6,
    _ops.StructUnpackBytes: 6,
    _ops.StructUnpackByteArray: 6,
    _ops.StructCheckOffset: 3,
    _ops.ContainsListInt: 6,
    _ops.IntBinary: 5,
    _ops.FloatBinary: 5,
    _ops.IntCompare: 5,
    _ops.FloatCompare: 5,
    _ops.IntAbs: 5,
    _ops.FloatAbs: 5,
    _ops.FloatNeg: 5,
    _ops.FloatSqrt: 5,
    _ops.FloatTrig: 5,
    _ops.IntBitLength: 5,
    _ops.IntBitCount: 5,
    _ops.IntMask: 5,
    _ops.IntWideChain: 7,
    _ops.IntCompareObj: 5,
    _ops.ArrayIntItem: 5,
    _ops.ArrayDoubleItem: 5,
    _ops.StoreArrayInt: 5,
    _ops.StoreArrayDouble: 5,
    _ops.ArrayAppendInt: 5,
    _ops.ArrayPopInt: 5,
    _ops.BytesItem: 5,
    _ops.ByteArrayItem: 5,
    _ops.StoreByteArrayItem: 5,
    _ops.StrOrdItem: 5,
    _ops.TupleFloatItem: 6,
    _ops.TupleIntItem: 6,
    _ops.Ord: 5,
    _ops.Chr: 5,
    _ops.LoadMember: 5,
    _ops.StoreMember: 5,
    _ops.ObjectLock: 5,
    _ops.DictLookupTuple2: 5,
    _ops.SetAndLen: 5,
    _ops.SetIorSub: 5,
    _ops.SetIsDisjoint: 5,
    # Virtualized loop iterators, virtual composites, and fresh allocations (+4..+6)
    _ops.VirtualRangeIter: 6,
    _ops.VirtualSeqIter: 6,
    _ops.VirtualEnumIter: 6,
    _ops.VirtualTupleIter: 6,
    _ops.VirtualZipIter: 6,
    _ops.VirtualDictIter: 6,
    _ops.VirtualSetIter: 6,
    _ops.RangeIdx: 6,
    _ops.FloatIterVal: 6,
    _ops.EnumIdx: 6,
    _ops.AllocInstance: 6,
    _ops.VirtualRecord: 5,
    _ops.VirtualTuple: 4,
    _ops.VirtualList: 4,
    _ops.VirtualDict: 4,
    _ops.VirtualEmptyDict: 4,
    _ops.VirtualBoundMethod: 4,
    _ops.VirtualFunc: 4,
    # Fast PAAL llpy builtins and direct C calls (+4..+6)
    _ops.CallBuiltin: 6,
    _ops.MakeGen1: 6,
    _ops.CallC: 4,
    _ops.LoadGetSet: 4,
    _ops.WeakrefGet: 4,
    _ops.WeakrefNew: 3,
    _ops.ListSlice: 4,
    _ops.ListSliceStep: 4,
    _ops.TupleSplice: 4,
    _ops.IntToStr: 4,
    # Typed container / string / record ops (+3)
    _ops.Item: 3,
    _ops.TupleItem: 3,
    _ops.LoadTupleItem: 3,
    _ops.StoreListInt: 3,
    _ops.StoreListSlice: 3,
    _ops.ListToTuple: 3,
    _ops.DictItem: 3,
    _ops.DictGet: 3,
    _ops.DictPop: 3,
    _ops.StoreDictItem: 3,
    _ops.Contains: 3,
    _ops.ContainsDictInt: 3,
    _ops.ContainsSetInt: 3,
    _ops.Length: 3,
    _ops.ListAppend: 3,
    _ops.ListExtend: 3,
    _ops.ListReversePrefix: 3,
    _ops.ListRepeat: 3,
    _ops.StrConcat: 3,
    _ops.StrEqual: 3,
    _ops.StrSlice: 3,
    _ops.StrRepeat: 3,
    _ops.BytesNew: 3,
    _ops.ByteArrayNew: 3,
    _ops.BytesConcat: 3,
    _ops.BytesEqual: 3,
    _ops.BytesSlice: 3,
    _ops.BytesToInt: 3,
    _ops.BytesSliceToInt: 3,
    _ops.ByteArrayExtend: 3,
    _ops.ByteArrayExtendZero: 3,
    _ops.ByteArraySlice: 3,
    _ops.TupleEqual: 3,
    _ops.Tuple2Eq: 3,
    _ops.TupleCompare: 3,
    _ops.TupleConcat: 3,
    _ops.TupleSlice: 3,
    _ops.SetAdd: 3,
    _ops.SetDiscard: 3,
    _ops.SetBinop: 3,
    _ops.SetCompare: 3,
    _ops.CallRecord: 3,
    _ops.CallLruCache: 3,
    _ops.IsInstanceKnown: 5,
    _ops.IsSubclassKnown: 5,
    _ops.PolyEq: 2,
    _ops.CallGetter: 2,
    _ops.GetAttrDefault: 2,
    _ops.CallMapCtor: 2,
    _ops.UnboxIntIndex: 3,
    _ops.IntToFloat: 3,
    _ops.FloatToInt: 3,
    # Compact scalar/bool/container-build ops (+2 / +1)
    _ops.BoolBitop: 2,
    _ops.BoolNot: 2,
    _ops.BoolOf: 2,
    _ops.BoolToInt: 2,
    _ops.IsNone: 2,
    _ops.IsSame: 2,
    _ops.IsTrue: 2,
    _ops.IsTypeVersion: 2,
    _ops.Truth: 2,
    _ops.TypeOf: 2,
    _ops.BuildList: 2,
    _ops.BuildIntList: 5,
    _ops.IntListAppend: 6,
    _ops.IntListItem: 6,
    _ops.IntListStore: 6,
    _ops.IntListLen: 4,
    _ops.IntListPop: 6,
    _ops.IntListReduce: 10,
    _ops.IntListCheckLen: 4,
    _ops.BuildTuple: 2,
    _ops.BuildDict: 2,
    _ops.BuildEmptyDict: 2,
    _ops.BuildEmptySet: 2,
    _ops.UnpackItem: 2,
    _ops.UnpackList: 2,
    _ops.DictIterVal: 2,
    _ops.ZipVal: 2,
    _ops.ArrayLen: 2,
    _ops.ArrayBuf: 2,
    _ops.ArrayCacheLoad: 2,
    _ops.IntArithObj: 2,
    _ops.IntBitop: 2,
    _ops.IntUnary: 2,
    # Interpreter-faster / call-transition / generic ops (negative)
    _ops.Generic: -16,
    _ops.Leaf: -2,
    _ops.Call: -16,
    _ops.CallEx: -16,
    _ops.ObjectGetAttr: -8,
    _ops.IsSubclass: -6,
    _ops.Compare: -6,
    _ops.DeleteField: -6,
    _ops.MaterializeLocal: -1,
    _ops.CheckBreaker: -1,
    _ops.GuardNoFrameObject: -1,
})


def _hir_loop_info(order: ta.Sequence[Block]) -> tuple[dict[Block, int], dict[Block, Block]]:
    """Compute `(block_loop_depth, block_innermost_header)` on the reachable HIR CFG using natural-loop backedges."""

    idom = dominators(order)
    header_bodies: dict[Block, set[Block]] = {}
    for u in order:
        term = u.term
        if term is None:
            continue
        for v in term.successors():
            if v in idom and dominates(idom, v, u):
                body = header_bodies.setdefault(v, {v})
                if u not in body:
                    stack = [u]
                    body.add(u)
                    while stack:
                        cur = stack.pop()
                        for pred in cur.preds:
                            if pred not in body and pred in idom:
                                body.add(pred)
                                stack.append(pred)

    depths: dict[Block, int] = {b: 0 for b in order}
    innermost: dict[Block, Block] = {}
    # Process larger (outer) loops before smaller (inner) loops so `innermost[b]` ends up at the innermost header.
    for hdr, body in sorted(header_bodies.items(), key=lambda kv: -len(kv[1])):
        for b in body:
            depths[b] = depths.get(b, 0) + 1
            innermost[b] = hdr

    return depths, innermost


def _op_weight(
        op: Op,
        *,
        self_state_addr: int,
        fl_ok: bool,
        direct_entries: bool,
) -> int:
    if isinstance(op, StoreField):
        return 5 if op.locked else 3

    if isinstance(op, LoadField):
        return 3

    if isinstance(op, IsInstance):
        if op.abc_cached or op.exact_types:
            return 8
        return -6

    if isinstance(op, (CallKnown, CallBound)):
        if op.state_addr and (
            (op.state_addr == self_state_addr and fl_ok) or
            _rt.state_frameless_status(op.state_addr) == 1
        ):
            return 5
        return 1 if direct_entries else -6

    if type(op) is CallEx:
        if op.virtual and direct_entries:
            return -2
        return -4 if direct_entries else -16

    if type(op) is Call:
        if op.vectorcall:
            return -2
        if (
            op.args and
            isinstance(callee := op.args[0], Const) and
            isinstance(callee.obj, type) and
            not (callee.obj.__flags__ & (1 << 9))
        ):
            # Static C type constructor (e.g. `io.StringIO()`): direct C vectorcall, no Python frame bounce.
            return -4
        # With `direct_entries=True`, `Call` dispatches compiled Python callees directly via `_call_stub`.
        return -4 if direct_entries else -16

    return _OP_WEIGHTS.get(type(op), 0)


def evaluate_graph_profitability(
        graph: Graph,
        code: types.CodeType,
        config: ProfitabilityConfig = DEFAULT_PROFITABILITY_CONFIG,
        *,
        direct_entries: bool = True,
) -> ProfitabilityVerdict:
    """
    Score a post-optimization HIR `Graph` before MIR lowering and QBE/ASM codegen.

    Returns a `ProfitabilityVerdict` with `profitable=False` when the function is expected to run slower than
    CPython 3.15's specializing interpreter (or yield zero net win).
    """

    if not config.enabled or not config.post_pass:
        return ProfitabilityVerdict(profitable=True, stage='skipped', reason='disabled')

    order = graph.reachable()
    if not order:
        return ProfitabilityVerdict(profitable=True, stage='post_pass', reason='empty')

    fl_ok = False
    ub_ok = False
    fl_waits: tuple[int, ...] = ()
    if direct_entries:
        fl_ok = can_frameless(graph, code) or (can_frameless_coro(graph, code) is not None)
        if not fl_ok:
            fl_waits = frameless_waiting_states(graph, code)
        elif can_frameless(graph, code):
            ub_ok = compute_unboxed_plan(graph, code, allow_record=True)[0] != 0

    if graph.held_back > 0 or fl_waits:
        return ProfitabilityVerdict(
            profitable=True,
            stage='post_pass',
            reason='wait_callees',
            frameless=fl_ok,
            unboxed=ub_ok,
            detail=f'waiting on callees (held_back={graph.held_back}, fl_waits={len(fl_waits)})',
        )

    dead_ends = _dead_end_blocks(order)
    loop_depths, innermost_hdr = _hir_loop_info(order)
    has_loop = any(d > 0 for d in loop_depths.values()) or any(b.loop for b in order)

    if ub_ok:
        entry_cost = config.entry_cost_unboxed
    elif fl_ok:
        entry_cost = config.entry_cost_frameless
    elif graph.observed:
        entry_cost = config.entry_cost_observed
    elif code.co_flags & _CO_GEN_FLAGS:
        entry_cost = config.entry_cost_generator
    else:
        entry_cost = config.entry_cost_framed

    self_state_addr = _rt.code_state_addr(code)
    typed_gain_raw = 0
    weighted_gain = 0
    weighted_penalty = 0
    generic_ops = 0
    dynamic_calls = 0
    loop_scores: dict[Block, int] = {}

    for blk in order:
        if blk in dead_ends:
            continue
        if blk.ops and isinstance(blk.ops[0], Resumed):
            continue

        depth = loop_depths.get(blk, 1 if blk.loop else 0)
        weight = (config.loop_weight_base ** min(depth, 3)) if depth > 0 else 1
        blk_score = 0

        for op in blk.ops:
            w = _op_weight(op, self_state_addr=self_state_addr, fl_ok=fl_ok, direct_entries=direct_entries)
            if type(op) is _ops.Generic:
                generic_ops += 1
            elif (
                (type(op) is Call and not op.vectorcall) or
                (type(op) is CallEx and not op.virtual)
            ):
                dynamic_calls += 1
            if w > 0:
                typed_gain_raw += w
                weighted_gain += w * weight
                blk_score += w
            elif w < 0:
                weighted_penalty += w * weight
                blk_score += w

        term = blk.term
        if isinstance(term, ForIter):
            is_virt = (
                (term.viter is not None and type(term.viter) in VIRTUAL_LOOP_ITER_SET) or
                (
                    term.state is not None and
                    len(term.state.stack) >= 2 and
                    type(term.state.stack[-2].value) in VIRTUAL_LOOP_ITER_SET
                )
            )
            if is_virt or term.kind in ('list', 'tuple', 'range'):
                tw = 6 if is_virt else 4
                typed_gain_raw += tw
                weighted_gain += tw * weight
                blk_score += tw
            elif term.kind == 'generator' and direct_entries:
                typed_gain_raw += 6
                weighted_gain += 6 * weight
                blk_score += 6
            elif term.kind is None:
                weighted_penalty -= 2 * weight
                blk_score -= 2
        elif isinstance(term, Send) and direct_entries:
            typed_gain_raw += 8
            weighted_gain += 8 * weight
            blk_score += 8
        elif isinstance(term, Yield) and direct_entries:
            typed_gain_raw += 6
            weighted_gain += 6 * weight
            blk_score += 6
        elif isinstance(term, (Leave, Raise)):
            pass

        if depth > 0:
            hdr = innermost_hdr.get(blk, blk)
            loop_scores[hdr] = loop_scores.get(hdr, 0) + blk_score

    best_loop = max(loop_scores.values()) if loop_scores else 0
    total_score = entry_cost + weighted_gain + weighted_penalty

    # Protect `[FL]`/`[UB]` functions with any typed work (even if a cold unexecuted branch has `Generic` ops)
    # and zero-`Generic` functions that either do typed work or have no pure dynamic-call wrapper overhead.
    if (fl_ok or ub_ok) and typed_gain_raw > 0:
        return ProfitabilityVerdict(
            profitable=True,
            stage='post_pass',
            reason='frameless_callee',
            score=total_score,
            entry_cost=entry_cost,
            typed_gain=weighted_gain,
            penalty_cost=weighted_penalty,
            has_loop=has_loop,
            best_loop_score=best_loop,
            frameless=fl_ok,
            unboxed=ub_ok,
        )

    if generic_ops == 0 and (typed_gain_raw > 0 or dynamic_calls == 0):
        return ProfitabilityVerdict(
            profitable=True,
            stage='post_pass',
            reason='no_generic',
            score=total_score,
            entry_cost=entry_cost,
            typed_gain=weighted_gain,
            penalty_cost=weighted_penalty,
            has_loop=has_loop,
            best_loop_score=best_loop,
            frameless=fl_ok,
            unboxed=ub_ok,
        )

    if has_loop and best_loop > 0:
        return ProfitabilityVerdict(
            profitable=True,
            stage='post_pass',
            reason='loop_positive',
            score=total_score,
            entry_cost=entry_cost,
            typed_gain=weighted_gain,
            penalty_cost=weighted_penalty,
            has_loop=True,
            best_loop_score=best_loop,
            frameless=fl_ok,
            unboxed=ub_ok,
        )

    ok = total_score > config.min_gain
    return ProfitabilityVerdict(
        profitable=ok,
        stage='post_pass',
        reason='ok' if ok else 'unprofitable_hir',
        score=total_score,
        entry_cost=entry_cost,
        typed_gain=weighted_gain,
        penalty_cost=weighted_penalty,
        has_loop=has_loop,
        best_loop_score=best_loop,
        frameless=fl_ok,
        unboxed=ub_ok,
        detail=(
            ''
            if ok else
            f'score={total_score} <= {config.min_gain} '
            f'(entry={entry_cost}, gain=+{weighted_gain}, pen={weighted_penalty}, '
            f'loop={has_loop}, fl={fl_ok}, generic={generic_ops}, calls={dynamic_calls})'
        ),
    )
