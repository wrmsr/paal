"""
amd64 target definitions — the translation of qbe's ``amd64/targ.c``.

The isel/emitfn callbacks are filled in by the isel/emit modules as they land; the Target instances are constructed
lazily so this module stays import-light.
"""
import functools

from ..abi import elimsb
from ..bits import bit
from ..emit import elf_emitfin
from ..emit import macho_emitfin
from ..emit import pe_emitfin
from ..ops import ALL_OPS
from ..types import Target
from .asmemit import amd64_sysv_asmemitfn
from .emit import amd64_sysv_emitfn
from .emit import amd64_winabi_emitfn
from .sysv import AMD64_SYSV_RSAVE
from .sysv import amd64_sysv_abi
from .sysv import amd64_sysv_argregs
from .sysv import amd64_sysv_retregs
from .types import NFPR
from .types import NFPS
from .types import NGPR
from .types import NGPS_SYSV
from .types import NGPS_WIN
from .types import RAX
from .types import RBP
from .types import RSP
from .types import XMM0
from .types import Amd64Op


##


@functools.cache
def amd64_op() -> tuple[Amd64Op, ...]:
    """The per-op amd64 columns of ops.h (qbe's amd64_op[])."""

    return (Amd64Op(0, 0, 0), *(Amd64Op(x[0], x[1], x[2]) for _, _, _, x, _ in ALL_OPS))


_AMD64_NMEM: tuple[int, ...] = (0, *(x[0] for _, _, _, x, _ in ALL_OPS))


def _amd64_memargs(op: int) -> int:
    return _AMD64_NMEM[op]


def _amd64_common() -> dict:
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
    )


@functools.cache
def t_amd64_sysv() -> Target:
    return Target(
        name='amd64_sysv',
        emitfin=elf_emitfin,
        asloc='.L',
        abi1=amd64_sysv_abi,
        rsave=AMD64_SYSV_RSAVE,
        nrsave=(NGPS_SYSV, NFPS),
        retregs=amd64_sysv_retregs,
        argregs=amd64_sysv_argregs,
        emitfn=amd64_sysv_emitfn,
        asmemitfn=amd64_sysv_asmemitfn,
        **_amd64_common(),
    )


@functools.cache
def t_amd64_apple() -> Target:
    return Target(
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
        emitfn=amd64_sysv_emitfn,
        asmemitfn=amd64_sysv_asmemitfn,
        **_amd64_common(),
    )


@functools.cache
def t_amd64_win() -> Target:
    from .winabi import AMD64_WINABI_RSAVE
    from .winabi import amd64_winabi_abi
    from .winabi import amd64_winabi_argregs
    from .winabi import amd64_winabi_retregs

    return Target(
        name='amd64_win',
        windows=True,
        emitfin=pe_emitfin,
        asloc='L',
        abi1=amd64_winabi_abi,
        rsave=AMD64_WINABI_RSAVE,
        nrsave=(NGPS_WIN, NFPS),
        retregs=amd64_winabi_retregs,
        argregs=amd64_winabi_argregs,
        emitfn=amd64_winabi_emitfn,
        **_amd64_common(),
    )
