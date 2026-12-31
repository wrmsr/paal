"""Tests for `paal.llpy` AST -> MIR compiler, `cpy.expand` Phi predecessor rewriting, and all registered `STUBS`."""
import array
import ctypes as ct
import math
import operator
import sys
import threading
import typing as ta
import weakref

import pytest

from ... import _rt
from ...mir.backend import assemble
from ...mir.nodes import Store
from ...symbols import SymbolTable
from ...utils import check
from ..compiler import compile_ast
from ..compiler import compile_stub
from ..layouts import LL
from ..layouts import OBJ
from ..layouts import PyList
from ..layouts import PyObj
from ..layouts import PyTuple
from ..layouts import PyType
from ..lib.attrs import ll_resolve_method
from ..lib.ints import i64_bit_count
from ..lib.ints import i64_bit_length
from ..stubs import ensure_loaded
from ..types import atomic_load_ptr_acquire
from ..types import atomic_store_ptr_release
from ..types import atomic_store_u8_release
from ..types import bool_
from ..types import casb
from ..types import i32
from ..types import i64
from ..types import incref
from ..types import load_ptr
from ..types import mir_fn
from ..types import mir_inline
from ..types import mutex_trylock
from ..types import mutex_unlock
from ..types import ptr
from ..types import u8
from ..types import u64
from ..types import unlikely


_NULL: int = 0
_TUPLE_TYPE: int = id(tuple)
_LIST_TYPE: int = id(list)


@mir_inline
def _type_of(obj: ptr) -> ptr:
    return PyObj(obj).ob_type


@mir_fn
def _shadow_type_flag(tp: ptr, mask: u64) -> u64:
    TPFLAGS_LONG_SUBCLASS: u64 = mask  # noqa: N806
    return PyType(tp).tp_flags & TPFLAGS_LONG_SUBCLASS


@mir_inline
def _first_of_any(seq: ptr, other: ptr) -> ptr:
    # One function for every kind of sequence, finding out which it has: its first item, or 1 for a kind it does not
    # know. `other` is another object: what is said of `seq` is not said of it.
    tp: ptr = _type_of(seq)
    alias = PyList(seq)
    if tp == _TUPLE_TYPE:
        first: ptr = PyTuple(seq).ob_item[0]
    elif alias.ob_type == _LIST_TYPE:
        first = load_ptr(alias.ob_item, 0)
    else:
        return ptr(1)
    if _type_of(other) != _TUPLE_TYPE:
        return first
    return other


@mir_fn
def _tuple_item_with_biased_rc(tup_obj: ptr, idx: i64, tid: u64) -> ptr:
    tup: PyTuple = PyTuple(tup_obj)
    size: i64 = tup.ob_size
    if idx < 0:
        idx += size
    if unlikely(u64(idx) >= u64(size)):
        return ptr(_NULL)
    item: ptr = tup.ob_item[idx]
    incref(item, tid)
    return item


@mir_fn
def _phi_after_split_branch(cond: i64, a: ptr, b: ptr, tid: u64) -> ptr:
    if cond != 0:
        incref(a, tid)
        out: ptr = a
    else:
        incref(b, tid)
        out = b
    return out


@mir_fn
def _wrap_i64_bit_length(v: i64) -> i64:
    return i64_bit_length(v)


@mir_fn
def _wrap_i64_bit_count(v: i64) -> i64:
    return i64_bit_count(v)


@mir_fn
def _atomic_and_mutex_exercise(slot: ptr, new_v: ptr, byte_slot: ptr, obj: ptr) -> i64:
    old: ptr = atomic_load_ptr_acquire(slot)
    atomic_store_ptr_release(slot, new_v)
    ok_cas: i32 = casb(byte_slot, u8(0), u8(1))
    locked: bool_ = mutex_trylock(obj)
    if locked:
        mutex_unlock(obj)
    return i64(old) + i64(ok_cas) + (i64(10) if locked else i64(0))


@mir_fn
def _casb_discarded_result(b_nonzero: ptr, b_zero: ptr) -> None:
    casb(b_nonzero, u8(3), u8(1))
    casb(b_zero, u8(1), u8(0))


@mir_fn
def _stlrb_exercise(b_slot: ptr, b_zero: ptr) -> None:
    atomic_store_u8_release(b_slot, u8(2))
    atomic_store_u8_release(b_zero, u8(0))


def test_ll_layout_and_biased_refcount_phi_rewrite() -> None:
    assert LL['bytes_sval_offset'] > 0
    assert LL['critical_section_size'] > 0
    assert OBJ.ob_type_offset > 0

    syms = SymbolTable(_rt.get_helper_addrs())
    for arch in ('amd64', 'arm64'):
        for fn in (_tuple_item_with_biased_rc, _phi_after_split_branch):
            m = compile_ast(fn, syms, arch=arch)
            c1 = assemble(m, arch=arch, via_text=False)
            c2 = assemble(m, arch=arch, via_text=True)
            assert c1 == c2 and len(c1) > 0

    stub = compile_stub(_phi_after_split_branch, syms)
    fn_call = ct.PYFUNCTYPE(ct.py_object, ct.c_int64, ct.py_object, ct.py_object, ct.c_uint64)(
        stub.addr,
    )
    a, b = ['alpha'], ['beta']
    assert fn_call(1, a, b, 0) is a
    assert fn_call(0, a, b, 0) is b


def test_type_flag_mask_provenance() -> None:
    from ...mir.nodes import And  # noqa: PLC0415
    from ...mir.nodes import Const  # noqa: PLC0415
    from ...mir.nodes import Function  # noqa: PLC0415
    from ...mir.nodes import ScalarConst  # noqa: PLC0415
    from ..lib.dicts import dict_probe0_i64_contains_inline  # noqa: PLC0415
    from ..lib.sets import set_probe0_i64_inline  # noqa: PLC0415

    flag = LL['tpflags_long_subclass']
    syms = SymbolTable(_rt.get_helper_addrs())

    def mask(fn: Function) -> Const:
        [rhs] = [
            inst.rhs for blk in fn.blocks for inst in blk.insts
            if isinstance(inst, And) and isinstance(inst.rhs, Const) and inst.rhs.value == flag
        ]
        return rhs

    for probe in (dict_probe0_i64_contains_inline, set_probe0_i64_inline):
        fn = compile_ast(probe, syms)
        assert isinstance(mask(fn), ScalarConst)
        for arch in ('amd64', 'arm64'):
            assert assemble(fn, arch=arch, via_text=False) == assemble(fn, arch=arch, via_text=True)

    # Same global spelling, instruction and value, but an untagged int comes from a local.
    assert type(mask(compile_ast(_shadow_type_flag, syms, spec={'mask': int(flag)}))) is Const


def test_all_registered_stubs_assemble_cross_arch_via_text() -> None:
    reg = ensure_loaded()
    syms = SymbolTable(_rt.get_helper_addrs())
    names = reg.names()
    assert len(names) >= 90
    for arch in ('amd64', 'arm64'):
        for name in names:
            fn, spec = reg.get_def(name)
            m = compile_ast(fn, syms, name=name, spec=spec, arch=arch, stub_resolver=lambda _fn: 0x1000)
            c1 = assemble(m, arch=arch, via_text=False)
            c2 = assemble(m, arch=arch, via_text=True)
            assert c1 == c2 and len(c1) > 0, (name, arch)


def test_int_stubs_boundary_cases() -> None:
    reg = ensure_loaded()
    syms = SymbolTable(_rt.get_helper_addrs())

    bl_stub = compile_stub(_wrap_i64_bit_length, syms)
    bc_stub = compile_stub(_wrap_i64_bit_count, syms)
    bl_fn = ct.CFUNCTYPE(ct.c_int64, ct.c_int64)(bl_stub.addr)
    bc_fn = ct.CFUNCTYPE(ct.c_int64, ct.c_int64)(bc_stub.addr)

    for v in (0, 1, -1, 2, -2, 255, -256, (1 << 30) - 1, -(1 << 30), (1 << 62), (1 << 63) - 1, -(1 << 63)):
        assert bl_fn(v) == v.bit_length(), v
        assert bc_fn(v) == v.bit_count(), v

    arith = {
        op: ct.PYFUNCTYPE(ct.c_void_p, ct.py_object, ct.py_object)(
            check.not_none(reg.resolve_addr(f'll_int_arith_{op}', syms)),
        )
        for op in ('add', 'sub', 'mul', 'floordiv', 'mod')
    }
    bitop = {
        op: ct.PYFUNCTYPE(ct.c_void_p, ct.py_object, ct.py_object)(
            check.not_none(reg.resolve_addr(f'll_int_bitop_{op}', syms)),
        )
        for op in ('and', 'or', 'xor', 'lshift', 'rshift')
    }
    cmp_fn = {
        op: ct.PYFUNCTYPE(ct.c_int32, ct.py_object, ct.py_object)(
            check.not_none(reg.resolve_addr(f'll_int_cmp_{op}', syms)),
        )
        for op in ('lt', 'le', 'eq', 'ne', 'gt', 'ge')
    }

    def _take(addr: int) -> object:
        assert addr != 0
        obj = ct.cast(addr, ct.py_object).value
        ct.pythonapi.Py_DecRef(ct.py_object(obj))
        return obj

    edge_ints = [
        0, 1, -1, 7, -7, (1 << 30) - 1, 1 << 30, -(1 << 30), (1 << 31) - 1, 1 << 31, -(1 << 31),
        (1 << 62), -(1 << 62), (1 << 63) - 1, -(1 << 63), (1 << 63), (1 << 64) - 1, 1 << 100, -(1 << 100),
    ]
    for a in edge_ints:
        for b in edge_ints:
            assert _take(arith['add'](a, b)) == a + b
            assert _take(arith['sub'](a, b)) == a - b
            assert _take(arith['mul'](a, b)) == a * b
            if b != 0:
                assert _take(arith['floordiv'](a, b)) == a // b
                assert _take(arith['mod'](a, b)) == a % b
            else:
                assert arith['floordiv'](a, b) is None
                assert arith['mod'](a, b) is None
            assert _take(bitop['and'](a, b)) == (a & b)
            assert _take(bitop['or'](a, b)) == (a | b)
            assert _take(bitop['xor'](a, b)) == (a ^ b)
            assert cmp_fn['lt'](a, b) == int(a < b)
            assert cmp_fn['le'](a, b) == int(a <= b)
            assert cmp_fn['eq'](a, b) == int(a == b)
            assert cmp_fn['ne'](a, b) == int(a != b)
            assert cmp_fn['gt'](a, b) == int(a > b)
            assert cmp_fn['ge'](a, b) == int(a >= b)
        for sh in (0, 1, 31, 62, 63, 64, 100):
            assert _take(bitop['lshift'](a, sh)) == (a << sh)
            assert _take(bitop['rshift'](a, sh)) == (a >> sh)
        assert bitop['lshift'](a, -1) is None
        assert bitop['rshift'](a, -1) is None


def test_seq_and_container_stubs_edge_cases() -> None:
    reg = ensure_loaded()
    syms = SymbolTable(_rt.get_helper_addrs())

    def _addr(name: str) -> int:
        return check.not_none(reg.resolve_addr(name, syms))

    str_item = ct.PYFUNCTYPE(ct.c_void_p, ct.py_object, ct.c_int64)(_addr('ll_str_item'))
    for s in ('abc', 'éü', 'αβγ', '🚀✨'):
        for i in range(-len(s), len(s)):
            p = str_item(s, i)
            assert p != 0
            got = ct.cast(p, ct.py_object).value
            ct.pythonapi.Py_DecRef(ct.py_object(got))
            assert got == s[i]
        assert str_item(s, len(s)) is None
        assert str_item(s, -len(s) - 1) is None

    fast_len = ct.PYFUNCTYPE(ct.c_int64, ct.py_object)(_addr('ll_fast_len'))
    mv = memoryview(b'hello')
    assert fast_len(mv) == 5
    mv.release()
    assert fast_len(mv) == -1
    assert fast_len(42) == -1

    fpow = ct.CFUNCTYPE(ct.c_double, ct.c_double, ct.c_double)(_addr('ll_float_pow'))
    assert fpow(2.0, 10.0) == 1024.0
    assert math.isnan(fpow(2.0, 1024.0))
    assert math.isnan(fpow(-2.0, 3.0))
    assert math.isnan(fpow(1.0, 5.0))
    assert math.isnan(fpow(2.0, 0.0))

    arr_d = array.array('d', [1.5, -2.25, 3.0])
    get_d = ct.PYFUNCTYPE(ct.c_int32, ct.py_object, ct.c_int64, ct.POINTER(ct.c_double))(
        _addr('ll_array_get_double'),
    )
    set_d = ct.PYFUNCTYPE(ct.c_int32, ct.py_object, ct.c_int64, ct.c_double)(
        _addr('ll_array_set_double'),
    )
    out_d = ct.c_double()
    assert get_d(arr_d, -1, ct.byref(out_d)) == 1 and out_d.value == 3.0
    assert set_d(arr_d, 1, 9.5) == 1 and arr_d[1] == 9.5
    assert get_d(arr_d, 9, ct.byref(out_d)) == 0

    class Box:
        pass

    box = Box()
    wr = weakref.ref(box)
    wr_call = ct.PYFUNCTYPE(ct.py_object, ct.py_object)(_addr('ll_weakref_call'))
    assert wr_call(wr) is box
    del box
    assert wr_call(wr) is None

    set_add = ct.PYFUNCTYPE(ct.c_int32, ct.py_object, ct.py_object)(_addr('ll_set_add'))
    s_obj: set[int] = set()
    assert set_add(s_obj, 7) == 0 and s_obj == {7}
    with pytest.raises(TypeError, match="'int' object is not a set"):
        set_add(123, 7)


def test_mapping_and_set_stubs_edge_cases() -> None:
    reg = ensure_loaded()
    syms = SymbolTable(_rt.get_helper_addrs())

    def _addr(name: str) -> int:
        return check.not_none(reg.resolve_addr(name, syms))

    contains_dict = ct.PYFUNCTYPE(ct.c_int32, ct.py_object, ct.py_object, ct.c_uint64)(
        _addr('ll_contains_dict_exact'),
    )
    contains_dict_str = ct.PYFUNCTYPE(ct.c_int32, ct.py_object, ct.py_object, ct.c_uint64)(
        _addr('ll_contains_dict_exact_str'),
    )
    contains_dict_int = ct.PYFUNCTYPE(ct.c_int32, ct.py_object, ct.py_object, ct.c_uint64)(
        _addr('ll_contains_dict_exact_int'),
    )
    d_str = {'alpha': 1, 'beta': 2}
    d_mix: dict[object, object] = {0: 'z', 1: 'one', -1: 'neg', 10**25: 'big', ('k', 2): 'tup', b'hi': 'b'}
    assert contains_dict_str(d_str, 'alpha', 0) == 1
    assert contains_dict_str(d_str, 'gamma', 0) == 0
    assert contains_dict(d_mix, True, 0) == 1
    assert contains_dict(d_mix, False, 0) == 1
    assert contains_dict_int(d_mix, -1, 0) == 1
    assert contains_dict_int(d_mix, 10**25, 0) == 1
    assert contains_dict_int(d_mix, 999, 0) == 0
    assert contains_dict(d_mix, ('k', 2), 0) == 1
    assert contains_dict(d_mix, ('k', 3), 0) == 0
    assert contains_dict(d_mix, b'hi', 0) == 1

    tuple_eq = ct.PYFUNCTYPE(ct.c_int32, ct.py_object, ct.py_object)(_addr('ll_tuple_eq'))
    assert tuple_eq((1, 'a', (True, 0)), (True, 'a', (1, False))) == 1
    assert tuple_eq((1, 'a'), (1, 'b')) == 0
    assert tuple_eq((1, 2), (1, 2, 3)) == 0

    contains_str = ct.PYFUNCTYPE(ct.c_int32, ct.py_object, ct.py_object)(_addr('ll_contains_str'))
    assert contains_str('hello world', 'w') == 1
    assert contains_str('hello world', 'z') == 0
    assert contains_str('hello world', 'wor') == 1
    assert contains_str('αβγ', 'β') == 1


def test_runtime_stubs_edge_cases() -> None:
    reg = ensure_loaded()
    syms = SymbolTable(_rt.get_helper_addrs())

    def _addr(name: str) -> int:
        return check.not_none(reg.resolve_addr(name, syms))

    # ll_list_append_steal owned fast path + resize
    lst_append = ct.PYFUNCTYPE(ct.c_int32, ct.py_object, ct.c_uint64, ct.c_uint64)(
        _addr('ll_list_append_steal'),
    )
    xs: list[int] = []
    for i in range(40):
        # Pass borrowed stackref bits (`id(i) | stackref_tag_refcnt`) so stub takes its own ref.
        assert lst_append(xs, id(i) | OBJ.stackref_tag_refcnt, 0) == 0
    assert xs == list(range(40))

    # ll_list_extend & ll_dict_update error messages (non-variadic)
    list_ext = ct.PYFUNCTYPE(ct.c_int32, ct.c_void_p, ct.py_object, ct.py_object)(
        _addr('ll_list_extend'),
    )
    out_l = [1]
    assert list_ext(0, out_l, (2, 3)) == 0 and out_l == [1, 2, 3]
    with pytest.raises(TypeError, match='Value after \\* must be an iterable, not int'):
        list_ext(0, out_l, 42)

    dict_upd = ct.PYFUNCTYPE(ct.c_int32, ct.c_void_p, ct.py_object, ct.py_object)(
        _addr('ll_dict_update'),
    )
    out_d = {'a': 1}
    assert dict_upd(0, out_d, {'b': 2}) == 0 and out_d == {'a': 1, 'b': 2}
    with pytest.raises(TypeError, match="'int' object is not a mapping"):
        dict_upd(0, out_d, 42)

    get_aiter = ct.PYFUNCTYPE(ct.py_object, ct.py_object)(_addr('ll_get_aiter'))
    with pytest.raises(TypeError, match="'async for' requires an object with __aiter__ method, got int"):
        get_aiter(42)

    # Profiling probes
    prof_seen = ct.PYFUNCTYPE(None, ct.c_void_p, ct.c_uint64, ct.c_int64)(_addr('ll_profile_seen'))
    word = ct.c_uint64(0)
    prof_seen(ct.addressof(word), id(int), 1)
    assert word.value == id(int)
    prof_seen(ct.addressof(word), id(float), 1)
    assert word.value == 3  # SEEN_NUMBER
    prof_seen(ct.addressof(word), id(str), 1)
    assert word.value == 1  # megamorphic

    # Wave 5C-2: paal_sr_*, ll_isinstance_site4, ll_resolve_method
    sr_new = ct.PYFUNCTYPE(ct.c_uint64, ct.py_object)(_addr('ll_sr_new'))
    sr_dup = ct.PYFUNCTYPE(ct.c_uint64, ct.c_uint64)(_addr('ll_sr_dup'))
    sr_close = ct.PYFUNCTYPE(None, ct.c_uint64)(_addr('ll_sr_close'))
    sr_steal = ct.PYFUNCTYPE(ct.c_void_p, ct.c_uint64)(_addr('ll_sr_as_object_steal'))
    box_l = [1, 2, 3]
    r0 = sr_new(box_l)
    r1 = sr_dup(r0)
    p_steal = sr_steal(r1)
    assert p_steal == id(box_l)
    ct.pythonapi.Py_DecRef(ct.py_object(box_l))
    sr_close(r0)
    # Immortal / deferred stackref tagged path
    r_none = sr_new(None)
    assert (r_none & OBJ.stackref_tag_refcnt) != 0
    sr_close(r_none)

    # 3.15 ll_dict_merge (via _PyDict_MergeUniq + 4-arg _PyEval_FormatKwargsError)
    tstate_get = ct.pythonapi._PyThreadState_GetCurrent
    tstate_get.restype = ct.c_void_p
    ts = tstate_get()
    dict_merge = ct.PYFUNCTYPE(
        ct.c_int32, ct.c_void_p, ct.py_object, ct.py_object, ct.py_object,
    )(_addr('ll_dict_merge'))
    merged = {'a': 1}
    assert dict_merge(ts, abs, merged, {'b': 2}) == 0 and merged == {'a': 1, 'b': 2}
    with pytest.raises(TypeError, match="got multiple values for keyword argument 'a'"):
        dict_merge(ts, abs, merged, {'a': 9})

    # 3.15 ll_get_iter (2-slot virtual iterator vs self-iter)
    get_iter = ct.PYFUNCTYPE(ct.c_uint64, ct.c_uint64, ct.c_void_p, ct.c_int32)(
        _addr('ll_get_iter'),
    )
    idx_out = ct.c_uint64(0)
    seq_l = [10, 20]
    res_sr = get_iter(sr_new(seq_l), ct.addressof(idx_out), 0)
    assert (res_sr & OBJ.stackref_obj_mask) == id(seq_l)
    assert idx_out.value == 3  # PyStackRef_TagInt(0)
    sr_close(res_sr)

    # 3.15 frozendict fast len
    fast_len = ct.PYFUNCTYPE(ct.c_int64, ct.py_object)(_addr('ll_fast_len'))
    assert fast_len(frozendict(a=1, b=2, c=3)) == 3

    site4 = ct.PYFUNCTYPE(ct.c_int32, ct.py_object, ct.py_object, ct.c_void_p)(
        _addr('ll_isinstance_site4'),
    )
    words4 = (ct.c_uint64 * 4)(0, 0, 0, 0)
    assert site4(42, (int, str), ct.addressof(words4)) == 1
    assert site4(3.14, (int, str), ct.addressof(words4)) == 0
    assert words4[2] != 0 and words4[0] != 0

    resolve_m = ct.PYFUNCTYPE(ct.c_void_p, ct.py_object, ct.py_object, ct.c_uint64)(
        _addr('ll_resolve_method'),
    )

    class _Greeter:
        def __init__(self, x: int) -> None:
            self.x = x

        def hi(self) -> int:
            return self.x

    g = _Greeter(7)
    _rt.type_version(_Greeter)
    # First call populates seqlock cache; second call hits cache
    for _ in range(2):
        fn_p = resolve_m(g, 'hi', 0)
        assert fn_p == id(_Greeter.hi)
        ct.pythonapi.Py_DecRef(ct.py_object(_Greeter.hi))
    # Shadowed attribute returns NULL
    setattr(g, 'hi', 123)
    assert resolve_m(g, 'hi', 0) is None
    # Non-str or missing returns NULL
    assert resolve_m(g, 999, 0) is None
    assert resolve_m(g, 'nope', 0) is None


def test_inline_atomics_and_mutex_ops() -> None:
    syms = SymbolTable(_rt.get_helper_addrs())
    for arch in ('amd64', 'arm64'):
        for ex_fn in (_atomic_and_mutex_exercise, _casb_discarded_result, _stlrb_exercise):
            m = compile_ast(ex_fn, syms, arch=arch)
            c1 = assemble(m, arch=arch, via_text=False)
            c2 = assemble(m, arch=arch, via_text=True)
            assert c1 == c2 and len(c1) > 0, (arch, ex_fn)

    stlrb_stub = compile_stub(_stlrb_exercise, syms)
    stlrb_fn = ct.PYFUNCTYPE(None, ct.c_void_p, ct.c_void_p)(stlrb_stub.addr)
    sb1 = ct.c_uint8(9)
    sb0 = ct.c_uint8(7)
    stlrb_fn(ct.addressof(sb1), ct.addressof(sb0))
    assert sb1.value == 2 and sb0.value == 0

    discard_stub = compile_stub(_casb_discarded_result, syms)
    discard_fn = ct.PYFUNCTYPE(None, ct.c_void_p, ct.c_void_p)(discard_stub.addr)
    bnz = ct.c_uint8(3)
    bz = ct.c_uint8(1)
    discard_fn(ct.addressof(bnz), ct.addressof(bz))
    assert bnz.value == 1 and bz.value == 0

    stub = compile_stub(_atomic_and_mutex_exercise, syms)
    fn = ct.PYFUNCTYPE(ct.c_int64, ct.c_void_p, ct.c_void_p, ct.c_void_p, ct.py_object)(
        stub.addr,
    )
    slot = ct.c_uint64(100)
    byte_slot = ct.c_uint8(0)
    target = [1, 2, 3]
    # First call: casb 0->1 succeeds (+1), mutex trylock+unlock succeeds (+10), returns 100 + 1 + 10 = 111.
    assert fn(ct.addressof(slot), 200, ct.addressof(byte_slot), target) == 111
    assert slot.value == 200 and byte_slot.value == 1
    # Second call: casb 0->1 fails (+0), mutex trylock+unlock succeeds (+10), returns 200 + 0 + 10 = 210.
    assert fn(ct.addressof(slot), 300, ct.addressof(byte_slot), target) == 210
    assert slot.value == 300 and byte_slot.value == 1

    # Known-hash (_kh) dict/set stubs + small-int fast boxing
    reg = ensure_loaded()
    get_str_kh = ct.PYFUNCTYPE(
        ct.c_void_p, ct.py_object, ct.py_object, ct.c_int64, ct.c_uint64,
    )(check.not_none(reg.resolve_addr('ll_dict_get_exact_str_kh', syms)))
    get_int_kh = ct.PYFUNCTYPE(
        ct.c_void_p, ct.py_object, ct.py_object, ct.c_int64, ct.c_uint64,
    )(check.not_none(reg.resolve_addr('ll_dict_get_exact_int_kh', syms)))
    d_kh: dict[object, object] = {'neg_or_pos': 42, -1: 'm1', 10**25: 'huge'}
    for k, exp, fn_kh in (('neg_or_pos', 42, get_str_kh), (-1, 'm1', get_int_kh), (10**25, 'huge', get_int_kh)):
        p = fn_kh(d_kh, k, hash(k), 0)
        assert p
        got = ct.cast(p, ct.py_object).value
        ct.pythonapi.Py_DecRef(ct.py_object(got))
        assert got == exp


def test_wave5d1_s59_and_nullable_sr_stubs() -> None:
    reg = ensure_loaded()
    syms = SymbolTable(_rt.get_helper_addrs())

    def _addr(name: str) -> int:
        return check.not_none(reg.resolve_addr(name, syms))

    int64_min = -(1 << 63)
    unbox_w = ct.PYFUNCTYPE(ct.c_int64, ct.py_object)(_addr('ll_unbox_int_wide'))
    for v in (1 << 30, -(1 << 30), (1 << 48) + 7, -((1 << 48) + 7), (1 << 59) - 1, -(1 << 59)):
        assert unbox_w(v) == v, v
    for bad in (1 << 59, -(1 << 59) - 1, 1 << 60, -(1 << 60), 1 << 70, -(1 << 70)):
        assert unbox_w(bad) == int64_min, bad

    unbox_nw = ct.PYFUNCTYPE(ct.c_double, ct.py_object)(_addr('ll_unbox_number_wide'))
    for v in (1 << 30, -(1 << 30), 1 << 40, -(1 << 40), 1 << 53, -(1 << 53)):
        assert unbox_nw(v) == float(v), v
    for bad in ((1 << 53) + 1, -((1 << 53) + 1), (1 << 59) - 1, -(1 << 59), 1 << 60, -(1 << 60), 1 << 70, -(1 << 70)):
        assert math.isnan(unbox_nw(bad)), bad

    mul_s59 = ct.CFUNCTYPE(ct.c_int64, ct.c_int64, ct.c_int64)(_addr('ll_mul_s59_checked'))
    assert mul_s59(0, (1 << 58)) == 0
    assert mul_s59(1 << 29, 1 << 29) == 1 << 58
    assert mul_s59(-(1 << 29), 1 << 29) == -(1 << 58)
    assert mul_s59((1 << 59) - 1, 1) == (1 << 59) - 1
    assert mul_s59(-(1 << 59), 1) == -(1 << 59)
    assert mul_s59(-(1 << 59), -1) == int64_min
    assert mul_s59(1 << 30, 1 << 30) == int64_min
    assert mul_s59(1 << 40, 1 << 30) == int64_min

    # 2-digit identity check in ll_local_int
    local_int = ct.PYFUNCTYPE(
        None, ct.c_void_p, ct.c_int64, ct.c_void_p, ct.c_uint64,
    )(_addr('ll_local_int'))
    tstate_get = ct.pythonapi.PyThreadState_Get
    tstate_get.restype = ct.c_void_p
    ts = tstate_get()
    big_val = (1 << 40) + 123
    ct.pythonapi.Py_IncRef(ct.py_object(big_val))
    slot = ct.c_uint64(id(big_val))
    local_int(ct.addressof(slot), big_val, ts, 0)
    assert slot.value == id(big_val)
    other_val = -((1 << 50) + 7)
    local_int(ct.addressof(slot), other_val, ts, 0)
    got_obj = ct.cast(slot.value & OBJ.stackref_obj_mask, ct.py_object).value
    assert got_obj == other_val
    if (slot.value & OBJ.stackref_tag_refcnt) == 0:
        ct.pythonapi.Py_DecRef(ct.py_object(got_obj))

    # ll_sr_new_nullable
    sr_null = ct.PYFUNCTYPE(ct.c_uint64, ct.c_void_p)(_addr('ll_sr_new_nullable'))
    sr_close = ct.PYFUNCTYPE(None, ct.c_uint64)(_addr('ll_sr_close'))
    assert sr_null(0) == OBJ.stackref_null
    r_imm = sr_null(id(42))
    assert (r_imm & OBJ.stackref_obj_mask) == id(42)
    box = [1, 2, 3]
    r_box = sr_null(id(box))
    assert (r_box & OBJ.stackref_obj_mask) == id(box)
    sr_close(r_box)


def test_migrated_helpers_removed_from_rt() -> None:
    helpers = _rt.get_helper_addrs()
    for gone in (
            'PyList_New', 'PyDict_New', 'PyObject_SetItem',
            'paal_store_attr_values_keep', 'paal_isinstance_site',
            'paal_sr_xnew', 'll_sr_xclose', 'paal_contains_frozenset_pure',
            'paal_weakref_new', 'paal_alloc_instance', 'paal_deque_len', 'paal_set_update',
            # Wave 3 migrated to paal/llpy (ints, seqs, containers):
            'll_int_arith', 'll_int_bitop', 'll_int_unary', 'll_int_cmp',
            'll_int_bit_length', 'll_int_bit_count', 'paal_i64_bit_length', 'paal_i64_bit_count',
            'll_is_plain_int_index', 'paal_tuple_item', 'paal_list_item', 'll_str_item',
            'paal_bytes_item', 'll_str_slice', 'll_list_slice_locked', 'll_bytes_eq',
            'll_bytes_concat', 'paal_list_repeat', 'll_list_extend_seq', 'll_list_viter_next',
            'paal_list_append_steal', 'll_fast_len', 'll_array_get_double', 'll_array_set_double',
            'll_array_get_int', 'll_array_set_int', 'll_store_subscr_list_int',
            'paal_store_subscr_list_int_keep', 'll_unpack_list_locked', 'll_build_list',
            'll_build_tuple', 'll_build_set', 'll_build_map', 'll_build_slice_obj',
            'll_build_string', 'paal_make_tuple_steal', 'paal_make_tuple1_steal',
            'paal_make_tuple2_steal', 'paal_make_tuple3_steal', 'paal_make_list_steal',
            'll_make_seq_iter_steal', 'll_make_enum_iter_steal', 'll_make_range_iter',
            'll_make_rev_iter_steal', 'paal_local_int', 'paal_local_float', 'll_close_slots',
            'paal_close_sr_check_nofin', 'll_float_pow', 'll_binary_slice', 'll_store_slice',
            'll_format_simple', 'll_weakref_call', 'll_unary_not', 'll_small_int',
            'll_setitem', 'll_set_add', 'll_init_non_none_error',
            # Wave 4 migrated to paal/llpy/mappings.py (dicts, sets, membership, tuple eq, managed dicts, store_attr):
            'paal_dict_get_exact', 'paal_dict_get_status', 'paal_dict_get_default_exact',
            'paal_dict_pop_pure', 'paal_contains_dict_exact', 'll_contains_str', 'paal_contains_pure',
            'paal_set_add_pure', 'paal_set_discard_pure', 'paal_set_binop_pure', 'paal_set_isdisjoint_pure',
            'paal_store_subscr_dict_pure_keep', 'll_tuple_eq', 'll_tuple2_eq',
            'paal_load_managed_dict', 'paal_managed_dict_lacks',
            'll_store_attr_values', 'll_store_attr_values_fresh',
            'paal_store_attr_values_named', 'paal_store_attr_values_keep_named',
            'll_store_attr_slot_locked', 'paal_store_attr_slot_keep',
            # Wave 5A migrated to paal/llpy/runtime.py (frames, scopes, closures, spreads, async, exc, profiling):
            'll_frame_const', 'll_frame_name', 'll_common_constant', 'll_unbound_local',
            'll_unpack_sequence', 'll_convert_value', 'll_call_intrinsic_1',
            'll_make_cell', 'll_copy_free_vars', 'll_load_deref', 'll_store_deref',
            'll_make_function', 'll_set_function_attribute', 'll_store_global', 'll_load_global',
            'll_load_name', 'll_store_name', 'll_delete_name', 'll_load_locals',
            'll_load_from_dict_or_globals', 'll_load_from_dict_or_deref', 'll_load_super_attr',
            'll_import_name', 'll_import_from',
            'll_list_extend', 'll_dict_update', 'll_dict_merge',
            'paal_get_yield_from_iter', 'll_get_awaitable', 'll_get_anext', 'll_get_aiter',
            'll_end_async_for', 'll_err_occurred', 'll_push_exc_info', 'll_exc_info_value',
            'll_check_exc_match', 'll_pop_except', 'll_with_except_start', 'll_traceback_here',
            'll_raise', 'll_profile_seen', 'll_profile_seen_six', 'll_profile_callee', 'll_profile_owner',
            # Wave 5B replaced by inline MIR/QBE atomic instructions (`ldarl`, `stlrl`, `casb`):
            'paal_mutex_trylock', 'paal_atomic_load_ptr_acquire', 'paal_atomic_store_ptr_release',
            # Wave 5C-2 migrated to paal/llpy/runtime.py & paal/llpy/mappings.py:
            'll_sr_dup', 'll_sr_new', 'll_sr_close', 'll_sr_as_object_steal',
            'll_call_vectorcall', 'll_isinstance_site4', 'paal_isinstance_abc_site',
            'll_new_tuple_record', 'll_new_dataclass', 'paal_resolve_method',
            # Wave 5 (docs/97) migrated to paal/llpy/calls.py & paal/llpy/typechecks.py:
            'll_call', 'll_call_known', 'll_call_known_defaults', 'll_call_bound',
            'll_call_getter', 'll_make_gen1', 'll_getattr', 'll_getattr_site',
            'll_load_class', 'll_load_special', 'll_isinstance', 'll_isinstance_remembered',
            'll_issubclass', 'll_issubclass_remembered', 'll_for_iter', 'll_send',
            'll_check_periodic', 'll_check_pending',
    ):
        assert gone not in helpers, gone
    assert len(helpers) <= 30, (len(helpers), sorted(helpers))


def test_emit_inline_label_prefix_collision_free() -> None:
    """Two `emit_inline` calls with prefixes `k8` and `k81` must never produce duplicate block names."""

    from ...cpy.pipeline import legalize  # noqa: PLC0415
    from ...mir.backend import assemble  # noqa: PLC0415
    from ...mir.builder import FunctionBuilder  # noqa: PLC0415
    from ...mir.nodes import Ty  # noqa: PLC0415
    from ..compiler import emit_inline  # noqa: PLC0415
    from ..lib.lists import list_store_unique_inline  # noqa: PLC0415
    from ..types import MTYPES  # noqa: PLC0415

    syms = SymbolTable(_rt.get_helper_addrs())
    b = FunctionBuilder(
        'test_lbl_prefix', ret=Ty.L, params=[(Ty.L, 'lst'), (Ty.L, 'idx'), (Ty.L, 'val'), (Ty.L, 'tid')],
    )
    b.block('entry')
    # `list_store_unique_inline` emits >10 blocks under `k8` (would collide with `k81` + `1` without `_` separator).
    args = [
        (b.param('lst'), MTYPES['ptr']),
        (b.param('idx'), MTYPES['i64']),
        (b.param('val'), MTYPES['sr']),
        (b.param('tid'), MTYPES['u64']),
    ]
    r1 = check.not_none(emit_inline(list_store_unique_inline, b, syms, args, label_prefix='k8'))
    r2 = check.not_none(emit_inline(list_store_unique_inline, b, syms, args, label_prefix='k81'))
    b.ret(b.add(r1, r2, ty=Ty.L))
    labels = [blk.label for blk in b.fn.blocks]
    assert len(labels) == len(set(labels)), labels
    # Must also legalize and parse cleanly through QBE text stage on both arches
    leg = legalize(b.fn, syms)
    assert assemble(leg, arch='amd64', via_text=True) == assemble(leg, arch='amd64', via_text=False)
    assert assemble(leg, arch='arm64', via_text=True) == assemble(leg, arch='arm64', via_text=False)


def test_wave5_typechecks_and_calls_stubs() -> None:
    """Direct ABI + edge-case tests for Wave 5 `paal/llpy/typechecks.py` stubs (plain, ABC, SGA, custom `__class__`)."""

    import abc  # noqa: PLC0415
    import collections.abc  # noqa: PLC0415
    import typing as ta  # noqa: PLC0415

    from ...hir.lifting.calls.builtinops import ensure_abc_setup  # noqa: PLC0415

    ensure_abc_setup()
    reg = ensure_loaded()
    syms = SymbolTable(_rt.get_helper_addrs())

    def _addr(name: str) -> int:
        return check.not_none(reg.resolve_addr(name, syms))

    load_cls = ct.PYFUNCTYPE(ct.c_void_p, ct.py_object)(_addr('ll_load_class'))
    isinst = ct.PYFUNCTYPE(ct.c_int32, ct.py_object, ct.py_object)(_addr('ll_isinstance'))
    isinst_rem = ct.PYFUNCTYPE(ct.c_int32, ct.py_object, ct.py_object)(_addr('ll_isinstance_remembered'))
    issub = ct.PYFUNCTYPE(ct.c_int32, ct.py_object, ct.py_object)(_addr('ll_issubclass'))
    issub_rem = ct.PYFUNCTYPE(ct.c_int32, ct.py_object, ct.py_object)(_addr('ll_issubclass_remembered'))

    class Plain:
        pass

    class SubPlain(Plain):
        pass

    class FakeClass:
        @property  # type: ignore[misc]
        def __class__(self) -> type:
            return Plain

    class MyABC(abc.ABC):
        @abc.abstractmethod
        def tag(self) -> int:
            raise NotImplementedError

    class Impl(MyABC):
        def tag(self) -> int:
            return 1

    p = load_cls(Plain())
    assert p == id(Plain)
    ct.pythonapi.Py_DecRef(ct.py_object(Plain))
    assert load_cls(FakeClass()) is None

    assert isinst(SubPlain(), Plain) == 1
    assert isinst(SubPlain(), (str, int, Plain)) == 1
    assert isinst(SubPlain(), (str, int)) == 0
    assert isinst(FakeClass(), Plain) == 1
    assert isinst_rem(SubPlain(), (str, int)) == 0
    assert isinst_rem(FakeClass(), int) == -1

    assert isinst(Impl(), MyABC) == 1
    assert isinst(Plain(), MyABC) == 0
    assert isinst({'a': 1}, collections.abc.Mapping) == 1
    assert isinst([1], collections.abc.Mapping) == 0
    assert isinst({'a': 1}, ta.Mapping) == 1
    assert isinst([1], ta.Mapping) == 0

    assert issub(SubPlain, Plain) == 1
    assert issub(Plain, SubPlain) == 0
    assert issub(Impl, MyABC) == 1
    assert issub(dict, ta.Mapping) == 1
    assert issub(list, ta.Mapping) == 0
    assert issub_rem(SubPlain, (int, Plain)) == 1
    assert issub_rem(Plain, (int, str)) == 0
    assert issub_rem(42, int) == -1  # non-type returns -1

    # Tuple containing ABCs / SGAs populates the ABC cache on fallback so subsequent remembered checks resolve.
    class FreshUnrelated:
        pass

    class FreshAbc(abc.ABC):
        @abc.abstractmethod
        def ping(self) -> int:
            raise NotImplementedError

    class FreshCustomMeta(type):
        def __subclasscheck__(cls, subclass: type) -> bool:
            return subclass is Plain

    class FreshCustom(metaclass=FreshCustomMeta):
        pass

    seq_tup = (collections.abc.Sequence, list, tuple, set, frozenset)
    assert issub(FreshUnrelated, seq_tup) == 0
    assert issub_rem(FreshUnrelated, seq_tup) == 0

    sga_tup = (ta.Sequence, set)
    assert issub(FreshUnrelated, sga_tup) == 0
    assert issub_rem(FreshUnrelated, sga_tup) == 0

    # Mixed tuple with custom metaclass + ABC still caches the ABC member without breaking custom metaclass semantics.
    mixed_tup = (FreshAbc, FreshCustom)
    assert issub(FreshUnrelated, mixed_tup) == 0
    assert issub_rem(FreshUnrelated, (FreshAbc,)) == 0
    assert issub_rem(FreshUnrelated, mixed_tup) == -1
    assert issub(Plain, mixed_tup) == 1

    # Positive registration invalidates the cached negative tuple answer immediately.
    abc_tup = (FreshAbc, int)
    assert issub(FreshUnrelated, abc_tup) == 0
    assert issub_rem(FreshUnrelated, abc_tup) == 0
    FreshAbc.register(FreshUnrelated)
    assert issub_rem(FreshUnrelated, abc_tup) == -1
    assert issub(FreshUnrelated, abc_tup) == 1
    assert issub_rem(FreshUnrelated, abc_tup) == 1

    # Left-to-right short-circuiting avoids invalid later tuple entries; false prefix still raises on bad entry.
    assert issub(list, (collections.abc.Sequence, 123)) == 1
    assert issub(FreshUnrelated, ()) == 0
    assert issub(42, ()) == 0
    with pytest.raises(TypeError):
        issub(int, (FreshAbc, 123))
    with pytest.raises(TypeError):
        issub(42, (int,))


def test_emit_inline_compiles_for_the_types_the_site_says() -> None:
    """
    `emit_inline(..., exact={param: cls})`: the function's reads of that object's `ob_type` - its own, a helper's,
    through a cast - are the type's address, the tests on it are decided, and the arms for other types are not there.
    The code answers as the code that looks does.
    """

    import collections  # noqa: PLC0415
    import types  # noqa: PLC0415

    from ...cpy.pipeline import legalize  # noqa: PLC0415
    from ...mir.builder import FunctionBuilder  # noqa: PLC0415
    from ...mir.nodes import Cmp  # noqa: PLC0415
    from ...mir.nodes import Const  # noqa: PLC0415
    from ...mir.nodes import Function  # noqa: PLC0415
    from ...mir.nodes import Load  # noqa: PLC0415
    from ...mir.nodes import Ty  # noqa: PLC0415
    from ...targets import get_native_target  # noqa: PLC0415
    from ..astcache import exact_type_addr  # noqa: PLC0415
    from ..compiler import emit_inline  # noqa: PLC0415
    from ..lib.dicts import dict_probe0_str_inline  # noqa: PLC0415
    from ..types import MTYPES  # noqa: PLC0415

    syms = SymbolTable(_rt.get_helper_addrs())
    arch = get_native_target().arch
    p, i, u = MTYPES['ptr'], MTYPES['i64'], MTYPES['u64']

    def run(fn: Function, proto: ta.Any) -> tuple[object, ta.Any]:
        code = assemble(legalize(fn, syms), arch=arch)
        mem = _rt.CodeMemory(len(code))
        mem.write(0, code)
        mem.make_executable()
        return mem, proto(mem.addr)

    # The function that looks: two tests of a type, and the loads for them.

    def first_of(exact: dict[str, type] | None) -> Function:
        b = FunctionBuilder('first_of', ret=Ty.L, params=[(Ty.L, 'seq'), (Ty.L, 'other')])
        b.block('entry')
        b.ret(emit_inline(_first_of_any, b, syms, [(b.param('seq'), p), (b.param('other'), p)], exact=exact))
        return b.fn

    def type_tests(fn: Function) -> int:
        # (of `seq`'s type: `other`'s is tested against the tuple type too, once, in every version)
        return sum(
            isinstance(ins, Cmp) and ins.rhs in (Const(_TUPLE_TYPE), Const(_LIST_TYPE))
            for blk in fn.blocks for ins in blk.insts
        ) - 1

    def loads(fn: Function) -> int:
        return sum(isinstance(ins, Load) for blk in fn.blocks for ins in blk.insts)

    looking = first_of(None)
    assert (type_tests(looking), loads(looking)) == (2, 6)
    proto = ct.PYFUNCTYPE(ct.c_void_p, ct.py_object, ct.py_object)
    a, c, d = object(), object(), object()
    tup, lst, other = (a, 2), [c, 4], (d,)
    keep = [run(looking, proto)]
    assert keep[0][1](tup, lst) == id(a)
    assert keep[0][1](lst, lst) == id(c)
    assert keep[0][1](tup, other) == id(other)
    assert keep[0][1]({}, lst) == 1
    for cls, seq, first, its_loads in ((tuple, tup, a, 2), (list, lst, c, 3)):
        told = first_of({'seq': cls})
        assert type_tests(told) == 0, cls  # (none of `seq`: through the helper, and through the other cast of it)
        assert loads(told) == its_loads, cls  # (its own item's, and `other`'s type: no read of its type, no other arm)
        assert len(told.blocks) < len(looking.blocks)
        keep.append(run(told, proto))
        assert keep[-1][1](seq, lst) == id(first)
        assert keep[-1][1](seq, other) == id(other)  # (`other`'s type is still looked at)

    # Only the interpreter's own types, only of objects, only of parameters the function has.
    refused: list[dict[str, type]] = [
        {'seq': collections.namedtuple('P', 'x')},  # noqa: PYI024
        {'seq': types.ModuleType},
        {'seq': type('Heap', (), {})},
        {'nope': tuple},
    ]
    for bad in refused:
        with pytest.raises(TypeError):
            first_of(bad)
    b = FunctionBuilder('bad', ret=Ty.L, params=[(Ty.L, 'x')])
    b.block('entry')
    with pytest.raises(TypeError):
        emit_inline(i64_bit_count, b, syms, [(b.param('x'), i)], exact={'x': int})
    assert exact_type_addr(frozendict) == id(frozendict)

    # A helper the optimizing tier inlines (docs/104): a frozendict's lookup needs neither the owner's thread id nor
    # the shared-table validation a dict's does, and told it is one has neither.

    def probe(exact: dict[str, type] | None) -> Function:
        b = FunctionBuilder('probe', ret=Ty.L, params=[(Ty.L, 'd'), (Ty.L, 'key'), (Ty.L, 'h'), (Ty.L, 'tid')])
        b.block('entry')
        args = [(b.param('d'), p), (b.param('key'), p), (b.param('h'), i), (b.param('tid'), u)]
        b.ret(emit_inline(dict_probe0_str_inline, b, syms, args, exact=exact))
        return b.fn

    probe_proto = ct.PYFUNCTYPE(ct.c_void_p, ct.c_void_p, ct.c_void_p, ct.c_int64, ct.c_uint64)
    values = {f'key{n}': object() for n in range(64)}
    keys = [*values, *(f'absent{n}' for n in range(64))]
    kinds: list[type] = [dict, frozendict]
    for kind in kinds:
        mapping = kind(values)
        looks, knows = probe(None), probe({'dict_obj': kind})
        assert len(knows.blocks) < len(looks.blocks), kind
        if kind is frozendict:
            assert 2 * len(knows.blocks) < len(looks.blocks) + 4
        (m0, f0), (m1, f1) = run(looks, probe_proto), run(knows, probe_proto)
        found = 0
        for tid in (0, 1):  # (never the owner's: a dict's lookup is then the slow path's, a frozendict's is not)
            for k in keys:
                r0, r1 = f0(id(mapping), id(k), hash(k), tid), f1(id(mapping), id(k), hash(k), tid)
                assert r0 == r1, (kind, k)
                if r0 not in (None, 1):
                    assert r0 == id(values[k])
                    found += 1
                    for r in (r0, r1):
                        ct.pythonapi.Py_DecRef(ct.c_void_p(r))  # (an owned reference)

        assert (found > 0) == (kind is frozendict)
        del m0, m1

    # Wave 5B: `dict_lookup_tuple2_inline` & `lru_cache_hit_inline` specialize away ob_type / locking checks.
    from ..lib.dicts import dict_lookup_tuple2_inline  # noqa: PLC0415
    from ..lib.dicts import lru_cache_hit_inline  # noqa: PLC0415

    i32_t = MTYPES['i32']

    def build_t2(exact: dict[str, type] | None) -> Function:
        fb = FunctionBuilder(
            't2',
            ret=Ty.L,
            params=[(Ty.L, 'd'), (Ty.L, 'k0'), (Ty.L, 'k1'), (Ty.L, 'df'), (Ty.W, 'm'), (Ty.L, 'tid')],
        )
        fb.block('entry')
        t2_args = [
            (fb.param('d'), p), (fb.param('k0'), p), (fb.param('k1'), p),
            (fb.param('df'), p), (fb.param('m'), i32_t), (fb.param('tid'), u),
        ]
        fb.ret(emit_inline(dict_lookup_tuple2_inline, fb, syms, t2_args, exact=exact))
        return fb.fn

    t2_gen = build_t2(None)
    t2_dict_si = build_t2({'dict_obj': dict, 'k0': str, 'k1': int})
    t2_frozen_si = build_t2({'dict_obj': frozendict, 'k0': str, 'k1': int})
    assert len(t2_dict_si.blocks) < len(t2_gen.blocks)
    assert len(t2_frozen_si.blocks) < len(t2_dict_si.blocks)

    def build_lru(exact: dict[str, type] | None) -> Function:
        fb = FunctionBuilder('lru', ret=Ty.L, params=[(Ty.L, 'w'), (Ty.L, 'k'), (Ty.L, 'tid')])
        fb.block('entry')
        lru_args = [(fb.param('w'), p), (fb.param('k'), p), (fb.param('tid'), u)]
        fb.ret(emit_inline(lru_cache_hit_inline, fb, syms, lru_args, exact=exact))
        return fb.fn

    lru_gen = build_lru(None)
    lru_str = build_lru({'key': str})
    lru_int = build_lru({'key': int})
    assert len(lru_str.blocks) < len(lru_gen.blocks)
    assert len(lru_int.blocks) < len(lru_gen.blocks)

    # Wave 6B: `poly_eq_inline` specializes away type/family checks when `exact={'b': str}` (and compiles cross-arch).
    from ..lib.mappingcommon import ll_poly_eq_empty_dict  # noqa: PLC0415
    from ..lib.mappingcommon import ll_poly_eq_empty_list  # noqa: PLC0415
    from ..lib.mappingcommon import ll_poly_eq_none  # noqa: PLC0415
    from ..lib.mappingcommon import ll_poly_eq_obj  # noqa: PLC0415
    from ..lib.mappingcommon import ll_poly_eq_str  # noqa: PLC0415
    from ..lib.mappingcommon import poly_eq_inline  # noqa: PLC0415

    def build_pe(exact: dict[str, type] | None) -> Function:
        fb = FunctionBuilder('pe', ret=Ty.W, params=[(Ty.L, 'a'), (Ty.L, 'b')])
        fb.block('entry')
        fb.ret(emit_inline(poly_eq_inline, fb, syms, [(fb.param('a'), p), (fb.param('b'), p)], exact=exact))
        return fb.fn

    pe_gen = build_pe(None)
    pe_str = build_pe({'b': str})
    assert len(pe_str.blocks) < len(pe_gen.blocks)
    for pe_fn in (ll_poly_eq_obj, ll_poly_eq_str, ll_poly_eq_none, ll_poly_eq_empty_list, ll_poly_eq_empty_dict):
        for arch in ('amd64', 'arm64'):
            m_pe = compile_ast(pe_fn, syms, arch=arch)
            c1 = assemble(m_pe, arch=arch, via_text=False)
            c2 = assemble(m_pe, arch=arch, via_text=True)
            assert c1 == c2 and len(c1) > 0, (pe_fn.__name__, arch)


def _bad_trylock_offset(obj: ptr) -> bool_:
    return mutex_trylock(obj + 10)


def _bad_unlock_offset(obj: ptr) -> None:
    mutex_unlock(obj + 10)


def _good_mutex_pair(obj: ptr) -> i64:
    if mutex_trylock(obj):
        mutex_unlock(obj)
        return 1
    return 0


def test_mutex_ops_reject_binop_and_use_single_offset() -> None:
    from ...mir.nodes import Add  # noqa: PLC0415
    from ...mir.nodes import CasB  # noqa: PLC0415
    from ...mir.nodes import Const  # noqa: PLC0415

    syms = SymbolTable(_rt.get_helper_addrs())
    for bad_fn in (_bad_trylock_offset, _bad_unlock_offset):
        with pytest.raises(TypeError, match=r'PyObject\* directly'):
            compile_ast(bad_fn, syms, arch='amd64')

    fn = compile_ast(_good_mutex_pair, syms, arch='amd64')
    ob_mutex_off = _rt.get_ll_layout()['ob_mutex_offset']
    adds: dict[object, tuple[object, object]] = {}
    cas_addrs: list[object] = []
    for blk in fn.blocks:
        for inst in blk.insts:
            if isinstance(inst, Add):
                adds[inst.dst] = (inst.lhs, inst.rhs)
            elif isinstance(inst, CasB):
                cas_addrs.append(inst.addr)

    assert len(cas_addrs) == 2
    for addr in cas_addrs:
        lhs, rhs = adds[addr]
        assert rhs == Const(ob_mutex_off)
        assert lhs not in adds  # direct param + ob_mutex_offset, never double-offsetted


def test_llpy_lib_cpy_annotations() -> None:
    """
    Every `@mir_fn` / `@mir_inline` in `paal/llpy/lib/*.py` must carry `# cpy: <relpath>:<symbol>` (or `# cpy: none
    (...)`) annotations directly above its decorator, and when `ref/cpython` is checked out every cited file and
    symbol must exist in it.
    """

    import ast  # noqa: PLC0415
    import pathlib  # noqa: PLC0415
    import re  # noqa: PLC0415

    cpy_root = pathlib.Path(__file__).resolve().parents[3] / 'ref' / 'cpython'
    if not cpy_root.exists() or not any(cpy_root.iterdir()):
        pytest.skip('ref/cpython not present')

    lib_dir = pathlib.Path(__file__).resolve().parent.parent / 'lib'
    ref_re = re.compile(r'^([A-Za-z0-9_./-]+\.[chpy]+):([A-Za-z0-9_]+)$')
    file_cache: dict[str, str] = {}

    lib_files = sorted(p for p in lib_dir.glob('*.py') if p.name != '__init__.py')
    assert len(lib_files) >= 8

    total = 0
    for path in lib_files:
        src = path.read_text(encoding='utf-8')
        lines = src.splitlines()
        tree = ast.parse(src, str(path))
        for node in tree.body:
            if not isinstance(node, ast.FunctionDef) or not node.decorator_list:
                continue
            dec_names = [
                d.id for d in node.decorator_list if isinstance(d, ast.Name)
            ] + [
                d.func.id for d in node.decorator_list if isinstance(d, ast.Call) and isinstance(d.func, ast.Name)
            ]
            if not any(dn in ('mir_fn', 'mir_inline') for dn in dec_names):
                continue

            total += 1
            top = min(d.lineno for d in node.decorator_list) - 1
            ann: list[str] = []
            idx = top - 1
            while idx >= 0 and lines[idx].lstrip().startswith('# cpy:'):
                ann.append(lines[idx].strip())
                idx -= 1
            ann.reverse()
            assert ann, f'{path.name}:{node.lineno} {node.name} is missing `# cpy:` annotation above its decorator'

            for al in ann:
                assert al.startswith('# cpy: '), (path.name, node.name, al)
                body = al[len('# cpy: '):]
                if body.startswith('none ('):
                    assert body.endswith(')'), (path.name, node.name, al)
                    continue
                for part in body.split(','):
                    ref = part.strip()
                    m = ref_re.match(ref)
                    assert m, f'malformed `# cpy:` ref in {path.name}:{node.name}: {ref!r}'
                    if cpy_root.is_dir():
                        rel, sym = m.group(1), m.group(2)
                        cpath = cpy_root / rel
                        assert cpath.is_file(), f'{path.name}:{node.name} references missing CPython file {rel!r}'
                        if rel not in file_cache:
                            file_cache[rel] = cpath.read_text(encoding='utf-8', errors='replace')
                        assert sym in file_cache[rel], f'{path.name}:{node.name} symbol {sym!r} not found in {rel}'

    assert total >= 400


def test_llpy_3153_audit_regressions() -> None:
    """Permanent regressions for CPython 3.15.3 `paal/llpy/lib` audit findings."""

    import abc  # noqa: PLC0415
    import math  # noqa: PLC0415

    from ...hir.testing import hir_session  # noqa: PLC0415

    # 1. `ll_unbox_int_wide` / `ll_unbox_number_wide` on 0/1-digit ints and `ll_mul_s59_checked(INT64_MIN, -1)`
    reg = ensure_loaded()
    syms = SymbolTable(_rt.get_helper_addrs())
    unbox_w = ct.PYFUNCTYPE(ct.c_int64, ct.py_object)(
        check.not_none(reg.resolve_addr('ll_unbox_int_wide', syms)),
    )
    unbox_nw = ct.PYFUNCTYPE(ct.c_double, ct.py_object)(
        check.not_none(reg.resolve_addr('ll_unbox_number_wide', syms)),
    )
    mul_s59 = ct.PYFUNCTYPE(ct.c_int64, ct.c_int64, ct.c_int64)(
        check.not_none(reg.resolve_addr('ll_mul_s59_checked', syms)),
    )
    int64_min = -(1 << 63)
    for x in (0, 1, -1, 42, -42, (1 << 30) - 1, -(1 << 30) + 1):
        assert unbox_w(x) == x
        assert unbox_nw(x) == float(x)
    assert mul_s59(int64_min, -1) == int64_min

    # 2. `ll_isinstance` exact-type short-circuit before ABC `__subclasshook__`
    class _WeirdABC(abc.ABC):  # noqa: B024
        @classmethod
        def __subclasshook__(cls, subclass: type) -> bool:
            return False

    class _Sub(_WeirdABC):
        pass

    isinst_fn = ct.PYFUNCTYPE(ct.c_int32, ct.py_object, ct.py_object)(
        check.not_none(reg.resolve_addr('ll_isinstance', syms)),
    )
    assert isinst_fn(_WeirdABC(), _WeirdABC) == 1
    assert isinst_fn(_Sub(), _Sub) == 1

    # 3. End-to-end HIR-compiled regressions
    with hir_session(threshold=1):
        # 3a. tuple_iterator & list_iterator exhaustion via `all()` must NOT NULL `it_seq` (3.15t segfault regression)
        def exhaust_it(it: object) -> bool:
            return all(it)  # type: ignore[arg-type]

        for _ in range(4):
            tit = iter((1, 2))
            assert exhaust_it(tit) is True
            assert next(tit, 'done') == 'done'
            assert operator.length_hint(tit) == 0
            assert isinstance(tit.__reduce__(), tuple)

            lit = iter([1, 2])
            assert exhaust_it(lit) is True
            assert next(lit, 'done') == 'done'
            assert operator.length_hint(lit) == 0
            assert isinstance(lit.__reduce__(), tuple)

        # 3b. `sum()` overflow -> inf (not NaN) and Neumaier int/bool/float transitions
        def sum_gen(xs: list[object]) -> object:
            return sum(x for x in xs)  # type: ignore[misc]

        for _ in range(4):
            assert math.isinf(sum_gen([1e308, 1e308]))  # type: ignore[arg-type]
            assert sum_gen([1, 1e-16, -1.0]) == 0.0
            assert sum_gen([0.1, 0, 10**16, -10**16]) == 0.1
            assert sum_gen([True, 0.0, 1e16, 1.0, -1e16]) == 2.0

        # 3c. `bytearray == <ct buffer>` must be True (not short-circuited to False)
        def eq_poly(a: object, b: object) -> bool:
            return a == b

        cbuf = (ct.c_char * 3)(b'a', b'b', b'c')
        for _ in range(4):
            assert eq_poly(bytearray(b'abc'), cbuf) is True
            assert eq_poly(cbuf, bytearray(b'abc')) is True
            assert eq_poly(b'abc', cbuf) is False

        # 3d. `map()` callback raising StopIteration & generator returning non-None value
        def stop_fn(_x: int) -> int:
            raise StopIteration

        def gen_ret_val() -> ta.Generator[int, None, int]:
            yield 1
            return 42

        def run_map_and_gen() -> tuple[list[int], list[int]]:
            return list(map(stop_fn, [1, 2])), list(gen_ret_val())

        for _ in range(4):
            assert run_map_and_gen() == ([], [1])

        # 3e. `list.sort()` detects append+clear mutation and reverses back on error when reverse=True
        def sort_with_key(xs: list[ta.Any], k: ta.Any, rev: bool) -> None:
            xs.sort(key=k, reverse=rev)

        for _ in range(4):
            xs_m = [3, 1, 2]

            def mut_key(v: int) -> int:
                if v == 1:
                    xs_m.append(9)
                    xs_m.clear()
                return v

            with pytest.raises(ValueError, match='list modified during sort'):
                sort_with_key(xs_m, mut_key, False)
            assert xs_m == [1, 2, 3]

            class _Boom:
                def __init__(self, v: int) -> None:
                    self.v = v

                def __lt__(self, other: _Boom) -> bool:
                    if self.v == 2 or other.v == 2:
                        raise RuntimeError('boom')
                    return self.v < other.v

            xs_b = [_Boom(1), _Boom(2), _Boom(3)]
            with pytest.raises(RuntimeError, match='boom'):
                sort_with_key(xs_b, None, True)
            assert [b.v for b in xs_b] == [1, 2, 3]

        # 3f. `min(dict, key=...)` catches mutation on last entry
        def min_dict(d: dict[str, int]) -> str:
            def _key(_k: str) -> int:
                d.clear()
                return 0
            return min(d, key=_key)

        for _ in range(4):
            with pytest.raises(RuntimeError, match='dictionary changed size during iteration'):
                min_dict({'a': 1})

        # 3g. `raise` non-BaseException cause, bare reraise text, and `dict_update` real AttributeError preservation
        class _BadExcError(Exception):
            def __new__(cls) -> int:  # type: ignore[misc]
                return 42

        def raise_bad_exc() -> None:
            raise _BadExcError

        def raise_from_bad_cause() -> None:
            raise ValueError('x') from _BadExcError

        def raise_from_int_cause() -> None:
            raise ValueError('x') from 42  # type: ignore[misc]

        def bare_reraise() -> None:
            raise  # noqa: PLE0704

        class _HasKeysRaisesAttr:
            def keys(self) -> list[str]:
                raise AttributeError('inner attr boom')

        def spread_mapping(m: object) -> dict[object, object]:
            return {**m}  # type: ignore[dict-item]

        for _ in range(4):
            with pytest.raises(TypeError, match='should have returned an instance of BaseException, not'):
                raise_bad_exc()
            with pytest.raises(TypeError, match='should have returned an instance of BaseException, not'):
                raise_from_bad_cause()
            with pytest.raises(TypeError, match='exception causes must derive from BaseException'):
                raise_from_int_cause()
            with pytest.raises(RuntimeError, match=r'^No active exception to reraise$'):
                bare_reraise()
            with pytest.raises(AttributeError, match='inner attr boom'):
                spread_mapping(_HasKeysRaisesAttr())

        # 3h. `SET_FUNCTION_ATTRIBUTE` preserves `__annotate__.__qualname__`
        def make_ann() -> object:
            def inner(x: int) -> str:
                return str(x)
            return inner

        for _ in range(4):
            f_ann = make_ann()
            assert f_ann.__annotate__.__qualname__.endswith('inner.__annotate__')  # type: ignore[attr-defined]


def test_layer5_compact_box_and_global_helpers() -> None:
    """
    Direct ABI + refcount tests for Layer 5 compact stubs: `ll_box_int_nonsmall`, `ll_box_float`, and
    `ll_read_global_cell`.
    """

    import sys  # noqa: PLC0415

    reg = ensure_loaded()
    syms = SymbolTable(_rt.get_helper_addrs())

    def _addr(name: str) -> int:
        return check.not_none(reg.resolve_addr(name, syms))

    ct.pythonapi.PyThreadState_Get.restype = ct.c_void_p
    tstate = ct.pythonapi.PyThreadState_Get()
    marker = ['layer5-global']
    tid = ct.c_uint64.from_address(id(marker)).value

    # 1. `ll_box_int_nonsmall(value: i64, tstate: ptr, tid: u64) -> sr` (owned PyStackRef, low bits == 0)
    box_int = ct.PYFUNCTYPE(ct.c_uint64, ct.c_int64, ct.c_void_p, ct.c_uint64)(
        _addr('ll_box_int_nonsmall'),
    )
    for v in (
            256,
            257,
            -6,
            -1000,
            (1 << 30) - 1,
            1 << 30,
            -(1 << 30),
            (1 << 58) - 1,
            -(1 << 58),
            (1 << 59) - 1,
            -(1 << 59),
    ):
        sr = box_int(v, tstate, tid)
        assert sr != 0 and (sr & 3) == 0, (v, hex(sr))
        obj = ct.cast(sr, ct.py_object).value
        assert type(obj) is int and obj == v
        ct.pythonapi.Py_DecRef(ct.py_object(obj))

    # 2. `ll_box_float(value: f64, tstate: ptr, tid: u64) -> ptr` (owned PyObject*)
    box_flt = ct.PYFUNCTYPE(ct.c_void_p, ct.c_double, ct.c_void_p, ct.c_uint64)(
        _addr('ll_box_float'),
    )
    for fv in (0.0, -0.0, 1.5, -3.141592653589793, 1e100, float('inf'), float('-inf'), float('nan')):
        p = box_flt(fv, tstate, tid)
        assert p != 0
        obj = ct.cast(p, ct.py_object).value
        assert type(obj) is float
        if math.isnan(fv):
            assert math.isnan(obj)
        else:
            assert obj == fv and math.copysign(1.0, obj) == math.copysign(1.0, fv)
        ct.pythonapi.Py_DecRef(ct.py_object(obj))

    # 3. `ll_read_global_cell(word_addr: ptr, word: u64, tid: u64) -> ptr`
    read_gc = ct.PYFUNCTYPE(ct.c_uint64, ct.c_void_p, ct.c_uint64, ct.c_uint64)(
        _addr('ll_read_global_cell'),
    )
    rc0 = sys.getrefcount(marker)
    # Tag 0 (counted pointer): `sr_try_new_compare_strong` returns owned `id(marker)` with refcount +1
    word_buf0 = ct.c_uint64(id(marker))
    sr0 = read_gc(ct.addressof(word_buf0), word_buf0.value, tid)
    assert sr0 == id(marker)
    assert sys.getrefcount(marker) == rc0 + 1
    ct.pythonapi.Py_DecRef(ct.py_object(marker))
    assert sys.getrefcount(marker) == rc0

    # Tag 1 (immortal): returns untagged pointer without modifying refcount
    word_buf1 = ct.c_uint64(id(None) | 1)
    assert read_gc(ct.addressof(word_buf1), word_buf1.value, tid) == id(None)

    # Tag 3 (deferred RC): non-deferred object returns 0 (falls back safely); deferred object (e.g. a function) increfs
    word_buf3_nondef = ct.c_uint64(id(marker) | 3)
    assert read_gc(ct.addressof(word_buf3_nondef), word_buf3_nondef.value, tid) == 0
    assert sys.getrefcount(marker) == rc0

    # Empty cell (`word == 0`): returns 0
    word_empty = ct.c_uint64(0)
    assert read_gc(ct.addressof(word_empty), 0, tid) == 0


def test_ll_list_clear_nofin_edge_cases() -> None:
    """Direct ABI + edge-case tests for `ll_list_clear_nofin` & `ll_list_clear` (incl. `[x, x]` dup-ref finalizer!)."""

    from ...utils import dataclasses as pdc  # noqa: PLC0415

    reg = ensure_loaded()
    syms = SymbolTable(_rt.get_helper_addrs())

    def _addr(name: str) -> int:
        return check.not_none(reg.resolve_addr(name, syms))

    clear_nofin = ct.PYFUNCTYPE(ct.c_int32, ct.py_object, ct.c_void_p, ct.c_uint64)(_addr('ll_list_clear_nofin'))
    clear_full = ct.PYFUNCTYPE(ct.c_int32, ct.py_object, ct.c_void_p, ct.c_uint64)(_addr('ll_list_clear'))
    ct.pythonapi.PyThreadState_Get.restype = ct.c_void_p
    tstate = ct.pythonapi.PyThreadState_Get()
    ob_tid_off = _rt.get_object_layout()['ob_tid_offset']
    # Fetch current thread's `ob_tid` from a freshly allocated local object.
    probe_obj = object()
    tid = ct.c_uint64.from_address(id(probe_obj) + ob_tid_off).value

    # 1. Empty list (`ob_item == NULL`): succeeds immediately with 0.
    empty: list[object] = []
    assert clear_nofin(empty, tstate, tid) == 0
    assert empty == []

    # 2. Builtin nofin elements: succeeds with 0 and clears cleanly.
    builtins_lst: list[object] = [1, 10**12, 3.5, 'hello_' + 'world', b'xyz', bytearray(b'ab'), True, None, range(5)]
    assert clear_nofin(builtins_lst, tstate, tid) == 0
    assert builtins_lst == []

    # 3. Multi-ref custom objects (held externally, `ob_ref_local >= 2`): succeeds with 0 and decrefs accurately.
    ext_a, ext_b, ext_c = object(), object(), object()
    rc_a, rc_b, rc_c = sys.getrefcount(ext_a), sys.getrefcount(ext_b), sys.getrefcount(ext_c)
    multi = [ext_a, ext_b, ext_c, ext_a]
    assert clear_nofin(multi, tstate, tid) == 0
    assert multi == []
    assert (sys.getrefcount(ext_a), sys.getrefcount(ext_b), sys.getrefcount(ext_c)) == (rc_a, rc_b, rc_c)

    # 4. Duplicate-ref finalizer object (`[x, x]` with NO external ref: `x.ob_ref_local == 2`):
    #    `ll_list_clear_nofin` MUST detect the second ref would drop `x` to 0, bail returning 1,
    #    restore `x.ob_ref_local == 2`, leave `lst` untouched, and run ZERO finalizers!
    del_log: list[int] = []

    class Tracked:
        def __init__(self, tag: int) -> None:
            self.tag = tag

        def __del__(self) -> None:
            del_log.append(self.tag)

    x_dup = Tracked(42)
    dup_lst = [ext_a, x_dup, x_dup]
    del x_dup
    assert clear_nofin(dup_lst, tstate, tid) == 1
    assert len(dup_lst) == 3 and dup_lst[0] is ext_a and dup_lst[1] is dup_lst[2]
    assert del_log == []
    assert sys.getrefcount(ext_a) == rc_a + 1  # tentative decref on index 0 restored!
    # Full `ll_list_clear` falls back to `PyList_Clear`, clearing `dup_lst` and firing `__del__` exactly once.
    assert clear_full(dup_lst, tstate, tid) == 0
    assert dup_lst == []
    assert del_log == [42]
    assert sys.getrefcount(ext_a) == rc_a

    # 5. Single-ref finalizer object: bails returning 1, list untouched.
    single_lst = [Tracked(7)]
    assert clear_nofin(single_lst, tstate, tid) == 1
    assert len(single_lst) == 1 and del_log == [42]
    assert clear_full(single_lst, tstate, tid) == 0
    assert single_lst == [] and del_log == [42, 7]

    # 6. Self-referential list (`lst.append(lst)`): `ob_ref_local >= 2` -> clears cleanly with 0!
    cyc: list[object] = []
    cyc.append(cyc)
    assert clear_nofin(cyc, tstate, tid) == 0
    assert cyc == []

    # 7. POD `@dc.no_gc` struct instances on main thread AND foreign worker thread (`tp.ob_tid != worker_tid`,
    #    exercising per-thread `tstate->refcounts` slot check) + non-list bailout (`tuple` returns 1).
    @pdc.dataclass(slots=True)
    @pdc.class_options(no_gc=True, unboxed=True)
    class Pod:
        x: int = pdc.field(default=0) | pdc.field_options(unboxed='i32')

    pod_lst = [Pod(i) for i in range(4)]
    assert clear_nofin(pod_lst, tstate, tid) == 0
    assert pod_lst == []

    worker_err: list[BaseException] = []

    def _worker() -> None:
        try:
            w_tstate = ct.pythonapi.PyThreadState_Get()
            w_probe = object()
            w_tid = ct.c_uint64.from_address(id(w_probe) + ob_tid_off).value
            tp_tid = ct.c_uint64.from_address(id(Pod) + ob_tid_off).value
            assert tp_tid != w_tid
            w_lst = [Pod(i) for i in range(8)]
            assert clear_nofin(w_lst, w_tstate, w_tid) == 0
            assert w_lst == []
        except BaseException as exc:  # noqa: BLE001
            worker_err.append(exc)

    th = threading.Thread(target=_worker)
    th.start()
    th.join()
    assert not worker_err, worker_err[0]

    assert clear_nofin((1, 2, 3), tstate, tid) == 1


def test_ll_int_and_u59_edge_cases() -> None:
    """Direct ABI + edge-case tests for `ll_int_and_u59` across 0/1/2/3+ digits, negative ints, and non-exact ints."""

    import enum  # noqa: PLC0415

    reg = ensure_loaded()
    syms = SymbolTable(_rt.get_helper_addrs())
    and_u59 = ct.PYFUNCTYPE(ct.c_int64, ct.py_object, ct.c_uint64)(
        check.not_none(reg.resolve_addr('ll_int_and_u59', syms)),
    )

    vals = [
        0, 1, -1, 5, -5,
        (1 << 30) - 1, 1 << 30, -(1 << 30), -((1 << 30) - 1),
        (1 << 59) - 1, 1 << 59, -(1 << 59), -(1 << 59) - 1,
        (1 << 60) - 1, 1 << 60, -(1 << 60), -(1 << 60) - 5,
        (1 << 64) - 1, 1 << 64, -(1 << 64), -(1 << 64) - 1,
        (1 << 100) + 0x123456789ABCDEF,
        -((1 << 100) + 0x123456789ABCDEF),
    ]
    masks = [0, 1, 0xFF, 0xFFFFFFFF, (1 << 59) - 1]
    for v in vals:
        for m in masks:
            assert and_u59(v, m) == (v & m), (v, hex(m))

    class SubInt(int):
        pass

    class Flag(enum.IntEnum):
        A = 3

    class CustomAnd:
        def __and__(self, other: int) -> int:
            return other

    for bad in (True, False, SubInt(7), Flag.A, 1.5, 'x', None, CustomAnd()):
        assert and_u59(bad, 0xFFFFFFFF) == -1, repr(bad)


def test_exp4b_container_fastpaths_edge_cases() -> None:
    """
    Direct ABI + edge-case tests for Exp 4b (`ll_contains_list_int`, 2-digit int + `True == 1` key equality,
    large dicts with `dk_log2_size >= 16`, `set_probe0_str_inline` linear probes + end-of-table wrap, and
    split-dict `ll_dict_iter_step`).
    """

    reg = ensure_loaded()
    syms = SymbolTable(_rt.get_helper_addrs())

    def _addr(name: str) -> int:
        return check.not_none(reg.resolve_addr(name, syms))

    ob_tid_off = _rt.get_object_layout()['ob_tid_offset']
    probe_obj = object()
    tid = ct.c_uint64.from_address(id(probe_obj) + ob_tid_off).value

    # 1. `ll_contains_list_int`: small-int range boundaries, 1-digit compact ints, bools, str/None skips, and
    #    multi-digit/float `-1` bailout (which callers hand to `PySequence_Contains`).
    contains_int = ct.PYFUNCTYPE(ct.c_int32, ct.py_object, ct.c_int64, ct.c_uint64)(_addr('ll_contains_list_int'))
    for needle in (-6, -5, -1, 0, 1, 255, 256, 257, 999, -(1 << 29), (1 << 29) - 1):
        assert contains_int([needle], needle, tid) == 1, needle
        assert contains_int([-5, 0, 1, 256, 999], needle, tid) == int(needle in (-5, 0, 1, 256, 999)), needle
    for big_needle in (10**12, -(1 << 63), (1 << 63) - 1):
        # Fast-path skips small ints / 1-digit ints accurately and bails (-1) on multi-digit elements.
        assert contains_int([-5, 0, 1, 256, 999], big_needle, tid) == 0, big_needle
        assert contains_int([big_needle], big_needle, tid) == -1, big_needle
    assert contains_int([], 0, tid) == 0
    assert contains_int([True], 1, tid) == 1
    assert contains_int([False], 0, tid) == 1
    assert contains_int([True], 2, tid) == 0
    assert contains_int([5.0], 5, tid) == -1
    assert contains_int(['5', None, 5], 5, tid) == 1
    assert contains_int(['5', None, 3.5], 5, tid) == -1
    assert contains_int(['5', None], 5, tid) == 0

    # 2. 2-digit int key equality + bit-2 `lv_tag` reserved flag (`True == 1`, `False == 0`) in
    #    `ll_dict_probe_any_noout` and `ll_set_probe_pure`.
    dict_contains = ct.PYFUNCTYPE(ct.c_int32, ct.py_object, ct.py_object, ct.c_uint64)(
        _addr('ll_dict_probe_any_noout'),
    )
    set_contains = ct.PYFUNCTYPE(ct.c_int32, ct.py_object, ct.py_object, ct.c_uint64)(_addr('ll_set_probe_pure'))
    big2_a = (1 << 40) + 1234567
    big2_b = (1 << 40) + 1234567  # fresh distinct 2-digit int object
    big2_neg_a = -((1 << 42) + 987654)
    big2_neg_b = -((1 << 42) + 987654)
    big3_a = (1 << 70) + 55
    big3_b = (1 << 70) + 55
    d_ints: dict[object, int] = {0: 0, 1: 1, big2_a: 2, big2_neg_a: 3, big3_a: 4}
    s_ints: set[object] = {0, 1, big2_a, big2_neg_a, big3_a}
    for k, want in (
        (True, 1),
        (False, 1),
        (1, 1),
        (0, 1),
        (2, 0),
        (big2_b, 1),
        (big2_b + 1, 0),
        (-big2_b, 0),
        (big2_neg_b, 1),
        (-big2_neg_b, 0),
        (big3_b, 1),
        (big3_b + 1, 0),
    ):
        assert dict_contains(d_ints, k, tid) == want, k
        assert set_contains(s_ints, k, tid) == want, k
    d_bools: dict[object, str] = {True: 't', False: 'f'}
    assert dict_contains(d_bools, 1, tid) == 1
    assert dict_contains(d_bools, 0, tid) == 1
    assert dict_contains(d_bools, 2, tid) == 0

    # 3. Large dicts (`dk_log2_size >= 16`, >65k buckets) + `set_probe0_str_inline` end-of-table & collisions.
    from ...hir.testing import drive  # noqa: PLC0415
    from ...hir.testing import hir_session  # noqa: PLC0415

    n_big = 50_000  # forces dk_log2_size == 17 (131,072 buckets, 32-bit dk_indices!)
    big_str_dict = {f'k{i}': i for i in range(n_big)}
    big_int_dict = {i * 3 + 1: i for i in range(n_big)}

    # Build a set of 100 strings and delete half to create tombstones + linear chains including near `idx == mask`.
    str_keys = [f'item_{i}' for i in range(128)]
    s_str = set(str_keys)
    for i in range(0, 128, 3):
        s_str.discard(str_keys[i])

    def probe_big_str(d: dict[str, int], k: str) -> int:
        if k in d:
            return d[k]
        return -1

    def probe_big_int(d: dict[int, int], k: int) -> int:
        if k in d:
            return d[k]
        return -1

    def probe_str_set(s: set[str], k: str) -> bool:
        return k in s

    # 4. Split-dict `ll_dict_iter_step` (keys, values, items, deleted slots, and mutation detection).
    class SplitBox:
        def __init__(self, a: int, b: int, c: int) -> None:
            self.a = a
            self.b = b
            self.c = c

    def iter_split_dict(d: dict[str, int]) -> tuple[list[str], list[int], list[tuple[str, int]]]:
        ks: list[str] = []
        for k in d:
            ks.append(k)  # noqa: PERF402
        vs: list[int] = []
        for v in d.values():
            vs.append(v)  # noqa: PERF402
        its: list[tuple[str, int]] = []
        for k, v in d.items():
            its.append((k, v))
        return ks, vs, its

    def iter_split_mutate(d: dict[str, int]) -> list[str]:
        out: list[str] = []
        for k in d:
            out.append(k)
            d['extra'] = 99
        return out

    with hir_session(threshold=3, direct_entries=True):
        drive(probe_big_str, [(big_str_dict, 'k0'), (big_str_dict, 'k49999'), (big_str_dict, 'miss')])
        drive(probe_big_int, [(big_int_dict, 1), (big_int_dict, 49999 * 3 + 1), (big_int_dict, 2)])
        drive(probe_str_set, [(s_str, str_keys[1]), (s_str, str_keys[0]), (s_str, 'missing')])

        for i in (0, 1, 1000, 32767, 32768, 49999):
            assert probe_big_str(big_str_dict, f'k{i}') == i
            assert probe_big_int(big_int_dict, i * 3 + 1) == i
        assert probe_big_str(big_str_dict, 'k50000') == -1
        assert probe_big_int(big_int_dict, 50000 * 3 + 1) == -1

        for i, sk in enumerate(str_keys):
            want_s = (i % 3) != 0
            # Test both identical string object and freshly built equal non-interned string!
            assert probe_str_set(s_str, sk) is want_s
            assert probe_str_set(s_str, ''.join(list(sk))) is want_s
        for i in range(64):
            assert probe_str_set(s_str, f'absent_{i}') is False

        boxes = [SplitBox(1, 2, 3), SplitBox(4, 5, 6)]
        drive(iter_split_dict, [(b.__dict__,) for b in boxes])
        assert iter_split_dict(boxes[0].__dict__) == (['a', 'b', 'c'], [1, 2, 3], [('a', 1), ('b', 2), ('c', 3)])

        # Deleted slot in split dict (`del b.b`) -> NULL value skipped cleanly!
        b_del = SplitBox(10, 20, 30)
        del b_del.b
        assert iter_split_dict(b_del.__dict__) == (['a', 'c'], [10, 30], [('a', 10), ('c', 30)])

        # Empty split dict (`del` all attributes).
        b_empty = SplitBox(1, 2, 3)
        del b_empty.a, b_empty.b, b_empty.c
        assert iter_split_dict(b_empty.__dict__) == ([], [], [])

        # Combined-table fallback (`int` key added to `__dict__`).
        b_comb = SplitBox(7, 8, 9)
        b_comb.__dict__[123] = 456  # type: ignore[index]
        assert iter_split_dict(b_comb.__dict__)[0] == ['a', 'b', 'c', 123]

        # Mid-iteration size mutation raises `RuntimeError`!
        drive(iter_split_mutate, [({},)])
        with pytest.raises(RuntimeError, match='changed size'):
            iter_split_mutate(SplitBox(1, 2, 3).__dict__)


def test_resolve_method_seqlock_uses_atomic_stores() -> None:
    syms = SymbolTable(_rt.get_helper_addrs())
    for arch in ('amd64', 'arm64'):
        fn = compile_ast(ll_resolve_method, syms, arch=arch)
        stores = [op for blk in fn.blocks for op in blk.insts if isinstance(op, Store)]
        assert stores
        non_atomic = [op for op in stores if op.atomic is None and op.op not in ('stlrl', 'stlrb')]
        assert not non_atomic, (arch, non_atomic)
        assert assemble(fn, arch=arch, via_text=False) == assemble(fn, arch=arch, via_text=True)
