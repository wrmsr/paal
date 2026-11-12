"""Common ABI helper — the translation of qbe's ``abi.c``."""
from .cfg import iter_blks
from .ops import J
from .ops import O
from .ops import is_argbh
from .ops import is_parbh
from .ops import is_retbh
from .types import Fn
from .util import Context


##


def elimsb(ctx: Context, fn: Fn) -> None:
    """Eliminate sub-word abi op variants for targets that treat char/short/... as words with arbitrary high bits."""

    for b in iter_blks(fn):
        for i in b.ins:
            if is_argbh(i.op):
                i.op = O.arg
            if is_parbh(i.op):
                i.op = O.par
        if is_retbh(b.jmp.type):
            b.jmp.type = J.retw
