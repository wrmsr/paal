"""rv64 target definitions - the translation of qbe's ``rv64/targ.c``."""
import threading

from ....utils import dataclasses as dc
from ...emit.text import elf_emitfin
from ...ir.bits import bit
from ...ir.ops import ALL_OPS
from ...ir.types import Target
from ...opt.abi import elimsb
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


_RV64_LOCK = threading.RLock()
_RV64_OP: tuple[Rv64Op, ...] | None = None
_T_RV64: Target | None = None


def rv64_op() -> tuple[Rv64Op, ...]:
    """The per-op rv64 column of ops.h (qbe's rv64_op[])."""

    global _RV64_OP  # noqa: PLW0603
    cached = _RV64_OP
    if cached is not None:
        return cached
    with _RV64_LOCK:
        cached = _RV64_OP
        if cached is not None:
            return cached
        res = (Rv64Op(0), *(Rv64Op(v) for _, _, _, _, v in ALL_OPS))
        _RV64_OP = res
        return res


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


def t_rv64() -> Target:
    global _T_RV64  # noqa: PLW0603
    cached = _T_RV64
    if cached is not None:
        return cached
    with _RV64_LOCK:
        cached = _T_RV64
        if cached is not None:
            return cached
        from .abi import rv64_abi
        from .abi import rv64_argregs
        from .abi import rv64_retregs
        from .emit import rv64_emitfn
        from .isel import rv64_isel

        t = Target(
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
            has_rotate=False,
        )
        _T_RV64 = t
        return t
