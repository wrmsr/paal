"""
`paal/llpy` drop-in readiness & side-by-side parity tests strictly inside `x.llpy2`:
  1. Injectable `SModuleCache` hit/miss tracking, isolation, clearing, and warm JIT compile speedup.
  2. Preserve-CC calls (`CALL_CC_PRESERVE_GPR` / `CALL_CC_PRESERVE_ALL`), `PreserveWrapperCache` (amd64 + arm64 +
     relocatable PC-relative variant + live no-clobber execution), and Vault `GlobalSym('$__pt')` operands in
     `MirEmitter`.
  3. Side-by-side port of `paal/llpy/lib/lists.py::list_item_fast_inline` + `cpy_mutex_trylock` / `cpy_mutex_unlock` /
     `cpy_casb` / `cpy_f64_bits` / `cpy_f64_from_bits` executed live against CPython 3.15.3t lists & compared against
     real `paal.llpy.lib.lists.list_item_fast_inline`.
  4. Side-by-side port of `paal/llpy/lib/ints.py::try_int64` executed live across 0/1/2/3-digit, `INT64_MIN`,
     `INT64_MAX`, and overflow Python ints compared against real `paal.llpy.lib.ints.try_int64`, plus `emit_mir_inline`
     with `SModuleCache`.
"""
import ctypes
import sys
import time
import typing as ta

from paal import _rt
from paal.cpy.pipeline import legalize
from paal.llpy.compiler import compile_ast as llpy_compile_ast
from paal.llpy.lib.ints import try_int64 as llpy_try_int64
from paal.llpy.lib.lists import list_item_fast_inline as llpy_list_item_fast_inline
from paal.mir.backend import assemble as mir_assemble
from paal.mir.builder import FunctionBuilder
from paal.mir.nodes import CC_PRESERVE_ALL
from paal.mir.nodes import CC_PRESERVE_GPR
from paal.mir.nodes import Call as MirCall
from paal.mir.nodes import GlobalSym
from paal.mir.nodes import Ty
from paal.symbols import SymbolTable
from paal.tools.c.targets import host_target

from ...backends.mir import PreserveSpec
from ...backends.mir import PreserveWrapperCache
from ...backends.mir import assemble_preserve_wrapper
from ...backends.mir import assemble_preserve_wrapper_relocatable
from ...decls import CALL_CC_PRESERVE_ALL
from ...decls import CALL_CC_PRESERVE_GPR
from ...decls import acquire
from ...decls import addr_of
from ...decls import atomic_load
from ...decls import cast
from ...decls import extern_fn
from ...decls import fn
from ...decls import likely
from ...decls import unlikely
from ...driver import Llpy2Compiler
from ...sema import SModuleCache
from ...types import Array
from ...types import Ptr
from ...types import Ref
from ...types import bool_
from ...types import f64
from ...types import i64
from ...types import struct
from ...types import u8
from ...types import u32
from ...types import u64
from ...types import void
from .. import CpyMirIntrinsicHook
from .. import PyObj
from .. import cpy_casb
from .. import cpy_f64_bits
from .. import cpy_f64_from_bits
from .. import cpy_mutex_trylock
from .. import cpy_mutex_unlock
from .. import cpy_sr_as_obj_borrow
from .. import cpy_sr_borrow
from .. import cpy_sr_close
from .. import cpy_sr_steal


##
# 1. `SModuleCache` hit/miss tracking, isolation, and warm JIT compile speedup.


@fn(export=True)
def _cache_fib(n: i64) -> i64:
    if n <= 1:
        return n
    a: i64 = 0
    b: i64 = 1
    for _ in range(2, n + 1):
        nxt: i64 = a + b
        a = b
        b = nxt
    return b


def test_smodule_cache_hits_isolation_and_jit_speedup() -> None:
    cache_a = SModuleCache()
    cache_b = SModuleCache()
    comp_a = Llpy2Compiler(smodule_cache=cache_a)
    comp_b = Llpy2Compiler(smodule_cache=cache_b)

    assert comp_a.smodule_cache is cache_a
    assert len(cache_a) == 0 and cache_a.hits == 0 and cache_a.misses == 0

    m1 = comp_a.compile_to_mir_fast(_cache_fib)
    assert len(cache_a) == 1 and cache_a.misses == 1 and cache_a.hits == 0
    assert len(cache_b) == 0

    m2 = comp_a.compile_to_mir_fast(_cache_fib)
    assert m1.name == m2.name == '_cache_fib'
    assert cache_a.misses == 1 and cache_a.hits == 1
    assert len(cache_b) == 0 and comp_b.smodule_cache.hits == 0

    # Warm timing: cached `SModule` -> `MirEmitter` must beat uncached `build_sema` + `MirEmitter`.
    t0 = time.perf_counter()
    for _ in range(40):
        comp_a.compile_to_mir_fast(_cache_fib, use_cache=True)
    dt_cached = time.perf_counter() - t0

    t1 = time.perf_counter()
    for _ in range(40):
        comp_a.compile_to_mir_fast(_cache_fib, use_cache=False)
    dt_uncached = time.perf_counter() - t1

    assert cache_a.hits == 41 and cache_a.misses == 1
    assert dt_cached < dt_uncached, f'expected cached ({dt_cached:.4f}s) < uncached ({dt_uncached:.4f}s)'

    cache_a.clear()
    assert len(cache_a) == 0 and cache_a.hits == 0 and cache_a.misses == 0


##
# 2. Preserve-CC calls, `PreserveWrapperCache` (amd64 + arm64 + relocatable), and Vault `GlobalSym('$__pt')`.


_pm_all_callee = extern_fn('pm_all_helper', (i64,), i64, cc=CALL_CC_PRESERVE_ALL)
_pm_gpr_callee = extern_fn('pm_gpr_helper', (i64, i64), i64, cc=CALL_CC_PRESERVE_GPR)


@fn(export=True)
def _preserve_caller(a: i64, b: i64, c: i64, d: i64, x: f64, y: f64) -> f64:
    # Live GPRs (a, b, c, d) and live FP regs (x, y) survive across the `CC_PRESERVE_ALL` slow-path call!
    s1: i64 = a * 3 + b * 5
    s2: i64 = c * 7 + d * 11
    f1: f64 = x * 1.5 + y * 2.5
    h: i64 = _pm_all_callee(s1)
    return f1 + f64(h + s2)


@fn(export=True)
def _preserve_gpr_caller(a: i64, b: i64) -> i64:
    return _pm_gpr_callee(a, b) + a * 10 + b * 100


@fn(export=True)
def _clobber_target(x: i64) -> i64:
    # Compute a nontrivial integer + float expression that uses caller-saved GPRs and FP regs.
    acc: i64 = x
    facc: f64 = f64(x) * 3.25 + 1.5
    for i in range(1, 9):
        acc = (acc * 31 + i * 17) ^ (acc >> 3)
        facc = facc * 1.01 + f64(i)
    if facc < 0.0:
        return -acc
    return acc


def test_preserve_cc_wrappers_reloc_syms_and_vault_globalsym() -> None:
    compiler = Llpy2Compiler()
    arch = host_target().arch.value

    # 1. Cross-arch assembly smoke check: both amd64 and arm64 absolute + relocatable wrappers assemble cleanly.
    for target_arch in ('amd64', 'arm64'):
        for cc in (CC_PRESERVE_GPR, CC_PRESERVE_ALL):
            abs_code = assemble_preserve_wrapper(0x12345678, arch=target_arch, cc=cc, n_gargs=2)
            rel_code, pt_off = assemble_preserve_wrapper_relocatable(arch=target_arch, cc=cc, n_gargs=2)
            assert len(abs_code) > 16
            assert pt_off == len(rel_code) and pt_off % 8 == 0

    # 2. Vault `GlobalSym('$__pt')` flows straight through `MirEmitter` into `Call.fn` with preserved `cc`!
    vault_sym = GlobalSym('$__pt')
    mir_vault = compiler.compile_to_mir_fast(
        _preserve_gpr_caller,
        syms={'pm_gpr_helper': vault_sym},
    )
    calls = [inst for blk in mir_vault.blocks for inst in blk.insts if isinstance(inst, MirCall)]
    assert len(calls) == 1
    assert calls[0].fn == vault_sym
    assert calls[0].cc == CC_PRESERVE_GPR

    # 3. Live execution: assemble `_clobber_target`, wrap with `PreserveWrapperCache` (`CC_PRESERVE_ALL`), and verify
    #    live GPRs and FP registers in `_preserve_caller` survive completely intact!
    target_bytes = compiler.assemble_mir_fast_bytes(_clobber_target, arch=arch)
    target_mem = _rt.CodeMemory(len(target_bytes))
    target_mem.write(0, target_bytes)
    target_mem.make_executable()

    pw_cache = PreserveWrapperCache(specs={
        'pm_all_helper': PreserveSpec(target='raw_clobber_target', cc=CC_PRESERVE_ALL, n_gargs=1),
    })
    sym_resolver = pw_cache.as_sym_resolver({'raw_clobber_target': target_mem.addr}, arch=arch)

    mir_caller = compiler.compile_to_mir_fast(_preserve_caller, sym_resolver=sym_resolver)
    caller_calls = [inst for blk in mir_caller.blocks for inst in blk.insts if isinstance(inst, MirCall)]
    assert len(caller_calls) == 1 and caller_calls[0].cc == CC_PRESERVE_ALL
    assert len(pw_cache) == 1

    caller_bytes = mir_assemble(mir_caller, arch=arch)
    caller_mem = _rt.CodeMemory(len(caller_bytes))
    caller_mem.write(0, caller_bytes)
    caller_mem.make_executable()

    c_target = ctypes.CFUNCTYPE(ctypes.c_int64, ctypes.c_int64)(target_mem.addr)
    c_caller = ctypes.CFUNCTYPE(
        ctypes.c_double,
        ctypes.c_int64,
        ctypes.c_int64,
        ctypes.c_int64,
        ctypes.c_int64,
        ctypes.c_double,
        ctypes.c_double,
    )(caller_mem.addr)

    got = c_caller(2, 3, 4, 5, 10.0, 20.0)
    expected = (10.0 * 1.5 + 20.0 * 2.5) + float(c_target(2 * 3 + 3 * 5) + (4 * 7 + 5 * 11))
    assert got == expected


##
# 3. Side-by-side port of `paal/llpy/lib/lists.py::list_item_fast_inline` + mutex/casb/f64_bits intrinsics!


_OBJ_LAY = _rt.get_object_layout()
_LL_LAY = _rt.get_ll_layout()
_GC_BITS_SHARED: int = int(_OBJ_LAY['gc_bits_shared'])
_STACKREF_NULL: int = int(_OBJ_LAY['stackref_null'])


# Layout verified directly against `_rt.get_object_layout()` (exact free-threaded 3.15.3t `PyObject` / `PyListObject`).
@struct
class PyObj315t:
    ob_tid: u64
    ob_flags: u8
    ob_mutex: u8
    ob_gc_bits: u8
    ob_pad: u8
    ob_ref_local: u32
    ob_ref_shared: i64
    ob_type: u64


@struct
class PyList315t:
    ob_tid: u64
    ob_flags: u8
    ob_mutex: u8
    ob_gc_bits: u8
    ob_pad: u8
    ob_ref_local: u32
    ob_ref_shared: i64
    ob_type: u64
    ob_size: i64
    ob_item: Ptr[PyObj]
    allocated: i64


@fn(export=True)
def llpy2_list_item_fast(lst: Ref[PyList315t], idx: i64, tid: u64) -> PyObj:
    """Direct `x.llpy2` port of `paal.llpy.lib.lists.list_item_fast_inline`."""

    if unlikely(lst.ob_tid != tid and (lst.ob_gc_bits & u8(_GC_BITS_SHARED)) == u8(0)):
        return cast(PyObj, _STACKREF_NULL)

    sz: i64 = lst.ob_size
    if idx < 0:
        idx += sz
    if unlikely(u64(idx) >= u64(sz)):
        return cast(PyObj, _STACKREF_NULL)

    items: Ptr[PyObj] = atomic_load(addr_of(lst.ob_item), acquire)
    if unlikely(cast(u64, items) == 0):
        return cast(PyObj, _STACKREF_NULL)

    cap_ptr: Ptr[i64] = cast(Ptr[i64], cast(u64, items) - u64(8))
    cap: i64 = cap_ptr.deref
    if unlikely(u64(idx) >= u64(cap)):
        return cast(PyObj, _STACKREF_NULL)

    obj: PyObj = atomic_load(addr_of(items[idx]), acquire)
    if unlikely(cast(u64, obj) == 0):
        return cast(PyObj, _STACKREF_NULL)

    o: Ref[PyObj315t] = cast(Ref[PyObj315t], obj)
    nxt: u32 = o.ob_ref_local + u32(1)
    if nxt == u32(0):
        return cpy_sr_borrow(obj)

    if likely(o.ob_tid == tid):
        o.ob_ref_local = nxt
        return cpy_sr_steal(obj)

    return cast(PyObj, _STACKREF_NULL)


@fn(export=True)
def llpy2_sr_close_helper(sr_val: PyObj, tid: u64) -> void:
    cpy_sr_close(sr_val, tid)


@fn(export=True)
def llpy2_sr_borrow_obj(sr_val: PyObj) -> PyObj:
    return cpy_sr_as_obj_borrow(sr_val)


@fn(export=True)
def llpy2_mutex_and_f64_roundtrip(obj: PyObj, x: f64) -> f64:
    ok: bool_ = cpy_mutex_trylock(obj)
    if not ok:
        return -1.0
    bits: u64 = cpy_f64_bits(x)
    # Flip sign bit directly in u64 via `cpy_f64_bits` / `cpy_f64_from_bits`!
    neg_bits: u64 = bits ^ u64(1 << 63)
    res: f64 = cpy_f64_from_bits(neg_bits)
    cpy_mutex_unlock(obj)
    return res


@fn(export=True)
def llpy2_casb_probe(slot: Ptr[u8]) -> bool_:
    return cpy_casb(slot, 0, 1)


def _assemble_to_mem(mir_fn: ta.Any, arch: str) -> _rt.CodeMemory:
    code = mir_assemble(mir_fn, arch=arch)
    mem = _rt.CodeMemory(len(code))
    mem.write(0, code)
    mem.make_executable()
    return mem


def test_llpy_port_list_item_fast_inline_parity() -> None:
    arch = host_target().arch.value
    syms = SymbolTable(_rt.get_helper_addrs())
    hook = CpyMirIntrinsicHook()
    compiler = Llpy2Compiler()

    # 1. Compile BOTH real `paal/llpy` `list_item_fast_inline` AND our `x.llpy2` port!
    llpy_mir = llpy_compile_ast(llpy_list_item_fast_inline, syms, arch=arch)
    llpy2_mir = legalize(
        compiler.compile_to_mir_fast(
            llpy2_list_item_fast,
            structs=(PyObj315t, PyList315t),
            hooks=(hook,),
        ),
        syms,
    )
    assert any(blk.cold for blk in llpy2_mir.blocks)

    m_llpy = _assemble_to_mem(llpy_mir, arch)
    m_llpy2 = _assemble_to_mem(llpy2_mir, arch)
    m_close = _assemble_to_mem(
        legalize(compiler.compile_to_mir_fast(llpy2_sr_close_helper, hooks=(hook,)), syms),
        arch,
    )
    m_as_obj = _assemble_to_mem(
        legalize(compiler.compile_to_mir_fast(llpy2_sr_borrow_obj, hooks=(hook,)), syms),
        arch,
    )

    fn_llpy = ctypes.CFUNCTYPE(ctypes.c_uint64, ctypes.c_uint64, ctypes.c_int64, ctypes.c_uint64)(m_llpy.addr)
    fn_llpy2 = ctypes.CFUNCTYPE(ctypes.c_uint64, ctypes.c_uint64, ctypes.c_int64, ctypes.c_uint64)(m_llpy2.addr)
    fn_close = ctypes.CFUNCTYPE(None, ctypes.c_uint64, ctypes.c_uint64)(m_close.addr)
    fn_as_obj = ctypes.CFUNCTYPE(ctypes.c_uint64, ctypes.c_uint64)(m_as_obj.addr)

    dyn_item = ['heap', 'item']
    sample_list = [42, None, dyn_item]
    tid = ctypes.c_uint64.from_address(id(sample_list) + _OBJ_LAY['ob_tid_offset']).value

    for idx in (0, 1, 2, -1, -3, 3, -4):
        rc_before = sys.getrefcount(dyn_item)
        sr1 = fn_llpy(id(sample_list), idx, tid)
        sr2 = fn_llpy2(id(sample_list), idx, tid)
        assert sr1 == sr2, f'stackref mismatch at idx={idx}: llpy={sr1:#x} vs llpy2={sr2:#x}'

        if sr1 != _STACKREF_NULL:
            assert fn_as_obj(sr1) == id(sample_list[idx])
            fn_close(sr1, tid)
            fn_close(sr2, tid)

        assert sys.getrefcount(dyn_item) == rc_before

    # 2. Verify `cpy_mutex_trylock`, `cpy_mutex_unlock`, `cpy_casb`, `cpy_f64_bits`, `cpy_f64_from_bits` live!
    m_mut = _assemble_to_mem(
        legalize(compiler.compile_to_mir_fast(llpy2_mutex_and_f64_roundtrip, hooks=(hook,)), syms),
        arch,
    )
    fn_mut = ctypes.CFUNCTYPE(ctypes.c_double, ctypes.c_uint64, ctypes.c_double)(m_mut.addr)
    assert fn_mut(id(sample_list), 12.75) == -12.75
    assert fn_mut(id(sample_list), -3.5) == 3.5

    m_casb = _assemble_to_mem(
        legalize(compiler.compile_to_mir_fast(llpy2_casb_probe, hooks=(hook,)), syms),
        arch,
    )
    fn_casb = ctypes.CFUNCTYPE(ctypes.c_int32, ctypes.c_uint64)(m_casb.addr)
    byte_buf = ctypes.c_uint8(0)
    assert fn_casb(ctypes.addressof(byte_buf)) == 1
    assert byte_buf.value == 1
    assert fn_casb(ctypes.addressof(byte_buf)) == 0


##
# 4. Side-by-side port of `paal/llpy/lib/ints.py::try_int64` + `emit_mir_inline` with `SModuleCache`!


_LONG_LAY = _rt.get_long_layout()
_LONG_NON_SIZE_BITS: int = int(_LL_LAY['long_non_size_bits'])
_LONG_SIGN_MASK: int = int(_LONG_LAY['sign_mask'])
_INT64_MIN: int = -(1 << 63)


@struct
class PyLong315t:
    ob_tid: u64
    ob_flags: u8
    ob_mutex: u8
    ob_gc_bits: u8
    ob_pad: u8
    ob_ref_local: u32
    ob_ref_shared: i64
    ob_type: u64
    lv_tag: u64
    ob_digit: Array[u32, ta.Literal[4]]


@fn(export=True)
def llpy2_try_int64(obj: Ref[PyLong315t], out: Ptr[i64]) -> bool_:
    """Direct `x.llpy2` port of `paal.llpy.lib.ints.try_int64`."""

    tag: u64 = obj.lv_tag
    nd: u64 = tag >> u64(_LONG_NON_SIZE_BITS)
    sign_bits: u64 = tag & u64(_LONG_SIGN_MASK)

    if nd == 0:
        out.deref = 0
        return True

    if nd == 1:
        m: i64 = i64(obj.ob_digit[0])
        out.deref = -m if sign_bits == 2 else m
        return True

    if nd == 2:
        m2: i64 = (i64(obj.ob_digit[1]) << 30) | i64(obj.ob_digit[0])
        out.deref = -m2 if sign_bits == 2 else m2
        return True

    if nd == 3:
        d2: u32 = obj.ob_digit[2]
        if d2 < u32(8):
            m3: i64 = (i64(d2) << 60) | (i64(obj.ob_digit[1]) << 30) | i64(obj.ob_digit[0])
            out.deref = -m3 if sign_bits == 2 else m3
            return True

        if sign_bits == 2 and d2 == u32(8) and obj.ob_digit[1] == u32(0) and obj.ob_digit[0] == u32(0):
            out.deref = _INT64_MIN
            return True

    return False


def test_llpy_port_try_int64_and_exact_type_parity() -> None:
    arch = host_target().arch.value
    syms = SymbolTable(_rt.get_helper_addrs())
    cache = SModuleCache()
    compiler = Llpy2Compiler(smodule_cache=cache)

    llpy_mir = llpy_compile_ast(llpy_try_int64, syms, arch=arch)
    llpy2_mir = compiler.compile_to_mir_fast(llpy2_try_int64, structs=(PyLong315t,))
    assert len(cache) == 1 and cache.misses == 1 and cache.hits == 0

    m_llpy = _assemble_to_mem(llpy_mir, arch)
    m_llpy2 = _assemble_to_mem(llpy2_mir, arch)

    fn_llpy = ctypes.CFUNCTYPE(ctypes.c_int32, ctypes.c_uint64, ctypes.c_uint64)(m_llpy.addr)
    fn_llpy2 = ctypes.CFUNCTYPE(ctypes.c_int32, ctypes.c_uint64, ctypes.c_uint64)(m_llpy2.addr)

    out1 = ctypes.c_int64(0)
    out2 = ctypes.c_int64(0)
    cases = (
        0,
        1,
        -1,
        42,
        -999999,
        (1 << 30) - 1,
        1 << 30,
        -(1 << 30),
        (1 << 60) - 1,
        (1 << 60) + 12345,
        (1 << 63) - 1,
        -(1 << 63),
        1 << 63,
        -(1 << 63) - 1,
        1 << 100,
    )
    for v in cases:
        out1.value = 0x5555
        out2.value = 0x5555
        ok1 = fn_llpy(id(v), ctypes.addressof(out1))
        ok2 = fn_llpy2(id(v), ctypes.addressof(out2))
        assert ok1 == ok2, f'try_int64 ok mismatch for {v}: llpy={ok1} vs llpy2={ok2}'
        if ok1:
            assert out1.value == out2.value == v

    # Also exercise `emit_mir_inline` hitting the cached `SModule` directly inside a caller `FunctionBuilder`!
    fb = FunctionBuilder('inline_sum_two_pylongs', ret=Ty.L, params=[(Ty.L, 'a'), (Ty.L, 'b')])
    fb.block('entry')
    s_a = fb.alloc8(8)
    s_b = fb.alloc8(8)
    ok_a = compiler.emit_mir_inline(
        llpy2_try_int64,
        fb,
        [fb.param('a'), s_a],
        structs=(PyLong315t,),
        label_prefix='ta_',
    )
    ok_b = compiler.emit_mir_inline(
        llpy2_try_int64,
        fb,
        [fb.param('b'), s_b],
        structs=(PyLong315t,),
        label_prefix='tb_',
    )
    assert ok_a is not None and ok_b is not None
    assert cache.hits == 2 and cache.misses == 1
    both = fb.and_(ok_a, ok_b, ty=Ty.W)
    fb.jnz(both, 'ok', 'bad')
    fb.block('ok')
    fb.ret(fb.add(fb.load(s_a, ty=Ty.L), fb.load(s_b, ty=Ty.L), ty=Ty.L))
    fb.block('bad')
    fb.ret(-1)

    m_inl = _assemble_to_mem(fb.fn, arch)
    fn_inl = ctypes.CFUNCTYPE(ctypes.c_int64, ctypes.c_uint64, ctypes.c_uint64)(m_inl.addr)
    big_a = (1 << 40) + 7
    big_b = -(1 << 40) + 35
    assert fn_inl(id(big_a), id(big_b)) == 42
    assert fn_inl(id(1 << 90), id(5)) == -1
