"""
If-conversion — the translation of qbe's ``ifopt.c``: replace small if-then[-else] graphlets with sel instructions.
"""
import sys

from . import parse
from .cfg import if_graph
from .cfg import iter_blks
from .check import check
from .gcm import pinned
from .ops import J
from .ops import O
from .types import KW
from .types import Blk
from .types import Fn
from .types import Ins
from .types import R
from .types import kbase
from .util import Context
from .util import add_bins
from .util import add_ins
from .util import idup
from .util import phiarg


##


_MAX_INS = 2
_MAX_PHIS = 2


class _Ifconvert:
    def __init__(self, ctx: Context) -> None:
        super().__init__()

        self._ctx = ctx

    def _okbranch(self, b: Blk) -> bool:
        n = 0
        for i in b.ins:
            if i.op != O.dbgloc:
                if pinned(i):
                    return False
                if i.op != O.nop:
                    n += 1
        return n <= _MAX_INS

    def _okjoin(self, b: Blk) -> bool:
        n = 0
        p = b.phi
        while p is not None:
            if kbase(p.cls) != 0:
                return False
            n += 1
            p = p.link
        return n <= _MAX_PHIS

    def _okgraph(self, ifb: Blk, thenb: Blk, elseb: Blk, joinb: Blk) -> bool:
        if joinb.npred != 2 or not self._okjoin(joinb):
            return False
        check(thenb is not elseb)
        if thenb is not ifb and not self._okbranch(thenb):
            return False
        if elseb is not ifb and not self._okbranch(elseb):
            return False
        return True

    def _convert(self, ifb: Blk, thenb: Blk, elseb: Blk, joinb: Blk) -> None:
        ins: list[Ins] = []
        add_bins(ins, ifb)
        if thenb is not ifb:
            add_bins(ins, thenb)
        if elseb is not ifb:
            add_bins(ins, elseb)
        check(joinb.npred == 2)
        if joinb.phi is not None:
            sel = Ins(O.sel0, KW, R, [ifb.jmp.arg, R])
            add_ins(ins, sel)
        p = joinb.phi
        while p is not None:
            sel = Ins(O.sel1, p.cls, p.to, [phiarg(p, thenb), phiarg(p, elseb)])
            add_ins(ins, sel)
            p = p.link
        idup(ifb, ins)
        ifb.jmp.type = J.jmp
        ifb.jmp.arg = R
        ifb.s1 = joinb
        ifb.s2 = None
        joinb.pred = [ifb]
        joinb.phi = None

    def ifconvert(self, fn: Fn) -> bool:
        """Eliminate if-then[-else] graphlets using sel instructions; needs rpo pred use; breaks cfg use."""

        if self._ctx.debug['K']:
            sys.stderr.write('\n> If-conversion:\n')

        changed = False
        for ifb in iter_blks(fn):
            r = if_graph(ifb)
            if r is None:
                continue
            thenb, elseb, joinb = r
            if self._okgraph(ifb, thenb, elseb, joinb):
                if self._ctx.debug['K']:
                    sys.stderr.write(f'    @{ifb.name} -> @{thenb.name}, @{elseb.name} -> @{joinb.name}\n')
                self._convert(ifb, thenb, elseb, joinb)
                changed = True

        if self._ctx.debug['K']:
            sys.stderr.write('\n> After if-conversion:\n')
            parse.print_fn(self._ctx, fn, sys.stderr)
        return changed


def ifconvert(ctx: Context, fn: Fn) -> bool:
    return _Ifconvert(ctx).ifconvert(fn)
