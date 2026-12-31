"""Common ABI helper - the translation of qbe's ``abi.c``."""
import typing as ta

from ..ir.check import check
from ..ir.dump import IrDumper
from ..ir.insbuf import InsBuf
from ..ir.insbuf import emit
from ..ir.ops import NOP
from ..ir.ops import J
from ..ir.ops import O
from ..ir.ops import is_arg
from ..ir.ops import is_argbh
from ..ir.ops import is_parbh
from ..ir.ops import is_retbh
from ..ir.types import KD
from ..ir.types import KL
from ..ir.types import KS
from ..ir.types import Fn
from ..ir.types import R
from ..ir.types import Ref
from ..ir.types import kwide
from ..ir.util import get_con
from ..ir.util import new_tmp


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


def elimsb(
        fn: Fn,
        buf: InsBuf | None = None,
        dumper: IrDumper | None = None,
) -> None:
    """Eliminate sub-word abi op variants for targets that treat char/short/... as words with arbitrary high bits."""

    del buf, dumper

    b = fn.start
    while b is not None:
        for i in b.ins:
            if (op := _ELIMSB[i.op]) is not None:
                i.op = op

        if is_retbh(b.jmp.type):
            b.jmp.type = J.retw
        b = b.link


def load_aggregate(buf: InsBuf, k: int, to: Ref, addr: Ref, size: int, fn: Fn) -> None:
    """Load one register of an aggregate when only size bytes remain at addr."""

    if size >= (8 if kwide(k) else 4):
        emit(buf, O.load, k, to, addr, R)
    elif k == KD:
        check(size == 4)
        emit(buf, O.load, KS, to, addr, R)
    elif size in (1, 2, 4):
        op = O.loadub if size == 1 else O.loaduh if size == 2 else O.loaduw
        emit(buf, op, k, to, addr, R)
    else:
        # On little-endian targets, assemble an odd-sized tail from decreasing
        # power-of-two loads. Emit backwards, as in ABI lowering.
        check(k == KL and size in (3, 5, 6, 7))
        n = 2 if size == 3 else 4
        lo = new_tmp('abi', KL, fn)
        hi = new_tmp('abi', KL, fn)
        shifted = new_tmp('abi', KL, fn)
        tail = new_tmp('abi', KL, fn)
        emit(buf, O.or_, KL, to, lo, shifted)
        emit(buf, O.shl, KL, shifted, hi, get_con(n * 8, fn))
        load_aggregate(buf, KL, hi, tail, size - n, fn)
        emit(buf, O.add, KL, tail, addr, get_con(n, fn))
        emit(buf, O.loaduh if n == 2 else O.loaduw, KL, lo, addr, R)
