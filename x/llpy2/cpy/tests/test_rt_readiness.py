"""
`paal/_rt` drop-in readiness tests strictly inside `x.llpy2` (zero modifications to `paal/_rt`):
  1. `python -m x.llpy2.cimport` and `python -m x.llpy2.cpy --profile rt` CLI generating fingerprinted `.abi.json`
     snapshots and `.pyi` stubs, plus fail-closed `AbiFingerprint` verification.
  2. Full CPython extension glue: `@pyfunc(keywords=True)` with default values (int/float/bool/C-str/PyObj),
     `@pyfunc(pass_module=True)` + PEP-3121 `state_struct` (`m_size`/`m_traverse`/`m_clear`/`m_free`/`module_exec`),
     `@pyclass` keyword `__init__`, `@pyprop` + `@pyprop.setter`, `__repr__`, `__call__`, `__len__`, `__getitem__`,
     `__setitem__`, `__iter__`/`__next__`, and `@pyclass(gc=True)` cycle collection (`__traverse__`/`__clear__`).
  3. Wave-1 `paal/_rt` shadow ports built from the fingerprinted `rt` `.abi.json` snapshot:
     - `ShadowRawWords` (matching `paal._rt.RawWords` with `nwords=` kwarg + indexing + `len()`)
     - `ShadowCodeMemory` (matching `paal._rt.CodeMemory` with `mmap`/`mprotect`/`munmap`, `pool='stubs'` default,
       affine `PyBufferGuard` zero-leak buffer access, and live machine-code execution!)
     - `ShadowVirtPool` (matching `paal/_rt/virtpool.c` with `thread_local` + `PyCapsule_New` thread-exit cleanup!).
"""
import ast
import json
import subprocess
import sys
import sysconfig
from pathlib import Path

import pytest

from ...cimport import AbiFingerprint
from ...cimport import CHeaderModule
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
from ...decls import sizeof
from ...decls import thread_local
from ...errors import CImportError
from ...types import Atomic
from ...types import ConstPtr
from ...types import FnPtr
from ...types import Ptr
from ...types import Ref
from ...types import bool_
from ...types import c_char
from ...types import f64
from ...types import i32
from ...types import i64
from ...types import struct
from ...types import u8
from ...types import u64
from ...types import void
from .. import Py_DecRef
from .. import Py_IncRef
from .. import PyBufferGuard
from .. import PyCapsule_GetPointer
from .. import PyCapsule_IsValid
from .. import PyCapsule_New
from .. import PyCStr
from .. import PyDict_GetItemString
from .. import PyDict_SetItemString
from .. import PyErr_Clear
from .. import PyErr_SetString
from .. import PyExc_IndexError
from .. import PyExc_MemoryError
from .. import PyExc_RuntimeError
from .. import PyExc_ValueError
from .. import PyExtensionCompiler
from .. import PyLong_FromLongLong
from .. import PyModule_GetState
from .. import PyObj
from .. import PyRef
from .. import PyThreadState_GetDict
from .. import pyclass
from .. import pyfunc
from .. import pymethod
from .. import pyprop


##
# Test 1: `python -m x.llpy2.cimport` and `python -m x.llpy2.cpy` CLI + `AbiFingerprint` verification.


def test_cimport_cli_and_cpython_abi_fingerprint_verification(tmp_path: Path) -> None:
    # 1. Generic C header CLI (`python -m x.llpy2.cimport`).
    hdr_path = tmp_path / 'sample.h'
    hdr_path.write_text(
        '#define SAMPLE_MAGIC 42\n'
        'typedef struct SampleBox { long a; int b; } SampleBox;\n'
        'long sample_fn(const SampleBox *p);\n',
    )
    sample_json = tmp_path / 'sample.abi.json'
    sample_pyi = tmp_path / 'sample.pyi'

    proc = subprocess.run(
        [
            sys.executable, '-m', 'x.llpy2.cimport',
            '--header', str(hdr_path),
            '--struct', 'SampleBox',
            '--func', 'sample_fn',
            '--macro', 'SAMPLE_MAGIC',
            '--out-json', str(sample_json),
            '--out-pyi', str(sample_pyi),
        ],
        check=False,
        capture_output=True,
        text=True,
    )
    assert proc.returncode == 0, f'cimport CLI failed:\n{proc.stderr}'
    assert sample_json.is_file() and sample_pyi.is_file()
    ast.parse(sample_pyi.read_text())

    vproc = subprocess.run(
        [sys.executable, '-m', 'x.llpy2.cimport', '--verify', str(sample_json)],
        check=False,
        capture_output=True,
        text=True,
    )
    assert vproc.returncode == 0, f'cimport --verify failed:\n{vproc.stderr}'

    loaded = CHeaderModule.from_json(sample_json.read_text(), verify_fingerprint=True)
    assert loaded.sizeof('SampleBox') == 16
    assert loaded.const('SAMPLE_MAGIC') == 42

    # 2. CPython `rt` profile CLI (`python -m x.llpy2.cpy --profile rt`).
    rt_json = tmp_path / 'rt.abi.json'
    rt_pyi = tmp_path / 'rt.pyi'
    cproc = subprocess.run(
        [
            sys.executable, '-m', 'x.llpy2.cpy',
            '--profile', 'rt',
            '--out-json', str(rt_json),
            '--out-pyi', str(rt_pyi),
        ],
        check=False,
        capture_output=True,
        text=True,
    )
    assert cproc.returncode == 0, f'cpy CLI failed:\n{cproc.stderr}'
    ast.parse(rt_pyi.read_text())

    vcproc = subprocess.run(
        [sys.executable, '-m', 'x.llpy2.cpy', '--verify', str(rt_json)],
        check=False,
        capture_output=True,
        text=True,
    )
    assert vcproc.returncode == 0, f'cpy --verify failed:\n{vcproc.stderr}'

    # 3. Fail-closed fingerprint verification rejects tampered Python version, GIL mode, or sizeof(PyObject).
    raw = json.loads(rt_json.read_text())
    assert raw['fingerprint']['py_version_hex'] == sys.hexversion
    assert raw['fingerprint']['py_gil_disabled'] is True
    assert raw['fingerprint']['sizeof_pyobject'] == object.__basicsize__

    bad_ver = json.loads(json.dumps(raw))
    bad_ver['fingerprint']['py_version_hex'] = 0x030E00F0
    with pytest.raises(CImportError, match='py_version_hex'):
        CHeaderModule.from_snapshot(bad_ver, verify_fingerprint=True)

    bad_gil = json.loads(json.dumps(raw))
    bad_gil['fingerprint']['py_gil_disabled'] = False
    with pytest.raises(CImportError, match='py_gil_disabled'):
        CHeaderModule.from_snapshot(bad_gil, verify_fingerprint=True)

    bad_sz = json.loads(json.dumps(raw))
    bad_sz['fingerprint']['sizeof_pyobject'] = 16
    with pytest.raises(CImportError, match='sizeof_pyobject'):
        CHeaderModule.from_snapshot(bad_sz, verify_fingerprint=True)

    # Explicit expected AbiFingerprint check works too.
    CHeaderModule.from_snapshot(raw, verify_fingerprint=AbiFingerprint(
        target=raw['fingerprint']['target'],
        py_version_hex=sys.hexversion,
        py_gil_disabled=True,
        sizeof_pyobject=object.__basicsize__,
    ))


##
# Test 2: Rich `x.llpy2.cpy` glue (kwargs, defaults, C-str, setters, protocols, GC cycles, PEP-3121 state).


_c_strcmp = extern_fn('strcmp', (ConstPtr[c_char], ConstPtr[c_char]), i32)
_c_calloc = extern_fn('calloc', (u64, u64), Ptr[void])
_c_free = extern_fn('free', (Ptr[void],), void)
_c_memcpy = extern_fn('memcpy', (Ptr[void], Ptr[void], u64), Ptr[void])

_g_gc_deallocs = global_var('_g_gc_deallocs', Atomic[u64], init=0)


@struct
class MiniModState:
    counter: i64
    tag: ConstPtr[c_char]
    held_obj: PyObj


@fn(export=False)
def _mod_exec_hook(mod: PyObj) -> i32:
    st: Ref[MiniModState] = cast(Ref[MiniModState], PyModule_GetState(mod))
    st.counter = 100
    st.tag = cstr('init_ok')
    st.held_obj = cast(PyObj, 0)
    return 0


@fn(export=False)
def _mod_traverse(mod: PyObj, visit: FnPtr[[PyObj, Ptr[void]], i32], arg: Ptr[void]) -> i32:
    st: Ref[MiniModState] = cast(Ref[MiniModState], PyModule_GetState(mod))
    if cast(u64, st) != 0 and cast(u64, st.held_obj) != 0:
        rc: i32 = visit(st.held_obj, arg)
        if rc != 0:
            return rc
    return 0


@fn(export=False)
def _mod_clear(mod: PyObj) -> i32:
    st: Ref[MiniModState] = cast(Ref[MiniModState], PyModule_GetState(mod))
    if cast(u64, st) != 0 and cast(u64, st.held_obj) != 0:
        old = st.held_obj
        st.held_obj = cast(PyObj, 0)
        Py_DecRef(old)
    return 0


@fn(export=False)
def _mod_free(mod: Ptr[void]) -> void:
    _mod_clear(cast(PyObj, mod))


@pyfunc(pass_module=True, keywords=True)
def state_bump(mod: PyObj, delta: i64 = 1) -> i64:
    st: Ref[MiniModState] = cast(Ref[MiniModState], PyModule_GetState(mod))
    st.counter += delta
    return st.counter


@pyfunc(pass_module=True)
def state_tag(mod: PyObj) -> ConstPtr[c_char]:
    st: Ref[MiniModState] = cast(Ref[MiniModState], PyModule_GetState(mod))
    return st.tag


@pyfunc(pass_module=True)
def state_set_obj(mod: PyObj, obj: PyObj) -> void:
    st: Ref[MiniModState] = cast(Ref[MiniModState], PyModule_GetState(mod))
    old = st.held_obj
    if cast(u64, obj) != 0:
        Py_IncRef(obj)
    st.held_obj = obj
    if cast(u64, old) != 0:
        Py_DecRef(old)


@pyfunc(keywords=True)
def kw_compute(a: i64, b: i64 = 10, scale: f64 = 2.0, flag: bool_ = False, mode: PyCStr = 'add') -> f64:
    base: i64 = (a - b) if _c_strcmp(mode, cstr('sub')) == 0 else (a + b)
    res: f64 = f64(base) * scale
    if flag:
        res += 0.5
    return res


@pyfunc
def get_gc_deallocs() -> u64:
    return atomic_load(addr_of(_g_gc_deallocs), relaxed)


@pyclass(doc='Exercise kwargs __init__, @pyprop.setter, __repr__, __call__, __len__, indexing, and iteration.')
class FancyRange:
    _cur: i64
    _stop: i64
    _step: i64

    def __init__(self: Ref[FancyRange], stop: i64, start: i64 = 0, step: i64 = 1) -> void:
        if step <= 0:
            PyErr_SetString(PyExc_ValueError, cstr('step must be > 0'))
            return
        self._cur = start
        self._stop = stop
        self._step = step

    @pyprop(name='step', doc='Current step size.')
    def get_step(self: Ref[FancyRange]) -> i64:
        return self._step

    @pyprop.setter('step')
    def set_step(self: Ref[FancyRange], val: i64) -> void:
        if val <= 0:
            PyErr_SetString(PyExc_ValueError, cstr('step must be > 0'))
            return
        self._step = val

    def __repr__(self: Ref[FancyRange]) -> PyCStr:
        return cstr('<FancyRange>')

    def __len__(self: Ref[FancyRange]) -> i64:
        if self._stop <= self._cur:
            return 0
        return (self._stop - self._cur + self._step - 1) // self._step

    def __getitem__(self: Ref[FancyRange], idx: i64) -> i64:
        n = self.__len__()
        if idx < 0 or idx >= n:
            PyErr_SetString(PyExc_IndexError, cstr('index out of range'))
            return 0
        return self._cur + idx * self._step

    def __setitem__(self: Ref[FancyRange], idx: i64, val: i64) -> void:
        if idx == 0:
            self._cur = val
            return
        if idx == 1:
            self._stop = val
            return
        PyErr_SetString(PyExc_IndexError, cstr('setitem supports slot 0 (cur) or 1 (stop)'))

    def __call__(self: Ref[FancyRange], x: i64, bias: i64 = 0) -> i64:
        return x * self._step + bias

    def __iter__(self: Ref[FancyRange]) -> PyObj:
        self_obj = cast(PyObj, self)
        Py_IncRef(self_obj)
        return self_obj

    def __next__(self: Ref[FancyRange]) -> PyObj:
        if self._cur >= self._stop:
            return cast(PyObj, 0)
        val = self._cur
        self._cur += self._step
        return PyLong_FromLongLong(val)


@pyclass(gc=True, doc='GC-tracked reference holder verifying Py_tp_traverse / Py_tp_clear cycle collection.')
class GcBox:
    _child: PyObj

    def __init__(self: Ref[GcBox], child: PyObj = None) -> void:  # type: ignore[assignment]
        if cast(u64, child) != 0:
            Py_IncRef(child)
        self._child = child

    def __traverse__(self: Ref[GcBox], visit: FnPtr[[PyObj, Ptr[void]], i32], arg: Ptr[void]) -> i32:
        if cast(u64, self._child) != 0:
            return visit(self._child, arg)
        return 0

    def __clear__(self: Ref[GcBox]) -> i32:
        old = self._child
        self._child = cast(PyObj, 0)
        if cast(u64, old) != 0:
            Py_DecRef(old)
        return 0

    def __del__(self: Ref[GcBox]) -> void:
        old = self._child
        self._child = cast(PyObj, 0)
        if cast(u64, old) != 0:
            Py_DecRef(old)
        atomic_fetch_add(addr_of(_g_gc_deallocs), 1, relaxed)

    @pyprop(name='child')
    def get_child(self: Ref[GcBox]) -> PyObj:
        if cast(u64, self._child) == 0:
            PyErr_SetString(PyExc_ValueError, cstr('child is unset'))
            return cast(PyObj, 0)
        Py_IncRef(self._child)
        return self._child

    @pyprop.setter('child')
    def set_child(self: Ref[GcBox], obj: PyObj) -> void:
        old = self._child
        if cast(u64, obj) != 0:
            Py_IncRef(obj)
        self._child = obj
        if cast(u64, old) != 0:
            Py_DecRef(old)


def test_cpy_glue_kwargs_defaults_cstr_prop_setters_protocols_gc_and_pep3121(tmp_path: Path) -> None:
    snap_path = tmp_path / 'glue.abi.json'
    proc_snap = subprocess.run(
        [sys.executable, '-m', 'x.llpy2.cpy', '--profile', 'glue', '--out-json', str(snap_path)],
        check=False,
        capture_output=True,
        text=True,
    )
    assert proc_snap.returncode == 0, proc_snap.stderr
    py_snap = CHeaderModule.from_json(snap_path.read_text(), verify_fingerprint=True)

    ext_compiler = PyExtensionCompiler()
    _, linked = ext_compiler.build_extension(
        py_module_name='llpy2_rich_glue',
        py_header=py_snap,
        py_classes=(FancyRange, GcBox),
        globals_=(_g_gc_deallocs,),
        externs=(
            _c_strcmp,
            PyErr_SetString,
            PyLong_FromLongLong,
            Py_IncRef,
            Py_DecRef,
            PyModule_GetState,
        ),
        functions=(state_bump, state_tag, state_set_obj, kw_compute, get_gc_deallocs),
        state_struct=MiniModState,
        module_exec=_mod_exec_hook,
        module_traverse=_mod_traverse,
        module_clear=_mod_clear,
        module_free=_mod_free,
        module_doc='Rich glue feature showcase.',
    )

    ext_suffix = sysconfig.get_config_var('EXT_SUFFIX') or '.so'
    (tmp_path / f'llpy2_rich_glue{ext_suffix}').write_bytes(linked.data)

    probe = f"""
import gc, sys
sys.path.insert(0, {str(tmp_path)!r})
import llpy2_rich_glue as m

# 1. PEP-3121 per-module state + Py_mod_exec hook
assert m.state_tag() == 'init_ok'
assert m.state_bump() == 101
assert m.state_bump(delta=9) == 110
marker = ['held']
rc0 = sys.getrefcount(marker)
m.state_set_obj(marker)
assert sys.getrefcount(marker) == rc0 + 1
m.state_set_obj(None)
assert sys.getrefcount(marker) == rc0

# 2. @pyfunc(keywords=True) with int/float/bool/C-str defaults and strict TypeError checks
assert m.kw_compute(5) == 30.0
assert m.kw_compute(5, mode='sub', scale=3.0, flag=True) == -14.5
assert m.kw_compute(a=20, b=4, mode='sub') == 32.0
for bad in (
    lambda: m.kw_compute(),
    lambda: m.kw_compute(1, a=2),
    lambda: m.kw_compute(1, bogus=3),
    lambda: m.kw_compute(1, 2, 3, 4, 'add', 6),
):
    try:
        bad()
        raise AssertionError('expected TypeError')
    except TypeError:
        pass

# 3. @pyclass kwargs __init__, @pyprop.setter, __repr__, __call__, __len__, __getitem__, __setitem__, iter/next
r = m.FancyRange(stop=10, start=2, step=2)
assert repr(r) == '<FancyRange>'
assert len(r) == 4
assert r[0] == 2 and r[3] == 8
assert r(5) == 10 and r(5, bias=7) == 17
r.step = 3
assert r.step == 3 and r(5, bias=1) == 16
try:
    r.step = 0
    raise AssertionError('expected ValueError')
except ValueError:
    pass
try:
    del r.step
    raise AssertionError('expected AttributeError')
except AttributeError:
    pass
r[0] = 1
r[1] = 10
assert list(r) == [1, 4, 7]

# 4. @pyclass(gc=True) cyclic reference collection via __traverse__ + __clear__
before_del = m.get_gc_deallocs()
a = m.GcBox()
b = m.GcBox(a)
a.child = b
assert gc.is_tracked(a) and gc.is_tracked(b)
del a, b
gc.collect()
assert m.get_gc_deallocs() == before_del + 2, f'cycle leaked: {{m.get_gc_deallocs()}} vs {{before_del}}'
print('RICH_GLUE_OK')
"""
    proc = subprocess.run([sys.executable, '-c', probe], check=False, capture_output=True, text=True)
    assert proc.returncode == 0, f'rich glue failed:\nSTDOUT:\n{proc.stdout}\nSTDERR:\n{proc.stderr}'
    assert 'RICH_GLUE_OK' in proc.stdout


##
# Test 3: Wave-1 `paal/_rt` shadow ports (`ShadowRawWords`, `ShadowCodeMemory` w/ `PyBufferGuard`, `ShadowVirtPool`).


_c_mmap = extern_fn('mmap', (Ptr[void], u64, i32, i32, i32, i64), Ptr[void])
_c_mprotect = extern_fn('mprotect', (Ptr[void], u64, i32), i32)
_c_munmap = extern_fn('munmap', (Ptr[void], u64), i32)

_PROT_READ = 1
_PROT_WRITE = 2
_PROT_EXEC = 4
_MAP_PRIVATE = 2
_MAP_ANONYMOUS = 0x20


@pyclass(doc='Shadow port of paal._rt.RawWords with keyword nwords=, indexing, and len().')
class ShadowRawWords:
    _buf: Ptr[Atomic[u64]]
    _nwords: i64

    def __init__(self: Ref[ShadowRawWords], nwords: i64) -> void:
        if nwords < 0:
            PyErr_SetString(PyExc_ValueError, cstr('nwords must be >= 0'))
            return
        self._nwords = nwords
        if nwords > 0:
            self._buf = cast(Ptr[Atomic[u64]], _c_calloc(u64(nwords), 8))
            if cast(u64, self._buf) == 0:
                PyErr_SetString(PyExc_MemoryError, cstr('calloc failed'))
        else:
            self._buf = cast(Ptr[Atomic[u64]], 0)

    def __del__(self: Ref[ShadowRawWords]) -> void:
        if cast(u64, self._buf) != 0:
            _c_free(cast(Ptr[void], self._buf))
            self._buf = cast(Ptr[Atomic[u64]], 0)
            self._nwords = 0

    @pyprop(name='addr')
    def get_addr(self: Ref[ShadowRawWords]) -> u64:
        return cast(u64, self._buf)

    @pyprop(name='nwords')
    def get_nwords(self: Ref[ShadowRawWords]) -> i64:
        return self._nwords

    def __len__(self: Ref[ShadowRawWords]) -> i64:
        return self._nwords

    def __getitem__(self: Ref[ShadowRawWords], idx: i64) -> u64:
        if idx < 0 or idx >= self._nwords or cast(u64, self._buf) == 0:
            PyErr_SetString(PyExc_IndexError, cstr('ShadowRawWords index out of range'))
            return 0
        return atomic_load(addr_of(self._buf[idx]), relaxed)

    def __setitem__(self: Ref[ShadowRawWords], idx: i64, val: u64) -> void:
        if idx < 0 or idx >= self._nwords or cast(u64, self._buf) == 0:
            PyErr_SetString(PyExc_IndexError, cstr('ShadowRawWords index out of range'))
            return
        atomic_store(addr_of(self._buf[idx]), val, relaxed)

    @pymethod
    def write_u64(self: Ref[ShadowRawWords], idx: i64, val: u64) -> void:
        self.__setitem__(idx, val)

    @pymethod
    def read_u64(self: Ref[ShadowRawWords], idx: i64) -> u64:
        return self.__getitem__(idx)


@pyclass(doc='Shadow port of paal._rt.CodeMemory using mmap/mprotect/munmap and affine PyBufferGuard.')
class ShadowCodeMemory:
    _base: Ptr[u8]
    _size: i64
    _map_size: u64
    _executable: bool_
    _pool_kind: i32

    def __init__(self: Ref[ShadowCodeMemory], size: i64, pool: PyCStr = 'stubs') -> void:
        if size <= 0:
            PyErr_SetString(PyExc_ValueError, cstr('size must be > 0'))
            return

        if _c_strcmp(pool, cstr('stubs')) == 0:
            self._pool_kind = 0
        elif _c_strcmp(pool, cstr('transient')) == 0:
            self._pool_kind = 1
        elif _c_strcmp(pool, cstr('optimized')) == 0:
            self._pool_kind = 2
        else:
            PyErr_SetString(PyExc_ValueError, cstr('invalid pool name'))
            return

        map_sz: u64 = (u64(size) + u64(4095)) & (~u64(4095))
        raw = _c_mmap(
            cast(Ptr[void], 0),
            map_sz,
            _PROT_READ | _PROT_WRITE,
            _MAP_PRIVATE | _MAP_ANONYMOUS,
            -1,
            0,
        )
        if cast(i64, raw) == -1:
            PyErr_SetString(PyExc_MemoryError, cstr('mmap failed'))
            return

        self._base = cast(Ptr[u8], raw)
        self._size = size
        self._map_size = map_sz
        self._executable = False

    def __del__(self: Ref[ShadowCodeMemory]) -> void:
        if cast(u64, self._base) != 0:
            _c_munmap(cast(Ptr[void], self._base), self._map_size)
            self._base = cast(Ptr[u8], 0)
            self._size = 0
            self._map_size = 0

    @pyprop(name='addr')
    def get_addr(self: Ref[ShadowCodeMemory]) -> u64:
        return cast(u64, self._base)

    @pyprop(name='size')
    def get_size(self: Ref[ShadowCodeMemory]) -> i64:
        return self._size

    @pyprop(name='map_size')
    def get_map_size(self: Ref[ShadowCodeMemory]) -> u64:
        return self._map_size

    @pyprop(name='executable')
    def get_executable(self: Ref[ShadowCodeMemory]) -> bool_:
        return self._executable

    @pyprop(name='pool')
    def get_pool(self: Ref[ShadowCodeMemory]) -> ConstPtr[c_char]:
        if self._pool_kind == 1:
            return cstr('transient')
        if self._pool_kind == 2:
            return cstr('optimized')
        return cstr('stubs')

    @pymethod(doc='Write buffer bytes at offset using affine PyBufferGuard (auto-PyBuffer_Release on all exits!).')
    def write(self: Ref[ShadowCodeMemory], offset: i64, data: PyObj) -> void:
        if self._executable:
            PyErr_SetString(PyExc_RuntimeError, cstr('CodeMemory is already executable'))
            return

        with PyBufferGuard.acquire(data) as view:
            if not view.ok():
                return
            blen: i64 = view.len()
            if offset < 0 or blen < 0 or offset + blen > self._size:
                PyErr_SetString(PyExc_ValueError, cstr('write exceeds CodeMemory bounds'))
                return
            if blen > 0:
                dst = cast(Ptr[void], addr_of(self._base[offset]))
                _c_memcpy(dst, cast(Ptr[void], view.data()), u64(blen))

    @pymethod
    def make_executable(self: Ref[ShadowCodeMemory]) -> void:
        if self._executable:
            return
        rc: i32 = _c_mprotect(cast(Ptr[void], self._base), self._map_size, _PROT_READ | _PROT_EXEC)
        if rc != 0:
            PyErr_SetString(PyExc_RuntimeError, cstr('mprotect failed'))
            return
        self._executable = True


# Shadow port of `paal/_rt/virtpool.c`: per-thread `thread_local` pointer + `PyCapsule_New` destructor cleanup!
@struct
class ShadowVirtPoolRec:
    tag: i64
    alloc_count: i64


_tls_vpool = thread_local('_tls_vpool', Ptr[ShadowVirtPoolRec], init=0)
_g_vpool_created = global_var('_g_vpool_created', Atomic[u64], init=0)
_g_vpool_destroyed = global_var('_g_vpool_destroyed', Atomic[u64], init=0)


@fn(export=False)
def _vpool_capsule_destroy(cap: PyObj) -> void:
    global _tls_vpool
    raw = PyCapsule_GetPointer(cap, cstr('llpy2.shadow.virt_pool'))
    if cast(u64, raw) == 0:
        PyErr_Clear()
        return
    pool = cast(Ptr[ShadowVirtPoolRec], raw)
    if cast(u64, _tls_vpool) == cast(u64, pool):
        _tls_vpool = cast(Ptr[ShadowVirtPoolRec], 0)
    _c_free(raw)
    atomic_fetch_add(addr_of(_g_vpool_destroyed), 1, relaxed)


@pyfunc
def vpool_bump(delta: i64) -> i64:
    global _tls_vpool
    pool = _tls_vpool
    if cast(u64, pool) == 0:
        tdict = PyThreadState_GetDict()
        if cast(u64, tdict) == 0:
            PyErr_Clear()
            return -1

        existing = PyDict_GetItemString(tdict, cstr('_llpy2_shadow_vpool'))
        if cast(u64, existing) != 0 and PyCapsule_IsValid(existing, cstr('llpy2.shadow.virt_pool')) != 0:
            pool = cast(Ptr[ShadowVirtPoolRec], PyCapsule_GetPointer(existing, cstr('llpy2.shadow.virt_pool')))
            _tls_vpool = pool
        else:
            raw = _c_calloc(1, sizeof(ShadowVirtPoolRec))
            if cast(u64, raw) == 0:
                return -1
            dtor = cast(Ptr[void], _vpool_capsule_destroy)
            with PyRef(PyCapsule_New(raw, cstr('llpy2.shadow.virt_pool'), dtor)) as c:
                if cast(u64, c.ptr) == 0:
                    _c_free(raw)
                    PyErr_Clear()
                    return -1
                if PyDict_SetItemString(tdict, cstr('_llpy2_shadow_vpool'), c.ptr) < 0:
                    PyErr_Clear()
                    return -1
            pool = cast(Ptr[ShadowVirtPoolRec], raw)
            _tls_vpool = pool
            atomic_fetch_add(addr_of(_g_vpool_created), 1, relaxed)

    pool.deref.alloc_count += delta
    return pool.deref.alloc_count


@pyfunc
def vpool_stats() -> i64:
    created = atomic_load(addr_of(_g_vpool_created), relaxed)
    destroyed = atomic_load(addr_of(_g_vpool_destroyed), relaxed)
    return i64((created << 32) | (destroyed & u64(0xFFFFFFFF)))


def test_rt_wave1_shadow_rawwords_codememory_virtpool_reclaim(tmp_path: Path) -> None:
    snap_path = tmp_path / 'rt.abi.json'
    proc_snap = subprocess.run(
        [sys.executable, '-m', 'x.llpy2.cpy', '--profile', 'rt', '--out-json', str(snap_path)],
        check=False,
        capture_output=True,
        text=True,
    )
    assert proc_snap.returncode == 0, proc_snap.stderr
    rt_snap = CHeaderModule.from_json(snap_path.read_text(), verify_fingerprint=True)

    ext_compiler = PyExtensionCompiler()
    _, linked = ext_compiler.build_extension(
        py_module_name='llpy2_rt_wave1',
        py_header=rt_snap,
        structs=(ShadowVirtPoolRec,),
        py_classes=(ShadowRawWords, ShadowCodeMemory),
        globals_=(_tls_vpool, _g_vpool_created, _g_vpool_destroyed),
        externs=(
            _c_strcmp,
            _c_calloc,
            _c_free,
            _c_memcpy,
            _c_mmap,
            _c_mprotect,
            _c_munmap,
            PyErr_SetString,
            PyErr_Clear,
            Py_DecRef,
            PyCapsule_New,
            PyCapsule_GetPointer,
            PyCapsule_IsValid,
            PyThreadState_GetDict,
            PyDict_GetItemString,
            PyDict_SetItemString,
        ),
        functions=(_vpool_capsule_destroy, vpool_bump, vpool_stats),
        module_doc='Wave-1 paal._rt shadow ports compiled from fingerprinted rt.abi.json.',
    )

    ext_suffix = sysconfig.get_config_var('EXT_SUFFIX') or '.so'
    (tmp_path / f'llpy2_rt_wave1{ext_suffix}').write_bytes(linked.data)

    probe = f"""
import ctypes, sys, threading
sys.path.insert(0, {str(tmp_path)!r})

from paal import _rt
from paal.mir.backend import assemble as mir_assemble
from paal.mir.builder import FunctionBuilder
from paal.mir.nodes import Ty
from paal.tools.c.targets import host_target

gil_before = sys._is_gil_enabled() if hasattr(sys, '_is_gil_enabled') else True
import llpy2_rt_wave1 as m
gil_after = sys._is_gil_enabled() if hasattr(sys, '_is_gil_enabled') else True
assert gil_before == gil_after

# 1. ShadowRawWords parity with real paal._rt.RawWords (including keyword `nwords=` & indexing!)
real_rw = _rt.RawWords(nwords=8)
shad_rw = m.ShadowRawWords(nwords=8)
assert shad_rw.nwords == real_rw.nwords == len(shad_rw) == 8
assert shad_rw.addr != 0
for i in range(8):
    v = (i + 1) * 0x101010101
    real_rw.write_u64(i, v)
    shad_rw[i] = v
    assert shad_rw.read_u64(i) == shad_rw[i] == real_rw.read_u64(i) == v

# 2. ShadowCodeMemory parity with real paal._rt.CodeMemory + affine PyBufferGuard zero-leak check!
fb = FunctionBuilder('add_mul', ret=Ty.L, params=[(Ty.L, 'x'), (Ty.L, 'y')])
fb.block('entry')
fb.ret(fb.add(fb.mul(fb.param('x'), 7, ty=Ty.L), fb.param('y'), ty=Ty.L))
code = mir_assemble(fb.fn, arch=host_target().arch.value)

real_cm = _rt.CodeMemory(len(code), pool='stubs')
real_cm.write(0, code)
real_cm.make_executable()

shad_cm = m.ShadowCodeMemory(len(code), pool='stubs')
assert shad_cm.size == len(code) and shad_cm.pool == 'stubs' and not shad_cm.executable
ba = bytearray(code)
# Trigger an OOB error path first, then verify bytearray wasn't left locked (PyBuffer_Release ran!).
try:
    shad_cm.write(len(code), ba)
    raise AssertionError('expected ValueError')
except ValueError:
    pass
ba.append(0)  # Raises BufferError immediately if PyBufferGuard leaked!
ba.pop()

shad_cm.write(0, ba)
ba.append(0)  # Also released on happy path!
shad_cm.make_executable()
assert shad_cm.executable is True

f_real = ctypes.CFUNCTYPE(ctypes.c_int64, ctypes.c_int64, ctypes.c_int64)(real_cm.addr)
f_shad = ctypes.CFUNCTYPE(ctypes.c_int64, ctypes.c_int64, ctypes.c_int64)(shad_cm.addr)
for x, y in ((0, 5), (6, 9), (-4, 100)):
    assert f_shad(x, y) == f_real(x, y) == x * 7 + y

# 3. ShadowVirtPool: real TLS + PyCapsule_New per-thread cleanup across 4 worker threads!
results = [0, 0, 0, 0]
errors = []

def worker(tid):
    try:
        step = tid + 1
        last = 0
        for _ in range(50):
            last = m.vpool_bump(step)
        results[tid] = last
    except BaseException as exc:
        errors.append(exc)

threads = [threading.Thread(target=worker, args=(tid,)) for tid in range(4)]
for t in threads:
    t.start()
for t in threads:
    t.join()

assert not errors, f'worker errors: {{errors}}'
assert results == [50, 100, 150, 200], f'per-thread virtpool isolation failed: {{results}}'
stats = m.vpool_stats()
created = stats >> 32
destroyed = stats & 0xFFFFFFFF
assert created == 4 and destroyed == 4, (
    f'expected 4 created & 4 destroyed capsules on thread exit, got {{created}}/{{destroyed}}'
)
print('RT_WAVE1_OK')
"""
    proc = subprocess.run([sys.executable, '-c', probe], check=False, capture_output=True, text=True)
    assert proc.returncode == 0, f'rt wave1 failed:\nSTDOUT:\n{proc.stdout}\nSTDERR:\n{proc.stderr}'
    assert 'RT_WAVE1_OK' in proc.stdout
