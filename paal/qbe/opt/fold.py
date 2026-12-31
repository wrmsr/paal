"""
Constant folding - the translation of qbe's ``fold.c`` (helpers consumed by GVN; "boring folding code").

The arithmetic must reproduce C/x86 semantics exactly: two's-complement wraparound, truncating signed division,
x86-style float-to-int conversion for out-of-range values (the reference binary is built for x86-64), and
single-precision arithmetic via double + rounding (exact for +,-,*,/ since binary64 ≥ 2p+2 bits of binary32).
"""
import math

from ..ir.bits import MASK32
from ..ir.bits import MASK64
from ..ir.bits import lo32
from ..ir.bits import lo64
from ..ir.bits import wrap32
from ..ir.check import check
from ..ir.check import die
from ..ir.check import err
from ..ir.ops import OCMPD
from ..ir.ops import OCMPD1
from ..ir.ops import OCMPL
from ..ir.ops import OCMPL1
from ..ir.ops import OCMPS
from ..ir.ops import OCMPS1
from ..ir.ops import OCMPW
from ..ir.ops import OCMPW1
from ..ir.ops import O
from ..ir.ops import optab
from ..ir.types import CADDR
from ..ir.types import CBITS
from ..ir.types import CFEQ
from ..ir.types import CFGE
from ..ir.types import CFGT
from ..ir.types import CFLE
from ..ir.types import CFLT
from ..ir.types import CFNE
from ..ir.types import CFO
from ..ir.types import CFUO
from ..ir.types import CIEQ
from ..ir.types import CINE
from ..ir.types import CISGE
from ..ir.types import CISGT
from ..ir.types import CISLE
from ..ir.types import CISLT
from ..ir.types import CIUGE
from ..ir.types import CIUGT
from ..ir.types import CIULE
from ..ir.types import CIULT
from ..ir.types import CON_Z
from ..ir.types import KD
from ..ir.types import KL
from ..ir.types import KS
from ..ir.types import KW
from ..ir.types import RCON
from ..ir.types import RTMP
from ..ir.types import SYM_ZERO
from ..ir.types import Con
from ..ir.types import Fn
from ..ir.types import Ins
from ..ir.types import R
from ..ir.types import Ref
from ..ir.types import bits_to_f32
from ..ir.types import bits_to_f64
from ..ir.types import f32_to_bits
from ..ir.types import f64_to_bits
from ..ir.types import kwide
from ..ir.types import ref_val
from ..ir.types import req
from ..ir.types import rtype
from ..ir.types import symeq
from ..ir.util import new_con
from ..lite.bits import wrap64


##


def _iscon(c: Con, w: bool, k: int) -> bool:
    if c.type != CBITS:
        return False
    if w:
        return lo64(c.bits) == lo64(k)
    return lo32(c.bits) == lo32(k)


def _cdiv(a: int, b: int) -> int:
    """C signed division: truncates toward zero."""

    q = abs(a) // abs(b)
    return -q if (a < 0) != (b < 0) else q


def _crem(a: int, b: int) -> int:
    """C signed remainder: sign of the dividend."""

    return a - _cdiv(a, b) * b


def _f_to_i64(f: float) -> int:
    """x86 cvttss2si/cvttsd2si to 64 bits: truncate; out-of-range/NaN gives the 'integer indefinite'."""

    if math.isnan(f) or math.isinf(f) or not (-(2.0**63) - 1 < f < 2.0**63):
        return -(1 << 63)
    return int(f)


def _f_to_i32(f: float) -> int:
    if math.isnan(f) or math.isinf(f) or not (-(2.0**31) - 1 < f < 2.0**31):
        return -(1 << 31)
    return int(f)


def _f_to_u64(f: float) -> int:
    # gcc on x86-64 lowers (uint64)double with a 2^63 branch + cvttsd2si
    if math.isnan(f) or math.isinf(f) or not (-1.0 < f < 2.0**64):
        return 1 << 63  # matches the cvttsd2si indefinite path for the common compilers
    if f >= 2.0**63:
        return (int(f - 2.0**63) + (1 << 63)) & MASK64
    return int(f) & MASK64


def _f_to_u32(f: float) -> int:
    # gcc converts through a 64-bit cvtt then truncates
    return _f_to_i64(f) & MASK32 if not math.isnan(f) else 0


def foldint(res: Con, op: int, w: bool, cl: Con, cr: Con) -> bool:
    """qbe foldint(): folds op into res, returning True on failure (cannot fold)."""

    l_s = cl.bits
    r_s = cr.bits
    l_u = lo64(l_s)
    r_u = lo64(r_s)
    sym = SYM_ZERO
    typ = CBITS
    if op == O.add:
        if cl.type == CADDR:
            if cr.type == CADDR:
                return True
            typ = CADDR
            sym = cl.sym

        elif cr.type == CADDR:
            typ = CADDR
            sym = cr.sym

    elif op == O.sub:
        if cl.type == CADDR:
            if cr.type != CADDR:
                typ = CADDR
                sym = cl.sym

            elif not symeq(cl.sym, cr.sym):
                return True

        elif cr.type == CADDR:
            return True

    elif cl.type == CADDR or cr.type == CADDR:
        return True

    if op in (O.div, O.rem, O.udiv, O.urem):
        if _iscon(cr, w, 0):
            return True

        if op in (O.div, O.rem):
            x = -(1 << 63) if w else -(1 << 31)
            if _iscon(cr, w, -1) and _iscon(cl, w, x):
                return True

    amt = r_u & (63 if w else 31)
    if op == O.add:
        x = l_u + r_u

    elif op == O.sub:
        x = l_u - r_u

    elif op == O.neg:
        x = -l_u

    elif op == O.div:
        x = _cdiv(l_s, r_s) if w else _cdiv(wrap32(l_s), wrap32(r_s))

    elif op == O.rem:
        x = _crem(l_s, r_s) if w else _crem(wrap32(l_s), wrap32(r_s))

    elif op == O.udiv:
        x = l_u // r_u if w else lo32(l_u) // lo32(r_u)

    elif op == O.urem:
        x = l_u % r_u if w else lo32(l_u) % lo32(r_u)

    elif op == O.mul:
        x = l_u * r_u

    elif op == O.and_:
        x = l_u & r_u

    elif op == O.or_:
        x = l_u | r_u

    elif op == O.xor:
        x = l_u ^ r_u

    elif op == O.sar:
        x = (l_s if w else wrap32(l_s)) >> amt

    elif op == O.shr:
        x = (l_u if w else lo32(l_u)) >> amt

    elif op == O.shl:
        x = l_u << amt

    elif op == O.extsb:
        x = ((l_u & 0xFF) ^ 0x80) - 0x80

    elif op == O.extub:
        x = l_u & 0xFF

    elif op == O.extsh:
        x = ((l_u & 0xFFFF) ^ 0x8000) - 0x8000

    elif op == O.extuh:
        x = l_u & 0xFFFF

    elif op == O.extsw:
        x = wrap32(l_u)

    elif op == O.extuw:
        x = lo32(l_u)

    elif op == O.ctz:
        v = l_u if w else lo32(l_u)
        x = (64 if w else 32) if v == 0 else (v & -v).bit_length() - 1

    elif op == O.clz:
        v = l_u if w else lo32(l_u)
        x = (64 if w else 32) - v.bit_length()

    elif op == O.bswap:
        if w:
            x = int.from_bytes((l_u & MASK64).to_bytes(8, 'little'), 'big')
        else:
            x = int.from_bytes(lo32(l_u).to_bytes(4, 'little'), 'big')

    elif op == O.popcnt:
        v = (l_u & MASK64) if w else lo32(l_u)
        x = v.bit_count()

    elif op == O.rotl:
        bits = 64 if w else 32
        mask = MASK64 if w else MASK32
        v = l_u & mask
        sh = r_u & (bits - 1)
        x = v if sh == 0 else ((v << sh) | (v >> (bits - sh))) & mask

    elif op == O.rotr:
        bits = 64 if w else 32
        mask = MASK64 if w else MASK32
        v = l_u & mask
        sh = r_u & (bits - 1)
        x = v if sh == 0 else ((v >> sh) | (v << (bits - sh))) & mask

    elif op == O.stosi:
        x = _f_to_i64(bits_to_f32(l_s)) if w else _f_to_i32(bits_to_f32(l_s))

    elif op == O.stoui:
        x = _f_to_u64(bits_to_f32(l_s)) if w else _f_to_u32(bits_to_f32(l_s))

    elif op == O.dtosi:
        x = _f_to_i64(bits_to_f64(l_s)) if w else _f_to_i32(bits_to_f64(l_s))

    elif op == O.dtoui:
        x = _f_to_u64(bits_to_f64(l_s)) if w else _f_to_u32(bits_to_f64(l_s))

    elif op == O.cast:
        x = l_u
        if cl.type == CADDR:
            typ = CADDR
            sym = cl.sym

    elif OCMPW <= op <= OCMPL1:
        if op <= OCMPW1:
            l_s2 = wrap32(l_s)
            r_s2 = wrap32(r_s)
        else:
            l_s2 = l_s
            r_s2 = r_s
            op -= OCMPL - OCMPW

        l_u2 = lo64(l_s2)
        r_u2 = lo64(r_s2)
        c = op - OCMPW
        if c == CIULE:
            x = int(l_u2 <= r_u2)

        elif c == CIULT:
            x = int(l_u2 < r_u2)

        elif c == CISLE:
            x = int(l_s2 <= r_s2)

        elif c == CISLT:
            x = int(l_s2 < r_s2)

        elif c == CISGT:
            x = int(l_s2 > r_s2)

        elif c == CISGE:
            x = int(l_s2 >= r_s2)

        elif c == CIUGT:
            x = int(l_u2 > r_u2)

        elif c == CIUGE:
            x = int(l_u2 >= r_u2)

        elif c == CIEQ:
            x = int(l_u2 == r_u2)

        elif c == CINE:
            x = int(l_u2 != r_u2)

        else:
            return die('unreachable')

    elif OCMPS <= op <= OCMPS1 or OCMPD <= op <= OCMPD1:
        if OCMPS <= op <= OCMPS1:
            fl = bits_to_f32(l_s)
            fr = bits_to_f32(r_s)
            c = op - OCMPS
        else:
            fl = bits_to_f64(l_s)
            fr = bits_to_f64(r_s)
            c = op - OCMPD

        if c == CFLE:
            x = int(fl <= fr)

        elif c == CFLT:
            x = int(fl < fr)

        elif c == CFGT:
            x = int(fl > fr)

        elif c == CFGE:
            x = int(fl >= fr)

        elif c == CFNE:
            x = int(fl != fr)

        elif c == CFEQ:
            x = int(fl == fr)

        elif c == CFO:
            x = int(fl < fr or fl >= fr)

        elif c == CFUO:
            x = int(not (fl < fr or fl >= fr))

        else:
            return die('unreachable')

    else:
        return die('unreachable')

    res.type = typ
    res.sym = sym
    res.bits = wrap64(x)
    res.flt = 0
    return False


def _long_to_single(x: int) -> float:
    # A conversion through binary64 can round onto a binary32 midpoint from either side. Round to odd
    # at 53 bits first, keeping a sticky bit whenever we discard anything. The final f32_to_bits then
    # sees a tie only for an actual tie.
    shift = abs(x).bit_length() - 53
    if shift > 0:
        mask = (1 << shift) - 1
        if x & mask:
            x = (x & ~mask) | (1 << shift)
    return float(x)


def foldflt(res: Con, op: int, w: bool, cl: Con, cr: Con) -> None:
    if cl.type != CBITS or cr.type != CBITS:
        err(f"invalid address operand for '{optab[op].name}'")

    res.type = CBITS
    res.sym = SYM_ZERO
    res.flt = 2 if w else 1
    if op in (O.cast, O.neg):
        # Passing a signaling binary32 NaN through a Python float would set its quiet bit.
        bits = cl.bits
        if op == O.neg:
            bits ^= 1 << (63 if w else 31)
        res.bits = wrap64(bits) if w else lo32(bits)
        return

    if w:
        ld = bits_to_f64(cl.bits)
        rd = bits_to_f64(cr.bits)
        if op == O.add:
            xd = ld + rd

        elif op == O.sub:
            xd = ld - rd

        elif op == O.div:
            xd = _fdiv(ld, rd)

        elif op == O.mul:
            xd = ld * rd

        elif op == O.swtof:
            xd = float(wrap32(cl.bits))

        elif op == O.uwtof:
            xd = float(lo32(cl.bits))

        elif op == O.sltof:
            xd = float(cl.bits)

        elif op == O.ultof:
            xd = float(lo64(cl.bits))

        elif op == O.exts:
            xd = bits_to_f32(cl.bits)

        else:
            xd = die('unreachable')

        res.bits = wrap64(f64_to_bits(xd))
    else:
        ls = bits_to_f32(cl.bits)
        rs = bits_to_f32(cr.bits)
        if op == O.add:
            xs = ls + rs

        elif op == O.sub:
            xs = ls - rs

        elif op == O.div:
            xs = _fdiv(ls, rs)

        elif op == O.mul:
            xs = ls * rs

        elif op == O.swtof:
            xs = float(wrap32(cl.bits))

        elif op == O.uwtof:
            xs = float(lo32(cl.bits))

        elif op == O.sltof:
            xs = _long_to_single(cl.bits)

        elif op == O.ultof:
            xs = _long_to_single(lo64(cl.bits))

        elif op == O.truncd:
            xs = bits_to_f64(cl.bits)

        else:
            xs = die('unreachable')

        res.bits = f32_to_bits(xs)


def _fdiv(a: float, b: float) -> float:
    if b == 0.0:
        if a == 0.0 or math.isnan(a):
            return math.nan
        return math.inf if (a > 0) == (math.copysign(1.0, b) > 0) else -math.inf

    return a / b


def _opfold(op: int, cls: int, cl: Con, cr: Con, fn: Fn) -> Ref:
    c = Con()
    if cls in (KW, KL):
        if foldint(c, op, cls == KL, cl, cr):
            return R
    else:
        foldflt(c, op, cls == KD, cl, cr)

    if not kwide(cls):
        c.bits &= 0xFFFFFFFF
    r = new_con(c, fn)
    check(cls not in (KS, KD) or c.flt)
    return r


def foldref(fn: Fn, i: Ins) -> Ref:
    """Used by GVN."""

    if rtype(i.to) != RTMP:
        return R

    if optab[i.op].canfold:
        if rtype(i.arg0) != RCON:
            return R
        cl = fn.con[ref_val(i.arg0)]
        rr = i.arg1
        if req(rr, R):
            rr = CON_Z
        if rtype(rr) != RCON:
            return R
        cr = fn.con[ref_val(rr)]
        return _opfold(i.op, i.cls, cl, cr, fn)

    return R
