"""
Load elimination — the translation of qbe's ``load.c``.

For each load, ``_def`` walks backward through stores/loads/blits (and recursively across the CFG, creating phis)
trying to reassemble the loaded slice from known values, shifting/masking/casting partial overlaps together. New
instructions and phis are accumulated in an insertion log and spliced into the blocks at the end. A failed
reassembly rolls back the speculative temps and log entries (C truncates ntmp/nlog the same way).
"""
import dataclasses as dc
import sys
import typing as ta

from .alias import alias
from .alias import escapes
from .bits import MASK64
from .cfg import dom
from .cfg import iter_blks
from .check import check
from .check import die
from .check import nn
from .ops import O
from .ops import is_load
from .ops import is_store
from .types import ACON
from .types import AESC
from .types import ALOC
from .types import ASYM
from .types import AUNK
from .types import CADDR
from .types import KD
from .types import KL
from .types import KS
from .types import KW
from .types import MAY_ALIAS
from .types import MUST_ALIAS
from .types import NO_ALIAS
from .types import RCON
from .types import RINT
from .types import RTMP
from .types import TMP
from .types import Blk
from .types import Con
from .types import Fn
from .types import Ins
from .types import Phi
from .types import R
from .types import Ref
from .types import Sym
from .types import kwide
from .types import req
from .types import rsval
from .types import rtype
from .util import Context
from .util import get_con
from .util import new_con
from .util import new_tmp


##


LROOT = 0  # right above the original load
LLOAD = 1  # inserting a load is allowed
LNOLOAD = 2  # only scalar operations allowed


def _mask(w: int) -> int:
    # MASK(w) must work when w==8 (BIT(63)*2-1 wraps in C)
    return ((1 << (8 * w - 1)) * 2 - 1) & MASK64


@dc.dataclass(slots=True)
class _Loc:
    type: int = LROOT
    off: int = 0
    blk: Blk | None = None


@dc.dataclass(slots=True)
class _Slice:
    ref: Ref = R
    off: int = 0
    sz: int = 0
    cls: int = 0  # load class


@dc.dataclass(slots=True)
class _Insert:
    isphi: bool = False
    num: int = 0
    bid: int = 0
    off: int = 0
    ins: Ins | None = None
    phi_m: _Slice | None = None
    phi_p: Phi | None = None


def loadsz(l: Ins) -> int:
    if l.op in (O.loadsb, O.loadub):
        return 1
    if l.op in (O.loadsh, O.loaduh):
        return 2
    if l.op in (O.loadsw, O.loaduw):
        return 4
    if l.op == O.load:
        return 8 if kwide(l.cls) else 4
    return die('unreachable')


def storesz(s: Ins) -> int:
    if s.op == O.storeb:
        return 1
    if s.op == O.storeh:
        return 2
    if s.op in (O.storew, O.stores):
        return 4
    if s.op in (O.storel, O.stored):
        return 8
    return die('unreachable')


_LD_BY_SZ: ta.Mapping[int, int] = {
    1: O.loadub,
    2: O.loaduh,
    4: O.loaduw,
    8: O.load,
}


class _LoadOpt:
    def __init__(self, ctx: Context) -> None:
        super().__init__()

        self._ctx = ctx

        self._curf: Fn = Fn()
        self._inum: int = 0  # current insertion number
        self._ilog: list[_Insert] = []  # global insertion log

    def _iins(self, cls: int, op: int, a0: Ref, a1: Ref, l: _Loc) -> Ref:
        ist = _Insert(
            isphi=False,
            num=self._inum,
            bid=nn(l.blk).id,
            off=l.off,
            ins=Ins(op, cls, R, [a0, a1]),
        )
        self._inum += 1
        self._ilog.append(ist)
        to = new_tmp(self._ctx, 'ld', cls, self._curf)
        nn(ist.ins).to = to
        return to

    def _cast(self, r: Ref, cls: int, l: _Loc) -> Ref:
        if rtype(r) == RCON:
            return r
        check(rtype(r) == RTMP)
        cls0 = self._curf.tmp[r.val].cls
        if cls0 == cls or (cls == KW and cls0 == KL):
            return r
        if kwide(cls0) < kwide(cls):
            if cls0 == KS:
                r = self._iins(KW, O.cast, r, R, l)
            r = self._iins(KL, O.extuw, r, R, l)
            if cls == KD:
                r = self._iins(KD, O.cast, r, R, l)
        else:
            if cls0 == KD and cls != KL:
                r = self._iins(KL, O.cast, r, R, l)
            if cls0 != KD or cls != KW:
                r = self._iins(cls, O.cast, r, R, l)
        return r

    def _maskref(self, cls: int, r: Ref, msk: int, l: _Loc) -> Ref:
        r = self._cast(r, cls, l)
        return self._iins(cls, O.and_, r, get_con(msk, self._curf), l)

    def _load(self, sl: _Slice, msk: int, l: _Loc) -> Ref:
        ld = _LD_BY_SZ[sl.sz]
        all_ = msk == _mask(sl.sz)
        if all_:
            cls = sl.cls
        else:
            cls = KL if sl.sz > 4 else KW
        r = sl.ref
        # sl.ref might not be live here, but its alias base ref will be (see _killsl() below)
        if rtype(r) == RTMP:
            a = self._curf.tmp[r.val].alias
            if a.type in (ALOC, AESC, AUNK):
                r = TMP(a.base)
                if a.offset:
                    r1 = get_con(a.offset, self._curf)
                    r = self._iins(KL, O.add, r, r1, l)
            elif a.type in (ACON, ASYM):
                c = Con(type=CADDR, sym=Sym(a.sym.type, a.sym.id), bits=a.offset)
                r = new_con(c, self._curf)
            else:
                die('unreachable')
        r = self._iins(cls, ld, r, R, l)
        if not all_:
            r = self._maskref(cls, r, msk, l)
        return r

    def _rebase(self, sl: _Slice) -> None:
        if rtype(sl.ref) != RTMP:
            return
        a = self._curf.tmp[sl.ref.val].alias
        if -0x8000 <= a.offset <= 0x7FFF and a.type in (ALOC, AESC, AUNK):
            sl.ref = TMP(a.base)
            sl.off = a.offset

    def _killsl(self, r: Ref, sl: _Slice) -> bool:
        if rtype(sl.ref) != RTMP:
            return False
        a = self._curf.tmp[sl.ref.val].alias
        if a.type in (ALOC, AESC, AUNK):
            return req(TMP(a.base), r)
        if a.type in (ACON, ASYM):
            return False
        return die('unreachable')

    def _def(self, sl: _Slice, msk: int, b: Blk, iidx: int | None, il: _Loc) -> Ref:  # noqa: C901
        """
        Returns a ref containing the contents of the slice passed as argument; all the bits set to 0 in the mask
        argument are zeroed in the result. The returned ref has an integer class when the mask does not cover all the
        bits of the slice, otherwise it has class sl.cls. Returns R on failure.
        """

        # invariants:
        # -1- b dominates il.blk; so we can use temporaries of b in il.blk
        # -2- if il.type != LNoLoad, then il.blk postdominates the original load; so it is safe to load in il.blk
        # -3- if il.type != LNoLoad, then b postdominates il.blk (and by 2, the original load)
        check(dom(b, nn(il.blk)))
        oldl = len(self._ilog)
        oldt = self._curf.ntmp

        def bail() -> Ref:
            del self._curf.tmp[oldt:]
            del self._ilog[oldl:]
            if il.type != LLOAD:
                return R
            return self._load(sl, msk, il)

        if iidx is None:
            iidx = b.nins
        cls = KL if sl.sz > 4 else KW
        msks = _mask(sl.sz)

        i = iidx
        while i > 0:
            i -= 1
            ins = b.ins[i]
            if self._killsl(ins.to, sl) or (ins.op == O.call and escapes(sl.ref, self._curf)):
                return bail()
            ld = is_load(ins.op)
            r = R
            if ld:
                sz = loadsz(ins)
                r1 = ins.arg[0]
                r = ins.to
            elif is_store(ins.op):
                sz = storesz(ins)
                r1 = ins.arg[1]
                r = ins.arg[0]
            elif ins.op == O.blit1:
                check(rtype(ins.arg[0]) == RINT)
                sz = abs(rsval(ins.arg[0]))
                check(i > 0)
                i -= 1
                ins = b.ins[i]
                check(ins.op == O.blit0)
                r1 = ins.arg[1]
            else:
                continue
            res, off = alias(sl.ref, sl.off, sl.sz, r1, sz, self._curf)
            if res == MUST_ALIAS:
                sl1 = _Slice(sl.ref, sl.off, sl.sz, sl.cls)
                if ins.op == O.blit0:
                    sl1.ref = ins.arg[0]
                    if off >= 0:
                        check(off < sz)
                        sl1.off = off
                        sz -= off
                        off = 0
                    else:
                        sl1.off = 0
                        sl1.sz += off
                    if sz > sl1.sz:
                        sz = sl1.sz
                    check(sz <= 8)
                    sl1.sz = sz
                if off < 0:
                    off = -off
                    msk1 = (_mask(sz) << (8 * off)) & MASK64 & msks
                    op = O.shl
                else:
                    msk1 = (_mask(sz) >> (8 * off)) & msks
                    op = O.shr
                if (msk1 & msk) == 0:
                    continue
                if ins.op == O.blit0:
                    r = self._def(sl1, _mask(sz), b, i, il)
                    if req(r, R):
                        return bail()
                if off:
                    cls1 = cls
                    if op == O.shr and off + sl.sz > 4:
                        cls1 = KL
                    r = self._cast(r, cls1, il)
                    r1 = get_con(8 * off, self._curf)
                    r = self._iins(cls1, op, r, r1, il)
                if (msk1 & msk) != msk1 or off + sz < sl.sz:
                    r = self._maskref(cls, r, msk1 & msk, il)
                if (msk & (msk1 ^ MASK64)) != 0:
                    r1 = self._def(sl, msk & (msk1 ^ MASK64), b, i, il)
                    if req(r1, R):
                        return bail()
                    r = self._iins(cls, O.or_, r, r1, il)
                if msk == msks:
                    r = self._cast(r, sl.cls, il)
                return r
            if res == MAY_ALIAS:
                if ld:
                    continue
                return bail()
            check(res == NO_ALIAS)

        for ist in self._ilog:
            if (
                    ist.isphi
                    and ist.bid == b.id
                    and req(nn(ist.phi_m).ref, sl.ref)
                    and nn(ist.phi_m).off == sl.off
                    and nn(ist.phi_m).sz == sl.sz
            ):
                r = nn(ist.phi_p).to
                if msk != msks:
                    r = self._maskref(cls, r, msk, il)
                else:
                    r = self._cast(r, sl.cls, il)
                return r

        p = b.phi
        while p is not None:
            if self._killsl(p.to, sl):
                # scanning predecessors in that case would be unsafe
                return bail()
            p = p.link

        if b.npred == 0:
            return bail()
        if b.npred == 1:
            bp = b.pred[0]
            check(bp.loop >= nn(il.blk).loop)
            l = _Loc(il.type, il.off, il.blk)
            if bp.s2 is not None:
                l.type = LNOLOAD
            r1 = self._def(sl, msk, bp, None, l)
            if req(r1, R):
                return bail()
            return r1

        r = new_tmp(self._ctx, 'ld', sl.cls, self._curf)
        p = Phi(to=r, cls=sl.cls)
        ist = _Insert(
            isphi=True,
            bid=b.id,
            phi_m=_Slice(sl.ref, sl.off, sl.sz, sl.cls),
            phi_p=p,
        )
        self._ilog.append(ist)
        for np in range(b.npred):
            bp = b.pred[np]
            if bp.s2 is None and il.type != LNOLOAD and bp.loop < nn(il.blk).loop:
                ltype = LLOAD
            else:
                ltype = LNOLOAD
            l = _Loc(ltype, bp.nins, bp)
            r1 = self._def(sl, msks, bp, None, l)
            if req(r1, R):
                return bail()
            p.arg.append(r1)
            p.blk.append(bp)
            # XXX - multiplicity in predecessors!!!
        if msk != msks:
            r = self._maskref(cls, r, msk, il)
        return r

    def load_opt(self, fn: Fn) -> None:
        """Require rpo ssa alias."""

        self._curf = fn
        self._ilog.clear()
        self._inum = 0
        for b in iter_blks(fn):
            for n in range(b.nins):
                i = b.ins[n]
                if not is_load(i.op):
                    continue
                sz = loadsz(i)
                sl = _Slice(i.arg[0], 0, sz, i.cls)
                l = _Loc(LROOT, n, b)
                self._rebase(sl)
                i.arg[1] = self._def(sl, _mask(sz), b, n, l)

        # like C's qsort: phis of one block compare equal and keep insertion order (stable sort)
        self._ilog.sort(key=lambda ist: (ist.bid, 0, 0, 0) if ist.isphi else (ist.bid, 1, ist.off, ist.num))

        li = 0
        nlog = len(self._ilog)
        for n in range(fn.nblk):
            b = fn.rpo[n]
            while li < nlog and self._ilog[li].bid == n and self._ilog[li].isphi:
                p = nn(self._ilog[li].phi_p)
                p.link = b.phi
                b.phi = p
                li += 1
            ib: list[Ins] = []
            ni = 0
            while True:
                if li < nlog and self._ilog[li].bid == n and not self._ilog[li].isphi and self._ilog[li].off == ni:
                    i = nn(self._ilog[li].ins)
                    li += 1
                else:
                    if ni == b.nins:
                        break
                    i = b.ins[ni]
                    ni += 1
                    if is_load(i.op) and not req(i.arg[1], R):
                        ext = O.extsb + (i.op - O.loadsb)
                        if i.op in (O.loadsb, O.loadub, O.loadsh, O.loaduh):
                            i.op = ext
                        elif i.op in (O.loadsw, O.loaduw) and i.cls == KL:
                            i.op = ext
                        else:
                            check(i.op in (O.loadsw, O.loaduw, O.load))
                            i.op = O.copy
                        i.arg[0] = i.arg[1]
                        i.arg[1] = R
                ib.append(i.copy())
            b.ins = ib
        self._ilog.clear()
        if self._ctx.debug['M']:
            from . import parse  # deferred to avoid import cycle headaches

            sys.stderr.write('\n> After load elimination:\n')
            parse.print_fn(self._ctx, fn, sys.stderr)


def load_opt(ctx: Context, fn: Fn) -> None:
    _LoadOpt(ctx).load_opt(fn)
