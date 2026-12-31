"""Known-bits and unsigned-interval abstract domain for GVN fact propagation and branch-guard refinement."""
import typing as ta

from ...ir.bits import MASK32
from ...ir.bits import MASK64
from ...ir.ops import OCMPL
from ...ir.ops import OCMPL1
from ...ir.ops import OCMPW
from ...ir.ops import OCMPW1
from ...ir.ops import O
from ...ir.types import KL
from ...ir.types import KW
from ...ir.types import RTMP
from ...ir.types import Blk
from ...ir.types import Fn
from ...ir.types import Ins
from ...ir.types import Ref
from ...ir.types import kwide
from ...ir.types import ref_type
from ...ir.types import ref_val
from ...ir.util import ISCMP
from ...ir.util import is_con_bits


##


class IntFact(ta.NamedTuple):
    z0: int
    o1: int
    umin: int
    umax: int


class BranchFact(ta.NamedTuple):
    blk: Blk
    bits: int
    true_fact: IntFact | None
    false_fact: IntFact | None


CMP_SWAP_W: ta.Mapping[int, int] = frozendict({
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


def is_int_cmp(op: int) -> bool:
    return (OCMPW <= op <= OCMPW1) or (OCMPL <= op <= OCMPL1)


def cmp_base_w(op: int) -> int:
    return (op - OCMPL + OCMPW) if OCMPL <= op <= OCMPL1 else op


def norm_fact(z0: int, o1: int, umin: int, umax: int, mask: int) -> IntFact | None:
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
    return IntFact(z0, o1, umin, umax)


def meet_facts(a: IntFact | None, b: IntFact | None, mask: int) -> IntFact | None:
    if a is None:
        return b
    if b is None:
        return a
    return norm_fact(a.z0 | b.z0, a.o1 | b.o1, max(a.umin, b.umin), min(a.umax, b.umax), mask)


def join_facts(a: IntFact | None, b: IntFact | None, mask: int) -> IntFact | None:
    if a is None or b is None:
        return None
    return norm_fact(a.z0 & b.z0, a.o1 & b.o1, min(a.umin, b.umin), max(a.umax, b.umax), mask)


def trunc_fact_32(f: IntFact) -> IntFact | None:
    if f.umax <= MASK32:
        return norm_fact(f.z0 & MASK32, f.o1 & MASK32, f.umin, f.umax, MASK32)
    return norm_fact(f.z0 & MASK32, f.o1 & MASK32, 0, MASK32, MASK32)


def ref_covers_cls(fn: Fn, r: Ref, cls: int) -> bool:
    if ref_type(r) != RTMP or ref_val(r) == 0:
        return True
    return kwide(fn.tmp[ref_val(r)].cls) >= kwide(cls)


def signed_interval(f: IntFact | None, bits: int, sign: int) -> tuple[int, int]:
    if f is None:
        return -sign, sign - 1
    if f.umax < sign:
        return f.umin, f.umax
    if f.umin >= sign:
        full = 1 << bits
        return f.umin - full, f.umax - full
    return -sign, sign - 1


def eval_cmp_facts(
        op: int,
        fa: IntFact | None,
        fb: IntFact | None,
        bits: int,
        mask: int,
        sign: int,
) -> int | None:
    if fa is None and fb is None:
        return None

    za, oa, lo_a, hi_a = fa if fa is not None else (0, 0, 0, mask)
    zb, ob, lo_b, hi_b = fb if fb is not None else (0, 0, 0, mask)
    wop = cmp_base_w(op)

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

    slo_a, shi_a = signed_interval(fa, bits, sign)
    slo_b, shi_b = signed_interval(fb, bits, sign)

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


def cmp_const_guard(
        wop: int,
        cv: int,
        mask: int,
        sign: int,
        *,
        nonneg: bool,
) -> IntFact | None:
    if wop == O.ceqw:
        return IntFact(mask ^ cv, cv, cv, cv)

    if wop == O.cnew:
        if cv == 0:
            return IntFact(0, 0, 1, mask)
        if cv == mask:
            return IntFact(0, 0, 0, mask - 1)
        return None

    if wop == O.cultw:
        return norm_fact(0, 0, 0, cv - 1, mask) if cv > 0 else None

    if wop == O.culew:
        return norm_fact(0, 0, 0, cv, mask)

    if wop == O.cugtw:
        return norm_fact(0, 0, cv + 1, mask, mask) if cv < mask else None

    if wop == O.cugew:
        return norm_fact(0, 0, cv, mask, mask)

    if wop == O.csltw:
        if cv == 0:
            return norm_fact(0, sign, sign, mask, mask)
        if nonneg and 0 < cv < sign:
            return norm_fact(0, 0, 0, cv - 1, mask)
        return None

    if wop == O.cslew:
        if cv == mask:
            return norm_fact(0, sign, sign, mask, mask)
        if nonneg and 0 <= cv < sign:
            return norm_fact(0, 0, 0, cv, mask)
        return None

    if wop == O.csgew:
        if cv == 0:
            return norm_fact(sign, 0, 0, sign - 1, mask)
        if nonneg and 0 < cv < sign:
            return norm_fact(sign, 0, cv, sign - 1, mask)
        return None

    if wop == O.csgtw:
        if cv == mask:
            return norm_fact(sign, 0, 0, sign - 1, mask)
        if cv == 0:
            return norm_fact(sign, 0, 1, sign - 1, mask)
        if nonneg and 0 < cv < sign - 1:
            return norm_fact(sign, 0, cv + 1, sign - 1, mask)
        return None

    return None


def transfer_ins_fact(
        fn: Fn,
        i: Ins,
        arg_fact: ta.Callable[[Ref, int], IntFact | None],
) -> IntFact | None:
    cls = i.cls
    if cls not in (KW, KL):
        return None

    op = i.op
    bits = 64 if cls == KL else 32
    mask = MASK64 if bits == 64 else MASK32

    if op == O.loadub:
        return IntFact(mask ^ 0xFF, 0, 0, 0xFF)

    if op == O.loaduh:
        return IntFact(mask ^ 0xFFFF, 0, 0, 0xFFFF)

    if op == O.loaduw:
        return IntFact(MASK64 ^ MASK32, 0, 0, MASK32) if bits == 64 else None

    if ISCMP[op][0]:
        return IntFact(mask ^ 1, 0, 0, 1)

    if op in (O.ctz, O.clz, O.popcnt):
        return norm_fact(0, 0, 0, bits, mask)

    if op == O.copy:
        return arg_fact(i.arg0, bits)

    if op == O.extub:
        a = arg_fact(i.arg0, 32)
        if a is None:
            return IntFact(mask ^ 0xFF, 0, 0, 0xFF)
        return norm_fact(
            (a.z0 & 0xFF) | (mask ^ 0xFF),
            a.o1 & 0xFF,
            a.umin if a.umax <= 0xFF else 0,
            min(a.umax, 0xFF),
            mask,
        )

    if op == O.extuh:
        a = arg_fact(i.arg0, 32)
        if a is None:
            return IntFact(mask ^ 0xFFFF, 0, 0, 0xFFFF)
        return norm_fact(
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
                return IntFact(MASK64 ^ MASK32, 0, 0, MASK32)
            return norm_fact(a.z0 | (MASK64 ^ MASK32), a.o1, a.umin, a.umax, MASK64)
        return a

    if op == O.extsb:
        a = arg_fact(i.arg0, 32)
        if a is not None and (a.z0 & 0x80):
            return norm_fact(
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
            return norm_fact(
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
            return norm_fact(a.z0 | (MASK64 ^ 0x7FFFFFFF), a.o1, a.umin, min(a.umax, 0x7FFFFFFF), MASK64)
        return None

    if op == O.and_:
        a = arg_fact(i.arg0, bits)
        b = arg_fact(i.arg1, bits)
        if a is None and b is None:
            return None
        za, oa, _, umax_a = a if a is not None else (0, 0, 0, mask)
        zb, ob, _, umax_b = b if b is not None else (0, 0, 0, mask)
        return norm_fact(za | zb, oa & ob, 0, min(umax_a, umax_b), mask)

    if op == O.or_:
        a = arg_fact(i.arg0, bits)
        b = arg_fact(i.arg1, bits)
        if a is None and b is None:
            return None
        za, oa, umin_a, umax_a = a if a is not None else (0, 0, 0, mask)
        zb, ob, umin_b, umax_b = b if b is not None else (0, 0, 0, mask)
        return norm_fact(za & zb, oa | ob, max(umin_a, umin_b), min(mask, umax_a + umax_b), mask)

    if op == O.xor:
        a = arg_fact(i.arg0, bits)
        b = arg_fact(i.arg1, bits)
        if a is None and b is None:
            return None
        za, oa = (a.z0, a.o1) if a is not None else (0, 0)
        zb, ob = (b.z0, b.o1) if b is not None else (0, 0)
        return norm_fact((za & zb) | (oa & ob), (za & ob) | (oa & zb), 0, mask, mask)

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
            return norm_fact(z0, o1, umin_a << sh, umax_a << sh, mask)
        return norm_fact(z0, o1, 0, mask, mask)

    if op == O.shr:
        cv = is_con_bits(fn, i.arg1)
        if cv is None:
            return None
        sh = cv & (bits - 1)
        a = arg_fact(i.arg0, bits)
        za, oa, umin_a, umax_a = a if a is not None else (0, 0, 0, mask)
        hi = (mask ^ ((1 << (bits - sh)) - 1)) if sh > 0 else 0
        return norm_fact((za >> sh) | hi, oa >> sh, umin_a >> sh, umax_a >> sh, mask)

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
            return norm_fact((a.z0 >> sh) | hi, a.o1 >> sh, a.umin >> sh, a.umax >> sh, mask)
        if a.o1 & sign:
            return norm_fact(a.z0 >> sh, (a.o1 >> sh) | hi, (a.umin >> sh) | hi, (a.umax >> sh) | hi, mask)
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
            return norm_fact(z0, o1, a.umin + b.umin, a.umax + b.umax, mask)
        if z0 or o1:
            return norm_fact(z0, o1, 0, mask, mask)
        return None

    if op == O.sub:
        a = arg_fact(i.arg0, bits)
        b = arg_fact(i.arg1, bits)
        if a is not None and b is not None and a.umin >= b.umax:
            return norm_fact(0, 0, a.umin - b.umax, a.umax - b.umin, mask)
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
            return norm_fact(z0, 0, a.umin * b.umin, a.umax * b.umax, mask)
        if z0:
            return norm_fact(z0, 0, 0, mask, mask)
        return None

    if op == O.udiv:
        cv = is_con_bits(fn, i.arg1)
        if cv is None or (cv & mask) == 0:
            return None
        dm = cv & mask
        a = arg_fact(i.arg0, bits)
        umin_a, umax_a = (a.umin, a.umax) if a is not None else (0, mask)
        return norm_fact(0, 0, umin_a // dm, umax_a // dm, mask)

    if op == O.urem:
        cv = is_con_bits(fn, i.arg1)
        if cv is None or (cv & mask) == 0:
            return None
        dm = cv & mask
        a = arg_fact(i.arg0, bits)
        umax_a = a.umax if a is not None else mask
        return norm_fact(0, 0, 0, min(umax_a, dm - 1), mask)

    return None
