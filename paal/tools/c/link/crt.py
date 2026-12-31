"""Minimal pure-Python `_start` CRT assembly stubs emitted via `paal.asm` assemblers."""
from ....asm.arch.amd64.assembler import Amd64Assembler
from ....asm.arch.amd64.operands import RIP
from ....asm.arch.amd64.operands import Amd64Memory
from ....asm.arch.arm64.assembler import Arm64Assembler
from ....asm.arch.arm64.operands import Arm64MemOffset
from ....asm.arches import Arch
from ....asm.modules import Module
from ....asm.relocations import SymbolRef
from ....asm.relocations import SymbolRefModifier
from ....asm.sections import SectionKind
from ....asm.symbols import SymbolBinding
from ....asm.symbols import SymbolKind
from ..configs import CrtMode
from ..errors import LinkError
from ..targets import TargetOs
from ..targets import TargetSpec


##


def build_crt_module(
        target: TargetSpec,
        *,
        crt_mode: CrtMode,
        entry_symbol: str = '_start',
        main_symbol: str = 'main',
) -> Module | None:
    """Synthesize a minimal `_start` Module in pure Python for Linux amd64/arm64."""

    if crt_mode in (CrtMode.NONE, CrtMode.OBJECTS):
        return None
    if target.os is not TargetOs.LINUX:
        raise LinkError(f'built-in CRT stubs are currently implemented for Linux only (got {target.name})')

    if target.arch is Arch.AMD64:
        return _build_amd64_linux_crt(crt_mode, entry_symbol=entry_symbol, main_symbol=main_symbol)
    if target.arch is Arch.ARM64:
        return _build_arm64_linux_crt(crt_mode, entry_symbol=entry_symbol, main_symbol=main_symbol)
    raise LinkError(f'unsupported architecture for CRT stub: {target.arch}')


def _build_amd64_linux_crt(crt_mode: CrtMode, *, entry_symbol: str, main_symbol: str) -> Module:
    asm = Amd64Assembler()
    if crt_mode is CrtMode.BUILTIN_LIBC:
        # SysV x86-64 `_start`:
        #   %rdx on entry = rtld_fini (_dl_fini from ld.so) -> 6th arg %r9
        #   %rsi = argc = (%rsp)
        #   %rdx = argv = 8(%rsp)
        #   %rax = original %rsp (stack_end, 7th arg passed on stack)
        #   align %rsp to 16B, subtract 8, push %rax -> %rsp is 16B aligned before `callq`
        #   %rdi = &main, %rcx = 0, %r8 = 0, %r9 = rtld_fini
        #   call __libc_start_main@PLT
        asm.emit('xorl', asm.EBP, asm.EBP)
        asm.emit('movq', asm.RDX, asm.R9)
        asm.emit('movq', Amd64Memory(asm.RSP, None, 1, 0), asm.RSI)
        asm.emit('leaq', Amd64Memory(asm.RSP, None, 1, 8), asm.RDX)
        asm.emit('movq', asm.RSP, asm.RAX)
        asm.emit('andq', -16, asm.RSP)
        asm.emit('subq', 8, asm.RSP)
        asm.emit('pushq', asm.RAX)
        asm.emit('leaq', Amd64Memory(RIP, None, 1, SymbolRef(main_symbol)), asm.RDI)
        asm.emit('xorl', asm.ECX, asm.ECX)
        asm.emit('xorl', asm.R8D, asm.R8D)
        asm.emit('callq', SymbolRef('__libc_start_main', 0, SymbolRefModifier.PLT))
        asm.emit('ud2')
    elif crt_mode is CrtMode.BUILTIN_SYSCALL:
        # Freestanding Linux x86-64 `_start`: calls main(argc, argv), then exit_group(ret) via syscall 231.
        asm.emit('xorl', asm.EBP, asm.EBP)
        asm.emit('movq', Amd64Memory(asm.RSP, None, 1, 0), asm.RDI)
        asm.emit('leaq', Amd64Memory(asm.RSP, None, 1, 8), asm.RSI)
        asm.emit('andq', -16, asm.RSP)
        asm.emit('callq', SymbolRef(main_symbol, 0, SymbolRefModifier.PLT))
        asm.emit('movl', asm.EAX, asm.EDI)
        asm.emit('movl', 231, asm.EAX)  # SYS_exit_group
        asm.put_bytes(b'\x0f\x05')  # syscall
        asm.emit('ud2')
    else:
        raise LinkError(f'unsupported CRT mode: {crt_mode}')

    mod = Module()
    mod.place_fragment(
        entry_symbol,
        asm.finish(),
        section=SectionKind.TEXT,
        binding=SymbolBinding.GLOBAL,
        kind=SymbolKind.FUNCTION,
    )
    return mod


def _build_arm64_linux_crt(crt_mode: CrtMode, *, entry_symbol: str, main_symbol: str) -> Module:
    asm = Arm64Assembler()
    if crt_mode is CrtMode.BUILTIN_LIBC:
        asm.emit('mov', asm.X29, 0)
        asm.emit('mov', asm.X30, 0)
        asm.emit('mov', asm.X5, asm.X0)  # rtld_fini from ld.so
        asm.emit('ldr', asm.X1, Arm64MemOffset(asm.SP, 0))
        asm.emit('add', asm.X2, asm.SP, 8)
        asm.emit('mov', asm.X6, asm.SP)
        asm.emit('adrp', asm.X0, SymbolRef(main_symbol, 0, SymbolRefModifier.PAGE))
        asm.emit('add', asm.X0, asm.X0, SymbolRef(main_symbol, 0, SymbolRefModifier.PAGEOFF))
        asm.emit('mov', asm.X3, 0)
        asm.emit('mov', asm.X4, 0)
        asm.emit('bl', SymbolRef('__libc_start_main'))
        asm.emit('brk', 1)
    elif crt_mode is CrtMode.BUILTIN_SYSCALL:
        asm.emit('mov', asm.X29, 0)
        asm.emit('mov', asm.X30, 0)
        asm.emit('ldr', asm.X0, Arm64MemOffset(asm.SP, 0))
        asm.emit('add', asm.X1, asm.SP, 8)
        asm.emit('bl', SymbolRef(main_symbol))
        asm.emit('mov', asm.X8, 94)  # SYS_exit_group on aarch64
        asm.put_bytes((0xD4000001).to_bytes(4, 'little'))  # svc #0
        asm.emit('brk', 1)
    else:
        raise LinkError(f'unsupported CRT mode: {crt_mode}')

    mod = Module()
    mod.place_fragment(
        entry_symbol,
        asm.finish(),
        section=SectionKind.TEXT,
        binding=SymbolBinding.GLOBAL,
        kind=SymbolKind.FUNCTION,
    )
    return mod
