"""
Pure-Python MIR intrinsics for `ord`, `str`/`bytes` methods (`strip`, `join`, `find`, `split`), and `int.to_bytes`.
"""
import typing as ta

from ..layouts import ENTRY
from ..layouts import LL
from ..layouts import LONG
from ..layouts import OBJ
from ..layouts import PyBytes
from ..layouts import PyList
from ..layouts import PyLong
from ..layouts import PyObj
from ..layouts import PyUnicode
from ..layouts import PyVarObj
from ..types import NULL
from ..types import ScalarInt
from ..types import bool_
from ..types import cpy
from ..types import decref
from ..types import i32
from ..types import i64
from ..types import likely
from ..types import load_i32
from ..types import load_ptr
from ..types import load_u8
from ..types import load_u16
from ..types import load_u32
from ..types import load_u64
from ..types import mir_fn
from ..types import mir_inline
from ..types import ptr
from ..types import rt
from ..types import stack_alloc
from ..types import store_ptr
from ..types import store_u8
from ..types import u8
from ..types import u32
from ..types import u64
from ..types import unlikely


if ta.TYPE_CHECKING:
    from ..compiler import StubRegistry


##
# Layout, type, and method constants


TRUE_ADDR: int = id(True)
FALSE_ADDR: int = id(False)
NONE_ADDR: int = LL['none_addr']
EMPTY_STR_ADDR: int = id('')
EMPTY_BYTES_ADDR: int = id(b'')
STR_STRIP_ADDR: int = id(str.strip)
STR_LSTRIP_ADDR: int = id(str.lstrip)
STR_RSTRIP_ADDR: int = id(str.rstrip)
STR_LOWER_ADDR: int = id(str.lower)
STR_UPPER_ADDR: int = id(str.upper)
STR_STARTSWITH_ADDR: int = id(str.startswith)
STR_ENDSWITH_ADDR: int = id(str.endswith)
STR_FIND_ADDR: int = id(str.find)
STR_SPLIT_ADDR: int = id(str.split)
STR_ISDIGIT_ADDR: int = id(str.isdigit)
STR_ISALPHA_ADDR: int = id(str.isalpha)
STR_ISALNUM_ADDR: int = id(str.isalnum)
STR_ISSPACE_ADDR: int = id(str.isspace)
BYTES_JOIN_ADDR: int = id(bytes.join)
INT_TO_BYTES_ADDR: int = id(int.to_bytes)
INT_TYPE_ADDR: int = LONG['int_type_addr']
UNICODE_TYPE_ADDR: int = OBJ.unicode_type_addr
BYTES_TYPE_ADDR: int = OBJ.bytes_type_addr
LIST_TYPE_ADDR: int = OBJ.list_type_addr
TUPLE_TYPE_ADDR: int = OBJ.tuple_type_addr
GEN_TYPE_ADDR: int = LL['gen_type_addr']
TSTATE_TID_OFF: int = ENTRY['tstate_tid_offset']
BOTH_COMPACT_LIMIT: int = LONG['both_compact_limit']
SIGN_MASK: int = LONG['sign_mask']
SMALL_INT_ZERO_ADDR: int = OBJ.small_int_zero_addr
SMALL_INT_STRIDE: int = OBJ.small_int_stride
SMALL_INT_NEG: int = OBJ.small_int_neg_count
SMALL_INT_SPAN: int = SMALL_INT_NEG + OBJ.small_int_pos_count
ASCII_OBJECT_SIZE: int = OBJ.ascii_object_size
ASCII_STRINGS_ADDR: int = OBJ.ascii_strings_addr
ASCII_STRINGS_STRIDE: int = OBJ.ascii_strings_stride
BYTES_SVAL_OFF: int = LL['bytes_sval_offset']
CS_SIZE: int = LL['critical_section_size']
PY_SSIZE_T_MAX: int = ScalarInt((1 << 63) - 1)
UNICODE_COMPACT_SIZE: int = LL['unicode_compact_size']
UNICODE_COMPACT_BIT: int = LL['unicode_compact_bit']
UNICODE_KIND_MASK: int = LL['unicode_kind_mask']
UNICODE_KIND_1BYTE: int = LL['unicode_kind_1byte']
UNICODE_KIND_2BYTE: int = LL['unicode_kind_2byte']
UNICODE_KIND_4BYTE: int = LL['unicode_kind_4byte']
UNICODE_COMPACT_ASCII_MASK: int = OBJ.unicode_compact_ascii_mask
UNICODE_COMPACT_ASCII_VALUE: int = OBJ.unicode_compact_ascii_value
TUPLE_ITEMS_OFF: int = OBJ.tuple_items_offset


##
# String, bytes, and int method stubs


# cpy: Python/bltinmodule.c:builtin_ord, Include/cpython/unicodeobject.h:PyASCIIObject
@mir_inline
def ord_fast_inline(obj: ptr) -> i64:
    """Inline `ord(c)` for 1-char compact `str` (ASCII/UCS1/UCS2/UCS4) and 1-byte `bytes`; returns -1 on miss."""

    tp: ptr = PyObj(obj).ob_type
    if likely(tp == UNICODE_TYPE_ADDR):
        u = PyUnicode(obj)
        if unlikely(u.length != 1):
            return -1
        st: u32 = u.state
        if likely((st & UNICODE_COMPACT_ASCII_MASK) == UNICODE_COMPACT_ASCII_VALUE):
            return i64(load_u8(obj + ASCII_OBJECT_SIZE, 0))

        if (st & UNICODE_COMPACT_BIT) != u32(0):
            kind: u32 = st & UNICODE_KIND_MASK
            if kind == UNICODE_KIND_1BYTE:
                return i64(load_u8(obj + UNICODE_COMPACT_SIZE, 0))
            if kind == UNICODE_KIND_2BYTE:
                return i64(load_u16(obj + UNICODE_COMPACT_SIZE, 0))
            if kind == UNICODE_KIND_4BYTE:
                return i64(load_u32(obj + UNICODE_COMPACT_SIZE, 0))

        return -1

    if tp == BYTES_TYPE_ADDR:
        b = PyBytes(obj)
        if unlikely(b.ob_size != 1):
            return -1
        return i64(b.ob_sval[0])

    return -1


# cpy: Include/internal/pycore_long.h:_PyLong_IsCompact, Include/internal/pycore_long.h:_PyLong_CompactValue
@mir_inline
def _unbox_compact_int(obj: ptr, out_ok: ptr) -> i64:
    """If `obj` is an exact 1-digit `int`, writes 1 to `*out_ok` and returns its i64 value; else writes 0."""

    if likely(PyObj(obj).ob_type == INT_TYPE_ADDR):
        tag: u64 = PyLong(obj).lv_tag
        if likely(tag < u64(BOTH_COMPACT_LIMIT)):
            store_ptr(out_ok, 0, ptr(1))
            digit: i64 = i64(PyLong(obj).ob_digit[0])
            sign: i64 = 1 - i64(tag & u64(SIGN_MASK))
            return sign * digit

    store_ptr(out_ok, 0, NULL)
    return 0


# cpy: none (inline short-buffer byte copy helper)
@mir_inline
def _copy_ascii_bytes(dst: ptr, src: ptr, n: i64) -> None:
    if likely(n <= 16):
        j: i64 = 0
        while j < n:
            store_u8(dst, j, load_u8(src, j))
            j += 1
    else:
        cpy.memcpy(dst, src, u64(n))


# cpy: Objects/unicodeobject.c:_Py_ascii_whitespace
@mir_inline
def _is_ascii_space(c: u8) -> bool_:
    if c == u8(32):
        return True
    if likely(c > u8(32)):
        return False
    return (c >= u8(9) and c <= u8(13)) or c >= u8(28)


# cpy: Objects/unicodeobject.c:do_strip, Objects/unicodeobject.c:unicode_strip_impl
@mir_fn
def _ll_str_strip0(s: ptr, do_left: bool_, do_right: bool_) -> ptr:
    u = PyUnicode(s)
    if likely((u.state & u32(UNICODE_COMPACT_ASCII_MASK)) == u32(UNICODE_COMPACT_ASCII_VALUE)):
        n: i64 = u.length
        data: ptr = s + ASCII_OBJECT_SIZE
        lo: i64 = 0
        hi: i64 = n
        if do_left:
            while lo < hi and _is_ascii_space(load_u8(data, lo)):
                lo += 1

        if do_right:
            while hi > lo and _is_ascii_space(load_u8(data, hi - 1)):
                hi -= 1

        if lo == 0 and hi == n:
            cpy.Py_IncRef(s)
            return s

        if lo >= hi:
            return ptr(EMPTY_STR_ADDR)

        nlen: i64 = hi - lo
        if nlen == 1:
            return ptr(ASCII_STRINGS_ADDR) + i64(load_u8(data, lo)) * ASCII_STRINGS_STRIDE

        out: ptr = cpy.PyUnicode_New(nlen, i32(127))
        if unlikely(out == NULL):
            return NULL
        _copy_ascii_bytes(out + ASCII_OBJECT_SIZE, data + lo, nlen)
        return out

    return cpy.PyObject_CallOneArg(
        ptr(STR_STRIP_ADDR if (do_left and do_right) else (STR_LSTRIP_ADDR if do_left else STR_RSTRIP_ADDR)),
        s,
    )


# cpy: Objects/unicodeobject.c:ascii_upper_or_lower, Objects/unicodeobject.c:unicode_lower_impl
@mir_fn
def _ll_str_case(s: ptr, to_upper: bool_) -> ptr:
    u = PyUnicode(s)
    if likely((u.state & u32(UNICODE_COMPACT_ASCII_MASK)) == u32(UNICODE_COMPACT_ASCII_VALUE)):
        n: i64 = u.length
        data: ptr = s + ASCII_OBJECT_SIZE
        lo_ch: u8 = u8(97 if to_upper else 65)
        hi_ch: u8 = u8(122 if to_upper else 90)
        first: i64 = 0
        while first < n:
            ch: u8 = load_u8(data, first)
            if ch >= lo_ch and ch <= hi_ch:
                break
            first += 1

        if first == n:
            cpy.Py_IncRef(s)
            return s

        if n == 1:
            c1: u8 = load_u8(data, 0) ^ u8(32)
            return ptr(ASCII_STRINGS_ADDR) + i64(c1) * ASCII_STRINGS_STRIDE

        out: ptr = cpy.PyUnicode_New(n, i32(127))
        if unlikely(out == NULL):
            return NULL
        dst: ptr = out + ASCII_OBJECT_SIZE
        if first > 0:
            _copy_ascii_bytes(dst, data, first)
        i: i64 = first
        while i < n:
            c: u8 = load_u8(data, i)
            if c >= lo_ch and c <= hi_ch:
                c = c ^ u8(32)
            store_u8(dst, i, c)
            i += 1

        return out

    return cpy.PyObject_CallOneArg(ptr(STR_UPPER_ADDR if to_upper else STR_LOWER_ADDR), s)


# cpy: Objects/unicodeobject.c:tailmatch, Objects/unicodeobject.c:unicode_startswith_impl
@mir_fn
def _ll_str_affix1(s: ptr, sub: ptr, is_end: bool_) -> ptr:
    if likely(PyObj(sub).ob_type == UNICODE_TYPE_ADDR):
        us = PyUnicode(s)
        up = PyUnicode(sub)
        if likely(
                (us.state & u32(UNICODE_COMPACT_ASCII_MASK)) == u32(UNICODE_COMPACT_ASCII_VALUE) and
                (up.state & u32(UNICODE_COMPACT_ASCII_MASK)) == u32(UNICODE_COMPACT_ASCII_VALUE),
        ):
            slen: i64 = us.length
            plen: i64 = up.length
            if plen > slen:
                return ptr(FALSE_ADDR)
            src: ptr = (s + ASCII_OBJECT_SIZE + (slen - plen)) if is_end else (s + ASCII_OBJECT_SIZE)
            pat: ptr = sub + ASCII_OBJECT_SIZE
            i: i64 = 0
            while i < plen:
                if load_u8(src, i) != load_u8(pat, i):
                    return ptr(FALSE_ADDR)
                i += 1

            return ptr(TRUE_ADDR)

    args: ptr = stack_alloc(16)
    store_ptr(args, 0, s)
    store_ptr(args, 8, sub)
    return cpy.PyObject_Vectorcall(
        ptr(STR_ENDSWITH_ADDR if is_end else STR_STARTSWITH_ADDR),
        args,
        u64(2),
        NULL,
    )


# cpy: Objects/unicodeobject.c:PyUnicode_Join, Objects/unicodeobject.c:_PyUnicode_JoinArray
@mir_fn
def ll_str_join(sep: ptr, seq: ptr) -> ptr:
    us = PyUnicode(sep)
    if likely((us.state & u32(UNICODE_COMPACT_ASCII_MASK)) == u32(UNICODE_COMPACT_ASCII_VALUE)):
        tp: ptr = PyObj(seq).ob_type
        is_list: bool_ = tp == LIST_TYPE_ADDR
        if likely(is_list or tp == TUPLE_TYPE_ADDR):
            cs: ptr = stack_alloc(CS_SIZE)
            if is_list:
                cpy.PyCriticalSection_Begin(cs, seq)

            cnt: i64 = PyVarObj(seq).ob_size
            if cnt == 0:
                if is_list:
                    cpy.PyCriticalSection_End(cs)
                return ptr(EMPTY_STR_ADDR)

            items: ptr = PyList(seq).ob_item if is_list else (seq + TUPLE_ITEMS_OFF)
            if cnt == 1:
                it0: ptr = load_ptr(items, 0)
                if likely(PyObj(it0).ob_type == UNICODE_TYPE_ADDR):
                    cpy.Py_IncRef(it0)
                    if is_list:
                        cpy.PyCriticalSection_End(cs)
                    return it0

                if is_list:
                    cpy.PyCriticalSection_End(cs)
                return cpy.PyUnicode_Join(sep, seq)

            sep_len: i64 = us.length
            total: i64 = 0
            ok: i32 = 1
            i: i64 = 0
            while i < cnt:
                it: ptr = load_ptr(items, i * 8)
                if unlikely(PyObj(it).ob_type != UNICODE_TYPE_ADDR):
                    ok = 0
                    break
                ui = PyUnicode(it)
                if unlikely((ui.state & u32(UNICODE_COMPACT_ASCII_MASK)) != u32(UNICODE_COMPACT_ASCII_VALUE)):
                    ok = 0
                    break
                ilen: i64 = ui.length
                if unlikely(ilen > PY_SSIZE_T_MAX - total):
                    ok = 0
                    break
                total += ilen
                i += 1

            if likely(ok != 0):
                if likely(sep_len == 0 or (cnt - 1) <= (PY_SSIZE_T_MAX - total) // sep_len):
                    total_out: i64 = total + (sep_len * (cnt - 1) if sep_len > 0 else 0)
                    if total_out == 0:
                        if is_list:
                            cpy.PyCriticalSection_End(cs)
                        return ptr(EMPTY_STR_ADDR)

                    out: ptr = cpy.PyUnicode_New(total_out, i32(127))
                    if unlikely(out == NULL):
                        if is_list:
                            cpy.PyCriticalSection_End(cs)
                        return NULL

                    dst: ptr = out + ASCII_OBJECT_SIZE
                    sep_data: ptr = sep + ASCII_OBJECT_SIZE
                    i = 0
                    while i < cnt:
                        if i > 0 and sep_len > 0:
                            _copy_ascii_bytes(dst, sep_data, sep_len)
                            dst += sep_len
                        it2: ptr = load_ptr(items, i * 8)
                        ilen2: i64 = PyUnicode(it2).length
                        if ilen2 > 0:
                            _copy_ascii_bytes(dst, it2 + ASCII_OBJECT_SIZE, ilen2)
                            dst += ilen2
                        i += 1

                    if is_list:
                        cpy.PyCriticalSection_End(cs)
                    return out

            if is_list:
                cpy.PyCriticalSection_End(cs)

    return cpy.PyUnicode_Join(sep, seq)


# cpy: Objects/unicodeobject.c:PyUnicode_Join, Objects/unicodeobject.c:_PyUnicode_JoinArray
@mir_fn
def ll_str_join_ts(tstate: ptr, sep: ptr, seq: ptr) -> ptr:
    """`str.join(seq)` with native generator draining (32-slot zero-list stack buffer + hoisted spill)."""

    if PyObj(seq).ob_type == GEN_TYPE_ADDR:
        tid: u64 = load_u64(tstate, TSTATE_TID_OFF)
        buf: ptr = stack_alloc(256)  # 32 pointers
        st_slot: ptr = stack_alloc(8)
        n: i64 = rt.ll_gen_drain_buf(tstate, seq, buf, i64(32), tid, st_slot)
        st: i32 = load_i32(st_slot, 0)
        if unlikely(st < i32(0)):
            k_e: i64 = 0
            while k_e < n:
                decref(load_ptr(buf, k_e * 8), tid)
                k_e += 1
            return NULL

        if likely(st == i32(0)):
            if n == 0:
                return ptr(EMPTY_STR_ADDR)
            if n == 1:
                it0: ptr = load_ptr(buf, 0)
                if likely(PyObj(it0).ob_type == UNICODE_TYPE_ADDR):
                    return it0
                res1: ptr = cpy.PyUnicode_JoinArray(sep, buf, i64(1))
                decref(it0, tid)
                return res1

            us = PyUnicode(sep)
            if likely((us.state & u32(UNICODE_COMPACT_ASCII_MASK)) == u32(UNICODE_COMPACT_ASCII_VALUE)):
                sep_len: i64 = us.length
                total: i64 = 0
                ok: i32 = 1
                i: i64 = 0
                while i < n:
                    it: ptr = load_ptr(buf, i * 8)
                    if unlikely(PyObj(it).ob_type != UNICODE_TYPE_ADDR):
                        ok = 0
                        break
                    ui = PyUnicode(it)
                    if unlikely((ui.state & u32(UNICODE_COMPACT_ASCII_MASK)) != u32(UNICODE_COMPACT_ASCII_VALUE)):
                        ok = 0
                        break
                    ilen: i64 = ui.length
                    if unlikely(ilen > PY_SSIZE_T_MAX - total):
                        ok = 0
                        break
                    total += ilen
                    i += 1

                if likely(ok != 0 and (sep_len == 0 or (n - 1) <= (PY_SSIZE_T_MAX - total) // sep_len)):
                    total_out: i64 = total + (sep_len * (n - 1) if sep_len > 0 else 0)
                    out: ptr = ptr(EMPTY_STR_ADDR)
                    if total_out > 0:
                        out = cpy.PyUnicode_New(total_out, i32(127))
                        if likely(out != NULL):
                            dst: ptr = out + ASCII_OBJECT_SIZE
                            sep_data: ptr = sep + ASCII_OBJECT_SIZE
                            i = 0
                            while i < n:
                                if i > 0 and sep_len > 0:
                                    _copy_ascii_bytes(dst, sep_data, sep_len)
                                    dst += sep_len
                                it2: ptr = load_ptr(buf, i * 8)
                                ilen2: i64 = PyUnicode(it2).length
                                if ilen2 > 0:
                                    _copy_ascii_bytes(dst, it2 + ASCII_OBJECT_SIZE, ilen2)
                                    dst += ilen2
                                i += 1
                    k_ok: i64 = 0
                    while k_ok < n:
                        decref(load_ptr(buf, k_ok * 8), tid)
                        k_ok += 1
                    return out

            res_a: ptr = cpy.PyUnicode_JoinArray(sep, buf, n)
            k_a: i64 = 0
            while k_a < n:
                decref(load_ptr(buf, k_a * 8), tid)
                k_a += 1
            return res_a

        # Spill >32 items into a fresh list and continue draining natively.
        lst: ptr = cpy.PyList_New(n)
        if unlikely(lst == NULL):
            k_s: i64 = 0
            while k_s < n:
                decref(load_ptr(buf, k_s * 8), tid)
                k_s += 1
            return NULL
        ldst: ptr = PyList(lst).ob_item
        j: i64 = 0
        while j < n:
            store_ptr(ldst, j * 8, load_ptr(buf, j * 8))
            j += 1
        if unlikely(rt.ll_gen_drain_list(tstate, seq, lst, tid) < i32(0)):
            decref(lst, tid)
            return NULL
        res_l: ptr = ll_str_join(sep, lst)
        decref(lst, tid)
        return res_l

    return ll_str_join(sep, seq)


# cpy: Objects/bytesobject.c:bytes_join_impl, Objects/stringlib/join.h:bytes_join_lock_held
@mir_fn
def ll_bytes_join(sep: ptr, seq: ptr) -> ptr:
    tp: ptr = PyObj(seq).ob_type
    is_list: bool_ = tp == LIST_TYPE_ADDR
    if likely(is_list or tp == TUPLE_TYPE_ADDR):
        cs: ptr = stack_alloc(CS_SIZE)
        if is_list:
            cpy.PyCriticalSection_Begin(cs, seq)

        cnt: i64 = PyVarObj(seq).ob_size
        if cnt == 0:
            if is_list:
                cpy.PyCriticalSection_End(cs)
            return ptr(EMPTY_BYTES_ADDR)

        items: ptr = PyList(seq).ob_item if is_list else (seq + TUPLE_ITEMS_OFF)
        if cnt == 1:
            it0: ptr = load_ptr(items, 0)
            if likely(PyObj(it0).ob_type == BYTES_TYPE_ADDR):
                cpy.Py_IncRef(it0)
                if is_list:
                    cpy.PyCriticalSection_End(cs)
                return it0

            if is_list:
                cpy.PyCriticalSection_End(cs)
            args1: ptr = stack_alloc(16)
            store_ptr(args1, 0, sep)
            store_ptr(args1, 8, seq)
            return cpy.PyObject_Vectorcall(ptr(BYTES_JOIN_ADDR), args1, u64(2), NULL)

        sep_len: i64 = PyBytes(sep).ob_size
        total: i64 = 0
        ok: i32 = 1
        i: i64 = 0
        while i < cnt:
            it: ptr = load_ptr(items, i * 8)
            if unlikely(PyObj(it).ob_type != BYTES_TYPE_ADDR):
                ok = 0
                break
            ilen: i64 = PyBytes(it).ob_size
            if unlikely(ilen > PY_SSIZE_T_MAX - total):
                ok = 0
                break
            total += ilen
            i += 1

        if likely(ok != 0):
            if likely(sep_len == 0 or (cnt - 1) <= (PY_SSIZE_T_MAX - total) // sep_len):
                total_out: i64 = total + (sep_len * (cnt - 1) if sep_len > 0 else 0)
                if total_out == 0:
                    if is_list:
                        cpy.PyCriticalSection_End(cs)
                    return ptr(EMPTY_BYTES_ADDR)

                out: ptr = cpy.PyBytes_FromStringAndSize(NULL, total_out)
                if unlikely(out == NULL):
                    if is_list:
                        cpy.PyCriticalSection_End(cs)
                    return NULL

                dst: ptr = out + BYTES_SVAL_OFF
                sep_data: ptr = sep + BYTES_SVAL_OFF
                i = 0
                while i < cnt:
                    if i > 0 and sep_len > 0:
                        _copy_ascii_bytes(dst, sep_data, sep_len)
                        dst += sep_len
                    it2: ptr = load_ptr(items, i * 8)
                    ilen2: i64 = PyBytes(it2).ob_size
                    if ilen2 > 0:
                        _copy_ascii_bytes(dst, it2 + BYTES_SVAL_OFF, ilen2)
                        dst += ilen2
                    i += 1

                if is_list:
                    cpy.PyCriticalSection_End(cs)
                return out

        if is_list:
            cpy.PyCriticalSection_End(cs)

    args: ptr = stack_alloc(16)
    store_ptr(args, 0, sep)
    store_ptr(args, 8, seq)
    return cpy.PyObject_Vectorcall(ptr(BYTES_JOIN_ADDR), args, u64(2), NULL)


# cpy: Objects/bytesobject.c:bytes_join_impl, Objects/stringlib/join.h:bytes_join_lock_held
@mir_fn
def ll_bytes_join_ts(tstate: ptr, sep: ptr, seq: ptr) -> ptr:
    """`bytes.join(seq)` with native generator draining (32-slot zero-list stack buffer + hoisted spill)."""

    if PyObj(seq).ob_type == GEN_TYPE_ADDR:
        tid: u64 = load_u64(tstate, TSTATE_TID_OFF)
        buf: ptr = stack_alloc(256)  # 32 pointers
        st_slot: ptr = stack_alloc(8)
        n: i64 = rt.ll_gen_drain_buf(tstate, seq, buf, i64(32), tid, st_slot)
        st: i32 = load_i32(st_slot, 0)
        if unlikely(st < i32(0)):
            k_e: i64 = 0
            while k_e < n:
                decref(load_ptr(buf, k_e * 8), tid)
                k_e += 1
            return NULL

        if likely(st == i32(0)):
            if n == 0:
                return ptr(EMPTY_BYTES_ADDR)
            if n == 1:
                it0: ptr = load_ptr(buf, 0)
                if likely(PyObj(it0).ob_type == BYTES_TYPE_ADDR):
                    return it0

            sep_len: i64 = PyBytes(sep).ob_size
            total: i64 = 0
            ok: i32 = 1
            i: i64 = 0
            while i < n:
                it: ptr = load_ptr(buf, i * 8)
                if unlikely(PyObj(it).ob_type != BYTES_TYPE_ADDR):
                    ok = 0
                    break
                ilen: i64 = PyBytes(it).ob_size
                if unlikely(ilen > PY_SSIZE_T_MAX - total):
                    ok = 0
                    break
                total += ilen
                i += 1

            if likely(ok != 0 and (sep_len == 0 or (n - 1) <= (PY_SSIZE_T_MAX - total) // sep_len)):
                total_out: i64 = total + (sep_len * (n - 1) if sep_len > 0 else 0)
                out: ptr = ptr(EMPTY_BYTES_ADDR)
                if total_out > 0:
                    out = cpy.PyBytes_FromStringAndSize(NULL, total_out)
                    if likely(out != NULL):
                        dst: ptr = out + BYTES_SVAL_OFF
                        sep_data: ptr = sep + BYTES_SVAL_OFF
                        i = 0
                        while i < n:
                            if i > 0 and sep_len > 0:
                                _copy_ascii_bytes(dst, sep_data, sep_len)
                                dst += sep_len
                            it2: ptr = load_ptr(buf, i * 8)
                            ilen2: i64 = PyBytes(it2).ob_size
                            if ilen2 > 0:
                                _copy_ascii_bytes(dst, it2 + BYTES_SVAL_OFF, ilen2)
                                dst += ilen2
                            i += 1
                k_ok: i64 = 0
                while k_ok < n:
                    decref(load_ptr(buf, k_ok * 8), tid)
                    k_ok += 1
                return out

            # Non-bytes item (e.g. bytearray/memoryview/error): delegate via list to preserve buffer protocol & errors.
            lst_fb: ptr = cpy.PyList_New(n)
            if unlikely(lst_fb == NULL):
                k_fb: i64 = 0
                while k_fb < n:
                    decref(load_ptr(buf, k_fb * 8), tid)
                    k_fb += 1
                return NULL
            ldst_fb: ptr = PyList(lst_fb).ob_item
            j_fb: i64 = 0
            while j_fb < n:
                store_ptr(ldst_fb, j_fb * 8, load_ptr(buf, j_fb * 8))
                j_fb += 1
            res_fb: ptr = ll_bytes_join(sep, lst_fb)
            decref(lst_fb, tid)
            return res_fb

        # Spill >32 items into a fresh list and continue draining natively.
        lst: ptr = cpy.PyList_New(n)
        if unlikely(lst == NULL):
            k_s: i64 = 0
            while k_s < n:
                decref(load_ptr(buf, k_s * 8), tid)
                k_s += 1
            return NULL
        ldst: ptr = PyList(lst).ob_item
        j: i64 = 0
        while j < n:
            store_ptr(ldst, j * 8, load_ptr(buf, j * 8))
            j += 1
        if unlikely(rt.ll_gen_drain_list(tstate, seq, lst, tid) < i32(0)):
            decref(lst, tid)
            return NULL
        res_l: ptr = ll_bytes_join(sep, lst)
        decref(lst, tid)
        return res_l

    return ll_bytes_join(sep, seq)


# cpy: Objects/unicodeobject.c:unicode_isdigit_impl, Objects/unicodeobject.c:unicode_isalpha_impl
@mir_fn
def _ll_str_ctype(s: ptr, mode: i32) -> ptr:
    u = PyUnicode(s)
    if likely((u.state & u32(UNICODE_COMPACT_ASCII_MASK)) == u32(UNICODE_COMPACT_ASCII_VALUE)):
        n: i64 = u.length
        if n == 0:
            return ptr(FALSE_ADDR)
        data: ptr = s + ASCII_OBJECT_SIZE
        i: i64 = 0
        while i < n:
            c: u8 = load_u8(data, i)
            if mode == 0:
                if c < u8(48) or c > u8(57):
                    return ptr(FALSE_ADDR)

            elif mode == 1:
                lc: u8 = c | u8(32)
                if lc < u8(97) or lc > u8(122):
                    return ptr(FALSE_ADDR)

            elif mode == 2:
                lc2: u8 = c | u8(32)
                if not ((lc2 >= u8(97) and lc2 <= u8(122)) or (c >= u8(48) and c <= u8(57))):
                    return ptr(FALSE_ADDR)

            else:
                if not _is_ascii_space(c):
                    return ptr(FALSE_ADDR)

            i += 1

        return ptr(TRUE_ADDR)

    return cpy.PyObject_CallOneArg(
        ptr(
            STR_ISDIGIT_ADDR if mode == 0 else
            STR_ISALPHA_ADDR if mode == 1 else
            STR_ISALNUM_ADDR if mode == 2 else
            STR_ISSPACE_ADDR,
        ),
        s,
    )


# cpy: Objects/longobject.c:PyLong_FromLongLong
@mir_inline
def _box_small_or_long(v: i64) -> ptr:
    shifted: u64 = u64(v + SMALL_INT_NEG)
    if likely(shifted < u64(SMALL_INT_SPAN)):
        return ptr(SMALL_INT_ZERO_ADDR) + v * SMALL_INT_STRIDE
    return cpy.PyLong_FromLongLong(v)


# cpy: Objects/unicodeobject.c:any_find_slice, Objects/stringlib/find.h:find_slice
@mir_inline
def _ascii_find_core(sdata: ptr, slen: i64, pdata: ptr, plen: i64, start: i64) -> i64:
    lo: i64 = start
    if lo < 0:
        lo += slen
        if lo < 0:
            lo = 0

    if plen == 0:
        return lo if lo <= slen else -1

    if lo > slen - plen:
        return -1

    first: i32 = i32(load_u8(pdata, 0))
    if plen == 1:
        hit: ptr = cpy.memchr(sdata + lo, first, u64(slen - lo))
        if hit == NULL:
            return -1
        return i64(hit) - i64(sdata)

    limit: i64 = slen - plen + 1
    pos: i64 = lo
    while pos < limit:
        hit2: ptr = cpy.memchr(sdata + pos, first, u64(limit - pos))
        if hit2 == NULL:
            return -1
        idx: i64 = i64(hit2) - i64(sdata)
        if cpy.memcmp(hit2 + 1, pdata + 1, u64(plen - 1)) == 0:
            return idx
        pos = idx + 1

    return -1


# cpy: Objects/unicodeobject.c:unicode_find_impl, Objects/unicodeobject.c:any_find_slice
@mir_fn
def ll_str_find1(s: ptr, sub: ptr) -> ptr:
    if likely(PyObj(sub).ob_type == UNICODE_TYPE_ADDR):
        us = PyUnicode(s)
        up = PyUnicode(sub)
        if likely(
                (us.state & u32(UNICODE_COMPACT_ASCII_MASK)) == u32(UNICODE_COMPACT_ASCII_VALUE) and
                (up.state & u32(UNICODE_COMPACT_ASCII_MASK)) == u32(UNICODE_COMPACT_ASCII_VALUE),
        ):
            idx: i64 = _ascii_find_core(
                s + ASCII_OBJECT_SIZE, us.length,
                sub + ASCII_OBJECT_SIZE, up.length,
                0,
            )
            return _box_small_or_long(idx)

    args: ptr = stack_alloc(16)
    store_ptr(args, 0, s)
    store_ptr(args, 8, sub)
    return cpy.PyObject_Vectorcall(ptr(STR_FIND_ADDR), args, u64(2), NULL)


# cpy: Objects/unicodeobject.c:unicode_find_impl, Objects/unicodeobject.c:any_find_slice
@mir_fn
def ll_str_find2(s: ptr, sub: ptr, start_obj: ptr) -> ptr:
    if likely(PyObj(sub).ob_type == UNICODE_TYPE_ADDR):
        us = PyUnicode(s)
        up = PyUnicode(sub)
        if likely(
                (us.state & u32(UNICODE_COMPACT_ASCII_MASK)) == u32(UNICODE_COMPACT_ASCII_VALUE) and
                (up.state & u32(UNICODE_COMPACT_ASCII_MASK)) == u32(UNICODE_COMPACT_ASCII_VALUE),
        ):
            ok_slot: ptr = stack_alloc(8)
            start: i64 = 0
            start_ok: bool_ = start_obj == ptr(NONE_ADDR)
            if not start_ok:
                start = _unbox_compact_int(start_obj, ok_slot)
                start_ok = load_ptr(ok_slot, 0) != NULL

            if likely(start_ok):
                idx: i64 = _ascii_find_core(
                    s + ASCII_OBJECT_SIZE, us.length,
                    sub + ASCII_OBJECT_SIZE, up.length,
                    start,
                )
                return _box_small_or_long(idx)

    args: ptr = stack_alloc(24)
    store_ptr(args, 0, s)
    store_ptr(args, 8, sub)
    store_ptr(args, 16, start_obj)
    return cpy.PyObject_Vectorcall(ptr(STR_FIND_ADDR), args, u64(3), NULL)


# cpy: Objects/unicodeobject.c:unicode_split_impl, Objects/stringlib/split.h:split_char
@mir_fn
def ll_str_split1(s: ptr, sep: ptr) -> ptr:
    if likely(PyObj(sep).ob_type == UNICODE_TYPE_ADDR):
        us = PyUnicode(s)
        up = PyUnicode(sep)
        if likely(
                (us.state & u32(UNICODE_COMPACT_ASCII_MASK)) == u32(UNICODE_COMPACT_ASCII_VALUE) and
                (up.state & u32(UNICODE_COMPACT_ASCII_MASK)) == u32(UNICODE_COMPACT_ASCII_VALUE) and
                up.length == 1,
        ):
            slen: i64 = us.length
            sdata: ptr = s + ASCII_OBJECT_SIZE
            delim: i32 = i32(load_u8(sep + ASCII_OBJECT_SIZE, 0))

            # Pass 1: count delimiter occurrences.
            cnt: i64 = 0
            pos: i64 = 0
            while pos < slen:
                hit: ptr = cpy.memchr(sdata + pos, delim, u64(slen - pos))
                if hit == NULL:
                    break
                cnt += 1
                pos = i64(hit) - i64(sdata) + 1

            res: ptr = cpy.PyList_New(cnt + 1)
            if unlikely(res == NULL):
                return NULL
            out_items: ptr = PyList(res).ob_item

            if cnt == 0:
                cpy.Py_IncRef(s)
                store_ptr(out_items, 0, s)
                return res

            # Pass 2: materialize substrings.
            idx: i64 = 0
            pos = 0
            while idx < cnt:
                hit2: ptr = cpy.memchr(sdata + pos, delim, u64(slen - pos))
                end: i64 = i64(hit2) - i64(sdata)
                plen: i64 = end - pos
                part: ptr = NULL
                if plen == 0:
                    part = ptr(EMPTY_STR_ADDR)

                elif plen == 1:
                    part = ptr(ASCII_STRINGS_ADDR) + i64(load_u8(sdata, pos)) * ASCII_STRINGS_STRIDE

                else:
                    part = cpy.PyUnicode_New(plen, i32(127))
                    if unlikely(part == NULL):
                        cpy.Py_DecRef(res)
                        return NULL
                    _copy_ascii_bytes(part + ASCII_OBJECT_SIZE, sdata + pos, plen)

                store_ptr(out_items, idx * 8, part)
                idx += 1
                pos = end + 1

            tail_len: i64 = slen - pos
            tail: ptr = NULL
            if tail_len == 0:
                tail = ptr(EMPTY_STR_ADDR)

            elif tail_len == 1:
                tail = ptr(ASCII_STRINGS_ADDR) + i64(load_u8(sdata, pos)) * ASCII_STRINGS_STRIDE

            else:
                tail = cpy.PyUnicode_New(tail_len, i32(127))
                if unlikely(tail == NULL):
                    cpy.Py_DecRef(res)
                    return NULL
                _copy_ascii_bytes(tail + ASCII_OBJECT_SIZE, sdata + pos, tail_len)

            store_ptr(out_items, cnt * 8, tail)
            return res

    args: ptr = stack_alloc(16)
    store_ptr(args, 0, s)
    store_ptr(args, 8, sep)
    return cpy.PyObject_Vectorcall(ptr(STR_SPLIT_ADDR), args, u64(2), NULL)


# cpy: Objects/longobject.c:int_to_bytes_impl, Objects/longobject.c:_PyLong_AsByteArray
@mir_fn
def ll_int_to_bytes1(val_obj: ptr, len_obj: ptr) -> ptr:
    ok_slot: ptr = stack_alloc(8)
    length: i64 = _unbox_compact_int(len_obj, ok_slot)
    if likely(load_ptr(ok_slot, 0) != NULL and length >= 0 and length <= 8):
        tag: u64 = PyLong(val_obj).lv_tag
        nd: u64 = tag >> u64(3)
        if likely((tag & u64(2)) == u64(0) and nd <= u64(2)):
            uval: u64 = u64(0)
            if nd == u64(1):
                uval = u64(PyLong(val_obj).ob_digit[0])

            elif nd == u64(2):
                uval = u64(PyLong(val_obj).ob_digit[0]) | (u64(PyLong(val_obj).ob_digit[1]) << u64(30))

            if length == 0:
                if uval == u64(0):
                    return ptr(EMPTY_BYTES_ADDR)

            elif length == 8 or uval < (u64(1) << u64(length * 8)):
                out: ptr = cpy.PyBytes_FromStringAndSize(NULL, length)
                if unlikely(out == NULL):
                    return NULL
                dst: ptr = out + BYTES_SVAL_OFF
                k: i64 = length - 1
                while k >= 0:
                    store_u8(dst, k, u8(uval & u64(255)))
                    uval = uval >> u64(8)
                    k -= 1
                return out

    args: ptr = stack_alloc(16)
    store_ptr(args, 0, val_obj)
    store_ptr(args, 8, len_obj)
    return cpy.PyObject_Vectorcall(ptr(INT_TO_BYTES_ADDR), args, u64(2), NULL)


# cpy: Objects/bytesobject.c:bytes_decode_impl, Objects/unicodeobject.c:PyUnicode_DecodeUTF8Stateful
@mir_fn
def ll_bytes_decode_utf8_2(b: ptr, enc: ptr, errors: ptr) -> ptr:
    """
    Pure non-Python fast path for `bytes.decode(const_utf8, errors_str)`: validates NUL-free compact ASCII `errors`
    and valid UTF-8 (8-byte SWAR ASCII fast path + RFC 3629 validation), returning an owned `str`, `ptr(1)` bail
    on invalid UTF-8 / non-ASCII `errors` (so custom error handlers run in CPython), or `NULL` on OOM.
    """

    if unlikely(PyObj(b).ob_type != ptr(BYTES_TYPE_ADDR) or PyObj(errors).ob_type != ptr(UNICODE_TYPE_ADDR)):
        return ptr(1)

    eu = PyUnicode(errors)
    if unlikely((eu.state & u32(UNICODE_COMPACT_ASCII_MASK)) != u32(UNICODE_COMPACT_ASCII_VALUE)):
        return ptr(1)
    elen: i64 = eu.length
    edat: ptr = errors + ASCII_OBJECT_SIZE
    ei: i64 = 0
    while ei < elen:
        if unlikely(load_u8(edat, ei) == u8(0)):
            return ptr(1)
        ei += 1

    sz: i64 = PyBytes(b).ob_size
    if sz == 0:
        return ptr(EMPTY_STR_ADDR)

    src: ptr = b + BYTES_SVAL_OFF
    i: i64 = 0
    ascii_only: bool_ = True
    while i + 8 <= sz:
        if unlikely((load_u64(src, i) & u64(0x8080_8080_8080_8080)) != u64(0)):
            ascii_only = False
            break
        i += 8

    if ascii_only:
        while i < sz:
            if unlikely(load_u8(src, i) >= u8(0x80)):
                ascii_only = False
                break
            i += 1

    if likely(ascii_only):
        if sz == 1:
            return ptr(ASCII_STRINGS_ADDR + i64(load_u8(src, 0)) * ASCII_STRINGS_STRIDE)
        out: ptr = cpy.PyUnicode_New(sz, i32(127))
        if unlikely(out == NULL):
            return NULL
        cpy.memcpy(out + ASCII_OBJECT_SIZE, src, u64(sz))
        return out

    # Validate multi-byte UTF-8 per RFC 3629 starting at the first non-ASCII byte `i`.
    while i < sz:
        c0: u8 = load_u8(src, i)
        if c0 < u8(0x80):
            i += 1
            continue
        if c0 >= u8(0xC2) and c0 <= u8(0xDF):
            if unlikely(i + 1 >= sz):
                return ptr(1)
            c1: u8 = load_u8(src, i + 1)
            if unlikely((c1 & u8(0xC0)) != u8(0x80)):
                return ptr(1)
            i += 2
            continue
        if c0 >= u8(0xE0) and c0 <= u8(0xEF):
            if unlikely(i + 2 >= sz):
                return ptr(1)
            c1_3: u8 = load_u8(src, i + 1)
            c2_3: u8 = load_u8(src, i + 2)
            if unlikely((c1_3 & u8(0xC0)) != u8(0x80) or (c2_3 & u8(0xC0)) != u8(0x80)):
                return ptr(1)
            if unlikely(c0 == u8(0xE0) and c1_3 < u8(0xA0)):
                return ptr(1)
            if unlikely(c0 == u8(0xED) and c1_3 >= u8(0xA0)):
                return ptr(1)
            i += 3
            continue
        if c0 >= u8(0xF0) and c0 <= u8(0xF4):
            if unlikely(i + 3 >= sz):
                return ptr(1)
            c1_4: u8 = load_u8(src, i + 1)
            c2_4: u8 = load_u8(src, i + 2)
            c3_4: u8 = load_u8(src, i + 3)
            if unlikely(
                    (c1_4 & u8(0xC0)) != u8(0x80) or
                    (c2_4 & u8(0xC0)) != u8(0x80) or
                    (c3_4 & u8(0xC0)) != u8(0x80),
            ):
                return ptr(1)
            if unlikely(c0 == u8(0xF0) and c1_4 < u8(0x90)):
                return ptr(1)
            if unlikely(c0 == u8(0xF4) and c1_4 >= u8(0x90)):
                return ptr(1)
            i += 4
            continue
        return ptr(1)

    return cpy.PyUnicode_FromStringAndSize(src, sz)


##
# Registration


def register(reg: StubRegistry) -> None:
    reg.register('ll_str_strip0', _ll_str_strip0, spec={'do_left': True, 'do_right': True})
    reg.register('ll_str_lstrip0', _ll_str_strip0, spec={'do_left': True, 'do_right': False})
    reg.register('ll_str_rstrip0', _ll_str_strip0, spec={'do_left': False, 'do_right': True})
    reg.register('ll_str_lower', _ll_str_case, spec={'to_upper': False})
    reg.register('ll_str_upper', _ll_str_case, spec={'to_upper': True})
    reg.register('ll_str_startswith1', _ll_str_affix1, spec={'is_end': False})
    reg.register('ll_str_endswith1', _ll_str_affix1, spec={'is_end': True})
    reg.register('ll_str_join', ll_str_join)
    reg.register('ll_str_join_ts', ll_str_join_ts)
    reg.register('ll_bytes_join', ll_bytes_join)
    reg.register('ll_bytes_join_ts', ll_bytes_join_ts)
    reg.register('ll_str_isdigit', _ll_str_ctype, spec={'mode': 0})
    reg.register('ll_str_isalpha', _ll_str_ctype, spec={'mode': 1})
    reg.register('ll_str_isalnum', _ll_str_ctype, spec={'mode': 2})
    reg.register('ll_str_isspace', _ll_str_ctype, spec={'mode': 3})
    reg.register('ll_str_find1', ll_str_find1)
    reg.register('ll_str_find2', ll_str_find2)
    reg.register('ll_str_split1', ll_str_split1)
    reg.register('ll_int_to_bytes1', ll_int_to_bytes1)
    reg.register('ll_bytes_decode_utf8_2', ll_bytes_decode_utf8_2)
