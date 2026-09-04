"""
Spill-cost evaluation and spill-code insertion — the translation of qbe's ``spill.c``.

Walks blocks in reverse rpo keeping the set of temps that must be in registers, evicting the cheapest (loop-weighted)
ones to packed 4/8-byte stack slots when pressure exceeds the target's register counts, inserting reloads/stores.
Replaces in/out liveness with "in registers at block borders" sets.
"""
import sys

from . import util
from .bits import MASK64
from .bits import lo32
from .bits import wrap32
from .cfg import iter_blks
from .cfg import loopiter
from .check import check
from .check import nn
from .live import liveon
from .ops import O
from .types import NINS
from .types import RCALL
from .types import RMEM
from .types import RTMP
from .types import SLOT
from .types import TMP
from .types import TMP0
from .types import Blk
from .types import BSet
from .types import Fn
from .types import Ins
from .types import R
from .types import Ref
from .types import Tmp
from .types import is_reg
from .types import kbase
from .types import kwide
from .types import req
from .types import rtype
from .util import debug
from .util import dumpts
from .util import emit
from .util import emiti
from .util import idup
from .util import phicls


##


def _aggreg(hd: Blk, b: Blk) -> None:
    # aggregate looping information at loop headers
    hd.gen.union(b.gen)
    for k in range(2):
        if b.nlive[k] > hd.nlive[k]:
            hd.nlive[k] = b.nlive[k]


def _tmpuse(r: Ref, use: int, loop: int, fn: Fn) -> None:
    if rtype(r) == RMEM:
        m = fn.mem[r.val]
        _tmpuse(m.base, 1, loop, fn)
        _tmpuse(m.index, 1, loop, fn)
    elif rtype(r) == RTMP and r.val >= TMP0:
        t = fn.tmp[r.val]
        t.nuse += use
        t.ndef += not use
        t.cost = lo32(t.cost + loop)  # cost is a C uint and wraps (deep loop nests overflow it)


def fill_cost(fn: Fn) -> None:
    """Evaluate spill costs of temporaries; this also fills usage information. Requires rpo, preds."""

    loopiter(fn, _aggreg)
    if debug['S']:
        sys.stderr.write('\n> Loop information:\n')
        for b in iter_blks(fn):
            for pb in b.pred:
                if b.id <= pb.id:
                    sys.stderr.write(f'\t{b.name:<10}')
                    sys.stderr.write(f' ({b.nlive[0]: 3d} ')
                    sys.stderr.write(f'{b.nlive[1]: 3d}) ')
                    dumpts(b.gen, fn.tmp, sys.stderr)
                    break
    for tn in range(fn.ntmp):
        t = fn.tmp[tn]
        t.cost = 0xFFFFFFFF if tn < TMP0 else 0
        t.nuse = 0
        t.ndef = 0
    for b in iter_blks(fn):
        p = b.phi
        while p is not None:
            t = fn.tmp[p.to.val]
            _tmpuse(p.to, 0, 0, fn)
            for a in range(p.narg):
                n = p.blk[a].loop
                t.cost = lo32(t.cost + n)
                _tmpuse(p.arg[a], 1, n, fn)
            p = p.link
        n = b.loop
        for i in b.ins:
            _tmpuse(i.to, 0, n, fn)
            _tmpuse(i.arg[0], 1, n, fn)
            _tmpuse(i.arg[1], 1, n, fn)
        _tmpuse(b.jmp.arg, 1, n, fn)
    if debug['S']:
        sys.stderr.write('\n> Spill costs:\n')
        for n in range(TMP0, fn.ntmp):
            # the C prints the uint cost with %d, so it shows up reinterpreted as signed
            sys.stderr.write(f'\t{fn.tmp[n].name:<10} {wrap32(fn.tmp[n].cost)}\n')
        sys.stderr.write('\n')


##

_tmp: list[Tmp] = []  # current temporaries
_locs: int = 0  # stack size used by locals
_slot4: int = 0  # next slot of 4 bytes
_slot8: int = 0  # ditto, 8 bytes
_mask: list[BSet] = [BSet(), BSet()]  # class masks


def _slot(t: int) -> Ref:
    global _slot4, _slot8

    check(t >= TMP0, 'cannot spill register')
    s = _tmp[t].slot
    if s == -1:
        # specific to NAlign == 3; nice logic to pack stack slots on demand, there can be only one hole and
        # slot4 points to it (invariant: slot4 <= slot8)
        if kwide(_tmp[t].cls):
            s = _slot8
            if _slot4 == _slot8:
                _slot4 += 2
            _slot8 += 2
        else:
            s = _slot4
            if _slot4 == _slot8:
                _slot8 += 2
                _slot4 += 1
            else:
                _slot4 = _slot8
        s += _locs
        _tmp[t].slot = s
    return SLOT(s)


def _limit(b: BSet, k: int, f: BSet | None) -> None:
    """
    Restricts b to hold at most k temporaries, preferring those present in f (if given), then those with the
    largest spill cost.
    """

    nt = b.count()
    if nt <= k:
        return
    tarr = []
    for t in b:
        b.clr(t)
        tarr.append(t)
    if nt > 1:
        if f is None:
            tarr.sort(key=lambda t: -_tmp[t].cost)
        else:
            fst = f
            tarr.sort(key=lambda t: (not fst.has(t), -_tmp[t].cost))
    for i in range(min(k, nt)):
        b.set(tarr[i])
    for i in range(max(min(k, nt), 0), nt):
        _slot(tarr[i])


def _limit2(b1: BSet, k1: int, k2: int, f: BSet | None) -> None:
    """
    Spills temporaries to fit the target limits using the same preferences as _limit(); assumes that k1 gprs and
    k2 fprs are currently in use.
    """

    b2 = BSet(len(_tmp))
    b2.copy(b1)
    b1.inter(_mask[0])
    b2.inter(_mask[1])
    _limit(b1, util.T.ngpr - k1, f)
    _limit(b2, util.T.nfpr - k2, f)
    b1.union(b2)


def _sethint(u: BSet, r: int) -> None:
    for t in u.iter_from(TMP0):
        _tmp[phicls(t, _tmp)].hint.m |= r


def _reloads(u: BSet, v: BSet) -> None:
    """Reloads temporaries in u that are not in v from their slots."""

    for t in u.iter_from(TMP0):
        if not v.has(t):
            emit(O.load, _tmp[t].cls, TMP(t), _slot(t), R)


def _store(r: Ref, s: int) -> None:
    if s != -1:
        emit(O.storew + _tmp[r.val].cls, 0, R, r, SLOT(s))


def _regcpy(i: Ins) -> bool:
    return i.op == O.copy and is_reg(i.arg[0])


def _dopm(b: Blk, idx: int, v: BSet) -> int:
    u = BSet(len(_tmp))
    # consecutive copies from registers need to be handled as one large instruction
    #
    # fixme: there is an assumption that calls are always followed by copy instructions here, this might not be
    # true if previous passes change
    i1 = idx + 1
    i = idx + 1
    while True:
        i -= 1
        ins = b.ins[i]
        t = ins.to.val
        if not req(ins.to, R) and v.has(t):
            v.clr(t)
            _store(ins.to, _tmp[t].slot)
        v.set(ins.arg[0].val)
        if not (i != 0 and _regcpy(b.ins[i - 1])):
            break
    u.copy(v)
    t_ = util.T
    if i != 0 and b.ins[i - 1].op == O.call:
        v.t[0] &= MASK64 ^ nn(t_.retregs)(b.ins[i - 1].arg[1], None)
        _limit2(v, t_.nrsave[0], t_.nrsave[1], None)
        r = 0
        for rs in t_.rsave:
            r |= 1 << rs
        v.t[0] |= nn(t_.argregs)(b.ins[i - 1].arg[1], None)
    else:
        _limit2(v, 0, 0, None)
        r = v.t[0]
    _sethint(v, r)
    _reloads(u, v)
    for ip in range(i1 - 1, i - 1, -1):
        emiti(b.ins[ip])
    return i


def _merge(u: BSet, bu: Blk, v: BSet, bv: Blk) -> None:
    if bu.loop <= bv.loop:
        u.union(v)
    else:
        for t in v:
            if _tmp[t].slot == -1:
                u.set(t)


def spill(fn: Fn) -> None:
    """
    Spill code insertion; requires spill costs, rpo, liveness.

    Note: this will replace liveness information (in, out) with temporaries that must be in registers at block
    borders.

    Be careful with: Ocopy instructions to ensure register constraints.
    """

    global _tmp, _locs, _slot4, _slot8

    t_ = util.T
    _tmp = fn.tmp
    ntmp = fn.ntmp
    u = BSet(ntmp)
    v = BSet(ntmp)
    w = BSet(ntmp)
    _mask[0] = BSet(ntmp)
    _mask[1] = BSet(ntmp)
    _locs = fn.slot
    _slot4 = 0
    _slot8 = 0
    for t in range(ntmp):
        k = 0
        if t_.fpr0 <= t < t_.fpr0 + t_.nfpr:
            k = 1
        if t >= TMP0:
            k = kbase(_tmp[t].cls)
        _mask[k].set(t)

    for bn in range(fn.nblk - 1, -1, -1):
        b = fn.rpo[bn]
        # invariant: all blocks with bigger rpo got their in,out updated.

        # 1. find temporaries in registers at the end of the block (put them in v)
        s1 = b.s1
        s2 = b.s2
        hd: Blk | None = None
        if s1 is not None and s1.id <= b.id:
            hd = s1
        if s2 is not None and s2.id <= b.id and (hd is None or s2.id >= hd.id):
            hd = s2
        if hd is not None:
            # back-edge
            v.zero()
            hd.gen.t[0] |= t_.rglob  # don't spill registers
            for k in range(2):
                n = t_.ngpr if k == 0 else t_.nfpr
                u.copy(b.out)
                u.inter(_mask[k])
                w.copy(u)
                u.inter(hd.gen)
                w.diff(hd.gen)
                if u.count() < n:
                    j = w.count()  # live through
                    l = hd.nlive[k]
                    _limit(w, n - (l - j), None)
                    u.union(w)
                else:
                    _limit(u, n, None)
                v.union(u)
        elif s1 is not None:
            # avoid reloading temporaries in the middle of loops
            v.zero()
            liveon(w, b, s1)
            _merge(v, b, w, s1)
            if s2 is not None:
                liveon(u, b, s2)
                _merge(v, b, u, s2)
                w.inter(u)
            _limit2(v, 0, 0, w)
        else:
            v.copy(b.out)
            if rtype(b.jmp.arg) == RCALL:
                v.t[0] |= nn(t_.retregs)(b.jmp.arg, None)
        if rtype(b.jmp.arg) == RTMP:
            t = b.jmp.arg.val
            check(kbase(_tmp[t].cls) == 0)
            v.set(t)
            _limit2(v, 0, 0, None)
            if not v.has(t):
                b.jmp.arg = _slot(t)
        for t in b.out.iter_from(TMP0):
            if not v.has(t):
                _slot(t)
        b.out.copy(v)

        # 2. process the block instructions
        util.curi = NINS
        idx = b.nins
        while idx != 0:
            idx -= 1
            i = b.ins[idx]
            if _regcpy(i):
                idx = _dopm(b, idx, v)
                continue
            w.zero()
            lvarg = [False, False]
            if not req(i.to, R):
                check(rtype(i.to) == RTMP)
                t = i.to.val
                if v.has(t):
                    v.clr(t)
                else:
                    # make sure we have a reg for the result
                    check(t >= TMP0, 'dead reg')
                    v.set(t)
                    w.set(t)
            j = nn(t_.memargs)(i.op)
            for n in range(2):
                if rtype(i.arg[n]) == RMEM:
                    j -= 1
            for n in range(2):
                rt = rtype(i.arg[n])
                if rt == RMEM:
                    m = fn.mem[i.arg[n].val]
                    if rtype(m.base) == RTMP:
                        v.set(m.base.val)
                        w.set(m.base.val)
                    if rtype(m.index) == RTMP:
                        v.set(m.index.val)
                        w.set(m.index.val)
                elif rt == RTMP:
                    t = i.arg[n].val
                    lvarg[n] = v.has(t)
                    v.set(t)
                    if j <= 0:
                        w.set(t)
                    j -= 1
            u.copy(v)
            _limit2(v, 0, 0, w)
            for n in range(2):
                if rtype(i.arg[n]) == RTMP:
                    t = i.arg[n].val
                    if not v.has(t):
                        # do not reload if the argument is dead
                        if not lvarg[n]:
                            u.clr(t)
                        i.arg[n] = _slot(t)
            _reloads(u, v)
            if not req(i.to, R):
                t = i.to.val
                _store(i.to, _tmp[t].slot)
                if t >= TMP0:
                    # in case i.to was a dead temporary
                    v.clr(t)
            emiti(i)
            r = v.t[0]  # Tmp0 is NBit
            if r:
                _sethint(v, r)
        if b is fn.start:
            check(v.t[0] == (t_.rglob | fn.reg))
        else:
            check(v.t[0] == t_.rglob)

        p = b.phi
        while p is not None:
            check(rtype(p.to) == RTMP)
            t = p.to.val
            if v.has(t):
                v.clr(t)
                _store(p.to, _tmp[t].slot)
            elif b.in_.has(t):
                # only if the phi is live
                p.to = _slot(p.to.val)
            p = p.link
        b.in_.copy(v)
        idup(b, util.insb[util.curi:NINS])

    # align the locals to a 16 byte boundary; specific to NAlign == 3
    _slot8 += _slot8 & 3
    fn.slot += _slot8

    if debug['S']:
        sys.stderr.write('\n> Block information:\n')
        for b in iter_blks(fn):
            sys.stderr.write(f'\t{b.name:<10} ({b.loop: 5d}) ')
            dumpts(b.out, fn.tmp, sys.stderr)
        sys.stderr.write('\n> After spilling:\n')
        from . import parse  # deferred to avoid import cycle headaches

        parse.print_fn(fn, sys.stderr)
