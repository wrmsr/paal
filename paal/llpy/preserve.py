"""
Shared calling-convention adapter wrappers (`PRESERVE_GPR` / `PRESERVE_ALL`, docs/137 §5.3).

Each wrapper is a tiny (~60-300 B) per-process assembly stub allocated in `_rt.CodeMemory(..., pool='stubs')` that:
1. Establishes a standard frame-pointer frame (`rbp` on amd64, `x29`/`x30` on arm64) with strict 16-byte stack
   alignment so ASan, TSan, perf, and gdb unwind cleanly through any wrapped C / `llpy` helper.
2. Saves all caller-saved registers promised by the private calling convention (`CC_PRESERVE_GPR` saves non-arg/non-ret
   caller-saved GPRs; `CC_PRESERVE_ALL` additionally saves caller-saved FP/XMM registers).
3. Invokes the real target helper with the original platform-ABI arguments intact.
4. Restores the saved registers without clobbering the return register (`rax` / `x0` or `xmm0` / `d0`) and returns.

Because wrappers are resolved lazily by name via `SymbolTable` / `CachingSymbolTable`, Vault artifacts reference them
through standard `HelperSlot` entries with zero extra `_rt` C++ helpers and zero disk-serialization overhead.
"""
import threading
import typing as ta

from .. import _rt
from ..mir.nodes import CC_PRESERVE_ALL
from ..mir.nodes import CC_PRESERVE_GPR
from ..targets import get_native_target
from ..utils import check


if ta.TYPE_CHECKING:
    from ..asm.arch.amd64.registers import Amd64Register
    from ..asm.arch.arm64.registers import Arm64Register


##


class PreserveSpec(ta.NamedTuple):
    """Contract for one named preserve-most wrapper stub."""

    target: str
    cc: int
    n_gargs: int
    n_fargs: int = 0
    has_fp_ret: bool = False


# Registered wrapper names -> (underlying helper symbol, calling convention, integer arg count).
PRESERVE_WRAPPERS: ta.Mapping[str, PreserveSpec] = {
    # Ultra-cold tier (`CC_PRESERVE_ALL`: preserves non-arg GPRs + all caller-saved FP/XMM regs).
    'pm_all_Py_IncRef': PreserveSpec('Py_IncRef', CC_PRESERVE_ALL, 1),
    'pm_all_ll_check_periodic': PreserveSpec('ll_check_periodic', CC_PRESERVE_ALL, 2),
    'pm_all_ll_check_periodic_no_python': PreserveSpec('ll_check_periodic_no_python', CC_PRESERVE_ALL, 2),
    'pm_all_rt_try_incref_compare': PreserveSpec('rt_try_incref_compare', CC_PRESERVE_ALL, 2),
    'pm_all_rt_try_incref_compare_strong': PreserveSpec('rt_try_incref_compare_strong', CC_PRESERVE_ALL, 3),
    # Runtime-sensitive refcount slow-path tier (`CC_PRESERVE_GPR`: saves only the 5 non-arg GPRs on amd64).
    'pm_gpr_ll_decref_fast': PreserveSpec('ll_decref_fast', CC_PRESERVE_GPR, 3),
    'pm_gpr_ll_close_sr_if_nofin': PreserveSpec('ll_close_sr_if_nofin', CC_PRESERVE_GPR, 3),
}


##
# Direct assembly wrapper builders (cross-arch safe; tested on both amd64 and arm64)


_AMD64_REGS: tuple[tuple[Amd64Register, ...], tuple[Amd64Register, ...]] | None = None
_ARM64_REGS: tuple[
    tuple[Arm64Register, ...],
    tuple[Arm64Register, ...],
    tuple[Arm64Register, ...],
] | None = None


def _amd64_regs() -> tuple[tuple[Amd64Register, ...], tuple[Amd64Register, ...]]:
    global _AMD64_REGS
    cached = _AMD64_REGS
    if cached is not None:
        return cached
    from ..asm.arch.amd64.registers import Amd64Registers  # noqa: PLC0415

    # SysV AMD64 non-RAX caller-saved GPRs, ordered with the 6 integer argument registers first (`n_gargs` prefix).
    gprs = (
        Amd64Registers.RDI,
        Amd64Registers.RSI,
        Amd64Registers.RDX,
        Amd64Registers.RCX,
        Amd64Registers.R8,
        Amd64Registers.R9,
        Amd64Registers.R10,
        Amd64Registers.R11,
    )
    # QBE allocates XMM0..XMM14 (XMM15 is reserved scratch).
    xmms = (
        Amd64Registers.XMM0,
        Amd64Registers.XMM1,
        Amd64Registers.XMM2,
        Amd64Registers.XMM3,
        Amd64Registers.XMM4,
        Amd64Registers.XMM5,
        Amd64Registers.XMM6,
        Amd64Registers.XMM7,
        Amd64Registers.XMM8,
        Amd64Registers.XMM9,
        Amd64Registers.XMM10,
        Amd64Registers.XMM11,
        Amd64Registers.XMM12,
        Amd64Registers.XMM13,
        Amd64Registers.XMM14,
    )
    res = (gprs, xmms)
    _AMD64_REGS = res
    return res


def _arm64_regs() -> tuple[
    tuple[Arm64Register, ...],
    tuple[Arm64Register, ...],
    tuple[Arm64Register, ...],
]:
    global _ARM64_REGS
    cached = _ARM64_REGS
    if cached is not None:
        return cached
    from ..asm.arch.arm64.registers import Arm64Registers  # noqa: PLC0415

    xs = (
        Arm64Registers.X0,
        Arm64Registers.X1,
        Arm64Registers.X2,
        Arm64Registers.X3,
        Arm64Registers.X4,
        Arm64Registers.X5,
        Arm64Registers.X6,
        Arm64Registers.X7,
        Arm64Registers.X8,
        Arm64Registers.X9,
        Arm64Registers.X10,
        Arm64Registers.X11,
        Arm64Registers.X12,
        Arm64Registers.X13,
        Arm64Registers.X14,
        Arm64Registers.X15,
    )
    # AAPCS64 caller-saved scalar FP regs used by QBE: d0..d7 and d16..d30 (d8..d15 are callee-saved, v31 reserved).
    d_low = (
        Arm64Registers.D0,
        Arm64Registers.D1,
        Arm64Registers.D2,
        Arm64Registers.D3,
        Arm64Registers.D4,
        Arm64Registers.D5,
        Arm64Registers.D6,
        Arm64Registers.D7,
    )
    d_high = (
        Arm64Registers.D16,
        Arm64Registers.D17,
        Arm64Registers.D18,
        Arm64Registers.D19,
        Arm64Registers.D20,
        Arm64Registers.D21,
        Arm64Registers.D22,
        Arm64Registers.D23,
        Arm64Registers.D24,
        Arm64Registers.D25,
        Arm64Registers.D26,
        Arm64Registers.D27,
        Arm64Registers.D28,
        Arm64Registers.D29,
        Arm64Registers.D30,
    )
    res = (xs, d_low, d_high)
    _ARM64_REGS = res
    return res


def warm_preserve(arch: str | None = None) -> None:
    """Pre-load target register tables on the clean thread so scratch compiles allocate zero persistent objects."""

    from ..workers.warming import ensure_asm_cache_warmer  # noqa: PLC0415

    ensure_asm_cache_warmer()
    a = arch or get_native_target().arch
    if a == 'amd64':
        from ..asm.arch.amd64 import assembler as _amd64_asm  # noqa: F401, PLC0415
        from ..asm.arch.amd64 import operands as _amd64_ops  # noqa: F401, PLC0415

        _amd64_regs()
    elif a == 'arm64':
        from ..asm.arch.arm64 import assembler as _arm64_asm  # noqa: F401, PLC0415
        from ..asm.arch.arm64 import operands as _arm64_ops  # noqa: F401, PLC0415

        _arm64_regs()


def _assemble_amd64(
        target_addr: int | None,
        *,
        cc: int,
        n_gargs: int,
        n_fargs: int,
        has_fp_ret: bool,
) -> tuple[bytes, int]:
    from ..asm.arch.amd64.assembler import Amd64Assembler  # noqa: PLC0415
    from ..asm.arch.amd64.operands import Amd64Memory  # noqa: PLC0415
    from ..asm.arch.amd64.operands import rip  # noqa: PLC0415

    check.arg(0 <= n_gargs <= 6, f'unsupported amd64 n_gargs: {n_gargs}')
    check.arg(0 <= n_fargs <= 8, f'unsupported amd64 n_fargs: {n_fargs}')
    check.arg(cc in (CC_PRESERVE_GPR, CC_PRESERVE_ALL), f'unsupported preserve cc: {cc}')

    caller_gprs, caller_xmms = _amd64_regs()
    saved_gprs = caller_gprs[n_gargs:]
    if cc == CC_PRESERVE_ALL:
        start_xmm = max(n_fargs, 1 if has_fp_ret else 0)
        saved_xmms: tuple[Amd64Register, ...] = caller_xmms[start_xmm:]
    else:
        saved_xmms = ()

    gpr_bytes = (len(saved_gprs) * 8 + 15) & ~15
    xmm_bytes = len(saved_xmms) * 16
    frame_sz = gpr_bytes + xmm_bytes

    asm = Amd64Assembler()
    pt_lbl = asm.label('pt') if target_addr is None else None
    rbp = asm.RBP
    rsp = asm.RSP
    asm.emit('endbr64')
    asm.emit('pushq', rbp)
    asm.emit('movq', rsp, rbp)
    if frame_sz:
        asm.emit('subq', frame_sz, rsp)

    for k, reg in enumerate(saved_gprs):
        asm.emit('movq', reg, Amd64Memory(rbp, None, 1, -(8 * (k + 1))))
    for k, xreg in enumerate(saved_xmms):
        asm.emit('movaps', xreg, Amd64Memory(rbp, None, 1, -(gpr_bytes + 16 * (k + 1))))

    if pt_lbl is not None:
        asm.emit('movq', rip(pt_lbl), asm.RAX)
    elif 0 <= check.not_none(target_addr) <= 0xFFFFFFFF:
        asm.emit('movl', check.not_none(target_addr), asm.EAX)
    else:
        asm.emit('movq', check.not_none(target_addr), asm.RAX)
    asm.emit('callq', asm.RAX)

    for k, xreg in enumerate(saved_xmms):
        asm.emit('movaps', Amd64Memory(rbp, None, 1, -(gpr_bytes + 16 * (k + 1))), xreg)
    for k, reg in enumerate(saved_gprs):
        asm.emit('movq', Amd64Memory(rbp, None, 1, -(8 * (k + 1))), reg)

    asm.emit('leave')
    asm.emit('ret')
    if pt_lbl is not None:
        asm.align(8)
        asm.bind(pt_lbl)
    data = bytes(asm.buffer.finish().data)
    return data, len(data)


def _assemble_arm64(
        target_addr: int | None,
        *,
        cc: int,
        n_gargs: int,
        n_fargs: int,
        has_fp_ret: bool,
) -> tuple[bytes, int]:
    from ..asm.arch.arm64.assembler import Arm64Assembler  # noqa: PLC0415
    from ..asm.arch.arm64.operands import Arm64MemOffset  # noqa: PLC0415

    check.arg(0 <= n_gargs <= 8, f'unsupported arm64 n_gargs: {n_gargs}')
    check.arg(0 <= n_fargs <= 8, f'unsupported arm64 n_fargs: {n_fargs}')
    check.arg(cc in (CC_PRESERVE_GPR, CC_PRESERVE_ALL), f'unsupported preserve cc: {cc}')

    caller_x, caller_d_low, caller_d_high = _arm64_regs()
    start_gpr = max(n_gargs, 0 if has_fp_ret else 1)
    saved_gprs = caller_x[start_gpr:]
    if cc == CC_PRESERVE_ALL:
        start_fpr = max(n_fargs, 1 if has_fp_ret else 0)
        saved_fprs: tuple[Arm64Register, ...] = (*caller_d_low[start_fpr:], *caller_d_high)
    else:
        saved_fprs = ()

    gpr_bytes = (len(saved_gprs) * 8 + 15) & ~15
    fpr_bytes = (len(saved_fprs) * 8 + 15) & ~15
    frame_sz = 16 + gpr_bytes + fpr_bytes
    check.state(frame_sz <= 504, f'arm64 wrapper frame exceeds stp/ldp range: {frame_sz}')

    asm = Arm64Assembler()
    pt_lbl = asm.label('pt') if target_addr is None else None
    x29 = asm.X29
    x30 = asm.X30
    sp = asm.SP
    asm.emit('hint', 34)  # bti c
    asm.stp(x29, x30, asm.pre(sp, -frame_sz))
    asm.mov(x29, sp)

    off = 16
    i = 0
    while i + 1 < len(saved_gprs):
        asm.stp(saved_gprs[i], saved_gprs[i + 1], Arm64MemOffset(x29, off))
        off += 16
        i += 2
    if i < len(saved_gprs):
        asm.str_(saved_gprs[i], Arm64MemOffset(x29, off))

    fp_off = 16 + gpr_bytes
    i = 0
    while i + 1 < len(saved_fprs):
        asm.stp(saved_fprs[i], saved_fprs[i + 1], Arm64MemOffset(x29, fp_off))
        fp_off += 16
        i += 2
    if i < len(saved_fprs):
        asm.str_(saved_fprs[i], Arm64MemOffset(x29, fp_off))

    if pt_lbl is not None:
        asm.ldr(asm.X16, pt_lbl)
    else:
        asm.mov_imm(asm.X16, check.not_none(target_addr))
    asm.blr(asm.X16)

    fp_off = 16 + gpr_bytes
    i = 0
    while i + 1 < len(saved_fprs):
        asm.ldp(saved_fprs[i], saved_fprs[i + 1], Arm64MemOffset(x29, fp_off))
        fp_off += 16
        i += 2
    if i < len(saved_fprs):
        asm.ldr(saved_fprs[i], Arm64MemOffset(x29, fp_off))

    off = 16
    i = 0
    while i + 1 < len(saved_gprs):
        asm.ldp(saved_gprs[i], saved_gprs[i + 1], Arm64MemOffset(x29, off))
        off += 16
        i += 2
    if i < len(saved_gprs):
        asm.ldr(saved_gprs[i], Arm64MemOffset(x29, off))

    asm.ldp(x29, x30, asm.post(sp, frame_sz))
    asm.ret()
    if pt_lbl is not None:
        asm.align(8)
        asm.bind(pt_lbl)
    data = bytes(asm.buffer.finish().data)
    return data, len(data)


def assemble_preserve_wrapper(
        target_addr: int,
        *,
        arch: str,
        cc: int,
        n_gargs: int,
        n_fargs: int = 0,
        has_fp_ret: bool = False,
) -> bytes:
    """Assemble machine code for a `CC_PRESERVE_GPR` / `CC_PRESERVE_ALL` wrapper calling `target_addr`."""

    if arch == 'amd64':
        return _assemble_amd64(target_addr, cc=cc, n_gargs=n_gargs, n_fargs=n_fargs, has_fp_ret=has_fp_ret)[0]
    if arch == 'arm64':
        return _assemble_arm64(target_addr, cc=cc, n_gargs=n_gargs, n_fargs=n_fargs, has_fp_ret=has_fp_ret)[0]
    raise ValueError(f'unsupported preserve wrapper arch: {arch!r}')


def assemble_preserve_wrapper_relocatable(
        *,
        arch: str,
        cc: int,
        n_gargs: int,
        n_fargs: int = 0,
        has_fp_ret: bool = False,
) -> tuple[bytes, int]:
    """
    Assemble a relocatable preserve wrapper reading its target pointer from an 8-byte patch table at `pt_offset`
    via PC-relative addressing (`rip` on amd64, `ldr x16, #lit` on arm64 - zero runtime relocations).
    """

    if arch == 'amd64':
        return _assemble_amd64(None, cc=cc, n_gargs=n_gargs, n_fargs=n_fargs, has_fp_ret=has_fp_ret)
    if arch == 'arm64':
        return _assemble_arm64(None, cc=cc, n_gargs=n_gargs, n_fargs=n_fargs, has_fp_ret=has_fp_ret)
    raise ValueError(f'unsupported preserve wrapper arch: {arch!r}')


##
# Process-global immortal cache (non-GC `str` -> `_rt.CodeMemory`)


_LOCK = threading.Lock()
_COMPILED_MEMS: dict[str, _rt.CodeMemory] = {}


def resolve_preserve_wrapper(
        name: str,
        syms: ta.Mapping[str, int],
        *,
        arch: str | None = None,
) -> int | None:
    """
    Lazily assemble and cache a native preserve-most wrapper stub for `name`, returning its executable address or
    `None` if `name` is not a registered preserve wrapper.
    """

    spec = PRESERVE_WRAPPERS.get(name)
    if spec is None:
        return None
    a = arch or get_native_target().arch
    key = f'{name}:{a}'
    existing = _COMPILED_MEMS.get(key)
    if existing is not None:
        return existing.addr

    # Resolve the underlying target symbol BEFORE acquiring `_LOCK` so re-entrant `llpy` stub compilation cannot
    # deadlock against this lock.
    target_addr = syms[spec.target]
    code = assemble_preserve_wrapper(
        target_addr,
        arch=a,
        cc=spec.cc,
        n_gargs=spec.n_gargs,
        n_fargs=spec.n_fargs,
        has_fp_ret=spec.has_fp_ret,
    )
    with _LOCK:
        existing = _COMPILED_MEMS.get(key)
        if existing is not None:
            return existing.addr
        mem = _rt.CodeMemory(len(code), pool='stubs')
        mem.write(0, code)
        mem.make_executable()
        _COMPILED_MEMS[key] = mem
        return mem.addr
