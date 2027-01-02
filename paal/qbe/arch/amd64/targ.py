"""
amd64 target definitions - the translation of qbe's ``amd64/targ.c``.

The isel/emitfn callbacks are filled in by the isel/emit modules as they land; the Target instances are constructed
lazily so this module stays import-light.
"""
import threading

from ...emit.text import elf_emitfin
from ...emit.text import macho_emitfin
from ...emit.text import pe_emitfin
from ...ir.bits import bit
from ...ir.ops import ALL_OPS
from ...ir.types import Target
from ...opt.abi import elimsb
from .asmemit import amd64_sysv_asmemitfn
from .emit import amd64_sysv_emitfn
from .emit import amd64_winabi_emitfn
from .sysv import AMD64_SYSV_RSAVE
from .sysv import amd64_sysv_abi
from .sysv import amd64_sysv_argregs
from .sysv import amd64_sysv_callclobber
from .sysv import amd64_sysv_retregs
from .types import NFPR
from .types import NFPS
from .types import NFPS_WIN
from .types import NGPR
from .types import NGPS_SYSV
from .types import NGPS_WIN
from .types import RAX
from .types import RBP
from .types import RSP
from .types import XMM0
from .types import Amd64Op


##


_AMD64_LOCK = threading.RLock()
_AMD64_OP: tuple[Amd64Op, ...] | None = None
_T_AMD64_SYSV: dict[tuple[bool, bool], Target] = {}
_T_AMD64_APPLE: dict[tuple[bool, bool], Target] = {}
_T_AMD64_WIN: dict[tuple[bool, bool], Target] = {}


# Upstream QBE's `ops.h` sets `lflag=1` on `ultof`/`stoui`/`dtoui`, but amd64 instruction selection lowers them into
# multi-instruction integer ALU sequences (`and`/`shr`/`or`/`shl`/`add`/`sar`) that clobber EFLAGS.
_AMD64_CLOBBERS_FLAGS: frozenset[str] = frozenset(('stoui', 'dtoui', 'ultof'))


def amd64_op() -> tuple[Amd64Op, ...]:
    """The per-op amd64 columns of ops.h (qbe's amd64_op[])."""

    global _AMD64_OP  # noqa: PLW0603
    cached = _AMD64_OP
    if cached is not None:
        return cached
    with _AMD64_LOCK:
        cached = _AMD64_OP
        if cached is not None:
            return cached
        res = (
            Amd64Op(0, 0, 0),
            *(Amd64Op(x[0], x[1], 0 if name in _AMD64_CLOBBERS_FLAGS else x[2]) for name, _, _, x, _ in ALL_OPS),
        )
        _AMD64_OP = res
        return res


_AMD64_NMEM: tuple[int, ...] = (0, *(x[0] for _, _, _, x, _ in ALL_OPS))


def _amd64_memargs(op: int) -> int:
    return _AMD64_NMEM[op]


def _amd64_common(*, avx2: bool = False) -> dict:
    from .isel import amd64_isel  # deferred: isel uses this module's amd64_op()

    return dict(
        gpr0=RAX,
        ngpr=NGPR,
        fpr0=XMM0,
        nfpr=NFPR,
        rglob=bit(RBP) | bit(RSP),
        nrglob=2,
        memargs=_amd64_memargs,
        abi0=elimsb,
        isel=amd64_isel,
        cansel=True,
        two_addr=True,
        has_scaled_lea=True,
        isel_needs_use_lists=False,
        prefer_high_slots=True,
        avx2=avx2,
        vbytes=32 if avx2 else 16,
        has_vmulw=avx2,
    )


def t_amd64_sysv(*, popcnt: bool = False, avx2: bool = False) -> Target:
    use_popcnt = bool(popcnt)
    use_avx2 = bool(avx2)
    key = (use_popcnt, use_avx2)
    cached = _T_AMD64_SYSV.get(key)
    if cached is not None:
        return cached
    with _AMD64_LOCK:
        cached = _T_AMD64_SYSV.get(key)
        if cached is not None:
            return cached
        t = Target(
            name='amd64_sysv',
            emitfin=elf_emitfin,
            asloc='.L',
            abi1=amd64_sysv_abi,
            rsave=AMD64_SYSV_RSAVE,
            nrsave=(NGPS_SYSV, NFPS),
            retregs=amd64_sysv_retregs,
            argregs=amd64_sysv_argregs,
            callclobber=amd64_sysv_callclobber,
            emitfn=amd64_sysv_emitfn,
            asmemitfn=amd64_sysv_asmemitfn,
            popcnt=use_popcnt,
            **_amd64_common(avx2=use_avx2),
        )
        _T_AMD64_SYSV[key] = t
        return t


def t_amd64_apple(*, popcnt: bool = False, avx2: bool = False) -> Target:
    use_popcnt = bool(popcnt)
    use_avx2 = bool(avx2)
    key = (use_popcnt, use_avx2)
    cached = _T_AMD64_APPLE.get(key)
    if cached is not None:
        return cached
    with _AMD64_LOCK:
        cached = _T_AMD64_APPLE.get(key)
        if cached is not None:
            return cached
        t = Target(
            name='amd64_apple',
            apple=True,
            emitfin=macho_emitfin,
            asloc='L',
            assym='_',
            abi1=amd64_sysv_abi,
            rsave=AMD64_SYSV_RSAVE,
            nrsave=(NGPS_SYSV, NFPS),
            retregs=amd64_sysv_retregs,
            argregs=amd64_sysv_argregs,
            callclobber=amd64_sysv_callclobber,
            emitfn=amd64_sysv_emitfn,
            asmemitfn=amd64_sysv_asmemitfn,
            popcnt=use_popcnt,
            **_amd64_common(avx2=use_avx2),
        )
        _T_AMD64_APPLE[key] = t
        return t


def t_amd64_win(*, popcnt: bool = False, avx2: bool = False) -> Target:
    use_popcnt = bool(popcnt)
    use_avx2 = bool(avx2)
    key = (use_popcnt, use_avx2)
    cached = _T_AMD64_WIN.get(key)
    if cached is not None:
        return cached
    with _AMD64_LOCK:
        cached = _T_AMD64_WIN.get(key)
        if cached is not None:
            return cached
        from .winabi import AMD64_WINABI_RSAVE
        from .winabi import amd64_winabi_abi
        from .winabi import amd64_winabi_argregs
        from .winabi import amd64_winabi_retregs

        t = Target(
            name='amd64_win',
            windows=True,
            # Win64 saves xmm6..xmm15 (128-bit), NOT upper 128 bits of ymm6..ymm15.
            vsave_full=not use_avx2,
            emitfin=pe_emitfin,
            asloc='L',
            abi1=amd64_winabi_abi,
            rsave=AMD64_WINABI_RSAVE,
            nrsave=(NGPS_WIN, NFPS_WIN),
            retregs=amd64_winabi_retregs,
            argregs=amd64_winabi_argregs,
            emitfn=amd64_winabi_emitfn,
            popcnt=use_popcnt,
            **_amd64_common(avx2=use_avx2),
        )
        _T_AMD64_WIN[key] = t
        return t
