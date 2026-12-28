"""
Late simplifications — the translation of qbe's ``simpl.c``: lower blits into load/store runs and turn unsigned
division/remainder by powers of two into shifts/masks.
"""
import typing as ta

from .bits import ispow2
from .bits import ulog2
from .check import check
from .ops import NOP
from .ops import O
from .types import CBITS
from .types import CON_Z
from .types import KL
from .types import KW
from .types import RCON
from .types import Blk
from .types import Fn
from .types import R
from .types import Ref
from .types import kbase
from .types import ref_val
from .types import rsval
from .types import rtype
from .util import Context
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


# the ops _ins does something with (any op, once it has started a block anew: it emits the rest of it)
_SIMPL: ta.Sequence[bool] = tuple(op in (
    O.blit1,
    O.udiv,
    O.urem,
    O.mul,
) for op in range(NOP))


class _Simpl:
    def __init__(self, ctx: Context) -> None:
        super().__init__()

        self._ctx = ctx

    def _blit(self, s0: Ref, s1: Ref, sz: int, fn: Fn) -> None:
        fwd = sz >= 0
        sz = abs(sz)
        off = sz if fwd else 0
        for st, ld, cls, size in _BLIT_TBL:
            while sz >= size:
                sz -= size
                if fwd:
                    off -= size
                r = new_tmp(self._ctx, 'blt', KL, fn)
                if off == 0:
                    emit(self._ctx, st, 0, R, r, s1)
                    emit(self._ctx, ld, cls, r, s0, R)
                else:
                    ro = get_con(off, fn)
                    r1 = new_tmp(self._ctx, 'blt', KL, fn)
                    emit(self._ctx, st, 0, R, r, r1)
                    emit(self._ctx, O.add, KL, r1, s1, ro)
                    r1 = new_tmp(self._ctx, 'blt', KL, fn)
                    emit(self._ctx, ld, cls, r, r1, R)
                    emit(self._ctx, O.add, KL, r1, s0, ro)

                if not fwd:
                    off += size

    def _ins(self, idx: int, new: bool, b: Blk, fn: Fn) -> tuple[int, bool]:
        i = b.ins[idx]

        # simplify more instructions here; copy 0 into xor, bit rotations, etc.
        if i.op == O.blit1:
            check(idx > 0)
            check(b.ins[idx - 1].op == O.blit0)
            if not new:
                self._ctx.curi = 0
                ni = b.nins - (idx + 1)
                self._ctx.curi -= ni
                if ni > len(self._ctx.insb):
                    self._ctx.grow_insb(ni)
                for k in range(ni):
                    self._ctx.insb[self._ctx.curi + k] = b.ins[idx + 1 + k].copy()
                new = True

            prev_i = b.ins[idx - 1]
            self._blit(prev_i.arg0, prev_i.arg1, rsval(i.arg0), fn)
            return idx - 1, new

        if i.op in (O.udiv, O.urem):
            r = i.arg1
            if kbase(i.cls) == 0 and rtype(r) == RCON:
                c = fn.con[ref_val(r)]
                if c.type == CBITS and ispow2(c.bits):
                    n = ulog2(c.bits)
                    if n == 0:
                        if i.op == O.urem:
                            i.op = O.copy
                            i.arg0 = CON_Z
                            i.arg1 = R
                        else:
                            i.op = O.copy
                            i.arg1 = R

                    elif i.op == O.urem:
                        i.op = O.and_
                        i.arg1 = get_con((1 << n) - 1, fn)

                    else:
                        i.op = O.shr
                        i.arg1 = get_con(n, fn)

        elif i.op == O.mul:
            r = i.arg1
            if kbase(i.cls) == 0 and rtype(r) == RCON:
                c = fn.con[ref_val(r)]
                if c.type == CBITS:
                    v = c.bits if i.cls == KL else (c.bits & 0xFFFFFFFF)
                    if v == 0:
                        i.op = O.copy
                        i.arg0 = CON_Z
                        i.arg1 = R

                    elif v == 1:
                        i.op = O.copy
                        i.arg1 = R

                    elif ispow2(v):
                        i.op = O.shl
                        i.arg1 = get_con(ulog2(v), fn)

        if new:
            emiti(self._ctx, i)
        return idx, new

    def simpl(self, fn: Fn) -> bool:
        b = fn.start
        while b is not None:
            new = False
            bins = b.ins
            idx = len(bins)
            while idx != 0:
                idx -= 1
                if new or _SIMPL[bins[idx].op]:
                    idx, new = self._ins(idx, new, b, fn)

            if new:
                idup(b, self._ctx.get_ins())
            b = b.link
        return False


def simpl(ctx: Context, fn: Fn) -> bool:
    """Return whether CFG blocks or edges were modified (always False)."""

    return _Simpl(ctx).simpl(fn)
