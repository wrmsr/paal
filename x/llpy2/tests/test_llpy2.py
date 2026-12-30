"""
End-to-end vertical-slice tests for `x.llpy2` covering all four architectural pillars (zero C codegen!):
  1. AOT native ELF compilation & linking (`@ll.struct(align=64)`, methods, `Ref[T]`, `Array[T, N]`, `Atomic[T]`,
     `with` RAII scope guards, `match` -> `Switch`, `thread_local`, `spec=` dead-arm pruning).
  2. Pure-Python C header introspection (`CHeaderImporter` on custom `.h` + live host `<Python.h>`, `.pyi` emission,
     and compiling `@ll.fn` directly against C-imported struct layouts & constants).
  3. Dual-backend proof: compiling the **exact same** `@ll.fn` through `x.c.ir` directly into `paal.mir.Function` ->
     `CodeMemory` (both standalone JIT stub AND inline `emit_inline` inside an active MIR caller!).
  4. Auto-generated free-threaded CPython 3.15t `.so` extension module (`@ll.pyfunc` -> `METH_FASTCALL` +
     `Py_mod_gil = Py_MOD_GIL_NOT_USED` -> `ElfLinker(SHARED_LIB)` -> live multi-threaded `import` in subprocess!).
"""
import ast
import ctypes
import subprocess
import sys
import sysconfig
import typing as ta
from pathlib import Path

from paal import _rt
from paal.mir.backend import assemble as mir_assemble
from paal.mir.builder import FunctionBuilder
from paal.mir.nodes import Ty
from paal.utils import dataclasses as dc

from ...c.ir import format_module
from ...c.probe import HostToolchainProber
from ...c.targets import host_target
from ..cimport import CHeaderImporter
from ..decls import acq_rel
from ..decls import acquire
from ..decls import addr_of
from ..decls import alignof
from ..decls import atomic_cas
from ..decls import atomic_fetch_add
from ..decls import atomic_load
from ..decls import fn
from ..decls import global_var
from ..decls import offsetof
from ..decls import pyfunc
from ..decls import relaxed
from ..decls import sizeof
from ..decls import thread_local
from ..driver import Llpy2Compiler
from ..mir_backend import IrToMirEmitter
from ..pyglue import CPYTHON_GLUE_MACROS
from ..types import Array
from ..types import Atomic
from ..types import Ptr
from ..types import Ref
from ..types import bool_
from ..types import f64
from ..types import i32
from ..types import i64
from ..types import struct
from ..types import u64
from ..types import void


##
# Pillar 1: AOT native structs, methods, RAII `with`, `match`, atomics, TLS, and `spec=` specialization.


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
            # Must return the depth observed INSIDE the `with` block (1), BEFORE `__exit__` decrements it to 0!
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

    # 1. Struct layout / alignment checks.
    if alignof(CounterBox) != 64:
        return 1
    if sizeof(CounterBox) != 64:
        return 2
    if offsetof(CounterBox, 'slots') != 8:
        return 3

    # 2. Struct value + method + inline array + atomic RMW + CAS.
    box: CounterBox = CounterBox()  # type: ignore[call-arg]
    box.tag = 7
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

    # 3. RAII `with` scope guard: early return preserves pre-exit value & still runs `__exit__`.
    depth: i64 = 0
    log: i64 = 0
    seen_early = _raii_early_return(addr_of(depth), addr_of(log), True)
    if seen_early != 1 or depth != 0 or log != 33:
        return 9
    seen_fall = _raii_early_return(addr_of(depth), addr_of(log), False)
    if seen_fall != 0 or depth != 0 or log != 33 + 133:
        return 10

    # 4. RAII `with` + `break` inside `for range(...)` loop (4 iterations: i=0,1,2,3 -> acc=6, 4 enter+exit = 44).
    log2: i64 = 0
    acc = _raii_loop_break(addr_of(depth), addr_of(log2))
    if acc != 6 or depth != 0 or log2 != 44:
        return 11

    # 5. `match` -> `Switch`.
    if _match_classify(1) != 10 or _match_classify(2) != 10:
        return 12
    if _match_classify(10) != 200 or _match_classify(99) != -1:
        return 13

    # 6. `spec=` compile-time specialization (`fast_path=True, scale=3`).
    if _specialized_compute(12) != 41:
        return 14

    # 7. Global atomic + `thread_local` storage.
    old_h = atomic_fetch_add(addr_of(g_hits), 5, acq_rel)
    if old_h != 0 or atomic_load(addr_of(g_hits), acquire) != 5:
        return 15
    if tls_tag != 17:
        return 16
    tls_tag = 42
    if tls_tag != 42:
        return 17

    return 0


def test_llpy2_aot_structs_raii_atomics_tls_match(tmp_path: Path) -> None:
    bundle = HostToolchainProber().probe()
    compiler = Llpy2Compiler()
    comp, linked = compiler.build_executable(
        module_name='llpy2_aot_test',
        bundle=bundle,
        structs=(CounterBox, DepthGuard),
        globals_=(g_hits, tls_tag),
        functions=(
            _raii_early_return,
            _raii_loop_break,
            _match_classify,
            _specialized_compute,
            aot_main,
        ),
        specs={'_specialized_compute': {'fast_path': True, 'scale': 3}},
    )

    # Confirm `spec=` pruned the dead branch completely from the lowered IR!
    ir_text = format_module(comp.ir_module)
    assert '999999' not in ir_text
    assert '123456' not in ir_text

    exe = tmp_path / 'llpy2_aot_test'
    exe.write_bytes(linked.data)
    exe.chmod(0o700)
    proc = subprocess.run([str(exe)], check=False, capture_output=True, text=True)
    assert proc.returncode == 0, f'AOT executable failed with code {proc.returncode}: {proc.stderr}'


##
# Pillar 2: Pure-Python C header introspection (`CHeaderImporter`, live `<Python.h>`, `.pyi` stub emission).


if ta.TYPE_CHECKING:
    # Mirrors what `CHeaderModule.emit_pyi(...)` generates for IDE/mypy checking!
    class CPair:
        left: i64
        right: i64

    MAGIC_ADD: ta.Final[int] = 7


@fn(export=True)
def use_c_pair(p: Ref[CPair]) -> i64:
    return p.left * 10 + p.right + MAGIC_ADD


def test_llpy2_cimport_custom_header_and_python_h() -> None:
    importer = CHeaderImporter()

    # 1. Custom C header introspection + `.pyi` stub generation + compiling `@ll.fn` directly against C struct!
    custom_h = """
    #define MAGIC_ADD 7
    enum Mode { MODE_A = 1, MODE_B = 4 };
    typedef struct CPair {
        long left;
        long right;
    } CPair;
    long pair_sum(const CPair *p);
    """
    hdr = importer.load_header(custom_h, const_macros=('MAGIC_ADD',))
    assert hdr.sizeof('CPair') == 16
    assert hdr.alignof('CPair') == 8
    assert hdr.offsetof('CPair', 'left') == 0
    assert hdr.offsetof('CPair', 'right') == 8
    assert hdr.const('MAGIC_ADD') == 7
    assert hdr.const('MODE_B') == 4
    assert 'pair_sum' in hdr.functions

    pyi = hdr.emit_pyi(structs=('CPair',), functions=('pair_sum',), constants=('MAGIC_ADD', 'MODE_B'))
    parsed = ast.parse(pyi)
    assert any(isinstance(n, ast.ClassDef) and n.name == 'CPair' for n in parsed.body)
    assert any(isinstance(n, ast.FunctionDef) and n.name == 'pair_sum' for n in parsed.body)
    assert 'MAGIC_ADD: ta.Final[int] = 7' in pyi

    # Compile `use_c_pair` via MIR backend using the introspected C header directly and run it in CodeMemory!
    compiler = Llpy2Compiler()
    ir_mod = compiler.compile_to_ir(
        module_name='c_pair_mod',
        functions=(use_c_pair,),
        cheaders=(hdr,),
    )
    ir_fn = next(f for f in ir_mod.functions if f.name == 'use_c_pair')
    mir_fn = IrToMirEmitter().emit_function(ir_fn)
    code = mir_assemble(mir_fn, arch=host_target().arch.value)
    mem = _rt.CodeMemory(len(code))
    mem.write(0, code)
    mem.make_executable()

    class _CPairStruct(ctypes.Structure):
        _fields_ = [('left', ctypes.c_int64), ('right', ctypes.c_int64)]

    pair_val = _CPairStruct(left=6, right=5)
    c_fn = ctypes.CFUNCTYPE(ctypes.c_int64, ctypes.c_void_p)(mem.addr)
    assert c_fn(ctypes.addressof(pair_val)) == 6 * 10 + 5 + 7

    # 2. Live host `<Python.h>` introspection (the real CPython 3.15 / 3.15t headers!).
    bundle = HostToolchainProber().probe()
    inc_py = sysconfig.get_path('include')
    pp_cfg = dc.replace(bundle.preprocess, include_dirs=(inc_py, *bundle.preprocess.include_dirs))
    py_hdr = importer.load_header(
        '#define PY_SSIZE_T_CLEAN\n#include <Python.h>\n',
        target=bundle.target,
        preprocess=pp_cfg,
        vfs=bundle.build_vfs(),
        filename='<Python.h>',
        const_macros=CPYTHON_GLUE_MACROS,
    )
    assert py_hdr.sizeof('PyMethodDef') == 32
    assert py_hdr.offsetof('PyMethodDef', 'ml_name') == 0
    assert py_hdr.offsetof('PyMethodDef', 'ml_meth') == 8
    assert py_hdr.offsetof('PyMethodDef', 'ml_flags') == 16
    assert py_hdr.offsetof('PyMethodDef', 'ml_doc') == 24
    assert py_hdr.const('METH_FASTCALL') == 0x0080
    assert py_hdr.sizeof('PyModuleDef') > py_hdr.sizeof('PyObject')
    assert 'PyModuleDef_Init' in py_hdr.functions

    py_pyi = py_hdr.emit_pyi(
        structs=('PyObject', 'PyMethodDef'),
        functions=('PyLong_FromLongLong', 'PyModuleDef_Init'),
        constants=('METH_FASTCALL',),
    )
    ast.parse(py_pyi)


##
# Pillar 3: Dual-backend proof (`x.c.ir` -> `paal.mir.Function` standalone AND inline into caller `FunctionBuilder`).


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


def test_llpy2_dual_backend_mir_jit_and_inline() -> None:
    compiler = Llpy2Compiler()

    # 1. Standalone JIT compilation: `@ll.fn` -> `x.c.ir` -> `paal.mir.Function` -> `CodeMemory`!
    fib_bytes = compiler.assemble_mir_bytes(mir_fib)
    fib_mem = _rt.CodeMemory(len(fib_bytes))
    fib_mem.write(0, fib_bytes)
    fib_mem.make_executable()
    fib_call = ctypes.CFUNCTYPE(ctypes.c_int64, ctypes.c_int64)(fib_mem.addr)
    assert fib_call(0) == 0
    assert fib_call(1) == 1
    assert fib_call(10) == 55
    assert fib_call(25) == 75025

    # 2. Specialized JIT compilation (`spec=` partial evaluation).
    aff_bytes = compiler.assemble_mir_bytes(mir_spec_affine, spec={'doubled': True, 'bias': 9})
    aff_mem = _rt.CodeMemory(len(aff_bytes))
    aff_mem.write(0, aff_bytes)
    aff_mem.make_executable()
    aff_call = ctypes.CFUNCTYPE(ctypes.c_int64, ctypes.c_int64)(aff_mem.addr)
    assert aff_call(20) == 49

    # 3. Direct inline emission (`IrToMirEmitter.emit_inline`) into a hand-built caller MIR `FunctionBuilder`!
    ir_mod = compiler.compile_to_ir(module_name='inline_fib', functions=(mir_fib,))
    ir_fib = next(f for f in ir_mod.functions if f.name == 'mir_fib')

    b = FunctionBuilder('caller_sum_fib', ret=Ty.L, params=[(Ty.L, 'a'), (Ty.L, 'b')])
    b.block('entry')
    emitter = IrToMirEmitter()
    r1 = emitter.emit_inline(ir_fib, b, [b.param('a')], label_prefix='in1_')
    r2 = emitter.emit_inline(ir_fib, b, [b.param('b')], label_prefix='in2_')
    assert r1 is not None and r2 is not None
    b.ret(b.add(r1, r2, ty=Ty.L))

    sum_bytes = mir_assemble(b.fn, arch=host_target().arch.value)
    sum_mem = _rt.CodeMemory(len(sum_bytes))
    sum_mem.write(0, sum_bytes)
    sum_mem.make_executable()
    sum_call = ctypes.CFUNCTYPE(ctypes.c_int64, ctypes.c_int64, ctypes.c_int64)(sum_mem.addr)
    assert sum_call(10, 12) == 55 + 144


##
# Pillar 4: Auto-generated free-threaded CPython 3.15t `.so` extension module (ZERO C codegen!).


ext_counter = global_var('ext_counter', Atomic[u64], init=0)


@pyfunc(doc='Fast native Fibonacci computed in llpy2.')
def py_fib(n: i64) -> i64:
    if n <= 1:
        return n
    a: i64 = 0
    b: i64 = 1
    for _ in range(2, n + 1):
        nxt: i64 = a + b
        a = b
        b = nxt
    return b


@pyfunc(doc='Fused multiply-add on native f64.')
def py_fma(a: f64, b: f64, c: f64) -> f64:
    return a * b + c


@pyfunc(doc='Return True iff n is even.')
def py_is_even(n: i64) -> bool_:
    return (n & 1) == 0


@pyfunc(doc='Atomically add delta to shared native u64 counter and return new value.')
def py_atomic_add(delta: u64) -> u64:
    prev = atomic_fetch_add(addr_of(ext_counter), delta, acq_rel)
    return prev + delta


@pyfunc(doc='Reset shared counter to zero.')
def py_reset_counter() -> void:
    global ext_counter
    ext_counter = 0


def test_llpy2_auto_py_extension_free_threaded(tmp_path: Path) -> None:
    compiler = Llpy2Compiler()
    _, linked = compiler.build_py_extension(
        py_module_name='llpy2_demo_ext',
        globals_=(ext_counter,),
        functions=(py_fib, py_fma, py_is_even, py_atomic_add, py_reset_counter),
        module_doc='Auto-generated pure-Python llpy2 native extension (zero C codegen!).',
    )

    ext_suffix = sysconfig.get_config_var('EXT_SUFFIX') or '.so'
    so_path = tmp_path / f'llpy2_demo_ext{ext_suffix}'
    so_path.write_bytes(linked.data)

    probe_script = f"""
import sys, threading
sys.path.insert(0, {str(tmp_path)!r})

gil_before = sys._is_gil_enabled() if hasattr(sys, '_is_gil_enabled') else True
import llpy2_demo_ext as m
gil_after = sys._is_gil_enabled() if hasattr(sys, '_is_gil_enabled') else True

# Must preserve free-threaded mode (Py_mod_gil = Py_MOD_GIL_NOT_USED)!
assert gil_before == gil_after, f'GIL toggled on import: {{gil_before}} -> {{gil_after}}'

assert m.py_fib(20) == 6765
assert m.py_fma(2.5, 4.0, 1.25) == 11.25
assert m.py_is_even(42) is True
assert m.py_is_even(7) is False
assert m.py_reset_counter() is None

try:
    m.py_fib(1, 2)
    raise AssertionError('expected TypeError on wrong arity')
except TypeError:
    pass

try:
    m.py_fib('not_an_int')
    raise AssertionError('expected TypeError on wrong arg type')
except TypeError:
    pass

# Multi-threaded atomic stress test across 4 concurrent threads!
def worker():
    for _ in range(25_000):
        m.py_atomic_add(1)

threads = [threading.Thread(target=worker) for _ in range(4)]
for t in threads:
    t.start()
for t in threads:
    t.join()

final = m.py_atomic_add(0)
assert final == 100_000, f'expected 100000, got {{final}}'
print('OK', gil_after, final)
"""
    proc = subprocess.run([sys.executable, '-c', probe_script], check=False, capture_output=True, text=True)
    assert proc.returncode == 0, f'extension subprocess failed:\nSTDOUT:\n{proc.stdout}\nSTDERR:\n{proc.stderr}'
    assert 'OK' in proc.stdout
