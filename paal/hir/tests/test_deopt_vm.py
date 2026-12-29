"""Direct unit tests for the C++ HIR deopt mini-VM (`hir_deopt_vm`) and `DeoptTableBuilder` / `RawWords` byte I/O."""
import ctypes as ct
import gc
import struct
import sys
import types
import typing as ta

import pytest

from ... import _rt
from ...mir.backend import assemble
from ...mir.builder import FunctionBuilder
from ...mir.nodes import Ty
from ...qbe.lite.types import StackMapLoc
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


def test_check_breaker_vm_pending_outcomes_and_exception_pads() -> None:
    """
    Regression coverage for docs/137 §5.4:
    1. Post-call `CheckBreaker` mismatch routes through resuming `hir_deopt_vm` + `ll_check_pending_breaker`,
       handling continue (`1`), signal-raised exception (`0`), and frame-observed/version leave (`2`) cleanly.
    2. Framed `StandardExceptionPads._emit_pad` routes through `ll_enter_exception_handler` across traceback,
       `above > 0` stack teardown with `__del__` finalizers, `lasti`, and Vault low-map relocation.
    """

    import builtins  # noqa: PLC0415
    import functools  # noqa: PLC0415
    import os  # noqa: PLC0415
    import signal  # noqa: PLC0415
    import unittest.mock  # noqa: PLC0415

    from ..profiling.reading import RecordedProfile  # noqa: PLC0415
    from ..profiling.store import ProfileStore  # noqa: PLC0415
    from ..runtime.compiling import Inputs  # noqa: PLC0415
    from ..runtime.tiers import OPTIMIZING as _OPT_TIER  # noqa: PLC0415
    from ..testing import drive  # noqa: PLC0415
    from ..testing import hir_session  # noqa: PLC0415
    from ..vault import mirrewrite  # noqa: PLC0415
    from ..vault.loader import materialize_artifact  # noqa: PLC0415
    from ..vault.reloc import compile_relocatable  # noqa: PLC0415

    # Keep all locals as object refs (no pending unboxed ints) so `CheckBreaker` takes the framed
    # `emit_framed_check_breaker_pending` -> `ll_check_pending_breaker` path rather than early `state.pending` leave.
    def _tag_fn(x: object) -> object:
        return x

    def call_loop(fn, items: list[object], catch: bool) -> list[object]:
        out: list[object] = []
        try:
            for item in items:
                out.append(fn(item))
        except InterruptedError:
            if catch:
                out.append('caught')
                return out
            raise
        return out

    # Exercise `ll_enter_exception_handler` with `above > 0`, `__del__` finalizer on torn-down stack slot,
    # `traceback=True`, and `lasti=True` (via `finally` / nested `try`).
    finalized: list[int] = []

    class _Fin:
        def __init__(self, tag: int) -> None:
            self.tag = tag

        def __del__(self) -> None:
            finalized.append(self.tag)

    def _combine(a: _Fin, b: int) -> int:
        return a.tag + b

    def exc_pad_exercise(fn, fail: bool) -> tuple[int, str]:
        res = 0
        try:
            try:
                # Hold `_Fin(77)` on the operand stack while `fn(fail)` raises so `above > 0` closes it in the pad!
                res = _combine(_Fin(77), fn(fail))
            except ValueError as e:
                tb = e.__traceback__
                assert tb is not None and tb.tb_lineno > 0
                return res + 10, str(e)
            finally:
                res += 1
        except RuntimeError as e:
            return res + 100, str(e)
        return res, 'ok'

    def _maybe_fail(flag: bool) -> int:
        if flag:
            raise ValueError('boom')
        return 5

    # 1. Verify both `call_loop` and `exc_pad_exercise` relocate cleanly even under `[64 KiB .. 4 GiB)` mapped,
    #    and verify `ll_check_pending_breaker` and `ll_enter_exception_handler` are actually emitted!
    wide_low_map = ((0x0001_0000, 0x1_0000_0000),)
    with unittest.mock.patch.object(mirrewrite, '_read_proc_maps', return_value=wide_low_map):
        art_cb = compile_relocatable(
            call_loop.__code__,
            Inputs(
                tier=_OPT_TIER,
                profile=RecordedProfile(ProfileStore()),
                dicts=(call_loop.__globals__, builtins.__dict__),
                allow_instrumented=True,
            ),
            direct_entries=False,
            entry_mode='eval_frame',
        )
        assert art_cb.deopt_table is not None
        cb_helpers = {getattr(s, 'name', '') for s in art_cb.deopt_table.const_slots}
        assert 'll_check_pending_breaker' in cb_helpers, cb_helpers

        art_exc = compile_relocatable(
            exc_pad_exercise.__code__,
            Inputs(
                tier=_OPT_TIER,
                profile=RecordedProfile(ProfileStore()),
                dicts=(exc_pad_exercise.__globals__, builtins.__dict__),
                allow_instrumented=True,
            ),
            direct_entries=False,
            entry_mode='eval_frame',
        )
        exc_helpers = {getattr(s, 'name', '') for s in art_exc.patch_slots}
        assert 'll_enter_exception_handler' in exc_helpers, exc_helpers

        for target_fn, art in ((call_loop, art_cb), (exc_pad_exercise, art_exc)):
            loaded = materialize_artifact(
                art,
                target_fn.__code__,
                own_globals=target_fn.__globals__,
                own_builtins=builtins.__dict__,
                direct_entries=False,
                verify_epoch=False,
            )
            assert loaded.mem.size > 0

    # 2. Deterministically exercise all 3 `CheckBreaker` outcomes (`1` continue, `0` raise, `2` leave)
    #    and `ll_enter_exception_handler` under compiled execution.
    with hir_session():
        items = [f'x{k}' for k in range(12)]
        drive(call_loop, [(_tag_fn, items, True), (_tag_fn, items[:4], False)])
        drive(exc_pad_exercise, [(_maybe_fail, False), (_maybe_fail, True)])

        # `ll_enter_exception_handler`: verify `above > 0` finalizer ran, traceback line set, and `finally` ran.
        finalized.clear()
        assert exc_pad_exercise(_maybe_fail, False) == (83, 'ok')
        assert finalized == [77]
        finalized.clear()
        assert exc_pad_exercise(_maybe_fail, True) == (10, 'boom')
        assert finalized == [77]

        # Deterministic signal trigger: `partial(os.kill, pid)(SIGALRM)` is a C call that sets `eval_breaker`
        # without calling `PyErr_CheckSignals`, so compiled `call_loop`'s own `CheckBreaker` -> `hir_deopt_vm` ->
        # `ll_check_pending_breaker` is guaranteed to fire directly in `call_loop`'s frame!
        kill_self = functools.partial(os.kill, os.getpid())
        sig_items: list[object] = [0, 0, signal.SIGALRM, 0, 0]
        for mode in ('continue', 'raise', 'observe'):
            seen_codes: list[str] = []

            def _handler(signum: int, frame: object, _mode: str = mode, _seen: list[str] = seen_codes) -> None:
                _seen.append(getattr(getattr(frame, 'f_code', None), 'co_name', ''))
                if _mode == 'raise':
                    raise InterruptedError('sig')
                if _mode == 'observe' and hasattr(frame, 'f_locals'):
                    _ = frame.f_locals

            prev = signal.signal(signal.SIGALRM, _handler)
            try:
                out = call_loop(kill_self, sig_items, True)
                assert seen_codes == ['call_loop'], (mode, seen_codes, out)
                if mode == 'raise':
                    assert out == [None, None, 'caught'], (mode, out)
                else:
                    assert out == [None] * len(sig_items), (mode, out)
            finally:
                signal.signal(signal.SIGALRM, prev)


def test_deopt_vm_mat_func_and_closure_refcounts() -> None:
    """Direct unit test for `OP_MAT_FUNC` (with and without closure cells) and refcount stability."""

    arch = _native_arch()
    if arch is None:
        pytest.skip('native execution only on amd64/arm64')

    def _template_outer(a: int, b: int) -> types.FunctionType:
        return ta.cast(types.FunctionType, lambda x: x + a + b)

    lam_with_cells = _template_outer(10, 20)
    lam_code = lam_with_cells.__code__
    assert lam_with_cells.__closure__ is not None
    cell_a, cell_b = lam_with_cells.__closure__
    plain_code = (lambda x: x * 3).__code__

    vm_addr = _deopt_vm_addr()
    dt = DeoptTableBuilder()

    b = FunctionBuilder(
        'deopt_mat_func',
        ret=Ty.L,
        params=[(Ty.L, 'fobj'), (Ty.L, 'ca'), (Ty.L, 'cb')],
    )
    b.block('start')
    p_fobj, p_ca, p_cb = b.param('fobj'), b.param('ca'), b.param('cb')

    prog = dt.new_site()
    vfobj = prog.val(p_fobj)
    vca = prog.val(p_ca)
    vcb = prog.val(p_cb)

    t_plain = prog.mat_func(prog.const_addr(id(plain_code)), vfobj, [])
    t_closed = prog.mat_func(prog.const_addr(id(lam_code)), vfobj, [vca, vcb])
    t_tup = prog.mat_tuple([t_plain, t_closed])
    prog.xclose(t_plain)
    prog.xclose(t_closed)
    prog.ret(prog.sr_op(t_tup, SR_SUB_AS_OBJ_STEAL))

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

    fobj_id = id(_template_outer)
    ca_id = id(cell_a)
    cb_id = id(cell_b)

    res = _steal_pyobj(fn(fobj_id, ca_id, cb_id))
    assert isinstance(res, tuple) and len(res) == 2
    f_plain, f_closed = res
    assert callable(f_plain) and callable(f_closed)
    assert f_plain.__code__ is plain_code
    assert f_plain.__globals__ is _template_outer.__globals__
    assert f_plain.__closure__ is None
    assert f_plain(7) == 21
    assert f_closed.__code__ is lam_code
    assert f_closed.__globals__ is _template_outer.__globals__
    assert f_closed.__closure__ == (cell_a, cell_b)
    assert f_closed(5) == 35
    del res, f_plain, f_closed

    gc.collect()
    rc_before = (
        sys.getrefcount(_template_outer),
        sys.getrefcount(cell_a),
        sys.getrefcount(cell_b),
        sys.getrefcount(plain_code),
        sys.getrefcount(lam_code),
    )
    for _ in range(32):
        r2 = _steal_pyobj(fn(fobj_id, ca_id, cb_id))
        assert isinstance(r2, tuple)
        assert r2[0](2) == 6 and r2[1](3) == 33
        del r2
    gc.collect()
    rc_after = (
        sys.getrefcount(_template_outer),
        sys.getrefcount(cell_a),
        sys.getrefcount(cell_b),
        sys.getrefcount(plain_code),
        sys.getrefcount(lam_code),
    )
    assert rc_after == rc_before, (rc_before, rc_after)
