"""
SSA integer interval / range analysis (`AnalyzeIntRanges`).

Performs a dominator-tree preorder walk (children ordered by RPO) computing sound closed integer intervals
`[lo, hi] ⊆ [-2**59, 2**59 - 1]` for every `Rep.INT` SSA value using:
- Composable, compiled per-op transfer rules (`rangerules.py`, injector-oblivious via `AnalyzeIntRanges(rules=...,
  matcher=...)`).
- Non-loop DAG `Phi` unions and 3 sound loop-header `Phi` invariants (bitmask-bounded `(idx + 1) & mask`,
  non-negative bit-clearing/right-shifting `w &= w - 1` / `w >>= k`, and non-negative monotone `i += k`).
- Single-predecessor `Branch(IntCompare)` / `Branch(BoolNot(IntCompare))` narrowing along dominated edges
  (including `if 0 <= u <= MAX_U32:` and spliced `check.arg(...)` guards).
"""
import typing as ta

from ..ir.graphs import Block
from ..ir.graphs import Branch
from ..ir.graphs import ForIter
from ..ir.graphs import Graph
from ..ir.graphs import Leave
from ..ir.graphs import dominates
from ..ir.graphs import dominators
from ..ir.ops import BoolNot
from ..ir.ops import BuildIntList
from ..ir.ops import BytesItem
from ..ir.ops import ConstBool
from ..ir.ops import ConstInt
from ..ir.ops import Dup
from ..ir.ops import FloatBinary
from ..ir.ops import IntAbs
from ..ir.ops import IntBinary
from ..ir.ops import IntCompare
from ..ir.ops import IntListAppend
from ..ir.ops import IntListItem
from ..ir.ops import IntListPop
from ..ir.ops import IntListStore
from ..ir.ops import IntWideChain
from ..ir.ops import Null
from ..ir.ops import Op
from ..ir.ops import StoreField
from ..ir.ops import StoreMember
from ..ir.ops import TupleFloatItem
from ..ir.ops import TupleIntItem
from ..ir.reps import Rep
from ..ir.values import Phi
from ..ir.values import Value
from ..matching import CompiledMatcher
from ..matching import RuleSet
from ..matching import compile_matcher
from .base import Pass
from .rangerules import REPLACED_OP
from .rangerules import S59_MAX
from .rangerules import S59_MIN
from .rangerules import TOP_RANGE
from .rangerules import IntRange
from .rangerules import RangeCtx
from .rangerules import RangeResult
from .rangerules import default_range_matcher


##


_NEGATE_COND: ta.Mapping[str, str] = frozendict({
    'lt': 'ge',
    'le': 'gt',
    'gt': 'le',
    'ge': 'lt',
    'eq': 'ne',
    'ne': 'eq',
})


def _narrow_compare(
        cond: str,
        ar: IntRange,
        br: IntRange,
) -> tuple[IntRange | None, IntRange | None]:
    alo, ahi = ar
    blo, bhi = br
    na: IntRange = ar
    nb: IntRange = br
    if cond == 'lt':
        na = (alo, min(ahi, bhi - 1))
        nb = (max(blo, alo + 1), bhi)
    elif cond == 'le':
        na = (alo, min(ahi, bhi))
        nb = (max(blo, alo), bhi)
    elif cond == 'gt':
        na = (max(alo, blo + 1), ahi)
        nb = (blo, min(bhi, ahi - 1))
    elif cond == 'ge':
        na = (max(alo, blo), ahi)
        nb = (blo, min(bhi, ahi))
    elif cond == 'eq':
        both = (max(alo, blo), min(ahi, bhi))
        na = both
        nb = both
    elif cond == 'ne':
        if blo == bhi:
            if alo == blo:
                na = (alo + 1, ahi)
            elif ahi == blo:
                na = (alo, ahi - 1)
        if alo == ahi:
            if blo == alo:
                nb = (blo + 1, bhi)
            elif bhi == alo:
                nb = (blo, bhi - 1)

    out_a = na if (na != ar and S59_MIN <= na[0] <= na[1] <= S59_MAX) else None
    out_b = nb if (nb != br and S59_MIN <= nb[0] <= nb[1] <= S59_MAX) else None
    return out_a, out_b


def _extract_branch_facts(
        cond_v: Value,
        want_true: bool,
        phi_block: dict[Phi, Block],
        depth: int = 0,
) -> list[tuple[IntCompare, bool]]:
    """
    Extract conjunctive `(IntCompare, expected_bool)` facts implied by `cond_v == want_true`, including short-circuit
    `and`/`or` and chained-comparison diamonds (`0 <= u <= MAX`, `u < 0 or u > MAX`).
    """

    if depth > 4:
        return []
    while isinstance(cond_v, BoolNot):
        cond_v = cond_v.args[0]
        want_true = not want_true
    if isinstance(cond_v, IntCompare):
        return [(cond_v, want_true)]
    if isinstance(cond_v, Phi) and len(cond_v.incoming) == 2:
        pb = phi_block.get(cond_v)
        if pb is not None and len(pb.preds) == 2:
            p0, p1 = pb.preds
            v0, v1 = cond_v.incoming
            for (p_short, v_short), (p_rhs, v_rhs) in (
                    ((p0, v0), (p1, v1)),
                    ((p1, v1), (p0, v0)),
            ):
                if not (len(p_short.preds) == 1 and len(p_rhs.preds) == 1 and p_short.preds[0] is p_rhs.preds[0]):
                    continue
                fork = p_short.preds[0]
                ft = fork.term
                if not (isinstance(ft, Branch) and ft.then is not ft.orelse):
                    continue
                if ft.then is p_short and ft.orelse is p_rhs:
                    short_outer_is_true = True
                elif ft.orelse is p_short and ft.then is p_rhs:
                    short_outer_is_true = False
                else:
                    continue
                short_contradicts = (
                    (isinstance(v_short, ConstBool) and v_short.value is (not want_true)) or
                    (v_short is ft.cond and short_outer_is_true is (not want_true))
                )
                if not short_contradicts:
                    continue
                return (
                    _extract_branch_facts(ft.cond, not short_outer_is_true, phi_block, depth + 1) +
                    _extract_branch_facts(v_rhs, want_true, phi_block, depth + 1)
                )
    return []


def _phi_range(
        block: Block,
        phi: Phi,
        idom: dict[Block, Block | None],
        def_range: dict[Value, IntRange],
        env: dict[Value, IntRange],
) -> IntRange:
    init_vals: list[Value] = []
    back_vals: list[Value] = []
    for pred, inc in zip(block.preds, phi.incoming):
        if dominates(idom, block, pred):
            back_vals.append(inc)
        else:
            init_vals.append(inc)

    if not init_vals:
        return TOP_RANGE

    if not back_vals:
        lo = S59_MAX
        hi = S59_MIN
        for inc in init_vals:
            r = def_range.get(inc)
            if r is None:
                return TOP_RANGE
            if r[0] < lo:
                lo = r[0]
            if r[1] > hi:
                hi = r[1]
        return (lo, hi) if lo <= hi else TOP_RANGE

    # Loop-header phi: gather bounds from all non-back-edge entry values.
    init_lo = S59_MAX
    init_hi = S59_MIN
    for inc in init_vals:
        r = env.get(inc) or def_range.get(inc)
        if r is None:
            return TOP_RANGE
        if r[0] < init_lo:
            init_lo = r[0]
        if r[1] > init_hi:
            init_hi = r[1]

    if init_lo < 0:
        return TOP_RANGE

    # Rule 1: bitmask-bounded loop phi (`idx = (idx + 1) & mask` with non-negative `mask`).
    mask_hi = init_hi
    mask_ok = True
    for bv in back_vals:
        if bv is phi:
            continue
        if isinstance(bv, IntBinary) and bv.op == 'and':
            r0 = env.get(bv.args[0]) or def_range.get(bv.args[0])
            r1 = env.get(bv.args[1]) or def_range.get(bv.args[1])
            cand_hi: int | None = None
            if r1 is not None and r1[0] >= 0:
                h1 = r1[1] if r1[0] == r1[1] else (1 << r1[1].bit_length()) - 1
                cand_hi = h1
            if r0 is not None and r0[0] >= 0:
                h0 = r0[1] if r0[0] == r0[1] else (1 << r0[1].bit_length()) - 1
                cand_hi = h0 if cand_hi is None else min(cand_hi, h0)
            if cand_hi is not None:
                if cand_hi > mask_hi:
                    mask_hi = cand_hi
                continue
        mask_ok = False
        break
    if mask_ok:
        return (0, min(S59_MAX, mask_hi))

    # Rule 2: non-negative bit-clearing / right-shifting (`w &= w - 1`, `w >>= k`).
    shrink_ok = True
    for bv in back_vals:
        if bv is phi:
            continue
        if isinstance(bv, IntBinary) and bv.op == 'and' and (bv.args[0] is phi or bv.args[1] is phi):
            continue
        if isinstance(bv, IntBinary) and bv.op == 'rshift' and bv.args[0] is phi:
            rk = env.get(bv.args[1]) or def_range.get(bv.args[1])
            if rk is not None and rk[0] >= 0:
                continue
        shrink_ok = False
        break
    if shrink_ok:
        return (0, init_hi)

    # Rule 3: non-negative monotone-increasing (`i = 0; while i < n: i += k`, `k >= 0`).
    # Sound because non-wrapping HIR `IntBinary('add')` traps on `>= 2**59` (never wraps negative).
    mono_ok = True
    for bv in back_vals:
        if bv is phi:
            continue
        if isinstance(bv, IntBinary) and bv.op == 'add' and not bv.wrapping and not bv.u32_wrap:
            other: Value | None = None
            if bv.args[0] is phi:
                other = bv.args[1]
            elif bv.args[1] is phi:
                other = bv.args[0]
            if other is not None:
                ro = env.get(other) or def_range.get(other)
                if ro is not None and ro[0] >= 0:
                    continue
        mono_ok = False
        break
    if mono_ok:
        return (init_lo, S59_MAX)

    return TOP_RANGE


def _narrow_from_pred(
        block: Block,
        env: dict[Value, IntRange],
        def_range: dict[Value, IntRange],
        phi_block: dict[Phi, Block],
) -> dict[Value, IntRange] | None:
    pred = block.preds[0]
    term = pred.term
    if not (isinstance(term, Branch) and term.then is not term.orelse):
        return None
    local_env: dict[Value, IntRange] | None = None
    facts = _extract_branch_facts(term.cond, term.then is block, phi_block)
    for cmp_op, want in facts:
        c_eff = cmp_op.cond if want else _NEGATE_COND[cmp_op.cond]
        va, vb = cmp_op.args[0], cmp_op.args[1]
        base_env = env if local_env is None else local_env
        ar = base_env.get(va, def_range.get(va, TOP_RANGE))
        br = base_env.get(vb, def_range.get(vb, TOP_RANGE))
        na, nb = _narrow_compare(c_eff, ar, br)
        if na is not None or nb is not None:
            if local_env is None:
                local_env = dict(env)
            if na is not None:
                local_env[va] = na
            if nb is not None:
                local_env[vb] = nb
    return local_env


def _get_r(
        v: Value,
        cur: dict[Value, IntRange],
        def_range: dict[Value, IntRange],
) -> IntRange:
    if type(v) is ConstInt:
        return (v.value, v.value)
    r = cur.get(v)
    if r is not None:
        return r
    return def_range.get(v, TOP_RANGE)


_U32_BINOPS: frozenset[str] = frozenset(('add', 'sub', 'mul', 'and', 'or', 'xor'))


def _op_can_leave_at_runtime(op: Op) -> bool:
    """Conservative check: False only for ops whose lowering never consults `op.state`."""

    if op.state is None:
        return False
    if isinstance(op, IntBinary):
        return op.checked and not op.wrapping and not op.u32_wrap and op.op not in ('and', 'or', 'xor', 'min', 'max')
    if isinstance(op, IntWideChain):
        return op.can_leave
    if isinstance(op, IntAbs):
        return op.checked
    if isinstance(op, (TupleIntItem, TupleFloatItem, BytesItem, IntListItem, IntListStore)):
        return op.checked
    if isinstance(op, BuildIntList):
        return op.repeat
    if isinstance(op, StoreMember):
        return op.checked
    if isinstance(op, StoreField):
        return not op.fresh
    if isinstance(op, FloatBinary):
        return op.op in ('div', 'pow')
    return True


def _is_u32_wide_wrap_sink(op: IntWideChain) -> bool:
    if op.mode != 'wrap_u64' or not op.steps:
        return False
    last_op, last_idx, _rev, last_c = op.steps[-1]
    return (
        last_op == 'and' and
        last_idx < 0 and
        last_c is not None and
        0 <= last_c <= 0xFFFFFFFF and
        all(
            s_op != 'lshift' or (not s_rev and s_idx < 0 and s_c is not None and 0 <= s_c < 32)
            for s_op, s_idx, s_rev, s_c in op.steps[:-1]
        )
    )


def _is_u32_narrow_cand(op: Op) -> bool:
    if isinstance(op, IntBinary):
        if op.u32_wrap:
            return False
        if op.op in _U32_BINOPS:
            return True
        return op.op == 'lshift' and isinstance(op.args[1], ConstInt) and 0 <= op.args[1].value < 32
    if isinstance(op, IntWideChain) and op.mode == 'exact_i64':
        return all(
            s_op in _U32_BINOPS or (s_op == 'lshift' and not s_rev and s_idx < 0 and s_c is not None and 0 <= s_c < 32)
            for s_op, s_idx, s_rev, s_c in op.steps
        )
    return False


def _narrow_demanded_u32(order: list[Block]) -> bool:
    """
    Greatest-fixed-point demanded-32-bit narrowing: any `IntBinary` (`add`/`sub`/`mul`/`and`/`or`/`xor`/const
    `lshift < 32`) or `IntWideChain(mode='exact_i64')` whose result is observed ONLY through low-32-bit masks /
    32-bit wrapping ops (and never through any escaping `FrameState` on a leaving op/terminator outside the
    narrowed set) is narrowed to `u32_wrap=True` / `wrap_u64 & 0xFFFFFFFF`, exposing multi-statement and tree
    32-bit bitops and rotates (`rorl`/`ror w`) to QBE's GVN.
    """

    cands: list[IntBinary | IntWideChain] = []
    root_sink_pos: set[tuple[Op, int]] = set()

    for b in order:
        for op in b.ops:
            if _is_u32_narrow_cand(op):
                cands.append(ta.cast(IntBinary | IntWideChain, op))

            if isinstance(op, IntBinary):
                if op.u32_wrap:
                    root_sink_pos.add((op, 0))
                    if op.op != 'lshift':
                        root_sink_pos.add((op, 1))
                elif op.op == 'and':
                    if isinstance(op.args[1], ConstInt) and 0 <= op.args[1].value <= 0xFFFFFFFF:
                        root_sink_pos.add((op, 0))
                    if isinstance(op.args[0], ConstInt) and 0 <= op.args[0].value <= 0xFFFFFFFF:
                        root_sink_pos.add((op, 1))
            elif isinstance(op, IntWideChain) and _is_u32_wide_wrap_sink(op):
                for ai in range(len(op.args)):
                    root_sink_pos.add((op, ai))

    if not cands or not root_sink_pos:
        return False

    cand_set: set[Op] = set(cands)
    non_state_uses: dict[Op, list[tuple[str, ta.Any, int]]] = {c: [] for c in cands}
    leaving_state_uses: dict[Op, list[Op | None]] = {c: [] for c in cands}

    for b in order:
        for phi in b.phis:
            for iv in phi.incoming:
                if iv in cand_set:
                    non_state_uses[iv].append(('phi', phi, -1))
        for op in b.ops:
            for ai, a in enumerate(op.args):
                if a in cand_set:
                    non_state_uses[a].append(('op', op, ai))
            if op.state is not None and _op_can_leave_at_runtime(op):
                for sv in op.state.values():
                    if sv in cand_set:
                        leaving_state_uses[sv].append(op)
        term = b.term
        if term is not None:
            tst = getattr(term, 'state', None)
            if tst is not None:
                for sv in tst.values():
                    if sv in cand_set:
                        leaving_state_uses[sv].append(None)
            st_vals: set[Value] = set(tst.values()) if tst is not None else set()
            for tv in term.operands():
                if tv in cand_set and tv not in st_vals:
                    non_state_uses[tv].append(('term', term, -1))

    live: set[Op] = {c for c in cands if non_state_uses[c]}
    changed_fp = True
    while changed_fp:
        changed_fp = False
        for v in list(live):
            keep = True
            for kind, user, ai in non_state_uses[v]:
                if kind != 'op':
                    keep = False
                    break
                if user in live:
                    if isinstance(user, IntBinary) and user.op == 'lshift' and ai != 0:
                        keep = False
                        break
                elif (user, ai) not in root_sink_pos:
                    keep = False
                    break
            if keep:
                for s_user in leaving_state_uses[v]:
                    if s_user is None or s_user not in live:
                        keep = False
                        break
            if not keep:
                live.remove(v)
                changed_fp = True

    if not live:
        return False

    for v in cands:
        if v not in live:
            continue
        if isinstance(v, IntBinary):
            v.u32_wrap = True
            v.checked = False
            v.wrapping = False
            v.state = None
        else:
            v.mode = 'wrap_u64'
            v.steps = (*v.steps, ('and', -1, False, 0xFFFFFFFF))
            v.can_leave = False
            v.state = None

    return True


def _collect_popped_int_lists(order: list[Block]) -> frozenset[Value]:
    """Return every `BuildIntList` (int or float) and SSA alias that may shrink via `IntListPop`."""

    popped: set[Value] = {
        op.args[0]
        for b in order
        for op in b.ops
        if isinstance(op, IntListPop)
    }
    if not popped:
        return frozenset()

    grew = True
    while grew:
        grew = False
        for b in order:
            for phi in b.phis:
                if any(inc in popped for inc in phi.incoming):
                    if phi not in popped:
                        popped.add(phi)
                        grew = True
                    for inc in phi.incoming:
                        if not isinstance(inc, Null) and inc not in popped:
                            popped.add(inc)
                            grew = True
            for op in b.ops:
                if isinstance(op, Dup):
                    if op.args[0] in popped and op not in popped:
                        popped.add(op)
                        grew = True
                    elif op in popped and op.args[0] not in popped:
                        popped.add(op.args[0])
                        grew = True
    return frozenset(popped)


def _resumed_blocks(order: ta.Sequence[Block]) -> set[Block]:
    kept: set[Block] = set()
    for b in order:
        for op in b.ops:
            if op.state is not None and op.state.callee is not None:
                for cf in op.state.callee.chain():
                    kept.add(cf.resumed)

        term = b.term
        if isinstance(term, (Leave, ForIter)) and term.state is not None and term.state.callee is not None:
            for cf in term.state.callee.chain():
                kept.add(cf.resumed)

    return kept


class AnalyzeIntRanges(Pass):
    def __init__(
            self,
            *,
            rules: RuleSet[RangeCtx, RangeResult] | None = None,
            matcher: CompiledMatcher[RangeCtx, RangeResult] | None = None,
    ) -> None:
        super().__init__()

        if matcher is not None:
            self._matcher = matcher
        elif rules is not None:
            self._matcher = compile_matcher(rules)
        else:
            self._matcher = default_range_matcher()

    @property
    def name(self) -> str:
        return 'analyze-int-ranges'

    def run(self, graph: Graph) -> bool:
        if graph.observed:
            return False

        order = graph.reachable()
        if not order:
            return False

        idom = dominators(order)
        rpo_idx = {b: i for i, b in enumerate(order)}
        children: dict[Block, list[Block]] = {b: [] for b in order}
        for b in order:
            p = idom.get(b)
            if p is not None and p in children:
                children[p].append(b)
        for ch in children.values():
            ch.sort(key=lambda b: rpo_idx[b])

        phi_block: dict[Phi, Block] = {phi: b for b in order for phi in b.phis}
        resumed = _resumed_blocks(order)

        table = self._matcher.table
        fallback = self._matcher.fallback
        has_int_lists = any(isinstance(op, BuildIntList) and not op.is_float for b in order for op in b.ops)
        popped_ils = _collect_popped_int_lists(order)
        il_elem_ranges: dict[Value, IntRange] = {}

        def _run_walk(elem_ranges: dict[Value, IntRange]) -> tuple[bool, dict[Value, IntRange]]:
            walk_def: dict[Value, IntRange] = {}
            walk_sym_lt: dict[Value, set[Value]] = {}
            walk_sym_ge: dict[Value, set[Value]] = {}
            walk_sym_gt: dict[Value, set[Value]] = {}
            walk_sym_le: dict[Value, set[Value]] = {}
            walk_dead: set[tuple[Block, Block]] = set()
            walk_repl: dict[Value, Value] = {}
            empty_env: dict[Value, IntRange] = {}
            ctx = RangeCtx(
                graph=graph,
                block=graph.entry,
                cur=empty_env,
                def_range=walk_def,
                new_ops=[],
                repl=walk_repl,
                sym_lt=walk_sym_lt,
                sym_ge=walk_sym_ge,
                sym_gt=walk_sym_gt,
                sym_le=walk_sym_le,
                il_elem_ranges=elem_ranges,
                popped_ils=popped_ils,
            )

            work: list[tuple[Block, dict[Value, IntRange]]] = [(graph.entry, empty_env)]
            while work:
                block, env = work.pop()

                if block is not graph.entry and block.preds and all((p, block) in walk_dead for p in block.preds):
                    for succ in block.successors():
                        walk_dead.add((block, succ))
                    ch_list = children[block]
                    if ch_list:
                        for child in reversed(ch_list):
                            work.append((child, env))
                    continue

                # Narrow single-predecessor branch edges from `idom[block] -> block`.
                local_env = _narrow_from_pred(block, env, walk_def, phi_block) if len(block.preds) == 1 else None

                cur = env if local_env is None else local_env

                is_dag_merge = bool(block.phis) and not any(dominates(idom, block, p) for p in block.preds)
                for phi in block.phis:
                    if phi.rep is Rep.INT:
                        live_in: list[Value] | None = None
                        if is_dag_merge and len(phi.incoming) == len(block.preds):
                            live_in = [v for p, v in zip(block.preds, phi.incoming) if (p, block) not in walk_dead]
                        if live_in and len(live_in) < len(phi.incoming):
                            lo = S59_MAX
                            hi = S59_MIN
                            for lv in live_in:
                                r_lv = _get_r(lv, cur, walk_def)
                                if r_lv[0] < lo:
                                    lo = r_lv[0]
                                if r_lv[1] > hi:
                                    hi = r_lv[1]
                            pr = (lo, hi) if lo <= hi else TOP_RANGE
                        else:
                            pr = _phi_range(block, phi, idom, walk_def, cur)
                        walk_def[phi] = pr
                        if pr != TOP_RANGE:
                            if local_env is None:
                                local_env = dict(env)
                                cur = local_env
                            cur[phi] = pr
                        if live_in:
                            for sym_map in (walk_sym_lt, walk_sym_ge, walk_sym_gt, walk_sym_le):
                                first_s = sym_map.get(live_in[0])
                                if first_s:
                                    inter = set(first_s)
                                    for lv in live_in[1:]:
                                        other_s = sym_map.get(lv)
                                        if not other_s:
                                            inter.clear()
                                            break
                                        inter &= other_s
                                    if inter:
                                        sym_map[phi] = inter

                new_ops: list[Op] = []
                ctx.block = block
                ctx.cur = cur
                ctx.new_ops = new_ops
                for op in block.ops:
                    fn = table.get(type(op))
                    if fn is not None:
                        res = fn(ctx, op)
                    elif fallback is not None:
                        res = fallback(ctx, op)
                    else:
                        res = None

                    if res is REPLACED_OP:
                        continue

                    if res is not None:
                        walk_def[op] = res
                        if res != TOP_RANGE:
                            if local_env is None:
                                local_env = dict(env)
                                cur = local_env
                                ctx.cur = cur
                            cur[op] = res
                    elif op.rep is Rep.INT:
                        walk_def[op] = TOP_RANGE

                    new_ops.append(op)

                block.ops = new_ops

                bterm = block.term
                if isinstance(bterm, Branch) and bterm.then is not bterm.orelse:
                    cv: Value = walk_repl.get(bterm.cond, bterm.cond)
                    neg = False
                    while isinstance(cv, BoolNot):
                        cv = walk_repl.get(cv.args[0], cv.args[0])
                        neg = not neg
                    if isinstance(cv, ConstBool):
                        eff_true = (not cv.value) if neg else cv.value
                        dead_target = bterm.orelse if eff_true else bterm.then
                        if dead_target not in resumed:
                            walk_dead.add((block, dead_target))

                ch_list = children[block]
                if ch_list:
                    for child in reversed(ch_list):
                        work.append((child, cur))

            if walk_repl:
                graph.replace(walk_repl)
            return ctx.changed, walk_def

        changed, def_range = _run_walk(il_elem_ranges)

        if has_int_lists:
            # Sound element-range join from Pass 1 (which used TOP_RANGE for IntListItem): union-find all SSA
            # aliases of each `BuildIntList` across `Phi` merges and `Dup`s, then take the convex hull of every
            # initializer, append, and store across the equivalence class so Pass 2 is sound under aliasing.
            parent: dict[Value, Value] = {}

            def _uf_find(v: Value) -> Value:
                root = v
                while (p := parent.get(root, root)) is not root:
                    root = p
                cur_v = v
                while (p := parent.get(cur_v, cur_v)) is not root:
                    parent[cur_v] = root
                    cur_v = p
                return root

            def _uf_union(a: Value, b: Value) -> None:
                ra, rb = _uf_find(a), _uf_find(b)
                if ra is not rb:
                    parent[ra] = rb

            il_vals: set[Value] = {
                op for b in order for op in b.ops if isinstance(op, BuildIntList) and not op.is_float
            }
            poisoned_vals: set[Value] = set()
            grew = True
            while grew:
                grew = False
                for b in order:
                    for phi in b.phis:
                        if any(inc in il_vals for inc in phi.incoming):
                            if phi not in il_vals:
                                il_vals.add(phi)
                                grew = True
                            for inc in phi.incoming:
                                if isinstance(inc, Null):
                                    continue
                                if inc not in il_vals:
                                    if isinstance(inc, (Phi, Dup)):
                                        il_vals.add(inc)
                                        grew = True
                                    else:
                                        poisoned_vals.add(phi)
                                        continue
                                _uf_union(phi, inc)
                    for op in b.ops:
                        if isinstance(op, Dup) and op.args[0] in il_vals:
                            if op not in il_vals:
                                il_vals.add(op)
                                grew = True
                            _uf_union(op, op.args[0])

            poisoned_roots: set[Value] = {_uf_find(v) for v in poisoned_vals}
            class_range: dict[Value, IntRange] = {}

            def _join_elem(il: Value, a: Value) -> None:
                root = _uf_find(il)
                if root in poisoned_roots:
                    return
                r = (a.value, a.value) if type(a) is ConstInt else def_range.get(a, TOP_RANGE)
                prev = class_range.get(root)
                class_range[root] = r if prev is None else (min(prev[0], r[0]), max(prev[1], r[1]))

            for b in order:
                for op in b.ops:
                    if isinstance(op, BuildIntList) and not op.is_float:
                        start_i = 1 if op.alt_slot >= 0 else 0
                        if op.repeat:
                            _join_elem(op, op.args[start_i])
                        else:
                            for a in op.args[start_i:]:
                                _join_elem(op, a)
                    elif isinstance(op, IntListAppend) and not op.is_float:
                        _join_elem(op.args[0], op.args[1])
                    elif isinstance(op, IntListStore) and not op.is_float:
                        _join_elem(op.args[0], op.args[2])

            useful: dict[Value, IntRange] = {}
            for v in il_vals:
                root = _uf_find(v)
                if root in poisoned_roots:
                    continue
                if (cr := class_range.get(root)) is not None and cr != TOP_RANGE:
                    useful[v] = cr

            if useful:
                il_elem_ranges = useful
                changed2, _ = _run_walk(il_elem_ranges)
                if changed2:
                    changed = True

        if _narrow_demanded_u32(order):
            changed = True
            _run_walk(il_elem_ranges)

        return changed
