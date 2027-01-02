"""
Tests for `x.llpy2.cpy.jit` drop-in `paal/llpy` adapter (`Llpy2JitAdapter`, `Llpy2StubRegistry`, `exact_type_addr`,
`CStrPinPool`):
  1. Static `exact_type_addr` validation & transitive `exact=` propagation through nested inlined helpers.
  2. `emit_inline` with `(Value, MType)` argument tuples, automatic `ScalarConst` folding into `spec=`, and
     `CStrPinPool` pinned string isolation.
  3. Multi-threaded single-flight `Llpy2StubRegistry` with recursive sub-stub resolution, `PreserveWrapperCache`
     integration, cycle detection, and `SymbolTable` interop.
"""
import ctypes
import threading
import types

import pytest

from paal import _rt
from paal.llpy.stubmem import StubMemoryStore
from paal.llpy.types import MTYPES as LL_MTYPES
from paal.mir.backend import assemble as mir_assemble
from paal.mir.builder import FunctionBuilder
from paal.mir.nodes import CC_PRESERVE_ALL
from paal.mir.nodes import Const
from paal.mir.nodes import Load
from paal.mir.nodes import ScalarConst
from paal.mir.nodes import Ty
from paal.symbols import SymbolTable
from paal.tools.c.targets import host_target

from ...backends.mir import PreserveSpec
from ...backends.mir import PreserveWrapperCache
from ...decls import CALL_CC_PRESERVE_ALL
from ...decls import cast
from ...decls import cstr
from ...decls import extern_fn
from ...decls import fn
from ...types import ConstPtr
from ...types import Ref
from ...types import c_char
from ...types import i32
from ...types import i64
from ...types import struct
from ...types import u64
from .. import CStrPinPool
from .. import Llpy2JitAdapter
from .. import Llpy2StubRegistry
from .. import PyObj
from .. import exact_type_addr


##
# 1. `exact_type_addr` validation & transitive nested `exact=` propagation.


@struct
class PyHdr:
    ob_tid: u64
    ob_flags: i32
    ob_ref_local: i32
    ob_ref_shared: i64
    ob_type: u64


@fn(export=False)
def _inner_check_type(inner_obj: Ref[PyHdr], want_tp: u64) -> i64:
    return 1 if inner_obj.ob_type == want_tp else 0


@fn(export=True)
def _outer_check_type(obj: Ref[PyHdr], want_tp: u64) -> i64:
    # Passes `obj` (both directly and via cast) into a nested helper: `exact={'obj': list}` must fold inside BOTH!
    a: i64 = _inner_check_type(obj, want_tp)
    b: i64 = _inner_check_type(cast(Ref[PyHdr], obj), want_tp)
    return a + b * 10


def test_exact_type_addr_and_transitive_nested_propagation() -> None:
    # Static immutable interpreter types succeed.
    for cls in (list, dict, frozendict, tuple, int, str, bytes):
        assert exact_type_addr(cls) == id(cls)

    # Heap classes and `types.ModuleType` are rejected (same contract as `paal/llpy`).
    class UserHeapClass:
        pass

    with pytest.raises(TypeError, match='not a type'):
        exact_type_addr(UserHeapClass)

    with pytest.raises(TypeError, match='not a type'):
        exact_type_addr(types.ModuleType)

    adapter = Llpy2JitAdapter(default_structs=(PyHdr,))
    arch = host_target().arch.value
    syms = SymbolTable(_rt.get_helper_addrs())

    fb = FunctionBuilder('caller_nested_exact', ret=Ty.L, params=[(Ty.L, 'obj'), (Ty.L, 'tp')])
    fb.block('entry')
    res = adapter.emit_inline(
        _outer_check_type,
        fb,
        syms,
        [(fb.param('obj'), LL_MTYPES['ptr']), (fb.param('tp'), LL_MTYPES['u64'])],
        exact={'obj': list},
        label_prefix='ex_',
    )
    assert res is not None
    fb.ret(res)

    all_insts = [inst for blk in fb.fn.blocks for inst in blk.insts]
    list_tp = id(list)
    const_hits = sum(
        1
        for inst in all_insts
        for fld in ('lhs', 'rhs', 'src', 'val')
        if isinstance(getattr(inst, fld, None), Const) and getattr(inst, fld).value == list_tp
    )
    # Both nested calls must fold `inner_obj.ob_type` directly to `Const(id(list))`!
    assert const_hits >= 2, f'expected >= 2 transitive exact folds to Const(id(list)), got {const_hits}'

    # Confirm no `Load` of `ob_type` at offset 24 from the object pointer was needed.
    # (Only local slot loads occur; check live execution produces 11 for id(list) and 0 for id(dict).)
    assert not any(
        isinstance(inst, Load) and isinstance(inst.addr, Const)
        for inst in all_insts
    )

    code = mir_assemble(fb.fn, arch=arch)
    mem = _rt.CodeMemory(len(code))
    mem.write(0, code)
    mem.make_executable()
    c_fn = ctypes.CFUNCTYPE(ctypes.c_int64, ctypes.c_uint64, ctypes.c_uint64)(mem.addr)

    sample = [1, 2, 3]
    assert c_fn(id(sample), id(list)) == 11
    assert c_fn(id(sample), id(dict)) == 0


##
# 2. `emit_inline` `(Value, MType)` tuples, `ScalarConst` auto-folding into `spec=`, and `CStrPinPool`.


@fn(export=True)
def _const_fold_helper(x: i64, use_fast: i64, mult: i64) -> i64:
    if use_fast != 0:
        return x * mult + 1
    return x * 999999 + 777777


@fn(export=True)
def _return_pinned_cstr() -> ConstPtr[c_char]:
    return cstr('hello_llpy2_jit')


def test_emit_inline_mtype_tuples_scalarconst_folding_and_cstr_pool() -> None:
    pool_a = CStrPinPool()
    pool_b = CStrPinPool()
    adapter = Llpy2JitAdapter(cstr_pool=pool_a)
    arch = host_target().arch.value

    # 1. `ScalarConst` arguments automatically fold into `spec=`, pruning the dead `999999` / `777777` arm!
    fb = FunctionBuilder('caller_const_fold', ret=Ty.L, params=[(Ty.L, 'x')])
    fb.block('entry')
    out = adapter.emit_inline(
        _const_fold_helper,
        fb,
        {},
        [
            (fb.param('x'), LL_MTYPES['i64']),
            (ScalarConst(1), LL_MTYPES['i64']),
            (ScalarConst(7), LL_MTYPES['i64']),
        ],
        label_prefix='cf_',
    )
    assert out is not None
    fb.ret(out)

    all_consts = [
        getattr(inst, fld).value
        for blk in fb.fn.blocks
        for inst in blk.insts
        for fld in ('lhs', 'rhs', 'src', 'val')
        if isinstance(getattr(inst, fld, None), Const)
    ]
    assert 999999 not in all_consts and 777777 not in all_consts

    code = mir_assemble(fb.fn, arch=arch)
    mem = _rt.CodeMemory(len(code))
    mem.write(0, code)
    mem.make_executable()
    c_fn = ctypes.CFUNCTYPE(ctypes.c_int64, ctypes.c_int64)(mem.addr)
    assert c_fn(6) == 43

    # 2. `CStrPinPool` pins NUL-terminated strings per adapter instance (zero module globals!).
    mir_cstr = adapter.compile_ast(_return_pinned_cstr, {}, do_legalize=False)
    assert len(pool_a) == 1 and len(pool_b) == 0
    assert pool_a.pin('hello_llpy2_jit') == pool_a.pin('hello_llpy2_jit')

    code_s = mir_assemble(mir_cstr, arch=arch)
    mem_s = _rt.CodeMemory(len(code_s))
    mem_s.write(0, code_s)
    mem_s.make_executable()
    c_str_fn = ctypes.CFUNCTYPE(ctypes.c_char_p)(mem_s.addr)
    assert c_str_fn() == b'hello_llpy2_jit'


##
# 3. Multi-threaded single-flight `Llpy2StubRegistry`, recursive sub-stubs, preserve-CC, and cycle detection.


_ext_stub_inner = extern_fn('ll2_stub_inner', (i64,), i64)
_ext_pm_all_bump = extern_fn('pm_all_ll2_bump', (i64,), i64, cc=CALL_CC_PRESERVE_ALL)


@fn(export=True)
def _stub_inner(x: i64) -> i64:
    return x * 5 + 3


@fn(export=True)
def _stub_bump_raw(x: i64) -> i64:
    return x + 100


@fn(export=True)
def _stub_outer(x: i64) -> i64:
    return _ext_stub_inner(x) + _ext_pm_all_bump(x)


_ext_cyc_a = extern_fn('ll2_cyc_a', (i64,), i64)
_ext_cyc_b = extern_fn('ll2_cyc_b', (i64,), i64)


@fn(export=True)
def _cyc_a(x: i64) -> i64:
    return _ext_cyc_b(x) + 1


@fn(export=True)
def _cyc_b(x: i64) -> i64:
    return _ext_cyc_a(x) + 1


@fn(export=True)
def _stub_with_sr(obj: PyObj) -> u64:
    return cast(u64, obj)


def test_stub_registry_single_flight_recursive_preserve_and_cycle_detection() -> None:
    arch = host_target().arch.value
    mems = StubMemoryStore()
    pw = PreserveWrapperCache()
    adapter = Llpy2JitAdapter(arch=arch, preserve_cache=pw)
    reg = Llpy2StubRegistry(adapter=adapter, mems=mems, preserve_cache=pw)

    # Compile a raw helper for `PreserveWrapperCache` to wrap under `CC_PRESERVE_ALL`.
    raw_bump = reg.compile_stub(_stub_bump_raw, {}, name='ll2_bump_raw', arch=arch)
    pw.register('pm_all_ll2_bump', PreserveSpec(target='ll2_bump_raw', cc=CC_PRESERVE_ALL, n_gargs=1))

    reg.register('ll2_stub_inner', _stub_inner)
    reg.register('ll2_stub_outer', _stub_outer)
    reg.register('ll2_stub_obj', _stub_with_sr)
    reg.register('ll2_cyc_a', _cyc_a)
    reg.register('ll2_cyc_b', _cyc_b)

    assert reg.has('ll2_stub_outer')
    assert 'll2_stub_outer' in reg.names()

    base_syms: dict[str, int] = {**_rt.get_helper_addrs(), 'll2_bump_raw': raw_bump.addr}

    # 1. Resolve `ll2_stub_outer` concurrently from 8 threads: single-flight compilation produces identical address!
    addrs: list[int] = [0] * 8
    errs: list[BaseException] = []

    def worker(i: int) -> None:
        try:
            addr = reg.resolve_addr('ll2_stub_outer', base_syms, arch=arch)
            assert addr is not None
            addrs[i] = addr
        except BaseException as exc:  # noqa: BLE001
            errs.append(exc)

    threads = [threading.Thread(target=worker, args=(i,)) for i in range(8)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()

    assert not errs, f'worker errors: {errs}'
    assert len(set(addrs)) == 1 and addrs[0] != 0
    assert reg.get_compiled_addr(f'll2_stub_outer:{arch}') == addrs[0]
    assert reg.get_compiled_addr(f'll2_stub_inner:{arch}') is not None
    assert len(pw) == 1

    c_outer = ctypes.CFUNCTYPE(ctypes.c_int64, ctypes.c_int64)(addrs[0])
    # (7 * 5 + 3) + (7 + 100) = 38 + 107 = 145
    assert c_outer(7) == 145

    # 2. `resolve_symbol` resolves both registered stubs AND preserve wrappers cleanly.
    assert reg.resolve_symbol('ll2_stub_outer', base_syms, arch=arch) == addrs[0]
    assert reg.resolve_symbol('pm_all_ll2_bump', base_syms, arch=arch) is not None

    # 3. Cyclic stub dependencies fail cleanly with `RuntimeError`.
    with pytest.raises(RuntimeError, match=r'cyclic x\.llpy2 stub dependency'):
        reg.resolve_addr('ll2_cyc_a', base_syms, arch=arch)
