"""
Constructor-injected calling-convention adapter wrappers (`CC_PRESERVE_GPR` / `CC_PRESERVE_ALL`) for
`x.llpy2.backends.mir`.

Builds tiny (~60-300 B) frame-pointer-preserving native stubs directly via `paal.asm` (both `amd64` and `arm64`,
absolute and PC-relative `$__pt`-relocatable variants) with zero process-global mutable state and zero dependency on
`paal.llpy` or `paal.cpy`.
"""
import threading
import typing as ta

from paal.mir.nodes import CC_PRESERVE_ALL
from paal.mir.nodes import CC_PRESERVE_GPR
from paal.targets import get_native_target
from paal.utils import check
from paal.utils import dataclasses as dc


##


CodeAllocFn: ta.TypeAlias = ta.Callable[[bytes], tuple[int, ta.Any]]


@dc.dataclass(frozen=True, slots=True)
class PreserveSpec:
    """Contract for one named preserve-most wrapper stub."""

    target: str
    cc: int
    n_gargs: int
    n_fargs: int = 0
    has_fp_ret: bool = False


def _default_code_alloc(code: bytes) -> tuple[int, ta.Any]:
    from paal import _rt  # noqa: PLC0415

    mem = _rt.CodeMemory(len(code), pool='stubs')
    mem.write(0, code)
    mem.make_executable()
    return mem.addr, mem


def _assemble_amd64(
        target_addr: int | None,
        *,
        cc: int,
        n_gargs: int,
        n_fargs: int,
        has_fp_ret: bool,
) -> tuple[bytes, int]:
    from paal.asm.arch.amd64.assembler import Amd64Assembler  # noqa: PLC0415
    from paal.asm.arch.amd64.operands import Amd64Memory  # noqa: PLC0415
    from paal.asm.arch.amd64.operands import rip  # noqa: PLC0415
    from paal.asm.arch.amd64.registers import Amd64Registers  # noqa: PLC0415

    check.arg(0 <= n_gargs <= 6, f'unsupported amd64 n_gargs: {n_gargs}')
    check.arg(0 <= n_fargs <= 8, f'unsupported amd64 n_fargs: {n_fargs}')
    check.arg(cc in (CC_PRESERVE_GPR, CC_PRESERVE_ALL), f'unsupported preserve cc: {cc}')

    caller_gprs = (
        Amd64Registers.RDI,
        Amd64Registers.RSI,
        Amd64Registers.RDX,
        Amd64Registers.RCX,
        Amd64Registers.R8,
        Amd64Registers.R9,
        Amd64Registers.R10,
        Amd64Registers.R11,
    )
    caller_xmms = (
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

    saved_gprs = caller_gprs[n_gargs:]
    if cc == CC_PRESERVE_ALL:
        start_xmm = max(n_fargs, 1 if has_fp_ret else 0)
        saved_xmms = caller_xmms[start_xmm:]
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
    from paal.asm.arch.arm64.assembler import Arm64Assembler  # noqa: PLC0415
    from paal.asm.arch.arm64.operands import Arm64MemOffset  # noqa: PLC0415
    from paal.asm.arch.arm64.registers import Arm64Registers  # noqa: PLC0415

    check.arg(0 <= n_gargs <= 8, f'unsupported arm64 n_gargs: {n_gargs}')
    check.arg(0 <= n_fargs <= 8, f'unsupported arm64 n_fargs: {n_fargs}')
    check.arg(cc in (CC_PRESERVE_GPR, CC_PRESERVE_ALL), f'unsupported preserve cc: {cc}')

    caller_x = (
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
    caller_d_low = (
        Arm64Registers.D0,
        Arm64Registers.D1,
        Arm64Registers.D2,
        Arm64Registers.D3,
        Arm64Registers.D4,
        Arm64Registers.D5,
        Arm64Registers.D6,
        Arm64Registers.D7,
    )
    caller_d_high = (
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

    start_gpr = max(n_gargs, 0 if has_fp_ret else 1)
    saved_gprs = caller_x[start_gpr:]
    if cc == CC_PRESERVE_ALL:
        start_fpr = max(n_fargs, 1 if has_fp_ret else 0)
        saved_fprs = (*caller_d_low[start_fpr:], *caller_d_high)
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
    """Assemble a PC-relative relocatable preserve wrapper with an 8-byte patch slot at `pt_offset`."""

    if arch == 'amd64':
        return _assemble_amd64(None, cc=cc, n_gargs=n_gargs, n_fargs=n_fargs, has_fp_ret=has_fp_ret)

    if arch == 'arm64':
        return _assemble_arm64(None, cc=cc, n_gargs=n_gargs, n_fargs=n_fargs, has_fp_ret=has_fp_ret)

    raise ValueError(f'unsupported preserve wrapper arch: {arch!r}')


class PreserveWrapperCache:
    """Thread-safe, constructor-injected cache of compiled preserve-CC native wrapper stubs."""

    def __init__(
            self,
            *,
            specs: ta.Mapping[str, PreserveSpec] | None = None,
            code_alloc: CodeAllocFn | None = None,
    ) -> None:
        super().__init__()

        self._lock = threading.Lock()
        self._specs: dict[str, PreserveSpec] = dict(specs) if specs else {}
        self._code_alloc = code_alloc if code_alloc is not None else _default_code_alloc
        self._compiled: dict[str, tuple[int, ta.Any]] = {}

    def register(self, name: str, spec: PreserveSpec) -> None:
        with self._lock:
            self._specs[name] = spec

    def spec_of(self, name: str) -> PreserveSpec | None:
        return self._specs.get(name)

    def resolve(
            self,
            name: str,
            syms: ta.Mapping[str, int],
            *,
            arch: str | None = None,
    ) -> int | None:
        spec = self._specs.get(name)
        if spec is None:
            return None

        eff_arch = arch or get_native_target().arch
        key = f'{name}:{eff_arch}'
        existing = self._compiled.get(key)
        if existing is not None:
            return existing[0]

        target_addr = syms[spec.target]
        code = assemble_preserve_wrapper(
            target_addr,
            arch=eff_arch,
            cc=spec.cc,
            n_gargs=spec.n_gargs,
            n_fargs=spec.n_fargs,
            has_fp_ret=spec.has_fp_ret,
        )

        with self._lock:
            existing = self._compiled.get(key)
            if existing is not None:
                return existing[0]

            addr, owner = self._code_alloc(code)
            self._compiled[key] = (addr, owner)
            return addr

    def as_sym_resolver(
            self,
            syms: ta.Mapping[str, int],
            *,
            arch: str | None = None,
    ) -> ta.Callable[[str], int | None]:
        """Return a `sym_resolver` callback usable directly with `MirEmitter` / `Llpy2Compiler`."""

        def _resolve(name: str) -> int | None:
            hit = syms.get(name)
            if hit is not None:
                return hit
            return self.resolve(name, syms, arch=arch)

        return _resolve

    def clear(self) -> None:
        with self._lock:
            self._compiled.clear()

    def __len__(self) -> int:
        return len(self._compiled)
