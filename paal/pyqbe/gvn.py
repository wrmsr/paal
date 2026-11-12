"""
Global value numbering — the translation of qbe's ``gvn.c``.

Subsumes copy elimination and constant folding: per instruction (in rpo) it canonicalizes (``_normins``),
reassociates constant adds (``_assoccon``), tries ``copyref``/``foldref``, then dedups through an open-addressing
hash table of live instructions (replicated exactly — including its probe behavior — so dedup choices match the
reference compiler). Phis are deduped via ``phicopyref``; jumps are simplified with dominating-branch zero/non-zero
inference; instructions still live in killed blocks are rescued into the start block.
"""
import sys

from . import copy
from . import gcm
from . import parse
from . import util
from .cfg import dom
from .cfg import fill_cfg
from .cfg import fill_loop
from .cfg import iter_blks
from .cfg import reachesnotvia
from .check import check
from .check import die
from .check import nn
from .fold import foldint
from .fold import foldref
from .ops import J
from .ops import O
from .ops import optab
from .ssa import add_use
from .ssa import fill_use
from .ssa import ssacheck
from .types import CBITS
from .types import CON_Z
from .types import KL
from .types import KW
from .types import KX
from .types import RCON
from .types import RTMP
from .types import UINS
from .types import UJMP
from .types import UPHI
from .types import Blk
from .types import Con
from .types import Fn
from .types import Ins
from .types import R
from .types import Ref
from .types import Use
from .types import kbase
from .types import kwide
from .types import req
from .types import rtype
from .util import Context
from .util import argcls
from .util import get_con
from .util import is_con_bits
from .util import new_con
from .util import nopify


##


def _mix(x0: int, x1: int) -> int:
    return (x0 + 17 * x1) & 0xFFFFFFFF


def _rhash(r: Ref) -> int:
    return _mix(r.type, r.val)


def _ihash(i: Ins) -> int:
    h = _mix(i.op, i.cls)
    h = _mix(h, _rhash(i.arg[0]))
    return _mix(h, _rhash(i.arg[1]))


def _ieq(ia: Ins, ib: Ins) -> bool:
    return (
        ia.op == ib.op
        and ia.cls == ib.cls
        and req(ia.arg[0], ib.arg[0])
        and req(ia.arg[1], ib.arg[1])
    )


def cmpeqz(fn: Fn, r: Ref) -> tuple[bool, Ref, int, int]:
    """qbe cmpeqz(): (found, arg, cls, eqval) for a cmp eq/ne-0 def of r."""

    if rtype(r) != RTMP:
        return False, R, 0, 0
    i = fn.tmp[r.val].def_
    if i is not None and optab[i.op].cmpeqwl and req(i.arg[1], CON_Z):
        return True, i.arg[0], argcls(i, 0), optab[i.op].eqval
    return False, R, 0, 0


def _branchdom(fn: Fn, bif: Blk, bbr1: Blk, bbr2: Blk, b: Blk) -> bool:
    check(bif.jmp.type == J.jnz)

    return b is not bif and dom(bbr1, b) and not reachesnotvia(fn, bbr2, b, bif)


def _domzero(fn: Fn, d: Blk, b: Blk) -> tuple[bool, int]:
    if _branchdom(fn, d, nn(d.s1), nn(d.s2), b):
        return True, 0
    if _branchdom(fn, d, nn(d.s2), nn(d.s1), b):
        return True, 1
    return False, 0


def zeroval(fn: Fn, b: Blk, r: Ref, cls: int) -> tuple[bool, int]:
    """Infer 0/non-0 value from dominating jnz; returns (ok, z)."""

    d = b.idom
    while d is not None:
        if d.jmp.type == J.jnz:
            if req(r, d.jmp.arg) and cls == KW:
                ok, z = _domzero(fn, d, b)
                if ok:
                    return True, z
            found, arg, cls1, eqval = cmpeqz(fn, d.jmp.arg)
            if found and req(r, arg) and cls == cls1:
                ok, z = _domzero(fn, d, b)
                if ok:
                    return True, z ^ eqval
        d = d.idom
    return False, 0


class _Gvn:
    def __init__(self, ctx: Context) -> None:
        super().__init__()

        self._ctx = ctx

        self.con01: list[Ref] = [R, R]  # 0 and 1

        self._gvntbl: list[Ins | None] = []

    def _gvndup(self, i: Ins, insert: bool) -> Ins | None:
        check(len(self._gvntbl) > 0)
        idx = _ihash(i) % len(self._gvntbl)
        while True:
            ii = self._gvntbl[idx]
            if ii is None:
                break
            if _ieq(i, ii):
                return ii
            idx += 1
            if len(self._gvntbl) <= idx:
                idx = 0
        if insert:
            self._gvntbl[idx] = i
        return None

    def _replaceuse(self, fn: Fn, u: Use, r1: Ref, r2: Ref) -> None:
        t2 = None
        if rtype(r2) == RTMP:
            t2 = fn.tmp[r2.val]
        b = fn.rpo[u.bid]
        if u.type == UPHI:
            p = nn(u.u_phi)
            for n in range(p.narg):
                if req(p.arg[n], r1):
                    p.arg[n] = r2
            if t2 is not None:
                add_use(t2, UPHI, b, phi=p)
        elif u.type == UINS:
            i = nn(u.u_ins)
            for n in range(2):
                if req(i.arg[n], r1):
                    i.arg[n] = r2
            if t2 is not None:
                add_use(t2, UINS, b, ins=i)
        elif u.type == UJMP:
            if req(b.jmp.arg, r1):
                b.jmp.arg = r2
            if t2 is not None:
                add_use(t2, UJMP, b)
        else:
            die('unreachable')

    def _replaceuses(self, fn: Fn, r1: Ref, r2: Ref) -> None:
        check(rtype(r1) == RTMP)
        t1 = fn.tmp[r1.val]
        for un in range(t1.nuse):
            self._replaceuse(fn, nn(t1.use)[un], r1, r2)
        t1.nuse = 0

    def _dedupphi(self, fn: Fn, b: Blk) -> None:
        prev = None
        p = b.phi
        while p is not None:
            r = copy.phicopyref(fn, b, p, self.con01)
            if not req(r, R):
                self._replaceuses(fn, p.to, r)
                p.to = R
                if prev is None:
                    b.phi = p.link
                else:
                    prev.link = p.link
            else:
                prev = p
            p = p.link

    def _rcmp(self, a: Ref, b: Ref) -> int:
        if rtype(a) != rtype(b):
            return rtype(a) - rtype(b)
        return a.val - b.val

    def _normins(self, fn: Fn, i: Ins) -> None:
        # truncate constant bits to 32 bits for s/w uses
        for n in range(2):
            if not kwide(argcls(i, n)):
                if (v := is_con_bits(fn, i.arg[n])) is not None and (v & 0xFFFFFFFF) != v:
                    i.arg[n] = get_con(v & 0xFFFFFFFF, fn)
        # order arg[0] <= arg[1] for commutative ops, preferring RTmp in arg[0]
        if optab[i.op].commutes and self._rcmp(i.arg[0], i.arg[1]) > 0:
            i.arg = [i.arg[1], i.arg[0]]

    def _negcon(self, cls: int, c: Con) -> bool:
        z = Con(type=CBITS, bits=0)
        return foldint(c, O.sub, cls == KL, z, c)

    def _assoccon(self, fn: Fn, b: Blk, i1: Ins) -> None:
        op = i1.op
        if op == O.sub:
            op = O.add

        if (
                not optab[op].assoc
                or kbase(i1.cls) != 0
                or rtype(i1.arg[0]) != RTMP
                or rtype(i1.arg[1]) != RCON
        ):
            return
        c1 = fn.con[i1.arg[1].val].copy()

        t2 = fn.tmp[i1.arg[0].val]
        if t2.def_ is None:
            return
        i2 = t2.def_

        if op != (O.add if i2.op == O.sub else i2.op) or rtype(i2.arg[1]) != RCON:
            return
        c2 = fn.con[i2.arg[1].val].copy()

        check(kbase(i2.cls) == 0)
        check(kwide(i2.cls) >= kwide(i1.cls))

        if i1.op == O.sub and self._negcon(i1.cls, c1):
            return
        if i2.op == O.sub and self._negcon(i2.cls, c2):
            return
        c = Con()
        if foldint(c, op, i1.cls == KL, c1, c2):
            return

        if op == O.add and c.type == CBITS:
            if (i1.cls == KL and c.bits < 0) or (i1.cls == KW and (c.bits & 0xFFFFFFFF) >> 31):
                fail = self._negcon(i1.cls, c)
                check(fail is False)
                op = O.sub

        i1.op = op
        i1.arg[0] = i2.arg[0]
        i1.arg[1] = new_con(c, fn)
        add_use(fn.tmp[i1.arg[0].val], UINS, b, ins=i1)

    def _killins(self, fn: Fn, i: Ins, r: Ref) -> None:
        self._replaceuses(fn, i.to, r)
        nopify(i)

    def _dedupins(self, fn: Fn, b: Blk, i: Ins) -> None:
        self._normins(fn, i)
        if i.op == O.nop or gcm.pinned(i):
            return

        # when sel instructions are inserted before gvn, we may want to optimize them here
        check(i.op != O.sel0)
        check(not req(i.to, R))
        self._assoccon(fn, b, i)

        r = copy.copyref(fn, b, i, self.con01)
        if not req(r, R):
            self._killins(fn, i, r)
            return
        r = foldref(self._ctx, fn, i)
        if not req(r, R):
            self._killins(fn, i, r)
            return
        i1 = self._gvndup(i, True)
        if i1 is not None:
            self._killins(fn, i, i1.to)
            return

    def _usecls(self, u: Use, r: Ref, cls: int) -> int:
        if u.type == UINS:
            i = nn(u.u_ins)
            k = KX  # widest use
            if req(i.arg[0], r):
                k = argcls(i, 0)
            if req(i.arg[1], r) and (k == KX or not kwide(k)):
                k = argcls(i, 1)
            return cls if k == KX else k
        if u.type == UPHI:
            p = nn(u.u_phi)
            if req(p.to, R):
                return cls  # eliminated
            return p.cls
        if u.type == UJMP:
            return KW
        return die('unreachable')

    def _propjnz0(self, fn: Fn, bif: Blk, s0: Blk, snon0: Blk, r: Ref, cls: int) -> None:
        if s0.npred != 1 or rtype(r) != RTMP:
            return
        t = fn.tmp[r.val]
        for un in range(t.nuse):
            u = nn(t.use)[un]
            b = fn.rpo[u.bid]
            # we may compare an l temp with a w comparison; so check that the use does not involve high bits
            if self._usecls(u, r, cls) == cls and _branchdom(fn, bif, s0, snon0, b):
                self._replaceuse(fn, u, r, CON_Z)

    def _dedupjmp(self, fn: Fn, b: Blk) -> None:
        if b.jmp.type != J.jnz:
            return

        # propagate jmp arg as 0 through s2
        self._propjnz0(fn, b, nn(b.s2), nn(b.s1), b.jmp.arg, KW)
        # propagate cmp eq/ne 0 def of jmp arg as 0
        found, arg, cls, eqval = cmpeqz(fn, b.jmp.arg)
        if found:
            ps = [nn(b.s1), nn(b.s2)]
            self._propjnz0(fn, b, ps[eqval ^ 1], ps[eqval], arg, cls)

        # collapse trivial/constant jnz to jmp
        v = 1
        z = 0
        cond = b.s1 is b.s2
        if not cond:
            vv = is_con_bits(fn, b.jmp.arg)
            if vv is not None:
                v = vv
                cond = True
            else:
                cond, z = zeroval(fn, b, b.jmp.arg, KW)
        if cond:
            if v == 0 or z:
                b.s1 = b.s2
            # we later move active ins out of dead blks
            b.s2 = None
            b.jmp.type = J.jmp
            b.jmp.arg = R

    def _rebuildcfg(self, fn: Fn) -> None:
        nblk = fn.nblk
        rpo = list(fn.rpo)

        fill_cfg(fn)

        # move instructions that were in killed blocks and may be active in the computation in the start block
        s = nn(fn.start)
        for n in range(nblk):
            b = rpo[n]
            if b.id != -1:
                continue
            # blk unreachable after GVN
            check(b is not s)
            for i in b.ins:
                if not optab[i.op].pinned and self._gvndup(i, False) is i:
                    util.add_ins(s.ins, i)

    def gvn(self, fn: Fn) -> None:
        """Requires rpo pred ssa use; recreates rpo preds; breaks pred use dom ssa (GCM fixes ssa)."""

        self.con01[0] = get_con(0, fn)
        self.con01[1] = get_con(1, fn)

        # copy.py uses the visit bit
        for b in iter_blks(fn):
            p = b.phi
            while p is not None:
                p.visit = 0
                p = p.link

        fill_loop(fn)
        copy.narrowpars(self._ctx, fn)
        fill_use(fn)
        ssacheck(self._ctx, fn)

        nins = 0
        for b in iter_blks(fn):
            b.visit = 0
            nins += b.nins

        self._gvntbl = [None] * (nins + nins // 2)
        for n in range(fn.nblk):
            b = fn.rpo[n]
            self._dedupphi(fn, b)
            for i in b.ins:
                self._dedupins(fn, b, i)
            self._dedupjmp(fn, b)
        self._rebuildcfg(fn)
        self._gvntbl = []

        if self._ctx.debug['G']:
            sys.stderr.write('\n> After GVN:\n')
            parse.print_fn(self._ctx, fn, sys.stderr)


def gvn(ctx: Context, fn: Fn) -> None:
    _Gvn(ctx).gvn(fn)
