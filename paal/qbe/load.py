"""
Load elimination — the translation of qbe's ``load.c``.

For each load, ``_def`` walks backward through stores/loads/blits (and recursively across the CFG, creating phis)
trying to reassemble the loaded slice from known values, shifting/masking/casting partial overlaps together. New
instructions and phis are accumulated in an insertion log and spliced into the blocks at the end. A failed
reassembly rolls back the speculative temps and log entries (C truncates ntmp/nlog the same way).
"""
import sys
import typing as ta

from ..utils import dataclasses as dc
from . import dump
from .alias import STORESZ
from .alias import alias
from .alias import escapes
from .bits import MASK64
from .cfg import new_phi
from .check import check
from .check import die
from .check import nn
from .ops import NOP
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
from .types import kwide
from .types import ref_type
from .types import ref_val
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
    blk: Blk | None = dc.field(default=None) | dc.field_options(repr_fn='short')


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
    ins: Ins | None = dc.field(default=None) | dc.field_options(repr_fn='or_none')
    phi_m: _Slice | None = dc.field(default=None) | dc.field_options(repr_fn='or_none')
    phi_p: Phi | None = dc.field(default=None) | dc.field_options(repr_fn='short')


# the bytes a load reads, per op (0: not a load); -1 for `load`, whose class says
_LOAD_SIZES: ta.Mapping[int, int] = frozendict({
    O.loadsb: 1,
    O.loadub: 1,
    O.loadsh: 2,
    O.loaduh: 2,
    O.loadsw: 4,
    O.loaduw: 4,
    O.load: -1,
})
_LOADSZ: ta.Sequence[int] = tuple(_LOAD_SIZES.get(op, 0) for op in range(NOP))


def loadsz(l: Ins) -> int:
    sz = _LOADSZ[l.op]
    if sz > 0:
        return sz
    if sz:
        return 8 if kwide(l.cls) else 4
    return die('unreachable')


def storesz(s: Ins) -> int:
    sz = STORESZ[s.op]
    if not sz:
        die('unreachable')
    return sz


_LD_BY_SZ: ta.Mapping[int, int] = frozendict({
    1: O.loadub,
    2: O.loaduh,
    4: O.loaduw,
    8: O.load,
})


# What a backward scan for a slice's contents sees in an instruction, per op.
_MXXX = 0  # nothing: it neither reads nor writes memory
_MLOAD = 1
_MSTORE = 2
_MBLIT1 = 3
_MBARRIER = 4
_MEMKIND: ta.Sequence[int] = tuple(
    _MLOAD if is_load(op) else
    _MSTORE if is_store(op) else
    _MBLIT1 if op == O.blit1 else
    _MBARRIER if op in (
        O.call,
        O.coldmap,
        O.ldarl,
        O.stlrl,
        O.stlrb,
        O.casb,
    ) else
    _MXXX
    for op in range(NOP)
)

_NOT_YET = -2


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
            ins=Ins(op, cls, R, a0, a1),
        )
        self._inum += 1
        self._ilog.append(ist)
        to = new_tmp(self._ctx, 'ld', cls, self._curf)
        nn(ist.ins).to = to
        return to

    def _cast(self, r: Ref, cls: int, l: _Loc) -> Ref:
        if ref_type(r) == RCON:
            return r
        check(rtype(r) == RTMP)
        cls0 = self._curf.tmp[ref_val(r)].cls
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

        # sl.ref might not be live here, but its alias base ref will be (see _killbase() below)
        if rtype(r) == RTMP:
            a = self._curf.tmp[ref_val(r)]
            at = a.alias_type
            if at == ALOC or at == AESC or at == AUNK:  # noqa: SIM109
                r = TMP(a.alias_base)
                if a.alias_offset:
                    r1 = get_con(a.alias_offset, self._curf)
                    r = self._iins(KL, O.add, r, r1, l)

            elif at == ACON or at == ASYM:  # noqa: SIM109
                c = Con(type=CADDR, sym=a.alias_sym, bits=a.alias_offset)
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
        a = self._curf.tmp[ref_val(sl.ref)]
        at = a.alias_type
        if -0x8000 <= a.alias_offset <= 0x7FFF and (at == ALOC or at == AESC or at == AUNK):  # noqa: SIM109
            sl.ref = TMP(a.alias_base)
            sl.off = a.alias_offset

    def _killbase(self, sl: _Slice) -> int:
        """
        qbe killsl(), as the temporary whose definition kills the slice (the base its address is computed from), or -1:
        nothing does.
        """

        if rtype(sl.ref) != RTMP:
            return -1
        a = self._curf.tmp[ref_val(sl.ref)]
        at = a.alias_type
        if at == ALOC or at == AESC or at == AUNK:  # noqa: SIM109
            return a.alias_base
        if at == ACON or at == ASYM:  # noqa: SIM109
            return -1
        return die('unreachable')

    def _bail(self, sl: _Slice, msk: int, il: _Loc, oldl: int, oldt: int) -> Ref:
        del self._curf.tmp[oldt:]
        del self._ilog[oldl:]
        if il.type != LLOAD:
            return R
        return self._load(sl, msk, il)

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
        #
        # (-1- holds by construction - b is il.blk, or was reached from a block that dominates it through that block's
        # only predecessor - so it is not checked: the walk up the dominators would be as long as the search is deep,
        # at every step of it.)
        curf = self._curf
        ilog = self._ilog
        oldl = len(ilog)
        oldt = len(curf.tmp)

        bins = b.ins
        if iidx is None:
            iidx = len(bins)
        cls = KL if sl.sz > 4 else KW
        msks = _mask(sl.sz)
        # the two things asked of every instruction on the way are the same for all of them: found out at the first
        kb = _NOT_YET  # _killbase(sl)
        esc: bool | None = None  # escapes(sl.ref)

        i = iidx
        while i > 0:
            i -= 1
            ins = bins[i]
            op = ins.op
            if kb == _NOT_YET:
                kb = self._killbase(sl)
            to = ins.to
            if ref_val(to) == kb and ref_type(to) == RTMP:
                return self._bail(sl, msk, il, oldl, oldt)
            kind = _MEMKIND[op]
            if kind == _MXXX:
                continue

            if kind == _MBARRIER:
                if esc is None:
                    esc = escapes(sl.ref, curf)
                if esc:
                    return self._bail(sl, msk, il, oldl, oldt)
                continue

            ld = kind == _MLOAD
            r = R
            if ld:
                sz = _LOADSZ[op]
                if sz < 0:
                    sz = 8 if ins.cls & 1 else 4
                r1 = ins.arg0
                r = to

            elif kind == _MSTORE:
                sz = STORESZ[op]
                r1 = ins.arg1
                r = ins.arg0

            else:
                check(rtype(ins.arg0) == RINT)
                sz = abs(rsval(ins.arg0))
                check(i > 0)
                i -= 1
                ins = bins[i]
                check(ins.op == O.blit0)
                r1 = ins.arg1

            res, off = alias(sl.ref, sl.off, sl.sz, r1, sz, curf)
            if res == MUST_ALIAS:
                sl1 = _Slice(sl.ref, sl.off, sl.sz, sl.cls)
                if ins.op == O.blit0:
                    sl1.ref = ins.arg0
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
                        return self._bail(sl, msk, il, oldl, oldt)

                if off:
                    cls1 = cls
                    if op == O.shr and off + sl.sz > 4:
                        cls1 = KL
                    r = self._cast(r, cls1, il)
                    r1 = get_con(8 * off, curf)
                    r = self._iins(cls1, op, r, r1, il)

                # (qbe masks only where `off + sz < sl.sz`: a supplier that begins inside the slice and ends short of
                # its end. One that begins *before* the slice and ends inside it - shifted right - leaves what was
                # above its own bytes in the slice's upper ones just the same: a sign-extending load's sign bits, or
                # whatever the stored temporary had above the bytes stored. So: wherever it does not supply the
                # slice whole.)
                if (msk1 & msk) != msk1 or msk1 != msks:
                    r = self._maskref(cls, r, msk1 & msk, il)

                if (msk & (msk1 ^ MASK64)) != 0:
                    r1 = self._def(sl, msk & (msk1 ^ MASK64), b, i, il)
                    if req(r1, R):
                        return self._bail(sl, msk, il, oldl, oldt)
                    r = self._iins(cls, O.or_, r, r1, il)

                if msk == msks:
                    r = self._cast(r, sl.cls, il)
                return r

            if res == MAY_ALIAS:
                if ld:
                    continue
                return self._bail(sl, msk, il, oldl, oldt)

            check(res == NO_ALIAS)

        for ist in ilog:
            if (
                    ist.isphi and
                    ist.bid == b.id and
                    req(nn(ist.phi_m).ref, sl.ref) and
                    nn(ist.phi_m).off == sl.off and
                    nn(ist.phi_m).sz == sl.sz
            ):
                r = nn(ist.phi_p).to
                if msk != msks:
                    r = self._maskref(cls, r, msk, il)
                else:
                    r = self._cast(r, sl.cls, il)

                return r

        p = b.phi
        while p is not None:
            if kb == _NOT_YET:
                kb = self._killbase(sl)

            if ref_val(p.to) == kb and ref_type(p.to) == RTMP:
                # scanning predecessors in that case would be unsafe
                return self._bail(sl, msk, il, oldl, oldt)

            p = p.link

        if b.npred == 0:
            return self._bail(sl, msk, il, oldl, oldt)

        if b.npred == 1:
            bp = b.pred[0]
            check(bp.loop >= nn(il.blk).loop)
            l = _Loc(il.type, il.off, il.blk)
            if bp.s2 is not None:
                l.type = LNOLOAD
            r1 = self._def(sl, msk, bp, None, l)
            if req(r1, R):
                return self._bail(sl, msk, il, oldl, oldt)
            return r1

        r = new_tmp(self._ctx, 'ld', sl.cls, curf)
        p = new_phi(curf, to=r, cls=sl.cls)
        ist = _Insert(
            isphi=True,
            bid=b.id,
            phi_m=_Slice(sl.ref, sl.off, sl.sz, sl.cls),
            phi_p=p,
        )
        ilog.append(ist)
        for np in range(b.npred):
            bp = b.pred[np]
            if bp.s2 is None and il.type != LNOLOAD and bp.loop < nn(il.blk).loop:
                ltype = LLOAD
            else:
                ltype = LNOLOAD

            l = _Loc(ltype, bp.nins, bp)
            r1 = self._def(sl, msks, bp, None, l)
            if req(r1, R):
                return self._bail(sl, msk, il, oldl, oldt)
            p.arg.append(r1)
            p.blk.append(bp)
            # XXX - multiplicity in predecessors!!!

        if msk != msks:
            r = self._maskref(cls, r, msk, il)
        return r

    def load_opt(self, fn: Fn) -> bool:
        """Require rpo ssa alias."""

        self._curf = fn
        ilog = self._ilog
        ilog.clear()
        self._inum = 0
        found: list[Ins] = []  # the loads whose contents were found: their second argument has them
        b = fn.start
        while b is not None:
            for n, i in enumerate(b.ins):
                sz = _LOADSZ[i.op]
                if not sz:
                    continue
                if sz < 0:
                    sz = 8 if i.cls & 1 else 4
                sl = _Slice(i.arg0, 0, sz, i.cls)
                l = _Loc(LROOT, n, b)
                self._rebase(sl)
                i.arg1 = r = self._def(sl, _mask(sz), b, n, l)
                if ref_type(r) != RTMP or ref_val(r) != 0:
                    found.append(i)
            b = b.link

        changed = bool(found or ilog)
        for i in found:
            ext = O.extsb + (i.op - O.loadsb)
            if i.op in (O.loadsb, O.loadub, O.loadsh, O.loaduh):
                i.op = ext

            elif i.op in (O.loadsw, O.loaduw) and i.cls == KL:
                i.op = ext

            else:
                check(i.op in (O.loadsw, O.loaduw, O.load))
                i.op = O.copy

            i.arg0 = i.arg1
            i.arg1 = R

        # like C's qsort: phis of one block compare equal and keep insertion order (stable sort)
        ilog.sort(key=lambda ist: (ist.bid, 0, 0, 0) if ist.isphi else (ist.bid, 1, ist.off, ist.num))

        li = 0
        nlog = len(ilog)
        for n in range(fn.nblk):
            if li >= nlog:
                break
            if ilog[li].bid != n:
                continue  # (nothing goes in this block: it keeps its instructions as they are)
            b = fn.rpo[n]
            while li < nlog and ilog[li].bid == n and ilog[li].isphi:
                p = nn(ilog[li].phi_p)
                p.link = b.phi
                b.phi = p
                li += 1

            bins = b.ins
            nins = len(bins)
            ib: list[Ins] = []
            ni = 0
            while True:
                if li < nlog and ilog[li].bid == n and not ilog[li].isphi and ilog[li].off == ni:
                    ib.append(nn(ilog[li].ins))
                    li += 1
                else:
                    if ni == nins:
                        break
                    ib.append(bins[ni])
                    ni += 1

            b.ins = ib

        ilog.clear()
        if self._ctx.debug['M']:
            sys.stderr.write('\n> After load elimination:\n')
            dump.print_fn(self._ctx, fn, sys.stderr)

        return changed


def load_opt(ctx: Context, fn: Fn) -> bool:
    return _LoadOpt(ctx).load_opt(fn)
