"""
End-to-end tests for `x.llpy2` (strictly CPython-agnostic core) and `x.llpy2.cpy` (layered CPython 3.15t glue):
  1. Strict architectural layering (`x.llpy2` core has zero CPython knowledge).
  2. 4-way differential execution: Pure-Python ABI Simulator (`Llpy2Simulator`, incl. bounds/NULL/use-after-scope
     safety checks + bit-level type punning) vs AOT ELF64 executable (`@struct(align=64)`, methods, `Ref[T]`,
     `Array[T, Literal[N]]`, `Atomic[T]`, `with` RAII, `match`, `thread_local`, `spec=`).
  3. Direct AST -> `paal.mir` fast-path (`Llpy2MirFastLowerer`): parity with `paal.tools.c.ir -> MIR` & Simulator,
     `unlikely()` -> `cold=True` block layout, `emit_inline`, and compile-time benchmark.
  4. Build-time JSON ABI snapshots + live C header introspection (`CHeaderImporter` + `to_json`/`from_json` + `.pyi`).
  5. Real `paal/_rt` port experiment strictly via `x.llpy2.cpy` (from JSON snapshot, zero C codegen!):
     `@cpy.pyclass` `RawWords` (`calloc`/`free`/properties/methods/`ValueError`/`IndexError`), `MiniThreadCodeState` +
     `MiniActiveCodeGuard` (`with` RAII + `thread_local`), `PyRef` owned RAII, and 4-thread free-threaded stress!
"""
import ast
import ctypes
import subprocess
import sys
import sysconfig
import time
import typing as ta
from pathlib import Path

import pytest

from paal import _rt
from paal.mir.backend import assemble as mir_assemble
from paal.mir.builder import FunctionBuilder
from paal.mir.nodes import Ty
from paal.tools.c.ir import format_module
from paal.tools.c.probe import HostToolchainProber
from paal.tools.c.targets import host_target

from ..cimport import CHeaderImporter
from ..cimport import CHeaderModule
from ..cpy import CPYTHON_GLUE_FUNCTIONS
from ..cpy import CPYTHON_GLUE_MACROS
from ..cpy import CPYTHON_GLUE_STRUCTS
from ..cpy import Py_DecRef
from ..cpy import PyErr_SetString
from ..cpy import PyExc_IndexError
from ..cpy import PyExc_ValueError
from ..cpy import PyExtensionCompiler
from ..cpy import PyLong_FromLongLong
from ..cpy import PyObj
from ..cpy import PyRef
from ..cpy import probe_cpython_header
from ..cpy import pyclass
from ..cpy import pyfunc
from ..cpy import pymethod
from ..cpy import pyprop
from ..decls import acq_rel
from ..decls import acquire
from ..decls import addr_of
from ..decls import alignof
from ..decls import atomic_cas
from ..decls import atomic_fetch_add
from ..decls import atomic_load
from ..decls import atomic_store
from ..decls import cast
from ..decls import cstr
from ..decls import extern_fn
from ..decls import fn
from ..decls import global_var
from ..decls import offsetof
from ..decls import relaxed
from ..decls import release
from ..decls import sizeof
from ..decls import thread_local
from ..decls import unlikely
from ..decls import zero_init
from ..driver import Llpy2Compiler
from ..mir_backend import IrToMirEmitter
from ..mir_fast import Llpy2MirFastLowerer
from ..sim import Llpy2Simulator
from ..sim import SimMemoryError
from ..types import Array
from ..types import Atomic
from ..types import Ptr
from ..types import Ref
from ..types import bool_
from ..types import i32
from ..types import i64
from ..types import struct
from ..types import u8
from ..types import u64
from ..types import void


##
# Test 1: Strict layering invariant (core `x.llpy2` has zero CPython API knowledge).


def test_llpy2_core_is_cpython_free() -> None:
    import x.llpy2 as core  # noqa: PLC0415

    for forbidden in ('PyObj', 'PyRef', 'pyfunc', 'pyclass', 'PyExtensionGlueBuilder', 'CPYTHON_GLUE_MACROS'):
        assert not hasattr(core, forbidden), f'core x.llpy2 leaked CPython symbol {forbidden!r}'
    assert not hasattr(Llpy2Compiler, 'build_py_extension')


##
# Test 2: AOT + Pure-Python ABI Simulator 4-way differential & memory-safety checks.


@struct(align=64)
class CounterBox:
    tag: i32
    slots: Array[u64, ta.Literal[4]]
    total: Atomic[u64]

    def bump(self: Ref[CounterBox], idx: i64, delta: u64) -> u64:
        self.slots[idx] += delta
        return atomic_fetch_add(addr_of(self.total), delta, acq_rel)


@struct
class DepthGuard:
    depth_ptr: Ptr[i64]
    log_ptr: Ptr[i64]
    delta: i64

    def __enter__(self: Ref[DepthGuard]) -> void:
        self.depth_ptr.deref += 1
        self.log_ptr.deref += self.delta

    def __exit__(self: Ref[DepthGuard], *exc: object) -> void:
        self.depth_ptr.deref -= 1
        self.log_ptr.deref += self.delta * 10


g_hits = global_var('g_hits', Atomic[u64], init=0)
tls_tag = thread_local('tls_tag', i64, init=17)


@fn(export=False)
def _raii_early_return(depth_p: Ptr[i64], log_p: Ptr[i64], take_early: bool_) -> i64:
    with DepthGuard(depth_p, log_p, 3):
        if take_early:
            return depth_p.deref
        log_p.deref += 100
    return depth_p.deref


@fn(export=False)
def _raii_loop_break(depth_p: Ptr[i64], log_p: Ptr[i64]) -> i64:
    acc: i64 = 0
    for i in range(6):
        with DepthGuard(depth_p, log_p, 1):
            acc += i
            if i == 3:
                break
    return acc


@fn(export=False)
def _match_classify(x: i64) -> i64:
    match x:
        case 1 | 2:
            return 10
        case 10:
            return 200
        case _:
            return -1


@fn(export=False)
def _specialized_compute(x: i64, fast_path: bool_, scale: i64) -> i64:
    if fast_path:
        return x * scale + 5
    return x * 999999 + 123456


@fn(export=True, name='main')
def aot_main() -> i32:
    global tls_tag

    if alignof(CounterBox) != 64:
        return 1
    if sizeof(CounterBox) != 64:
        return 2
    if offsetof(CounterBox, 'slots') != 8:
        return 3

    box: CounterBox = zero_init(CounterBox)
    box.tag = 7
    # Byte-level ABI type punning: little-endian low byte of `box.tag` (offset 0) must equal 7!
    raw_bytes = cast(Ptr[u8], addr_of(box))
    if raw_bytes[0] != 7:
        return 18

    prev0 = box.bump(0, 10)
    prev1 = box.bump(2, 25)
    if prev0 != 0 or prev1 != 10:
        return 4
    if box.slots[0] != 10 or box.slots[2] != 25:
        return 5
    if atomic_load(addr_of(box.total), acquire) != 35:
        return 6
    expected: u64 = 35
    if not atomic_cas(addr_of(box.total), addr_of(expected), 100, acq_rel, acquire):
        return 7
    if atomic_load(addr_of(box.total), relaxed) != 100:
        return 8

    depth: i64 = 0
    log: i64 = 0
    seen_early = _raii_early_return(addr_of(depth), addr_of(log), True)
    if seen_early != 1 or depth != 0 or log != 33:
        return 9
    seen_fall = _raii_early_return(addr_of(depth), addr_of(log), False)
    if seen_fall != 0 or depth != 0 or log != 33 + 133:
        return 10

    log2: i64 = 0
    acc = _raii_loop_break(addr_of(depth), addr_of(log2))
    if acc != 6 or depth != 0 or log2 != 44:
        return 11

    if _match_classify(1) != 10 or _match_classify(2) != 10:
        return 12
    if _match_classify(10) != 200 or _match_classify(99) != -1:
        return 13

    if _specialized_compute(12) != 41:
        return 14

    old_h = atomic_fetch_add(addr_of(g_hits), 5, acq_rel)
    if old_h != 0 or atomic_load(addr_of(g_hits), acquire) != 5:
        return 15
    if tls_tag != 17:
        return 16
    tls_tag = 42
    if tls_tag != 42:
        return 17

    return 0


@fn(export=False)
def _bad_null_deref() -> i64:
    p: Ptr[i64] = cast(Ptr[i64], 0)
    return p.deref


@fn(export=False)
def _bad_oob_array() -> u64:
    box: CounterBox = zero_init(CounterBox)
    return box.slots[4]


@fn(export=False)
def _escape_stack_ptr() -> Ptr[i64]:
    local_v: i64 = 123
    return addr_of(local_v)


@fn(export=False)
def _bad_use_after_scope() -> i64:
    p = _escape_stack_ptr()
    return p.deref


def test_llpy2_aot_and_simulator_differential_with_safety(tmp_path: Path) -> None:
    specs = {'_specialized_compute': {'fast_path': True, 'scale': 3}}
    fns = (
        _raii_early_return,
        _raii_loop_break,
        _match_classify,
        _specialized_compute,
        aot_main,
    )

    # 1. Run the EXACT SAME program directly in pure-Python ABI Simulator (`Llpy2Simulator`)!
    sim = Llpy2Simulator(
        structs=(CounterBox, DepthGuard),
        globals_=(g_hits, tls_tag),
        functions=(*fns, _bad_null_deref, _bad_oob_array, _escape_stack_ptr, _bad_use_after_scope),
        specs=specs,
    )
    assert sim.call(aot_main) == 0

    # Verify pure-Python Miri safety checks!
    with pytest.raises(SimMemoryError, match='NULL pointer'):
        sim.call(_bad_null_deref)
    with pytest.raises(SimMemoryError, match='out-of-bounds'):
        sim.call(_bad_oob_array)
    with pytest.raises(SimMemoryError, match='use-after-scope'):
        sim.call(_bad_use_after_scope)

    # 2. Compile & link the EXACT SAME program to a native ELF64 executable and verify identical exit code 0!
    bundle = HostToolchainProber().probe()
    compiler = Llpy2Compiler()
    comp, linked = compiler.build_executable(
        module_name='llpy2_aot_test',
        bundle=bundle,
        structs=(CounterBox, DepthGuard),
        globals_=(g_hits, tls_tag),
        functions=fns,
        specs=specs,
    )
    ir_text = format_module(comp.ir_module)
    assert '999999' not in ir_text
    assert '123456' not in ir_text

    exe = tmp_path / 'llpy2_aot_test'
    exe.write_bytes(linked.data)
    exe.chmod(0o700)
    proc = subprocess.run([str(exe)], check=False, capture_output=True, text=True)
    assert proc.returncode == 0, f'AOT executable failed with code {proc.returncode}: {proc.stderr}'


##
# Test 3: Direct AST -> `paal.mir` fast-path parity, `unlikely()` cold blocks, inline emission, and benchmark!


@fn(export=True)
def mir_fib(n: i64) -> i64:
    if n <= 1:
        return n
    a: i64 = 0
    b: i64 = 1
    for _ in range(2, n + 1):
        nxt: i64 = a + b
        a = b
        b = nxt
    return b


@fn(export=True)
def mir_spec_affine(x: i64, doubled: bool_, bias: i64) -> i64:
    if doubled:
        return x * 2 + bias
    return x + bias


@fn(export=True)
def mir_cold_raii_sum(n: i64) -> i64:
    if unlikely(n < 0):
        return -1000
    depth: i64 = 0
    log: i64 = 0
    with DepthGuard(addr_of(depth), addr_of(log), 2):
        log += n * 3
    return log + depth


def test_llpy2_mir_fast_path_parity_cold_and_speed() -> None:
    compiler = Llpy2Compiler()
    arch = host_target().arch.value
    sim = Llpy2Simulator(structs=(DepthGuard,), functions=(mir_fib, mir_spec_affine, mir_cold_raii_sum))

    # 1. Parity across Simulator, MIR fast-path, and paal.tools.c.ir -> MIR!
    for code_bytes in (
        compiler.assemble_mir_bytes(mir_fib, arch=arch),
        compiler.assemble_mir_fast_bytes(mir_fib, arch=arch),
    ):
        mem = _rt.CodeMemory(len(code_bytes))
        mem.write(0, code_bytes)
        mem.make_executable()
        fn_c = ctypes.CFUNCTYPE(ctypes.c_int64, ctypes.c_int64)(mem.addr)
        for k in (0, 1, 10, 25):
            assert fn_c(k) == sim.call(mir_fib, k)

    # 2. `spec=` specialization parity.
    for aff_bytes in (
        compiler.assemble_mir_bytes(mir_spec_affine, spec={'doubled': True, 'bias': 9}, arch=arch),
        compiler.assemble_mir_fast_bytes(mir_spec_affine, spec={'doubled': True, 'bias': 9}, arch=arch),
    ):
        mem = _rt.CodeMemory(len(aff_bytes))
        mem.write(0, aff_bytes)
        mem.make_executable()
        fn_c = ctypes.CFUNCTYPE(ctypes.c_int64, ctypes.c_int64)(mem.addr)
        assert fn_c(20) == sim.call(mir_spec_affine, 20, spec={'doubled': True, 'bias': 9}) == 49

    # 3. `unlikely()` cold-block placement + inline RAII guard in MIR fast-path!
    mir_cold_fn = compiler.compile_to_mir_fast(mir_cold_raii_sum, structs=(DepthGuard,))
    assert any(blk.cold for blk in mir_cold_fn.blocks), 'expected unlikely() branch to be marked cold=True in MIR'
    cold_bytes = mir_assemble(mir_cold_fn, arch=arch)
    cold_mem = _rt.CodeMemory(len(cold_bytes))
    cold_mem.write(0, cold_bytes)
    cold_mem.make_executable()
    cold_c = ctypes.CFUNCTYPE(ctypes.c_int64, ctypes.c_int64)(cold_mem.addr)
    for k in (-5, 0, 10):
        assert cold_c(k) == sim.call(mir_cold_raii_sum, k)

    # 4. Direct `emit_inline` into an active caller `FunctionBuilder` (BOTH MIR fast-path and `IrToMirEmitter`!).
    b_fast = FunctionBuilder('caller_fast_sum_fib', ret=Ty.L, params=[(Ty.L, 'a'), (Ty.L, 'b')])
    b_fast.block('entry')
    fast_lo = Llpy2MirFastLowerer()
    r1 = fast_lo.emit_inline(mir_fib, b_fast, [b_fast.param('a')], label_prefix='f1_')
    r2 = fast_lo.emit_inline(mir_fib, b_fast, [b_fast.param('b')], label_prefix='f2_')
    assert r1 is not None and r2 is not None
    b_fast.ret(b_fast.add(r1, r2, ty=Ty.L))
    bf_bytes = mir_assemble(b_fast.fn, arch=arch)
    bf_mem = _rt.CodeMemory(len(bf_bytes))
    bf_mem.write(0, bf_bytes)
    bf_mem.make_executable()
    bf_c = ctypes.CFUNCTYPE(ctypes.c_int64, ctypes.c_int64, ctypes.c_int64)(bf_mem.addr)
    assert bf_c(10, 12) == 55 + 144

    ir_mod = compiler.compile_to_ir(module_name='inline_fib', functions=(mir_fib,))
    ir_fib = next(f for f in ir_mod.functions if f.name == 'mir_fib')
    b_ir = FunctionBuilder('caller_ir_sum_fib', ret=Ty.L, params=[(Ty.L, 'a'), (Ty.L, 'b')])
    b_ir.block('entry')
    em = IrToMirEmitter()
    ir_r1 = em.emit_inline(ir_fib, b_ir, [b_ir.param('a')], label_prefix='i1_')
    ir_r2 = em.emit_inline(ir_fib, b_ir, [b_ir.param('b')], label_prefix='i2_')
    assert ir_r1 is not None and ir_r2 is not None
    b_ir.ret(b_ir.add(ir_r1, ir_r2, ty=Ty.L))
    bi_bytes = mir_assemble(b_ir.fn, arch=arch)
    bi_mem = _rt.CodeMemory(len(bi_bytes))
    bi_mem.write(0, bi_bytes)
    bi_mem.make_executable()
    bi_c = ctypes.CFUNCTYPE(ctypes.c_int64, ctypes.c_int64, ctypes.c_int64)(bi_mem.addr)
    assert bi_c(10, 12) == 55 + 144

    # 5. Warm compile-time benchmark: MIR fast-path vs paal.tools.c.ir -> MIR!
    compiler.compile_to_mir_fast(mir_fib)
    compiler.compile_to_mir(mir_fib)
    t0 = time.perf_counter()
    for _ in range(25):
        compiler.compile_to_mir_fast(mir_fib)
    dt_fast = time.perf_counter() - t0

    t1 = time.perf_counter()
    for _ in range(25):
        compiler.compile_to_mir(mir_fib)
    dt_via_ir = time.perf_counter() - t1

    assert dt_fast < dt_via_ir, f'expected mir_fast ({dt_fast:.4f}s) < via_ir ({dt_via_ir:.4f}s)'


##
# Test 4: Build-time JSON ABI snapshots + live C header introspection (`cimport`).


if ta.TYPE_CHECKING:
    class CPair:
        left: i64
        right: i64

    MAGIC_ADD: ta.Final[int] = 7


@fn(export=True)
def use_c_pair(p: Ref[CPair]) -> i64:
    return p.left * 10 + p.right + MAGIC_ADD


def test_llpy2_cimport_live_and_json_snapshot() -> None:
    importer = CHeaderImporter()

    # 1. Custom C header -> JSON snapshot -> reload -> compile via Simulator, MIR fast-path, and paal.tools.c.ir -> MIR!
    custom_h = """
    #define MAGIC_ADD 7
    enum Mode { MODE_A = 1, MODE_B = 4 };
    typedef struct CPair {
        long left;
        long right;
    } CPair;
    long pair_sum(const CPair *p);
    """
    live_hdr = importer.load_header(custom_h, const_macros=('MAGIC_ADD',))
    snap_json = live_hdr.to_json()
    snap_hdr = CHeaderModule.from_json(snap_json)

    assert snap_hdr.sizeof('CPair') == live_hdr.sizeof('CPair') == 16
    assert snap_hdr.offsetof('CPair', 'right') == 8
    assert snap_hdr.const('MAGIC_ADD') == 7
    assert snap_hdr.const('MODE_B') == 4
    assert 'pair_sum' in snap_hdr.functions

    pyi = snap_hdr.emit_pyi(structs=('CPair',), functions=('pair_sum',), constants=('MAGIC_ADD', 'MODE_B'))
    parsed = ast.parse(pyi)
    assert any(isinstance(n, ast.ClassDef) and n.name == 'CPair' for n in parsed.body)
    assert 'MAGIC_ADD: ta.Final[int] = 7' in pyi

    # Simulator against reloaded JSON snapshot!
    sim = Llpy2Simulator(cheaders=(snap_hdr,), functions=(use_c_pair,))
    pair_ptr = sim.alloc_struct('CPair', left=6, right=5)
    assert sim.call(use_c_pair, pair_ptr) == 72

    # MIR fast-path AND paal.tools.c.ir -> MIR against reloaded JSON snapshot!
    compiler = Llpy2Compiler()
    arch = host_target().arch.value

    class _CPairStruct(ctypes.Structure):
        _fields_ = [('left', ctypes.c_int64), ('right', ctypes.c_int64)]

    pair_val = _CPairStruct(left=6, right=5)
    for code in (
        compiler.assemble_mir_fast_bytes(use_c_pair, cheaders=(snap_hdr,), arch=arch),
        mir_assemble(
            IrToMirEmitter().emit_function(
                next(
                    f for f in compiler.compile_to_ir(
                        module_name='c_pair_mod',
                        functions=(use_c_pair,),
                        cheaders=(snap_hdr,),
                    ).functions
                    if f.name == 'use_c_pair'
                ),
            ),
            arch=arch,
        ),
    ):
        mem = _rt.CodeMemory(len(code))
        mem.write(0, code)
        mem.make_executable()
        c_fn = ctypes.CFUNCTYPE(ctypes.c_int64, ctypes.c_void_p)(mem.addr)
        assert c_fn(ctypes.addressof(pair_val)) == 72

    # 2. Live host `<Python.h>` -> compact pruned JSON snapshot -> sub-millisecond reload!
    t0 = time.perf_counter()
    live_py = probe_cpython_header()
    dt_live = time.perf_counter() - t0

    py_snap_json = live_py.to_json(
        structs=CPYTHON_GLUE_STRUCTS,
        functions=CPYTHON_GLUE_FUNCTIONS,
        constants=CPYTHON_GLUE_MACROS,
    )
    t1 = time.perf_counter()
    snap_py = CHeaderModule.from_json(py_snap_json)
    dt_snap = time.perf_counter() - t1

    assert dt_snap < dt_live / 10.0, f'expected snapshot load ({dt_snap:.5f}s) << live parse ({dt_live:.3f}s)'
    for sname in CPYTHON_GLUE_STRUCTS:
        assert snap_py.sizeof(sname) == live_py.sizeof(sname)
        assert snap_py.alignof(sname) == live_py.alignof(sname)
    for cname in CPYTHON_GLUE_MACROS:
        if cname in live_py.constants:
            assert snap_py.const(cname) == live_py.const(cname)
    ast.parse(snap_py.emit_pyi(
        structs=('PyObject', 'PyMethodDef'),
        functions=('PyLong_FromLongLong', 'PyModuleDef_Init'),
        constants=('METH_FASTCALL',),
    ))


##
# Test 5: Real `paal/_rt` port experiment strictly via `x.llpy2.cpy` (`RawWords` + `ActiveCodeGuard` + `PyRef`!).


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


# Port of `ThreadCodeState` + `ActiveCodeGuard` from `paal/_rt/reclaim.hh`!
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
    # Build extension strictly from a reloaded JSON ABI snapshot (ZERO C preprocessing during extension build!).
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

# 1. RawWords `@cpy.pyclass` (calloc/free, properties, methods, raw-address atomic interop, exceptions)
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

# Exercise tp_dealloc -> RawWords.__del__ -> free() in a loop!
for _ in range(500):
    tmp = m.RawWords(64)
    tmp.write_u64(0, 42)
    assert tmp.read_u64(0) == 42
    del tmp

# 2. Pure-llpy2 owned `PyRef` RAII guard (steal vs auto-Py_DecRef on error!)
assert m.pyref_guarded_int(77, False) == 77
for _ in range(200):
    try:
        m.pyref_guarded_int(999999999999, True)
        raise AssertionError('expected ValueError')
    except ValueError:
        pass

assert m.py_is_even(42) is True
assert m.py_is_even(7) is False

# 3. 4-thread free-threaded stress: RawWords + per-thread TLS MiniThreadCodeState/ActiveCodeGuard + atomic counter!
errors = []
def worker(tid):
    try:
        for i in range(10_000):
            m.py_atomic_add(1)
            rw.write_u64(tid, i)
            assert rw.read_u64(tid) == i
        # Enter MiniActiveCodeGuard 50 times on this thread and verify depth returned to 0 and count == 50!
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
