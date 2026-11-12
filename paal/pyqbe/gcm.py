"""
Global code motion — the translation of qbe's ``gcm.c``.

Computes earliest (dominator-legal) and latest (use-legal) blocks per value, places each at the shallowest loop
depth in between, removes unused eliminable instructions, sinks cheap ops to their point of use, and re-schedules
instructions within blocks (dfs over the in-block dependencies, honoring igroup runs).
"""
import sys

from . import parse
from .cfg import dom
from .cfg import fill_depth
from .cfg import fill_loop
from .cfg import iter_blks
from .cfg import lca
from .check import check
from .check import die
from .check import nn
from .ops import O
from .ops import is_alloc
from .ops import is_load
from .ops import is_store
from .ops import optab
from .ssa import fill_use
from .types import NINS
from .types import RTMP
from .types import UINS
from .types import UJMP
from .types import UPHI
from .types import Blk
from .types import Fn
from .types import Ins
from .types import Phi
from .types import R
from .types import Ref
from .types import kbase
from .types import req
from .types import rtype
from .util import Context
from .util import add_ins
from .util import emiti
from .util import idup
from .util import igroup
from .util import is_cmp
from .util import new_tmp
from .util import nopify


##


NOBID = -1


def _isdivwl(i: Ins) -> bool:
    if i.op in (O.div, O.rem, O.udiv, O.urem):
        return kbase(i.cls) == 0
    return False


def pinned(i: Ins) -> bool:
    return optab[i.op].pinned or _isdivwl(i)


def _canelim(i: Ins) -> bool:
    """Pinned ins that can be eliminated if unused."""

    return is_load(i.op) or is_alloc(i.op) or _isdivwl(i)


class _Gcm:
    def __init__(self, ctx: Context) -> None:
        super().__init__()

        self._ctx = ctx

    def _schedearly(self, fn: Fn, r: Ref) -> int:
        if rtype(r) != RTMP:
            return 0

        t = fn.tmp[r.val]
        if t.gcmbid != NOBID:
            return t.gcmbid

        b = fn.rpo[t.bid]
        if t.def_ is not None:
            check(0 <= t.def_.iid < b.nins)
            t.gcmbid = 0  # mark as visiting
            t.gcmbid = self._earlyins(fn, b, t.def_)
        else:
            # phis do not move
            t.gcmbid = t.bid

        return t.gcmbid

    def _earlyins(self, fn: Fn, b: Blk, i: Ins) -> int:
        b0 = self._schedearly(fn, i.arg[0])
        check(b0 != NOBID)
        b1 = self._schedearly(fn, i.arg[1])
        check(b1 != NOBID)
        if fn.rpo[b0].depth < fn.rpo[b1].depth:
            check(dom(fn.rpo[b0], fn.rpo[b1]))
            b0 = b1
        return b.id if pinned(i) else b0

    def _earlyblk(self, fn: Fn, bid: int) -> None:
        b = fn.rpo[bid]
        p = b.phi
        while p is not None:
            for n in range(p.narg):
                self._schedearly(fn, p.arg[n])
            p = p.link
        for i in b.ins:
            if pinned(i):
                self._schedearly(fn, i.arg[0])
                self._schedearly(fn, i.arg[1])
        self._schedearly(fn, b.jmp.arg)

    def _lcabid(self, fn: Fn, bid1: int, bid2: int) -> int:
        """Least common ancestor in dom tree."""

        if bid1 == NOBID:
            return bid2
        if bid2 == NOBID:
            return bid1

        b = lca(fn.rpo[bid1], fn.rpo[bid2])
        check(b is not None)
        return b.id

    def _bestbid(self, fn: Fn, earlybid: int, latebid: int) -> int:
        if latebid == NOBID:
            return NOBID  # unused

        check(earlybid != NOBID)

        earlyb = fn.rpo[earlybid]
        curb = fn.rpo[latebid]
        bestb = curb
        check(dom(earlyb, curb))

        while curb is not earlyb:
            curb = nn(curb.idom)
            if curb.loop < bestb.loop:
                bestb = curb
        return bestb.id

    def _schedlate(self, fn: Fn, r: Ref) -> int:
        """Return lca bid of ref uses."""

        if rtype(r) != RTMP:
            return NOBID

        t = fn.tmp[r.val]
        if t.visit:
            return t.gcmbid

        t.visit = 1
        earlybid = t.gcmbid
        if earlybid == NOBID:
            return NOBID  # not used

        # reuse gcmbid for late bid
        t.gcmbid = t.bid
        latebid = NOBID
        for un in range(t.nuse):
            u = nn(t.use)[un]
            check(u.bid < fn.nblk)
            b = fn.rpo[u.bid]
            if u.type == UPHI:
                uselatebid = self._latephi(fn, nn(u.u_phi), r)
            elif u.type == UINS:
                uselatebid = self._lateins(fn, b, nn(u.u_ins), r)
            elif u.type == UJMP:
                uselatebid = self._latejmp(b, r)
            else:
                uselatebid = die('unreachable')
            latebid = self._lcabid(fn, latebid, uselatebid)
        # latebid may be NOBID if the temp is used in fixed instructions that may be eliminated and are themselves
        # unused transitively

        if t.def_ is not None and not pinned(t.def_):
            t.gcmbid = self._bestbid(fn, earlybid, latebid)
        # else, keep the early one

        # now, gcmbid is the best bid
        return t.gcmbid

    def _lateins(self, fn: Fn, b: Blk, i: Ins, r: Ref) -> int:
        """Returns lca bid of uses or NOBID if the definition can be eliminated."""

        check(0 <= i.iid < b.nins)
        check(req(i.arg[0], r) or req(i.arg[1], r))

        latebid = self._schedlate(fn, i.to)
        if pinned(i):
            if latebid == NOBID and _canelim(i):
                return NOBID
            return b.id

        return latebid

    def _latephi(self, fn: Fn, p: Phi, r: Ref) -> int:
        if not p.narg:
            return NOBID  # marked as unused

        latebid = NOBID
        for n in range(p.narg):
            if req(p.arg[n], r):
                latebid = self._lcabid(fn, latebid, p.blk[n].id)

        check(latebid != NOBID)
        return latebid

    def _latejmp(self, b: Blk, r: Ref) -> int:
        if req(b.jmp.arg, R):
            return NOBID
        check(req(b.jmp.arg, r))
        return b.id

    def _lateblk(self, fn: Fn, bid: int) -> None:
        b = fn.rpo[bid]
        prev: Phi | None = None
        p = b.phi
        while p is not None:
            if self._schedlate(fn, p.to) == NOBID:
                p.arg.clear()  # mark unused (narg = 0)
                p.blk.clear()
                if prev is None:  # remove phi
                    b.phi = p.link
                else:
                    prev.link = p.link
            else:
                prev = p
            p = p.link

        for i in b.ins:
            if pinned(i):
                self._schedlate(fn, i.to)

    def _addgcmins(self, fn: Fn, vins: list[Ins]) -> None:
        for i in vins:
            check(rtype(i.to) == RTMP)
            t = fn.tmp[i.to.val]
            b = fn.rpo[t.gcmbid]
            add_ins(b.ins, i)

    def _gcmmove(self, fn: Fn) -> None:
        """Move live instructions to the end of their target block; use-before-def errors are fixed by _schedblk."""

        vins: list[Ins] = []

        for t in fn.tmp:
            if t.def_ is None:
                continue
            if t.bid == t.gcmbid:
                continue
            i = t.def_
            if pinned(i) and not _canelim(i):
                continue
            check(rtype(i.to) == RTMP)
            check(t is fn.tmp[i.to.val])
            if t.gcmbid != NOBID:
                add_ins(vins, i)
            nopify(i)
        self._addgcmins(fn, vins)

    def _schedins(self, fn: Fn, b: Blk, n: int, vins: list[Ins]) -> int:
        """Dfs ordering; returns the index past the scheduled group."""

        i0, i1 = igroup(b, n)
        for idx in range(i0, i1):
            i = b.ins[idx]
            for m in range(2):
                if rtype(i.arg[m]) != RTMP:
                    continue
                t = fn.tmp[i.arg[m].val]
                if t.bid != b.id or t.def_ is None:
                    continue
                self._schedins(fn, b, t.def_.iid, vins)
        for idx in range(i0, i1):
            i = b.ins[idx]
            add_ins(vins, i)
            nopify(i)
        return i1

    def _schedblk(self, fn: Fn) -> None:
        """Order ins within a block."""

        for b in iter_blks(fn):
            vins: list[Ins] = []
            n = 0
            while n < b.nins:
                n = self._schedins(fn, b, n, vins)
            idup(b, vins)

    def _cheap(self, i: Ins) -> bool:
        if kbase(i.cls) != 0:
            return False
        if i.op in (O.neg, O.add, O.sub, O.mul, O.and_, O.or_, O.xor, O.sar, O.shr, O.shl):
            return True
        return is_cmp(i.op)[0]

    def _sinkref(self, fn: Fn, b: Blk, r0: Ref) -> Ref:
        if rtype(r0) != RTMP:
            return r0
        t = fn.tmp[r0.val]
        if t.def_ is None or t.bid == b.id or pinned(t.def_) or not self._cheap(t.def_):
            return r0

        # sink t.def_ to b
        i = t.def_.copy()
        r = new_tmp(self._ctx, 'snk', t.cls, fn)
        i.to = r
        fn.tmp[r.val].gcmbid = b.id
        emiti(self._ctx, i)
        # like C, the recursion rewrites the args of the local copy only — the emitted instruction keeps the
        # original refs and the recursive clones go unused
        i.arg[0] = self._sinkref(fn, b, i.arg[0])
        i.arg[1] = self._sinkref(fn, b, i.arg[1])
        return r

    def _sink(self, fn: Fn) -> None:
        """Redistribute trivial ops to point of use to reduce register pressure; requires rpo, use; breaks use."""

        for b in iter_blks(fn):
            for i in b.ins:
                if is_load(i.op):
                    i.arg[0] = self._sinkref(fn, b, i.arg[0])
                elif is_store(i.op):
                    i.arg[1] = self._sinkref(fn, b, i.arg[1])
            b.jmp.arg = self._sinkref(fn, b, b.jmp.arg)
        self._addgcmins(fn, self._ctx.insb[self._ctx.curi:NINS])

    def gcm(self, fn: Fn) -> None:
        """Requires use dom; maintains rpo pred dom; breaks use."""

        fill_depth(fn)
        fill_loop(fn)

        for t in fn.tmp:
            t.visit = 0
            t.gcmbid = NOBID
        for bid in range(fn.nblk):
            self._earlyblk(fn, bid)
        for bid in range(fn.nblk):
            self._lateblk(fn, bid)

        self._gcmmove(fn)
        fill_use(fn)
        self._ctx.curi = NINS
        self._sink(fn)
        fill_use(fn)
        self._schedblk(fn)

        if self._ctx.debug['G']:
            sys.stderr.write('\n> After GCM:\n')
            parse.print_fn(self._ctx, fn, sys.stderr)


def gcm(ctx: Context, fn: Fn) -> None:
    _Gcm(ctx).gcm(fn)
