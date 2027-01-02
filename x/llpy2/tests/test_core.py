"""
Top-level core tests for `x.llpy2`:
  1. Strict architectural layering (`x.llpy2` core has zero CPython API surface).
  2. Build-time JSON ABI snapshots + live C header introspection (`CHeaderImporter` + `to_json`/`from_json` + `.pyi`).
"""
import ast
import ctypes
import time
import typing as ta

from paal import _rt
from paal.mir.backend import assemble as mir_assemble
from paal.tools.c.targets import host_target

from ..backends import IrToMirEmitter
from ..backends import Llpy2Simulator
from ..cimport import CHeaderImporter
from ..cimport import CHeaderModule
from ..cpy import CPYTHON_GLUE_FUNCTIONS
from ..cpy import CPYTHON_GLUE_MACROS
from ..cpy import CPYTHON_GLUE_STRUCTS
from ..cpy import probe_cpython_header
from ..decls import fn
from ..driver import Llpy2Compiler
from ..types import Ref
from ..types import i64


##
# Test 1: Strict layering invariant (core `x.llpy2` has zero CPython API knowledge).


def test_llpy2_core_is_cpython_free() -> None:
    import x.llpy2 as core  # noqa: PLC0415

    for forbidden in (
        'PyObj',
        'PyRef',
        'pyfunc',
        'pyclass',
        'PyExtensionGlueBuilder',
        'CPYTHON_GLUE_MACROS',
        'CpyMirIntrinsicHook',
    ):
        assert not hasattr(core, forbidden), f'core x.llpy2 leaked CPython symbol {forbidden!r}'
    assert not hasattr(Llpy2Compiler, 'build_py_extension')


##
# Test 2: Build-time JSON ABI snapshots + live C header introspection (`cimport`).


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
