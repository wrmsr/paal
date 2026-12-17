"""Common ABI helper — the translation of qbe's ``abi.c``."""
import typing as ta

from .ops import NOP
from .ops import J
from .ops import O
from .ops import is_arg
from .ops import is_argbh
from .ops import is_parbh
from .ops import is_retbh
from .types import Fn
from .util import Context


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
