"""
Use-list filling and SSA construction — the translation of qbe's ``ssa.c``.

``fill_use`` also stamps each instruction's per-block index into ``Ins.iid``, this port's stand-in for C pointer
order between instructions of one block (used by ssacheck, mem.coalesce, and gcm).
"""
import dataclasses as dc
import sys

from . import parse
from .cfg import dom
from .cfg import fill_dom
from .cfg import fill_fron
from .cfg import iter_blks
from .cfg import sdom
from .check import check
from .check import die
from .check import err
from .check import nn
from .live import fill_live
from .ops import O
from .ops import is_ext
from .ops import is_load
from .ops import is_parbh
from .types import KW
from .types import KX
from .types import RTMP
from .types import TMP
from .types import TMP0
from .types import UINS
from .types import UJMP
from .types import UNDEF
from .types import UPHI
from .types import WFULL
from .types import WSB
from .types import WSW
from .types import WUB
from .types import WUW
from .types import Blk
from .types import BSet
from .types import Fn
from .types import Ins
from .types import Phi
from .types import R
from .types import Ref
from .types import Tmp
from .types import Use
from .types import req
from .types import rtype
from .util import Context
from .util import clsmerge
from .util import is_cmp
from .util import new_tmp
from .util import phicls


##


def add_use(
        tmp: Tmp,
        ty: int,
        b: Blk,
        *,
        ins: Ins | None = None,
        phi: Phi | None = None,
) -> None:
    if tmp.use is None:
        return
    n = tmp.nuse
    tmp.nuse += 1
    u = Use(ty, b.id)
    if ty == UPHI:
        u.u_phi = nn(phi)
    elif ty == UINS:
        u.u_ins = nn(ins)
    elif ty == UJMP:
        pass
    else:
        die('unreachable')
    if n < len(tmp.use):
        tmp.use[n] = u
    else:
        if n != len(tmp.use):
            check(False)
        tmp.use.append(u)


def fill_use(fn: Fn) -> None:
    """Fill usage, width, phi, and class information; must not change .visit fields."""

    tmp = fn.tmp
    for t in range(TMP0, fn.ntmp):
        tmp[t].def_ = None
        tmp[t].bid = -1
        tmp[t].ndef = 0
        tmp[t].nuse = 0
        tmp[t].cls = 0
        tmp[t].phi = 0
        tmp[t].width = WFULL
        tmp[t].use = []
    for b in iter_blks(fn):
        p = b.phi
        while p is not None:
            if p.to.type != RTMP or p.to.val == 0:  # check(rtype(p.to) == RTMP)
                check(False)
            tp = p.to.val
            tmp[tp].bid = b.id
            tmp[tp].ndef += 1
            tmp[tp].cls = p.cls
            tp = phicls(tp, fn.tmp)
            for a in range(p.narg):
                pa = p.arg[a]
                if pa.type == RTMP and pa.val != 0:  # rtype(pa) == RTMP
                    t = pa.val
                    add_use(tmp[t], UPHI, b, phi=p)
                    t = phicls(t, fn.tmp)
                    if t != tp:
                        tmp[t].phi = tp
            p = p.link
        for idx in range(b.nins):
            i = b.ins[idx]
            i.iid = idx
            if i.to.type != RTMP or i.to.val != 0:  # not req(i.to, R)
                if i.to.type != RTMP:  # check(rtype(i.to) == RTMP): val != 0 already
                    check(False)
                w = WFULL
                if is_parbh(i.op):
                    w = WSB + (i.op - O.parsb)
                if is_load(i.op) and i.op != O.load:
                    w = WSB + (i.op - O.loadsb)
                if is_ext(i.op):
                    w = WSB + (i.op - O.extsb)
                if is_cmp(i.op)[0]:
                    w = WUB
                if w in (WSW, WUW) and i.cls == KW:
                    w = WFULL
                t = i.to.val
                tmp[t].width = w
                tmp[t].def_ = i
                tmp[t].bid = b.id
                tmp[t].ndef += 1
                tmp[t].cls = i.cls
            for m in range(2):
                am = i.arg[m]
                if am.type == RTMP and am.val != 0:  # rtype(am) == RTMP
                    add_use(tmp[am.val], UINS, b, ins=i)
        ja = b.jmp.arg
        if ja.type == RTMP and ja.val != 0:
            add_use(tmp[ja.val], UJMP, b)


def _refindex(ctx: Context, t: int, fn: Fn) -> Ref:
    return new_tmp(ctx, fn.tmp[t].name, fn.tmp[t].cls, fn)


def _phiins(ctx: Context, fn: Fn) -> None:
    ssa_input = ctx.options['ssa_input']
    u = BSet(fn.nblk)
    defs = BSet(fn.nblk)
    nt = fn.ntmp
    for t in range(TMP0, nt):
        fn.tmp[t].visit = 0
        if fn.tmp[t].phi != 0:
            continue
        if fn.tmp[t].ndef == 1:
            ok = True
            defb = fn.tmp[t].bid
            use = nn(fn.tmp[t].use)
            for n in range(fn.tmp[t].nuse):
                ok = ok and use[n].bid == defb
            if ok or defb == nn(fn.start).id:
                continue
            # paal extension (opt-in, util.options['ssa_input']): a single definition whose block dominates every use is
            # already SSA - no phi can be needed (the temp cannot be live into any block of its def's dominance
            # frontier). Upstream only recognizes the same-block and start-block cases and otherwise rescans the whole
            # function for this temp, which makes SSA construction quadratic on input that is already SSA.
            if ssa_input and all(
                    use[n].type != UPHI and dom(fn.rpo[defb], fn.rpo[use[n].bid])
                    for n in range(fn.tmp[t].nuse)
            ):
                continue
        u.zero()
        k = KX
        stk: list[Blk] = []
        for b in iter_blks(fn):
            b.visit = 0
            r = R
            for i in b.ins:
                if not req(r, R):
                    if req(i.arg[0], TMP(t)):
                        i.arg[0] = r
                    if req(i.arg[1], TMP(t)):
                        i.arg[1] = r
                if req(i.to, TMP(t)):
                    if not b.out.has(t):
                        r = _refindex(ctx, t, fn)
                        i.to = r
                    else:
                        if not u.has(b.id):
                            u.set(b.id)
                            stk.append(b)
                        k, bad = clsmerge(k, i.cls)
                        if bad:
                            die('invalid input')
            if not req(r, R) and req(b.jmp.arg, TMP(t)):
                b.jmp.arg = r
        defs.copy(u)
        while stk:
            fn.tmp[t].visit = t
            b = stk.pop()
            u.clr(b.id)
            for n in range(b.nfron):
                a = b.fron[n]
                a.visit += 1
                if a.visit == 1:
                    if a.in_.has(t):
                        p = Phi(cls=k, to=TMP(t), link=a.phi)
                        a.phi = p
                        if not defs.has(a.id) and not u.has(a.id):
                            u.set(a.id)
                            stk.append(a)


@dc.dataclass(slots=True)
class _Name:
    r: Ref
    b: Blk
    up: _Name | None = None


def _rendef(ctx: Context, r: Ref, b: Blk, stk: list[_Name | None], fn: Fn) -> Ref:
    t = r.val
    if req(r, R) or not fn.tmp[t].visit:
        return r
    r1 = _refindex(ctx, t, fn)
    fn.tmp[r1.val].visit = t
    stk[t] = _Name(r1, b, stk[t])
    return r1


def _getstk(t: int, b: Blk, stk: list[_Name | None]) -> Ref:
    n = stk[t]
    while n is not None and not dom(n.b, b):
        n = n.up
    stk[t] = n
    if n is None:
        # uh, oh, warn
        return UNDEF
    return n.r


def _renblk(ctx: Context, b: Blk, stk: list[_Name | None], fn: Fn) -> None:
    p = b.phi
    while p is not None:
        p.to = _rendef(ctx, p.to, b, stk, fn)
        p = p.link
    for i in b.ins:
        for m in range(2):
            t = i.arg[m].val
            if rtype(i.arg[m]) == RTMP and fn.tmp[t].visit:
                i.arg[m] = _getstk(t, b, stk)
        i.to = _rendef(ctx, i.to, b, stk, fn)
    t = b.jmp.arg.val
    if rtype(b.jmp.arg) == RTMP and fn.tmp[t].visit:
        b.jmp.arg = _getstk(t, b, stk)
    succ = [b.s1, None if b.s2 is b.s1 else b.s2]
    for s in succ:
        if s is None:
            break
        p = s.phi
        while p is not None:
            t = p.to.val
            t = fn.tmp[t].visit
            if t:
                p.arg.append(_getstk(t, b, stk))
                p.blk.append(b)
            p = p.link
    s1 = b.dom
    while s1 is not None:
        _renblk(ctx, s1, stk, fn)
        s1 = s1.dlink


def ssa(ctx: Context, fn: Fn) -> None:
    """Require rpo and use."""

    nt = fn.ntmp
    stk: list[_Name | None] = [None] * nt
    d = ctx.debug['L']
    ctx.debug['L'] = False
    fill_dom(fn)
    if ctx.debug['N']:
        sys.stderr.write('\n> Dominators:\n')
        for b1 in iter_blks(fn):
            if b1.dom is None:
                continue
            sys.stderr.write(f'{b1.name:>10}:')
            db: Blk | None = b1.dom
            while db is not None:
                sys.stderr.write(f' {db.name}')
                db = db.dlink
            sys.stderr.write('\n')
    fill_fron(fn)
    fill_live(ctx, fn)
    _phiins(ctx, fn)
    _renblk(ctx, nn(fn.start), stk, fn)
    ctx.debug['L'] = d
    if ctx.debug['N']:
        sys.stderr.write('\n> After SSA construction:\n')
        parse.print_fn(ctx, fn, sys.stderr)


def _phicheck(p: Phi, b: Blk, t: Ref) -> bool:
    for n in range(p.narg):
        if req(p.arg[n], t):
            b1 = p.blk[n]
            if b1 is not b and not sdom(b, b1):
                return True
    return False


def ssacheck(ctx: Context, fn: Fn) -> None:
    """Require use and ssa."""

    for tv in range(TMP0, fn.ntmp):
        t = fn.tmp[tv]
        if t.ndef > 1:
            err(ctx, f'ssa temporary %{t.name} defined more than once')
        if t.nuse > 0 and t.ndef == 0:
            bu = fn.rpo[nn(t.use)[0].bid]
            _ssa_err(ctx, t, bu)
    for b in iter_blks(fn):
        p = b.phi
        while p is not None:
            r = p.to
            t = fn.tmp[r.val]
            for un in range(t.nuse):
                u = nn(t.use)[un]
                bu = fn.rpo[u.bid]
                if u.type == UPHI:
                    if _phicheck(nn(u.u_phi), b, r):
                        _ssa_err(ctx, t, bu)
                else:
                    if bu is not b and not sdom(b, bu):
                        _ssa_err(ctx, t, bu)
            p = p.link
        for i in b.ins:
            if rtype(i.to) != RTMP:
                continue
            r = i.to
            t = fn.tmp[r.val]
            for un in range(t.nuse):
                u = nn(t.use)[un]
                bu = fn.rpo[u.bid]
                if u.type == UPHI:
                    if _phicheck(nn(u.u_phi), b, r):
                        _ssa_err(ctx, t, bu)
                else:
                    if bu is b:
                        if u.type == UINS and nn(u.u_ins).iid <= i.iid:
                            _ssa_err(ctx, t, bu)
                    else:
                        if not sdom(b, bu):
                            _ssa_err(ctx, t, bu)


def _ssa_err(ctx: Context, t: Tmp, bu: Blk) -> None:
    if t.visit:
        die(f'%{t.name} violates ssa invariant')
    else:
        err(ctx, f'ssa temporary %{t.name} is used undefined in @{bu.name}')
