"""
Backend differential & safety tests for `x.llpy2.backends` (`Llpy2Simulator`, `CirEmitter`, `MirEmitter`,
`IrToMirEmitter`):
  1. Pure-Python ABI Simulator (`Llpy2Simulator`, incl. bounds/NULL/use-after-scope safety checks & bit-level type
     punning) vs AOT ELF64 executable (`@struct(align=64)`, methods, `Ref[T]`, `Array[T, Literal[N]]`, `Atomic[T]`,
     `with` RAII, `match`, `thread_local`, `spec=`).
  2. Direct AST -> `paal.mir` fast-path (`MirEmitter`): parity with `paal.tools.c.ir -> MIR` & Simulator,
     `unlikely()` -> `cold=True` block layout, `emit_inline`, and compile-time benchmark.
  3. Mini-Miri heap safety: raw use-after-free and double-free detection.
"""
import ctypes
import subprocess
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

from ...decls import acq_rel
from ...decls import acquire
from ...decls import addr_of
from ...decls import alignof
from ...decls import atomic_cas
from ...decls import atomic_fetch_add
from ...decls import atomic_load
from ...decls import cast
from ...decls import extern_fn
from ...decls import fn
from ...decls import global_var
from ...decls import offsetof
from ...decls import relaxed
from ...decls import sizeof
from ...decls import thread_local
from ...decls import unlikely
from ...decls import zero_init
from ...driver import Llpy2Compiler
from ...types import Array
from ...types import Atomic
from ...types import Ptr
from ...types import Ref
from ...types import bool_
from ...types import i32
from ...types import i64
from ...types import struct
from ...types import u8
from ...types import u64
from ...types import void
from ..ir2mir import IrToMirEmitter
from ..sim import Llpy2Simulator
from ..sim import SimMemoryError


##
# Test 1: AOT + Pure-Python ABI Simulator 4-way differential & memory-safety checks.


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
# Test 2: Direct AST -> `paal.mir` fast-path parity, `unlikely()` cold blocks, inline emission, and benchmark!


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
    r1 = compiler.emit_mir_inline(mir_fib, b_fast, [b_fast.param('a')], label_prefix='f1_')
    r2 = compiler.emit_mir_inline(mir_fib, b_fast, [b_fast.param('b')], label_prefix='f2_')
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
# Test 3: Mini-Miri heap safety catches raw use-after-free and double-free dynamically!


_c_malloc = extern_fn('malloc', (u64,), Ptr[void])
_c_free = extern_fn('free', (Ptr[void],), void)


@fn(export=False)
def _raw_uaf() -> u64:
    p = cast(Ptr[u64], _c_malloc(8))
    p[0] = 42
    _c_free(cast(Ptr[void], p))
    return p[0]


@fn(export=False)
def _raw_double_free() -> void:
    p = _c_malloc(8)
    _c_free(p)
    _c_free(p)


def test_simulator_heap_uaf_and_double_free_detection() -> None:
    sim = Llpy2Simulator(functions=(_raw_uaf, _raw_double_free))

    with pytest.raises(SimMemoryError, match='use-after-free'):
        sim.call(_raw_uaf)

    with pytest.raises(SimMemoryError, match='double-free'):
        sim.call(_raw_double_free)
