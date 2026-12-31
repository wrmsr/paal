"""Algebraic rewrites, constant reassociation, compare/extension folding, and rotate idiom recognition for GVN."""
import typing as ta

from ...analysis.ssa import add_use
from ...ir.check import check
from ...ir.check import nn
from ...ir.ops import O
from ...ir.ops import optab
from ...ir.types import CBITS
from ...ir.types import CON_Z
from ...ir.types import KL
from ...ir.types import KW
from ...ir.types import RCON
from ...ir.types import RTMP
from ...ir.types import TMP0
from ...ir.types import UINS
from ...ir.types import UPHI
from ...ir.types import USE_TY_SHIFT
from ...ir.types import Blk
from ...ir.types import Con
from ...ir.types import Fn
from ...ir.types import Ins
from ...ir.types import R
from ...ir.types import Ref
from ...ir.types import Tmp
from ...ir.types import kbase
from ...ir.types import kwide
from ...ir.types import ref_type
from ...ir.types import ref_val
from ...ir.types import req
from ...ir.types import rtype
from ...ir.util import get_con
from ...ir.util import is_con_bits
from ...ir.util import new_con
from ..fold import foldint


##


# Sub-64-bit loads whose `KW` result can be widened in place to `KL` to absorb a matching 64-bit extension.
LOAD_EXT_COMPAT: ta.Mapping[int, frozenset[int]] = frozendict({
    O.loadub: frozenset((O.extub, O.extuh, O.extuw, O.extsh, O.extsw)),
    O.loadsb: frozenset((O.extsb, O.extsh, O.extsw)),
    O.loaduh: frozenset((O.extuh, O.extuw, O.extsw)),
    O.loadsh: frozenset((O.extsh, O.extsw)),
    O.loaduw: frozenset((O.extuw,)),
    O.loadsw: frozenset((O.extsw,)),
})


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


def can_widen_load(fn: Fn, t: Tmp) -> bool:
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


def negcon(cls: int, c: Con) -> bool:
    z = Con(type=CBITS, bits=0)
    return foldint(c, O.sub, cls == KL, z, c)


def norm_commute(fn: Fn, i: Ins) -> None:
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


def rewrite_cmp_ins(fn: Fn, b: Blk, i: Ins, new_op: int, a0: Ref, a1: Ref) -> None:
    i.op = new_op
    i.arg0 = a0
    i.arg1 = a1
    if ref_type(a0) == RTMP and ref_val(a0) >= TMP0:
        add_use(fn, fn.tmp[ref_val(a0)], UINS, b, ins=i)
    if ref_type(a1) == RTMP and ref_val(a1) >= TMP0:
        add_use(fn, fn.tmp[ref_val(a1)], UINS, b, ins=i)
    norm_commute(fn, i)


def assoccon(fn: Fn, b: Blk, i1: Ins) -> None:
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

    if i1.op == O.sub and negcon(i1.cls, c1):
        return
    if i2.op == O.sub and negcon(i2.cls, c2):
        return
    c = Con()
    if foldint(c, op, i1.cls == KL, c1, c2):
        return

    if op == O.add and c.type == CBITS:
        if (i1.cls == KL and c.bits < 0) or (i1.cls == KW and (c.bits & 0xFFFFFFFF) >> 31):
            fail = negcon(i1.cls, c)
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


def match_rot_pair(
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


def simplify_rotate(fn: Fn, b: Blk, i: Ins, *, has_rotate: bool) -> None:
    """Recognize `(x << c) |/^/+ (x >> (W - c))` and variable `(x << s) | (x >> (W - s))` idioms."""

    if not has_rotate:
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

    if cls == KW:
        if d0.op == O.extuw and ref_type(d0.arg0) == RTMP and ref_val(d0.arg0) >= TMP0:
            d0 = fn.tmp[ref_val(d0.arg0)].def_
            if d0 is None:
                return
        if d1.op == O.extuw and ref_type(d1.arg0) == RTMP and ref_val(d1.arg0) >= TMP0:
            d1 = fn.tmp[ref_val(d1.arg0)].def_
            if d1 is None:
                return

    allow_var = op == O.or_
    m = match_rot_pair(fn, d0, d1, cls, allow_var=allow_var)
    if m is None:
        m = match_rot_pair(fn, d1, d0, cls, allow_var=allow_var)
    if m is None:
        return

    rot_op, x, sh = m
    rewrite_cmp_ins(fn, b, i, rot_op, x, sh)
