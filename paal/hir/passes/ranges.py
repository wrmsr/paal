"""
SSA integer interval / range analysis (`AnalyzeIntRanges`).

Performs a dominator-tree preorder walk (children ordered by RPO) computing sound closed integer intervals
`[lo, hi] ⊆ [-2**59, 2**59 - 1]` for every `Rep.INT` SSA value from:
- Constants, `BoolToInt`, `Length`, `ArrayLen`, `IntBitCount`/`IntBitLength` (unboxed), `Ord`, `StrOrdItem`,
  `BytesItem`/`ByteArrayItem`, `BytesToInt`/`BytesSliceToInt`, `EnumIdx`, `BisectInt`, `LoadMember`,
  `RangeIdx` (for `VirtualRangeIter` with known step sign), `IntAbs`, and `IntBinary` interval arithmetic.
- Non-loop DAG `Phi` unions and 3 sound loop-header `Phi` invariants (bitmask-bounded `(idx + 1) & mask`,
  non-negative bit-clearing/right-shifting `w &= w - 1` / `w >>= k`, and non-negative monotone `i += k`).
- Single-predecessor `Branch(IntCompare)` / `Branch(BoolNot(IntCompare))` narrowing along dominated edges
  (including `if 0 <= u <= MAX_U32:` and spliced `check.arg(...)` guards).

Uses proven ranges to:
1. Mark `IntBinary.checked = False` (dropping `state`) when no s59 overflow / shift / div trap is possible.
2. Mark `IntAbs.checked = False` (dropping `state`) when `lo > -2**59`.
3. Mark `StoreMember.checked = False` (dropping `state`) when the value fits the target primitive C width.
4. Populate `StoreArrayInt.val_fits` and `ArrayAppendInt.val_fits` bitmasks to elide inline store range checks.
5. Fold provably constant `IntCompare` ops to `ConstBool` (cleaned up by the following `FoldConstants` + `SimplifyCfg`).
"""
import typing as ta

from ... import _rt
from ..ir.graphs import Block
from ..ir.graphs import Branch
from ..ir.graphs import ForIter
from ..ir.graphs import Graph
from ..ir.graphs import dominates
from ..ir.graphs import dominators
from ..ir.ops import MEMBER_STORE_LEAVES
from ..ir.ops import ArrayAppendInt
from ..ir.ops import ArrayLen
from ..ir.ops import BisectInt
from ..ir.ops import BoolNot
from ..ir.ops import BoolToInt
from ..ir.ops import BoxInt
from ..ir.ops import ByteArrayItem
from ..ir.ops import BytesItem
from ..ir.ops import BytesSliceToInt
from ..ir.ops import BytesToInt
from ..ir.ops import ConstBool
from ..ir.ops import ConstInt
from ..ir.ops import EnumIdx
from ..ir.ops import IntAbs
from ..ir.ops import IntBinary
from ..ir.ops import IntBitCount
from ..ir.ops import IntBitLength
from ..ir.ops import IntCompare
from ..ir.ops import Length
from ..ir.ops import LoadMember
from ..ir.ops import MaterializeLocal
from ..ir.ops import Op
from ..ir.ops import Ord
from ..ir.ops import RangeIdx
from ..ir.ops import StoreArrayInt
from ..ir.ops import StoreMember
from ..ir.ops import StrOrdItem
from ..ir.ops import StructCheckOffset
from ..ir.ops import StructPack
from ..ir.ops import StructPackInto
from ..ir.ops import StructUnpackByteArray
from ..ir.ops import StructUnpackBytes
from ..ir.ops import UnboxInt
from ..ir.ops import VirtualRangeIter
from ..ir.reps import Rep
from ..ir.values import Phi
from ..ir.values import Value
from .base import Pass


##


_S59_MIN = -(1 << 59)
_S59_MAX = (1 << 59) - 1
_TOP: tuple[int, int] = (_S59_MIN, _S59_MAX)
_LENGTH_MAX: int = _rt.get_long_layout()['compact_value_limit'] - 1

_MEMBER_RANGES: ta.Mapping[str, tuple[int, int]] = {
    'i8': (-128, 127),
    'u8': (0, 255),
    'i16': (-32768, 32767),
    'u16': (0, 65535),
    'i32': (-(1 << 31), (1 << 31) - 1),
    'u32': (0, (1 << 32) - 1),
    'u64': (0, _S59_MAX),
    'i64': _TOP,
}

_NEGATE_COND: ta.Mapping[str, str] = {
    'lt': 'ge',
    'le': 'gt',
    'gt': 'le',
    'ge': 'lt',
    'eq': 'ne',
    'ne': 'eq',
}


def _clamp(lo: int, hi: int) -> tuple[int, int]:
    lo = _S59_MIN if lo < _S59_MIN else (_S59_MAX if lo > _S59_MAX else lo)
    hi = _S59_MIN if hi < _S59_MIN else (_S59_MAX if hi > _S59_MAX else hi)
    return (lo, hi) if lo <= hi else _TOP


def _is_pow2(n: int) -> bool:
    return n > 0 and (n & (n - 1)) == 0


def _val_fits_mask(lo: int, hi: int) -> int:
    fits = 0
    if 0 <= lo and hi <= 255:
        fits |= 1
    if 0 <= lo and hi <= 0xFFFFFFFF:
        fits |= 2
    if -(1 << 31) <= lo and hi <= (1 << 31) - 1:
        fits |= 4
    return fits


def _eval_compare(cond: str, a: Value, ar: tuple[int, int], b: Value, br: tuple[int, int]) -> bool | None:
    if a is b:
        return cond in ('eq', 'le', 'ge')
    alo, ahi = ar
    blo, bhi = br
    if cond == 'lt':
        if ahi < blo:
            return True
        if alo >= bhi:
            return False
    elif cond == 'le':
        if ahi <= blo:
            return True
        if alo > bhi:
            return False
    elif cond == 'gt':
        if alo > bhi:
            return True
        if ahi <= blo:
            return False
    elif cond == 'ge':
        if alo >= bhi:
            return True
        if ahi < blo:
            return False
    elif cond == 'eq':
        if alo == ahi == blo == bhi:
            return True
        if ahi < blo or bhi < alo:
            return False
    elif cond == 'ne':
        if alo == ahi == blo == bhi:
            return False
        if ahi < blo or bhi < alo:
            return True
    return None


def _narrow_compare(
        cond: str,
        ar: tuple[int, int],
        br: tuple[int, int],
) -> tuple[tuple[int, int] | None, tuple[int, int] | None]:
    alo, ahi = ar
    blo, bhi = br
    na: tuple[int, int] = ar
    nb: tuple[int, int] = br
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

    out_a = na if (na != ar and _S59_MIN <= na[0] <= na[1] <= _S59_MAX) else None
    out_b = nb if (nb != br and _S59_MIN <= nb[0] <= nb[1] <= _S59_MAX) else None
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


def _eval_int_binary(
        op: IntBinary,
        ar: tuple[int, int],
        br: tuple[int, int],
) -> tuple[tuple[int, int], bool]:
    """Return `(interval, is_safe_unchecked)` for `IntBinary`."""

    kind = op.op
    alo, ahi = ar
    blo, bhi = br

    if kind == 'add':
        rlo, rhi = alo + blo, ahi + bhi
        safe = _S59_MIN <= rlo and rhi <= _S59_MAX
        return _clamp(rlo, rhi), safe

    if kind == 'sub':
        rlo, rhi = alo - bhi, ahi - blo
        safe = _S59_MIN <= rlo and rhi <= _S59_MAX
        return _clamp(rlo, rhi), safe

    if kind == 'mul':
        c0 = alo * blo
        c1 = alo * bhi
        c2 = ahi * blo
        c3 = ahi * bhi
        rlo = min(c0, c1, c2, c3)
        rhi = max(c0, c1, c2, c3)
        safe = _S59_MIN <= rlo and rhi <= _S59_MAX
        return _clamp(rlo, rhi), safe

    if kind == 'min':
        return (min(alo, blo), min(ahi, bhi)), True

    if kind == 'max':
        return (max(alo, blo), max(ahi, bhi)), True

    if kind == 'and':
        if blo >= 0 and alo >= 0:
            hi_b = bhi if blo == bhi else (1 << bhi.bit_length()) - 1
            hi_a = ahi if alo == ahi else (1 << ahi.bit_length()) - 1
            return (0, min(_S59_MAX, hi_a, hi_b)), True
        if blo >= 0:
            hi_b = bhi if blo == bhi else (1 << bhi.bit_length()) - 1
            return (0, min(_S59_MAX, hi_b)), True
        if alo >= 0:
            hi_a = ahi if alo == ahi else (1 << ahi.bit_length()) - 1
            return (0, min(_S59_MAX, hi_a)), True
        return _TOP, True

    if kind == 'or':
        if alo >= 0 and blo >= 0:
            bits = max(ahi.bit_length(), bhi.bit_length())
            return (max(alo, blo), min(_S59_MAX, (1 << bits) - 1)), True
        return _TOP, True

    if kind == 'xor':
        if alo >= 0 and blo >= 0:
            bits = max(ahi.bit_length(), bhi.bit_length())
            return (0, min(_S59_MAX, (1 << bits) - 1)), True
        return _TOP, True

    if kind == 'rshift':
        if 0 <= blo and bhi < 64:
            rlo = (alo >> blo) if alo < 0 else (alo >> bhi)
            rhi = (ahi >> bhi) if ahi < 0 else (ahi >> blo)
            return _clamp(rlo, rhi), True
        return _TOP, False

    if kind == 'lshift':
        if 0 <= blo and bhi < 59:
            rlo = (alo << bhi) if alo < 0 else (alo << blo)
            rhi = (ahi << blo) if ahi < 0 else (ahi << bhi)
            safe = _S59_MIN <= rlo and rhi <= _S59_MAX
            return _clamp(rlo, rhi), safe
        return _TOP, False

    if kind == 'floordiv':
        if blo >= 1:
            rlo = (alo // blo) if alo < 0 else (alo // bhi)
            rhi = (ahi // bhi) if ahi < 0 else (ahi // blo)
            pow2_c = isinstance(op.args[1], ConstInt) and _is_pow2(op.args[1].value)
            safe = pow2_c or alo >= 0
            return _clamp(rlo, rhi), safe
        return _TOP, False

    if kind == 'mod':
        if blo >= 1:
            rhi = min(ahi, bhi - 1) if alo >= 0 else bhi - 1
            pow2_c = isinstance(op.args[1], ConstInt) and _is_pow2(op.args[1].value)
            safe = pow2_c or alo >= 0
            return _clamp(0, rhi), safe
        return _TOP, False

    return _TOP, False


def _phi_range(
        block: Block,
        phi: Phi,
        idom: dict[Block, Block | None],
        def_range: dict[Value, tuple[int, int]],
        env: dict[Value, tuple[int, int]],
) -> tuple[int, int]:
    init_vals: list[Value] = []
    back_vals: list[Value] = []
    for pred, inc in zip(block.preds, phi.incoming):
        if dominates(idom, block, pred):
            back_vals.append(inc)
        else:
            init_vals.append(inc)

    if not init_vals:
        return _TOP

    if not back_vals:
        lo = _S59_MAX
        hi = _S59_MIN
        for inc in init_vals:
            r = def_range.get(inc)
            if r is None:
                return _TOP
            if r[0] < lo:
                lo = r[0]
            if r[1] > hi:
                hi = r[1]
        return (lo, hi) if lo <= hi else _TOP

    # Loop-header phi: gather bounds from all non-back-edge entry values.
    init_lo = _S59_MAX
    init_hi = _S59_MIN
    for inc in init_vals:
        r = env.get(inc) or def_range.get(inc)
        if r is None:
            return _TOP
        if r[0] < init_lo:
            init_lo = r[0]
        if r[1] > init_hi:
            init_hi = r[1]

    if init_lo < 0:
        return _TOP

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
        return (0, min(_S59_MAX, mask_hi))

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
    # Sound because HIR `IntBinary('add')` traps on `>= 2**59` (never wraps negative).
    mono_ok = True
    for bv in back_vals:
        if bv is phi:
            continue
        if isinstance(bv, IntBinary) and bv.op == 'add':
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
        return (init_lo, _S59_MAX)

    return _TOP


def _get_r(
        v: Value,
        cur: dict[Value, tuple[int, int]],
        def_range: dict[Value, tuple[int, int]],
) -> tuple[int, int]:
    if isinstance(v, ConstInt):
        return (v.value, v.value)
    r = cur.get(v)
    if r is not None:
        return r
    return def_range.get(v, _TOP)


class AnalyzeIntRanges(Pass):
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

        def_range: dict[Value, tuple[int, int]] = {}
        phi_block: dict[Phi, Block] = {phi: b for b in order for phi in b.phis}
        # Symbolic strict/non-strict inequalities from `RangeIdx` against its `VirtualRangeIter` bounds.
        sym_lt: dict[Value, set[Value]] = {}
        sym_ge: dict[Value, set[Value]] = {}
        sym_gt: dict[Value, set[Value]] = {}
        sym_le: dict[Value, set[Value]] = {}
        dead_edges: set[tuple[Block, Block]] = set()
        repl: dict[Value, Value] = {}
        changed = False

        work: list[tuple[Block, dict[Value, tuple[int, int]]]] = [(graph.entry, {})]
        while work:
            block, env = work.pop()

            if block is not graph.entry and block.preds and all((p, block) in dead_edges for p in block.preds):
                for succ in block.successors():
                    dead_edges.add((block, succ))
                ch_list = children[block]
                if ch_list:
                    for child in reversed(ch_list):
                        work.append((child, env))
                continue

            # Narrow single-predecessor branch edges from `idom[block] -> block`.
            local_env: dict[Value, tuple[int, int]] | None = None
            if len(block.preds) == 1:
                pred = block.preds[0]
                term = pred.term
                if isinstance(term, Branch) and term.then is not term.orelse:
                    facts = _extract_branch_facts(term.cond, term.then is block, phi_block)
                    for cmp_op, want in facts:
                        c_eff = cmp_op.cond if want else _NEGATE_COND[cmp_op.cond]
                        va, vb = cmp_op.args[0], cmp_op.args[1]
                        base_env = env if local_env is None else local_env
                        ar = base_env.get(va, def_range.get(va, _TOP))
                        br = base_env.get(vb, def_range.get(vb, _TOP))
                        na, nb = _narrow_compare(c_eff, ar, br)
                        if na is not None or nb is not None:
                            if local_env is None:
                                local_env = dict(env)
                            if na is not None:
                                local_env[va] = na
                            if nb is not None:
                                local_env[vb] = nb

            cur = env if local_env is None else local_env

            is_dag_merge = bool(block.phis) and not any(dominates(idom, block, p) for p in block.preds)
            for phi in block.phis:
                if phi.rep is Rep.INT:
                    live_in: list[Value] | None = None
                    if is_dag_merge and len(phi.incoming) == len(block.preds):
                        live_in = [v for p, v in zip(block.preds, phi.incoming) if (p, block) not in dead_edges]
                    if live_in and len(live_in) < len(phi.incoming):
                        lo = _S59_MAX
                        hi = _S59_MIN
                        for lv in live_in:
                            r_lv = _get_r(lv, cur, def_range)
                            if r_lv[0] < lo:
                                lo = r_lv[0]
                            if r_lv[1] > hi:
                                hi = r_lv[1]
                        pr = (lo, hi) if lo <= hi else _TOP
                    else:
                        pr = _phi_range(block, phi, idom, def_range, cur)
                    def_range[phi] = pr
                    if pr != _TOP:
                        if local_env is None:
                            local_env = dict(env)
                            cur = local_env
                        cur[phi] = pr
                    if live_in:
                        for sym_map in (sym_lt, sym_ge, sym_gt, sym_le):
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
            for op in block.ops:
                new_r: tuple[int, int] | None = None
                if isinstance(op, ConstInt):
                    new_r = (op.value, op.value)

                elif isinstance(op, BoolToInt):
                    new_r = (0, 1)

                elif isinstance(op, Length):
                    new_r = (0, _LENGTH_MAX)

                elif isinstance(op, (ArrayLen, EnumIdx, BisectInt)):
                    new_r = (0, _S59_MAX)

                elif isinstance(op, IntBitCount):
                    new_r = (0, 59) if op.unboxed else (0, _S59_MAX)

                elif isinstance(op, IntBitLength):
                    new_r = (0, 60) if op.unboxed else (0, _S59_MAX)

                elif isinstance(op, Ord):
                    new_r = (0, 255) if op.kind is bytes else (0, 0x10FFFF)

                elif isinstance(op, StrOrdItem):
                    new_r = (0, 0x10FFFF)

                elif isinstance(op, (BytesItem, ByteArrayItem)):
                    new_r = (0, 255)

                elif isinstance(op, (BytesToInt, BytesSliceToInt)):
                    new_r = (0, (1 << 56) - 1)

                elif isinstance(op, LoadMember) and op.rep is Rep.INT:
                    new_r = _MEMBER_RANGES.get(op.kind, _TOP)

                elif isinstance(op, StructCheckOffset):
                    if not op.non_neg and not op.exact:
                        olo, _ = _get_r(op.args[1], cur, def_range)
                        if olo >= 0:
                            op.non_neg = True
                            changed = True
                    new_r = (0, 0) if op.exact else (0, _S59_MAX)

                elif isinstance(op, StructUnpackBytes):
                    if op.rep is Rep.INT:
                        new_r = _MEMBER_RANGES.get(op.kind, _TOP)

                elif isinstance(op, StructUnpackByteArray):
                    if not op.non_neg and not op.exact:
                        olo, _ = _get_r(op.args[1], cur, def_range)
                        if olo >= 0:
                            op.non_neg = True
                            changed = True
                    if op.rep is Rep.INT:
                        new_r = _MEMBER_RANGES.get(op.kind, _TOP)

                elif isinstance(op, (StructPack, StructPackInto)):
                    if isinstance(op, StructPackInto) and not op.non_neg:
                        olo, _ = _get_r(op.args[1], cur, def_range)
                        if olo >= 0:
                            op.non_neg = True
                            changed = True
                    fargs = (
                        op.args[2:2 + len(op.plan.fields)]
                        if isinstance(op, StructPackInto) else op.args
                    )
                    mask = op.checked_mask
                    for fi, (sf, fa) in enumerate(zip(op.plan.fields, fargs)):
                        if not ((mask >> fi) & 1) or fa.rep is not Rep.INT:
                            continue
                        if sf.kind == 'i64':
                            mask &= ~(1 << fi)
                        elif (mr := _MEMBER_RANGES.get(sf.kind)) is not None:
                            vlo, vhi = _get_r(fa, cur, def_range)
                            if mr[0] <= vlo and vhi <= mr[1]:
                                mask &= ~(1 << fi)
                    if mask != op.checked_mask:
                        op.checked_mask = mask
                        changed = True

                elif isinstance(op, UnboxInt) and not op.maybe_null:
                    src = op.args[0]
                    if isinstance(src, BoxInt):
                        new_r = _get_r(src.args[0], cur, def_range)
                    elif isinstance(src, MaterializeLocal) and len(src.args) == 1 and src.args[0].rep is Rep.INT:
                        new_r = _get_r(src.args[0], cur, def_range)
                    else:
                        def_range[op] = _TOP

                elif isinstance(op, RangeIdx):
                    rr = _TOP
                    if len(block.preds) == 1:
                        hdr = block.preds[0]
                        if (
                                isinstance(hdr.term, ForIter) and hdr.term.body is block and
                                len(hdr.term.state.stack) >= 2 and
                                isinstance(vri := hdr.term.state.stack[-2].value, VirtualRangeIter)
                        ):
                            s_lo, s_hi = _get_r(vri.args[0], cur, def_range)
                            e_lo, e_hi = _get_r(vri.args[1], cur, def_range)
                            st_lo, st_hi = _get_r(vri.args[2], cur, def_range)
                            if st_lo >= 1 and s_lo <= e_hi - 1:
                                rr = _clamp(s_lo, e_hi - 1)
                            elif st_hi <= -1 and e_lo + 1 <= s_hi:
                                rr = _clamp(e_lo + 1, s_hi)
                            if st_lo >= 1:
                                sym_ge.setdefault(op, set()).add(vri.args[0])
                                sym_lt.setdefault(op, set()).add(vri.args[1])
                            elif st_hi <= -1:
                                sym_le.setdefault(op, set()).add(vri.args[0])
                                sym_gt.setdefault(op, set()).add(vri.args[1])
                    new_r = rr

                elif isinstance(op, IntAbs):
                    alo, ahi = _get_r(op.args[0], cur, def_range)
                    if alo >= 0:
                        r = (alo, ahi)
                    elif ahi <= 0:
                        r = _clamp(-ahi, -alo)
                    else:
                        r = _clamp(0, max(-alo, ahi))
                    if op.checked and alo > _S59_MIN:
                        op.checked = False
                        op.state = None
                        changed = True
                    new_r = r

                elif isinstance(op, IntBinary):
                    ar = _get_r(op.args[0], cur, def_range)
                    br = _get_r(op.args[1], cur, def_range)
                    r, safe = _eval_int_binary(op, ar, br)
                    if op.checked and safe and op.op not in ('min', 'max', 'and', 'or', 'xor'):
                        op.checked = False
                        op.state = None
                        changed = True
                    new_r = r

                elif isinstance(op, IntCompare):
                    va, vb = op.args[0], op.args[1]
                    const_b = _eval_compare(op.cond, va, _get_r(va, cur, def_range), vb, _get_r(vb, cur, def_range))
                    if const_b is None:
                        cnd = op.cond
                        if vb in sym_lt.get(va, ()) or va in sym_gt.get(vb, ()):
                            const_b = cnd in ('lt', 'le', 'ne')
                        elif va in sym_lt.get(vb, ()) or vb in sym_gt.get(va, ()):
                            const_b = cnd in ('gt', 'ge', 'ne')
                        elif vb in sym_ge.get(va, ()) or va in sym_le.get(vb, ()):
                            if cnd == 'ge':
                                const_b = True
                            elif cnd == 'lt':
                                const_b = False
                        elif va in sym_ge.get(vb, ()) or vb in sym_le.get(va, ()):
                            if cnd == 'le':
                                const_b = True
                            elif cnd == 'gt':
                                const_b = False
                    if const_b is not None:
                        cb = ta.cast(Op, graph.add(graph.arena.alloc(ConstBool, value=const_b)))
                        new_ops.append(cb)
                        repl[op] = cb
                        changed = True
                        continue

                elif isinstance(op, StoreMember) and op.checked and op.kind in MEMBER_STORE_LEAVES:
                    mr = _MEMBER_RANGES.get(op.kind)
                    if mr is not None:
                        vlo, vhi = _get_r(op.args[1], cur, def_range)
                        if mr[0] <= vlo and vhi <= mr[1]:
                            op.checked = False
                            op.state = None
                            changed = True

                elif isinstance(op, StoreArrayInt):
                    vlo, vhi = _get_r(op.args[2], cur, def_range)
                    fits = _val_fits_mask(vlo, vhi)
                    if fits != op.val_fits:
                        op.val_fits = fits
                        changed = True

                elif isinstance(op, ArrayAppendInt):
                    vlo, vhi = _get_r(op.args[1], cur, def_range)
                    fits = _val_fits_mask(vlo, vhi)
                    if fits != op.val_fits:
                        op.val_fits = fits
                        changed = True

                elif op.rep is Rep.INT:
                    def_range[op] = _TOP

                if new_r is not None:
                    def_range[op] = new_r
                    if new_r != _TOP:
                        if local_env is None:
                            local_env = dict(env)
                            cur = local_env
                        cur[op] = new_r

                new_ops.append(op)

            block.ops = new_ops

            bterm = block.term
            if isinstance(bterm, Branch) and bterm.then is not bterm.orelse:
                cv: Value = repl.get(bterm.cond, bterm.cond)
                neg = False
                while isinstance(cv, BoolNot):
                    cv = repl.get(cv.args[0], cv.args[0])
                    neg = not neg
                if isinstance(cv, ConstBool):
                    eff_true = (not cv.value) if neg else cv.value
                    dead_edges.add((block, bterm.orelse if eff_true else bterm.then))

            ch_list = children[block]
            if ch_list:
                for child in reversed(ch_list):
                    work.append((child, cur))

        if repl:
            graph.replace(repl)

        return changed
