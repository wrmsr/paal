"""
Tests for `CC_PRESERVE_GPR` / `CC_PRESERVE_ALL` calling conventions and `paal/llpy/preserve.py` wrappers
(docs/137 §5.3):
- Adversarial native execution against a callee that smashes EVERY caller-saved GPR and XMM register, asserts
  16-byte stack alignment (`movaps [rsp]`), and verifies the `rbp` frame-pointer chain through the wrapper.
- Direct vs `via_text=True` bit-identity on both `amd64` and `arm64`, across `fast=False` and `fast=True`.
- ASan and TSan MIR instrumentation parity (`via_text=False/True`, `amd64`/`arm64`).
- QBE `verify_analyses=True` parity across `amd64`, `arm64`, and `rv64` (platform fallback).
- Cross-arch wrapper encoding verification (`endbr64`/FP chain on `amd64`, `bti c`/FP chain on `arm64`).
- End-to-end HIR + Vault low-map relocation + cross-arch `HelperSlot` + cross-thread & signal execution.
"""
import builtins
import ctypes as ct
import functools
import io
import os
import signal
import threading
import unittest.mock

import pytest

from ... import _rt
from ...asm.amd64.assembler import Amd64Assembler
from ...asm.amd64.operands import Amd64Memory
from ...llpy.preserve import PRESERVE_WRAPPERS
from ...llpy.preserve import assemble_preserve_wrapper
from ...qbe import util as qbe_util
from ...qbe.amd64 import targ as amd64_targ
from ...qbe.arm64 import targ as arm64_targ
from ...qbe.driver import Driver
from ...qbe.rv64 import targ as rv64_targ
from ...targets import Target
from ...targets import get_native_target
from ..asan import instrument_asan
from ..backend import assemble
from ..builder import FunctionBuilder
from ..nodes import CC_DEFAULT
from ..nodes import CC_PRESERVE_ALL
from ..nodes import CC_PRESERVE_GPR
from ..nodes import Ty
from ..render import render_function
from ..tsan import instrument_tsan


##


def _build_amd64_smasher(n_gargs: int, *, void_ret: bool = False) -> _rt.CodeMemory:
    """
    Build a native amd64 callee that:
    1. Verifies 16-byte stack alignment via `movaps xmm0, [rsp]` after `push rbp; mov rbp, rsp; sub rsp, 16`.
    2. Walks the caller's saved frame pointer `[rbp]` and asserts it points to a valid non-null caller frame
       with saved return address `8(%rbp)` (matching ASan/TSan/gdb FP unwinding).
    3. Combines the `n_gargs` integer arguments into `rax` (unless `void_ret`).
    4. Deliberately destroys EVERY SysV caller-saved GPR (`rdi, rsi, rdx, rcx, r8, r9, r10, r11`) and EVERY
       `xmm0..xmm15` register before returning!
    """

    a = Amd64Assembler()
    a.emit('endbr64')
    a.emit('pushq', a.RBP)
    a.emit('movq', a.RSP, a.RBP)
    a.emit('subq', 16, a.RSP)
    # Faults with SIGSEGV (#GP) if the preserve wrapper broke 16-byte SysV stack alignment!
    a.emit('movaps', a.XMM0, Amd64Memory(a.RSP, None, 1, 0))

    # Walk frame pointer chain: `[rbp]` is wrapper's rbp; `[[rbp]]` is caller's rbp (both must be readable & aligned).
    a.emit('movq', Amd64Memory(a.RBP, None, 1, 0), a.R10)  # wrapper's rbp
    a.emit('movq', Amd64Memory(a.R10, None, 1, 0), a.R11)  # caller's rbp (would fault if FP chain broken!)
    a.emit('movq', Amd64Memory(a.R10, None, 1, 8), a.R10)  # caller's retaddr

    arg_regs = (a.RDI, a.RSI, a.RDX, a.RCX, a.R8, a.R9)
    a.emit('movq', 17, a.RAX)
    weights = (1, 10, 100, 1000, 10000, 100000)
    for k in range(n_gargs):
        a.emit('imulq', weights[k], arg_regs[k], arg_regs[k])
        a.emit('addq', arg_regs[k], a.RAX)

    if void_ret:
        a.emit('movq', 0xBAD0_0000_0000_DEAD, a.RAX)

    for reg in (a.RDI, a.RSI, a.RDX, a.RCX, a.R8, a.R9, a.R10, a.R11):
        a.emit('movq', 0xBAD0_CAFE_DEAD_BEEF, reg)
    a.emit('movq', 0x4059000000000000, a.R10)  # 100.0
    for k in range(16):
        a.emit('movq', a.R10, getattr(a, f'XMM{k}'))

    a.emit('leave')
    a.emit('ret')
    code = bytes(a.buffer.finish().data)
    mem = _rt.CodeMemory(len(code), pool='stubs')
    mem.write(0, code)
    mem.make_executable()
    return mem


def _build_pressure_caller(
        callee_addr: int,
        *,
        cc: int,
        n_gargs: int,
        void_ret: bool = False,
        n_live_gpr: int = 10,
        n_live_fpr: int = 10,
):
    b = FunctionBuilder(f'caller_cc{cc}_a{n_gargs}_v{int(void_ret)}', ret=Ty.L, params=[(Ty.L, 'x'), (Ty.D, 'f')])
    b.block('entry')
    p = b.param('x')
    f = b.param('f')
    gs = [b.add(p, i + 1) for i in range(n_live_gpr)]
    fs = [b.add(f, b.sltof(b.add(p, i)), ty=Ty.D) for i in range(n_live_fpr)]
    call_args = [(Ty.L, gs[i]) for i in range(n_gargs)]
    res = b.call(callee_addr, call_args, ty=None if void_ret else Ty.L, cc=cc)
    acc = gs[0] if res is None else res
    start_g = 1 if res is None else 0
    for g in gs[start_g:]:
        acc = b.add(acc, g)
    facc = fs[0]
    for fv in fs[1:]:
        facc = b.add(facc, fv, ty=Ty.D)
    acc = b.add(acc, b.dtosi(facc))
    b.ret(acc)
    return b.fn


def test_preserve_wrapper_encodings_cross_arch() -> None:
    """All registered preserve wrappers assemble cleanly for both amd64 and arm64 with proper CET/BTI & FP frames."""

    for name, spec in PRESERVE_WRAPPERS.items():
        a64 = assemble_preserve_wrapper(0x7F12_3456_7890, arch='amd64', cc=spec.cc, n_gargs=spec.n_gargs)
        # amd64: `endbr64` (f3 0f 1e fa), `push rbp` (55), `mov rsp, rbp` (48 89 e5), ends in `leave; ret` (c9 c3)
        assert a64[:4] == b'\xf3\x0f\x1e\xfa', (name, a64[:8].hex())
        assert a64[4:8] == b'\x55\x48\x89\xe5', (name, a64[:8].hex())
        assert a64[-2:] == b'\xc9\xc3', (name, a64[-4:].hex())

        arm = assemble_preserve_wrapper(0x7F12_3456_7890, arch='arm64', cc=spec.cc, n_gargs=spec.n_gargs)
        assert len(arm) % 4 == 0
        # arm64: `hint #34` (`bti c`: 5f 24 03 d5) and ends with `ret` (c0 03 5f d6)
        assert arm[:4] == b'\x5f\x24\x03\xd5', (name, arm[:8].hex())
        assert arm[-4:] == b'\xc0\x03\x5f\xd6', (name, arm[-8:].hex())


@pytest.mark.parametrize('n_gargs', [0, 1, 2, 3, 6])
@pytest.mark.parametrize('void_ret', [False, True])
@pytest.mark.parametrize('fast', [False, True])
def test_adversarial_clobber_execution_and_via_text_parity(n_gargs: int, void_ret: bool, fast: bool) -> None:
    """
    Execute compiled callers with high GPR + FP register pressure across an adversarial callee that destroys every
    platform caller-saved GPR and XMM0..XMM15, verifies 16B alignment, and walks the FP chain.
    """

    native_arch = get_native_target().arch
    if native_arch != 'amd64':
        pytest.skip('native amd64 smasher test')

    smash_mem = _build_amd64_smasher(n_gargs, void_ret=void_ret)
    sizes_amd64: dict[int, int] = {}
    sizes_arm64: dict[int, int] = {}

    for cc in (CC_DEFAULT, CC_PRESERVE_GPR, CC_PRESERVE_ALL):
        if cc == CC_DEFAULT:
            target_addr = smash_mem.addr
            w_mem = None
        else:
            w_code = assemble_preserve_wrapper(smash_mem.addr, arch='amd64', cc=cc, n_gargs=n_gargs)
            w_mem = _rt.CodeMemory(len(w_code), pool='stubs')
            w_mem.write(0, w_code)
            w_mem.make_executable()
            target_addr = w_mem.addr

        fn = _build_pressure_caller(target_addr, cc=cc, n_gargs=n_gargs, void_ret=void_ret)
        code_dir = assemble(fn, arch='amd64', via_text=False, fast=fast)
        code_txt = assemble(fn, arch='amd64', via_text=True, fast=fast)
        assert code_dir == code_txt, (cc, n_gargs, void_ret, fast)
        sizes_amd64[cc] = len(code_dir)

        a64_dir = assemble(fn, arch='arm64', via_text=False, fast=fast)
        a64_txt = assemble(fn, arch='arm64', via_text=True, fast=fast)
        assert a64_dir == a64_txt, (cc, n_gargs, void_ret, fast)
        sizes_arm64[cc] = len(a64_dir)

        # Verify IL text spelling & QBE `verify_analyses=True` across amd64, arm64, and rv64 (fallback).
        il_text = render_function(fn)
        if cc == CC_PRESERVE_GPR:
            assert 'call preserve_gpr ' in il_text
        elif cc == CC_PRESERVE_ALL:
            assert 'call preserve_all ' in il_text
        else:
            assert 'preserve_' not in il_text

        for t_fn in (amd64_targ.t_amd64_sysv, arm64_targ.t_arm64, rv64_targ.t_rv64):
            ctx = qbe_util.Context()
            qbe_util.set_target(ctx, t_fn())
            ctx.options['fast'] = fast
            ctx.options['verify_analyses'] = True
            out = io.StringIO()
            Driver(ctx, out).parse(io.StringIO(il_text), '<preserve-test>')
            assert out.getvalue()

        cm = _rt.CodeMemory(len(code_dir))
        cm.write(0, code_dir)
        cm.make_executable()
        cfunc = ct.CFUNCTYPE(ct.c_int64, ct.c_int64, ct.c_double)(cm.addr)
        x = 5
        f = 1.0
        got = cfunc(x, f)
        gs = [x + i + 1 for i in range(10)]
        fs_sum = sum(int(f) + x + i for i in range(10))
        weights = (1, 10, 100, 1000, 10000, 100000)
        ret_v = 0 if void_ret else (17 + sum(gs[k] * weights[k] for k in range(n_gargs)))
        expected = ret_v + sum(gs) + fs_sum
        assert got == expected, (cc, n_gargs, void_ret, fast, got, expected)
        del w_mem

    # Under optimizing compilation (`fast=False`) with 10 live GPRs + 10 live FPRs across the call,
    # `CC_PRESERVE_ALL` must produce strictly smaller code than `CC_DEFAULT` on both arches.
    if not fast and n_gargs <= 3:
        assert sizes_amd64[CC_PRESERVE_ALL] < sizes_amd64[CC_DEFAULT], (n_gargs, sizes_amd64)
        assert sizes_arm64[CC_PRESERVE_ALL] < sizes_arm64[CC_DEFAULT], (n_gargs, sizes_arm64)


@pytest.mark.parametrize('arch', ['amd64', 'arm64'])
@pytest.mark.parametrize('cc', [CC_PRESERVE_GPR, CC_PRESERVE_ALL])
def test_preserve_cc_asan_and_tsan_instrumentation_via_text(arch: str, cc: int) -> None:
    """ASan and TSan MIR instrumentation preserve `Call.cc` and remain `via_text`-bit-identical cross-arch."""

    fn = _build_pressure_caller(0x1122_3344_5566, cc=cc, n_gargs=3)
    asan_addrs = {
        k: 0x20000 + i * 0x100
        for i, k in enumerate(('load1', 'loadN', 'store1', 'storeN', 'poison', 'unpoison'))
    }
    tsan_addrs = {
        k: 0x30000 + i * 0x100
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
    for inst_fn in (instrument_asan(fn, asan_addrs), instrument_tsan(fn, tsan_addrs)):
        for fast in (False, True):
            c1 = assemble(inst_fn, arch=arch, via_text=False, fast=fast, asan=False, tsan=False)
            c2 = assemble(inst_fn, arch=arch, via_text=True, fast=fast, asan=False, tsan=False)
            assert c1 == c2 and len(c1) > 0, (arch, cc, fast)


def test_hir_preserve_wrappers_vault_relocation_cross_arch_and_execution() -> None:
    """
    End-to-end HIR coverage for §5.3 preserve wrappers:
    1. Vault relocation under `[64 KiB .. 4 GiB)` low-mapped-memory + cross-arch `arm64` compilation emits
       `HelperSlot('pm_*')` entries cleanly.
    2. Compiled execution exercises `pm_all_ll_check_periodic` (via deterministic SIGALRM), `pm_all_Py_IncRef`
       (via cross-thread foreign-owned objects), `pm_gpr_ll_decref_fast`, and `pm_gpr_ll_close_sr_if_nofin`.
    """

    from ...hir.profiling.reading import RecordedProfile  # noqa: PLC0415
    from ...hir.profiling.store import ProfileStore  # noqa: PLC0415
    from ...hir.runtime.compiling import Inputs  # noqa: PLC0415
    from ...hir.runtime.tiers import OPTIMIZING as _OPT_TIER  # noqa: PLC0415
    from ...hir.testing import drive  # noqa: PLC0415
    from ...hir.testing import hir_session  # noqa: PLC0415
    from ...hir.vault import mirrewrite  # noqa: PLC0415
    from ...hir.vault.loader import materialize_artifact  # noqa: PLC0415
    from ...hir.vault.reloc import compile_relocatable  # noqa: PLC0415

    def loop_and_churn(items: list[object], n: int) -> tuple[int, list[object]]:
        out: list[object] = []
        acc = 0
        box: tuple[object, int] = (0, 0)
        for i in range(n):
            obj = items[i % len(items)]
            box = (obj, i)
            out.append(box[0])
            acc += i
        return acc, out

    # 1. Native Vault relocation under wide low map + cross-arch arm64 compilation
    wide_low_map = ((0x0001_0000, 0x1_0000_0000),)
    with unittest.mock.patch.object(mirrewrite, '_read_proc_maps', return_value=wide_low_map):
        art_native = compile_relocatable(
            loop_and_churn.__code__,
            Inputs(
                tier=_OPT_TIER,
                profile=RecordedProfile(ProfileStore()),
                dicts=(loop_and_churn.__globals__, builtins.__dict__),
                allow_instrumented=True,
            ),
            direct_entries=False,
            entry_mode='eval_frame',
        )
        helper_names = {getattr(s, 'name', '') for s in art_native.patch_slots}
        assert 'pm_all_ll_check_periodic' in helper_names, helper_names
        assert (
            'pm_gpr_ll_decref_fast' in helper_names or 'pm_gpr_ll_close_sr_if_nofin' in helper_names
        ), helper_names

        loaded = materialize_artifact(
            art_native,
            loop_and_churn.__code__,
            own_globals=loop_and_churn.__globals__,
            own_builtins=builtins.__dict__,
            direct_entries=False,
            verify_epoch=False,
        )
        assert loaded.mem.size > 0

    # Cross-arch arm64 Vault compilation from amd64 host must succeed without emitting native CodeMemory for arm64.
    art_arm64 = compile_relocatable(
        loop_and_churn.__code__,
        Inputs(
            tier=_OPT_TIER,
            profile=RecordedProfile(ProfileStore()),
            dicts=(loop_and_churn.__globals__, builtins.__dict__),
            allow_instrumented=True,
        ),
        target=Target('arm64', 'linux'),
        direct_entries=False,
        entry_mode='eval_frame',
    )
    arm64_helpers = {getattr(s, 'name', '') for s in art_arm64.patch_slots}
    assert 'pm_all_ll_check_periodic' in arm64_helpers, arm64_helpers

    # 2. Compiled execution: allocate foreign-owned objects on another thread so `pm_all_Py_IncRef` and
    #    `pm_gpr_ll_decref_fast` / `pm_gpr_ll_close_sr_if_nofin` fire on real cross-thread objects, and
    #    fire a SIGALRM inside a tight backedge loop to exercise `pm_all_ll_check_periodic`!
    foreign_items: list[object] = []

    def _maker() -> None:
        foreign_items.extend([[k] for k in range(8)])

    t = threading.Thread(target=_maker)
    t.start()
    t.join()

    def tight_periodic_loop(n: int, trigger_fn, x: float) -> float:
        a = x + 1.0
        b = x + 2.0
        c = x + 3.0
        d = x + 4.0
        for i in range(n):
            if i == 100:
                trigger_fn()
            a = a + 0.25
            b = b + 0.5
            c = c + 0.75
            d = d + 1.0
        return a + b + c + d

    with hir_session():
        drive(loop_and_churn, [(foreign_items, 32)])
        drive(tight_periodic_loop, [(200, lambda: None, 1.0)])

        acc, out = loop_and_churn(foreign_items, 64)
        assert acc == sum(range(64))
        assert len(out) == 64 and out[0] is foreign_items[0]

        seen: list[str] = []

        def _sig_handler(signum: int, frame: object) -> None:
            seen.append(getattr(getattr(frame, 'f_code', None), 'co_name', ''))

        kill_self = functools.partial(os.kill, os.getpid(), signal.SIGALRM)
        prev = signal.signal(signal.SIGALRM, _sig_handler)
        try:
            got = tight_periodic_loop(2000, kill_self, 1.0)
            assert seen == ['tight_periodic_loop'], seen
            assert got == pytest.approx(14.0 + 2000 * 2.5)
        finally:
            signal.signal(signal.SIGALRM, prev)
