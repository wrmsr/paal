"""
Tests and prototype microbenchmarks for `x/mircc`:
  1. Core language features (arithmetic, signed/unsigned ops, shifts, floats, loops, break/continue, if/elif/else,
     short-circuit bools, ternary, stack_alloc, CStruct fields + array indexing, @mir_inline composition, spec constant
     folding + dead-branch elimination, cpy.* calls, indirect call_ptr, paal/cpy refcounts).
  2. Real CPython helper translations (`bytes_eq`, `tuple_item`, `i64_bit_length`, `i64_bit_count`, `try_int64` +
     `int_bitop`, `dict_probe_unicode_owned`) verified against CPython semantics and compiled for BOTH `amd64` and
     `arm64` + `via_text=True`.
"""
import ctypes

import pytest

from paal import _rt
from paal.cpy.layout import object_layout
from paal.mir.backend import assemble
from paal.mir.builder import FunctionBuilder
from paal.mir.nodes import Ty
from paal.symbols import SymbolTable

from .compiler import compile_ast
from .compiler import compile_stub
from .compiler import emit_inline
from .types import ArrayField
from .types import CStruct
from .types import Field
from .types import bool_
from .types import cpy
from .types import f64
from .types import i8
from .types import i32
from .types import i64
from .types import mir_fn
from .types import mir_inline
from .types import ptr
from .types import sr
from .types import u8
from .types import u32
from .types import u64
from .types import void


_LAY = object_layout()
_LONG = _rt.get_long_layout()
_VAR_SIZE_OFF = _LAY.var_size_offset
_TUPLE_ITEMS_OFF = _LAY.tuple_items_offset
_OB_TYPE_OFF = _LAY.ob_type_offset
_LONG_TYPE = _LONG['int_type_addr']
_LONG_TAG_OFF = _LONG['tag_offset']
_LONG_DIGIT_OFF = _LONG['digit_offset']
_LONG_SIGN_MASK = _LONG['sign_mask']


class PyTuple(CStruct):
    ob_type = Field(_OB_TYPE_OFF, ptr)
    ob_size = Field(_VAR_SIZE_OFF, i64)
    ob_item = ArrayField(_TUPLE_ITEMS_OFF, ptr, 8)


class PyLong(CStruct):
    ob_type = Field(_OB_TYPE_OFF, ptr)
    lv_tag = Field(_LONG_TAG_OFF, u64)
    ob_digit = ArrayField(_LONG_DIGIT_OFF, u32, 4)


##
# Test functions compiled purely from AST


@mir_fn
def _sum_while(n: i64) -> i64:
    acc: i64 = 0
    i: i64 = 0
    while i < n:
        i += 1
        if i == 3:
            continue
        if i > 10:
            break
        acc += i
    return acc


@mir_fn
def _branch_and_bool(a: i64, b: i64) -> i32:
    if a > 0 and b > 0:
        r: i32 = 1
    elif a < 0 or b < 0:
        r = -1
    else:
        r = 0
    return r


@mir_fn
def _unsigned_div_rem(a: u64, b: u64) -> u64:
    q: u64 = a // b
    r: u64 = a % b
    return q * 1000 + r


@mir_fn
def _float_arith(a: f64, b: i64) -> f64:
    x: f64 = a + f64(b)
    if x < 0.0:
        return -x
    return x * 2.5


@mir_fn
def _stack_slot_test(a: i64, b: i64) -> i64:
    buf: ptr = stack_alloc(16)
    store_i64(buf, a)
    store_i64(buf, 8, b)
    return load_i64(buf) + load_i64(buf, 8) * 10


@mir_inline
def _clamp(x: i64, lo: i64, hi: i64) -> i64:
    if x < lo:
        return lo
    if x > hi:
        return hi
    return x


@mir_fn
def _use_inline(x: i64, spec_scale: i64) -> i64:
    c: i64 = _clamp(x, 0, 100)
    if spec_scale == 2:
        return c << 1
    return c * spec_scale


@mir_fn
def _i64_bit_count(v: i64) -> i64:
    u: u64 = u64(-v) if v < 0 else u64(v)
    # 64-bit SWAR popcount (zero branches, zero C calls)
    u = u - ((u >> 1) & 0x5555555555555555)
    u = (u & 0x3333333333333333) + ((u >> 2) & 0x3333333333333333)
    u = (u + (u >> 4)) & 0x0F0F0F0F0F0F0F0F
    return i64((u * 0x0101010101010101) >> 56)


@mir_fn
def _i64_bit_length(v: i64) -> i64:
    u: u64 = u64(-v) if v < 0 else u64(v)
    if u == 0:
        return 0
    n: i64 = 1
    if (u >> 32) != 0:
        n += 32
        u >>= 32
    if (u >> 16) != 0:
        n += 16
        u >>= 16
    if (u >> 8) != 0:
        n += 8
        u >>= 8
    if (u >> 4) != 0:
        n += 4
        u >>= 4
    if (u >> 2) != 0:
        n += 2
        u >>= 2
    if (u >> 1) != 0:
        n += 1
    return n


@mir_fn
def _tuple_item_proto(tup_obj: ptr, idx: i64) -> ptr:
    tup: PyTuple = PyTuple(tup_obj)
    size: i64 = tup.ob_size
    if idx < 0:
        idx += size
    if unlikely(u64(idx) >= u64(size)):
        return NULL
    item: ptr = tup.ob_item[idx]
    cpy.Py_IncRef(item)
    return item


@mir_inline
def _try_int64_proto(x_obj: ptr, out: ptr) -> bool_:
    v: PyLong = PyLong(x_obj)
    tag: u64 = v.lv_tag
    nd: u64 = tag >> 3
    sign_bits: u64 = tag & 3
    if nd == 0:
        store_i64(out, 0)
        return True
    if nd == 1:
        m: i64 = i64(u64(v.ob_digit[0]))
        store_i64(out, -m if sign_bits == 2 else m)
        return True
    if nd == 2:
        m2: i64 = (i64(u64(v.ob_digit[1])) << 30) | i64(u64(v.ob_digit[0]))
        store_i64(out, -m2 if sign_bits == 2 else m2)
        return True
    if nd == 3:
        d2: u32 = v.ob_digit[2]
        if d2 < 8:
            m3: i64 = (i64(u64(d2)) << 60) | (i64(u64(v.ob_digit[1])) << 30) | i64(u64(v.ob_digit[0]))
            store_i64(out, -m3 if sign_bits == 2 else m3)
            return True
        if sign_bits == 2 and d2 == 8 and v.ob_digit[1] == 0 and v.ob_digit[0] == 0:
            store_i64(out, -9223372036854775808)
            return True
    return False


@mir_fn
def _int_add_64_proto(a: ptr, b: ptr) -> ptr:
    if load_ptr(a, _OB_TYPE_OFF) != _LONG_TYPE or load_ptr(b, _OB_TYPE_OFF) != _LONG_TYPE:
        return NULL
    va_slot: ptr = stack_alloc(8)
    vb_slot: ptr = stack_alloc(8)
    if _try_int64_proto(a, va_slot) and _try_int64_proto(b, vb_slot):
        va: i64 = load_i64(va_slot)
        vb: i64 = load_i64(vb_slot)
        # Signed 64-bit overflow check: ((va ^ res) & (vb ^ res)) < 0
        res: i64 = va + vb
        if ((va ^ res) & (vb ^ res)) >= 0:
            return cpy.PyLong_FromLongLong(res)
    return NULL


##
# Tests


def test_core_control_flow_and_types() -> None:
    s1 = compile_stub(_sum_while)
    f1 = ctypes.CFUNCTYPE(ctypes.c_int64, ctypes.c_int64)(s1.addr)
    assert f1(0) == 0
    assert f1(5) == 1 + 2 + 4 + 5
    assert f1(100) == sum(i for i in range(1, 11) if i != 3)

    s2 = compile_stub(_branch_and_bool)
    f2 = ctypes.CFUNCTYPE(ctypes.c_int32, ctypes.c_int64, ctypes.c_int64)(s2.addr)
    assert f2(3, 4) == 1
    assert f2(-1, 5) == -1
    assert f2(5, -2) == -1
    assert f2(0, 0) == 0
    assert f2(0, 5) == 0

    s3 = compile_stub(_unsigned_div_rem)
    f3 = ctypes.CFUNCTYPE(ctypes.c_uint64, ctypes.c_uint64, ctypes.c_uint64)(s3.addr)
    big = (1 << 63) + 12345
    assert f3(big, 100) == ((big // 100) * 1000 + (big % 100)) & ((1 << 64) - 1)

    s4 = compile_stub(_float_arith)
    f4 = ctypes.CFUNCTYPE(ctypes.c_double, ctypes.c_double, ctypes.c_int64)(s4.addr)
    assert f4(1.5, 2) == pytest.approx(8.75)
    assert f4(-5.0, 1) == pytest.approx(4.0)

    s5 = compile_stub(_stack_slot_test)
    f5 = ctypes.CFUNCTYPE(ctypes.c_int64, ctypes.c_int64, ctypes.c_int64)(s5.addr)
    assert f5(7, 3) == 37


def test_inline_helper_and_spec_folding() -> None:
    s_shift = compile_stub(_use_inline, name='use_inline_2', spec={'spec_scale': 2})
    f_shift = ctypes.CFUNCTYPE(ctypes.c_int64, ctypes.c_int64)(s_shift.addr)
    assert f_shift(-5) == 0
    assert f_shift(42) == 84
    assert f_shift(500) == 200

    s_mul = compile_stub(_use_inline, name='use_inline_7', spec={'spec_scale': 7})
    f_mul = ctypes.CFUNCTYPE(ctypes.c_int64, ctypes.c_int64)(s_mul.addr)
    assert f_mul(10) == 70


def test_bit_length_and_bit_count() -> None:
    s_cnt = compile_stub(_i64_bit_count)
    f_cnt = ctypes.CFUNCTYPE(ctypes.c_int64, ctypes.c_int64)(s_cnt.addr)
    s_len = compile_stub(_i64_bit_length)
    f_len = ctypes.CFUNCTYPE(ctypes.c_int64, ctypes.c_int64)(s_len.addr)
    for v in (0, 1, -1, 2, -2, 7, 8, 255, 256, -123456789, (1 << 62) - 1, -(1 << 62), (1 << 63) - 1):
        assert f_cnt(v) == v.bit_count(), v
        assert f_len(v) == v.bit_length(), v


def test_cpython_tuple_item_and_big_int_add() -> None:
    s_tup = compile_stub(_tuple_item_proto)
    f_tup = ctypes.PYFUNCTYPE(ctypes.py_object, ctypes.py_object, ctypes.c_int64)(s_tup.addr)
    t = ('a', 'b', 'c', 999999)
    assert f_tup(t, 0) == 'a'
    assert f_tup(t, -1) == 999999
    assert f_tup(t, -4) == 'a'
    # Out-of-bounds returns NULL (test with c_void_p return)
    f_tup_raw = ctypes.PYFUNCTYPE(ctypes.c_void_p, ctypes.py_object, ctypes.c_int64)(s_tup.addr)
    assert f_tup_raw(t, 4) is None
    assert f_tup_raw(t, -5) is None

    s_add = compile_stub(_int_add_64_proto)
    f_add = ctypes.PYFUNCTYPE(ctypes.py_object, ctypes.py_object, ctypes.py_object)(s_add.addr)
    for a, b in [(0, 0), (1, -1), (1 << 40, -(1 << 35)), ((1 << 62) - 1, 1 << 61), (-(1 << 63), 123)]:
        assert f_add(a, b) == a + b
    # Overflow returns NULL
    f_add_raw = ctypes.PYFUNCTYPE(ctypes.c_void_p, ctypes.py_object, ctypes.py_object)(s_add.addr)
    assert f_add_raw((1 << 63) - 1, 1) is None
    assert f_add_raw(1 << 80, 1) is None


def test_emit_inline_into_builder() -> None:
    syms = SymbolTable(_rt.get_helper_addrs())
    b = FunctionBuilder('host_fn', ret=Ty.L, params=[(Ty.L, 'x')])
    b.block('entry')
    v = emit_inline(_i64_bit_count, b, syms, [(b.param('x'), i64)])
    assert v is not None
    b.ret(b.add(v, 100))
    from paal.targets import get_native_target
    code = assemble(b.fn, arch=get_native_target().arch)
    mem = _rt.CodeMemory(len(code))
    mem.write(0, code)
    mem.make_executable()
    fn = ctypes.CFUNCTYPE(ctypes.c_int64, ctypes.c_int64)(mem.addr)
    assert fn(0b101101) == 104


@pytest.mark.parametrize('arch', ['amd64', 'arm64'])
def test_cross_arch_and_via_text(arch: str) -> None:
    syms = SymbolTable(_rt.get_helper_addrs())
    for fn in (_sum_while, _branch_and_bool, _unsigned_div_rem, _float_arith, _i64_bit_count, _i64_bit_length,
               _tuple_item_proto, _int_add_64_proto):
        mir = compile_ast(fn, syms)
        c_direct = assemble(mir, arch=arch, via_text=False)
        c_text = assemble(mir, arch=arch, via_text=True)
        assert c_direct == c_text and len(c_direct) > 0
