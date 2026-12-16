"""
AddressSanitizer (ASan) MIR instrumentation and runtime proof-of-life tests.

Cross-arch lowering and `via_text` parity tests run on every build using synthetic `__asan_*` addresses. Runtime
execution tests run when `_rt.get_build_info()['asan']` is True and verify end-to-end that ASan catches intentional
JIT heap buffer overflows (including unaligned granule-straddling accesses), heap use-after-free, `CasB` OOB,
JIT `Alloc` stack buffer overflows/underflows (including sub-granule right redzones), and `Arena` inter-object redzone
overflows + immediate/post-QSBR use-after-free, while accepting valid JIT heap, stack, atomic, and arena code.
"""
import os
import subprocess
import sys

import pytest

from ... import _rt
from ..asan import instrument_asan
from ..backend import assemble
from ..builder import FunctionBuilder
from ..nodes import Alloc
from ..nodes import Call
from ..nodes import Const
from ..nodes import Ty


##


_ASAN_KEYS = (
    'load1',
    'loadN',
    'store1',
    'storeN',
    'poison',
    'unpoison',
)


def _fake_addrs() -> dict[str, int]:
    return {k: 0x20000 + i * 0x100 for i, k in enumerate(_ASAN_KEYS)}


def _build_all_ops_fn() -> FunctionBuilder:
    b = FunctionBuilder('asan_all_ops', ret=Ty.L, params=[(Ty.L, 'p'), (Ty.W, 'flag'), (Ty.D, 'dv')])
    b.block('start')
    slot_w = b.alloc8(4)
    slot_q = b.alloc8(16)
    p = b.param('p')
    flag = b.param('flag')
    dv = b.param('dv')

    # Plain loads & stores of sizes 1, 2, 4, 8 (int and float)
    b1 = b.load(p, ty=Ty.W, op='loadub')
    h1 = b.load(p, ty=Ty.W, op='loaduh')
    w1 = b.load(p, ty=Ty.L, op='loaduw')
    l1 = b.load(p, ty=Ty.L)
    d1 = b.load(p, ty=Ty.D)
    s1 = b.load(p, ty=Ty.S, op='loads')
    b.store(w1, slot_w, ty=Ty.W, op='storew')
    b.store(b1, slot_q, ty=Ty.W, op='storeb')
    b.store(h1, slot_q, ty=Ty.W, op='storeh')
    b.store(l1, slot_q, ty=Ty.L)
    b.store(d1, slot_q, ty=Ty.D)
    b.store(s1, slot_q, ty=Ty.S, op='stores')

    # Relaxed & acquire/release atomics of sizes 1, 2, 4, 8 (int and float)
    ab = b.load(p, ty=Ty.W, op='loadub', atomic='relaxed')
    ah = b.load(p, ty=Ty.W, op='loadsh', atomic='relaxed')
    aw = b.load(p, ty=Ty.L, op='loadsw', atomic='relaxed')
    al = b.load(p, ty=Ty.L, atomic='relaxed')
    acq = b.load(p, ty=Ty.L, op='ldarl')
    ad = b.load(p, ty=Ty.D, atomic='relaxed')
    b.store(ab, p, ty=Ty.W, op='storeb', atomic='relaxed')
    b.store(ah, p, ty=Ty.W, op='storeh', atomic='relaxed')
    b.store(aw, p, ty=Ty.W, op='storew', atomic='relaxed')
    b.store(al, p, ty=Ty.L, atomic='relaxed')
    b.store(acq, p, ty=Ty.L, op='stlrl')
    b.store(1, p, ty=Ty.W, op='stlrb')
    b.store(dv, p, ty=Ty.D, atomic='relaxed')

    # CasB
    c0 = b.casb(p, 0, 1)
    sw = b.load(slot_w, ty=Ty.L, op='loaduw')
    acc = b.add(b.add(l1, acq), b.add(sw, b.cmp('cnew', c0, 0)))
    b.jnz(flag, 'take_a', 'take_b')

    b.block('take_a')
    b.ret(b.add(acc, b.dtosi(ad)))

    b.block('take_b')
    b.ret(acc)
    return b


def test_asan_instrumentation_cross_arch_via_text() -> None:
    addrs = _fake_addrs()
    fn = _build_all_ops_fn().fn
    inst_fn = instrument_asan(fn, addrs)

    seen_targets: set[int] = set()
    alloc_count = 0
    poison_count = 0
    unpoison_count = 0
    for blk in inst_fn.blocks:
        for inst in blk.insts:
            if isinstance(inst, Alloc):
                alloc_count += 1
            elif isinstance(inst, Call) and isinstance(inst.fn, Const):
                seen_targets.add(inst.fn.value)
                if inst.fn.value == addrs['poison']:
                    poison_count += 1
                elif inst.fn.value == addrs['unpoison']:
                    unpoison_count += 1

    # Two start-block Allocs packed into 1 redzoned Alloc; 1 poison on entry; 2 slot unpoisons + 2 Ret unpoisons.
    assert alloc_count == 1
    assert poison_count == 1
    assert unpoison_count == 4
    for k in _ASAN_KEYS:
        assert addrs[k] in seen_targets, k

    for arch in ('amd64', 'arm64'):
        for fast in (False, True):
            c1 = assemble(inst_fn, arch=arch, via_text=False, fast=fast, asan=False, tsan=False)
            c2 = assemble(inst_fn, arch=arch, via_text=True, fast=fast, asan=False, tsan=False)
            assert c1 == c2 and len(c1) > 0, (arch, fast)


def test_asan_instrumentation_no_allocs_omits_poison_unpoison() -> None:
    addrs = _fake_addrs()
    b = FunctionBuilder('asan_no_alloc', ret=Ty.L, params=[(Ty.L, 'p')])
    b.block('start')
    v = b.load(b.param('p'))
    b.store(b.add(v, 1), b.param('p'))
    b.ret(v)

    inst_fn = instrument_asan(b.fn, addrs)
    seen_targets = {
        inst.fn.value
        for blk in inst_fn.blocks
        for inst in blk.insts
        if isinstance(inst, Call) and isinstance(inst.fn, Const)
    }
    assert addrs['loadN'] in seen_targets
    assert addrs['storeN'] in seen_targets
    assert addrs['poison'] not in seen_targets
    assert addrs['unpoison'] not in seen_targets

    for arch in ('amd64', 'arm64'):
        for fast in (False, True):
            c1 = assemble(inst_fn, arch=arch, via_text=False, fast=fast, asan=False, tsan=False)
            c2 = assemble(inst_fn, arch=arch, via_text=True, fast=fast, asan=False, tsan=False)
            assert c1 == c2 and len(c1) > 0, (arch, fast)


def test_non_asan_assemble_is_noop() -> None:
    if _rt.get_build_info()['asan']:
        addrs = _rt.get_asan_addrs()
        assert addrs is not None
        assert set(addrs) == set(_ASAN_KEYS)
        assert all(v > 0 for v in addrs.values())
        return

    assert _rt.get_asan_addrs() is None
    fn = _build_all_ops_fn().fn
    assert instrument_asan(fn) is fn
    for arch in ('amd64', 'arm64'):
        assert assemble(fn, arch=arch, tsan=False) == assemble(fn, arch=arch, asan=False, tsan=False)


_PROOF_OF_LIFE_SRC = """
import ctypes as ct
import gc
import sys

from paal import _rt
from paal.mir.backend import assemble
from paal.mir.builder import FunctionBuilder
from paal.mir.nodes import Ty
from paal.utils import dataclasses as dc
from paal.utils.arena import Arena
from paal.utils.arena import arena_reclaim

assert _rt.get_build_info()['asan'], _rt.get_build_info()
arch = _rt.get_build_info()['machine']
mode = sys.argv[1]

libc = ct.CDLL(None)
libc.malloc.argtypes = [ct.c_size_t]
libc.malloc.restype = ct.c_void_p
libc.free.argtypes = [ct.c_void_p]
libc.free.restype = None

def _compile(fn):
    code = assemble(fn, arch=arch)
    mem = _rt.CodeMemory(len(code))
    mem.write(0, code)
    mem.make_executable()
    return mem

@dc.dataclass(slots=True)
@dc.class_struct_options(no_gc=True, arena=True, unboxed=True)
class _ArenaPod:
    a: int = dc.field(default=0) | dc.field_struct_options(unboxed='i64')
    b: int = dc.field(default=0) | dc.field_struct_options(unboxed='i64')

if mode == 'heap_oob_read':
    # Unaligned 8-byte load at buf + 4 on a 10-byte allocation (bytes 4..11 straddle 8B granule into redzone!)
    b = FunctionBuilder('oob_r8', ret=Ty.L, params=[(Ty.L, 'p')])
    b.block('start')
    b.ret(b.load(b.add(b.param('p'), 4)))
    mem = _compile(b.fn)
    fn = ct.CFUNCTYPE(ct.c_int64, ct.c_void_p)(mem.addr)
    buf = libc.malloc(10)
    fn(buf)
    print('CONTINUED')
    libc.free(buf)

elif mode == 'heap_oob_write':
    # Unaligned 4-byte store at buf + 7 on a 10-byte allocation (bytes 7..10 straddle into redzone!)
    b = FunctionBuilder('oob_w4', ret=Ty.L, params=[(Ty.L, 'p')])
    b.block('start')
    b.store(42, b.add(b.param('p'), 7), ty=Ty.W, op='storew')
    b.ret(0)
    mem = _compile(b.fn)
    fn = ct.CFUNCTYPE(ct.c_int64, ct.c_void_p)(mem.addr)
    buf = libc.malloc(10)
    fn(buf)
    libc.free(buf)

elif mode == 'heap_uaf':
    b = FunctionBuilder('uaf_r8', ret=Ty.L, params=[(Ty.L, 'p')])
    b.block('start')
    b.ret(b.load(b.param('p')))
    mem = _compile(b.fn)
    fn = ct.CFUNCTYPE(ct.c_int64, ct.c_void_p)(mem.addr)
    buf = libc.malloc(32)
    libc.free(buf)
    fn(buf)

elif mode == 'casb_oob':
    b = FunctionBuilder('casb_oob', ret=Ty.W, params=[(Ty.L, 'p')])
    b.block('start')
    b.ret(b.casb(b.add(b.param('p'), 10), 0, 1))
    mem = _compile(b.fn)
    fn = ct.CFUNCTYPE(ct.c_int32, ct.c_void_p)(mem.addr)
    buf = libc.malloc(10)
    fn(buf)
    libc.free(buf)

elif mode == 'stack_oob_right':
    # Exact sub-granule right redzone: alloc8(4), read byte at offset +4!
    b = FunctionBuilder('stk_r', ret=Ty.W, params=[])
    b.block('start')
    s = b.alloc8(4)
    b.store(7, s, ty=Ty.W, op='storew')
    b.ret(b.load(b.add(s, 4), ty=Ty.W, op='loadub'))
    mem = _compile(b.fn)
    fn = ct.CFUNCTYPE(ct.c_int32)(mem.addr)
    fn()

elif mode == 'stack_oob_left':
    # Left redzone: alloc8(8), write byte at offset -1!
    b = FunctionBuilder('stk_l', ret=Ty.L, params=[])
    b.block('start')
    s = b.alloc8(8)
    b.store(1, b.add(s, -1), ty=Ty.W, op='storeb')
    b.ret(0)
    mem = _compile(b.fn)
    fn = ct.CFUNCTYPE(ct.c_int64)(mem.addr)
    fn()

elif mode == 'arena_oob':
    # Read 8 bytes past _ArenaPod basicsize into the 16-byte poisoned arena redzone.
    b = FunctionBuilder('arena_r', ret=Ty.L, params=[(Ty.L, 'p'), (Ty.L, 'off')])
    b.block('start')
    b.ret(b.load(b.add(b.param('p'), b.param('off'))))
    mem = _compile(b.fn)
    fn = ct.CFUNCTYPE(ct.c_int64, ct.c_void_p, ct.c_int64)(mem.addr)
    with Arena() as a:
        obj = a.alloc(_ArenaPod, 11, 22)
        fn(id(obj), _ArenaPod.__basicsize__)

elif mode == 'arena_uaf_immediate':
    # Immediate field UAF after dealloc while the slab itself is still held alive by a second object.
    b = FunctionBuilder('arena_uaf1', ret=Ty.L, params=[(Ty.L, 'p')])
    b.block('start')
    b.ret(b.load(b.add(b.param('p'), 32)))
    mem = _compile(b.fn)
    fn = ct.CFUNCTYPE(ct.c_int64, ct.c_void_p)(mem.addr)
    with Arena() as a:
        keep = a.alloc(_ArenaPod, 1, 2)
        dead = a.alloc(_ArenaPod, 3, 4)
        addr = id(dead)
        del dead
        fn(addr)
        assert keep.a == 1

elif mode == 'arena_uaf_post_qsbr':
    # Post-QSBR UAF after arena close + reclaim poisons the entire slab payload including offset 0.
    b = FunctionBuilder('arena_uaf2', ret=Ty.L, params=[(Ty.L, 'p')])
    b.block('start')
    b.ret(b.load(b.param('p')))
    mem = _compile(b.fn)
    fn = ct.CFUNCTYPE(ct.c_int64, ct.c_void_p)(mem.addr)
    with Arena() as a:
        obj = a.alloc(_ArenaPod, 5, 6)
        addr = id(obj)
        del obj
    gc.collect()
    arena_reclaim()
    fn(addr)

elif mode == 'valid':
    # Valid heap (aligned + unaligned), atomic, CasB, repeated redzoned stack frames, and Arena objects.
    b = FunctionBuilder('valid_ops', ret=Ty.L, params=[(Ty.L, 'p'), (Ty.L, 'lk')])
    b.block('start')
    s4 = b.alloc8(4)
    s16 = b.alloc8(16)
    p = b.param('p')
    lk = b.param('lk')
    b.store(0x12345678, s4, ty=Ty.W, op='storew')
    b.store(0xCAFEBABE, s16)
    b.store(0xDEADBEEF, b.add(s16, 8))
    # Unaligned valid 8-byte read inside 10-byte buffer: bytes 2..9!
    b.store(0x0102030405060708, b.add(p, 2))
    v_heap = b.load(b.add(p, 2))
    b.store(v_heap, b.add(p, 2), op='stlrl')
    v_acq = b.load(b.add(p, 2), op='ldarl')
    ok = b.casb(lk, 0, 1)
    b.store(0, lk, ty=Ty.W, op='stlrb')
    v_s4 = b.load(s4, ty=Ty.L, op='loaduw')
    v_s16 = b.load(b.add(s16, 8))
    b.ret(b.add(b.add(v_acq, v_s4), b.add(v_s16, b.cmp('ceqw', ok, 1))))
    mem = _compile(b.fn)
    fn = ct.CFUNCTYPE(ct.c_int64, ct.c_void_p, ct.c_void_p)(mem.addr)
    buf = libc.malloc(10)
    lk_buf = libc.malloc(1)
    ct.memset(lk_buf, 0, 1)
    for _ in range(200):
        res = fn(buf, lk_buf)
        assert res == 0x0102030405060708 + 0x12345678 + 0xDEADBEEF + 1, hex(res)
    libc.free(buf)
    libc.free(lk_buf)
    with Arena() as a:
        objs = [a.alloc(_ArenaPod, i, i * 2) for i in range(64)]
        assert sum(o.a + o.b for o in objs) == sum(i * 3 for i in range(64))
        objs.clear()
    gc.collect()
    arena_reclaim()
    print('VALID_OK')
"""


def test_asan_runtime_proof_of_life() -> None:
    if not _rt.get_build_info()['asan']:
        pytest.skip('requires ASan-instrumented build')

    pkg_root = os.path.dirname(os.path.dirname(os.path.abspath(_rt.__file__)))
    base_env = dict(os.environ)
    base_env['PYTHONPATH'] = pkg_root

    def run_mode(mode: str, asan_opts: str) -> subprocess.CompletedProcess[str]:
        env = dict(base_env)
        # Isolate subprocess ASAN_OPTIONS from any outer log_path so reports write cleanly to stderr.
        env['ASAN_OPTIONS'] = asan_opts
        return subprocess.run(  # noqa: S603
            [sys.executable, '-c', _PROOF_OF_LIFE_SRC, mode],
            cwd=pkg_root,
            env=env,
            capture_output=True,
            text=True,
            timeout=120,
            check=False,
        )

    halt_opts = 'detect_leaks=0:halt_on_error=1:exitcode=66:symbolize=0'
    cases = (
        ('heap_oob_read', 'ERROR: AddressSanitizer: heap-buffer-overflow'),
        ('heap_oob_write', 'ERROR: AddressSanitizer: heap-buffer-overflow'),
        ('heap_uaf', 'ERROR: AddressSanitizer: heap-use-after-free'),
        ('casb_oob', 'ERROR: AddressSanitizer: heap-buffer-overflow'),
        ('stack_oob_right', 'ERROR: AddressSanitizer: use-after-poison'),
        ('stack_oob_left', 'ERROR: AddressSanitizer: use-after-poison'),
        ('arena_oob', 'ERROR: AddressSanitizer: use-after-poison'),
        ('arena_uaf_immediate', 'ERROR: AddressSanitizer: use-after-poison'),
        ('arena_uaf_post_qsbr', 'ERROR: AddressSanitizer: use-after-poison'),
    )
    for mode, expected in cases:
        res = run_mode(mode, halt_opts)
        assert res.returncode == 66, (mode, res.returncode, res.stderr[-1000:])
        assert expected in res.stderr, (mode, res.stderr[-1000:])

    # Verify `_noabort` honors `halt_on_error=0` (reports error and continues execution).
    r_cont = run_mode('heap_oob_read', 'detect_leaks=0:halt_on_error=0:exitcode=66:symbolize=0')
    assert 'ERROR: AddressSanitizer: heap-buffer-overflow' in r_cont.stderr, r_cont.stderr[-1000:]
    assert 'CONTINUED' in r_cont.stdout, (r_cont.stdout, r_cont.stderr[-1000:])

    # Verify valid JIT heap + stack + atomic + CasB + Arena execution passes with zero ASan reports.
    r_ok = run_mode('valid', halt_opts)
    assert r_ok.returncode == 0, (r_ok.returncode, r_ok.stdout, r_ok.stderr[-1000:])
    assert 'VALID_OK' in r_ok.stdout
    assert 'ERROR: AddressSanitizer' not in r_ok.stderr
