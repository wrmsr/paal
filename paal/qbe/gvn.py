"""
Global value numbering - the translation of qbe's ``gvn.c``.

Subsumes copy elimination and constant folding: per instruction (in rpo) it canonicalizes, reassociates constant
adds (``_assoccon``), tries ``copyref``/``foldref``, then dedups through a table of the live instructions (the dedup
choices are the reference compiler's: the first instruction with a value stands for it). Phis are deduped via
``phicopyref``; jumps are simplified with dominating-branch zero/non-zero inference; instructions still live in killed
blocks are rescued into the start block.
"""
import bisect
import sys
import typing as ta

from . import copy
from . import dump
from . import util
from .bits import MASK32
from .bits import MASK64
from .bits import ispow2
from .cfg import dom
from .cfg import dom_spans
from .cfg import fill_cfg
from .cfg import fill_dom
from .cfg import fill_loop
from .cfg import reachesnotvia
from .check import check
from .check import die
from .check import nn
from .fold import foldint
from .fold import foldref
from .gcm import PIN
from .ops import NOP
from .ops import OCMPL
from .ops import OCMPL1
from .ops import OCMPW
from .ops import OCMPW1
from .ops import J
from .ops import O
from .ops import is_ext
from .ops import optab
from .ssa import add_use
from .ssa import fill_use
from .ssa import ssacheck
from .types import CBITS
from .types import CON_Z
from .types import KL
from .types import KW
from .types import KX
from .types import RCON
from .types import RTMP
from .types import TMP0
from .types import UINS
from .types import UJMP
from .types import UPHI
from .types import USE_BID_MASK
from .types import USE_TY_SHIFT
from .types import WSB
from .types import Blk
from .types import Con
from .types import Fn
from .types import Ins
from .types import Phi
from .types import R
from .types import Ref
from .types import Tmp
from .types import kbase
from .types import kwide
from .types import ref_type
from .types import ref_val
from .types import req
from .types import rsval
from .types import rtype
from .util import ISCMP
from .util import Context
from .util import argcls
from .util import cmpwlneg
from .util import get_con
from .util import is_con_bits
from .util import new_con
from .util import nopify


##


def cmpeqz(fn: Fn, r: Ref) -> tuple[bool, Ref, int, int]:
    """qbe cmpeqz(): (found, arg, cls, eqval) for a cmp eq/ne-0 def of r."""

    if ref_type(r) != RTMP or ref_val(r) == 0:
        return False, R, 0, 0
    i = fn.tmp[ref_val(r)].def_
    if i is not None:
        o = optab[i.op]
        if o.cmpeqwl and req(i.arg1, CON_Z):
            return True, i.arg0, o.argcls[0][i.cls], o.eqval

    return False, R, 0, 0


# the ops _assoccon reassociates: the associative ones, and sub, which it takes for an add
_ASSOC: ta.Sequence[bool] = tuple(optab[O.add if op == O.sub else op].assoc for op in range(NOP))

_ONOP = int(O.nop)

# Sub-64-bit loads whose `KW` result can be widened in place to `KL` to absorb a matching 64-bit extension.
_LOAD_EXT_COMPAT: ta.Mapping[int, frozenset[int]] = frozendict({
    O.loadub: frozenset((O.extub, O.extuh, O.extuw, O.extsh, O.extsw)),
    O.loadsb: frozenset((O.extsb, O.extsh, O.extsw)),
    O.loaduh: frozenset((O.extuh, O.extuw, O.extsw)),
    O.loadsh: frozenset((O.extsh, O.extsw)),
    O.loaduw: frozenset((O.extuw,)),
    O.loadsw: frozenset((O.extsw,)),
})


def _is_int_cmp(op: int) -> bool:
    return (OCMPW <= op <= OCMPW1) or (OCMPL <= op <= OCMPL1)


def _can_widen_load(fn: Fn, t: Tmp) -> bool:
    """Return True if widening a `KW` sub-64-bit load temporary `t` to `KL` preserves every use's typing."""

    uoff = t.use_off
    if uoff < 0:
        return False

    use_tag = fn.use_tag
    use_obj = fn.use_obj
    for un in range(t.nuse):
        uidx = uoff + un
        utype = use_tag[uidx] >> USE_TY_SHIFT
        if utype == UPHI:
            return False

        if utype == UINS:
            u = ta.cast(Ins, nn(use_obj[uidx]))
            if u.op == O.coldmap:
                return False

    return True


class _UseIndex(ta.NamedTuple):
    nuse: int
    positions: list[int]
    indices: list[int]


class _IntFact(ta.NamedTuple):
    z0: int
    o1: int
    umin: int
    umax: int


class _BranchFact(ta.NamedTuple):
    blk: Blk
    bits: int
    true_fact: _IntFact | None
    false_fact: _IntFact | None


def _norm_fact(z0: int, o1: int, umin: int, umax: int, mask: int) -> _IntFact | None:
    z0 &= mask
    o1 &= mask
    if z0 & o1:
        return None

    may1 = (~z0) & mask
    if o1 > umin:
        umin = o1
    if may1 < umax:
        umax = may1
    if umin > umax:
        return None

    diff = umin ^ umax
    var_mask = (1 << diff.bit_length()) - 1 if diff else 0
    fixed = mask ^ var_mask
    o1 |= umin & fixed
    z0 |= (~umin) & fixed

    if z0 == 0 and o1 == 0 and umin == 0 and umax == mask:
        return None
    return _IntFact(z0, o1, umin, umax)


def _meet_facts(a: _IntFact | None, b: _IntFact | None, mask: int) -> _IntFact | None:
    if a is None:
        return b
    if b is None:
        return a
    return _norm_fact(a.z0 | b.z0, a.o1 | b.o1, max(a.umin, b.umin), min(a.umax, b.umax), mask)


def _join_facts(a: _IntFact | None, b: _IntFact | None, mask: int) -> _IntFact | None:
    if a is None or b is None:
        return None
    return _norm_fact(a.z0 & b.z0, a.o1 & b.o1, min(a.umin, b.umin), max(a.umax, b.umax), mask)


def _trunc_fact_32(f: _IntFact) -> _IntFact | None:
    if f.umax <= MASK32:
        return _norm_fact(f.z0 & MASK32, f.o1 & MASK32, f.umin, f.umax, MASK32)
    return _norm_fact(f.z0 & MASK32, f.o1 & MASK32, 0, MASK32, MASK32)


def _ref_covers_cls(fn: Fn, r: Ref, cls: int) -> bool:
    if ref_type(r) != RTMP or ref_val(r) == 0:
        return True
    return kwide(fn.tmp[ref_val(r)].cls) >= kwide(cls)


_CMP_SWAP_W: ta.Mapping[int, int] = frozendict({
    O.ceqw: O.ceqw,
    O.cnew: O.cnew,
    O.cultw: O.cugtw,
    O.culew: O.cugew,
    O.cugtw: O.cultw,
    O.cugew: O.culew,
    O.csltw: O.csgtw,
    O.cslew: O.csgew,
    O.csgtw: O.csltw,
    O.csgew: O.cslew,
})


def _cmp_base_w(op: int) -> int:
    return (op - OCMPL + OCMPW) if OCMPL <= op <= OCMPL1 else op


def _signed_interval(f: _IntFact | None, bits: int, sign: int) -> tuple[int, int]:
    if f is None:
        return -sign, sign - 1
    if f.umax < sign:
        return f.umin, f.umax
    if f.umin >= sign:
        full = 1 << bits
        return f.umin - full, f.umax - full
    return -sign, sign - 1


def _eval_cmp_facts(
        op: int,
        fa: _IntFact | None,
        fb: _IntFact | None,
        bits: int,
        mask: int,
        sign: int,
) -> int | None:
    if fa is None and fb is None:
        return None

    za, oa, lo_a, hi_a = fa if fa is not None else (0, 0, 0, mask)
    zb, ob, lo_b, hi_b = fb if fb is not None else (0, 0, 0, mask)
    wop = _cmp_base_w(op)

    if wop in (O.ceqw, O.cnew):
        disjoint = lo_a > hi_b or lo_b > hi_a or bool((oa & zb) | (za & ob))
        if disjoint:
            return 0 if wop == O.ceqw else 1
        if lo_a == hi_a == lo_b == hi_b:
            return 1 if wop == O.ceqw else 0
        return None

    if wop == O.cultw:
        if hi_a < lo_b:
            return 1
        if lo_a >= hi_b:
            return 0
        return None

    if wop == O.culew:
        if hi_a <= lo_b:
            return 1
        if lo_a > hi_b:
            return 0
        return None

    if wop == O.cugtw:
        if lo_a > hi_b:
            return 1
        if hi_a <= lo_b:
            return 0
        return None

    if wop == O.cugew:
        if lo_a >= hi_b:
            return 1
        if hi_a < lo_b:
            return 0
        return None

    slo_a, shi_a = _signed_interval(fa, bits, sign)
    slo_b, shi_b = _signed_interval(fb, bits, sign)

    if wop == O.csltw:
        if shi_a < slo_b:
            return 1
        if slo_a >= shi_b:
            return 0
        return None

    if wop == O.cslew:
        if shi_a <= slo_b:
            return 1
        if slo_a > shi_b:
            return 0
        return None

    if wop == O.csgtw:
        if slo_a > shi_b:
            return 1
        if shi_a <= slo_b:
            return 0
        return None

    if wop == O.csgew:
        if slo_a >= shi_b:
            return 1
        if shi_a < slo_b:
            return 0
        return None

    return None


def _cmp_const_guard(
        wop: int,
        cv: int,
        mask: int,
        sign: int,
        *,
        nonneg: bool,
) -> _IntFact | None:
    if wop == O.ceqw:
        return _IntFact(mask ^ cv, cv, cv, cv)

    if wop == O.cnew:
        if cv == 0:
            return _IntFact(0, 0, 1, mask)
        if cv == mask:
            return _IntFact(0, 0, 0, mask - 1)
        return None

    if wop == O.cultw:
        return _norm_fact(0, 0, 0, cv - 1, mask) if cv > 0 else None

    if wop == O.culew:
        return _norm_fact(0, 0, 0, cv, mask)

    if wop == O.cugtw:
        return _norm_fact(0, 0, cv + 1, mask, mask) if cv < mask else None

    if wop == O.cugew:
        return _norm_fact(0, 0, cv, mask, mask)

    if wop == O.csltw:
        if cv == 0:
            return _norm_fact(0, sign, sign, mask, mask)
        if nonneg and 0 < cv < sign:
            return _norm_fact(0, 0, 0, cv - 1, mask)
        return None

    if wop == O.cslew:
        if cv == mask:
            return _norm_fact(0, sign, sign, mask, mask)
        if nonneg and 0 <= cv < sign:
            return _norm_fact(0, 0, 0, cv, mask)
        return None

    if wop == O.csgew:
        if cv == 0:
            return _norm_fact(sign, 0, 0, sign - 1, mask)
        if nonneg and 0 < cv < sign:
            return _norm_fact(sign, 0, cv, sign - 1, mask)
        return None

    if wop == O.csgtw:
        if cv == mask:
            return _norm_fact(sign, 0, 0, sign - 1, mask)
        if cv == 0:
            return _norm_fact(sign, 0, 1, sign - 1, mask)
        if nonneg and 0 < cv < sign - 1:
            return _norm_fact(sign, 0, cv + 1, sign - 1, mask)
        return None

    return None


def _transfer_ins_fact(
        fn: Fn,
        i: Ins,
        arg_fact: ta.Callable[[Ref, int], _IntFact | None],
) -> _IntFact | None:
    cls = i.cls
    if cls not in (KW, KL):
        return None

    op = i.op
    bits = 64 if cls == KL else 32
    mask = MASK64 if bits == 64 else MASK32

    if op == O.loadub:
        return _IntFact(mask ^ 0xFF, 0, 0, 0xFF)

    if op == O.loaduh:
        return _IntFact(mask ^ 0xFFFF, 0, 0, 0xFFFF)

    if op == O.loaduw:
        return _IntFact(MASK64 ^ MASK32, 0, 0, MASK32) if bits == 64 else None

    if ISCMP[op][0]:
        return _IntFact(mask ^ 1, 0, 0, 1)

    if op in (O.ctz, O.clz, O.popcnt):
        return _norm_fact(0, 0, 0, bits, mask)

    if op == O.copy:
        return arg_fact(i.arg0, bits)

    if op == O.extub:
        a = arg_fact(i.arg0, 32)
        if a is None:
            return _IntFact(mask ^ 0xFF, 0, 0, 0xFF)
        return _norm_fact(
            (a.z0 & 0xFF) | (mask ^ 0xFF),
            a.o1 & 0xFF,
            a.umin if a.umax <= 0xFF else 0,
            min(a.umax, 0xFF),
            mask,
        )

    if op == O.extuh:
        a = arg_fact(i.arg0, 32)
        if a is None:
            return _IntFact(mask ^ 0xFFFF, 0, 0, 0xFFFF)
        return _norm_fact(
            (a.z0 & 0xFFFF) | (mask ^ 0xFFFF),
            a.o1 & 0xFFFF,
            a.umin if a.umax <= 0xFFFF else 0,
            min(a.umax, 0xFFFF),
            mask,
        )

    if op == O.extuw:
        a = arg_fact(i.arg0, 32)
        if bits == 64:
            if a is None:
                return _IntFact(MASK64 ^ MASK32, 0, 0, MASK32)
            return _norm_fact(a.z0 | (MASK64 ^ MASK32), a.o1, a.umin, a.umax, MASK64)
        return a

    if op == O.extsb:
        a = arg_fact(i.arg0, 32)
        if a is not None and (a.z0 & 0x80):
            return _norm_fact(
                (a.z0 & 0x7F) | (mask ^ 0x7F),
                a.o1 & 0x7F,
                a.umin if a.umax <= 0x7F else 0,
                min(a.umax, 0x7F),
                mask,
            )
        return None

    if op == O.extsh:
        a = arg_fact(i.arg0, 32)
        if a is not None and (a.z0 & 0x8000):
            return _norm_fact(
                (a.z0 & 0x7FFF) | (mask ^ 0x7FFF),
                a.o1 & 0x7FFF,
                a.umin if a.umax <= 0x7FFF else 0,
                min(a.umax, 0x7FFF),
                mask,
            )
        return None

    if op == O.extsw:
        a = arg_fact(i.arg0, 32)
        if bits == 64 and a is not None and (a.z0 & 0x80000000):
            return _norm_fact(a.z0 | (MASK64 ^ 0x7FFFFFFF), a.o1, a.umin, min(a.umax, 0x7FFFFFFF), MASK64)
        return None

    if op == O.and_:
        a = arg_fact(i.arg0, bits)
        b = arg_fact(i.arg1, bits)
        if a is None and b is None:
            return None
        za, oa, _, umax_a = a if a is not None else (0, 0, 0, mask)
        zb, ob, _, umax_b = b if b is not None else (0, 0, 0, mask)
        return _norm_fact(za | zb, oa & ob, 0, min(umax_a, umax_b), mask)

    if op == O.or_:
        a = arg_fact(i.arg0, bits)
        b = arg_fact(i.arg1, bits)
        if a is None and b is None:
            return None
        za, oa, umin_a, umax_a = a if a is not None else (0, 0, 0, mask)
        zb, ob, umin_b, umax_b = b if b is not None else (0, 0, 0, mask)
        return _norm_fact(za & zb, oa | ob, max(umin_a, umin_b), min(mask, umax_a + umax_b), mask)

    if op == O.xor:
        a = arg_fact(i.arg0, bits)
        b = arg_fact(i.arg1, bits)
        if a is None and b is None:
            return None
        za, oa = (a.z0, a.o1) if a is not None else (0, 0)
        zb, ob = (b.z0, b.o1) if b is not None else (0, 0)
        return _norm_fact((za & zb) | (oa & ob), (za & ob) | (oa & zb), 0, mask, mask)

    if op == O.shl:
        cv = is_con_bits(fn, i.arg1)
        if cv is None:
            return None
        sh = cv & (bits - 1)
        a = arg_fact(i.arg0, bits)
        za, oa, umin_a, umax_a = a if a is not None else (0, 0, 0, mask)
        z0 = ((za << sh) | ((1 << sh) - 1)) & mask
        o1 = (oa << sh) & mask
        if (umax_a << sh) <= mask:
            return _norm_fact(z0, o1, umin_a << sh, umax_a << sh, mask)
        return _norm_fact(z0, o1, 0, mask, mask)

    if op == O.shr:
        cv = is_con_bits(fn, i.arg1)
        if cv is None:
            return None
        sh = cv & (bits - 1)
        a = arg_fact(i.arg0, bits)
        za, oa, umin_a, umax_a = a if a is not None else (0, 0, 0, mask)
        hi = (mask ^ ((1 << (bits - sh)) - 1)) if sh > 0 else 0
        return _norm_fact((za >> sh) | hi, oa >> sh, umin_a >> sh, umax_a >> sh, mask)

    if op == O.sar:
        cv = is_con_bits(fn, i.arg1)
        if cv is None:
            return None
        sh = cv & (bits - 1)
        a = arg_fact(i.arg0, bits)
        if a is None:
            return None
        sign = 1 << (bits - 1)
        hi = (mask ^ ((1 << (bits - sh)) - 1)) if sh > 0 else 0
        if a.z0 & sign:
            return _norm_fact((a.z0 >> sh) | hi, a.o1 >> sh, a.umin >> sh, a.umax >> sh, mask)
        if a.o1 & sign:
            return _norm_fact(a.z0 >> sh, (a.o1 >> sh) | hi, (a.umin >> sh) | hi, (a.umax >> sh) | hi, mask)
        return None

    if op == O.add:
        a = arg_fact(i.arg0, bits)
        b = arg_fact(i.arg1, bits)
        if a is None or b is None:
            return None
        z0 = o1 = 0
        if ((~a.z0 & mask) & (~b.z0 & mask)) == 0:
            z0 = a.z0 & b.z0
            o1 = a.o1 | b.o1
        if a.umax + b.umax <= mask:
            return _norm_fact(z0, o1, a.umin + b.umin, a.umax + b.umax, mask)
        if z0 or o1:
            return _norm_fact(z0, o1, 0, mask, mask)
        return None

    if op == O.sub:
        a = arg_fact(i.arg0, bits)
        b = arg_fact(i.arg1, bits)
        if a is not None and b is not None and a.umin >= b.umax:
            return _norm_fact(0, 0, a.umin - b.umax, a.umax - b.umin, mask)
        return None

    if op == O.mul:
        a = arg_fact(i.arg0, bits)
        b = arg_fact(i.arg1, bits)
        if a is None and b is None:
            return None
        za = a.z0 if a is not None else 0
        zb = b.z0 if b is not None else 0
        na = (~za) & mask
        nb = (~zb) & mask
        tza = bits if na == 0 else (na & -na).bit_length() - 1
        tzb = bits if nb == 0 else (nb & -nb).bit_length() - 1
        tz = min(bits, tza + tzb)
        z0 = (1 << tz) - 1
        if a is not None and b is not None and a.umax * b.umax <= mask:
            return _norm_fact(z0, 0, a.umin * b.umin, a.umax * b.umax, mask)
        if z0:
            return _norm_fact(z0, 0, 0, mask, mask)
        return None

    if op == O.udiv:
        cv = is_con_bits(fn, i.arg1)
        if cv is None or (cv & mask) == 0:
            return None
        dm = cv & mask
        a = arg_fact(i.arg0, bits)
        umin_a, umax_a = (a.umin, a.umax) if a is not None else (0, mask)
        return _norm_fact(0, 0, umin_a // dm, umax_a // dm, mask)

    if op == O.urem:
        cv = is_con_bits(fn, i.arg1)
        if cv is None or (cv & mask) == 0:
            return None
        dm = cv & mask
        a = arg_fact(i.arg0, bits)
        umax_a = a.umax if a is not None else mask
        return _norm_fact(0, 0, 0, min(umax_a, dm - 1), mask)

    return None


class _Gvn:
    def __init__(self, ctx: Context) -> None:
        super().__init__()

        self._ctx = ctx
        self._first: list[int] | None = None
        self._last: list[int] = []
        self._branch_ranges: list[tuple[int, int, int, int] | None] = []
        self._cfg_changed = False
        self._use_indices: dict[int, _UseIndex] = {}
        self._have_dom_info = False

        self.con01: list[Ref] = [R, R]  # 0 and 1

        # The instructions that stand for their value, by (op, cls, the two arguments). qbe keeps them in an open
        # addressing hash table; what it finds there - the one instruction equal to the one asked about - is what a
        # dict finds, as an instruction's key does not change once it is in: uses are only rewritten in instructions
        # yet to be visited.
        self._gvntbl: dict[int | tuple[int, int, int, int], Ins] = {}

        # The blocks already visited that end in a jnz, by the ref the jnz tests and by the ref whose comparison with
        # zero it tests (cmpeqz): what zeroval asks of a block's dominators. A visited block's jump, and the comparison
        # behind it, do not change again.
        self._jnzs: dict[int, list[Blk]] = {}

        # Context-insensitive def facts per temporary (safe under GVN deduplication + GCM hoisting) and dominating
        # branch-guard fact refinements keyed by the constrained temporary ref.
        self._def_facts: list[_IntFact | None] = []
        self._fact_jnzs: dict[int, list[_BranchFact]] = {}

    def _def_fact_at(self, fn: Fn, r: Ref, bits: int) -> _IntFact | None:
        rt = ref_type(r)
        if rt == RCON:
            c = fn.con[ref_val(r)]
            if c.type == CBITS:
                mask = MASK64 if bits == 64 else MASK32
                v = c.bits & mask
                return _IntFact(mask ^ v, v, v, v)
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
            return _trunc_fact_32(f)

        return None

    def _fact_in_blk(self, fn: Fn, b: Blk, r: Ref, bits: int) -> _IntFact | None:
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

            gf: _IntFact | None = None
            if g.true_fact is not None and self._branchdom(fn, d, nn(d.s1), nn(d.s2), b):
                gf = g.true_fact
            elif g.false_fact is not None and self._branchdom(fn, d, nn(d.s2), nn(d.s1), b):
                gf = g.false_fact
            if gf is None:
                continue
            if bits == 32 and g.bits == 64:
                gf = _trunc_fact_32(gf)
            f = _meet_facts(f, gf, mask)
        return f

    def _set_def_fact(self, r: Ref, f: _IntFact | None) -> None:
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
            acc = _join_facts(acc, self._def_fact_at(fn, p.arg[k], bits), mask)
            if acc is None:
                return
        self._set_def_fact(p.to, acc)

    def _simplify_with_facts(self, fn: Fn, b: Blk, i: Ins) -> bool:
        """Use known-bits and unsigned-interval facts at `b` to fold comparisons, extensions, and bit ops."""

        op = i.op
        cls = i.cls

        if _is_int_cmp(op):
            cmp_bits = 64 if OCMPL <= op <= OCMPL1 else 32
            mask = MASK64 if cmp_bits == 64 else MASK32
            sign = 1 << (cmp_bits - 1)
            fa = self._fact_in_blk(fn, b, i.arg0, cmp_bits)
            fb = self._fact_in_blk(fn, b, i.arg1, cmp_bits)
            res = _eval_cmp_facts(op, fa, fb, cmp_bits, mask, sign)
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
            if ref_type(a0) == RTMP and ref_val(a0) >= TMP0 and _ref_covers_cls(fn, a0, cls):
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
                    if ((fa.z0 | cm) & mask) == mask and _ref_covers_cls(fn, i.arg0, cls):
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
                    if (fa.o1 & cm) == cm and _ref_covers_cls(fn, i.arg0, cls):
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
            bf = _transfer_ins_fact(fn, i, lambda r, rb: self._fact_in_blk(fn, b, r, rb))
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
            _BranchFact(b, 32, _IntFact(0, 0, 1, MASK32), _IntFact(MASK32, 0, 0, 0)),
        )

        d = fn.tmp[ref_val(cond)].def_
        if d is None or not _is_int_cmp(d.op):
            return

        cmp_bits = 64 if OCMPL <= d.op <= OCMPL1 else 32
        mask = MASK64 if cmp_bits == 64 else MASK32
        sign = 1 << (cmp_bits - 1)
        wop = _cmp_base_w(d.op)

        var_r = R
        cv: int | None = None
        if ref_type(d.arg0) == RTMP and ref_val(d.arg0) >= TMP0 and (c1 := is_con_bits(fn, d.arg1)) is not None:
            var_r = d.arg0
            cv = c1 & mask
        elif ref_type(d.arg1) == RTMP and ref_val(d.arg1) >= TMP0 and (c0 := is_con_bits(fn, d.arg0)) is not None:
            var_r = d.arg1
            cv = c0 & mask
            wop = _CMP_SWAP_W[wop]

        if cv is None:
            return

        cur_f = self._fact_in_blk(fn, b, var_r, cmp_bits)
        nonneg = cur_f is not None and bool(cur_f.z0 & sign)
        neg_wop = _cmp_base_w(cmpwlneg(d.op))
        if var_r == d.arg1:
            neg_wop = _CMP_SWAP_W[neg_wop]

        tf = _cmp_const_guard(wop, cv, mask, sign, nonneg=nonneg)
        ff = _cmp_const_guard(neg_wop, cv, mask, sign, nonneg=nonneg)
        if tf is not None or ff is not None:
            self._fact_jnzs.setdefault(var_r, []).append(_BranchFact(b, cmp_bits, tf, ff))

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
                    eq_f = _norm_fact(m_val & ~cv, cv, 0, mask, mask)
                    ne_f: _IntFact | None = None
                    if m_val != 0 and ispow2(m_val):
                        ne_f = _norm_fact(0, m_val, 0, mask, mask) if cv == 0 else _norm_fact(m_val, 0, 0, mask, mask)
                    bm_tf, bm_ff = (eq_f, ne_f) if wop == O.ceqw else (ne_f, eq_f)
                    if bm_tf is not None or bm_ff is not None:
                        self._fact_jnzs.setdefault(vd.arg0, []).append(_BranchFact(b, cmp_bits, bm_tf, bm_ff))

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

    def _gvndup(self, i: Ins, insert: bool) -> Ins | None:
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
        ii = self._gvntbl.get(key)
        if ii is None and insert:
            self._gvntbl[key] = i
        return ii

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

    def _negcon(self, cls: int, c: Con) -> bool:
        z = Con(type=CBITS, bits=0)
        return foldint(c, O.sub, cls == KL, z, c)

    def _assoccon(self, fn: Fn, b: Blk, i1: Ins) -> None:
        op = i1.op
        if op == O.sub:
            op = O.add

        if (
                not optab[op].assoc or
                kbase(i1.cls) != 0 or
                rtype(i1.arg0) != RTMP or
                rtype(i1.arg1) != RCON
        ):
            return

        t2 = fn.tmp[ref_val(i1.arg0)]
        if t2.def_ is None:
            return
        i2 = t2.def_

        if op != (O.add if i2.op == O.sub else i2.op) or rtype(i2.arg1) != RCON:
            return
        c1 = fn.con[ref_val(i1.arg1)].copy()
        c2 = fn.con[ref_val(i2.arg1)].copy()

        check(kbase(i2.cls) == 0)
        check(kwide(i2.cls) >= kwide(i1.cls))

        if i1.op == O.sub and self._negcon(i1.cls, c1):
            return
        if i2.op == O.sub and self._negcon(i2.cls, c2):
            return
        c = Con()
        if foldint(c, op, i1.cls == KL, c1, c2):
            return

        if op == O.add and c.type == CBITS:
            if (i1.cls == KL and c.bits < 0) or (i1.cls == KW and (c.bits & 0xFFFFFFFF) >> 31):
                fail = self._negcon(i1.cls, c)
                check(fail is False)
                op = O.sub

        # This new operand was made after _dedupins normalized word constants. A carry out of bit 31
        # must not reach instruction selection as a 64-bit immediate.
        if i1.cls == KW and c.type == CBITS:
            c.bits &= 0xFFFFFFFF

        i1.op = op
        i1.arg0 = i2.arg0
        i1.arg1 = new_con(c, fn)
        add_use(fn, fn.tmp[ref_val(i1.arg0)], UINS, b, ins=i1)

    def _killins(self, fn: Fn, i: Ins, r: Ref) -> None:
        self._replaceuses(fn, i.to, r)
        nopify(i)

    def _norm_commute(self, fn: Fn, i: Ins) -> None:
        o = optab[i.op]
        cls = i.cls
        a0, a1 = i.arg0, i.arg1

        if ref_type(a0) == RCON and not o.argcls[0][cls] & 1:
            c = fn.con[ref_val(a0)]
            if c.type == CBITS and (c.bits & 0xFFFFFFFF) != c.bits:
                i.arg0 = a0 = get_con(c.bits & 0xFFFFFFFF, fn)

        if ref_type(a1) == RCON and not o.argcls[1][cls] & 1:
            c = fn.con[ref_val(a1)]
            if c.type == CBITS and (c.bits & 0xFFFFFFFF) != c.bits:
                i.arg1 = a1 = get_con(c.bits & 0xFFFFFFFF, fn)

        if o.commutes:
            t0 = rtype(a0)
            t1 = rtype(a1)
            if (t0 - t1 if t0 != t1 else ref_val(a0) - ref_val(a1)) > 0:
                i.arg0, i.arg1 = a1, a0

    def _rewrite_cmp_ins(self, fn: Fn, b: Blk, i: Ins, new_op: int, a0: Ref, a1: Ref) -> None:
        i.op = new_op
        i.arg0 = a0
        i.arg1 = a1
        if ref_type(a0) == RTMP and ref_val(a0) >= TMP0:
            add_use(fn, fn.tmp[ref_val(a0)], UINS, b, ins=i)
        if ref_type(a1) == RTMP and ref_val(a1) >= TMP0:
            add_use(fn, fn.tmp[ref_val(a1)], UINS, b, ins=i)
        self._norm_commute(fn, i)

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
        if op in (O.ceqw, O.ceql) and req(i.arg1, CON_Z) and _is_int_cmp(d.op):
            self._rewrite_cmp_ins(fn, b, i, cmpwlneg(d.op), d.arg0, d.arg1)
            return False

        if op == O.xor and req(i.arg1, self.con01[1]) and _is_int_cmp(d.op):
            self._rewrite_cmp_ins(fn, b, i, cmpwlneg(d.op), d.arg0, d.arg1)
            return False

        if op in (O.cnew, O.cnel) and req(i.arg1, CON_Z) and ISCMP[d.op][0]:
            if kwide(i.cls) > kwide(t0.cls):
                self._rewrite_cmp_ins(fn, b, i, d.op, d.arg0, d.arg1)
                return False

            # `cnel` has `hasid=0` in upstream ops.h, so `copyref` will not simplify `cnel (cmp), 0` on its own.
            self._killins(fn, i, a0)
            return True

        if is_ext(op) and kwide(i.cls) > kwide(t0.cls):
            if ISCMP[d.op][0]:
                self._rewrite_cmp_ins(fn, b, i, d.op, d.arg0, d.arg1)
                return False

            if d.cls == KW and op in _LOAD_EXT_COMPAT.get(d.op, ()) and _can_widen_load(fn, t0):
                d.cls = KL
                t0.cls = KL
                t0.width = WSB + (d.op - O.loadsb)
                self._killins(fn, i, d.to)
                return True

        return False

    def _match_rot_pair(
            self,
            fn: Fn,
            i_shl: Ins,
            i_shr: Ins,
            cls: int,
            *,
            allow_var: bool,
    ) -> tuple[int, Ref, Ref] | None:
        if i_shl.op != O.shl or i_shr.op != O.shr or i_shl.cls != cls or i_shr.cls != cls:
            return None

        x = i_shl.arg0
        if not req(x, i_shr.arg0):
            return None

        bits = 64 if cls == KL else 32
        mask = bits - 1
        s_l = i_shl.arg1
        s_r = i_shr.arg1

        cl = is_con_bits(fn, s_l)
        cr = is_con_bits(fn, s_r)
        if cl is not None and cr is not None:
            cl_m = cl & mask
            cr_m = cr & mask
            if 0 < cl_m < bits and cl_m + cr_m == bits:
                return O.rotl, x, get_con(cl_m, fn)
            return None

        # Variable shift counts are only equivalent for `O.or_` (at shift 0, `(x << 0) | (x >> 0) == x == rotl(x, 0)`,
        # whereas `add` gives `2*x` and `xor` gives `0`).
        if not allow_var:
            return None

        def _strip_mask(r: Ref) -> Ref:
            if ref_type(r) == RTMP and ref_val(r) >= TMP0:
                d = fn.tmp[ref_val(r)].def_
                if d is not None and d.op == O.and_:
                    if is_con_bits(fn, d.arg1) == mask:
                        return d.arg0
                    if is_con_bits(fn, d.arg0) == mask:
                        return d.arg1
            return r

        def _is_complement(comp_r: Ref, base: Ref) -> bool:
            u = _strip_mask(comp_r)
            if ref_type(u) != RTMP or ref_val(u) < TMP0:
                return False

            d = fn.tmp[ref_val(u)].def_
            if d is None:
                return False

            if d.op == O.neg:
                return req(d.arg0, base) or req(_strip_mask(d.arg0), base)

            if d.op == O.sub and (req(d.arg1, base) or req(_strip_mask(d.arg1), base)):
                cv = is_con_bits(fn, d.arg0)
                return cv is not None and (cv & mask) == 0

            return False

        base_l = _strip_mask(s_l)
        if _is_complement(s_r, base_l):
            return O.rotl, x, base_l

        base_r = _strip_mask(s_r)
        if _is_complement(s_l, base_r):
            return O.rotr, x, base_r

        return None

    def _simplify_rotate(self, fn: Fn, b: Blk, i: Ins) -> None:
        """Recognize `(x << c) |/^/+ (x >> (W - c))` and variable `(x << s) | (x >> (W - s))` idioms."""

        if self._ctx.T.name.startswith('rv64'):
            return

        op = i.op
        cls = i.cls
        if op not in (O.or_, O.add, O.xor) or cls not in (KW, KL):
            return

        a0, a1 = i.arg0, i.arg1
        if ref_type(a0) != RTMP or ref_val(a0) < TMP0 or ref_type(a1) != RTMP or ref_val(a1) < TMP0:
            return

        d0 = fn.tmp[ref_val(a0)].def_
        d1 = fn.tmp[ref_val(a1)].def_
        if d0 is None or d1 is None:
            return

        allow_var = op == O.or_
        m = self._match_rot_pair(fn, d0, d1, cls, allow_var=allow_var)
        if m is None:
            m = self._match_rot_pair(fn, d1, d0, cls, allow_var=allow_var)
        if m is None:
            return

        rot_op, x, sh = m
        self._rewrite_cmp_ins(fn, b, i, rot_op, x, sh)

    def _dedupins(self, fn: Fn, b: Blk, i: Ins) -> None:
        self._norm_commute(fn, i)
        op = i.op
        cls = i.cls

        pin = PIN[op]
        if op == _ONOP or pin == 1:
            if op != _ONOP and self._def_facts:
                self._set_def_fact(i.to, _transfer_ins_fact(fn, i, lambda r, rb: self._def_fact_at(fn, r, rb)))
            return

        if self._simplify_cmp_ext(fn, b, i):
            return

        self._simplify_rotate(fn, b, i)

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
            self._assoccon(fn, b, i)

        r = copy.copyref(fn, b, i, self.con01, self.zeroval)
        if ref_type(r) != RTMP or ref_val(r) != 0:
            self._killins(fn, i, r)
            return

        if ref_type(i.arg0) == RCON:  # (what foldref folds)
            r = foldref(self._ctx, fn, i)
            if ref_type(r) != RTMP or ref_val(r) != 0:
                self._killins(fn, i, r)
                return

        if int_div:
            if self._def_facts:
                self._set_def_fact(i.to, _transfer_ins_fact(fn, i, lambda r, rb: self._def_fact_at(fn, r, rb)))
            return
        i1 = self._gvndup(i, True)
        if i1 is not None:
            self._killins(fn, i, i1.to)
        elif self._def_facts:
            self._set_def_fact(i.to, _transfer_ins_fact(fn, i, lambda r, rb: self._def_fact_at(fn, r, rb)))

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

    def _rebuildcfg(self, fn: Fn) -> None:
        nblk = fn.nblk
        rpo = list(fn.rpo)

        fill_cfg(fn)

        # move instructions that were in killed blocks and may be active in the computation in the start block
        s = nn(fn.start)
        for n in range(nblk):
            b = rpo[n]
            if b.id != -1:
                continue
            # blk unreachable after GVN
            check(b is not s)
            for i in b.ins:
                if not optab[i.op].pinned and self._gvndup(i, False) is i:
                    util.add_ins(s.ins, i)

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

                    self._norm_commute(fn, i)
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
                        r = foldref(self._ctx, fn, i)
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
        if copy.narrowpars(self._ctx, fn):
            fill_use(fn)
            if not self._ctx.options.get('trusted_ir'):
                ssacheck(self._ctx, fn)

        elif not self._ctx.options.get('trusted_ir'):
            ssacheck(self._ctx, fn)

        b_walk = fn.start
        while b_walk is not None:
            b_walk.visit = 0
            b_walk = b_walk.link

        self._gvntbl = {}
        self._jnzs = {}
        self._def_facts = [None] * fn.ntmp
        self._fact_jnzs = {}
        self._first, self._last = None, []
        self._branch_ranges = []
        self._have_dom_info = False
        self._use_indices = {}
        self._cfg_changed = False
        abort = self._ctx.check_abort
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
        self._use_indices = {}
        self._def_facts = []
        self._fact_jnzs = {}
        rebuilt_cfg = self._cfg_changed
        if rebuilt_cfg:
            self._rebuildcfg(fn)
        self._gvntbl = {}
        self._jnzs = {}

        if self._cleanup_trivial_phis(fn, cfg_rebuilt=rebuilt_cfg):
            rebuilt_cfg = True

        if self._ctx.debug['G']:
            sys.stderr.write('\n> After GVN:\n')
            dump.print_fn(self._ctx, fn, sys.stderr)

        return rebuilt_cfg, loop_changed

    def gvn_only(self, fn: Fn) -> bool:
        rebuilt_cfg, loop_changed = self.gvn_ex(fn)
        if not rebuilt_cfg and loop_changed:
            fill_cfg(fn)
            return True
        return rebuilt_cfg


def gvn_ex(ctx: Context, fn: Fn) -> tuple[bool, bool]:
    return _Gvn(ctx).gvn_ex(fn)


def gvn(ctx: Context, fn: Fn) -> bool:
    return _Gvn(ctx).gvn_only(fn)
