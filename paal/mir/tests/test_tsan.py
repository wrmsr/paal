"""
ThreadSanitizer (TSan) MIR instrumentation and runtime proof-of-life tests.

Cross-arch lowering and `via_text` parity tests run on every build using synthetic `__tsan_*` addresses. Runtime
execution tests run when `_rt.get_build_info()['tsan']` is True and verify end-to-end that TSan catches an
intentional JIT data race while accepting properly synchronized `CasB` and `stlrl`/`ldarl` machine code.
"""
import os
import subprocess
import sys

import pytest

from ... import _rt
from ..backend import assemble
from ..builder import FunctionBuilder
from ..nodes import Call
from ..nodes import Const
from ..nodes import RetAddr
from ..nodes import Ty
from ..tsan import instrument_tsan


##


_TSAN_KEYS = (
    'func_entry',
    'func_exit',
    'read1',
    'read2',
    'read4',
    'read8',
    'unaligned_read2',
    'unaligned_read4',
    'unaligned_read8',
    'write1',
    'write2',
    'write4',
    'write8',
    'unaligned_write2',
    'unaligned_write4',
    'unaligned_write8',
    'atomic8_load',
    'atomic16_load',
    'atomic32_load',
    'atomic64_load',
    'atomic8_store',
    'atomic16_store',
    'atomic32_store',
    'atomic64_store',
    'atomic8_cas_val',
)


def _fake_addrs() -> dict[str, int]:
    return {k: 0x10000 + i * 0x100 for i, k in enumerate(_TSAN_KEYS)}


def _build_all_ops_fn() -> FunctionBuilder:
    b = FunctionBuilder('tsan_all_ops', ret=Ty.L, params=[(Ty.L, 'p'), (Ty.W, 'flag'), (Ty.D, 'dv')])
    b.block('start')
    slot = b.alloc8(16)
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
    b.store(b1, slot, ty=Ty.W, op='storeb')
    b.store(h1, slot, ty=Ty.W, op='storeh')
    b.store(w1, slot, ty=Ty.W, op='storew')
    b.store(l1, slot, ty=Ty.L)
    b.store(d1, slot, ty=Ty.D)
    b.store(s1, slot, ty=Ty.S, op='stores')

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

    # CasB (both low-byte and high-bit signed byte values)
    c0 = b.casb(p, 0, 1)
    c1 = b.casb(p, 0x80, 0x00)
    acc = b.add(b.add(l1, acq), b.add(w1, b.conv_zext_w(c0) if hasattr(b, 'conv_zext_w') else b.cmp('cnew', c0, c1)))
    b.jnz(flag, 'take_a', 'take_b')

    b.block('take_a')
    b.ret(b.add(acc, b.dtosi(ad)))

    b.block('take_b')
    b.ret(acc)
    return b


def test_retaddr_cross_arch_via_text() -> None:
    b = FunctionBuilder('get_ra', ret=Ty.L, params=[])
    b.block('start')
    ra = b.retaddr()
    b.ret(ra)
    for arch in ('amd64', 'arm64'):
        for fast in (False, True):
            c1 = assemble(b.fn, arch=arch, via_text=False, fast=fast, tsan=False)
            c2 = assemble(b.fn, arch=arch, via_text=True, fast=fast, tsan=False)
            assert c1 == c2 and len(c1) > 0, (arch, fast)


def test_tsan_instrumentation_cross_arch_via_text() -> None:
    addrs = _fake_addrs()
    fn = _build_all_ops_fn().fn
    inst_fn = instrument_tsan(fn, addrs)

    # Verify entry/exit, plain read/write, atomic load/store, and CasB calls are emitted.
    seen_targets: set[int] = set()
    retaddr_count = 0
    for blk in inst_fn.blocks:
        for inst in blk.insts:
            if isinstance(inst, RetAddr):
                retaddr_count += 1
            elif isinstance(inst, Call) and isinstance(inst.fn, Const):
                seen_targets.add(inst.fn.value)

    assert retaddr_count == 1
    expected_keys = (
        'func_entry',
        'func_exit',
        'read1',
        'unaligned_read2',
        'unaligned_read4',
        'unaligned_read8',
        'write1',
        'unaligned_write2',
        'unaligned_write4',
        'unaligned_write8',
        'atomic8_load',
        'atomic16_load',
        'atomic32_load',
        'atomic64_load',
        'atomic8_store',
        'atomic16_store',
        'atomic32_store',
        'atomic64_store',
        'atomic8_cas_val',
    )
    for k in expected_keys:
        assert addrs[k] in seen_targets, k

    for arch in ('amd64', 'arm64'):
        for fast in (False, True):
            c1 = assemble(inst_fn, arch=arch, via_text=False, fast=fast, tsan=False)
            c2 = assemble(inst_fn, arch=arch, via_text=True, fast=fast, tsan=False)
            assert c1 == c2 and len(c1) > 0, (arch, fast)


def test_non_tsan_assemble_is_noop() -> None:
    if _rt.get_build_info()['tsan']:
        assert _rt.get_tsan_addrs() is not None
        return

    assert _rt.get_tsan_addrs() is None
    fn = _build_all_ops_fn().fn
    assert instrument_tsan(fn) is fn
    for arch in ('amd64', 'arm64'):
        assert assemble(fn, arch=arch) == assemble(fn, arch=arch, tsan=False)


_PROOF_OF_LIFE_SRC = """
import ctypes
import sys
import threading

from paal import _rt
from paal.mir.backend import assemble
from paal.mir.builder import FunctionBuilder
from paal.mir.nodes import Ty

assert _rt.get_build_info()['tsan'], _rt.get_build_info()
arch = _rt.get_build_info()['machine']
mode = sys.argv[1]

def _compile(fn):
    code = assemble(fn, arch=arch)
    mem = _rt.CodeMemory(len(code))
    mem.write(0, code)
    mem.make_executable()
    return mem

if mode == 'racy':
    b = FunctionBuilder('racy_inc', ret=Ty.L, params=[(Ty.L, 'p'), (Ty.L, 'n')])
    b.block('start')
    p, n = b.param('p'), b.param('n')
    i = b.alloc8(8)
    b.store(0, i)
    b.jmp('loop')
    b.block('loop')
    iv = b.load(i)
    b.jnz(b.cmp('csltl', iv, n, ty=Ty.W), 'body', 'done')
    b.block('body')
    v = b.load(p)
    b.store(b.add(v, 1), p)
    b.store(b.add(iv, 1), i)
    b.jmp('loop')
    b.block('done')
    b.ret(0)
    mem = _compile(b.fn)
    fn = ctypes.CFUNCTYPE(ctypes.c_int64, ctypes.c_void_p, ctypes.c_int64)(mem.addr)
    cell = ctypes.c_uint64(0)
    addr = ctypes.addressof(cell)
    barrier = threading.Barrier(2)
    def run():
        barrier.wait()
        fn(addr, 20000)
        barrier.wait()
    ts = [threading.Thread(target=run) for _ in range(2)]
    for t in ts:
        t.start()
    for t in ts:
        t.join()

elif mode == 'spinlock':
    b = FunctionBuilder('locked_inc', ret=Ty.L, params=[(Ty.L, 'lk'), (Ty.L, 'p'), (Ty.L, 'n')])
    b.block('start')
    lk, p, n = b.param('lk'), b.param('p'), b.param('n')
    i = b.alloc8(8)
    b.store(0, i)
    b.jmp('loop')
    b.block('loop')
    iv = b.load(i)
    b.jnz(b.cmp('csltl', iv, n, ty=Ty.W), 'spin', 'done')
    b.block('spin')
    ok = b.casb(lk, 0, 1)
    b.jnz(ok, 'crit', 'spin')
    b.block('crit')
    v = b.load(p)
    b.store(b.add(v, 1), p)
    b.store(0, lk, ty=Ty.W, op='stlrb')
    b.store(b.add(iv, 1), i)
    b.jmp('loop')
    b.block('done')
    b.ret(0)
    mem = _compile(b.fn)
    fn = ctypes.CFUNCTYPE(ctypes.c_int64, ctypes.c_void_p, ctypes.c_void_p, ctypes.c_int64)(mem.addr)
    lk = ctypes.c_uint8(0)
    cell = ctypes.c_uint64(0)
    lk_addr = ctypes.addressof(lk)
    cell_addr = ctypes.addressof(cell)
    barrier = threading.Barrier(2)
    def run():
        barrier.wait()
        fn(lk_addr, cell_addr, 500)
        barrier.wait()
    ts = [threading.Thread(target=run) for _ in range(2)]
    for t in ts:
        t.start()
    for t in ts:
        t.join()
    assert cell.value == 1000, cell.value

elif mode == 'handoff':
    bp = FunctionBuilder('pub', ret=Ty.L, params=[(Ty.L, 'data'), (Ty.L, 'flag')])
    bp.block('start')
    bp.store(0xCAFE, bp.param('data'))
    bp.store(1, bp.param('flag'), op='stlrl')
    bp.ret(0)
    bc = FunctionBuilder('sub', ret=Ty.L, params=[(Ty.L, 'data'), (Ty.L, 'flag')])
    bc.block('start')
    bc.jmp('wait')
    bc.block('wait')
    f = bc.load(bc.param('flag'), op='ldarl')
    bc.jnz(f, 'read', 'wait')
    bc.block('read')
    bc.ret(bc.load(bc.param('data')))
    mp, mc = _compile(bp.fn), _compile(bc.fn)
    fpub = ctypes.CFUNCTYPE(ctypes.c_int64, ctypes.c_void_p, ctypes.c_void_p)(mp.addr)
    fsub = ctypes.CFUNCTYPE(ctypes.c_int64, ctypes.c_void_p, ctypes.c_void_p)(mc.addr)
    data = ctypes.c_uint64(0)
    flag = ctypes.c_uint64(0)
    got = []
    t1 = threading.Thread(target=lambda: fpub(ctypes.addressof(data), ctypes.addressof(flag)))
    t2 = threading.Thread(target=lambda: got.append(fsub(ctypes.addressof(data), ctypes.addressof(flag))))
    t1.start()
    t2.start()
    t1.join()
    t2.join()
    assert got == [0xCAFE], got
"""


def test_tsan_runtime_proof_of_life() -> None:
    if not _rt.get_build_info()['tsan']:
        pytest.skip('requires TSan-instrumented build')

    pkg_root = os.path.dirname(os.path.dirname(os.path.abspath(_rt.__file__)))
    env = dict(os.environ)
    env['PYTHONPATH'] = pkg_root
    # Isolate subprocess TSAN_OPTIONS from any outer log_path so intentional race writes to stderr cleanly.
    env['TSAN_OPTIONS'] = 'halt_on_error=0:exitcode=66'

    r_racy = subprocess.run(  # noqa: S603
        [sys.executable, '-c', _PROOF_OF_LIFE_SRC, 'racy'],
        cwd=pkg_root,
        env=env,
        capture_output=True,
        text=True,
        timeout=120,
        check=False,
    )
    assert r_racy.returncode == 66, (r_racy.returncode, r_racy.stderr[-1000:])
    assert 'WARNING: ThreadSanitizer: data race' in r_racy.stderr

    for mode in ('spinlock', 'handoff'):
        r_ok = subprocess.run(  # noqa: S603
            [sys.executable, '-c', _PROOF_OF_LIFE_SRC, mode],
            cwd=pkg_root,
            env=env,
            capture_output=True,
            text=True,
            timeout=120,
            check=False,
        )
        assert r_ok.returncode == 0, (mode, r_ok.returncode, r_ok.stderr[-1000:])
        assert 'WARNING: ThreadSanitizer' not in r_ok.stderr
