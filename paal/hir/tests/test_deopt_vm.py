"""Direct unit tests for the C++ HIR deopt mini-VM (`hir_deopt_vm`) and `DeoptTableBuilder` / `RawWords` byte I/O."""
import ctypes as ct
import gc
import struct
import sys

import pytest

from ... import _rt
from ...mir.backend import assemble
from ...mir.builder import FunctionBuilder
from ...mir.nodes import Ty
from ...qbe.types import StackMapLoc
from ..lowering.deoptvm import REC_FIELD_F32
from ..lowering.deoptvm import REC_FIELD_INLINE_OBJ
from ..lowering.deoptvm import REC_FIELD_OBJ
from ..lowering.deoptvm import REC_FIELD_U8
from ..lowering.deoptvm import REC_FIELD_U64
from ..lowering.deoptvm import SR_SUB_AS_OBJ_STEAL
from ..lowering.deoptvm import SR_SUB_BORROW
from ..lowering.deoptvm import SR_SUB_DUP
from ..lowering.deoptvm import V_DEOPT_SENTINEL
from ..lowering.deoptvm import V_FALSE_OBJ
from ..lowering.deoptvm import V_NONE_SR
from ..lowering.deoptvm import V_NULL
from ..lowering.deoptvm import V_TRUE_OBJ
from ..lowering.deoptvm import DeoptTableBuilder
from ..lowering.deoptvm import vref_temp
from ..lowering.deps import DepSet


##


def _native_arch() -> str | None:
    m = _rt.get_build_info()['machine']
    return m if m in ('arm64', 'amd64') else None


def _deopt_vm_addr() -> int:
    helpers = _rt.get_helper_addrs()
    assert 'hir_deopt_vm' in helpers
    return int(helpers['hir_deopt_vm'])


def _steal_pyobj(addr: int) -> object:
    """Take ownership of a new reference returned as a raw uintptr from a C/JIT call."""

    assert addr != 0
    obj = ct.cast(addr, ct.py_object).value
    # ct.cast(...).value increfs `obj`; drop the extra ref we didn't want so caller owns the original ref.
    ct.pythonapi.Py_DecRef(ct.py_object(obj))
    return obj


def test_raw_words_write_read_bytes_and_adopt_clean() -> None:
    rw = _rt.RawWords(4)
    assert rw.nwords == 4
    payload = b'\x01\x02\x03\x04\x05\x06\x07\x08hello world!'
    rw.write_bytes(4, payload)
    assert rw.read_bytes(4, len(payload)) == payload
    assert rw.read_bytes(0, 4) == b'\x00\x00\x00\x00'
    assert rw.read_bytes(32, 0) == b''

    with pytest.raises(IndexError):
        rw.write_bytes(-1, b'x')
    with pytest.raises(IndexError):
        rw.write_bytes(31, b'xx')
    with pytest.raises(IndexError):
        rw.read_bytes(30, 3)

    orig_addr = rw.addr
    adopted = rw.adopt_clean()
    assert adopted.addr == orig_addr
    assert adopted.nwords == 4
    assert adopted.read_bytes(4, len(payload)) == payload
    assert rw.nwords == 0
    assert rw.addr == 0


def test_deopt_vm_box_containers_bound_method_and_refcounts() -> None:
    arch = _native_arch()
    if arch is None:
        pytest.skip('native execution only on amd64/arm64')

    vm_addr = _deopt_vm_addr()
    dt = DeoptTableBuilder()

    b = FunctionBuilder('deopt_containers', ret=Ty.L, params=[(Ty.L, 'i'), (Ty.D, 'f'), (Ty.W, 'flag'), (Ty.L, 'obj')])
    b.block('start')
    pi, pf, pflag, pobj = b.param('i'), b.param('f'), b.param('flag'), b.param('obj')
    # Build a site that boxes i, f, flag, builds a list [i, f], dict {'k': flag}, tuple (list, dict, obj),
    # and returns the tuple as an owned PyObject*.
    prog = dt.new_site()
    vi = prog.val(pi)
    vf = prog.val(pf)
    vfl = prog.val(pflag)
    vo = prog.val(pobj)

    key_str = 'my_key'
    v_key = prog.const_addr(id(key_str), borrow_sr=True)

    t_i = prog.box_int(vi, as_sr=True)
    t_f = prog.box_float(vf, as_sr=True)
    t_b = prog.box_bool(vfl, as_sr=True)
    t_lst = prog.mat_list([t_i, t_f])
    t_dct = prog.mat_dict([v_key, t_b])
    t_tup = prog.mat_tuple([t_lst, t_dct, vo])
    # Close intermediate owned temps (t_i, t_f, t_lst, t_dct) — t_tup holds its own refs!
    prog.xclose_many([t_i, t_f, t_lst, t_dct])
    t_out = prog.sr_op(t_tup, SR_SUB_AS_OBJ_STEAL)
    prog.ret(t_out)

    sid, svals = dt.finish_site(prog)
    rw = dt.allocate_raw_words()

    b.cold_exit(sid, vm_addr, rw.addr, svals)

    smaps: dict[int, tuple[StackMapLoc, ...]] = {}
    code = assemble(b.fn, arch, stackmaps_out=smaps)
    locs_bytes = dt.patch_locs(smaps)

    mem = _rt.CodeMemory(len(code))
    mem.write(0, code)
    mem.make_executable()
    fn = ct.PYFUNCTYPE(ct.c_uint64, ct.c_int64, ct.c_double, ct.c_int32, ct.c_uint64)(mem.addr)

    marker = object()
    gc.collect()
    rc_before = sys.getrefcount(marker)
    for k in range(50):
        raw_res = fn(100000 + k, 3.25 + k, k & 1, id(marker))
        res = _steal_pyobj(raw_res)
        assert res == ([100000 + k, 3.25 + k], {'my_key': bool(k & 1)}, marker)
        del res
    gc.collect()
    assert sys.getrefcount(marker) == rc_before

    # Verify Vault-style materialization produces an identical working table!
    rw2 = DeoptTableBuilder.materialize_raw_words(
        [ce.value for ce in dt.const_entries],
        dt.n_sites,
        dt.n_locs,
        dt.pack_sites_bytes(),
        locs_bytes,
        dt.pack_code_bytes(),
    )
    assert rw2.read_bytes(0, dt.table_bytes) == rw.read_bytes(0, dt.table_bytes)


def test_deopt_vm_jumps_deref_store_and_bound_method() -> None:
    arch = _native_arch()
    if arch is None:
        pytest.skip('native execution only on amd64/arm64')

    class _Box:
        def greet(self) -> str:
            return 'hi'

    vm_addr = _deopt_vm_addr()
    dt = DeoptTableBuilder()

    b = FunctionBuilder('deopt_ctrl', ret=Ty.L, params=[(Ty.L, 'idx_init'), (Ty.L, 'inst')])
    b.block('start')
    p_init, p_inst = b.param('idx_init'), b.param('inst')
    slot = b.alloc8(8)
    b.store(p_init, slot)

    # Site 0 (resuming ColdCall): if *slot == -2 -> return 0; else store -2 to *slot and return 1.
    p0 = dt.new_site()
    v_slot_ptr = p0.val(slot)
    v_slot_val = p0.deref_loc(slot)
    j_skip = p0.jump_if_eq_i64_placeholder(v_slot_val, -2)
    p0.store_mem_i64_imm(v_slot_ptr, -2)
    p0.ret(p0.const_u64(1))
    p0.patch_jump(j_skip)
    p0.ret(V_NULL)
    sid0, svals0 = dt.finish_site(p0)

    # Site 1 (terminating ColdExit): materialize bound method (_Box.greet, inst) and return owned PyObject*.
    p1 = dt.new_site()
    v_func = p1.const_addr(id(_Box.greet), borrow_sr=True)
    v_inst = p1.sr_op(p1.val(p_inst), SR_SUB_BORROW)
    t_bm = p1.mat_bound_method(v_func, v_inst)
    p1.ret(p1.sr_op(t_bm, SR_SUB_AS_OBJ_STEAL))
    sid1, svals1 = dt.finish_site(p1)

    rw = dt.allocate_raw_words()

    rc = b.cold_call(sid0, vm_addr, rw.addr, svals0)
    assert rc is not None
    b.jnz(b.cmp('cnel', rc, 0, ty=Ty.W), 'ret_bm', 'ret_none')

    b.block('ret_bm', cold=True)
    b.cold_exit(sid1, vm_addr, rw.addr, svals1)

    b.block('ret_none')
    b.ret(id(None))

    smaps: dict[int, tuple[StackMapLoc, ...]] = {}
    code = assemble(b.fn, arch, stackmaps_out=smaps)
    dt.patch_locs(smaps)

    mem = _rt.CodeMemory(len(code))
    mem.write(0, code)
    mem.make_executable()
    fn = ct.PYFUNCTYPE(ct.c_uint64, ct.c_int64, ct.c_uint64)(mem.addr)

    inst = _Box()
    assert fn(-2, id(inst)) == id(None)

    bm = _steal_pyobj(fn(7, id(inst)))
    assert callable(bm)
    assert bm() == 'hi'


def test_deopt_vm_record_alloc_deps_and_call_helper() -> None:
    arch = _native_arch()
    if arch is None:
        pytest.skip('native execution only on amd64/arm64')

    class _Pod:
        __slots__ = ('a', 'b')
        a: object
        b: object

    # Probe exact slot offsets for a 2-slot class
    obj_probe = _Pod()
    obj_probe.a = object()
    obj_probe.b = object()
    base = id(obj_probe)
    off_a = off_b = -1
    for off in range(16, obj_probe.__sizeof__(), 8):
        v = ct.c_uint64.from_address(base + off).value
        if v == id(obj_probe.a):
            off_a = off
        elif v == id(obj_probe.b):
            off_b = off
    assert off_a > 0 and off_b > 0

    vm_addr = _deopt_vm_addr()
    helpers = _rt.get_helper_addrs()
    deps = DepSet()
    deps.watch_type(_Pod, _rt.type_version(_Pod))
    assert deps.is_valid()

    dt = DeoptTableBuilder()
    b = FunctionBuilder('deopt_rec', ret=Ty.L, params=[(Ty.L, 'va'), (Ty.L, 'vb')])
    b.block('start')
    p_a = b.param('va')

    prog = dt.new_site()
    # 1. Check deps valid (returns 0 if valid, 1 if invalid)
    t_bad = prog.check_frame_or_deps(check_frame_obj=False, v_dep_valid=prog.const_addr(deps.addr))
    j_ok = prog.jump_if_zero_placeholder(t_bad)
    # Invalid -> return DEOPT_SENTINEL
    prog.ret(V_DEOPT_SENTINEL)
    prog.patch_jump(j_ok)

    # 2. Call helper return_42 -> box it
    t_42_raw = prog.call_helper(prog.const_addr(helpers['return_42']), (), want_result=True)
    t_42 = prog.box_int(t_42_raw, as_sr=True)
    # 3. Allocate _Pod with fields (va, 42)
    t_rec = prog.mat_record_alloc(
        prog.const_addr(id(_Pod)),
        [(off_a, REC_FIELD_OBJ, prog.val(p_a)), (off_b, REC_FIELD_OBJ, t_42)],
    )
    prog.xclose(t_42)
    prog.ret(prog.sr_op(t_rec, SR_SUB_AS_OBJ_STEAL))

    sid, svals = dt.finish_site(prog)
    rw = dt.allocate_raw_words()
    b.cold_exit(sid, vm_addr, rw.addr, svals)

    smaps: dict[int, tuple[StackMapLoc, ...]] = {}
    code = assemble(b.fn, arch, stackmaps_out=smaps)
    dt.patch_locs(smaps)

    mem = _rt.CodeMemory(len(code))
    mem.write(0, code)
    mem.make_executable()
    fn = ct.PYFUNCTYPE(ct.c_uint64, ct.c_uint64, ct.c_uint64)(mem.addr)

    payload = [1, 2, 3]
    rec = _steal_pyobj(fn(id(payload), 0))
    assert type(rec) is _Pod
    assert rec.a is payload
    assert rec.b == 42

    # Invalidate DepSet by modifying _Pod -> VM must return DEOPT_SENTINEL!
    _Pod.extra = 99  # type: ignore[attr-defined]
    assert not deps.is_valid()
    assert fn(id(payload), 0) == _rt.get_deopt_sentinel()
    deps.release()


def test_deopt_vm_nullable_and_dup() -> None:
    arch = _native_arch()
    if arch is None:
        pytest.skip('native execution only on amd64/arm64')

    vm_addr = _deopt_vm_addr()
    dt = DeoptTableBuilder()
    b = FunctionBuilder('deopt_null', ret=Ty.L, params=[(Ty.W, 'is_none'), (Ty.L, 'x')])
    b.block('start')
    p_n, p_x = b.param('is_none'), b.param('x')

    prog = dt.new_site()
    out_tmp = prog.alloc_tmp()
    j_is_none = prog.jump_if_nonzero_placeholder(prog.val(p_n))
    t_bi = prog.box_int(prog.val(p_x), as_sr=True)
    prog.mat_tuple([t_bi], dst_tmp=out_tmp)
    prog.xclose(t_bi)
    j_end = prog.jump_placeholder()
    prog.patch_jump(j_is_none)
    prog.mov(out_tmp, V_NONE_SR)
    prog.patch_jump(j_end)

    # Duplicate out_tmp and return a 2-tuple (out, dup(out))
    t_dup = prog.sr_op(vref_temp(out_tmp), SR_SUB_DUP)
    t_pair = prog.mat_tuple([vref_temp(out_tmp), t_dup])
    prog.xclose_many([vref_temp(out_tmp), t_dup])
    prog.ret(prog.sr_op(t_pair, SR_SUB_AS_OBJ_STEAL))

    sid, svals = dt.finish_site(prog)
    rw = dt.allocate_raw_words()
    b.cold_exit(sid, vm_addr, rw.addr, svals)

    smaps: dict[int, tuple[StackMapLoc, ...]] = {}
    code = assemble(b.fn, arch, stackmaps_out=smaps)
    dt.patch_locs(smaps)

    mem = _rt.CodeMemory(len(code))
    mem.write(0, code)
    mem.make_executable()
    fn = ct.PYFUNCTYPE(ct.c_uint64, ct.c_int32, ct.c_int64)(mem.addr)

    assert _steal_pyobj(fn(1, 999999)) == (None, None)
    r = _steal_pyobj(fn(0, 999999))
    assert r == ((999999,), (999999,))
    assert r[0] is r[1]
    # Unused constants smoke check (just ensure symbols exist)
    assert V_TRUE_OBJ != V_FALSE_OBJ
    assert REC_FIELD_U8 != REC_FIELD_U64 != REC_FIELD_F32


def test_deopt_vm_wide_const_loc_nonvault_and_vault() -> None:
    arch = _native_arch()
    if arch is None:
        pytest.skip('native execution only on amd64/arm64')

    vm_addr = _deopt_vm_addr()
    big1 = 0x1234_5678_9ABC
    big2 = -(1 << 40) + 77

    dt = DeoptTableBuilder()
    b = FunctionBuilder('deopt_wide', ret=Ty.L, params=[(Ty.L, 'x')])
    b.block('start')
    p_x = b.param('x')
    c1 = b.copy(big1)
    c2 = b.copy(big2)

    prog = dt.new_site()
    t1 = prog.box_int(prog.val(c1), as_sr=True)
    t2 = prog.box_int(prog.val(c2), as_sr=True)
    t3 = prog.box_int(prog.val(p_x), as_sr=True)
    t_tup = prog.mat_tuple([t1, t2, t3])
    prog.xclose_many([t1, t2, t3])
    prog.ret(prog.sr_op(t_tup, SR_SUB_AS_OBJ_STEAL))

    sid, svals = dt.finish_site(prog)
    rw = dt.allocate_raw_words()
    b.cold_exit(sid, vm_addr, rw.addr, svals)

    smaps: dict[int, tuple[StackMapLoc, ...]] = {}
    code = assemble(b.fn, arch, stackmaps_out=smaps)
    locs_bytes = dt.patch_locs(smaps)
    assert dt.wide_raw_words is not None
    assert isinstance(dt.keepalive, tuple) and len(dt.keepalive) == 2

    mem = _rt.CodeMemory(len(code))
    mem.write(0, code)
    mem.make_executable()
    fn = ct.PYFUNCTYPE(ct.c_uint64, ct.c_int64)(mem.addr)
    assert _steal_pyobj(fn(42)) == (big1, big2, 42)

    # Now materialize Vault-style (inline wide_off, wide_ptr == 0) and invoke hir_deopt_vm via a fresh entry!
    rw_vault = DeoptTableBuilder.materialize_raw_words(
        [ce.value for ce in dt.const_entries],
        dt.n_sites,
        dt.n_locs,
        dt.pack_sites_bytes(),
        locs_bytes,
        dt.pack_code_bytes(),
    )
    b2 = FunctionBuilder('deopt_wide_v', ret=Ty.L, params=[(Ty.L, 'x')])
    b2.block('start')
    p_x2 = b2.param('x')
    c1b = b2.copy(big1)
    c2b = b2.copy(big2)
    b2.cold_exit(sid, vm_addr, rw_vault.addr, (c1b, c2b, p_x2))
    smaps2: dict[int, tuple[StackMapLoc, ...]] = {}
    code2 = assemble(b2.fn, arch, stackmaps_out=smaps2)
    assert dt.pack_locs_bytes(smaps2) == locs_bytes
    mem2 = _rt.CodeMemory(len(code2))
    mem2.write(0, code2)
    mem2.make_executable()
    fn2 = ct.PYFUNCTYPE(ct.c_uint64, ct.c_int64)(mem2.addr)
    assert _steal_pyobj(fn2(99)) == (big1, big2, 99)
    assert struct.calcsize('<Q') == 8


def test_deopt_vm_record_alloc_inline_values() -> None:
    """Direct unit test for `OP_MAT_RECORD_ALLOC` with `REC_FIELD_INLINE_OBJ` preserving `__dict__` insertion order."""

    arch = _native_arch()
    if arch is None:
        pytest.skip('native execution only on amd64/arm64')

    class _BaseSlot:
        __slots__ = ('s',)
        s: int

    class _InlinePod(_BaseSlot):
        def __init__(self, a: object, b: object, c: object) -> None:
            self.a = a
            self.b = b
            self.c = c

    # Populate `_InlinePod`'s split inline keys in order `('a', 'b', 'c')`.
    _seed = _InlinePod(1, 2, 3)
    assert list(_seed.__dict__.keys()) == ['a', 'b', 'c']

    ps_s = _rt.plan_store_attr(_InlinePod, sys.intern('s'))
    ps_a = _rt.plan_store_attr(_InlinePod, sys.intern('a'))
    ps_b = _rt.plan_store_attr(_InlinePod, sys.intern('b'))
    ps_c = _rt.plan_store_attr(_InlinePod, sys.intern('c'))
    assert ps_s is not None and ps_s[0] == 'slot'
    assert ps_a is not None and ps_a[0] == 'values'
    assert ps_b is not None and ps_b[0] == 'values'
    assert ps_c is not None and ps_c[0] == 'values'

    vm_addr = _deopt_vm_addr()
    dt = DeoptTableBuilder()
    b = FunctionBuilder('deopt_rec_inl', ret=Ty.L, params=[(Ty.L, 'va'), (Ty.L, 'vb'), (Ty.L, 'vc')])
    b.block('start')
    p_a, p_b, p_c = b.param('va'), b.param('vb'), b.param('vc')

    prog = dt.new_site()
    t_slot = prog.box_int(prog.const_u64(99), as_sr=True)
    # Materialize in non-canonical insertion order `['c', 'a', 'b']` + slot `'s'`!
    t_rec = prog.mat_record_alloc(
        prog.const_addr(id(_InlinePod)),
        [
            (ps_c[2], REC_FIELD_INLINE_OBJ, prog.val(p_c)),
            (ps_s[2], REC_FIELD_OBJ, t_slot),
            (ps_a[2], REC_FIELD_INLINE_OBJ, prog.val(p_a)),
            (ps_b[2], REC_FIELD_INLINE_OBJ, prog.val(p_b)),
        ],
    )
    prog.xclose(t_slot)
    prog.ret(prog.sr_op(t_rec, SR_SUB_AS_OBJ_STEAL))

    sid, svals = dt.finish_site(prog)
    rw = dt.allocate_raw_words()
    b.cold_exit(sid, vm_addr, rw.addr, svals)

    smaps: dict[int, tuple[StackMapLoc, ...]] = {}
    code = assemble(b.fn, arch, stackmaps_out=smaps)
    dt.patch_locs(smaps)

    mem = _rt.CodeMemory(len(code))
    mem.write(0, code)
    mem.make_executable()
    fn = ct.PYFUNCTYPE(ct.c_uint64, ct.c_uint64, ct.c_uint64, ct.c_uint64)(mem.addr)

    pa, pb, pc = [1], [2], [3]
    rec = _steal_pyobj(fn(id(pa), id(pb), id(pc)))
    assert type(rec) is _InlinePod
    assert rec.s == 99
    assert rec.a is pa and rec.b is pb and rec.c is pc
    assert list(rec.__dict__.keys()) == ['c', 'a', 'b']
