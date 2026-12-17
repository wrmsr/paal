"""
If-conversion — the translation of qbe's ``ifopt.c``: replace small if-then[-else] graphlets with sel instructions.
"""
import sys

from . import dump
from .cfg import if_graph
from .check import check
from .gcm import pinned
from .ops import J
from .ops import O
from .types import KL
from .types import KW
from .types import RCON
from .types import RTMP
from .types import TMP0
from .types import Blk
from .types import Fn
from .types import Ins
from .types import R
from .types import kbase
from .types import ref_type
from .types import ref_val
from .util import Context
from .util import add_bins
from .util import add_ins
from .util import idup
from .util import is_cmp
from .util import phiarg


##


_MAX_INS = 2
_MAX_PHIS = 2


def place_compares(fn: Fn) -> int:
    """
    Restore branch-only integer compares to the end of their block after GCM/rematerialization (docs/67). Selection
    can then use flags directly, avoiding setcc/movzx/test. Requires fresh uses and instruction indices; preserves
    both. Do not carry operands across a call or move comparisons of physical registers or memory.
    """

    moved = 0
    b = fn.start
    while b is not None:
        r = b.jmp.arg
        if b.jmp.type != J.jnz or ref_type(r) != RTMP or ref_val(r) < TMP0:
            b = b.link
            continue
        t = fn.tmp[ref_val(r)]
        i = t.def_
        if t.nuse != 1 or t.ndef != 1 or t.bid != b.id or i is None:
            b = b.link
            continue
        ok, kind, _ = is_cmp(i.op)
        if not ok or kind not in (KW, KL) or i.iid == len(b.ins) - 1:
            b = b.link
            continue
        if any(ref_type(a) != RCON and (ref_type(a) != RTMP or ref_val(a) < TMP0) for a in (i.arg0, i.arg1)):
            b = b.link
            continue
        p = i.iid
        if any(j.op in (O.call, O.coldmap, O.casb) for j in b.ins[p + 1:]):
            b = b.link
            continue
        del b.ins[p]
        b.ins.append(i)
        for n in range(p, len(b.ins)):
            b.ins[n].iid = n
        moved += 1
        b = b.link

    return moved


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
        if thenb is not ifb and (thenb.name.endswith('.cold') or not self._okbranch(thenb)):
            return False
        if elseb is not ifb and (elseb.name.endswith('.cold') or not self._okbranch(elseb)):
            return False
        return True

    def _convert(self, ifb: Blk, thenb: Blk, elseb: Blk, joinb: Blk) -> None:
        ins: list[Ins] = []
        ar = self._ctx.arena
        add_bins(ins, ifb, ar)
        if thenb is not ifb:
            add_bins(ins, thenb, ar)
        if elseb is not ifb:
            add_bins(ins, elseb, ar)
        check(joinb.npred == 2)
        if joinb.phi is not None:
            sel = ar.alloc(Ins, O.sel0, KW, R, ifb.jmp.arg, R)
            add_ins(ins, sel, ar)

        p = joinb.phi
        while p is not None:
            sel = ar.alloc(Ins, O.sel1, p.cls, p.to, phiarg(p, thenb), phiarg(p, elseb))
            add_ins(ins, sel, ar)
            p = p.link

        idup(ifb, ins, ar)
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
        ifb = fn.start
        while ifb is not None:
            r = if_graph(ifb)
            if r is not None:
                thenb, elseb, joinb = r
                if self._okgraph(ifb, thenb, elseb, joinb):
                    if self._ctx.debug['K']:
                        sys.stderr.write(f'    @{ifb.name} -> @{thenb.name}, @{elseb.name} -> @{joinb.name}\n')
                    self._convert(ifb, thenb, elseb, joinb)
                    changed = True
            ifb = ifb.link

        if self._ctx.debug['K']:
            sys.stderr.write('\n> After if-conversion:\n')
            dump.print_fn(self._ctx, fn, sys.stderr)

        return changed


def ifconvert(ctx: Context, fn: Fn) -> bool:
    return _Ifconvert(ctx).ifconvert(fn)
