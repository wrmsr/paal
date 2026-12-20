"""
Global code motion — the translation of qbe's ``gcm.c``.

Computes earliest (dominator-legal) and latest (use-legal) blocks per value, places each at the shallowest loop depth in
between, removes unused eliminable instructions, sinks cheap ops to their point of use, and re-schedules instructions
within blocks (dfs over the in-block dependencies, honoring igroup runs).
"""
import sys
import typing as ta

from . import dump
from .cfg import dom
from .cfg import fill_depth
from .cfg import fill_loop
from .check import check
from .check import die
from .check import nn
from .ops import NOP
from .ops import O
from .ops import is_alloc
from .ops import is_load
from .ops import is_store
from .ops import optab
from .ssa import count_use
from .types import RTMP
from .types import UINS
from .types import UJMP
from .types import UPHI
from .types import USE_BID_MASK
from .types import USE_TY_SHIFT
from .types import Blk
from .types import Fn
from .types import Ins
from .types import Phi
from .types import R
from .types import Ref
from .types import Tmp
from .types import kbase
from .types import ref_type
from .types import ref_val
from .types import req
from .types import rsval
from .types import rtype
from .util import GROUPED
from .util import ISCMP
from .util import Context
from .util import add_ins
from .util import emiti
from .util import igroup
from .util import new_tmp
from .util import nopify


##


NOBID = -1


# Per op: 1 for one that is pinned to its place, 2 for a division - pinned when it is an integer one (it can trap).
PIN: ta.Sequence[int] = tuple(
    1 if optab[op].pinned else
    2 if op in (
        O.div,
        O.rem,
        O.udiv,
        O.urem,
    ) else
    0
    for op in range(NOP)
)

# Per op, likewise: a pinned instruction that can be eliminated if unused.
_ELIM: ta.Sequence[int] = tuple(
    1 if is_load(op) or is_alloc(op) else
    2 if op in (
        O.div,
        O.rem,
        O.udiv,
        O.urem,
    ) else
    0
    for op in range(NOP)
)

# Per op: the argument that is an address _sink looks at (a load's first, a store's second), or -1.
_ADDRARG: ta.Sequence[int] = tuple(
    0 if is_load(op) else
    1 if is_store(op) else
    -1
    for op in range(NOP)
)

_CHEAP: ta.Sequence[bool] = tuple(
    op in (
        O.neg,
        O.add,
        O.sub,
        O.mul,
        O.and_,
        O.or_,
        O.xor,
        O.sar,
        O.shr,
        O.shl,
    ) or ISCMP[op][0]
    for op in range(NOP)
)

_ONOP = int(O.nop)


def pinned(i: Ins) -> bool:
    p = PIN[i.op]
    return p == 1 or (p == 2 and i.cls >> 1 == 0)


def _canelim(i: Ins) -> bool:
    """Pinned ins that can be eliminated if unused."""

    p = _ELIM[i.op]
    return p == 1 or (p == 2 and i.cls >> 1 == 0)


class _Gcm:
    def __init__(self, ctx: Context) -> None:
        super().__init__()

        self._ctx = ctx

    def _schedearly(self, fn: Fn, r: Ref) -> int:
        if ref_type(r) != RTMP or ref_val(r) == 0:
            return 0

        t = fn.tmp[ref_val(r)]
        if t.gcmbid != NOBID:
            return t.gcmbid

        b = fn.rpo[t.bid]
        d = t.def_
        if d is not None:
            if not 0 <= d.iid < len(b.ins):
                check(False)
            t.gcmbid = 0  # mark as visiting
            t.gcmbid = self._earlyins(fn, b, d)
        else:
            # phis do not move
            t.gcmbid = t.bid

        return t.gcmbid

    def _earlyins(self, fn: Fn, b: Blk, i: Ins) -> int:
        b0 = self._schedearly(fn, i.arg0)
        check(b0 != NOBID)
        b1 = self._schedearly(fn, i.arg1)
        check(b1 != NOBID)
        if fn.rpo[b0].depth < fn.rpo[b1].depth:
            check(dom(fn.rpo[b0], fn.rpo[b1]))
            b0 = b1

        return b.id if pinned(i) else b0

    def _earlyblk(self, fn: Fn, bid: int) -> None:
        tmp = fn.tmp
        early = self._schedearly
        b = fn.rpo[bid]
        p = b.phi
        while p is not None:
            for r in p.arg:
                early(fn, r)
            p = p.link

        for i in b.ins:
            if i.op == O.coldmap:
                for vr in fn.cold_sites[rsval(i.arg0)].vals:
                    if ref_type(vr) == RTMP and ref_val(vr) != 0 and tmp[ref_val(vr)].gcmbid == NOBID:
                        early(fn, vr)
                continue
            pin = PIN[i.op]
            if pin == 1 or (pin == 2 and i.cls >> 1 == 0):
                # (_schedearly has nothing to do for most: no temporary, or one it has placed)
                r, r1 = i.arg0, i.arg1
                if ref_type(r) == RTMP and ref_val(r) != 0 and tmp[ref_val(r)].gcmbid == NOBID:
                    early(fn, r)
                if ref_type(r1) == RTMP and ref_val(r1) != 0 and tmp[ref_val(r1)].gcmbid == NOBID:
                    early(fn, r1)

        early(fn, b.jmp.arg)

    def _lcabid(self, fn: Fn, bid1: int, bid2: int) -> int:
        """Least common ancestor in dom tree."""

        if bid1 == NOBID:
            return bid2
        if bid2 in (NOBID, bid1):
            return bid1

        # (cfg.lca, in place: each step is to a block's dominator, which every block this far down has)
        b1: ta.Any = fn.rpo[bid1]
        b2: ta.Any = fn.rpo[bid2]
        d1 = b1.depth
        d2 = b2.depth
        while d1 > d2:
            b1 = b1.idom
            d1 -= 1

        while d2 > d1:
            b2 = b2.idom
            d2 -= 1

        while b1 is not b2:
            b1 = b1.idom
            b2 = b2.idom

        return b1.id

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
            if bestb.name.endswith('.cold') and not curb.name.endswith('.cold'):
                continue
            if curb.loop < bestb.loop:
                bestb = curb

        return bestb.id

    def _schedlate(self, fn: Fn, r: Ref) -> int:
        """Return lca bid of ref uses."""

        if ref_type(r) != RTMP or ref_val(r) == 0:
            return NOBID

        t = fn.tmp[ref_val(r)]
        if t.visit:
            return t.gcmbid

        t.visit = 1
        earlybid = t.gcmbid
        if earlybid == NOBID:
            return NOBID  # not used

        # reuse gcmbid for late bid
        t.gcmbid = t.bid
        latebid = NOBID
        nuse = t.nuse
        if nuse:
            rpo = fn.rpo
            nblk = fn.nblk
            use_tag = fn.use_tag
            use_obj = fn.use_obj
            uoff = t.use_off
            for uidx in range(uoff, uoff + nuse):
                tag = use_tag[uidx]
                ubid = tag & USE_BID_MASK
                if ubid >= nblk:
                    check(False)
                b = rpo[ubid]
                ut = tag >> USE_TY_SHIFT
                if ut == UINS:
                    ins = ta.cast(Ins, nn(use_obj[uidx]))
                    if not 0 <= ins.iid < len(b.ins):
                        check(False)
                    if ins.op == O.coldmap:
                        self._schedlate(fn, ins.to)
                        uselatebid = b.id
                    else:
                        if ins.arg0 != r and ins.arg1 != r:
                            check(False)
                        ins_lb = self._schedlate(fn, ins.to)
                        pin = PIN[ins.op]
                        if pin == 1 or (pin == 2 and ins.cls >> 1 == 0):
                            uselatebid = NOBID if (ins_lb == NOBID and _canelim(ins)) else b.id
                        else:
                            uselatebid = ins_lb

                elif ut == UPHI:
                    p = ta.cast(Phi, nn(use_obj[uidx]))
                    if not p.narg:
                        uselatebid = NOBID
                    else:
                        phi_lb = NOBID
                        for n in range(p.narg):
                            if req(p.arg[n], r):
                                phi_lb = self._lcabid(fn, phi_lb, p.blk[n].id)
                        check(phi_lb != NOBID)
                        uselatebid = phi_lb

                elif ut == UJMP:
                    if req(b.jmp.arg, R):
                        uselatebid = NOBID
                    else:
                        check(req(b.jmp.arg, r))
                        uselatebid = b.id

                else:
                    uselatebid = die('unreachable')

                if latebid == NOBID:
                    latebid = uselatebid

                elif uselatebid != latebid:
                    latebid = self._lcabid(fn, latebid, uselatebid)
        # latebid may be NOBID if the temp is used in fixed instructions that may be eliminated and are themselves
        # unused transitively

        d = t.def_
        if d is not None and not pinned(d):
            t.gcmbid = self._bestbid(fn, earlybid, latebid)
        # else, keep the early one

        # now, gcmbid is the best bid
        return t.gcmbid

    def _lateblk(self, fn: Fn, bid: int) -> bool:
        b = fn.rpo[bid]
        pruned = False
        prev: Phi | None = None
        p = b.phi
        while p is not None:
            if self._schedlate(fn, p.to) == NOBID:
                p.arg.clear()  # mark unused (narg = 0)
                p.blk.clear()
                pruned = True
                if prev is None:  # remove phi
                    b.phi = p.link
                else:
                    prev.link = p.link
            else:
                prev = p

            p = p.link

        late = self._schedlate
        for i in b.ins:
            pin = PIN[i.op]
            if pin == 1 or (pin == 2 and i.cls >> 1 == 0):
                late(fn, i.to)

        return pruned

    def _addgcmins(self, fn: Fn, vins: list[Ins]) -> None:
        """Append each instruction - itself: the caller gives it up - to the end of its target block."""

        for i in vins:
            check(rtype(i.to) == RTMP)
            t = fn.tmp[ref_val(i.to)]
            b = fn.rpo[t.gcmbid]
            if i.op != _ONOP:
                # The original instruction became a nop. Sinking and scheduling need the new defining
                # instruction and its position, but neither walks the use lists.
                t.def_ = i
                t.bid = b.id
                i.iid = len(b.ins)
                b.ins.append(i)

    def _gcmmove(self, fn: Fn) -> bool:
        """Move live instructions to the end of their target block; use-before-def errors are fixed by _schedblk."""

        vins: list[Ins] = []
        changed = False

        for t in fn.tmp:
            if t.def_ is None:
                continue
            if t.bid == t.gcmbid:
                continue
            i = t.def_
            if pinned(i) and not _canelim(i):
                continue
            check(rtype(i.to) == RTMP)
            check(t is fn.tmp[ref_val(i.to)])
            if t.gcmbid != NOBID:
                add_ins(vins, i)
            else:
                t.def_ = None
                t.bid = -1
                t.ndef = 0
            nopify(i)
            changed = True

        if vins:
            self._addgcmins(fn, vins)
        return changed

    def _schedins(self, fn: Fn, tmp: list[Tmp], b: Blk, done: bytearray, n: int, vins: list[Ins]) -> int:
        """
        Dfs ordering; returns the index past the scheduled group. An instruction that igroup groups with its neighbours
        (GROUPED) is scheduled as qbe does it - a copy goes to vins and the instruction is made a nop, which is how
        igroup sees its group is gone. Any other is scheduled as it is and marked in `done`, which stands for the nop
        it would be.
        """

        ins = b.ins
        i = ins[n]
        if not GROUPED[i.op]:
            if done[n]:
                return n + 1
            bid = b.id
            if i.op == O.coldmap:
                for vr in fn.cold_sites[rsval(i.arg0)].vals:
                    if ref_type(vr) == RTMP and ref_val(vr) != 0:
                        t = tmp[ref_val(vr)]
                        d = t.def_
                        if t.bid == bid and d is not None and not done[d.iid]:
                            self._schedins(fn, tmp, b, done, d.iid, vins)
                done[n] = 1
                vins.append(i)
                return n + 1

            r, r1 = i.arg0, i.arg1
            if ref_type(r) == RTMP and ref_val(r) != 0:
                t = tmp[ref_val(r)]
                d = t.def_
                if t.bid == bid and d is not None and not done[d.iid]:
                    self._schedins(fn, tmp, b, done, d.iid, vins)

            if ref_type(r1) == RTMP and ref_val(r1) != 0:
                t = tmp[ref_val(r1)]
                d = t.def_
                if t.bid == bid and d is not None and not done[d.iid]:
                    self._schedins(fn, tmp, b, done, d.iid, vins)

            done[n] = 1
            if i.op != _ONOP:
                vins.append(i)
            return n + 1

        i0, i1 = igroup(b, n)
        bid = b.id
        for idx in range(i0, i1):
            if done[idx]:
                continue

            ii = ins[idx]
            r = ii.arg0
            if ref_type(r) == RTMP and ref_val(r) != 0:
                t = tmp[ref_val(r)]
                d = t.def_
                if t.bid == bid and d is not None and not done[d.iid]:
                    self._schedins(fn, tmp, b, done, d.iid, vins)
            r = ii.arg1
            if ref_type(r) == RTMP and ref_val(r) != 0:
                t = tmp[ref_val(r)]
                d = t.def_
                if t.bid == bid and d is not None and not done[d.iid]:
                    self._schedins(fn, tmp, b, done, d.iid, vins)

        for idx in range(i0, i1):
            if done[idx]:
                continue
            done[idx] = 1
            i = ins[idx]
            if GROUPED[i.op]:
                add_ins(vins, i)
                nopify(i)

            elif i.op != _ONOP:
                vins.append(i)

        return i1

    def _schedblk(self, fn: Fn) -> None:
        """Order ins within a block."""

        tmp = fn.tmp
        b = fn.start
        while b is not None:
            vins: list[Ins] = []
            nins = len(b.ins)
            done = bytearray(nins)
            n = 0
            while n < nins:
                n = self._schedins(fn, tmp, b, done, n, vins)
            for idx, i in enumerate(vins):
                i.iid = idx
            b.ins = vins
            b = b.link

    def _cheap(self, i: Ins) -> bool:
        if kbase(i.cls) != 0:
            return False
        return _CHEAP[i.op]

    def _sinkref(self, fn: Fn, b: Blk, r0: Ref, sunk: dict[int, Ref], is_addr: bool = False) -> Ref:
        if ref_type(r0) != RTMP or ref_val(r0) == 0:
            return r0
        prev = sunk.get(ref_val(r0))
        if prev is not None:
            return prev
        t = fn.tmp[ref_val(r0)]
        if t.def_ is None or t.bid == b.id or pinned(t.def_) or not self._cheap(t.def_):
            return r0
        if b.loop > fn.rpo[t.bid].loop and not (is_addr and t.def_.op in (O.add, O.sub, O.shl)):
            return r0

        # Sink only the leaf op (not recursive operand trees, which duplicated code) and share within block b.
        i = t.def_.copy()
        r = new_tmp(self._ctx, 'snk', t.cls, fn)
        i.to = r
        fn.tmp[ref_val(r)].gcmbid = b.id
        emiti(self._ctx, i)
        sunk[ref_val(r0)] = r
        return r

    def _sink(self, fn: Fn) -> bool:
        """Redistribute trivial ops to point of use. Requires RPO and definition locations, breaks use counts."""

        sinkref = self._sinkref
        b = fn.start
        while b is not None:
            sunk: dict[int, Ref] = {}
            for i in b.ins:
                m = _ADDRARG[i.op]
                if m == 0:
                    i.arg0 = sinkref(fn, b, i.arg0, sunk, True)
                elif m == 1:
                    i.arg1 = sinkref(fn, b, i.arg1, sunk, True)

            b.jmp.arg = sinkref(fn, b, b.jmp.arg, sunk, False)
            b = b.link

        if self._ctx.curi == 0:
            return False
        self._addgcmins(fn, self._ctx.get_ins())
        return True

    def _dce_after_sink(self, fn: Fn) -> bool:
        """Remove unpinned instructions left unused after sinking so they never enter spilling."""

        changed = False
        nuse = [t.nuse for t in fn.tmp]
        for b in reversed(fn.rpo[:fn.nblk]):
            for i in reversed(b.ins):
                if i.op == _ONOP or pinned(i):
                    continue
                to = i.to
                if ref_type(to) == RTMP and ref_val(to) != 0 and nuse[ref_val(to)] == 0:
                    a0 = i.arg0
                    if ref_type(a0) == RTMP and ref_val(a0) != 0:
                        nuse[ref_val(a0)] -= 1
                    a1 = i.arg1
                    if ref_type(a1) == RTMP and ref_val(a1) != 0:
                        nuse[ref_val(a1)] -= 1

                    nopify(i)
                    changed = True

        return changed

    def gcm(self, fn: Fn) -> bool:
        """Requires use dom; maintains rpo pred dom; breaks use."""

        fill_depth(fn)
        fill_loop(fn)

        for t in fn.tmp:
            t.visit = 0
            t.gcmbid = NOBID

        for bid in range(fn.nblk):
            self._earlyblk(fn, bid)
        pruned = False
        for bid in range(fn.nblk):
            if self._lateblk(fn, bid):
                pruned = True

        moved = self._gcmmove(fn)
        self._ctx.curi = 0
        sunk = self._sink(fn)
        dced = False
        if sunk:
            count_use(fn)
            dced = self._dce_after_sink(fn)

        changed = moved or pruned or sunk or dced
        if changed:
            self._schedblk(fn)
        else:
            # No instructions moved or were inserted: SSA order is already valid; only strip any leftover nops.
            b = fn.start
            while b is not None:
                ins = b.ins
                if any(i.op == _ONOP for i in ins):
                    ins = [i for i in ins if i.op != _ONOP]
                    for idx, i in enumerate(ins):
                        i.iid = idx
                    b.ins = ins
                b = b.link

        if self._ctx.debug['G']:
            sys.stderr.write('\n> After GCM:\n')
            dump.print_fn(self._ctx, fn, sys.stderr)

        return changed


def gcm(ctx: Context, fn: Fn) -> bool:
    return _Gcm(ctx).gcm(fn)
