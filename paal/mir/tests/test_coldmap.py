"""
Tests for generic MIR `ColdExit` / `ColdCall` stackmaps:
- Cross-arch (`amd64` + `arm64`) `via_text=False`, `via_text=True`, and `WorkerTextStage` byte-for-byte & stackmap
  parity.
- TSan / ASan MIR instrumentation passes preserve `ColdExit` / `ColdCall` cleanly.
- Native execution tests verifying exact physical value recovery across live GPRs, spilled stack slots (32 live ints),
  IEEE-754 floats (both register and spilled), constants, loop exits, and resuming `ColdCall` with preserved
  live-through values.
"""
import ctypes as ct
import struct

import pytest

from ... import _rt
from ...qbe.types import LOC_CONST
from ...qbe.types import LOC_REG
from ...qbe.types import LOC_SLOT
from ...qbe.types import LOC_SLOT_ADDR
from ...qbe.types import StackMapLoc
from ..asan import asan_addrs
from ..asan import instrument_asan
from ..backend import assemble
from ..builder import FunctionBuilder
from ..nodes import Ty
from ..textstage import WorkerTextStage
from ..textstage import set_text_stage
from ..tsan import instrument_tsan


##


def _native_arch() -> str | None:
    m = _rt.get_build_info()['machine']
    return m if m in ('arm64', 'amd64') else None


def _read_loc(loc: StackMapLoc, fp: int, reg_save: int) -> int:
    if loc.kind == LOC_REG:
        return ct.c_uint64.from_address(reg_save + 8 * loc.val).value
    if loc.kind == LOC_SLOT:
        return ct.c_uint64.from_address(fp + loc.val).value
    if loc.kind == LOC_CONST:
        return loc.val
    if loc.kind == LOC_SLOT_ADDR:
        return fp + loc.val
    raise AssertionError(f'unexpected loc kind: {loc}')


def _read_loc_f64(loc: StackMapLoc, fp: int, reg_save: int) -> float:
    bits = _read_loc(loc, fp, reg_save)
    return struct.unpack('<d', struct.pack('<Q', bits))[0]


def _make_sample_fn(handler_addr: int, ctx_val: int) -> FunctionBuilder:
    b = FunctionBuilder('sample', ret=Ty.L, params=[(Ty.L, 'a'), (Ty.L, 'b'), (Ty.D, 'x')])
    b.block('start')
    a, bp, x = b.param('a'), b.param('b'), b.param('x')
    s = b.add(a, bp)
    d = b.add(x, b.sltof(a), ty=Ty.D)
    b.jnz(b.cmp('ceql', a, 1, ty=Ty.W), 'cold_exit', 'mid')

    b.block('mid')
    b.jnz(b.cmp('ceql', a, 2, ty=Ty.W), 'cold_resume', 'hot_ret')

    b.block('cold_resume', cold=True)
    res = b.cold_call(101, handler_addr, ctx_val, (a, bp, s, d, 42))
    assert res is not None
    b.jmp('after_resume')

    b.block('after_resume')
    out = b.add(res, s)
    b.ret(out)

    b.block('hot_ret')
    b.ret(s)

    b.block('cold_exit', cold=True)
    b.cold_exit(102, handler_addr, ctx_val, (a, bp, s, d, 999))
    return b


@pytest.mark.parametrize('arch', ['amd64', 'arm64'])
def test_mir_coldmap_routes_byte_identical(arch: str) -> None:
    b = _make_sample_fn(0x112233445566, 0x778899AABBCC)
    sm_direct: dict[int, tuple[StackMapLoc, ...]] = {}
    sm_text: dict[int, tuple[StackMapLoc, ...]] = {}
    c_direct = assemble(b.fn, arch, via_text=False, stackmaps_out=sm_direct)
    c_text = assemble(b.fn, arch, via_text=True, stackmaps_out=sm_text)
    assert c_direct == c_text
    assert sm_direct == sm_text
    assert set(sm_direct) == {101, 102}

    stage = WorkerTextStage()
    try:
        set_text_stage(stage)
        sm_worker: dict[int, tuple[StackMapLoc, ...]] = {}
        c_worker = assemble(b.fn, arch, stackmaps_out=sm_worker)
        assert c_worker == c_direct
        assert sm_worker == sm_direct
    finally:
        set_text_stage(None)
        stage.close()


@pytest.mark.parametrize('arch', ['amd64', 'arm64'])
def test_mir_coldmap_tsan_and_asan_passes(arch: str) -> None:
    b = _make_sample_fn(0x112233445566, 0x778899AABBCC)
    fake_tsan = {
        k: 0x10000 + i * 16
        for i, k in enumerate((
            'func_entry', 'func_exit',
            'read1', 'read2', 'read4', 'read8',
            'unaligned_read2', 'unaligned_read4', 'unaligned_read8',
            'write1', 'write2', 'write4', 'write8',
            'unaligned_write2', 'unaligned_write4', 'unaligned_write8',
            'atomic8_load', 'atomic16_load', 'atomic32_load', 'atomic64_load',
            'atomic8_store', 'atomic16_store', 'atomic32_store', 'atomic64_store',
            'atomic8_cas_val',
        ))
    }
    fake_asan = {
        'load1': 0x20000, 'loadN': 0x20010,
        'store1': 0x20020, 'storeN': 0x20030,
        'poison': 0x20040, 'unpoison': 0x20050,
    }
    sm_t: dict[int, tuple[StackMapLoc, ...]] = {}
    sm_a: dict[int, tuple[StackMapLoc, ...]] = {}
    assert assemble(instrument_tsan(b.fn, fake_tsan), arch, stackmaps_out=sm_t)
    assert assemble(instrument_asan(b.fn, fake_asan), arch, stackmaps_out=sm_a)
    assert set(sm_t) == {101, 102}
    assert set(sm_a) == {101, 102}


def test_native_coldexit_and_coldcall_execution() -> None:
    arch = _native_arch()
    if arch is None:
        pytest.skip('native execution requires amd64 or arm64')

    captured: list[tuple[int, int, list[int], float]] = []
    smaps: dict[int, tuple[StackMapLoc, ...]] = {}

    handler_ty = ct.CFUNCTYPE(ct.c_uint64, ct.c_uint64, ct.c_uint64, ct.c_uint64, ct.c_uint32)

    @handler_ty
    def handler(ctx: int, fp: int, reg_save: int, site_id: int) -> int:
        locs = smaps[site_id]
        a = _read_loc(locs[0], fp, reg_save)
        bp = _read_loc(locs[1], fp, reg_save)
        s = _read_loc(locs[2], fp, reg_save)
        d = _read_loc_f64(locs[3], fp, reg_save)
        k = _read_loc(locs[4], fp, reg_save)
        captured.append((ctx, site_id, [a, bp, s, k], d))
        if site_id == 101:
            return 1000 + int(d * 10)
        return a * 10000 + bp * 100 + int(d * 10) + k

    h_addr = ct.cast(handler, ct.c_void_p).value
    assert h_addr is not None
    ctx_magic = 0x123456789ABCDEF0
    b = _make_sample_fn(h_addr, ctx_magic)
    code = assemble(b.fn, arch, stackmaps_out=smaps)
    mem = _rt.CodeMemory(len(code))
    mem.write(0, code)
    mem.make_executable()
    fn = ct.CFUNCTYPE(ct.c_uint64, ct.c_uint64, ct.c_uint64, ct.c_double)(mem.addr)

    # 1. Hot path (neither coldmap taken)
    assert fn(5, 7, 2.5) == 12
    assert captured == []

    # 2. Terminating ColdExit (site 102)
    res_exit = fn(1, 20, 3.5)
    # d = 3.5 + 1.0 = 4.5 -> int(d*10) = 45
    assert res_exit == 1 * 10000 + 20 * 100 + 45 + 999
    assert captured[-1] == (ctx_magic, 102, [1, 20, 21, 999], 4.5)

    # 3. Resuming ColdCall (site 101) — returns 1000 + int(d*10), then JIT adds preserved `s = a + b`!
    res_call = fn(2, 30, 4.5)
    # d = 4.5 + 2.0 = 6.5 -> handler returns 1065; JIT resumes and adds s = 32 -> 1097!
    assert res_call == 1065 + 32
    assert captured[-1] == (ctx_magic, 101, [2, 30, 32, 42], 6.5)


def test_native_many_spilled_ints_and_floats_in_loop() -> None:
    arch = _native_arch()
    if arch is None:
        pytest.skip('native execution requires amd64 or arm64')

    smaps: dict[int, tuple[StackMapLoc, ...]] = {}
    handler_ty = ct.CFUNCTYPE(ct.c_uint64, ct.c_uint64, ct.c_uint64, ct.c_uint64, ct.c_uint32)

    @handler_ty
    def handler(ctx: int, fp: int, reg_save: int, site_id: int) -> int:
        assert ctx == 0xCAFEBABE
        assert site_id == 77
        locs = smaps[site_id]
        total = 0
        for idx in range(32):
            total += _read_loc(locs[idx], fp, reg_save)
        for idx in range(32, 42):
            total += int(_read_loc_f64(locs[idx], fp, reg_save))
        # loop counter i
        total += _read_loc(locs[42], fp, reg_save) * 100000
        return total

    h_addr = ct.cast(handler, ct.c_void_p).value
    assert h_addr is not None

    b = FunctionBuilder('spilly_exec', ret=Ty.L, params=[(Ty.L, 'arr'), (Ty.L, 'farr'), (Ty.L, 'trip')])
    b.block('start')
    arr, farr, trip = b.param('arr'), b.param('farr'), b.param('trip')
    # 32 live ints (> both amd64's 14 and arm64's 26 allocatable GPRs) + 10 live floats force real spills on both arches
    ivs = [b.load(b.add(arr, i * 8)) for i in range(32)]
    fvs = [b.load(b.add(farr, j * 8), ty=Ty.D) for j in range(10)]
    ic = b.alloc8(8)
    b.store(0, ic)
    b.jmp('loop')

    b.block('loop')
    i_val = b.load(ic)
    b.jnz(b.cmp('ceql', i_val, trip, ty=Ty.W), 'bail', 'step')

    b.block('step')
    b.store(b.add(i_val, 1), ic)
    b.jnz(b.cmp('csltl', i_val, 100, ty=Ty.W), 'loop', 'done')

    b.block('done')
    acc = ivs[0]
    for v in ivs[1:]:
        acc = b.add(acc, v)
    facc = fvs[0]
    for fv in fvs[1:]:
        facc = b.add(facc, fv, ty=Ty.D)
    b.ret(b.add(acc, b.dtosi(facc)))

    b.block('bail', cold=True)
    b.cold_exit(77, h_addr, 0xCAFEBABE, (*ivs, *fvs, i_val))

    code = assemble(b.fn, arch, stackmaps_out=smaps)
    assert any(l.kind == LOC_SLOT for l in smaps[77])
    if asan_addrs() is None:
        assert any(l.kind == LOC_REG for l in smaps[77])

    mem = _rt.CodeMemory(len(code))
    mem.write(0, code)
    mem.make_executable()
    fn = ct.CFUNCTYPE(ct.c_uint64, ct.c_void_p, ct.c_void_p, ct.c_uint64)(mem.addr)

    arr_c = (ct.c_uint64 * 32)(*[100 + i * 3 for i in range(32)])
    farr_c = (ct.c_double * 10)(*[float(10 + j * 5) for j in range(10)])
    exp_sum = sum(100 + i * 3 for i in range(32)) + sum(10 + j * 5 for j in range(10))

    assert fn(ct.addressof(arr_c), ct.addressof(farr_c), 7) == exp_sum + 7 * 100000
    assert fn(ct.addressof(arr_c), ct.addressof(farr_c), 200) == exp_sum


def test_native_exec_coldexit_alloc8_slot_addr() -> None:
    arch = _native_arch()
    if arch is None:
        pytest.skip('native execution only on amd64/arm64')
    smaps: dict[int, tuple[StackMapLoc, ...]] = {}

    @ct.CFUNCTYPE(ct.c_uint64, ct.c_uint64, ct.c_uint64, ct.c_uint64, ct.c_uint32)
    def handler(ctx: int, fp: int, reg_save: int, site_id: int) -> int:
        assert ctx == 0x55AA
        assert site_id == 91
        locs = smaps[91]
        if asan_addrs() is None:
            assert locs[0].kind == LOC_SLOT_ADDR
        buf_addr = _read_loc(locs[0], fp, reg_save)
        w0 = ct.c_uint64.from_address(buf_addr).value
        w1 = ct.c_uint64.from_address(buf_addr + 8).value
        extra = _read_loc(locs[1], fp, reg_save)
        return w0 * 100 + w1 * 10 + extra

    h_addr = ct.cast(handler, ct.c_void_p).value
    assert h_addr is not None

    b = FunctionBuilder('alloc8_exec', ret=Ty.L, params=[(Ty.L, 'a'), (Ty.L, 'b'), (Ty.L, 'flag')])
    b.block('start')
    a, bv, flag = b.param('a'), b.param('b'), b.param('flag')
    buf = b.alloc8(16)
    b.store(a, buf)
    b.store(bv, b.add(buf, 8))
    b.jnz(b.cmp('cnel', flag, 0, ty=Ty.W), 'bail', 'ok')

    b.block('ok')
    b.ret(b.add(b.load(buf), b.load(b.add(buf, 8))))

    b.block('bail', cold=True)
    b.cold_exit(91, h_addr, 0x55AA, (buf, flag))

    code = assemble(b.fn, arch, stackmaps_out=smaps)
    mem = _rt.CodeMemory(len(code))
    mem.write(0, code)
    mem.make_executable()
    fn = ct.CFUNCTYPE(ct.c_uint64, ct.c_uint64, ct.c_uint64, ct.c_uint64)(mem.addr)

    assert fn(7, 3, 0) == 10
    assert fn(7, 3, 5) == 7 * 100 + 3 * 10 + 5
