"""
Tests for `x.llpy2.cpy` (strictly layered CPython 3.15t glue & JIT intrinsics):
  1. `PyRef` affine ownership static rejection (double-steal, use-after-steal, conditional steal).
  2. Real `paal/_rt` port experiment from JSON ABI snapshot (`RawWords`, `MiniThreadCodeState` +
     `MiniActiveCodeGuard`, `PyRef`, 4-thread free-threaded stress).
  3. `paal/llpy` JIT parity via `CpyMirIntrinsicHook` (`paal.cpy.ops.*` MIR macros) + callsite `exact=`
     type-address folding -> `paal.cpy.pipeline.legalize` -> `CodeMemory` live execution.
  4. Free-threaded CPython 3.15t `.so` extension combining `Vec`, `HashMap`, `Arena`, affine `PyRef`,
     and real `thread_local` (`GOTTPOFF` + `DF_STATIC_TLS`) across 4 concurrent threads.
"""
import ctypes
import subprocess
import sys
import sysconfig
import typing as ta
from pathlib import Path

import pytest

from paal import _rt
from paal.cpy.ops import Decref
from paal.cpy.ops import Incref
from paal.cpy.ops import SrAsObjBorrow
from paal.cpy.ops import SrClose
from paal.cpy.ops import SrNew
from paal.cpy.pipeline import legalize
from paal.mir.backend import assemble as mir_assemble
from paal.mir.nodes import Const
from paal.symbols import SymbolTable
from paal.tools.c.targets import host_target

from ...cimport import CHeaderModule
from ...decls import acq_rel
from ...decls import acquire
from ...decls import addr_of
from ...decls import atomic_fetch_add
from ...decls import atomic_load
from ...decls import atomic_store
from ...decls import cast
from ...decls import cstr
from ...decls import extern_fn
from ...decls import fn
from ...decls import global_var
from ...decls import relaxed
from ...decls import release
from ...decls import thread_local
from ...driver import Llpy2Compiler
from ...errors import OwnershipError
from ...std import Arena
from ...std import HashMap
from ...std import Vec
from ...types import Array
from ...types import Atomic
from ...types import Ptr
from ...types import Ref
from ...types import bool_
from ...types import i32
from ...types import i64
from ...types import struct
from ...types import u64
from ...types import void
from .. import CPYTHON_GLUE_FUNCTIONS
from .. import CPYTHON_GLUE_MACROS
from .. import CPYTHON_GLUE_STRUCTS
from .. import CpyMirIntrinsicHook
from .. import Py_DecRef
from .. import PyErr_SetString
from .. import PyExc_IndexError
from .. import PyExc_ValueError
from .. import PyExtensionCompiler
from .. import PyLong_FromLongLong
from .. import PyObj
from .. import PyRef
from .. import cpy_decref
from .. import cpy_incref
from .. import cpy_sr_as_obj_borrow
from .. import cpy_sr_close
from .. import cpy_sr_new
from .. import probe_cpython_header
from .. import pyclass
from .. import pyfunc
from .. import pymethod
from .. import pyprop


##
# Test 1: `PyRef` affine ownership static checks (`OwnershipError`).


@fn(export=False)
def _bad_pyref_double_steal(x: i64) -> PyObj:
    with PyRef(PyLong_FromLongLong(x)) as r:
        first = r.steal()
        second = r.steal()
        return second if cast(u64, first) == 0 else first


@fn(export=False)
def _bad_pyref_use_after_steal(x: i64) -> u64:
    with PyRef(PyLong_FromLongLong(x)) as r:
        _ = r.steal()
        return cast(u64, r.ptr)


@fn(export=False)
def _bad_pyref_conditional_steal(x: i64, cond: bool_) -> PyObj:
    with PyRef(PyLong_FromLongLong(x)) as r:
        if cond:
            _ = r.steal()
        return r.steal()


def test_pyref_affine_ownership_errors() -> None:
    compiler = Llpy2Compiler(check_ownership=True)

    with pytest.raises(OwnershipError, match='consumed'):
        compiler.build_sema(module_name='pyref_check', structs=(PyRef,), functions=(_bad_pyref_double_steal,))

    with pytest.raises(OwnershipError, match='moved/consumed'):
        compiler.build_sema(module_name='pyref_check', structs=(PyRef,), functions=(_bad_pyref_use_after_steal,))

    with pytest.raises(OwnershipError, match='conditionally moved'):
        compiler.build_sema(module_name='pyref_check', structs=(PyRef,), functions=(_bad_pyref_conditional_steal,))


##
# Test 2: Real `paal/_rt` port experiment strictly via `x.llpy2.cpy` (`RawWords` + `ActiveCodeGuard` + `PyRef`!).


c_calloc = extern_fn('calloc', (u64, u64), Ptr[void])
c_free = extern_fn('free', (Ptr[void],), void)


@pyclass(doc='Pure-llpy2 port of paal._rt.RawWords (non-GC C-calloc fixed-address u64 buffer).')
class RawWords:
    _buf: Ptr[Atomic[u64]]
    _nwords: i64

    def __init__(self: Ref[RawWords], nwords: i64) -> void:
        if nwords < 0:
            PyErr_SetString(PyExc_ValueError, cstr('nwords must be >= 0'))
            return
        self._nwords = nwords
        if nwords > 0:
            self._buf = cast(Ptr[Atomic[u64]], c_calloc(u64(nwords), 8))
        else:
            self._buf = cast(Ptr[Atomic[u64]], 0)

    def __del__(self: Ref[RawWords]) -> void:
        if cast(u64, self._buf) != 0:
            c_free(cast(Ptr[void], self._buf))
            self._buf = cast(Ptr[Atomic[u64]], 0)
            self._nwords = 0

    @pyprop(name='addr', doc='Base address as an integer.')
    def get_addr(self: Ref[RawWords]) -> u64:
        return cast(u64, self._buf)

    @pyprop(name='nwords', doc='Number of 64-bit words.')
    def get_nwords(self: Ref[RawWords]) -> i64:
        return self._nwords

    @pymethod(doc='Relaxed-atomic 64-bit store at index.')
    def write_u64(self: Ref[RawWords], idx: i64, val: u64) -> void:
        if idx < 0 or idx >= self._nwords or cast(u64, self._buf) == 0:
            PyErr_SetString(PyExc_IndexError, cstr('RawWords index out of range'))
            return
        atomic_store(addr_of(self._buf[idx]), val, relaxed)

    @pymethod(doc='Relaxed-atomic 64-bit load at index.')
    def read_u64(self: Ref[RawWords], idx: i64) -> u64:
        if idx < 0 or idx >= self._nwords or cast(u64, self._buf) == 0:
            PyErr_SetString(PyExc_IndexError, cstr('RawWords index out of range'))
            return 0
        return atomic_load(addr_of(self._buf[idx]), relaxed)


@pyfunc(doc='Relaxed-atomic 64-bit load from a raw memory address.')
def atomic_read_u64(addr: u64) -> u64:
    p = cast(Ptr[Atomic[u64]], addr)
    return atomic_load(p, relaxed)


@pyfunc(doc='Relaxed-atomic 64-bit store to a raw memory address.')
def atomic_write_u64(addr: u64, val: u64) -> void:
    p = cast(Ptr[Atomic[u64]], addr)
    atomic_store(p, val, relaxed)


@struct(align=64)
class MiniThreadCodeState:
    depth: Atomic[u64]
    total_enters: Atomic[u64]
    slots: Array[u64, ta.Literal[16]]


@struct
class MiniActiveCodeGuard:
    tcs: Ref[MiniThreadCodeState]
    prev_depth: u64
    entry: u64

    def __enter__(self: Ref[MiniActiveCodeGuard]) -> void:
        d = atomic_load(addr_of(self.tcs.depth), relaxed)
        self.prev_depth = d
        if d < 16:
            self.tcs.slots[d] = self.entry
        atomic_store(addr_of(self.tcs.depth), d + 1, release)
        atomic_fetch_add(addr_of(self.tcs.total_enters), 1, relaxed)

    def __exit__(self: Ref[MiniActiveCodeGuard], *exc: object) -> void:
        atomic_store(addr_of(self.tcs.depth), self.prev_depth, release)


g_tcs_table = global_var('g_tcs_table', Array[MiniThreadCodeState, ta.Literal[16]])
ext_counter = global_var('ext_counter', Atomic[u64], init=0)


@pyfunc(doc='Enter a guarded code section using per-thread MiniThreadCodeState + RAII ActiveCodeGuard.')
def rt_enter_code_and_sum(tid: i64, entry: u64, n: i64) -> u64:
    with MiniActiveCodeGuard(addr_of(g_tcs_table[tid]), 0, entry):
        depth_inside = atomic_load(addr_of(g_tcs_table[tid].depth), acquire)
        acc: u64 = depth_inside * 1000
        for i in range(n):
            acc += u64(i)
        return acc


@pyfunc(doc='Query thread MiniThreadCodeState depth (must return 0 outside guard) and total enters.')
def rt_tcs_stats(tid: i64) -> u64:
    d = atomic_load(addr_of(g_tcs_table[tid].depth), acquire)
    tot = atomic_load(addr_of(g_tcs_table[tid].total_enters), acquire)
    return (d << 32) | (tot & 0xFFFFFFFF)


@pyfunc(doc='Test pure-llpy2 owned PyRef RAII guard (auto-Py_DecRef on error, steal on success).')
def pyref_guarded_int(x: i64, should_fail: bool_) -> PyObj:
    with PyRef(PyLong_FromLongLong(x)) as ref:
        if should_fail:
            PyErr_SetString(PyExc_ValueError, cstr('intentional failure after allocating PyLong'))
            return cast(PyObj, 0)
        return ref.steal()


@pyfunc(doc='Atomically increment shared counter.')
def py_atomic_add(delta: u64) -> u64:
    return atomic_fetch_add(addr_of(ext_counter), delta, acq_rel) + delta


@pyfunc(doc='Return True iff n is even.')
def py_is_even(n: i64) -> bool_:
    return (n & 1) == 0


def test_llpy2_rt_port_rawwords_reclaim_and_pyref_extension(tmp_path: Path) -> None:
    live_py = probe_cpython_header()
    py_snap = CHeaderModule.from_json(live_py.to_json(
        structs=CPYTHON_GLUE_STRUCTS,
        functions=CPYTHON_GLUE_FUNCTIONS,
        constants=CPYTHON_GLUE_MACROS,
    ))

    ext_compiler = PyExtensionCompiler()
    _, linked = ext_compiler.build_extension(
        py_module_name='llpy2_rt_proto',
        py_header=py_snap,
        structs=(MiniThreadCodeState, MiniActiveCodeGuard),
        py_classes=(RawWords,),
        globals_=(g_tcs_table, ext_counter),
        externs=(c_calloc, c_free, PyErr_SetString, PyLong_FromLongLong, Py_DecRef),
        functions=(
            atomic_read_u64,
            atomic_write_u64,
            rt_enter_code_and_sum,
            rt_tcs_stats,
            pyref_guarded_int,
            py_atomic_add,
            py_is_even,
        ),
        module_doc='Pure-llpy2 prototype of paal._rt (RawWords + ActiveCodeGuard + PyRef, zero C codegen!).',
    )

    ext_suffix = sysconfig.get_config_var('EXT_SUFFIX') or '.so'
    so_path = tmp_path / f'llpy2_rt_proto{ext_suffix}'
    so_path.write_bytes(linked.data)

    probe_script = f"""
import sys, threading
sys.path.insert(0, {str(tmp_path)!r})

gil_before = sys._is_gil_enabled() if hasattr(sys, '_is_gil_enabled') else True
import llpy2_rt_proto as m
gil_after = sys._is_gil_enabled() if hasattr(sys, '_is_gil_enabled') else True
assert gil_before == gil_after, f'GIL toggled on import: {{gil_before}} -> {{gil_after}}'

rw = m.RawWords(8)
assert rw.nwords == 8
assert rw.addr != 0
rw.write_u64(3, 0xCAFEBABE12345678)
assert rw.read_u64(3) == 0xCAFEBABE12345678
assert m.atomic_read_u64(rw.addr + 3 * 8) == 0xCAFEBABE12345678
m.atomic_write_u64(rw.addr + 1 * 8, 999)
assert rw.read_u64(1) == 999

for bad_call, exc in (
    (lambda: m.RawWords(-1), ValueError),
    (lambda: m.RawWords(), TypeError),
    (lambda: rw.read_u64(-1), IndexError),
    (lambda: rw.read_u64(8), IndexError),
    (lambda: rw.write_u64(8, 1), IndexError),
):
    try:
        bad_call()
        raise AssertionError(f'expected {{exc.__name__}}')
    except exc:
        pass

for _ in range(500):
    tmp = m.RawWords(64)
    tmp.write_u64(0, 42)
    assert tmp.read_u64(0) == 42
    del tmp

assert m.pyref_guarded_int(77, False) == 77
for _ in range(200):
    try:
        m.pyref_guarded_int(999999999999, True)
        raise AssertionError('expected ValueError')
    except ValueError:
        pass

assert m.py_is_even(42) is True
assert m.py_is_even(7) is False

errors = []
def worker(tid):
    try:
        for i in range(10_000):
            m.py_atomic_add(1)
            rw.write_u64(tid, i)
            assert rw.read_u64(tid) == i
        for _ in range(50):
            assert m.rt_enter_code_and_sum(tid, 0x1000 + tid, 5) == 1000 + 10
        stats = m.rt_tcs_stats(tid)
        assert (stats >> 32) == 0, f'leaked ActiveCodeGuard depth: {{stats >> 32}}'
        assert (stats & 0xFFFFFFFF) == 50, f'unexpected TCS enter count: {{stats & 0xFFFFFFFF}}'
    except BaseException as e:
        errors.append(e)

threads = [threading.Thread(target=worker, args=(tid,)) for tid in range(4)]
for t in threads:
    t.start()
for t in threads:
    t.join()

assert not errors, f'thread errors: {{errors}}'
assert m.py_atomic_add(0) == 40_000
del rw
print('RT_OK', gil_after)
"""
    proc = subprocess.run([sys.executable, '-c', probe_script], check=False, capture_output=True, text=True)
    assert proc.returncode == 0, f'rt extension subprocess failed:\nSTDOUT:\n{proc.stdout}\nSTDERR:\n{proc.stderr}'
    assert 'RT_OK' in proc.stdout


##
# Test 3: `paal/llpy` JIT parity via `CpyMirIntrinsicHook` + `exact=` static-type folding!


@struct
class PyObjHeader:
    ob_tid: u64
    ob_flags: i32
    ob_ref_local: i32
    ob_ref_shared: i64
    ob_type: u64


@fn(export=True)
def jit_list_type_and_sr_roundtrip(obj: Ref[PyObjHeader], expected_tp: u64, tid: u64) -> i64:
    is_match: i64 = 1 if obj.ob_type == expected_tp else 0
    raw = cast(PyObj, obj)
    cpy_incref(raw, tid)
    sr = cpy_sr_new(raw, tid)
    borrowed = cpy_sr_as_obj_borrow(sr)
    cpy_sr_close(sr, tid)
    cpy_decref(raw, tid)
    if cast(u64, borrowed) == cast(u64, obj):
        return is_match + 10
    return 0


def test_cpy_mir_intrinsics_and_exact_type_specialization() -> None:
    import x.llpy2 as core  # noqa: PLC0415

    assert not hasattr(core, 'CpyMirIntrinsicHook')

    hook = CpyMirIntrinsicHook()
    compiler = Llpy2Compiler()
    list_tp_addr = id(list)

    mir_fn = compiler.compile_to_mir_fast(
        jit_list_type_and_sr_roundtrip,
        structs=(PyObjHeader,),
        hooks=(hook,),
        exact={'obj': list_tp_addr},
    )

    all_insts = [inst for blk in mir_fn.blocks for inst in blk.insts]
    assert any(isinstance(i, Incref) for i in all_insts)
    assert any(isinstance(i, Decref) for i in all_insts)
    assert any(isinstance(i, SrNew) for i in all_insts)
    assert any(isinstance(i, SrAsObjBorrow) for i in all_insts)
    assert any(isinstance(i, SrClose) for i in all_insts)
    has_exact_const = any(
        isinstance(getattr(inst, fld, None), Const) and getattr(inst, fld).value == list_tp_addr
        for inst in all_insts
        for fld in ('lhs', 'rhs', 'src', 'val')
    )
    assert has_exact_const, 'expected exact= static-type specialization to fold obj.ob_type to Const(id(list))'

    arch = host_target().arch.value
    syms = SymbolTable(_rt.get_helper_addrs())
    legal_fn = legalize(mir_fn, syms)
    code_bytes = mir_assemble(legal_fn, arch=arch)

    mem = _rt.CodeMemory(len(code_bytes))
    mem.write(0, code_bytes)
    mem.make_executable()
    c_fn = ctypes.CFUNCTYPE(ctypes.c_int64, ctypes.c_uint64, ctypes.c_uint64, ctypes.c_uint64)(mem.addr)

    sample = [1, 2, 3]
    rc_before = sys.getrefcount(sample)
    tid = ctypes.c_uint64.from_address(id(sample) + _rt.get_object_layout()['ob_tid_offset']).value
    assert c_fn(id(sample), list_tp_addr, tid) == 11
    assert c_fn(id(sample), id(dict), tid) == 10
    assert sys.getrefcount(sample) == rc_before


##
# Test 4: Live free-threaded `.so` extension with `Vec`, `HashMap`, `Arena`, `PyRef`, AND `thread_local`!


_ext_tls_hits = thread_local('_ext_tls_hits', i64, init=0)


@pyfunc(doc='Bump per-thread Initial-Exec TLS counter inside a dlopen()-ed free-threaded .so!')
def tls_bump(delta: i64) -> i64:
    global _ext_tls_hits
    _ext_tls_hits += delta
    return _ext_tls_hits


@pyfunc(doc='Run Vec + HashMap + Arena inside a free-threaded CPython 3.15t .so extension!')
def ext_containers_sum(n: i64) -> i64:
    total: i64 = 0
    with Vec[i64].new() as v:
        with HashMap[i64, i64].new(16) as hm:
            for i in range(n):
                v.push(i + 1)
                hm.put(i, (i + 1) * 2)
            with Arena.new(4096) as a:
                sl = a.alloc_slice(i64, n)
                for i in range(n):
                    sl.set(i, v.get(i) + hm.get_or(i, 0))
                for i in range(sl.len()):
                    total += sl.get(i)
    return total


@pyfunc(doc='Return a PyLong safely guarded by affine PyRef.')
def ext_safe_int(x: i64, fail: bool_) -> PyObj:
    with PyRef(PyLong_FromLongLong(x)) as ref:
        if fail:
            PyErr_SetString(PyExc_ValueError, cstr('failed cleanly'))
            return cast(PyObj, 0)
        return ref.steal()


def test_cpy_extension_with_real_tls_and_std_containers(tmp_path: Path) -> None:
    live_py = probe_cpython_header()
    py_snap = CHeaderModule.from_json(live_py.to_json(
        structs=CPYTHON_GLUE_STRUCTS,
        functions=CPYTHON_GLUE_FUNCTIONS,
        constants=CPYTHON_GLUE_MACROS,
    ))

    ext_compiler = PyExtensionCompiler()
    _, linked = ext_compiler.build_extension(
        py_module_name='llpy2_tls_std_ext',
        py_header=py_snap,
        globals_=(_ext_tls_hits,),
        externs=(PyErr_SetString, PyLong_FromLongLong, Py_DecRef),
        functions=(tls_bump, ext_containers_sum, ext_safe_int),
        module_doc='Live 3.15t .so proving real GOTTPOFF thread_local + generic Vec/HashMap/Arena + affine PyRef.',
    )

    ext_suffix = sysconfig.get_config_var('EXT_SUFFIX') or '.so'
    so_path = tmp_path / f'llpy2_tls_std_ext{ext_suffix}'
    so_path.write_bytes(linked.data)

    probe_script = f"""
import sys, threading
sys.path.insert(0, {str(tmp_path)!r})

gil_before = sys._is_gil_enabled() if hasattr(sys, '_is_gil_enabled') else True
import llpy2_tls_std_ext as m
gil_after = sys._is_gil_enabled() if hasattr(sys, '_is_gil_enabled') else True
assert gil_before == gil_after

assert m.ext_containers_sum(10) == 165
assert m.ext_safe_int(1234, False) == 1234
try:
    m.ext_safe_int(999, True)
    raise AssertionError('expected ValueError')
except ValueError:
    pass

results = [0, 0, 0, 0]
errors = []

def worker(tid):
    try:
        step = tid + 1
        last = 0
        for _ in range(1000):
            last = m.tls_bump(step)
            assert m.ext_containers_sum(8) == 3 * 36
        results[tid] = last
    except BaseException as exc:
        errors.append(exc)

threads = [threading.Thread(target=worker, args=(tid,)) for tid in range(4)]
for t in threads:
    t.start()
for t in threads:
    t.join()

assert not errors, f'worker errors: {{errors}}'
assert results == [1000, 2000, 3000, 4000], f'TLS isolation failed: {{results}}'
assert m.tls_bump(7) == 7
print('TLS_STD_EXT_OK')
"""
    proc = subprocess.run([sys.executable, '-c', probe_script], check=False, capture_output=True, text=True)
    assert proc.returncode == 0, f'extension subprocess failed:\nSTDOUT:\n{proc.stdout}\nSTDERR:\n{proc.stderr}'
    assert 'TLS_STD_EXT_OK' in proc.stdout
