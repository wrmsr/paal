"""arm64 target definitions - the translation of qbe's ``arm64/targ.c``."""
import sys
import threading

from ....targets import CPU_CAP_ARM64_LSE
from ....targets import host_cpu_caps
from ...emit.text import elf_emitfin
from ...emit.text import macho_emitfin
from ...ir.bits import bit
from ...ir.types import Target
from ...opt.abi import elimsb
from .types import FP
from .types import IP0
from .types import IP1
from .types import LR
from .types import NFPR
from .types import NFPS
from .types import NGPR
from .types import NGPS
from .types import R0
from .types import R18
from .types import SP
from .types import V0


##


ARM64_RSAVE = (
    *range(R0, R0 + 16),
    IP0, IP1, R18, LR,
    *range(V0, V0 + 8),
    *range(V0 + 16, V0 + 31),
)
ARM64_RCLOB = (
    *range(R18 + 1, R18 + 11),  # R19..R28
    *range(V0 + 8, V0 + 16),  # V8..V15
)

_RGLOB = bit(FP) | bit(SP) | bit(IP1) | bit(R18)


def _arm64_memargs(op: int) -> int:
    return 0


def _arm64_common() -> dict:
    from .abi import arm64_abi
    from .abi import arm64_argregs
    from .abi import arm64_callclobber
    from .abi import arm64_retregs
    from .asmemit import arm64_asmemitfn
    from .emit import arm64_emitfn
    from .isel import arm64_isel

    return dict(
        gpr0=R0,
        ngpr=NGPR,
        fpr0=V0,
        nfpr=NFPR,
        rglob=_RGLOB,
        nrglob=4,
        coldcall_clobber=bit(LR),
        rsave=ARM64_RSAVE,
        nrsave=(NGPS, NFPS),
        retregs=arm64_retregs,
        argregs=arm64_argregs,
        callclobber=arm64_callclobber,
        memargs=_arm64_memargs,
        isel=arm64_isel,
        abi1=arm64_abi,
        emitfn=arm64_emitfn,
        asmemitfn=arm64_asmemitfn,
        cansel=True,
        scaled_mem_offsets=True,
        vbytes=16,
        has_vmulw=True,
    )


def _host_arm64_lse() -> bool:
    """True when running natively on an ARM64 CPU advertising ARMv8.1 LSE (`atomics` / Apple Silicon)."""

    return bool(host_cpu_caps('arm64', getattr(sys, 'platform')) & CPU_CAP_ARM64_LSE)


_T_ARM64_LOCK = threading.RLock()
_T_ARM64: dict[bool, Target] = {}
_T_ARM64_APPLE: dict[bool, Target] = {}


def t_arm64(*, lse: bool | None = None) -> Target:
    use_lse = _host_arm64_lse() if lse is None else bool(lse)
    cached = _T_ARM64.get(use_lse)
    if cached is not None:
        return cached
    with _T_ARM64_LOCK:
        cached = _T_ARM64.get(use_lse)
        if cached is not None:
            return cached

        t = Target(
            name='arm64',
            abi0=elimsb,
            emitfin=elf_emitfin,
            asloc='.L',
            lse=use_lse,
            **_arm64_common(),
        )
        _T_ARM64[use_lse] = t
        return t


def t_arm64_apple(*, lse: bool = True) -> Target:
    use_lse = bool(lse)
    cached = _T_ARM64_APPLE.get(use_lse)
    if cached is not None:
        return cached
    with _T_ARM64_LOCK:
        cached = _T_ARM64_APPLE.get(use_lse)
        if cached is not None:
            return cached
        from .abi import apple_extsb

        t = Target(
            name='arm64_apple',
            apple=True,
            abi0=apple_extsb,
            emitfin=macho_emitfin,
            asloc='L',
            assym='_',
            lse=use_lse,
            **_arm64_common(),
        )
        _T_ARM64_APPLE[use_lse] = t
        return t
