"""arm64 target definitions — the translation of qbe's ``arm64/targ.c``."""
import functools
import platform
import sys

from ..abi import elimsb
from ..bits import bit
from ..emit import elf_emitfin
from ..emit import macho_emitfin
from ..types import Target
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
        rsave=ARM64_RSAVE,
        nrsave=(NGPS, NFPS),
        retregs=arm64_retregs,
        argregs=arm64_argregs,
        memargs=_arm64_memargs,
        isel=arm64_isel,
        abi1=arm64_abi,
        emitfn=arm64_emitfn,
        asmemitfn=arm64_asmemitfn,
        cansel=True,
    )


def _host_arm64_lse() -> bool:
    """True when running natively on an ARM64 CPU advertising ARMv8.1 LSE (`atomics` / Apple Silicon)."""

    if platform.machine() not in ('aarch64', 'arm64'):
        return False
    if getattr(sys, 'platform') == 'darwin':
        return True
    try:
        with open('/proc/cpuinfo', encoding='ascii', errors='ignore') as f:
            for line in f:
                if line.startswith('Features'):
                    return 'atomics' in line.split()
    except OSError:
        pass
    return False


@functools.cache
def t_arm64(*, lse: bool | None = None) -> Target:
    from .abi import apple_extsb  # noqa: F401

    return Target(
        name='arm64',
        abi0=elimsb,
        emitfin=elf_emitfin,
        asloc='.L',
        lse=_host_arm64_lse() if lse is None else lse,
        **_arm64_common(),
    )


@functools.cache
def t_arm64_apple(*, lse: bool = True) -> Target:
    from .abi import apple_extsb

    return Target(
        name='arm64_apple',
        apple=True,
        abi0=apple_extsb,
        emitfin=macho_emitfin,
        asloc='L',
        assym='_',
        lse=lse,
        **_arm64_common(),
    )
