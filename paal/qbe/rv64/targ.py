"""rv64 target definitions — the translation of qbe's ``rv64/targ.c``."""
import functools

from ...utils import dataclasses as dc
from ..abi import elimsb
from ..bits import bit
from ..emit import elf_emitfin
from ..ops import ALL_OPS
from ..types import Target
from .types import A0
from .types import FA0
from .types import FP
from .types import FS0
from .types import FT0
from .types import GP
from .types import NFPR
from .types import NFPS
from .types import NGPR
from .types import NGPS
from .types import RA
from .types import S1
from .types import SP
from .types import T0
from .types import TP


##


@dc.dataclass(frozen=True, slots=True)
class Rv64Op:
    imm: int = 0


@functools.cache
def rv64_op() -> tuple[Rv64Op, ...]:
    """The per-op rv64 column of ops.h (qbe's rv64_op[])."""

    return (Rv64Op(0), *(Rv64Op(v) for _, _, _, _, v in ALL_OPS))


RV64_RSAVE = (
    *range(T0, T0 + 6),
    *range(A0, A0 + 8),
    *range(FA0, FA0 + 8),
    *range(FT0, FT0 + 11),
)
RV64_RCLOB = (
    *range(S1, S1 + 11),
    *range(FS0, FS0 + 12),
)

_RGLOB = (
    bit(FP) |
    bit(SP) |
    bit(GP) |
    bit(TP) |
    bit(RA)
)


def _rv64_memargs(op: int) -> int:
    return 0


@functools.cache
def t_rv64() -> Target:
    from .abi import rv64_abi
    from .abi import rv64_argregs
    from .abi import rv64_retregs
    from .emit import rv64_emitfn
    from .isel import rv64_isel

    return Target(
        name='rv64',
        gpr0=T0,
        ngpr=NGPR,
        fpr0=FT0,
        nfpr=NFPR,
        rglob=_RGLOB,
        nrglob=5,
        rsave=RV64_RSAVE,
        nrsave=(NGPS, NFPS),
        retregs=rv64_retregs,
        argregs=rv64_argregs,
        memargs=_rv64_memargs,
        abi0=elimsb,
        abi1=rv64_abi,
        isel=rv64_isel,
        emitfn=rv64_emitfn,
        emitfin=elf_emitfin,
        asloc='.L',
        cansel=False,
    )
