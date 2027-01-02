"""
Multi-TU `.o` linking & hybrid C + `x.llpy2` extension tests (strictly inside `x/llpy2/cpy/tests/`).

Verifies compiling two separate `x.llpy2` TUs (`words_tu.o`, `math_tu.o`) + a generated `_registry.o` (matching
`paal/_rt/registry.h` & `_registry.c`) alongside a real C11 host TU (`rt_host.c` owning `PyInit_*`, `Py_mod_exec`,
`RT_METHOD`, and `RT_HELPER`), and linking + executing live in free-threaded CPython 3.15.3t across ALL THREE
toolchain combinations (all 4 compiler x linker pairs!):
  1. `paal.tools.c` (`CompilerDriver`) + `x.llpy2` -> `ElfLinker` (100% pure-Python compiler & linker)
  2. `paal.tools.c` (`CompilerDriver`) + `x.llpy2` `.o` files -> Host `cc -shared`
  3. Host `cc -c -fPIC` + `x.llpy2` -> `ElfLinker` (host C `.o` + `llpy2` `.o` in our pure-Python linker)
  4. Host `cc -c -fPIC` + `x.llpy2` `.o` files -> Host `cc -shared` (drop-in `setup.py` per-TU swap workflow)
"""
import shutil
import subprocess
import sys
import sysconfig
from pathlib import Path

from paal.tools.c.configs import CompileConfig
from paal.tools.c.driver import CompilerDriver
from paal.tools.c.driver import SourceInput
from paal.tools.c.link import LinkInput
from paal.tools.c.probe import HostToolchainProber
from paal.utils import dataclasses as dc

from ...cimport import CHeaderModule
from ...decls import addr_of
from ...decls import atomic_load
from ...decls import atomic_store
from ...decls import cast
from ...decls import cstr
from ...decls import extern_fn
from ...decls import relaxed
from ...types import Atomic
from ...types import Ptr
from ...types import Ref
from ...types import i64
from ...types import u64
from ...types import void
from .. import CPYTHON_GLUE_FUNCTIONS
from .. import CPYTHON_GLUE_MACROS
from .. import CPYTHON_GLUE_STRUCTS
from .. import PyErr_SetString
from .. import PyExc_IndexError
from .. import PyExc_ValueError
from .. import PyExtensionCompiler
from .. import probe_cpython_header
from .. import pyclass
from .. import pyfunc
from .. import pymethod
from .. import pyprop
from .. import rt_helper


##
# TU 1 (`words_tu`): exports `PyType_Spec tu_words_spec`, `rt_method_reg_tu_scale_add`, `rt_helper_reg_tu_helper_mix`.


_c_calloc = extern_fn('calloc', (u64, u64), Ptr[void])
_c_free = extern_fn('free', (Ptr[void],), void)


@pyclass(spec_name='tu_words_spec', doc='Multi-TU RawWords exported as extern PyType_Spec tu_words_spec.')
class TuWords:
    _buf: Ptr[Atomic[u64]]
    _nwords: i64

    def __init__(self: Ref[TuWords], nwords: i64) -> void:
        if nwords < 0:
            PyErr_SetString(PyExc_ValueError, cstr('nwords must be >= 0'))
            return
        self._nwords = nwords
        if nwords > 0:
            self._buf = cast(Ptr[Atomic[u64]], _c_calloc(u64(nwords), 8))
        else:
            self._buf = cast(Ptr[Atomic[u64]], 0)

    def __del__(self: Ref[TuWords]) -> void:
        if cast(u64, self._buf) != 0:
            _c_free(cast(Ptr[void], self._buf))
            self._buf = cast(Ptr[Atomic[u64]], 0)
            self._nwords = 0

    @pyprop(name='nwords')
    def get_nwords(self: Ref[TuWords]) -> i64:
        return self._nwords

    def __len__(self: Ref[TuWords]) -> i64:
        return self._nwords

    def __getitem__(self: Ref[TuWords], idx: i64) -> u64:
        if idx < 0 or idx >= self._nwords or cast(u64, self._buf) == 0:
            PyErr_SetString(PyExc_IndexError, cstr('TuWords index out of range'))
            return 0
        return atomic_load(addr_of(self._buf[idx]), relaxed)

    def __setitem__(self: Ref[TuWords], idx: i64, val: u64) -> void:
        if idx < 0 or idx >= self._nwords or cast(u64, self._buf) == 0:
            PyErr_SetString(PyExc_IndexError, cstr('TuWords index out of range'))
            return
        atomic_store(addr_of(self._buf[idx]), val, relaxed)

    @pymethod
    def write_u64(self: Ref[TuWords], idx: i64, val: u64) -> void:
        self.__setitem__(idx, val)

    @pymethod
    def read_u64(self: Ref[TuWords], idx: i64) -> u64:
        return self.__getitem__(idx)


@pyfunc(keywords=True)
def tu_scale_add(a: i64, b: i64 = 5) -> i64:
    return a * 10 + b


@rt_helper(name='tu_helper_mix')
def tu_helper_mix(x: i64, y: i64) -> i64:
    return x * 3 + y * 5


##
# TU 2 (`math_tu`): calls across TUs into TU 1 (`tu_helper_mix`) AND into C host TU (`c_host_bonus`)!


_ext_tu_helper_mix = extern_fn('tu_helper_mix', (i64, i64), i64)
_ext_c_host_bonus = extern_fn('c_host_bonus', (i64,), i64)


@pyfunc
def tu_cross_call(x: i64) -> i64:
    return _ext_tu_helper_mix(x, 7) + _ext_c_host_bonus(x)


@rt_helper(name='tu_helper_square')
def tu_helper_square(x: i64) -> i64:
    return x * x


##
# Real C11 host TU (`rt_host.c`) mirroring `paal/_rt/rt.c` + `registry.h`!


def _render_c_host_source(mod_name: str, tu_header_code: str) -> str:
    return f"""
#define PY_SSIZE_T_CLEAN
#include <Python.h>
#include <stdint.h>
#include <stdlib.h>

typedef struct {{
    const char *name;
    void (*fn)(void);
}} RtHelperReg;

extern const PyMethodDef *const rt_method_regs[];
extern const size_t rt_method_count;
extern const RtHelperReg *const rt_helper_regs[];
extern const size_t rt_helper_count;

{tu_header_code}

extern int64_t tu_helper_mix(int64_t x, int64_t y);

int64_t
c_host_bonus(int64_t x)
{{
    return x * 100 + 3;
}}

const RtHelperReg rt_helper_reg_c_host_bonus = {{
    "c_host_bonus",
    (void (*)(void))c_host_bonus,
}};

static PyObject *
py_c_host_ping(PyObject *self, PyObject *arg)
{{
    (void)self;
    long long v = PyLong_AsLongLong(arg);
    if (v == -1 && PyErr_Occurred()) {{
        return NULL;
    }}
    int64_t mixed = tu_helper_mix((int64_t)v, 2);
    return PyLong_FromLongLong((long long)(mixed + c_host_bonus((int64_t)v)));
}}

const PyMethodDef rt_method_reg_c_host_ping = {{
    "c_host_ping",
    (PyCFunction)py_c_host_ping,
    METH_O,
    "C host method calling directly into x.llpy2 TU 1 (tu_helper_mix).",
}};

static PyObject *
py_get_helper_addrs(PyObject *self, PyObject *Py_UNUSED(ignored))
{{
    (void)self;
    PyObject *d = PyDict_New();
    if (d == NULL) {{
        return NULL;
    }}
    for (size_t i = 0; i < rt_helper_count; i++) {{
        const RtHelperReg *reg = rt_helper_regs[i];
        PyObject *addr = PyLong_FromUnsignedLongLong((unsigned long long)(uintptr_t)reg->fn);
        if (addr == NULL) {{
            Py_DECREF(d);
            return NULL;
        }}
        if (PyDict_SetItemString(d, reg->name, addr) < 0) {{
            Py_DECREF(addr);
            Py_DECREF(d);
            return NULL;
        }}
        Py_DECREF(addr);
    }}
    return d;
}}

const PyMethodDef rt_method_reg_get_helper_addrs = {{
    "get_helper_addrs",
    (PyCFunction)py_get_helper_addrs,
    METH_NOARGS,
    "Return map of all registered RT_HELPER names -> function addresses.",
}};

static int
host_mod_exec(PyObject *mod)
{{
    PyMethodDef *tbl = (PyMethodDef *)calloc(rt_method_count + 1, sizeof(PyMethodDef));
    if (tbl == NULL) {{
        PyErr_NoMemory();
        return -1;
    }}
    for (size_t i = 0; i < rt_method_count; i++) {{
        tbl[i] = *rt_method_regs[i];
    }}
    if (PyModule_AddFunctions(mod, tbl) < 0) {{
        return -1;
    }}
    PyObject *tw_tp = PyType_FromModuleAndSpec(mod, &tu_words_spec, NULL);
    if (tw_tp == NULL) {{
        return -1;
    }}
    int rc = PyModule_AddObjectRef(mod, "TuWords", tw_tp);
    Py_DECREF(tw_tp);
    return rc < 0 ? -1 : 0;
}}

static PyModuleDef_Slot host_slots[] = {{
    {{ Py_mod_exec, (void *)host_mod_exec }},
    {{ Py_mod_multiple_interpreters, Py_MOD_MULTIPLE_INTERPRETERS_SUPPORTED }},
#ifdef Py_GIL_DISABLED
    {{ Py_mod_gil, Py_MOD_GIL_NOT_USED }},
#endif
    {{ 0, NULL }},
}};

static PyModuleDef host_module = {{
    PyModuleDef_HEAD_INIT,
    "{mod_name}",
    "Hybrid C + x.llpy2 multi-TU extension.",
    0,
    NULL,
    host_slots,
    NULL,
    NULL,
    NULL,
}};

PyMODINIT_FUNC
PyInit_{mod_name}(void)
{{
    return PyModuleDef_Init(&host_module);
}}
"""


def _verify_loaded_extension(so_dir: Path, mod_name: str) -> None:
    probe = f"""
import ctypes, sys
sys.path.insert(0, {str(so_dir)!r})

gil_before = sys._is_gil_enabled() if hasattr(sys, '_is_gil_enabled') else True
import {mod_name} as m
gil_after = sys._is_gil_enabled() if hasattr(sys, '_is_gil_enabled') else True
assert gil_before == gil_after, f'GIL toggled on import: {{gil_before}} -> {{gil_after}}'

# 1. @pyclass exported via extern PyType_Spec tu_words_spec & instantiated by C host Py_mod_exec!
rw = m.TuWords(nwords=4)
assert rw.nwords == 4 and len(rw) == 4
rw[2] = 0xDEADBEEF
assert rw[2] == 0xDEADBEEF and rw.read_u64(2) == 0xDEADBEEF
rw.write_u64(0, 77)
assert rw[0] == 77

# 2. @pyfunc with kwargs/defaults from llpy2 TU 1 registered via rt_method_reg_tu_scale_add!
assert m.tu_scale_add(4) == 45
assert m.tu_scale_add(a=4, b=9) == 49

# 3. Cross-TU calls: llpy2 TU 2 -> llpy2 TU 1 (tu_helper_mix) + C host TU (c_host_bonus)!
#    tu_helper_mix(6, 7) = 6*3 + 7*5 = 53; c_host_bonus(6) = 603 -> 656
assert m.tu_cross_call(6) == 656

# 4. C host method calling directly into llpy2 TU 1 (tu_helper_mix)!
#    tu_helper_mix(5, 2) = 15 + 10 = 25; c_host_bonus(5) = 503 -> 528
assert m.c_host_ping(5) == 528

# 5. Unified RT_HELPER registry table across all 3 TUs (2 llpy2 + 1 C)!
helpers = m.get_helper_addrs()
assert set(helpers) == {{'tu_helper_mix', 'tu_helper_square', 'c_host_bonus'}}, helpers
fn_mix = ctypes.CFUNCTYPE(ctypes.c_int64, ctypes.c_int64, ctypes.c_int64)(helpers['tu_helper_mix'])
fn_sq = ctypes.CFUNCTYPE(ctypes.c_int64, ctypes.c_int64)(helpers['tu_helper_square'])
fn_bonus = ctypes.CFUNCTYPE(ctypes.c_int64, ctypes.c_int64)(helpers['c_host_bonus'])
assert fn_mix(10, 4) == 50
assert fn_sq(13) == 169
assert fn_bonus(7) == 703

print('MULTI_TU_OK', {mod_name!r})
"""
    proc = subprocess.run([sys.executable, '-c', probe], check=False, capture_output=True, text=True)
    assert proc.returncode == 0, f'{mod_name} failed:\nSTDOUT:\n{proc.stdout}\nSTDERR:\n{proc.stderr}'
    assert 'MULTI_TU_OK' in proc.stdout


def test_hybrid_multi_tu_with_paal_c_and_host_cc(tmp_path: Path) -> None:
    bundle = HostToolchainProber().probe()
    inc_py = sysconfig.get_path('include')
    ext_suffix = sysconfig.get_config_var('EXT_SUFFIX') or '.so'

    # Build a compact CPython ABI snapshot once and compile both x.llpy2 TUs + `_registry.o`.
    live_py = probe_cpython_header(bundle=bundle)
    py_snap = CHeaderModule.from_json(live_py.to_json(
        structs=CPYTHON_GLUE_STRUCTS,
        functions=CPYTHON_GLUE_FUNCTIONS,
        constants=CPYTHON_GLUE_MACROS,
    ))

    ext_compiler = PyExtensionCompiler()
    words_tu = ext_compiler.compile_tu(
        tu_name='words_tu',
        py_module_name='hybrid_tu',
        bundle=bundle,
        py_header=py_snap,
        py_classes=(TuWords,),
        externs=(_c_calloc, _c_free, PyErr_SetString),
        functions=(tu_scale_add, tu_helper_mix),
    )
    math_tu = ext_compiler.compile_tu(
        tu_name='math_tu',
        py_module_name='hybrid_tu',
        bundle=bundle,
        py_header=py_snap,
        externs=(_ext_tu_helper_mix, _ext_c_host_bonus),
        functions=(tu_cross_call, tu_helper_square),
    )

    assert words_tu.rt_method_regs == ('rt_method_reg_tu_scale_add',)
    assert words_tu.rt_helper_regs == ('rt_helper_reg_tu_helper_mix',)
    assert words_tu.type_spec_syms == {'TuWords': 'tu_words_spec'}
    assert math_tu.rt_method_regs == ('rt_method_reg_tu_cross_call',)
    assert math_tu.rt_helper_regs == ('rt_helper_reg_tu_helper_square',)

    reg_tu = ext_compiler.compile_registry_tu(
        rt_method_regs=(
            *words_tu.rt_method_regs,
            *math_tu.rt_method_regs,
            'rt_method_reg_c_host_ping',
            'rt_method_reg_get_helper_addrs',
        ),
        rt_helper_regs=(
            *words_tu.rt_helper_regs,
            *math_tu.rt_helper_regs,
            'rt_helper_reg_c_host_bonus',
        ),
        bundle=bundle,
    )

    tu_decls = words_tu.emit_c_header() + '\n' + math_tu.emit_c_header()

    # =========================================================================
    # Matrix 1: `paal.tools.c` compiles `rt_host.c` + `x.llpy2` TUs -> `ElfLinker`!
    # =========================================================================
    mod_paalc = 'hybrid_paalc_elflink'
    paalc_dir = tmp_path / 'm1_paalc'
    paalc_dir.mkdir()
    c_pp = dc.replace(bundle.preprocess, include_dirs=(inc_py, *bundle.preprocess.include_dirs))
    c_cfg = CompileConfig(target=bundle.target, preprocess=c_pp, pic=True)
    c_driver = CompilerDriver()
    paalc_host = c_driver.compile_unit(
        SourceInput(filename='rt_host.c', source=_render_c_host_source(mod_paalc, tu_decls)),
        config=c_cfg,
        vfs=bundle.build_vfs(),
    )
    linked_1 = ext_compiler.link_tus(
        (
            LinkInput(name='rt_host.o', asm_module=paalc_host.unit.asm_module),
            words_tu,
            math_tu,
            reg_tu,
        ),
        py_module_name=mod_paalc,
        bundle=bundle,
    )
    (paalc_dir / f'{mod_paalc}{ext_suffix}').write_bytes(linked_1.data)
    _verify_loaded_extension(paalc_dir, mod_paalc)

    # =========================================================================
    # Matrix 2 & 3: Host `cc -c -fPIC` compiles `rt_host.c`, linked with `x.llpy2` `.o`s
    # via BOTH (2) our pure-Python `ElfLinker` AND (3) host `cc -shared`!
    # =========================================================================
    cc = shutil.which('cc') or shutil.which('gcc') or shutil.which('clang')
    assert cc is not None, 'expected host C compiler (cc/gcc/clang) to be available'

    # Write the x.llpy2 ELF64 `.o` files to disk for host-linker interoperability.
    obj_dir = tmp_path / 'llpy2_objs'
    obj_dir.mkdir()
    words_o = obj_dir / 'words_tu.o'
    math_o = obj_dir / 'math_tu.o'
    reg_o = obj_dir / '_registry.o'
    words_o.write_bytes(words_tu.object_bytes)
    math_o.write_bytes(math_tu.object_bytes)
    reg_o.write_bytes(reg_tu.object_bytes)

    # Matrix 2: Host `cc -c -fPIC` -> `.o` bytes + `x.llpy2` `.o` bytes -> our pure-Python `ElfLinker`!
    mod_cc_elf = 'hybrid_hostcc_elflink'
    m2_dir = tmp_path / 'm2_hostcc_elflink'
    m2_dir.mkdir()
    host_c_2 = m2_dir / 'rt_host.c'
    host_o_2 = m2_dir / 'rt_host.o'
    host_c_2.write_text(_render_c_host_source(mod_cc_elf, tu_decls))
    cc_res_2 = subprocess.run(
        [cc, '-std=gnu11', '-O2', '-fPIC', f'-I{inc_py}', '-c', str(host_c_2), '-o', str(host_o_2)],
        check=False,
        capture_output=True,
        text=True,
    )
    assert cc_res_2.returncode == 0, f'host cc -c failed:\n{cc_res_2.stderr}'

    linked_2 = ext_compiler.link_tus(
        (
            LinkInput(name='rt_host.o', raw_bytes=host_o_2.read_bytes()),
            words_tu,
            math_tu,
            reg_tu,
        ),
        py_module_name=mod_cc_elf,
        bundle=bundle,
        use_raw_bytes=True,
    )
    (m2_dir / f'{mod_cc_elf}{ext_suffix}').write_bytes(linked_2.data)
    _verify_loaded_extension(m2_dir, mod_cc_elf)

    # Matrix 3: Host `cc -c -fPIC` + `x.llpy2` `.o` files -> Host `cc -shared`!
    mod_cc_ld = 'hybrid_hostcc_hostld'
    m3_dir = tmp_path / 'm3_hostcc_hostld'
    m3_dir.mkdir()
    host_c_3 = m3_dir / 'rt_host.c'
    host_o_3 = m3_dir / 'rt_host.o'
    so_3 = m3_dir / f'{mod_cc_ld}{ext_suffix}'
    host_c_3.write_text(_render_c_host_source(mod_cc_ld, tu_decls))

    cc_res_3 = subprocess.run(
        [cc, '-std=gnu11', '-O2', '-fPIC', f'-I{inc_py}', '-c', str(host_c_3), '-o', str(host_o_3)],
        check=False,
        capture_output=True,
        text=True,
    )
    assert cc_res_3.returncode == 0, f'host cc -c failed:\n{cc_res_3.stderr}'

    ld_res_3 = subprocess.run(
        [cc, '-shared', str(host_o_3), str(words_o), str(math_o), str(reg_o), '-o', str(so_3)],
        check=False,
        capture_output=True,
        text=True,
    )
    assert ld_res_3.returncode == 0, f'host cc -shared failed:\n{ld_res_3.stderr}'
    _verify_loaded_extension(m3_dir, mod_cc_ld)

    # Matrix 4: `paal.tools.c` compiles `rt_host.c` + `x.llpy2` `.o` files -> Host `cc -shared`!
    mod_paalc_ld = 'hybrid_paalc_hostld'
    m4_dir = tmp_path / 'm4_paalc_hostld'
    m4_dir.mkdir()
    paalc_host_4 = c_driver.compile_unit(
        SourceInput(filename='rt_host.c', source=_render_c_host_source(mod_paalc_ld, tu_decls)),
        config=c_cfg,
        vfs=bundle.build_vfs(),
    )
    host_o_4 = m4_dir / 'rt_host.o'
    host_o_4.write_bytes(paalc_host_4.object_bytes)
    so_4 = m4_dir / f'{mod_paalc_ld}{ext_suffix}'
    ld_res_4 = subprocess.run(
        [cc, '-shared', str(host_o_4), str(words_o), str(math_o), str(reg_o), '-o', str(so_4)],
        check=False,
        capture_output=True,
        text=True,
    )
    assert ld_res_4.returncode == 0, f'host cc -shared (paal.tools.c + llpy2) failed:\n{ld_res_4.stderr}'
    _verify_loaded_extension(m4_dir, mod_paalc_ld)
