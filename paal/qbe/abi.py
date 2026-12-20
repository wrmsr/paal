"""Common ABI helper — the translation of qbe's ``abi.c``."""
import typing as ta

from .check import check
from .ops import NOP
from .ops import J
from .ops import O
from .ops import is_arg
from .ops import is_argbh
from .ops import is_parbh
from .ops import is_retbh
from .types import KD
from .types import KL
from .types import KS
from .types import Fn
from .types import R
from .types import Ref
from .types import kwide
from .util import Context
from .util import emit
from .util import get_con
from .util import new_tmp


##


# What a target's lowering of a block's calls, returns and varargs does with an instruction, per op.
AXXX = 0  # nothing: the instruction stays as it is
ACALL = 1
AVASTART = 2
AVAARG = 3
AARG = 4  # an argument: lowered with the call it belongs to
ACOLDMAP = 5  # generic cold stackmap exit / call
ABI_KIND: ta.Sequence[int] = tuple(
    ACALL if op == O.call else
    ACOLDMAP if op == O.coldmap else
    AVASTART if op == O.vastart else
    AVAARG if op == O.vaarg else
    AARG if is_arg(op) else
    AXXX
    for op in range(NOP)
)

# the op elimsb makes of a sub-word argument or parameter op (None: the op stays)
_ELIMSB: ta.Sequence[int | None] = tuple(
    O.arg if is_argbh(op) else O.par if is_parbh(op) else None
    for op in range(NOP)
)


def elimsb(ctx: Context, fn: Fn) -> None:
    """Eliminate sub-word abi op variants for targets that treat char/short/... as words with arbitrary high bits."""

    b = fn.start
    while b is not None:
        for i in b.ins:
            if (op := _ELIMSB[i.op]) is not None:
                i.op = op

        if is_retbh(b.jmp.type):
            b.jmp.type = J.retw
        b = b.link


def load_aggregate(ctx: Context, k: int, to: Ref, addr: Ref, size: int, fn: Fn) -> None:
    """Load one register of an aggregate when only size bytes remain at addr."""

    if size >= (8 if kwide(k) else 4):
        emit(ctx, O.load, k, to, addr, R)
    elif k == KD:
        check(size == 4)
        emit(ctx, O.load, KS, to, addr, R)
    elif size in (1, 2, 4):
        op = O.loadub if size == 1 else O.loaduh if size == 2 else O.loaduw
        emit(ctx, op, k, to, addr, R)
    else:
        # On little-endian targets, assemble an odd-sized tail from decreasing
        # power-of-two loads. Emit backwards, as in ABI lowering.
        check(k == KL and size in (3, 5, 6, 7))
        n = 2 if size == 3 else 4
        lo = new_tmp(ctx, 'abi', KL, fn)
        hi = new_tmp(ctx, 'abi', KL, fn)
        shifted = new_tmp(ctx, 'abi', KL, fn)
        tail = new_tmp(ctx, 'abi', KL, fn)
        emit(ctx, O.or_, KL, to, lo, shifted)
        emit(ctx, O.shl, KL, shifted, hi, get_con(n * 8, fn))
        load_aggregate(ctx, KL, hi, tail, size - n, fn)
        emit(ctx, O.add, KL, tail, addr, get_con(n, fn))
        emit(ctx, O.loaduh if n == 2 else O.loaduw, KL, lo, addr, R)
