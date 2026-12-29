"""Pure-Python MIR intrinsics for `tuple` indexing, slicing, concatenation, splicing, and ordering."""
import typing as ta

from ..layouts import LL
from ..layouts import LONG
from ..layouts import OBJ
from ..layouts import PyBytes
from ..layouts import PyFloat
from ..layouts import PyList
from ..layouts import PyObj
from ..layouts import PyTuple
from ..layouts import PyType
from ..layouts import PyUnicode
from ..types import NULL
from ..types import ScalarInt
from ..types import atomic_load_u8_relaxed
from ..types import atomic_store_u8_relaxed
from ..types import bool_
from ..types import cpy
from ..types import f64
from ..types import i32
from ..types import i64
from ..types import incref
from ..types import likely
from ..types import load_i64
from ..types import load_ptr
from ..types import mir_fn
from ..types import mir_inline
from ..types import ptr
from ..types import stack_alloc
from ..types import store_i64
from ..types import store_ptr
from ..types import u8
from ..types import u32
from ..types import u64
from ..types import unlikely
from .ints import try_int64


if ta.TYPE_CHECKING:
    from ..compiler import StubRegistry


##
# Layout & type constants


LIST_TYPE_ADDR: int = OBJ.list_type_addr
TUPLE_TYPE_ADDR: int = OBJ.tuple_type_addr
TUPLE_ITEMS_OFF: int = OBJ.tuple_items_offset
BYTES_TYPE_ADDR: int = OBJ.bytes_type_addr
UNICODE_TYPE_ADDR: int = OBJ.unicode_type_addr
INT_TYPE_ADDR: int = LONG['int_type_addr']
FLOAT_TYPE_ADDR: int = LL['float_type_addr']
BOOL_TYPE_ADDR: int = OBJ.bool_type_addr
FALSE_ADDR: int = LL['false_addr']
OB_MUTEX_OFF: int = LL['ob_mutex_offset']
CS_SIZE: int = LL['critical_section_size']
ASCII_OBJECT_SIZE: int = OBJ.ascii_object_size
UNICODE_COMPACT_ASCII_MASK: int = OBJ.unicode_compact_ascii_mask
UNICODE_COMPACT_ASCII_VALUE: int = OBJ.unicode_compact_ascii_value
EMPTY_TUPLE_ADDR: int = id(())
TPFLAGS_HAVE_GC: int = LL['tpflags_have_gc']
OB_GC_BITS_OFF: int = OBJ.ob_gc_bits_offset
GC_BITS_TRACKED: int = LL['gc_bits_tracked']
BYTES_SVAL_OFF: int = LL['bytes_sval_offset']
PY_SSIZE_T_MAX: int = ScalarInt((1 << 63) - 1)


##
# Tuple helpers & stubs


# cpy: Include/internal/pycore_gc.h:_PyObject_GC_MAY_BE_TRACKED
@mir_inline
def _obj_may_be_tracked(item: ptr) -> bool_:
    tp: ptr = PyObj(item).ob_type
    if (PyType(tp).tp_flags & TPFLAGS_HAVE_GC) == 0:
        return False
    if tp == TUPLE_TYPE_ADDR:
        return (atomic_load_u8_relaxed(item, OB_GC_BITS_OFF) & u8(GC_BITS_TRACKED)) != u8(0)
    return True


# cpy: Include/internal/pycore_gc.h:_PyObject_GC_UNTRACK, Python/gc_free_threading.c:PyObject_GC_UnTrack
@mir_inline
def _gc_untrack_fresh(op: ptr) -> None:
    bits: u8 = atomic_load_u8_relaxed(op, OB_GC_BITS_OFF)
    atomic_store_u8_relaxed(op, OB_GC_BITS_OFF, bits & u8(~GC_BITS_TRACKED))


# cpy: Objects/tupleobject.c:tuple_item, Objects/tupleobject.c:tuple_subscript
@mir_inline
def tuple_item_inline(tup: ptr, idx: i64) -> ptr:
    t = PyTuple(tup)
    sz: i64 = t.ob_size
    if idx < 0:
        idx += sz
    if unlikely(u64(idx) >= u64(sz)):
        return NULL
    return t.ob_item[idx]


# cpy: Objects/tupleobject.c:tuple_slice, Objects/tupleobject.c:_PyTuple_BinarySlice
@mir_fn
def ll_tuple_slice(t: ptr, start: i64, stop: i64, none_mask: i32, tid: u64) -> ptr:
    n: i64 = PyTuple(t).ob_size
    lo: i64 = 0 if (none_mask & 1) != 0 else start
    hi: i64 = n if (none_mask & 2) != 0 else stop
    if lo < 0:
        lo += n
        if lo < 0:
            lo = 0

    elif lo > n:
        lo = n

    if hi < 0:
        hi += n
        if hi < 0:
            hi = 0

    elif hi > n:
        hi = n

    cnt: i64 = hi - lo
    if cnt <= 0:
        return EMPTY_TUPLE_ADDR

    if lo == 0 and hi == n:
        incref(t, tid)
        return t

    out: ptr = cpy.PyTuple_New(cnt)
    if unlikely(out == NULL):
        cpy.PyErr_Clear()
        return NULL

    src: ptr = t + TUPLE_ITEMS_OFF + lo * 8
    dst: ptr = out + TUPLE_ITEMS_OFF
    track: bool_ = False
    i: i64 = 0
    while i < cnt:
        item: ptr = load_ptr(src, i * 8)
        incref(item, tid)
        if _obj_may_be_tracked(item):
            track = True
        store_ptr(dst, i * 8, item)
        i += 1

    if not track:
        _gc_untrack_fresh(out)
    return out


# cpy: Objects/tupleobject.c:_PyTuple_Concat
@mir_fn
def ll_tuple_concat(a: ptr, b: ptr, tid: u64) -> ptr:
    na: i64 = PyTuple(a).ob_size
    nb: i64 = PyTuple(b).ob_size
    if na == 0:
        incref(b, tid)
        return b

    if nb == 0:
        incref(a, tid)
        return a

    if unlikely(na > PY_SSIZE_T_MAX - nb):
        return NULL

    out: ptr = cpy.PyTuple_New(na + nb)
    if unlikely(out == NULL):
        cpy.PyErr_Clear()
        return NULL

    dst: ptr = out + TUPLE_ITEMS_OFF
    src_a: ptr = a + TUPLE_ITEMS_OFF
    src_b: ptr = b + TUPLE_ITEMS_OFF
    track: bool_ = False
    i: i64 = 0
    while i < na:
        item_a: ptr = load_ptr(src_a, i * 8)
        incref(item_a, tid)
        if _obj_may_be_tracked(item_a):
            track = True
        store_ptr(dst, i * 8, item_a)
        i += 1

    j: i64 = 0
    while j < nb:
        item_b: ptr = load_ptr(src_b, j * 8)
        incref(item_b, tid)
        if _obj_may_be_tracked(item_b):
            track = True
        store_ptr(dst, (na + j) * 8, item_b)
        j += 1

    if not track:
        _gc_untrack_fresh(out)
    return out


# cpy: Objects/tupleobject.c:PyTuple_New, Python/bytecodes.c:BUILD_TUPLE
@mir_fn
def ll_tuple_splice(desc: ptr, nparts: i64, tid: u64) -> ptr:
    cs: ptr = stack_alloc(CS_SIZE)
    locked_lst: ptr = NULL
    total: i64 = 0
    p: i64 = 0
    while p < nparts:
        base: ptr = desc + p * 32
        kind: i64 = load_i64(base, 0)
        cnt: i64 = 1
        if kind == -2:
            obj: ptr = load_ptr(base, 8)
            tp: ptr = PyObj(obj).ob_type
            if likely(tp == TUPLE_TYPE_ADDR):
                n: i64 = PyTuple(obj).ob_size
                store_i64(base, 16, 0)
                store_i64(base, 24, n)
                cnt = n
            elif tp == LIST_TYPE_ADDR:
                hdr = PyObj(obj)
                if not (
                        hdr.ob_ref_local == u32(1) and hdr.ob_tid == tid and
                        hdr.ob_ref_shared == i64(0) and atomic_load_u8_relaxed(obj, OB_MUTEX_OFF) == u8(0)
                ):
                    if locked_lst == NULL:
                        cpy.PyCriticalSection_Begin(cs, obj)
                        locked_lst = obj
                    elif locked_lst != obj:
                        cpy.PyCriticalSection_End(cs)
                        return NULL
                n_l: i64 = PyList(obj).ob_size
                store_i64(base, 0, -3)
                store_i64(base, 24, n_l)
                cnt = n_l
            else:
                if locked_lst != NULL:
                    cpy.PyCriticalSection_End(cs)
                return NULL

        elif kind >= 0:
            obj_s: ptr = load_ptr(base, 8)
            n_s: i64 = PyTuple(obj_s).ob_size
            lo: i64 = 0 if (kind & 1) != 0 else load_i64(base, 16)
            hi: i64 = n_s if (kind & 2) != 0 else load_i64(base, 24)
            if lo < 0:
                lo += n_s
                if lo < 0:
                    lo = 0

            elif lo > n_s:
                lo = n_s

            if hi < 0:
                hi += n_s
                if hi < 0:
                    hi = 0

            elif hi > n_s:
                hi = n_s

            cnt = hi - lo
            if cnt < 0:
                cnt = 0
            store_i64(base, 16, lo)
            store_i64(base, 24, cnt)

        if unlikely(cnt > PY_SSIZE_T_MAX - total):
            if locked_lst != NULL:
                cpy.PyCriticalSection_End(cs)
            return NULL
        total += cnt
        p += 1

    if total == 0:
        if locked_lst != NULL:
            cpy.PyCriticalSection_End(cs)
        return EMPTY_TUPLE_ADDR

    out: ptr = cpy.PyTuple_New(total)
    if unlikely(out == NULL):
        if locked_lst != NULL:
            cpy.PyCriticalSection_End(cs)
        cpy.PyErr_Clear()
        return NULL

    dst: ptr = out + TUPLE_ITEMS_OFF
    pos: i64 = 0
    track: bool_ = False
    p = 0
    while p < nparts:
        base2: ptr = desc + p * 32
        kind2: i64 = load_i64(base2, 0)
        obj2: ptr = load_ptr(base2, 8)
        if kind2 == -1:
            incref(obj2, tid)
            if _obj_may_be_tracked(obj2):
                track = True
            store_ptr(dst, pos * 8, obj2)
            pos += 1
        elif kind2 == -3:
            cnt_l: i64 = load_i64(base2, 24)
            src_l: ptr = PyList(obj2).ob_item
            il: i64 = 0
            while il < cnt_l:
                el_l: ptr = load_ptr(src_l, il * 8)
                incref(el_l, tid)
                if _obj_may_be_tracked(el_l):
                    track = True
                store_ptr(dst, (pos + il) * 8, el_l)
                il += 1
            pos += cnt_l
        else:
            lo2: i64 = load_i64(base2, 16)
            cnt2: i64 = load_i64(base2, 24)
            src2: ptr = obj2 + TUPLE_ITEMS_OFF + lo2 * 8
            i2: i64 = 0
            while i2 < cnt2:
                el: ptr = load_ptr(src2, i2 * 8)
                incref(el, tid)
                if _obj_may_be_tracked(el):
                    track = True
                store_ptr(dst, (pos + i2) * 8, el)
                i2 += 1
            pos += cnt2
        p += 1

    if locked_lst != NULL:
        cpy.PyCriticalSection_End(cs)
    if not track:
        _gc_untrack_fresh(out)
    return out


# cpy: Objects/tupleobject.c:tuple_richcompare, Objects/unicodeobject.c:PyUnicode_Compare
@mir_inline
def _elem_order_cmp(a: ptr, b: ptr) -> i32:
    # Returns: -2 = bail/slow, -1 = a < b, 0 = a == b, 1 = a > b, 2 = unordered (NaN).
    if a == b:
        return 0
    ta: ptr = PyObj(a).ob_type
    tb: ptr = PyObj(b).ob_type
    if ta == BOOL_TYPE_ADDR and tb == BOOL_TYPE_ADDR:
        return -1 if a == FALSE_ADDR else 1

    if (ta == INT_TYPE_ADDR or ta == BOOL_TYPE_ADDR) and (tb == INT_TYPE_ADDR or tb == BOOL_TYPE_ADDR):  # noqa: SIM109
        buf: ptr = stack_alloc(16)
        if not try_int64(a, buf) or not try_int64(b, buf + 8):
            return -2
        ai: i64 = load_i64(buf)
        bi: i64 = load_i64(buf + 8)
        if ai < bi:
            return -1
        if ai > bi:
            return 1
        return 0

    if ta == UNICODE_TYPE_ADDR and tb == UNICODE_TYPE_ADDR:
        ua = PyUnicode(a)
        ub = PyUnicode(b)
        if (
                (ua.state & UNICODE_COMPACT_ASCII_MASK) == UNICODE_COMPACT_ASCII_VALUE and
                (ub.state & UNICODE_COMPACT_ASCII_MASK) == UNICODE_COMPACT_ASCII_VALUE
        ):
            la: i64 = ua.length
            lb: i64 = ub.length
            mn: i64 = la if la < lb else lb
            if mn > 0:
                c: i32 = cpy.memcmp(a + ASCII_OBJECT_SIZE, b + ASCII_OBJECT_SIZE, u64(mn))
                if c != 0:
                    return -1 if c < 0 else 1
            if la < lb:
                return -1
            if la > lb:
                return 1
            return 0
        uc: i32 = cpy.PyUnicode_Compare(a, b)
        if uc < 0:
            return -1
        if uc > 0:
            return 1
        return 0

    if ta == FLOAT_TYPE_ADDR and tb == FLOAT_TYPE_ADDR:
        af: f64 = PyFloat(a).ob_fval
        bf: f64 = PyFloat(b).ob_fval
        if af < bf:
            return -1
        if af > bf:
            return 1
        if af == bf:
            return 0
        return 2

    if ta == BYTES_TYPE_ADDR and tb == BYTES_TYPE_ADDR:
        bla: i64 = PyBytes(a).ob_size
        blb: i64 = PyBytes(b).ob_size
        bmn: i64 = bla if bla < blb else blb
        if bmn > 0:
            bc: i32 = cpy.memcmp(a + BYTES_SVAL_OFF, b + BYTES_SVAL_OFF, u64(bmn))
            if bc != 0:
                return -1 if bc < 0 else 1
        if bla < blb:
            return -1
        if bla > blb:
            return 1
        return 0

    return -2


# cpy: none (pure order-op dispatch helper for tuple_richcompare)
@mir_inline
def _apply_order_op(op_code: i32, cmp_res: i32) -> i32:
    # op_code: 0 = lt, 1 = le, 2 = gt, 3 = ge
    if cmp_res == -2:
        return -1
    if cmp_res == 2:
        return 0
    if op_code == 0:
        return 1 if cmp_res < 0 else 0
    if op_code == 1:
        return 1 if cmp_res <= 0 else 0
    if op_code == 2:
        return 1 if cmp_res > 0 else 0
    return 1 if cmp_res >= 0 else 0


# cpy: Objects/tupleobject.c:tuple_richcompare
@mir_fn
def ll_tuple_order_cmp(op_code: i32, a: ptr, b: ptr) -> i32:
    na: i64 = PyTuple(a).ob_size
    nb: i64 = PyTuple(b).ob_size
    n: i64 = na if na < nb else nb
    ia: ptr = a + TUPLE_ITEMS_OFF
    ib: ptr = b + TUPLE_ITEMS_OFF
    i: i64 = 0
    while i < n:
        c: i32 = _elem_order_cmp(load_ptr(ia, i * 8), load_ptr(ib, i * 8))
        if c != 0:
            return _apply_order_op(op_code, c)
        i = i + 1
    lc: i32 = -1 if na < nb else (1 if na > nb else 0)
    return _apply_order_op(op_code, lc)


# cpy: Objects/tupleobject.c:tuple_richcompare
@mir_fn
def ll_tuple2_vs_tuple_order_cmp(op_code: i32, a0: ptr, a1: ptr, other: ptr, swapped: i32) -> i32:
    nb: i64 = PyTuple(other).ob_size
    if nb == 0:
        lc0: i32 = -1 if swapped != 0 else 1
        return _apply_order_op(op_code, lc0)
    ib: ptr = other + TUPLE_ITEMS_OFF
    b0: ptr = load_ptr(ib, 0)
    c0: i32 = _elem_order_cmp(b0, a0) if swapped != 0 else _elem_order_cmp(a0, b0)
    if c0 != 0:
        return _apply_order_op(op_code, c0)
    if nb == 1:
        lc1: i32 = -1 if swapped != 0 else 1
        return _apply_order_op(op_code, lc1)
    b1: ptr = load_ptr(ib, 8)
    c1: i32 = _elem_order_cmp(b1, a1) if swapped != 0 else _elem_order_cmp(a1, b1)
    if c1 != 0:
        return _apply_order_op(op_code, c1)
    if nb == 2:
        return _apply_order_op(op_code, 0)
    lc2: i32 = 1 if swapped != 0 else -1
    return _apply_order_op(op_code, lc2)


# cpy: Objects/tupleobject.c:tuple_richcompare
@mir_fn
def ll_tuple2_pair_order_cmp(op_code: i32, a0: ptr, a1: ptr, b0: ptr, b1: ptr) -> i32:
    c0: i32 = _elem_order_cmp(a0, b0)
    if c0 != 0:
        return _apply_order_op(op_code, c0)
    c1: i32 = _elem_order_cmp(a1, b1)
    return _apply_order_op(op_code, c1)


# cpy: Objects/tupleobject.c:tuple_richcompare
@mir_fn
def ll_tuple3_pair_order_cmp(op_code: i32, a0: ptr, a1: ptr, a2: ptr, b0: ptr, b1: ptr, b2: ptr) -> i32:
    c0: i32 = _elem_order_cmp(a0, b0)
    if c0 != 0:
        return _apply_order_op(op_code, c0)
    c1: i32 = _elem_order_cmp(a1, b1)
    if c1 != 0:
        return _apply_order_op(op_code, c1)
    c2: i32 = _elem_order_cmp(a2, b2)
    return _apply_order_op(op_code, c2)


##
# Registration


def register(reg: StubRegistry) -> None:
    reg.register('ll_tuple_slice', ll_tuple_slice)
    reg.register('ll_tuple_concat', ll_tuple_concat)
    reg.register('ll_tuple_splice', ll_tuple_splice)
    reg.register('ll_tuple_order_cmp', ll_tuple_order_cmp)
    reg.register('ll_tuple2_vs_tuple_order_cmp', ll_tuple2_vs_tuple_order_cmp)
    reg.register('ll_tuple2_pair_order_cmp', ll_tuple2_pair_order_cmp)
    reg.register('ll_tuple3_pair_order_cmp', ll_tuple3_pair_order_cmp)
