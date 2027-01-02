"""
Pure-Python MIR intrinsics for exact `int` arithmetic, bitwise ops, comparisons, bit_length/bit_count, and index checks.

Replaces `ll_int_bitop`, `ll_int_arith`, `ll_int_unary`, `ll_int_cmp`, `ll_int_bit_length`,
`ll_int_bit_count`, `paal_i64_bit_length`, `paal_i64_bit_count`, and `ll_is_plain_int_index` from `helpers.cc`.
"""
import typing as ta

from ...utils import check
from ..layouts import LL
from ..layouts import LONG
from ..layouts import OBJ
from ..layouts import PyLong
from ..layouts import PyObj
from ..layouts import PyType
from ..types import NULL
from ..types import ScalarInt
from ..types import bool_
from ..types import call_ptr
from ..types import cpy
from ..types import f64
from ..types import i32
from ..types import i64
from ..types import load_i64
from ..types import load_ptr
from ..types import load_u64
from ..types import mir_fn
from ..types import mir_inline
from ..types import ptr
from ..types import stack_alloc
from ..types import store_i64
from ..types import store_u64
from ..types import u32
from ..types import u64
from ..types import unlikely


if ta.TYPE_CHECKING:
    from ..compiler import StubRegistry


##
# Layout & type constants


LONG_SHIFT: int = LL['long_shift']
check.state(LONG_SHIFT == 30, 'ints stub module expects 30-bit PyLong digits')

LONG_NON_SIZE_BITS: int = LL['long_non_size_bits']
LONG_SIGN_MASK: int = LONG['sign_mask']
LONG_BOTH_COMPACT_LIMIT: int = LONG['both_compact_limit']
LONG_THREE_DIGIT_LIMIT: int = 3 * (LONG_BOTH_COMPACT_LIMIT // 2)
NAN_F64: float = float('nan')
INT_TYPE_ADDR: int = LONG['int_type_addr']
BOOL_TYPE_ADDR: int = OBJ.bool_type_addr
TRUE_ADDR: int = LL['true_addr']
NOT_IMPLEMENTED_ADDR: int = LL['not_implemented_addr']

TPFLAGS_LONG_SUBCLASS: int = LL['tpflags_long_subclass']
LONG_TP_AS_NUMBER: int = LL['long_tp_as_number_addr']
LONG_TP_RICHCOMPARE: int = LL['long_tp_richcompare_addr']
LONG_NB_INDEX: int = LL['long_nb_index_addr']

NB_ADD_OFF: int = LL['nb_add_offset']
NB_SUB_OFF: int = LL['nb_subtract_offset']
NB_MUL_OFF: int = LL['nb_multiply_offset']
NB_FLOORDIV_OFF: int = LL['nb_floor_divide_offset']
NB_MOD_OFF: int = LL['nb_remainder_offset']
NB_AND_OFF: int = LL['nb_and_offset']
NB_OR_OFF: int = LL['nb_or_offset']
NB_XOR_OFF: int = LL['nb_xor_offset']
NB_LSHIFT_OFF: int = LL['nb_lshift_offset']
NB_RSHIFT_OFF: int = LL['nb_rshift_offset']
NB_NEG_OFF: int = LL['nb_negative_offset']
NB_INVERT_OFF: int = LL['nb_invert_offset']
NB_INDEX_OFF: int = LL['nb_index_offset']

INT64_MIN: int = ScalarInt(-(1 << 63))
INT64_MAX: int = ScalarInt((1 << 63) - 1)
UINT64_MAX: int = ScalarInt((1 << 64) - 1)
COMPACT_BIT_LIMIT: int = ScalarInt(1 << 30)

SMALL_INT_ZERO_ADDR: int = OBJ.small_int_zero_addr
SMALL_INT_STRIDE: int = OBJ.small_int_stride
SMALL_INT_NEG: int = OBJ.small_int_neg_count
SMALL_INT_POS: int = OBJ.small_int_pos_count
SMALL_INT_SPAN: int = SMALL_INT_NEG + SMALL_INT_POS


# cpy: Objects/longobject.c:PyLong_FromLongLong, Include/internal/pycore_long.h:_PyLong_SMALL_INTS
@mir_inline
def box_i64_fast(v: i64) -> ptr:
    if u64(v + SMALL_INT_NEG) < u64(SMALL_INT_SPAN):
        return SMALL_INT_ZERO_ADDR + v * SMALL_INT_STRIDE
    out: ptr = cpy.PyLong_FromLongLong(v)
    if unlikely(out == NULL):
        cpy.PyErr_Clear()
    return out


# cpy: Objects/longobject.c:PyLong_FromUnsignedLongLong, Include/internal/pycore_long.h:_PyLong_SMALL_INTS
@mir_inline
def box_u64_fast(u: u64) -> ptr:
    if u < u64(SMALL_INT_POS):
        return SMALL_INT_ZERO_ADDR + i64(u) * SMALL_INT_STRIDE
    out: ptr = cpy.PyLong_FromUnsignedLongLong(u)
    if unlikely(out == NULL):
        cpy.PyErr_Clear()
    return out


##
# Inline bit-manipulation & PyLong decoding primitives


# cpy: Include/internal/pycore_bitutils.h:_Py_bit_length
@mir_inline
def u32_bit_length(x: u32) -> i64:
    if x == 0:
        return 0
    n: i64 = 1
    if x >= 0x10000:
        x >>= 16
        n += 16

    if x >= 0x100:
        x >>= 8
        n += 8

    if x >= 0x10:
        x >>= 4
        n += 4

    if x >= 4:
        x >>= 2
        n += 2

    if x >= 2:
        n += 1
    return n


# cpy: Include/internal/pycore_bitutils.h:_Py_bit_length
@mir_inline
def u64_bit_length(u: u64) -> i64:
    if u == 0:
        return 0
    n: i64 = 1
    if u >= 0x100000000:
        u >>= 32
        n += 32

    if u >= 0x10000:
        u >>= 16
        n += 16

    if u >= 0x100:
        u >>= 8
        n += 8

    if u >= 0x10:
        u >>= 4
        n += 4

    if u >= 4:
        u >>= 2
        n += 2

    if u >= 2:
        n += 1
    return n


# cpy: Include/internal/pycore_bitutils.h:_Py_popcount32
@mir_inline
def u32_popcount(x: u32) -> i64:
    x = x - ((x >> 1) & 0x55555555)
    x = (x & 0x33333333) + ((x >> 2) & 0x33333333)
    x = (x + (x >> 4)) & 0x0F0F0F0F
    return i64((x * 0x01010101) >> 24)


# cpy: Include/internal/pycore_bitutils.h:_Py_popcount32
@mir_inline
def u64_popcount(u: u64) -> i64:
    u = u - ((u >> 1) & 0x5555555555555555)
    u = (u & 0x3333333333333333) + ((u >> 2) & 0x3333333333333333)
    u = (u + (u >> 4)) & 0x0F0F0F0F0F0F0F0F
    return i64((u * 0x0101010101010101) >> 56)


# cpy: Objects/longobject.c:int_bit_length_impl, Include/internal/pycore_bitutils.h:_Py_bit_length
@mir_inline
def i64_bit_length(v: i64) -> i64:
    u: u64 = u64(-v) if v < 0 else u64(v)
    return u64_bit_length(u)


# cpy: Objects/longobject.c:int_bit_count_impl, Include/internal/pycore_bitutils.h:_Py_popcount32
@mir_inline
def i64_bit_count(v: i64) -> i64:
    u: u64 = u64(-v) if v < 0 else u64(v)
    return u64_popcount(u)


# cpy: Objects/longobject.c:PyLong_AsLongLong, Include/cpython/longintrepr.h:_PyLongValue
@mir_inline
def try_int64(obj: ptr, out: ptr) -> bool_:
    v = PyLong(obj)
    tag: u64 = v.lv_tag
    nd: u64 = tag >> LONG_NON_SIZE_BITS
    sign_bits: u64 = tag & LONG_SIGN_MASK
    if nd == 0:
        store_i64(out, 0)
        return True

    if nd == 1:
        m: i64 = i64(v.ob_digit[0])
        store_i64(out, -m if sign_bits == 2 else m)
        return True

    if nd == 2:
        m2: i64 = (i64(v.ob_digit[1]) << 30) | i64(v.ob_digit[0])
        store_i64(out, -m2 if sign_bits == 2 else m2)
        return True

    if nd == 3:
        d2: u32 = v.ob_digit[2]
        if d2 < 8:
            m3: i64 = (i64(d2) << 60) | (i64(v.ob_digit[1]) << 30) | i64(v.ob_digit[0])
            store_i64(out, -m3 if sign_bits == 2 else m3)
            return True

        if sign_bits == 2 and d2 == 8 and v.ob_digit[1] == 0 and v.ob_digit[0] == 0:
            store_i64(out, INT64_MIN)
            return True

    return False


# cpy: Objects/longobject.c:PyLong_AsUnsignedLongLong, Include/cpython/longintrepr.h:_PyLongValue
@mir_inline
def try_uint64(obj: ptr, out: ptr) -> bool_:
    v = PyLong(obj)
    tag: u64 = v.lv_tag
    if (tag & LONG_SIGN_MASK) == 2:
        return False
    nd: u64 = tag >> LONG_NON_SIZE_BITS
    if nd == 0:
        store_u64(out, 0)
        return True

    if nd == 1:
        store_u64(out, u64(v.ob_digit[0]))
        return True

    if nd == 2:
        store_u64(out, (u64(v.ob_digit[1]) << 30) | u64(v.ob_digit[0]))
        return True

    if nd == 3:
        d2: u32 = v.ob_digit[2]
        if d2 < 16:
            store_u64(out, (u64(d2) << 60) | (u64(v.ob_digit[1]) << 30) | u64(v.ob_digit[0]))
            return True

    return False


# cpy: Objects/longobject.c:long_bitwise, Include/cpython/longintrepr.h:_PyLongValue
@mir_inline
def try_neg_u64_mask(obj: ptr, out: ptr) -> bool_:
    """
    If `obj` is a negative `PyLong` in `[-2**64, -1]` (e.g. `~u64_val`), store its low 64 two's-complement bits
    (`u64(0) - magnitude`) into `out` and return True.
    """

    v = PyLong(obj)
    tag: u64 = v.lv_tag
    if (tag & LONG_SIGN_MASK) != 2:
        return False
    nd: u64 = tag >> LONG_NON_SIZE_BITS
    if nd == 1:
        store_u64(out, u64(0) - u64(v.ob_digit[0]))
        return True

    if nd == 2:
        m2: u64 = (u64(v.ob_digit[1]) << 30) | u64(v.ob_digit[0])
        store_u64(out, u64(0) - m2)
        return True

    if nd == 3:
        d2: u32 = v.ob_digit[2]
        if d2 < 16:
            m3: u64 = (u64(d2) << 60) | (u64(v.ob_digit[1]) << 30) | u64(v.ob_digit[0])
            store_u64(out, u64(0) - m3)
            return True

        if d2 == 16 and v.ob_digit[1] == 0 and v.ob_digit[0] == 0:
            store_u64(out, u64(0))
            return True

    return False


# cpy: Include/object.h:_object, Include/cpython/object.h:PyTypeObject, Objects/longobject.c:long_richcompare
@mir_inline
def is_plain_int_cmp_obj(x: ptr) -> bool_:
    tp: ptr = PyObj(x).ob_type
    if tp == INT_TYPE_ADDR:
        return True
    t = PyType(tp)
    return (t.tp_flags & TPFLAGS_LONG_SUBCLASS) != 0 and t.tp_richcompare == LONG_TP_RICHCOMPARE


##
# Compiled immortal stubs


# cpy: Objects/abstract.c:_PyNumber_Index, Objects/longobject.c:long_long
# cpy: Include/cpython/object.h:PyNumberMethods
@mir_fn
def ll_is_plain_int_index(tp: ptr) -> i32:
    if tp == INT_TYPE_ADDR:
        return 1
    t = PyType(tp)
    if (t.tp_flags & TPFLAGS_LONG_SUBCLASS) != 0:
        nb: ptr = t.tp_as_number
        if nb != NULL and load_ptr(nb, NB_INDEX_OFF) == LONG_NB_INDEX:
            return 1

    return 0


# cpy: Objects/longobject.c:long_bitwise, Include/cpython/longintrepr.h:_PyLongValue
@mir_fn
def ll_int_and_u59(a: ptr, mask: u64) -> i64:
    """Pure C `a & mask` for exact `int` `a` and `0 <= mask < 2**59`, returning unboxed `i64` (`-1` on type miss)."""

    if unlikely(PyObj(a).ob_type != INT_TYPE_ADDR):
        return -1
    v = PyLong(a)
    tag: u64 = v.lv_tag
    nd: u64 = tag >> LONG_NON_SIZE_BITS
    if nd == 0:
        return 0
    low: u64 = u64(v.ob_digit[0]) if nd == 1 else ((u64(v.ob_digit[1]) << 30) | u64(v.ob_digit[0]))
    if (tag & LONG_SIGN_MASK) == 2:
        low = u64(0) - low
    return i64(low & mask)


# cpy: Objects/longobject.c:int_bit_length_impl
@mir_fn
def ll_int_bit_length(a: ptr) -> i64:
    tp: ptr = PyObj(a).ob_type
    if unlikely(tp != INT_TYPE_ADDR and tp != BOOL_TYPE_ADDR):
        return -1
    v = PyLong(a)
    nd: u64 = v.lv_tag >> LONG_NON_SIZE_BITS
    if nd == 0:
        return 0
    top: u32 = v.ob_digit[i64(nd) - 1]
    bits: i64 = (i64(nd) - 1) * 30 + u32_bit_length(top)
    if unlikely(bits >= COMPACT_BIT_LIMIT):
        return -1
    return bits


# cpy: Objects/longobject.c:int_bit_count_impl
@mir_fn
def ll_int_bit_count(a: ptr) -> i64:
    tp: ptr = PyObj(a).ob_type
    if unlikely(tp != INT_TYPE_ADDR and tp != BOOL_TYPE_ADDR):
        return -1
    v = PyLong(a)
    nd: i64 = i64(v.lv_tag >> LONG_NON_SIZE_BITS)
    cnt: i64 = 0
    i: i64 = 0
    while i < nd:
        cnt += u32_popcount(v.ob_digit[i])
        i += 1

    if unlikely(cnt >= COMPACT_BIT_LIMIT):
        return -1
    return cnt


# cpy: Objects/longobject.c:long_neg, Objects/longobject.c:long_abs, Objects/longobject.c:long_invert
@mir_fn
def ll_int_unary(kind: i32, a: ptr) -> ptr:
    if unlikely(PyObj(a).ob_type != INT_TYPE_ADDR):
        return NULL
    buf: ptr = stack_alloc(8)
    if try_int64(a, buf):
        va: i64 = load_i64(buf)
        if kind == 0:
            if va != INT64_MIN:
                return box_i64_fast(-va)

        elif kind == 1:
            return box_i64_fast(~va)

        else:
            return NULL

    fn: ptr = NULL
    if kind == 0:
        fn = load_ptr(LONG_TP_AS_NUMBER, NB_NEG_OFF)

    elif kind == 1:
        fn = load_ptr(LONG_TP_AS_NUMBER, NB_INVERT_OFF)

    else:
        return NULL

    if unlikely(fn == NULL):
        return NULL
    res: ptr = call_ptr(fn, ptr, (ptr, a))
    if unlikely(res == NULL):
        cpy.PyErr_Clear()
    return res


# cpy: Objects/longobject.c:long_richcompare, Objects/object.c:PyObject_RichCompare
@mir_fn
def ll_int_cmp(op: i32, a: ptr, b: ptr) -> i32:
    if unlikely(not is_plain_int_cmp_obj(a) or not is_plain_int_cmp_obj(b)):
        return -1
    buf_a: ptr = stack_alloc(8)
    buf_b: ptr = stack_alloc(8)
    if try_int64(a, buf_a) and try_int64(b, buf_b):
        va: i64 = load_i64(buf_a)
        vb: i64 = load_i64(buf_b)
        if op == 0:
            return 1 if va < vb else 0
        if op == 1:
            return 1 if va <= vb else 0
        if op == 2:
            return 1 if va == vb else 0
        if op == 3:
            return 1 if va != vb else 0
        if op == 4:
            return 1 if va > vb else 0
        if op == 5:
            return 1 if va >= vb else 0
        return -1

    if try_uint64(a, buf_a) and try_uint64(b, buf_b):
        ua: u64 = load_u64(buf_a)
        ub: u64 = load_u64(buf_b)
        if op == 0:
            return 1 if ua < ub else 0
        if op == 1:
            return 1 if ua <= ub else 0
        if op == 2:
            return 1 if ua == ub else 0
        if op == 3:
            return 1 if ua != ub else 0
        if op == 4:
            return 1 if ua > ub else 0
        if op == 5:
            return 1 if ua >= ub else 0
        return -1

    res: ptr = call_ptr(LONG_TP_RICHCOMPARE, ptr, (ptr, a), (ptr, b), (i32, op))
    if unlikely(res == NULL):
        cpy.PyErr_Clear()
        return -1

    if unlikely(res == NOT_IMPLEMENTED_ADDR):
        cpy.Py_DecRef(res)
        return -1

    ans: i32 = 1 if res == TRUE_ADDR else 0
    cpy.Py_DecRef(res)
    return ans


# cpy: Objects/longobject.c:long_add, Objects/longobject.c:long_sub, Objects/longobject.c:long_mul
# cpy: Objects/longobject.c:long_div, Objects/longobject.c:long_mod, Objects/longobject.c:long_true_divide
@mir_fn
def ll_int_arith(kind: i32, a: ptr, b: ptr) -> ptr:
    if unlikely(PyObj(a).ob_type != INT_TYPE_ADDR or PyObj(b).ob_type != INT_TYPE_ADDR):
        return NULL
    buf_a: ptr = stack_alloc(8)
    buf_b: ptr = stack_alloc(8)
    if try_int64(a, buf_a) and try_int64(b, buf_b):
        va: i64 = load_i64(buf_a)
        vb: i64 = load_i64(buf_b)
        res: i64 = 0
        ok: bool_ = False
        if kind == 0:
            res = va + vb
            ok = ((va ^ res) & (vb ^ res)) >= 0

        elif kind == 1:
            res = va - vb
            ok = ((va ^ vb) & (va ^ res)) >= 0

        elif kind == 2:
            if va == 0 or vb == 0:
                res = 0
                ok = True
            else:
                mag: u64 = u64((va ^ (va >> 63)) | (vb ^ (vb >> 63)))
                if mag < 0x80000000:
                    res = va * vb
                    ok = True

                elif not (va == INT64_MIN and vb == -1):
                    res = va * vb
                    ok = (res // vb) == va

        elif kind == 3:
            if unlikely(vb == 0):
                return NULL

            if not (va == INT64_MIN and vb == -1):
                q: i64 = va // vb
                r: i64 = va % vb
                if r != 0 and (va ^ vb) < 0:
                    q -= 1
                res = q
                ok = True

        elif kind == 4:
            if unlikely(vb == 0):
                return NULL

            if not (va == INT64_MIN and vb == -1):
                rm: i64 = va % vb
                if rm != 0 and (va ^ vb) < 0:
                    rm += vb
                res = rm
                ok = True

        else:
            return NULL

        if ok:
            return box_i64_fast(res)

    fn: ptr = NULL
    if kind == 0:
        fn = load_ptr(LONG_TP_AS_NUMBER, NB_ADD_OFF)

    elif kind == 1:
        fn = load_ptr(LONG_TP_AS_NUMBER, NB_SUB_OFF)

    elif kind == 2:
        fn = load_ptr(LONG_TP_AS_NUMBER, NB_MUL_OFF)

    elif kind == 3:
        fn = load_ptr(LONG_TP_AS_NUMBER, NB_FLOORDIV_OFF)

    elif kind == 4:
        fn = load_ptr(LONG_TP_AS_NUMBER, NB_MOD_OFF)

    else:
        return NULL

    slow: ptr = call_ptr(fn, ptr, (ptr, a), (ptr, b))
    if unlikely(slow == NULL):
        cpy.PyErr_Clear()
    return slow


# cpy: Objects/longobject.c:long_and, Objects/longobject.c:long_or, Objects/longobject.c:long_xor
# cpy: Objects/longobject.c:long_lshift_method, Objects/longobject.c:long_rshift
@mir_fn
def ll_int_bitop(kind: i32, a: ptr, b: ptr) -> ptr:
    if unlikely(PyObj(a).ob_type != INT_TYPE_ADDR or PyObj(b).ob_type != INT_TYPE_ADDR):
        return NULL
    buf_a: ptr = stack_alloc(8)
    buf_b: ptr = stack_alloc(8)
    if try_int64(a, buf_a) and try_int64(b, buf_b):
        va: i64 = load_i64(buf_a)
        vb: i64 = load_i64(buf_b)
        res: i64 = 0
        ok: bool_ = True
        if kind == 0:
            res = va & vb

        elif kind == 1:
            res = va | vb

        elif kind == 2:
            res = va ^ vb

        elif kind == 3:
            if unlikely(vb < 0):
                return NULL

            if vb >= 63:
                ok = False

            elif va != 0 and vb > 0:
                lim: i64 = INT64_MAX >> vb
                if va > lim or va < -lim:
                    ok = False

            if ok:
                res = i64(u64(va) << u64(vb))

        elif kind == 4:
            if unlikely(vb < 0):
                return NULL

            if vb >= 63:
                res = -1 if va < 0 else 0
            else:
                res = va >> vb

        else:
            return NULL

        if ok:
            return box_i64_fast(res)

    if try_uint64(a, buf_a) and try_uint64(b, buf_b):
        ua: u64 = load_u64(buf_a)
        ub: u64 = load_u64(buf_b)
        ures: u64 = 0
        uok: bool_ = True
        if kind == 0:
            ures = ua & ub

        elif kind == 1:
            ures = ua | ub

        elif kind == 2:
            ures = ua ^ ub

        elif kind == 3:
            if ub < 64 and (ua == 0 or ua <= (UINT64_MAX >> ub)):
                ures = ua << ub
            else:
                uok = False

        elif kind == 4:
            ures = 0 if ub >= 64 else (ua >> ub)

        else:
            return NULL

        if uok:
            return box_u64_fast(ures)

    if kind == 0:
        if try_int64(a, buf_a) and try_uint64(b, buf_b):
            return box_u64_fast(u64(load_i64(buf_a)) & load_u64(buf_b))
        if try_uint64(a, buf_a) and try_int64(b, buf_b):
            return box_u64_fast(load_u64(buf_a) & u64(load_i64(buf_b)))
        if try_uint64(a, buf_a) and try_neg_u64_mask(b, buf_b):
            return box_u64_fast(load_u64(buf_a) & load_u64(buf_b))
        if try_neg_u64_mask(a, buf_a) and try_uint64(b, buf_b):
            return box_u64_fast(load_u64(buf_a) & load_u64(buf_b))

    fn: ptr = NULL
    if kind == 0:
        fn = load_ptr(LONG_TP_AS_NUMBER, NB_AND_OFF)

    elif kind == 1:
        fn = load_ptr(LONG_TP_AS_NUMBER, NB_OR_OFF)

    elif kind == 2:
        fn = load_ptr(LONG_TP_AS_NUMBER, NB_XOR_OFF)

    elif kind == 3:
        fn = load_ptr(LONG_TP_AS_NUMBER, NB_LSHIFT_OFF)

    elif kind == 4:
        fn = load_ptr(LONG_TP_AS_NUMBER, NB_RSHIFT_OFF)

    else:
        return NULL

    slow: ptr = call_ptr(fn, ptr, (ptr, a), (ptr, b))
    if unlikely(slow == NULL):
        cpy.PyErr_Clear()
    return slow


# cpy: Include/cpython/longintrepr.h:_PyLongValue, Include/internal/pycore_long.h:_PyLong_DigitCount
@mir_fn
def ll_unbox_int_wide(obj: ptr) -> i64:
    """Cold 2-digit PyLong unbox for `UnboxInt`; returns `INT64_MIN` if outside `[-2**59, 2**59 - 1]`."""

    v = PyLong(obj)
    tag: u64 = v.lv_tag
    if unlikely(tag < u64(LONG_BOTH_COMPACT_LIMIT)):
        if tag < u64(1 << LONG_NON_SIZE_BITS):
            return 0
        mag1: i64 = i64(v.ob_digit[0])
        return -mag1 if (tag & LONG_SIGN_MASK) != u64(0) else mag1
    if tag >= u64(LONG_THREE_DIGIT_LIMIT):
        return INT64_MIN
    mag: i64 = (i64(v.ob_digit[1]) << 30) | i64(v.ob_digit[0])
    sign: i64 = 1 - i64(tag & LONG_SIGN_MASK)
    val: i64 = sign * mag
    if ((val << 4) >> 4) != val:
        return INT64_MIN
    return val


# cpy: Include/cpython/longintrepr.h:_PyLongValue, Include/cpython/floatobject.h:PyFloatObject
@mir_fn
def ll_unbox_number_wide(obj: ptr) -> f64:
    """Cold 2-digit PyLong -> f64 unbox for `UnboxNumber`; returns `NaN` if `|x| > 2**53`."""

    v = PyLong(obj)
    tag: u64 = v.lv_tag
    if unlikely(tag < u64(LONG_BOTH_COMPACT_LIMIT)):
        if tag < u64(1 << LONG_NON_SIZE_BITS):
            return 0.0
        mag1: i64 = i64(v.ob_digit[0])
        return f64(-mag1 if (tag & LONG_SIGN_MASK) != u64(0) else mag1)
    if tag >= u64(LONG_THREE_DIGIT_LIMIT):
        return NAN_F64
    mag: i64 = (i64(v.ob_digit[1]) << 30) | i64(v.ob_digit[0])
    if mag > (i64(1) << 53):
        return NAN_F64
    sign: i64 = 1 - i64(tag & LONG_SIGN_MASK)
    return f64(sign * mag)


# cpy: none (PAAL signed 59-bit overflow-checked i64 multiply helper)
@mir_fn
def ll_mul_s59_checked(a: i64, b: i64) -> i64:
    """Cold checked `a * b` for 59-bit `IntBinary(mul)`; returns `INT64_MIN` on overflow."""

    if b == 0:
        return 0
    if unlikely(a == INT64_MIN and b == -1):
        return INT64_MIN
    res: i64 = a * b
    if res // b != a:
        return INT64_MIN
    if ((res << 4) >> 4) != res:
        return INT64_MIN
    return res


# cpy: none (PAAL signed 64-bit multiply overflow predicate for exact_i64 IntWideChain)
@mir_fn
def ll_mul_i64_ovf(a: i64, b: i64) -> i32:
    """Return 1 iff signed 64-bit `a * b` overflows `int64_t`, else 0."""

    if b == 0:
        return i32(0)
    if unlikely(a == INT64_MIN and b == -1):
        return i32(1)
    if unlikely(b == INT64_MIN and a == -1):
        return i32(1)
    res: i64 = a * b
    return i32(1) if res // b != a else i32(0)


##
# 2-word (128-bit) signed integer arithmetic helpers for round-trip `IntWideChain` cold paths


# cpy: none (PAAL 64x64->128 signed multiply for IntWideChain)
@mir_inline
def i64_mul128_into(a: i64, b: i64, out: ptr) -> i32:
    """Compute exact 128-bit signed `a * b` into `(lo: u64 at out+0, hi: i64 at out+8)`."""

    ua: u64 = u64(a)
    ub: u64 = u64(b)
    a0: u64 = ua & u64(0xFFFFFFFF)
    a1: u64 = ua >> u64(32)
    b0: u64 = ub & u64(0xFFFFFFFF)
    b1: u64 = ub >> u64(32)
    p00: u64 = a0 * b0
    p01: u64 = a0 * b1
    p10: u64 = a1 * b0
    p11: u64 = a1 * b1
    mid: u64 = (p00 >> u64(32)) + (p01 & u64(0xFFFFFFFF)) + (p10 & u64(0xFFFFFFFF))
    lo: u64 = (p00 & u64(0xFFFFFFFF)) | (mid << u64(32))
    hi_u: u64 = p11 + (p01 >> u64(32)) + (p10 >> u64(32)) + (mid >> u64(32))
    hi_s: i64 = i64(hi_u) - ((a >> 63) & b) - ((b >> 63) & a)
    store_u64(out, 0, lo)
    store_i64(out, 8, hi_s)
    return 0


# cpy: none (PAAL O(1) unsigned 128-by-64 remainder via Knuth 2-limb division)
@mir_inline
def u128_rem_u64(hi: u64, lo: u64, d: u64) -> u64:
    """Return exact `(hi * 2**64 + lo) % d` for any `d >= 1`."""

    r_hi: u64 = hi % d
    if r_hi == u64(0):
        return lo % d

    if d < u64(0x100000000):
        r1: u64 = ((r_hi << u64(32)) | (lo >> u64(32))) % d
        return ((r1 << u64(32)) | (lo & u64(0xFFFFFFFF))) % d

    s: u64 = u64(64 - u64_bit_length(d))
    dn: u64 = d << s
    un1: u64 = r_hi
    if s != u64(0):
        un1 = (r_hi << s) | (lo >> (u64(64) - s))
    un0: u64 = lo << s

    dn1: u64 = dn >> u64(32)
    dn0: u64 = dn & u64(0xFFFFFFFF)
    un32: u64 = un0 >> u64(32)
    un10: u64 = un0 & u64(0xFFFFFFFF)

    q1: u64 = un1 // dn1
    rhat: u64 = un1 - q1 * dn1
    if q1 >= u64(0x100000000):
        q1 = u64(0xFFFFFFFF)
        rhat = un1 - q1 * dn1
    if rhat < u64(0x100000000) and q1 * dn0 > (rhat << u64(32)) + un32:
        q1 -= u64(1)
        rhat += dn1
        if rhat < u64(0x100000000) and q1 * dn0 > (rhat << u64(32)) + un32:
            q1 -= u64(1)
    un21: u64 = (un1 << u64(32)) + un32 - q1 * dn

    q0: u64 = un21 // dn1
    rhat = un21 - q0 * dn1
    if q0 >= u64(0x100000000):
        q0 = u64(0xFFFFFFFF)
        rhat = un21 - q0 * dn1
    if rhat < u64(0x100000000) and q0 * dn0 > (rhat << u64(32)) + un10:
        q0 -= u64(1)
        rhat += dn1
        if rhat < u64(0x100000000) and q0 * dn0 > (rhat << u64(32)) + un10:
            q0 -= u64(1)
    rem_norm: u64 = (un21 << u64(32)) + un10 - q0 * dn
    return rem_norm >> s


# cpy: none (PAAL Python floor-modulo on signed 128-bit integer by non-zero i64)
@mir_inline
def i128_mod_i64(hi: i64, lo: u64, m: i64) -> i64:
    """Return exact Python `(hi * 2**64 + lo) % m` for `m != 0` and `m != INT64_MIN`."""

    d: u64 = u64(-m) if m < 0 else u64(m)
    neg: bool_ = hi < 0
    uhi: u64 = u64(hi)
    ulo: u64 = lo
    if neg:
        ulo = u64(0) - lo
        borrow: u64 = u64(1) if lo != u64(0) else u64(0)
        uhi = u64(0) - uhi - borrow
    r: u64 = u128_rem_u64(uhi, ulo, d)
    if r != u64(0) and neg != (m < 0):
        r = d - r
    if m < 0:
        return -i64(r)
    return i64(r)


# cpy: none (PAAL 2-word signed `(a * b) % m` cold stub for IntWideChain)
@mir_fn
def ll_wide_mul_mod(a: i64, b: i64, m: i64) -> i64:
    """Exact Python `(a * b) % m` via 128-bit intermediate (`m != 0`, `m != INT64_MIN`)."""

    buf: ptr = stack_alloc(16)
    i64_mul128_into(a, b, buf)
    return i128_mod_i64(load_i64(buf, 8), load_u64(buf, 0), m)


# cpy: none (PAAL 2-word signed `(a * b + c) % m` cold stub for IntWideChain)
@mir_fn
def ll_wide_mul_add_mod(a: i64, b: i64, c: i64, m: i64) -> i64:
    """Exact Python `(a * b + c) % m` via 128-bit intermediate (`m != 0`, `m != INT64_MIN`)."""

    buf: ptr = stack_alloc(16)
    i64_mul128_into(a, b, buf)
    lo: u64 = load_u64(buf, 0)
    hi: i64 = load_i64(buf, 8)
    lo2: u64 = lo + u64(c)
    carry: i64 = 1 if lo2 < lo else 0
    hi2: i64 = hi + (c >> 63) + carry
    return i128_mod_i64(hi2, lo2, m)


# cpy: none (PAAL 2-word signed `(a * b) >> k` returning s59 or INT64_MIN on out-of-range)
@mir_fn
def ll_wide_mul_rshift_s59(a: i64, b: i64, k: i64) -> i64:
    """Exact `(a * b) >> k` for `0 <= k < 64`; returns `INT64_MIN` if `k` invalid or result outside `s59`."""

    if unlikely(u64(k) >= u64(64)):
        return INT64_MIN
    buf: ptr = stack_alloc(16)
    i64_mul128_into(a, b, buf)
    lo: u64 = load_u64(buf, 0)
    hi: i64 = load_i64(buf, 8)
    res: i64 = i64(lo)
    hi_out: i64 = hi
    if k != 0:
        res = i64((lo >> u64(k)) | (u64(hi) << u64(64 - k)))
        hi_out = hi >> k
    if hi_out != (res >> 63) or ((res << 4) >> 4) != res:
        return INT64_MIN
    return res


# cpy: none (PAAL general 2-word signed `a * b` into 16-byte buffer for IntWideChain)
@mir_fn
def ll_wide_mul_into(out: ptr, a: i64, b: i64) -> i32:
    """Store exact 128-bit signed `a * b` into `(lo: u64 at out+0, hi: i64 at out+8)`."""

    return i64_mul128_into(a, b, out)


# cpy: none (PAAL general 2-word signed floor-modulo from 16-byte buffer for IntWideChain)
@mir_fn
def ll_wide_mod_from(w: ptr, m: i64) -> i64:
    """Return exact Python `w % m` from 16-byte `(lo: u64, hi: i64)` buffer (`m != 0`, `m != INT64_MIN`)."""

    return i128_mod_i64(load_i64(w, 8), load_u64(w, 0), m)


##
# Registration


def register(reg: StubRegistry) -> None:
    reg.register('ll_unbox_int_wide', ll_unbox_int_wide)
    reg.register('ll_unbox_number_wide', ll_unbox_number_wide)
    reg.register('ll_mul_s59_checked', ll_mul_s59_checked)
    reg.register('ll_mul_i64_ovf', ll_mul_i64_ovf)
    reg.register('ll_wide_mul_mod', ll_wide_mul_mod)
    reg.register('ll_wide_mul_add_mod', ll_wide_mul_add_mod)
    reg.register('ll_wide_mul_rshift_s59', ll_wide_mul_rshift_s59)
    reg.register('ll_wide_mul_into', ll_wide_mul_into)
    reg.register('ll_wide_mod_from', ll_wide_mod_from)
    reg.register('ll_is_plain_int_index', ll_is_plain_int_index)
    reg.register('ll_int_bit_length', ll_int_bit_length)
    reg.register('ll_int_bit_count', ll_int_bit_count)
    reg.register('ll_int_and_u59', ll_int_and_u59)
    reg.register('ll_int_unary', ll_int_unary)
    reg.register('ll_int_cmp', ll_int_cmp)
    reg.register('ll_int_arith', ll_int_arith)
    reg.register('ll_int_bitop', ll_int_bitop)

    for op_name, kind in (('neg', 0), ('invert', 1)):
        reg.register(f'll_int_unary_{op_name}', ll_int_unary, spec={'kind': kind})
    for cmp_name, op in (('lt', 0), ('le', 1), ('eq', 2), ('ne', 3), ('gt', 4), ('ge', 5)):
        reg.register(f'll_int_cmp_{cmp_name}', ll_int_cmp, spec={'op': op})
    for arith_name, kind in (('add', 0), ('sub', 1), ('mul', 2), ('floordiv', 3), ('mod', 4)):
        reg.register(f'll_int_arith_{arith_name}', ll_int_arith, spec={'kind': kind})
    for bit_name, kind in (('and', 0), ('or', 1), ('xor', 2), ('lshift', 3), ('rshift', 4)):
        reg.register(f'll_int_bitop_{bit_name}', ll_int_bitop, spec={'kind': kind})
