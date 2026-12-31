"""
Global value numbering engine - the translation of qbe's ``gvn.c``.

Composes known-bits/interval fact propagation (`opt/gvn/facts.py`) and algebraic rewrites (`opt/gvn/rewrites.py`)
with value numbering, dominance-indexed use replacement, branch-zero inference, and post-RPO trivial-phi cleanup.
"""
import bisect
import typing as ta

from ...analysis.cfg import dom
from ...analysis.cfg import dom_spans
from ...analysis.cfg import fill_cfg
from ...analysis.cfg import fill_dom
from ...analysis.cfg import fill_loop
from ...analysis.cfg import reachesnotvia
from ...analysis.ssa import add_use
from ...analysis.ssa import fill_use
from ...analysis.ssa import ssacheck
from ...ir import util
from ...ir.bits import MASK32
from ...ir.bits import MASK64
from ...ir.bits import ispow2
from ...ir.check import check
from ...ir.check import die
from ...ir.check import nn
from ...ir.dump import IrDumper
from ...ir.ops import NOP
from ...ir.ops import OCMPL
from ...ir.ops import OCMPL1
from ...ir.ops import J
from ...ir.ops import O
from ...ir.ops import is_ext
from ...ir.ops import optab
from ...ir.types import CBITS
from ...ir.types import CON_Z
from ...ir.types import KL
from ...ir.types import KW
from ...ir.types import KX
from ...ir.types import RCON
from ...ir.types import RTMP
from ...ir.types import TMP0
from ...ir.types import UINS
from ...ir.types import UJMP
from ...ir.types import UPHI
from ...ir.types import USE_BID_MASK
from ...ir.types import USE_TY_SHIFT
from ...ir.types import WSB
from ...ir.types import Blk
from ...ir.types import Fn
from ...ir.types import Ins
from ...ir.types import Phi
from ...ir.types import R
from ...ir.types import Ref
from ...ir.types import Target
from ...ir.types import kwide
from ...ir.types import ref_type
from ...ir.types import ref_val
from ...ir.types import req
from ...ir.types import rsval
from ...ir.types import rtype
from ...ir.util import ISCMP
from ...ir.util import argcls
from ...ir.util import cmpwlneg
from ...ir.util import get_con
from ...ir.util import is_con_bits
from ...ir.util import nopify
from .. import copy
from ..fold import foldref
from ..gcm import PIN
from .facts import CMP_SWAP_W
from .facts import BranchFact
from .facts import IntFact
from .facts import cmp_base_w
from .facts import cmp_const_guard
from .facts import eval_cmp_facts
from .facts import is_int_cmp
from .facts import join_facts
from .facts import meet_facts
from .facts import norm_fact
from .facts import ref_covers_cls
from .facts import transfer_ins_fact
from .facts import trunc_fact_32
from .rewrites import LOAD_EXT_COMPAT
from .rewrites import assoccon
from .rewrites import can_widen_load
from .rewrites import cmpeqz
from .rewrites import norm_commute
from .rewrites import rewrite_cmp_ins
from .rewrites import simplify_rotate


##


# the ops assoccon reassociates: the associative ones, and sub, which it takes for an add
_ASSOC: ta.Sequence[bool] = tuple(optab[O.add if op == O.sub else op].assoc for op in range(NOP))

_ONOP = int(O.nop)


class _UseIndex(ta.NamedTuple):
    nuse: int
    positions: list[int]
    indices: list[int]


class _Gvn:
    def __init__(
            self,
            target: Target,
            *,
            trusted_ir: bool = False,
            dumper: IrDumper | None = None,
            check_abort: ta.Callable[[], None] | None = None,
    ) -> None:
        super().__init__()

        self._target = target
        self._trusted_ir = trusted_ir
        self._dumper = dumper
        self._check_abort = check_abort
        self._first: list[int] | None = None
        self._last: list[int] = []
        self._branch_ranges: list[tuple[int, int, int, int] | None] = []
        self._cfg_changed = False
        self._use_indices: dict[int, _UseIndex] = {}
        self._have_dom_info = False

        self.con01: list[Ref] = [R, R]  # 0 and 1

        # Value table keyed by `(op, cls, arg0, arg1)`. When a function has no `J.jmptab`, each key holds a single
        # `Ins` (matching upstream QBE so 2-way `jnz` diamonds keep full CSE and trivial-phi collapse). When a
        # function has a `J.jmptab`, each key stores `(dom_first, dom_last, jt_scope, ins)` (or a list of such
        # tuples) and only deduplicates within the same switch-arm scope or from a dominating block - preventing GVN
        # + GCM from hoisting speculative per-case arithmetic into the shared `jmptab` dispatch block.
        self._has_jmptab = False
        self._jt_scope: list[int] = []
        self._jt_scope_last_rpo: list[int] = []
        self._gvntbl: dict[
            int | tuple[int, int, int, int],
            Ins | tuple[int, int, int, Ins] | list[tuple[int, int, int, Ins]],
        ] = {}

        # The blocks already visited that end in a jnz, by the ref the jnz tests and by the ref whose comparison with
        # zero it tests (cmpeqz): what zeroval asks of a block's dominators. A visited block's jump, and the comparison
        # behind it, do not change again.
        self._jnzs: dict[int, list[Blk]] = {}

        # Context-insensitive def facts per temporary (safe under GVN deduplication + GCM hoisting) and dominating
        # branch-guard fact refinements keyed by the constrained temporary ref.
        self._def_facts: list[IntFact | None] = []
        self._fact_jnzs: dict[int, list[BranchFact]] = {}

    def _def_fact_at(self, fn: Fn, r: Ref, bits: int) -> IntFact | None:
        rt = ref_type(r)
        if rt == RCON:
            c = fn.con[ref_val(r)]
            if c.type == CBITS:
                mask = MASK64 if bits == 64 else MASK32
                v = c.bits & mask
                return IntFact(mask ^ v, v, v, v)
            return None

        if rt == RTMP:
            tv = ref_val(r)
            if tv < TMP0 or tv >= len(self._def_facts):
                return None
            t = fn.tmp[tv]
            if t.cls not in (KW, KL):
                return None
            t_bits = 64 if t.cls == KL else 32
            if bits == 64 and t_bits == 32:
                return None
            f = self._def_facts[tv]
            if f is None:
                return None
            if bits == t_bits:
                return f
            return trunc_fact_32(f)

        return None

    def _fact_in_blk(self, fn: Fn, b: Blk, r: Ref, bits: int) -> IntFact | None:
        f = self._def_fact_at(fn, r, bits)
        guards = self._fact_jnzs.get(r)
        if not guards:
            return f

        mask = MASK64 if bits == 64 else MASK32
        first = self._first
        point = first[b.id] if first is not None else 0
        for g in reversed(guards):
            if bits == 64 and g.bits == 32:
                continue
            d = g.blk
            if first is not None and (bounds := self._branch_ranges[d.id]) is not None:
                lo1, hi1, lo2, hi2 = bounds
                if not (lo1 <= point <= hi1 or lo2 <= point <= hi2):
                    continue
            if d is b or not self._dominates(d, b):
                continue

            gf: IntFact | None = None
            if g.true_fact is not None and self._branchdom(fn, d, nn(d.s1), nn(d.s2), b):
                gf = g.true_fact
            elif g.false_fact is not None and self._branchdom(fn, d, nn(d.s2), nn(d.s1), b):
                gf = g.false_fact
            if gf is None:
                continue
            if bits == 32 and g.bits == 64:
                gf = trunc_fact_32(gf)
            f = meet_facts(f, gf, mask)
        return f

    def _set_def_fact(self, r: Ref, f: IntFact | None) -> None:
        if f is None or ref_type(r) != RTMP:
            return
        tv = ref_val(r)
        if tv >= TMP0 and tv < len(self._def_facts):
            self._def_facts[tv] = f

    def _record_phi_fact(self, fn: Fn, b: Blk, p: Phi) -> None:
        if p.cls not in (KW, KL) or p.narg == 0:
            return
        # Only propagate facts across acyclic merge phis (every predecessor strictly earlier in RPO).
        for k in range(p.narg):
            if p.blk[k].id >= b.id:
                return
        bits = 64 if p.cls == KL else 32
        mask = MASK64 if bits == 64 else MASK32
        acc = self._def_fact_at(fn, p.arg[0], bits)
        if acc is None:
            return
        for k in range(1, p.narg):
            acc = join_facts(acc, self._def_fact_at(fn, p.arg[k], bits), mask)
            if acc is None:
                return
        self._set_def_fact(p.to, acc)

    def _simplify_with_facts(self, fn: Fn, b: Blk, i: Ins) -> bool:
        """Use known-bits and unsigned-interval facts at `b` to fold comparisons, extensions, and bit ops."""

        op = i.op
        cls = i.cls

        if is_int_cmp(op):
            cmp_bits = 64 if OCMPL <= op <= OCMPL1 else 32
            mask = MASK64 if cmp_bits == 64 else MASK32
            sign = 1 << (cmp_bits - 1)
            fa = self._fact_in_blk(fn, b, i.arg0, cmp_bits)
            fb = self._fact_in_blk(fn, b, i.arg1, cmp_bits)
            res = eval_cmp_facts(op, fa, fb, cmp_bits, mask, sign)
            if res is not None:
                self._killins(fn, i, self.con01[res])
                return True
            return False

        if cls not in (KW, KL):
            return False

        bits = 64 if cls == KL else 32
        mask = MASK64 if bits == 64 else MASK32

        if is_ext(op):
            a0 = i.arg0
            if ref_type(a0) == RTMP and ref_val(a0) >= TMP0 and ref_covers_cls(fn, a0, cls):
                fa = self._fact_in_blk(fn, b, a0, bits)
                if fa is not None:
                    lim = (
                        0xFF if op == O.extub else
                        0xFFFF if op == O.extuh else
                        MASK32 if op == O.extuw else
                        0x7F if op == O.extsb else
                        0x7FFF if op == O.extsh else
                        0x7FFFFFFF if op == O.extsw else
                        -1
                    )
                    if fa.umax <= lim:
                        self._killins(fn, i, a0)
                        return True
            return False

        if op == O.and_:
            fa = self._fact_in_blk(fn, b, i.arg0, bits)
            fb = self._fact_in_blk(fn, b, i.arg1, bits)
            if fa is not None or fb is not None:
                za = fa.z0 if fa is not None else 0
                zb = fb.z0 if fb is not None else 0
                if ((~za & mask) & (~zb & mask)) == 0:
                    self._killins(fn, i, CON_Z)
                    return True
                c1 = is_con_bits(fn, i.arg1)
                if c1 is not None and fa is not None:
                    cm = c1 & mask
                    if ((fa.z0 | cm) & mask) == mask and ref_covers_cls(fn, i.arg0, cls):
                        self._killins(fn, i, i.arg0)
                        return True
                    if ((fa.z0 | fa.o1) & cm) == cm:
                        self._killins(fn, i, get_con(fa.o1 & cm, fn))
                        return True
            return False

        if op == O.or_:
            c1 = is_con_bits(fn, i.arg1)
            if c1 is not None:
                fa = self._fact_in_blk(fn, b, i.arg0, bits)
                if fa is not None:
                    cm = c1 & mask
                    if (fa.o1 & cm) == cm and ref_covers_cls(fn, i.arg0, cls):
                        self._killins(fn, i, i.arg0)
                        return True
            return False

        if op == O.sar:
            fa = self._fact_in_blk(fn, b, i.arg0, bits)
            if fa is not None and (fa.z0 & (1 << (bits - 1))):
                i.op = O.shr
            return False

        # General exact-constant collapse for pure arithmetic/bit ops (e.g., `x + 1` inside `if (x == 5)`).
        if PIN[op] == 0 and op != O.copy:
            bf = transfer_ins_fact(fn, i, lambda r, rb: self._fact_in_blk(fn, b, r, rb))
            if bf is not None and bf.umin == bf.umax:
                self._killins(fn, i, get_con(bf.umin, fn))
                return True

        return False

    def _record_branch_facts(self, fn: Fn, b: Blk) -> None:
        cond = b.jmp.arg
        if ref_type(cond) != RTMP or ref_val(cond) < TMP0:
            return

        # Plain `jnz r` proves `r != 0` on `s1` and `r == 0` on `s2` (in KW).
        self._fact_jnzs.setdefault(cond, []).append(
            BranchFact(b, 32, IntFact(0, 0, 1, MASK32), IntFact(MASK32, 0, 0, 0)),
        )

        d = fn.tmp[ref_val(cond)].def_
        if d is None or not is_int_cmp(d.op):
            return

        cmp_bits = 64 if OCMPL <= d.op <= OCMPL1 else 32
        mask = MASK64 if cmp_bits == 64 else MASK32
        sign = 1 << (cmp_bits - 1)
        wop = cmp_base_w(d.op)

        var_r = R
        cv: int | None = None
        if ref_type(d.arg0) == RTMP and ref_val(d.arg0) >= TMP0 and (c1 := is_con_bits(fn, d.arg1)) is not None:
            var_r = d.arg0
            cv = c1 & mask
        elif ref_type(d.arg1) == RTMP and ref_val(d.arg1) >= TMP0 and (c0 := is_con_bits(fn, d.arg0)) is not None:
            var_r = d.arg1
            cv = c0 & mask
            wop = CMP_SWAP_W[wop]

        if cv is None:
            return

        cur_f = self._fact_in_blk(fn, b, var_r, cmp_bits)
        nonneg = cur_f is not None and bool(cur_f.z0 & sign)
        neg_wop = cmp_base_w(cmpwlneg(d.op))
        if var_r == d.arg1:
            neg_wop = CMP_SWAP_W[neg_wop]

        tf = cmp_const_guard(wop, cv, mask, sign, nonneg=nonneg)
        ff = cmp_const_guard(neg_wop, cv, mask, sign, nonneg=nonneg)
        if tf is not None or ff is not None:
            self._fact_jnzs.setdefault(var_r, []).append(BranchFact(b, cmp_bits, tf, ff))

        # Bitmask guard: `ceq/cne (and x, M), C` refines known bits of `x` directly.
        if wop in (O.ceqw, O.cnew):
            vd = fn.tmp[ref_val(var_r)].def_
            if (
                vd is not None and
                vd.op == O.and_ and
                (64 if vd.cls == KL else 32) == cmp_bits and
                ref_type(vd.arg0) == RTMP and
                ref_val(vd.arg0) >= TMP0 and
                (m_raw := is_con_bits(fn, vd.arg1)) is not None
            ):
                m_val = m_raw & mask
                if (cv & ~m_val) == 0:
                    eq_f = norm_fact(m_val & ~cv, cv, 0, mask, mask)
                    ne_f: IntFact | None = None
                    if m_val != 0 and ispow2(m_val):
                        ne_f = norm_fact(0, m_val, 0, mask, mask) if cv == 0 else norm_fact(m_val, 0, 0, mask, mask)
                    bm_tf, bm_ff = (eq_f, ne_f) if wop == O.ceqw else (ne_f, eq_f)
                    if bm_tf is not None or bm_ff is not None:
                        self._fact_jnzs.setdefault(vd.arg0, []).append(BranchFact(b, cmp_bits, bm_tf, bm_ff))

    def _dominates(self, a: Blk, b: Blk) -> bool:
        first = self._first
        if first is None:
            return dom(a, b)
        return first[a.id] <= first[b.id] <= self._last[a.id]

    def _branchdom(self, fn: Fn, bif: Blk, bbr1: Blk, bbr2: Blk, b: Blk) -> bool:
        check(bif.jmp.type == J.jnz)
        return b is not bif and self._dominates(bbr1, b) and not reachesnotvia(fn, bbr2, b, bif)

    def _domzero(self, fn: Fn, d: Blk, b: Blk) -> tuple[bool, int]:
        if self._branchdom(fn, d, nn(d.s1), nn(d.s2), b):
            return True, 0
        if self._branchdom(fn, d, nn(d.s2), nn(d.s1), b):
            return True, 1
        return False, 0

    def _dominated_uses(self, fn: Fn, t: int, b: Blk) -> ta.Iterable[int]:
        """
        Candidate use indices in their original order; filter larger lists by dominance.

        Uses grow until their temporary is eliminated (which drops its index); block ids do not change until
        _rebuildcfg. Scan newly appended uses until the list doubles, then rebuild: repeated replacements must not
        cause a sort for each new use. Short lists keep the simple walk.
        """

        tmp = fn.tmp[t]
        first = self._first
        if first is None or tmp.nuse < 32:
            return range(tmp.nuse)
        index = self._use_indices.get(t)
        uoff = tmp.use_off
        use_tag = fn.use_tag
        if index is None or tmp.nuse < index.nuse or tmp.nuse >= 2 * index.nuse:
            ordered = sorted((first[use_tag[uoff + n] & USE_BID_MASK], n) for n in range(tmp.nuse))
            index = self._use_indices[t] = _UseIndex(
                tmp.nuse,
                [p for p, _ in ordered],
                [n for _, n in ordered],
            )

        lo = bisect.bisect_left(index.positions, first[b.id])
        hi = bisect.bisect_right(index.positions, self._last[b.id])
        if lo == hi and index.nuse == tmp.nuse:
            return ()
        if hi - lo == tmp.nuse:
            return range(tmp.nuse)
        out = sorted(index.indices[lo:hi])
        if index.nuse < tmp.nuse:
            start, end = first[b.id], self._last[b.id]
            out.extend(
                n
                for n in range(index.nuse, tmp.nuse)
                if start <= first[use_tag[uoff + n] & USE_BID_MASK] <= end
            )

        return out

    def _gvndup(self, b: Blk, i: Ins) -> Ins | None:
        a0 = i.arg0
        a1 = i.arg1
        v0 = ref_val(a0)
        v1 = ref_val(a1)
        if v0 < 0x100000 and v1 < 0x100000:
            # Pack (op:8, cls:3, t0:3, v0:20, t1:3, v1:20) into a single 57-bit s59 int (zero tuple alloc; int keys
            # never collide with the rare 4-tuple fallback below).
            key: int | tuple[int, int, int, int] = (
                (i.op << 49)
                | (i.cls << 46)
                | (ref_type(a0) << 43)
                | (v0 << 23)
                | (ref_type(a1) << 20)
                | v1
            )
        else:
            key = (i.op, i.cls, a0, a1)

        tbl = self._gvntbl
        if not self._has_jmptab:
            ii = tbl.get(key)
            if ii is None:
                tbl[key] = i
                return None
            return ta.cast(Ins, ii)

        first = self._first
        bid = b.id
        if first is not None:
            b_pos = first[bid]
            b_last = self._last[bid]
        else:
            b_pos = b_last = bid
        b_scope = self._jt_scope[bid]
        scope_last = self._jt_scope_last_rpo

        entry = tbl.get(key)
        if entry is None:
            tbl[key] = (b_pos, b_last, b_scope, i)
            return None

        if isinstance(entry, tuple):
            e_lo, e_hi, e_sc, e_ins = entry
            if e_sc == b_scope or (e_lo <= b_pos <= e_hi):
                return e_ins
            # Evict in-place if the prior entry is a dominator leaf whose switch-arm scope has finished in RPO.
            if e_lo == e_hi and bid > scope_last[e_sc]:
                tbl[key] = (b_pos, b_last, b_scope, i)
            else:
                tbl[key] = [entry, (b_pos, b_last, b_scope, i)]
            return None

        elist = ta.cast(list[tuple[int, int, int, Ins]], entry)
        for e_lo, e_hi, e_sc, e_ins in elist:
            if e_sc == b_scope or (e_lo <= b_pos <= e_hi):
                return e_ins
        last_e = elist[-1]
        if last_e[0] == last_e[1] and bid > scope_last[last_e[2]]:
            elist[-1] = (b_pos, b_last, b_scope, i)
        else:
            elist.append((b_pos, b_last, b_scope, i))
        return None

    def zeroval(self, fn: Fn, b: Blk, r: Ref, cls: int) -> tuple[bool, int]:
        """
        Infer 0/non-0 value from dominating jnz; returns (ok, z). qbe walks up b's dominators and asks each that ends
        in a jnz whether it tests r; here the blocks that test r are looked up, and the ones that dominate b asked, the
        nearest first - they were visited in rpo, a dominator before what it dominates.
        """

        ds = self._jnzs.get(r)
        if ds is None:
            return False, 0
        first = self._first
        point = first[b.id] if first is not None else 0
        for d in reversed(ds):
            if first is not None and (bounds := self._branch_ranges[d.id]) is not None:
                lo1, hi1, lo2, hi2 = bounds
                if not (lo1 <= point <= hi1 or lo2 <= point <= hi2):
                    continue

            if d is b or not self._dominates(d, b):
                continue

            if req(r, d.jmp.arg) and cls == KW:
                ok, z = self._domzero(fn, d, b)
                if ok:
                    return True, z

            found, arg, cls1, eqval = cmpeqz(fn, d.jmp.arg)
            if found and req(r, arg) and cls == cls1:
                ok, z = self._domzero(fn, d, b)
                if ok:
                    return True, z ^ eqval

        return False, 0

    def _replaceuse(self, fn: Fn, utag: int, uobj: Ins | Phi | None, r1: Ref, r2: Ref) -> None:
        t2 = None
        if ref_type(r2) == RTMP and ref_val(r2) != 0:
            t2 = fn.tmp[ref_val(r2)]
        b = fn.rpo[utag & USE_BID_MASK]
        utype = utag >> USE_TY_SHIFT
        if utype == UPHI:
            p = ta.cast(Phi, nn(uobj))
            for n in range(p.narg):
                if req(p.arg[n], r1):
                    p.arg[n] = r2

            if t2 is not None:
                add_use(fn, t2, UPHI, b, phi=p)

        elif utype == UINS:
            i = ta.cast(Ins, nn(uobj))
            if i.op == O.coldmap:
                svals = fn.cold_sites[rsval(i.arg0)].vals
                for vi in range(len(svals)):
                    if svals[vi] == r1:
                        svals[vi] = r2
                if t2 is not None:
                    add_use(fn, t2, UINS, b, ins=i)
                return
            if i.arg0 == r1:
                i.arg0 = r2
            if i.arg1 == r1:
                i.arg1 = r2
            if t2 is not None:
                add_use(fn, t2, UINS, b, ins=i)

        elif utype == UJMP:
            if req(b.jmp.arg, r1):
                b.jmp.arg = r2
            if t2 is not None:
                add_use(fn, t2, UJMP, b)

        else:
            die('unreachable')

    def _replaceuses(self, fn: Fn, r1: Ref, r2: Ref) -> None:
        check(rtype(r1) == RTMP)
        if r1 == r2:
            return
        t1 = fn.tmp[ref_val(r1)]
        uoff = t1.use_off
        use_tag = fn.use_tag
        use_obj = fn.use_obj
        for un in range(t1.nuse):
            uidx = uoff + un
            self._replaceuse(fn, use_tag[uidx], use_obj[uidx], r1, r2)
        t1.nuse = 0
        self._use_indices.pop(ref_val(r1), None)

    def _dedupphi(self, fn: Fn, b: Blk) -> bool:
        changed = False
        prev = None
        p = b.phi
        while p is not None:
            r = copy.phicopyref(fn, b, p, self.con01)
            if not req(r, R):
                self._replaceuses(fn, p.to, r)
                p.to = R
                changed = True
                if prev is None:
                    b.phi = p.link
                else:
                    prev.link = p.link
            else:
                if self._def_facts:
                    self._record_phi_fact(fn, b, p)
                prev = p

            p = p.link
        return changed

    def _killins(self, fn: Fn, i: Ins, r: Ref) -> None:
        self._replaceuses(fn, i.to, r)
        nopify(i)

    def _simplify_cmp_ext(self, fn: Fn, b: Blk, i: Ins) -> bool:
        """
        In-place compare and extension algebra:
        - `ceq{w,l} (int_cmp a, b), 0` and `xor (int_cmp a, b), 1` -> `cmpwlneg(int_cmp) a, b`
        - `cne{w,l} (cmp a, b), 0` (when widening `w -> l`) -> `cmp a, b` at class `l`
        - `ext{s,u}{b,h,w} (cmp a, b)` (when widening `w -> l`) -> `cmp a, b` at class `l`
        - `ext{s,u}{b,h,w} (load{s,u}{b,h,w} p)` -> widen load class to `l` and eliminate ext.
        Returns True if `i` was killed outright.
        """

        a0 = i.arg0
        if ref_type(a0) != RTMP or ref_val(a0) < TMP0:
            return False

        t0 = fn.tmp[ref_val(a0)]
        d = t0.def_
        if d is None:
            return False

        op = i.op
        if op in (O.ceqw, O.ceql) and req(i.arg1, CON_Z) and is_int_cmp(d.op):
            rewrite_cmp_ins(fn, b, i, cmpwlneg(d.op), d.arg0, d.arg1)
            return False

        if op == O.xor and req(i.arg1, self.con01[1]) and is_int_cmp(d.op):
            rewrite_cmp_ins(fn, b, i, cmpwlneg(d.op), d.arg0, d.arg1)
            return False

        if op in (O.cnew, O.cnel) and req(i.arg1, CON_Z) and ISCMP[d.op][0]:
            if kwide(i.cls) > kwide(t0.cls):
                rewrite_cmp_ins(fn, b, i, d.op, d.arg0, d.arg1)
                return False

            # `cnel` has `hasid=0` in upstream ops.h, so `copyref` will not simplify `cnel (cmp), 0` on its own.
            self._killins(fn, i, a0)
            return True

        if is_ext(op) and kwide(i.cls) > kwide(t0.cls):
            if ISCMP[d.op][0]:
                rewrite_cmp_ins(fn, b, i, d.op, d.arg0, d.arg1)
                return False

            if d.cls == KW and op in LOAD_EXT_COMPAT.get(d.op, ()) and can_widen_load(fn, t0):
                d.cls = KL
                t0.cls = KL
                t0.width = WSB + (d.op - O.loadsb)
                self._killins(fn, i, d.to)
                return True

        return False

    def _dedupins(self, fn: Fn, b: Blk, i: Ins) -> None:
        norm_commute(fn, i)
        op = i.op
        cls = i.cls

        pin = PIN[op]
        if op == _ONOP or pin == 1:
            if op != _ONOP and self._def_facts:
                self._set_def_fact(i.to, transfer_ins_fact(fn, i, lambda r, rb: self._def_fact_at(fn, r, rb)))
            return

        if self._simplify_cmp_ext(fn, b, i):
            return

        simplify_rotate(fn, b, i, has_rotate=self._target.has_rotate)

        if self._def_facts and self._simplify_with_facts(fn, b, i):
            return

        op = i.op
        a0, a1 = i.arg0, i.arg1
        pin = PIN[op]
        int_div = pin == 2 and cls >> 1 == 0

        # (when sel instructions are inserted before gvn, we may want to optimize them here: for now a sel is pinned)
        if ref_type(i.to) == RTMP and ref_val(i.to) == 0:
            check(False)
        if (
                not int_div and
                _ASSOC[op] and
                cls >> 1 == 0 and
                ref_type(a1) == RCON and
                ref_type(a0) == RTMP and
                ref_val(a0) != 0
        ):
            assoccon(fn, b, i)

        r = copy.copyref(fn, b, i, self.con01, self.zeroval)
        if ref_type(r) != RTMP or ref_val(r) != 0:
            self._killins(fn, i, r)
            return

        if ref_type(i.arg0) == RCON:  # (what foldref folds)
            r = foldref(fn, i)
            if ref_type(r) != RTMP or ref_val(r) != 0:
                self._killins(fn, i, r)
                return

        if int_div:
            if self._def_facts:
                self._set_def_fact(i.to, transfer_ins_fact(fn, i, lambda r, rb: self._def_fact_at(fn, r, rb)))
            return
        i1 = self._gvndup(b, i)
        if i1 is not None:
            self._killins(fn, i, i1.to)
        elif self._def_facts:
            self._set_def_fact(i.to, transfer_ins_fact(fn, i, lambda r, rb: self._def_fact_at(fn, r, rb)))

    def _usecls(
            self,
            utype: int,
            uobj: Ins | Phi | None,
            r: Ref,
            cls: int,
            b: Blk,
    ) -> int:
        if utype == UINS:
            i = ta.cast(Ins, nn(uobj))
            k = KX  # widest use
            if req(i.arg0, r):
                k = argcls(i, 0)
            if req(i.arg1, r) and (k == KX or not kwide(k)):
                k = argcls(i, 1)
            # A coldmap's observed values live outside arg0/arg1. It needs the whole temporary.
            return cls if k == KX else k

        if utype == UPHI:
            p = ta.cast(Phi, nn(uobj))
            if req(p.to, R):
                return cls  # eliminated
            return p.cls

        if utype == UJMP:
            return KL if b.jmp.type in (J.retl, J.retc) else KW
        return die('unreachable')

    def _propjnz0(self, fn: Fn, bif: Blk, s0: Blk, snon0: Blk, r: Ref, cls: int) -> None:
        if s0.npred != 1 or rtype(r) != RTMP:
            return
        t = fn.tmp[ref_val(r)]
        use_tag = fn.use_tag
        use_obj = fn.use_obj
        uoff = t.use_off
        if t.nuse == 1:
            utag0 = use_tag[uoff]
            if (utag0 >> USE_TY_SHIFT) == UJMP and fn.rpo[utag0 & USE_BID_MASK] is bif:
                if cls == KW:
                    check(bif.jmp.type == J.jnz)
                return  # _branchdom excludes the branch itself

        for un in self._dominated_uses(fn, ref_val(r), s0):
            uidx = uoff + un
            utag = use_tag[uidx]
            uobj = use_obj[uidx]
            b = fn.rpo[utag & USE_BID_MASK]
            # we may compare an l temp with a w comparison; so check that the use does not involve high bits
            if self._usecls(utag >> USE_TY_SHIFT, uobj, r, t.cls, b) == cls and self._branchdom(fn, bif, s0, snon0, b):
                self._replaceuse(fn, utag, uobj, r, CON_Z)

    def _dedupjmp(self, fn: Fn, b: Blk) -> None:
        if b.jmp.type != J.jnz:
            return

        if not self._have_dom_info:
            self._first, self._last = dom_spans(fn) or (None, [])
            self._branch_ranges = [None] * fn.nblk if self._first is not None else []
            self._have_dom_info = True

        # propagate jmp arg as 0 through s2
        self._propjnz0(fn, b, nn(b.s2), nn(b.s1), b.jmp.arg, KW)
        # propagate cmp eq/ne 0 def of jmp arg as 0
        found, arg, cls, eqval = cmpeqz(fn, b.jmp.arg)
        if found:
            ps = [nn(b.s1), nn(b.s2)]
            self._propjnz0(fn, b, ps[eqval ^ 1], ps[eqval], arg, cls)

        # collapse trivial/constant jnz to jmp
        v = 1
        z = 0
        cond = b.s1 is b.s2
        if not cond:
            vv = is_con_bits(fn, b.jmp.arg)
            if vv is not None:
                v = vv & 0xFFFFFFFF  # jnz tests a word even when fed a long
                cond = True
            else:
                cond, z = self.zeroval(fn, b, b.jmp.arg, KW)
                if not cond and self._def_facts:
                    fj = self._fact_in_blk(fn, b, b.jmp.arg, 32)
                    if fj is not None:
                        if fj.umax == 0:
                            cond, z = True, 1
                        elif fj.umin >= 1 or fj.o1 != 0:
                            cond, z = True, 0

        if cond:
            if v == 0 or z:
                b.s1 = b.s2
            # we later move active ins out of dead blks
            b.s2 = None
            b.jmp.type = J.jmp
            b.jmp.arg = R
            self._cfg_changed = True
            return

        # a jnz for good: zeroval finds it by what it tests
        first = self._first
        if first is not None:
            lo, hi = first[b.id], self._last[b.id]
            s1, s2 = nn(b.s1).id, nn(b.s2).id
            self._branch_ranges[b.id] = (
                max(lo, first[s1]), min(hi, self._last[s1]),
                max(lo, first[s2]), min(hi, self._last[s2]),
            )

        r = b.jmp.arg
        self._jnzs.setdefault(r, []).append(b)
        if found and not req(arg, r):
            self._jnzs.setdefault(arg, []).append(b)
        if self._def_facts:
            self._record_branch_facts(fn, b)

    @staticmethod
    def _no_zeroval(_fn: Fn, _b: Blk, _r: Ref, _cls: int) -> tuple[bool, int]:
        return False, 0

    def _has_trivial_phi(self, fn: Fn) -> bool:
        for n in range(fn.nblk):
            b = fn.rpo[n]
            p = b.phi
            while p is not None:
                r = R
                trivial = True
                for k in range(p.narg):
                    a = p.arg[k]
                    if not req(a, p.to):
                        if req(r, R):
                            r = a
                        elif not req(a, r):
                            trivial = False
                            break

                if trivial and not req(r, R):
                    return True
                p = p.link
        return False

    def _rebuildcfg_live(self, fn: Fn) -> None:
        """
        Rebuild CFG after folding constant branches in post-RPO cleanup, rescuing any pure instruction in newly
        unreachable blocks that is still referenced by a surviving block (e.g. via pass-1 cross-block GVN).
        """

        nblk = fn.nblk
        rpo = list(fn.rpo)
        fill_cfg(fn)

        live_tmps: set[int] = set()
        for b in fn.rpo:
            p = b.phi
            while p is not None:
                for a in p.arg:
                    if ref_type(a) == RTMP and ref_val(a) >= TMP0:
                        live_tmps.add(ref_val(a))
                p = p.link

            for i in b.ins:
                if i.op == O.coldmap:
                    for vr in fn.cold_sites[rsval(i.arg0)].vals:
                        if ref_type(vr) == RTMP and ref_val(vr) >= TMP0:
                            live_tmps.add(ref_val(vr))
                else:
                    if ref_type(i.arg0) == RTMP and ref_val(i.arg0) >= TMP0:
                        live_tmps.add(ref_val(i.arg0))
                    if ref_type(i.arg1) == RTMP and ref_val(i.arg1) >= TMP0:
                        live_tmps.add(ref_val(i.arg1))

            if ref_type(b.jmp.arg) == RTMP and ref_val(b.jmp.arg) >= TMP0:
                live_tmps.add(ref_val(b.jmp.arg))

        rescued: list[Ins] = []
        for n in range(nblk - 1, -1, -1):
            b = rpo[n]
            if b.id != -1:
                continue

            for idx in range(len(b.ins) - 1, -1, -1):
                i = b.ins[idx]
                if (
                        not optab[i.op].pinned and
                        ref_type(i.to) == RTMP and
                        ref_val(i.to) in live_tmps
                ):
                    rescued.append(i)
                    if ref_type(i.arg0) == RTMP and ref_val(i.arg0) >= TMP0:
                        live_tmps.add(ref_val(i.arg0))
                    if ref_type(i.arg1) == RTMP and ref_val(i.arg1) >= TMP0:
                        live_tmps.add(ref_val(i.arg1))

        if rescued:
            s = nn(fn.start)
            for i in reversed(rescued):
                util.add_ins(s.ins, i)

    def _cleanup_trivial_phis(self, fn: Fn, *, cfg_rebuilt: bool) -> bool:
        """
        Eliminate trivial phis exposed by back-edge GVN deduplication or CFG folding, then locally re-normalize and
        fold affected instructions and constant branches so post-GVN invariants (commutative constants in `arg1`,
        two-constant ops folded, constant `jnz` lowered to `jmp`) always hold. Returns whether CFG was rebuilt.
        """

        if not self._has_trivial_phi(fn):
            return False

        rebuilt = False
        need_dom = cfg_rebuilt
        for _ in range(4):
            if need_dom:
                fill_dom(fn)
                need_dom = False

            fill_use(fn)

            # Drop dead pure instructions (in particular unused ops rescued into `fn.start` by pass 1's `_rebuildcfg`
            # whose operands lived in pruned blocks) using a local use-count array so `use_tag`/`use_obj` stay intact.
            live_nuse = [t.nuse for t in fn.tmp]
            dead_any = False
            for n in range(fn.nblk - 1, -1, -1):
                b = fn.rpo[n]
                for idx in range(len(b.ins) - 1, -1, -1):
                    i = b.ins[idx]
                    if (
                            i.op != _ONOP and
                            PIN[i.op] == 0 and
                            ref_type(i.to) == RTMP and
                            (rv := ref_val(i.to)) >= TMP0 and
                            live_nuse[rv] == 0
                    ):
                        if ref_type(i.arg0) == RTMP and (rv0 := ref_val(i.arg0)) >= TMP0:
                            live_nuse[rv0] -= 1
                        if ref_type(i.arg1) == RTMP and (rv1 := ref_val(i.arg1)) >= TMP0:
                            live_nuse[rv1] -= 1
                        nopify(i)
                        dead_any = True

            if dead_any:
                fill_use(fn)

            b_walk = fn.start
            while b_walk is not None:
                p = b_walk.phi
                while p is not None:
                    p.visit = 0
                    p = p.link
                b_walk = b_walk.link

            changed = False
            cfg_changed = False
            for n in range(fn.nblk):
                b = fn.rpo[n]
                if b.phi is not None and self._dedupphi(fn, b):
                    changed = True

                for i in b.ins:
                    if i.op == _ONOP:
                        continue

                    norm_commute(fn, i)
                    if PIN[i.op] == 1:
                        continue

                    if self._simplify_cmp_ext(fn, b, i):
                        changed = True
                        continue

                    r = copy.copyref(fn, b, i, self.con01, self._no_zeroval)
                    if ref_type(r) != RTMP or ref_val(r) != 0:
                        self._killins(fn, i, r)
                        changed = True
                        continue

                    if ref_type(i.arg0) == RCON:
                        r = foldref(fn, i)
                        if ref_type(r) != RTMP or ref_val(r) != 0:
                            self._killins(fn, i, r)
                            changed = True
                            continue

                if b.jmp.type == J.jnz:
                    if b.s1 is b.s2:
                        b.s2 = None
                        b.jmp.type = J.jmp
                        b.jmp.arg = R
                        cfg_changed = True
                        changed = True
                    elif (vv := is_con_bits(fn, b.jmp.arg)) is not None:
                        if (vv & 0xFFFFFFFF) == 0:
                            b.s1 = b.s2
                        b.s2 = None
                        b.jmp.type = J.jmp
                        b.jmp.arg = R
                        cfg_changed = True
                        changed = True

            if cfg_changed:
                self._rebuildcfg_live(fn)
                rebuilt = True
                need_dom = True

            if not changed:
                break

        return rebuilt

    def gvn_ex(self, fn: Fn) -> tuple[bool, bool]:
        """
        Requires rpo pred ssa use; recreates rpo preds when jumps fold; breaks use ssa (GCM fixes ssa).
        Returns `(cfg_rebuilt, loop_weights_changed)`. When `cfg_rebuilt` is False and `loop_weights_changed` is True,
        topology and predecessors are intact while RPO traversal order is stale until the next `fill_cfg`.
        """

        self.con01[0] = get_con(0, fn)
        self.con01[1] = get_con(1, fn)

        # copy.py uses the visit bit
        b_walk = fn.start
        while b_walk is not None:
            p = b_walk.phi
            while p is not None:
                p.visit = 0
                p = p.link
            b_walk = b_walk.link

        loop_changed = fill_loop(fn)
        debug_ssa = self._dumper is not None and self._dumper.flags.ssa
        if copy.narrowpars(fn, debug_ssa=debug_ssa):
            fill_use(fn)
            if not self._trusted_ir:
                ssacheck(fn)

        elif not self._trusted_ir:
            ssacheck(fn)

        b_walk = fn.start
        while b_walk is not None:
            b_walk.visit = 0
            b_walk = b_walk.link

        self._gvntbl = {}
        self._jnzs = {}
        self._def_facts = [None] * fn.ntmp
        self._fact_jnzs = {}
        self._has_jmptab = any(fn.rpo[n].jmp.type == J.jmptab for n in range(fn.nblk))
        if self._has_jmptab:
            spans = dom_spans(fn)
            if spans is not None:
                self._first, self._last = spans
                self._branch_ranges = [None] * fn.nblk
            else:
                self._first, self._last = None, []
                self._branch_ranges = []
            self._have_dom_info = True
            jt_scope = [0] * fn.nblk
            jt_scope_last = [0]
            next_scope = 1
            for n in range(fn.nblk):
                rb = fn.rpo[n]
                idom = rb.idom
                if idom is None:
                    sc = 0
                elif idom.jmp.type == J.jmptab:
                    sc = next_scope
                    next_scope += 1
                    jt_scope_last.append(n)
                else:
                    sc = jt_scope[idom.id]
                    jt_scope_last[sc] = n
                jt_scope[n] = sc
            self._jt_scope = jt_scope
            self._jt_scope_last_rpo = jt_scope_last
        else:
            self._first, self._last = None, []
            self._branch_ranges = []
            self._have_dom_info = False
            self._jt_scope = []
            self._jt_scope_last_rpo = []
        self._use_indices = {}
        self._cfg_changed = False
        abort = self._check_abort
        for n in range(fn.nblk):
            if abort is not None and (n & 127) == 0:
                abort()
            b = fn.rpo[n]
            self._dedupphi(fn, b)
            for i in b.ins:
                self._dedupins(fn, b, i)
            self._dedupjmp(fn, b)

        # The queries above use the existing dominator tree, even as edges are folded. Rebuilding renumbers blocks.
        self._first, self._last = None, []
        self._branch_ranges = []
        self._jt_scope = []
        self._jt_scope_last_rpo = []
        self._has_jmptab = False
        self._use_indices = {}
        self._def_facts = []
        self._fact_jnzs = {}
        rebuilt_cfg = self._cfg_changed
        if rebuilt_cfg:
            self._rebuildcfg_live(fn)
        self._gvntbl = {}
        self._jnzs = {}

        if self._cleanup_trivial_phis(fn, cfg_rebuilt=rebuilt_cfg):
            rebuilt_cfg = True

        if self._dumper is not None and self._dumper.flags.gvn:
            self._dumper.print_fn(fn, '\n> After GVN:\n')

        return rebuilt_cfg, loop_changed

    def gvn_only(self, fn: Fn) -> bool:
        rebuilt_cfg, loop_changed = self.gvn_ex(fn)
        if not rebuilt_cfg and loop_changed:
            fill_cfg(fn)
            return True
        return rebuilt_cfg


def gvn_ex(
        fn: Fn,
        target: Target,
        *,
        trusted_ir: bool = False,
        dumper: IrDumper | None = None,
        check_abort: ta.Callable[[], None] | None = None,
) -> tuple[bool, bool]:
    return _Gvn(target, trusted_ir=trusted_ir, dumper=dumper, check_abort=check_abort).gvn_ex(fn)


def gvn(
        fn: Fn,
        target: Target,
        *,
        trusted_ir: bool = False,
        dumper: IrDumper | None = None,
        check_abort: ta.Callable[[], None] | None = None,
) -> bool:
    return _Gvn(target, trusted_ir=trusted_ir, dumper=dumper, check_abort=check_abort).gvn_only(fn)
