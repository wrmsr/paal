"""
If-conversion - the translation of qbe's ``ifopt.c``: replace small if-then[-else] graphlets with sel instructions.
"""
import typing as ta

from ..analysis.cfg import if_graph
from ..analysis.cfg import new_blk
from ..ir.bits import MASK32
from ..ir.bits import MASK64
from ..ir.check import check
from ..ir.check import nn
from ..ir.dump import IrDumper
from ..ir.ops import OCMPL
from ..ir.ops import OCMPL1
from ..ir.ops import OCMPW
from ..ir.ops import OCMPW1
from ..ir.ops import J
from ..ir.ops import O
from ..ir.ops import is_atomic_op
from ..ir.types import CBITS
from ..ir.types import CISGE
from ..ir.types import CISGT
from ..ir.types import CISLE
from ..ir.types import CISLT
from ..ir.types import CIUGE
from ..ir.types import CIUGT
from ..ir.types import CIULE
from ..ir.types import CIULT
from ..ir.types import KL
from ..ir.types import KW
from ..ir.types import RCON
from ..ir.types import RTMP
from ..ir.types import TMP0
from ..ir.types import TMP_LIMIT
from ..ir.types import Blk
from ..ir.types import Fn
from ..ir.types import Ins
from ..ir.types import Phi
from ..ir.types import R
from ..ir.types import Ref
from ..ir.types import kbase
from ..ir.types import kwide
from ..ir.types import ref_type
from ..ir.types import ref_val
from ..ir.types import req
from ..ir.types import rsval
from ..ir.util import ISCMP
from ..ir.util import add_bins
from ..ir.util import add_ins
from ..ir.util import cmpop
from ..ir.util import cmpwlneg
from ..ir.util import get_con
from ..ir.util import idup
from ..ir.util import is_cmp
from ..ir.util import new_tmp
from ..ir.util import nopify
from ..ir.util import phiarg
from .gcm import pinned


##


_MAX_INS = 2
_MAX_PHIS = 2


class _CmpBound(ta.NamedTuple):
    x: Ref
    cls: int
    is_signed: bool
    is_lower: bool
    bound: int


class _RangeMatch(ta.NamedTuple):
    x: Ref
    cls: int
    sub_lo: int | None
    span: int
    cmp_op: int


class _BranchChain(ta.NamedTuple):
    b2: Blk
    is_and: bool
    neg2: bool
    yes: Blk | None
    no: Blk | None


def _cmp_bound(fn: Fn, op: int, a0: Ref, a1: Ref) -> _CmpBound | None:
    """
    If `(op, a0, a1)` is an integer inequality against a constant, return `_CmpBound(x, cls, is_signed, is_lower,
    bound)` representing inclusive `x >= bound` (`is_lower=True`) or `x <= bound` (`is_lower=False`).
    """

    if OCMPW <= op <= OCMPW1:
        k = KW
        c = op - OCMPW
        bits = 32

    elif OCMPL <= op <= OCMPL1:
        k = KL
        c = op - OCMPL
        bits = 64

    else:
        return None

    if ref_type(a0) == RTMP and ref_val(a0) >= TMP0 and ref_type(a1) == RCON:
        x = a0
        con = fn.con[ref_val(a1)]

    elif ref_type(a1) == RTMP and ref_val(a1) >= TMP0 and ref_type(a0) == RCON:
        x = a1
        con = fn.con[ref_val(a0)]
        c = cmpop(c)

    else:
        return None

    if con.type != CBITS or type(con.bits) is not int:
        return None

    mask = (1 << bits) - 1
    u = con.bits & mask
    half = 1 << (bits - 1)
    s = u - (1 << bits) if u >= half else u
    smin = -half
    smax = half - 1

    if c == CISGE:
        return _CmpBound(x, k, True, True, s)

    if c == CISGT:
        return _CmpBound(x, k, True, True, s + 1) if s < smax else None

    if c == CISLE:
        return _CmpBound(x, k, True, False, s)

    if c == CISLT:
        return _CmpBound(x, k, True, False, s - 1) if s > smin else None

    if c == CIUGE:
        return _CmpBound(x, k, False, True, u)

    if c == CIUGT:
        return _CmpBound(x, k, False, True, u + 1) if u < mask else None

    if c == CIULE:
        return _CmpBound(x, k, False, False, u)

    if c == CIULT:
        return _CmpBound(x, k, False, False, u - 1) if u > 0 else None

    return None


def _match_range_ops(
        fn: Fn,
        op1: int,
        a10: Ref,
        a11: Ref,
        op2: int,
        a20: Ref,
        a21: Ref,
        *,
        is_and: bool,
) -> _RangeMatch | None:
    """
    Match `(x >= lo) && (x <= hi)` (`is_and=True`) or `(x < lo) || (x > hi)` (`is_and=False`) on the same operand `x`.
    Returns `_RangeMatch(x, cls, sub_lo, span, cmp_op)` where `sub_lo` is None if no `sub` instruction is needed
    (`span == 0` or `lo == 0`), and `cmp_op` is `ceqw/ceql`, `cnew/cnel`, `culew/culel`, or `cugtw/cugtl`.
    """

    if not is_and:
        if not ((OCMPW <= op1 <= OCMPW1) or (OCMPL <= op1 <= OCMPL1)):
            return None
        if not ((OCMPW <= op2 <= OCMPW1) or (OCMPL <= op2 <= OCMPL1)):
            return None
        op1 = cmpwlneg(op1)
        op2 = cmpwlneg(op2)

    b1 = _cmp_bound(fn, op1, a10, a11)
    b2 = _cmp_bound(fn, op2, a20, a21)
    if b1 is None or b2 is None:
        return None

    x1, k1, sg1, is_lo1, v1 = b1
    x2, k2, sg2, is_lo2, v2 = b2
    if not req(x1, x2) or k1 != k2 or sg1 != sg2 or is_lo1 == is_lo2:
        return None

    lo, hi = (v1, v2) if is_lo1 else (v2, v1)
    span = hi - lo
    bits = 32 if k1 == KW else 64
    mask = (1 << bits) - 1
    if span < 0 or span >= mask:
        return None

    if span == 0:
        cmp_op = (O.ceqw if k1 == KW else O.ceql) if is_and else (O.cnew if k1 == KW else O.cnel)
        return _RangeMatch(x1, k1, None, lo & mask, cmp_op)

    cmp_op = (O.culew if k1 == KW else O.culel) if is_and else (O.cugtw if k1 == KW else O.cugtl)
    if lo == 0:
        return _RangeMatch(x1, k1, None, span, cmp_op)

    return _RangeMatch(x1, k1, lo & mask, span, cmp_op)


def _emit_range_ins(
        fn: Fn,
        res_cls: int,
        res_to: Ref,
        x: Ref,
        k: int,
        sub_lo: int | None,
        span: int,
        cmp_op: int,
) -> list[Ins]:
    if sub_lo is None:
        ci = Ins(cmp_op, res_cls, res_to, x, get_con(span, fn))
        fn.tmp[ref_val(res_to)].def_ = ci
        return [ci]

    diff = new_tmp('rng', k, fn)
    si = Ins(O.sub, k, diff, x, get_con(sub_lo, fn))
    ci = Ins(cmp_op, res_cls, res_to, diff, get_con(span, fn))
    fn.tmp[ref_val(diff)].def_ = si
    fn.tmp[ref_val(res_to)].def_ = ci
    return [si, ci]


def fold_range_branches(fn: Fn) -> int:
    """
    Collapse chained constant-bound range branches (`if (x >= lo && x <= hi)` or `if (x < lo || x > hi)`) into a
    single `(x - lo) <=u (hi - lo)` (or `>u`) branch. Requires fresh counts; breaks CFG and uses when non-zero.
    """

    changed = 0
    tmp = fn.tmp
    for b1 in fn.rpo:
        if b1.jmp.type != J.jnz or not b1.ins:
            continue

        r1 = b1.jmp.arg
        if ref_type(r1) != RTMP or ref_val(r1) < TMP0:
            continue

        t1 = tmp[ref_val(r1)]
        if t1.nuse != 1 or t1.ndef != 1 or t1.bid != b1.id or t1.def_ is None:
            continue

        i1 = t1.def_
        if not ((OCMPW <= i1.op <= OCMPW1) or (OCMPL <= i1.op <= OCMPL1)):
            continue

        # Locate i1 in b1.ins and verify no calls/atomics follow it.
        p1 = -1
        for idx in range(len(b1.ins) - 1, -1, -1):
            if b1.ins[idx] is i1:
                p1 = idx
                break
            if b1.ins[idx].op in (O.call, O.coldmap) or is_atomic_op(b1.ins[idx].op):
                p1 = -2
                break
        if p1 < 0:
            continue

        s1, s2 = b1.s1, b1.s2
        if s1 is None or s2 is None or s1 is s2:
            continue

        # Inspect whether s1 (AND-chain) or s2 (OR-chain) is a single-compare forwarding block.
        cand: _BranchChain | None = None
        if s1.npred == 1 and s1.phi is None and s1.jmp.type == J.jnz and s1 is not b1:
            if s1.s2 is s2:
                cand = _BranchChain(s1, True, False, s1.s1, s2)
            elif s1.s1 is s2:
                cand = _BranchChain(s1, True, True, s1.s2, s2)

        if cand is None and s2.npred == 1 and s2.phi is None and s2.jmp.type == J.jnz and s2 is not b1:
            if s2.s1 is s1:
                cand = _BranchChain(s2, False, False, s1, s2.s2)
            elif s2.s2 is s1:
                cand = _BranchChain(s2, False, True, s1, s2.s1)

        if cand is None:
            continue

        b2, is_and, neg2, yes, no = cand
        if yes is None or no is None or yes is no or yes.phi is not None or no.phi is not None:
            continue

        real_ins = [ins for ins in b2.ins if ins.op not in (O.nop, O.dbgloc)]
        if len(real_ins) != 1:
            continue

        i2 = real_ins[0]
        if not req(i2.to, b2.jmp.arg) or ref_type(i2.to) != RTMP or ref_val(i2.to) < TMP0:
            continue

        if tmp[ref_val(i2.to)].nuse != 1:
            continue

        op2 = i2.op
        if not ((OCMPW <= op2 <= OCMPW1) or (OCMPL <= op2 <= OCMPL1)):
            continue

        if neg2:
            op2 = cmpwlneg(op2)

        m = _match_range_ops(fn, i1.op, i1.arg0, i1.arg1, op2, i2.arg0, i2.arg1, is_and=is_and)
        if m is None:
            continue

        x, k, sub_lo, span, cmp_op = m
        new_cmp = new_tmp('rcmp', KW, fn)
        new_ins = _emit_range_ins(fn, KW, new_cmp, x, k, sub_lo, span, cmp_op)
        b1.ins[p1:p1 + 1] = new_ins
        b1.jmp.arg = new_cmp
        b1.s1 = yes
        b1.s2 = no
        changed += 1

    return changed


def fold_guarded_updates(fn: Fn) -> int:
    """
    Reuse flags from a guarded integer update after selection. For positive d, x < d+1 is
    exactly a borrow or a zero result from x-d (signed comparisons use the signed flags).
    Likewise x == -d is a zero result from x+d. Only hoist the arithmetic, never the store.
    Single-entry blocks leave the result available on every path to its original use.
    """

    changed = 0
    for b in fn.rpo:
        jt = b.jmp.type
        if jt not in (J.jfiult, J.jfislt, J.jfieq, J.jfine) or not b.ins:
            continue
        cmp = b.ins[-1]
        if cmp.op == O.xcmp:
            x, limit = cmp.arg1, cmp.arg0
        elif cmp.op in (O.acmp, O.acmn):
            x, limit = cmp.arg0, cmp.arg1
        else:
            continue
        if cmp.to != R or not TMP0 <= x < TMP_LIMIT or ref_type(limit) != RCON or b.s1 is b.s2:
            continue

        inc = jt == J.jfieq or jt == J.jfine
        s = b.s1 if jt == J.jfine else b.s2
        if s is None or s.npred != 1 or s.phi is not None:
            continue
        # An increment often has a second guard, e.g. a test for the owning thread.
        # Cross only a short comparison block and keep its flags and both edges intact.
        if inc and s.jmp.type == J.jfine:
            if not s.ins or s.ins[-1].op not in (O.xcmp, O.acmp):
                continue
            if len(s.ins) != 1 and not (len(s.ins) == 2 and s.ins[0].op == O.load and s.ins[0].to != x):
                continue
            s = s.s2
            if s is None or s.npred != 1 or s.phi is not None:
                continue
        if len(s.ins) != 2 or s.jmp.type != J.jmp:
            continue
        update, store = s.ins
        if (
                update.op != (O.add if inc else O.sub) or cmp.cls != update.cls or cmp.cls not in (KW, KL) or
                not TMP0 <= update.to < TMP_LIMIT or update.arg0 != x or ref_type(update.arg1) != RCON or
                store.op != (O.storew if cmp.cls == KW else O.storel) or store.arg0 != update.to
        ):
            continue

        threshold = fn.con[ref_val(limit)]
        d = fn.con[ref_val(update.arg1)]
        if threshold.type != CBITS or d.type != CBITS or not 0 < d.bits < 0x7fffffff:
            continue
        if inc:
            if cmp.op == O.xcmp:
                if (threshold.bits + d.bits) & (MASK32 if cmp.cls == KW else MASK64):
                    continue
            elif cmp.op != O.acmn or threshold.bits != d.bits:
                continue
        else:
            if cmp.op == O.acmn or threshold.bits != d.bits + 1:
                continue
            b.jmp.type = J.jfiule if jt == J.jfiult else J.jfisle

        if cmp.op != O.xcmp:
            # AArch64 cmp/cmn are subs/adds with the result discarded. Retain it for the store.
            update.op = cmp.op
        b.ins[-1] = update
        del s.ins[0]
        changed += 1
    return changed


def split_compare_branches(fn: Fn) -> int:
    """
    Branch on single-use integer comparisons directly instead of materializing both booleans,
    combining them and testing the result. Split only the final comparison. Operand evaluation
    (including every load) stays in the original block. Requires counts and breaks CFG and uses.
    """

    changed = 0
    tmp = fn.tmp
    for b in fn.rpo:
        if b.jmp.type != J.jnz or len(b.ins) < 3:
            continue
        combine = b.ins[-1]
        if combine.op not in (O.and_, O.or_) or combine.to != b.jmp.arg:
            continue
        a = combine.arg0
        c = combine.arg1
        if not all(TMP0 <= r < TMP_LIMIT and tmp[r].nuse == tmp[r].ndef == 1 for r in (a, c, combine.to)):
            continue
        last = b.ins[-2]
        if last.to == a:
            a, c = c, a
        if last.to != c or tmp[a].bid != b.id:
            continue
        first = tmp[a].def_
        if first is None:
            continue
        ok1, k1, _ = is_cmp(first.op)
        ok2, k2, _ = is_cmp(last.op)
        if not (ok1 and ok2 and k1 in (KW, KL) and k2 in (KW, KL)):
            continue
        if any(ref_type(r) != RCON and not TMP0 <= r < TMP_LIMIT for r in (last.arg0, last.arg1)):
            continue
        s1, s2 = b.s1, b.s2
        if s1 is None or s2 is None or s1 is s2 or s1.phi is not None or s2.phi is not None:
            continue

        # if (a & c) X else if (c) Y else Z  =>  if (!c) Z else if (a) X else Y.
        # The repeated comparison's block can test a instead. Both expressions' inputs are
        # still evaluated once in the original order.
        if (
                combine.op == O.and_ and b.ins[-3] is first and
                s2.npred == 1 and len(s2.ins) == 1 and s2.jmp.type == J.jnz and
                s2.s2 is not None and s2.s2.phi is None and
                all(ref_type(r) == RCON or TMP0 <= r < TMP_LIMIT for r in (first.arg0, first.arg1))
        ):
            repeat = s2.ins[0]
            if (
                    repeat.op == last.op and repeat.arg0 == last.arg0 and repeat.arg1 == last.arg1 and
                    repeat.to == s2.jmp.arg and TMP0 <= repeat.to < TMP_LIMIT and tmp[repeat.to].nuse == 1
            ):
                b.ins[-3:] = [last]
                b.jmp.arg = c
                b.s1, b.s2 = s2, s2.s2
                s2.ins[0] = first
                s2.jmp.arg = a
                s2.s1, s2.s2 = s1, s2.s1
                changed += 1
                continue

        other = new_blk(fn)
        other.name = f'cmp.{b.name}'
        other.loop = b.loop
        other.link = b.link
        b.link = other
        other.ins = [last]
        other.jmp.type = J.jnz
        other.jmp.arg = c
        other.s1, other.s2 = s1, s2
        del b.ins[-2:]
        b.jmp.arg = a
        if combine.op == O.and_:
            b.s1 = other
        else:
            b.s2 = other
        changed += 1
    return changed


def thread_phi_branches(fn: Fn) -> int:
    """
    Bypass a block that only merges a condition and branches on it. A constant input chooses
    the edge directly. Move a variable test only to a predecessor that has no test of its own.
    Walking backwards exposes chains of short-circuit expressions. Breaks CFG and uses.
    """

    changed = 0
    for b in reversed(fn.rpo):
        p = b.phi
        if p is None or p.link is not None or b.ins or b.jmp.type != J.jnz or b.jmp.arg != p.to:
            continue
        yes, no = b.s1, b.s2
        if (
                yes is None or no is None or yes.phi is not None or no.phi is not None or
                p.cls not in (KW, KL) or fn.tmp[p.to].nuse != 1
        ):
            continue
        for pred, r in zip(p.blk, p.arg):
            if pred.targets is not None:
                break
            if ref_type(r) == RCON and fn.con[ref_val(r)].type == CBITS:
                continue
            if pred.jmp.type != J.jmp or not TMP0 <= r < TMP_LIMIT:
                break
        else:
            for pred, r in zip(p.blk, p.arg):
                if ref_type(r) == RCON:
                    target = yes if fn.con[ref_val(r)].bits & MASK32 else no
                    if pred.s1 is b:
                        pred.s1 = target
                    if pred.s2 is b:
                        pred.s2 = target
                else:
                    pred.jmp.type = J.jnz
                    pred.jmp.arg = r
                    pred.s1, pred.s2 = yes, no
            changed += 1
    return changed


def place_compares(fn: Fn) -> int:
    """
    Restore branch-only integer compares to the end of their block after GCM/rematerialization (docs/67). Selection
    can then use flags directly, avoiding setcc/movzx/test. Requires fresh uses and instruction indices; preserves
    both. Do not carry operands across a call or move comparisons of physical registers or memory.
    """

    moved = 0
    b = fn.start
    while b is not None:
        r = b.jmp.arg
        if b.jmp.type != J.jnz or ref_type(r) != RTMP or ref_val(r) < TMP0:
            b = b.link
            continue
        t = fn.tmp[ref_val(r)]
        i = t.def_
        if t.nuse != 1 or t.ndef != 1 or t.bid != b.id or i is None:
            b = b.link
            continue
        ok, kind, _ = is_cmp(i.op)
        if not ok or kind not in (KW, KL) or i.iid == len(b.ins) - 1:
            b = b.link
            continue
        if any(ref_type(a) != RCON and (ref_type(a) != RTMP or ref_val(a) < TMP0) for a in (i.arg0, i.arg1)):
            b = b.link
            continue
        p = i.iid
        if any(j.op in (O.call, O.coldmap) or is_atomic_op(j.op) for j in b.ins[p + 1:]):
            b = b.link
            continue
        del b.ins[p]
        b.ins.append(i)
        for n in range(p, len(b.ins)):
            b.ins[n].iid = n
        moved += 1
        b = b.link

    return moved


class _Ifconvert:
    def __init__(self, *, dumper: IrDumper | None = None) -> None:
        super().__init__()

        self._dumper = dumper
        self._nuse: list[int] | None = None

    def _get_nuse(self, fn: Fn) -> list[int]:
        if self._nuse is not None:
            return self._nuse

        counts = [0] * len(fn.tmp)
        cold_sites = fn.cold_sites
        b = fn.start
        while b is not None:
            p = b.phi
            while p is not None:
                for a in p.arg:
                    if ref_type(a) == RTMP and (rv := ref_val(a)) >= TMP0:
                        counts[rv] += 1
                p = p.link

            for i in b.ins:
                if i.op == O.nop:
                    continue

                if i.op == O.coldmap:
                    for vr in cold_sites[rsval(i.arg0)].vals:
                        if ref_type(vr) == RTMP and (rv := ref_val(vr)) >= TMP0:
                            counts[rv] += 1
                    continue

                if ref_type(i.arg0) == RTMP and (rv0 := ref_val(i.arg0)) >= TMP0:
                    counts[rv0] += 1

                if ref_type(i.arg1) == RTMP and (rv1 := ref_val(i.arg1)) >= TMP0:
                    counts[rv1] += 1

            if ref_type(b.jmp.arg) == RTMP and (rvj := ref_val(b.jmp.arg)) >= TMP0:
                counts[rvj] += 1

            b = b.link

        self._nuse = counts
        return counts

    def _is_bool_ref(self, fn: Fn, r: Ref) -> bool:
        rt = ref_type(r)
        if rt == RCON:
            c = fn.con[ref_val(r)]
            return c.type == CBITS and c.bits in (0, 1)

        if rt != RTMP or ref_val(r) < TMP0:
            return False

        d = fn.tmp[ref_val(r)].def_
        if d is None:
            return False

        if ISCMP[d.op][0]:
            return True

        if d.op == O.copy:
            return self._is_bool_ref(fn, d.arg0)

        if d.op in (O.and_, O.or_):
            return self._is_bool_ref(fn, d.arg0) and self._is_bool_ref(fn, d.arg1)

        return False

    def _is_con_val(self, fn: Fn, r: Ref, target: int) -> bool:
        if ref_type(r) != RCON:
            return False
        c = fn.con[ref_val(r)]
        return c.type == CBITS and c.bits == target

    def _fits_cls(self, fn: Fn, r: Ref, cls: int) -> bool:
        if not kwide(cls):
            return True
        if ref_type(r) != RTMP or ref_val(r) < TMP0:
            return True
        return bool(kwide(fn.tmp[ref_val(r)].cls))

    def _okbranch(self, b: Blk) -> bool:
        n = 0
        for i in b.ins:
            if i.op != O.dbgloc:
                if pinned(i):
                    return False
                if i.op != O.nop:
                    n += 1

        return n <= _MAX_INS

    def _okjoin(self, fn: Fn, b: Blk) -> bool:
        n = 0
        p = b.phi
        while p is not None:
            if kbase(p.cls) != 0:
                return False
            n += 1
            p = p.link

        if n > _MAX_PHIS:
            return False

        # Leave single branch-only condition phis (`if (a && b)` / `if (a || b)`) for `thread_phi_branches` and
        # `fold_range_branches` when `thread_phi_branches` can actually thread the block (neither target has phis).
        if (
                n == 1 and
                b.phi is not None and
                b.jmp.type == J.jnz and
                req(b.jmp.arg, b.phi.to) and
                b.s1 is not None and
                b.s2 is not None and
                b.s1.phi is None and
                b.s2.phi is None and
                not any(i.op not in (O.nop, O.dbgloc) for i in b.ins) and
                ref_type(b.phi.to) == RTMP and
                ref_val(b.phi.to) >= TMP0 and
                self._get_nuse(fn)[ref_val(b.phi.to)] == 1
        ):
            return False

        return True

    def _okgraph(self, fn: Fn, ifb: Blk, thenb: Blk, elseb: Blk, joinb: Blk) -> bool:
        if joinb.npred != 2 or not self._okjoin(fn, joinb):
            return False
        check(thenb is not elseb)
        if thenb is not ifb and (thenb.name.endswith(('.cold', '.unlikely')) or not self._okbranch(thenb)):
            return False
        if elseb is not ifb and (elseb.name.endswith(('.cold', '.unlikely')) or not self._okbranch(elseb)):
            return False
        return True

    def _try_bool_phi(
            self,
            fn: Fn,
            cond: Ref,
            p: Phi,
            t_arg: Ref,
            e_arg: Ref,
            ins: list[Ins],
    ) -> bool:
        if not self._is_bool_ref(fn, cond):
            return False

        cond_def = fn.tmp[ref_val(cond)].def_ if (ref_type(cond) == RTMP and ref_val(cond) >= TMP0) else None

        if self._is_con_val(fn, e_arg, 0) and self._is_bool_ref(fn, t_arg):
            t_def = fn.tmp[ref_val(t_arg)].def_ if (ref_type(t_arg) == RTMP and ref_val(t_arg) >= TMP0) else None
            if cond_def is not None and t_def is not None:
                m = _match_range_ops(
                    fn,
                    cond_def.op,
                    cond_def.arg0,
                    cond_def.arg1,
                    t_def.op,
                    t_def.arg0,
                    t_def.arg1,
                    is_and=True,
                )
                if m is not None:
                    nuse = self._get_nuse(fn)
                    dead_refs: list[Ref] = []
                    if nuse[ref_val(cond)] == 1:
                        dead_refs.append(cond)
                    if nuse[ref_val(t_arg)] == 1:
                        dead_refs.append(t_arg)
                    if dead_refs:
                        for ci in ins:
                            if any(req(ci.to, dr) for dr in dead_refs):
                                nopify(ci)
                    x, k, sub_lo, span, cmp_op = m
                    for ri in _emit_range_ins(fn, p.cls, p.to, x, k, sub_lo, span, cmp_op):
                        add_ins(ins, ri)
                    return True

            if self._fits_cls(fn, cond, p.cls) and self._fits_cls(fn, t_arg, p.cls):
                if req(cond, t_arg) or self._is_con_val(fn, t_arg, 1):
                    ai = Ins(O.copy, p.cls, p.to, cond, R)
                elif self._is_con_val(fn, t_arg, 0):
                    ai = Ins(O.copy, p.cls, p.to, t_arg, R)
                else:
                    ai = Ins(O.and_, p.cls, p.to, cond, t_arg)
                fn.tmp[ref_val(p.to)].def_ = ai
                add_ins(ins, ai)
                return True

        if self._is_con_val(fn, t_arg, 1) and self._is_bool_ref(fn, e_arg):
            e_def = fn.tmp[ref_val(e_arg)].def_ if (ref_type(e_arg) == RTMP and ref_val(e_arg) >= TMP0) else None
            if cond_def is not None and e_def is not None:
                m = _match_range_ops(
                    fn,
                    cond_def.op,
                    cond_def.arg0,
                    cond_def.arg1,
                    e_def.op,
                    e_def.arg0,
                    e_def.arg1,
                    is_and=False,
                )
                if m is not None:
                    nuse = self._get_nuse(fn)
                    dead_refs_or: list[Ref] = []
                    if nuse[ref_val(cond)] == 1:
                        dead_refs_or.append(cond)
                    if nuse[ref_val(e_arg)] == 1:
                        dead_refs_or.append(e_arg)
                    if dead_refs_or:
                        for ci in ins:
                            if any(req(ci.to, dr) for dr in dead_refs_or):
                                nopify(ci)
                    x, k, sub_lo, span, cmp_op = m
                    for ri in _emit_range_ins(fn, p.cls, p.to, x, k, sub_lo, span, cmp_op):
                        add_ins(ins, ri)
                    return True

            if self._fits_cls(fn, cond, p.cls) and self._fits_cls(fn, e_arg, p.cls):
                if req(cond, e_arg) or self._is_con_val(fn, e_arg, 0):
                    oi = Ins(O.copy, p.cls, p.to, cond, R)
                elif self._is_con_val(fn, e_arg, 1):
                    oi = Ins(O.copy, p.cls, p.to, e_arg, R)
                else:
                    oi = Ins(O.or_, p.cls, p.to, cond, e_arg)
                fn.tmp[ref_val(p.to)].def_ = oi
                add_ins(ins, oi)
                return True

        return False

    def _convert(self, fn: Fn, ifb: Blk, thenb: Blk, elseb: Blk, joinb: Blk) -> None:
        ins: list[Ins] = []
        add_bins(ins, ifb)
        if thenb is not ifb:
            add_bins(ins, thenb)
        if elseb is not ifb:
            add_bins(ins, elseb)
        check(joinb.npred == 2)

        cond = ifb.jmp.arg
        sel_phis: list[tuple[Phi, Ref, Ref]] = []
        p = joinb.phi
        while p is not None:
            t_arg = phiarg(p, thenb)
            e_arg = phiarg(p, elseb)
            if not self._try_bool_phi(fn, cond, p, t_arg, e_arg, ins):
                sel_phis.append((p, t_arg, e_arg))
            p = p.link

        if sel_phis:
            add_ins(ins, Ins(O.sel0, KW, R, cond, R))
            for sp, t_arg, e_arg in sel_phis:
                add_ins(ins, Ins(O.sel1, sp.cls, sp.to, t_arg, e_arg))

        idup(ifb, ins)
        ifb.jmp.type = J.jmp
        ifb.jmp.arg = R
        ifb.s1 = joinb
        ifb.s2 = None
        joinb.pred = [ifb]
        joinb.phi = None

    def ifconvert(self, fn: Fn) -> bool:
        """Eliminate if-then[-else] graphlets using sel instructions. Needs RPO and preds, breaks CFG and uses."""

        debug_ifopt = self._dumper is not None and self._dumper.flags.ifopt
        if debug_ifopt:
            nn(self._dumper).write('\n> If-conversion:\n')

        self._nuse = None
        changed = False
        ifb = fn.start
        while ifb is not None:
            r = if_graph(ifb)
            if r is not None:
                thenb, elseb, joinb = r
                if self._okgraph(fn, ifb, thenb, elseb, joinb):
                    if debug_ifopt:
                        nn(self._dumper).write(f'    @{ifb.name} -> @{thenb.name}, @{elseb.name} -> @{joinb.name}\n')
                    self._convert(fn, ifb, thenb, elseb, joinb)
                    self._nuse = None
                    changed = True
            ifb = ifb.link

        if debug_ifopt:
            nn(self._dumper).print_fn(fn, '\n> After if-conversion:\n')

        return changed


def ifconvert(fn: Fn, *, dumper: IrDumper | None = None) -> bool:
    return _Ifconvert(dumper=dumper).ifconvert(fn)
