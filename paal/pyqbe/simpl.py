"""
Late simplifications — the translation of qbe's ``simpl.c``: lower blits into load/store runs and turn unsigned
division/remainder by powers of two into shifts/masks.
"""
import typing as ta

from . import util
from .bits import ispow2
from .bits import ulog2
from .cfg import iter_blks
from .check import check
from .ops import O
from .types import CBITS
from .types import KL
from .types import KW
from .types import NINS
from .types import RCON
from .types import Blk
from .types import Fn
from .types import R
from .types import Ref
from .types import kbase
from .types import rsval
from .types import rtype
from .util import emit
from .util import emiti
from .util import get_con
from .util import idup
from .util import new_tmp


##


_BLIT_TBL: ta.Sequence[tuple[int, int, int, int]] = (
    # (store op, load op, cls, size)
    (O.storel, O.load, KL, 8),
    (O.storew, O.load, KW, 4),
    (O.storeh, O.loaduh, KW, 2),
    (O.storeb, O.loadub, KW, 1),
)


def _blit(sd: list[Ref], sz: int, fn: Fn) -> None:
    fwd = sz >= 0
    sz = abs(sz)
    off = sz if fwd else 0
    for st, ld, cls, size in _BLIT_TBL:
        while sz >= size:
            sz -= size
            if fwd:
                off -= size
            r = new_tmp('blt', KL, fn)
            r1 = new_tmp('blt', KL, fn)
            ro = get_con(off, fn)
            emit(st, 0, R, r, r1)
            emit(O.add, KL, r1, sd[1], ro)
            r1 = new_tmp('blt', KL, fn)
            emit(ld, cls, r, r1, R)
            emit(O.add, KL, r1, sd[0], ro)
            if not fwd:
                off += size


def _ins(idx: int, new: bool, b: Blk, fn: Fn) -> tuple[int, bool]:
    i = b.ins[idx]
    # simplify more instructions here; copy 0 into xor, bit rotations, etc.
    if i.op == O.blit1:
        check(idx > 0)
        check(b.ins[idx - 1].op == O.blit0)
        if not new:
            util.curi = NINS
            ni = b.nins - (idx + 1)
            util.curi -= ni
            for k in range(ni):
                util.insb[util.curi + k] = b.ins[idx + 1 + k].copy()
            new = True
        _blit(b.ins[idx - 1].arg, rsval(i.arg[0]), fn)
        return idx - 1, new
    if i.op in (O.udiv, O.urem):
        r = i.arg[1]
        if kbase(i.cls) == 0 and rtype(r) == RCON:
            c = fn.con[r.val]
            if c.type == CBITS and ispow2(c.bits):
                n = ulog2(c.bits)
                if i.op == O.urem:
                    i.op = O.and_
                    i.arg[1] = get_con((1 << n) - 1, fn)
                else:
                    i.op = O.shr
                    i.arg[1] = get_con(n, fn)
    if new:
        emiti(i)
    return idx, new


def simpl(fn: Fn) -> None:
    for b in iter_blks(fn):
        new = False
        idx = b.nins
        while idx != 0:
            idx -= 1
            idx, new = _ins(idx, new, b, fn)
        if new:
            idup(b, util.insb[util.curi:NINS])
