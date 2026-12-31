"""
Three end-to-end Path A proving grounds:
  1. Go-like standalone native ELF64 binary (zero CPython VM!): `Arena` + `Vec[T]` + `HashMap[K, V]` + `Slice[T]` +
     generics + `match` + atomics, verified bit-for-bit against `Llpy2Simulator`.
  2. `paal/llpy` JIT parity via `CpyMirIntrinsicHook` (`paal.cpy.ops.*` MIR macros) + callsite `exact=` type-address
     folding -> `paal.cpy.pipeline.legalize` -> `CodeMemory` live execution with exact refcounts.
  3. Free-threaded CPython 3.15t `.so` extension combining `Vec[u64]`, `HashMap[u64, i64]`, `Arena`, affine `PyRef`,
     AND real `thread_local` (`GOTTPOFF` + `DF_STATIC_TLS` via `pic=True`) across 4 concurrent threads!
"""
import ctypes
import subprocess
import sys
import sysconfig
from pathlib import Path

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
from paal.tools.c.probe import HostToolchainProber
from paal.tools.c.targets import host_target

from ..backends import Llpy2Simulator
from ..cimport import CHeaderModule
from ..cpy import CPYTHON_GLUE_FUNCTIONS
from ..cpy import CPYTHON_GLUE_MACROS
from ..cpy import CPYTHON_GLUE_STRUCTS
from ..cpy import CpyMirIntrinsicHook
from ..cpy import Py_DecRef
from ..cpy import PyErr_SetString
from ..cpy import PyExc_ValueError
from ..cpy import PyExtensionCompiler
from ..cpy import PyLong_FromLongLong
from ..cpy import PyObj
from ..cpy import PyRef
from ..cpy import cpy_decref
from ..cpy import cpy_incref
from ..cpy import cpy_sr_as_obj_borrow
from ..cpy import cpy_sr_close
from ..cpy import cpy_sr_new
from ..cpy import probe_cpython_header
from ..cpy import pyfunc
from ..decls import acq_rel
from ..decls import addr_of
from ..decls import atomic_fetch_add
from ..decls import atomic_load
from ..decls import cast
from ..decls import cstr
from ..decls import extern_fn
from ..decls import fn
from ..decls import global_var
from ..decls import relaxed
from ..decls import thread_local
from ..driver import Llpy2Compiler
from ..std import Arena
from ..std import HashMap
from ..std import Slice
from ..std import Vec
from ..types import Atomic
from ..types import ConstPtr
from ..types import Ptr
from ..types import Ref
from ..types import bool_
from ..types import c_char
from ..types import i32
from ..types import i64
from ..types import struct
from ..types import u64


##
# Proving Ground 1: Go-like standalone native ELF64 binary (zero CPython!).


_c_printf = extern_fn('printf', (ConstPtr[c_char],), i32, vararg=True)


@struct
class GraphNode:
    node_id: u64
    weight: i64
    next_node: Ptr[GraphNode]


@fn(export=False)
def _dot_slice(xs: Slice[i64], ys: Slice[i64]) -> i64:
    n: i64 = xs.len() if xs.len() < ys.len() else ys.len()
    acc: i64 = 0
    for i in range(n):
        acc += xs.get(i) * ys.get(i)
    return acc


@fn(export=False)
def _classify_bucket(v: i64) -> i64:
    match v:
        case 0 | 1:
            return 10
        case 2 | 3:
            return 20
        case _:
            return 30


_g_work_done = global_var('_g_work_done', Atomic[u64], init=0)


@fn(export=True, name='compute_workload')
def compute_workload() -> i64:
    total: i64 = 0

    # Lexical Arena holding a linked chain of `GraphNode`s + two `Slice[i64]` vectors (O(1) bulk free!).
    with Arena.new(8192) as arena:
        head: Ptr[GraphNode] = cast(Ptr[GraphNode], 0)
        for i in range(1, 11):
            node = arena.alloc(GraphNode)
            node.node_id = u64(i)
            node.weight = i * 3 + _classify_bucket(i % 5)
            node.next_node = head
            head = cast(Ptr[GraphNode], node)

        cur: Ptr[GraphNode] = head
        while cast(u64, cur) != 0:
            total += cur.deref.weight
            cur = cur.deref.next_node

        xs = arena.alloc_slice(i64, 6)
        ys = arena.alloc_slice(i64, 6)
        for i in range(6):
            xs.set(i, i + 1)
            ys.set(i, (i + 1) * 2)
        total += _dot_slice(xs, ys)

    # Generic `Vec[i64]` + `HashMap[u64, i64]` histogram!
    with Vec[i64].new() as items:
        with HashMap[u64, i64].new(16) as freq:
            for i in range(30):
                key: u64 = u64(i % 7)
                prev: i64 = freq.get_or(key, 0)
                freq.put(key, prev + 1)
                items.push(prev + 1)

            for k in range(7):
                total += freq.get_or(u64(k), 0) * (k + 1)

            for j in range(items.len()):
                total += items.get(j)

    atomic_fetch_add(addr_of(_g_work_done), 1, acq_rel)
    return total


@fn(export=True, name='main')
def standalone_main() -> i32:
    ans: i64 = compute_workload()
    done: u64 = atomic_load(addr_of(_g_work_done), relaxed)
    _c_printf(cstr('ANS=%lld DONE=%llu\n'), ans, done)
    return 0


def test_standalone_go_like_native_binary(tmp_path: Path) -> None:
    # 1. Compute reference result in pure-Python Simulator.
    sim = Llpy2Simulator(
        structs=(GraphNode,),
        globals_=(_g_work_done,),
        functions=(compute_workload,),
    )
    expected = sim.call(compute_workload)
    assert expected > 0

    # 2. Build & link standalone ELF64 native binary (zero CPython!).
    bundle = HostToolchainProber().probe()
    compiler = Llpy2Compiler()
    _, linked = compiler.build_executable(
        module_name='llpy2_standalone_app',
        bundle=bundle,
        structs=(GraphNode,),
        globals_=(_g_work_done,),
        functions=(compute_workload, standalone_main),
    )

    exe = tmp_path / 'llpy2_standalone_app'
    exe.write_bytes(linked.data)
    exe.chmod(0o700)
    proc = subprocess.run([str(exe)], check=False, capture_output=True, text=True)
    assert proc.returncode == 0, f'standalone binary failed: {proc.stderr}'
    assert proc.stdout.strip() == f'ANS={expected} DONE=1'


##
# Proving Ground 2: `paal/llpy` JIT parity via `CpyMirIntrinsicHook` + `exact=` static-type folding!


@struct
class PyObjHeader:
    ob_tid: u64
    ob_flags: i32
    ob_ref_local: i32
    ob_ref_shared: i64
    ob_type: u64


@fn(export=True)
def jit_list_type_and_sr_roundtrip(obj: Ref[PyObjHeader], expected_tp: u64, tid: u64) -> i64:
    # `obj.ob_type` folds directly to `Const(id(list))` when compiled with `exact={'obj': id(list)}`!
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
    # Confirm core `x.llpy2` itself still does NOT import `paal.cpy`!
    import x.llpy2 as core  # noqa: PLC0415

    assert not hasattr(core, 'CpyMirIntrinsicHook')

    hook = CpyMirIntrinsicHook()
    compiler = Llpy2Compiler()
    list_tp_addr = id(list)

    # Compile with `exact={'obj': id(list)}` and `CpyMirIntrinsicHook`!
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
    # Verify `exact={'obj': id(list)}` folded `obj.ob_type` into a `Const(list_tp_addr)` operand!
    has_exact_const = any(
        isinstance(getattr(inst, fld, None), Const) and getattr(inst, fld).value == list_tp_addr
        for inst in all_insts
        for fld in ('lhs', 'rhs', 'src', 'val')
    )
    assert has_exact_const, 'expected exact= static-type specialization to fold obj.ob_type to Const(id(list))'

    # Legalize CPython MIR macros, assemble into `CodeMemory`, and run live on a real CPython list!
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
# Proving Ground 3: Live free-threaded `.so` extension with `Vec`, `HashMap`, `Arena`, `PyRef`, AND `thread_local`!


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

# 1. Generic Vec + HashMap + Arena inside the .so: sum_{{i=0..9}} ((i+1) + 2*(i+1)) = 3 * 55 = 165
assert m.ext_containers_sum(10) == 165
assert m.ext_safe_int(1234, False) == 1234
try:
    m.ext_safe_int(999, True)
    raise AssertionError('expected ValueError')
except ValueError:
    pass

# 2. Real per-thread `thread_local` (`GOTTPOFF` + `DF_STATIC_TLS`) across 4 concurrent free-threaded workers!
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
assert m.tls_bump(7) == 7  # main thread has its own independent TLS slot!
print('TLS_STD_EXT_OK')
"""
    proc = subprocess.run([sys.executable, '-c', probe_script], check=False, capture_output=True, text=True)
    assert proc.returncode == 0, f'extension subprocess failed:\nSTDOUT:\n{proc.stdout}\nSTDERR:\n{proc.stderr}'
    assert 'TLS_STD_EXT_OK' in proc.stdout
