"""
Use-list filling and SSA construction — the translation of qbe's ``ssa.c``.

``fill_use`` also stamps each instruction's per-block index into ``Ins.iid``, this port's stand-in for C pointer
order between instructions of one block (used by ssacheck, mem.coalesce, and gcm).
"""
import array
import sys

from ..utils import dataclasses as dc
from ..utils.arena import Arena
from . import dump
from .cfg import dom
from .cfg import dom_spans
from .cfg import fill_dom
from .cfg import fill_fron
from .cfg import new_phi
from .cfg import sdom
from .check import check
from .check import die
from .check import err
from .check import nn
from .live import fill_live
from .ops import NOP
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
        arena: Arena | None = None,
) -> None:
    if tmp.use is None:
        return
    n = tmp.nuse
    tmp.nuse += 1
    u = arena.alloc(Use, ty, b.id) if arena is not None else Use(ty, b.id)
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


def _op_width(op: int) -> int:
    w = WFULL
    if is_parbh(op):
        w = WSB + (op - O.parsb)
    if is_load(op) and op != O.load:
        w = WSB + (op - O.loadsb)
    if is_ext(op):
        w = WSB + (op - O.extsb)
    if is_cmp(op)[0]:
        w = WUB
    return w


# Tmp.width by the op defining the temporary: for a result of any class but Kw, and for one of class Kw - where a word
# is the full width
_WIDTHS = tuple(_op_width(op) for op in range(NOP))
_WIDTHS_KW = tuple(WFULL if w in (WSW, WUW) else w for w in _WIDTHS)


def fill_use(fn: Fn) -> None:
    """Fill usage, width, phi, and class information; must not change .visit fields."""

    tmp = fn.tmp
    ntmp = len(tmp)
    arena = fn.arena

    # Reuse existing `tm.use` lists and `Use` objects in-place across the 5-7 `fill_use` calls per compile to avoid
    # churning thousands of ephemeral lists and `Use` dataclasses per pass. Any excess tail slots are trimmed at the
    # end so `len(tm.use) == tm.nuse` remains invariant.
    empty: list[Use] = []
    uses: list[list[Use]] = [empty] * ntmp
    z = bytes(ntmp * 4)
    lens = array.array('i', z)
    counts = array.array('i', z)
    for t in range(TMP0, ntmp):
        tm = tmp[t]
        tm.def_ = None
        tm.bid = -1
        tm.ndef = 0
        tm.nuse = 0
        tm.cls = 0
        tm.phi = 0
        tm.width = WFULL
        u = tm.use
        if u is None:
            u = []
            tm.use = u
        uses[t] = u
        lens[t] = len(u)

    b = fn.start
    while b is not None:
        bid = b.id
        p = b.phi
        while p is not None:
            to = p.to
            if to.type != RTMP or to.val == 0:  # check(rtype(p.to) == RTMP)
                check(False)
            tp = to.val
            tm = tmp[tp]
            tm.bid = bid
            tm.ndef += 1
            tm.cls = p.cls
            if tm.phi:
                tp = phicls(tp, tmp)

            for pa in p.arg:
                t = pa.val
                if pa.type == RTMP and t != 0:  # rtype(pa) == RTMP
                    if t >= TMP0:
                        c = counts[t]
                        counts[t] = c + 1
                        ut = uses[t]
                        if c < lens[t]:
                            uo = ut[c]
                            uo.type = UPHI
                            uo.bid = bid
                            uo.u_ins = None
                            uo.u_phi = p
                        else:
                            ut.append(arena.alloc(Use, UPHI, bid, None, p))
                    else:
                        add_use(tmp[t], UPHI, b, phi=p, arena=arena)

                    if tmp[t].phi:
                        t = phicls(t, tmp)
                    if t != tp:
                        tmp[t].phi = tp

            p = p.link

        ins = b.ins
        for idx in range(len(ins)):
            i = ins[idx]
            i.iid = idx
            to = i.to
            if to.type != RTMP:  # check(rtype(i.to) == RTMP), for any but the null ref
                check(False)
            t = to.val
            if t != 0:
                tm = tmp[t]
                tm.width = (_WIDTHS_KW if i.cls == KW else _WIDTHS)[i.op]
                tm.def_ = i
                tm.bid = bid
                tm.ndef += 1
                tm.cls = i.cls

            arg = i.arg
            a0 = arg[0]
            if a0.type == RTMP:
                t = a0.val
                if t >= TMP0:
                    c = counts[t]
                    counts[t] = c + 1
                    ut = uses[t]
                    if c < lens[t]:
                        uo = ut[c]
                        uo.type = UINS
                        uo.bid = bid
                        uo.u_ins = i
                        uo.u_phi = None
                    else:
                        ut.append(arena.alloc(Use, UINS, bid, i))

                elif t != 0:  # (0 is the null ref)
                    add_use(tmp[t], UINS, b, ins=i, arena=arena)

            a1 = arg[1]
            if a1.type == RTMP:
                t = a1.val
                if t >= TMP0:
                    c = counts[t]
                    counts[t] = c + 1
                    ut = uses[t]
                    if c < lens[t]:
                        uo = ut[c]
                        uo.type = UINS
                        uo.bid = bid
                        uo.u_ins = i
                        uo.u_phi = None
                    else:
                        ut.append(arena.alloc(Use, UINS, bid, i))

                elif t != 0:
                    add_use(tmp[t], UINS, b, ins=i, arena=arena)

        a = b.jmp.arg
        if a.type == RTMP:
            t = a.val
            if t >= TMP0:
                c = counts[t]
                counts[t] = c + 1
                ut = uses[t]
                if c < lens[t]:
                    uo = ut[c]
                    uo.type = UJMP
                    uo.bid = bid
                    uo.u_ins = None
                    uo.u_phi = None
                else:
                    ut.append(arena.alloc(Use, UJMP, bid))

            elif t != 0:
                add_use(tmp[t], UJMP, b, arena=arena)

        b = b.link

    for t in range(TMP0, ntmp):
        c = counts[t]
        tmp[t].nuse = c
        if c < lens[t]:
            del uses[t][c:]


def _refindex(ctx: Context, t: int, fn: Fn) -> Ref:
    return new_tmp(ctx, fn.tmp[t].name, fn.tmp[t].cls, fn)


def _defblks(fn: Fn) -> dict[int, list[Blk]]:
    """The blocks holding an instruction that defines it, per temporary - in layout order."""

    defblks: dict[int, list[Blk]] = {}
    b = fn.start
    while b is not None:
        for i in b.ins:
            to = i.to
            if to.type == RTMP and to.val >= TMP0:
                bs = defblks.get(to.val)
                if bs is None:
                    defblks[to.val] = [b]

                elif bs[-1] is not b:
                    bs.append(b)
        b = b.link

    return defblks


def _phiins(ctx: Context, fn: Fn) -> None:
    ssa_input = ctx.options['ssa_input']
    tmp = fn.tmp
    rpo = fn.rpo

    # qbe walks every instruction of the function for each temporary that gets this far - and each temporary without a
    # definition does, of which a function can have thousands. The walk zeroes every block's visit count and acts on
    # the blocks defining the temporary. Here those blocks come from an index made at the first walk (a walk changes
    # the definitions of its own temporary only), and from the second walk on the only counts to zero are the ones
    # the walk before raised (`counted`).
    defblks: dict[int, list[Blk]] | None = None
    counted: list[Blk] = []
    u: set[int] = set()  # the ids of the blocks on stk
    for t in range(TMP0, fn.ntmp):
        tm = tmp[t]
        tm.visit = 0
        if tm.phi != 0 or tm.ndef == 0:
            continue

        if tm.ndef == 1:
            defb = tm.bid
            use = tm.use
            if use is None:
                use = nn(use)
            if len(use) != tm.nuse:
                use = [use[n] for n in range(tm.nuse)]

            for us in use:
                if us.bid != defb:
                    break
            else:
                continue

            if defb == nn(fn.start).id:
                continue

            # paal extension (opt-in, util.options['ssa_input']): a single definition whose block dominates every use is
            # already SSA - no phi can be needed (the temp cannot be live into any block of its def's dominance
            # frontier). Upstream only recognizes the same-block and start-block cases and otherwise rescans the whole
            # function for this temp, which makes SSA construction quadratic on input that is already SSA.
            if ssa_input:
                for us in use:
                    if us.type == UPHI or not dom(rpo[defb], rpo[us.bid]):
                        break
                else:
                    continue

        if defblks is None:
            fill_fron(fn)
            fill_live(ctx, fn)
            defblks = _defblks(fn)
            b_clr = fn.start
            while b_clr is not None:
                b_clr.visit = 0
                b_clr = b_clr.link
        else:
            for b in counted:
                b.visit = 0
            counted.clear()

        k = KX
        stk: list[Blk] = []
        for b in defblks.get(t, ()):
            r: Ref | None = None
            for i in b.ins:
                if r is not None:
                    arg = i.arg
                    a = arg[0]
                    if a.type == RTMP and a.val == t:
                        arg[0] = r
                    a = arg[1]
                    if a.type == RTMP and a.val == t:
                        arg[1] = r

                to = i.to
                if to.type == RTMP and to.val == t:
                    if not b.out.has(t):
                        r = _refindex(ctx, t, fn)
                        i.to = r
                    else:
                        if b.id not in u:
                            u.add(b.id)
                            stk.append(b)

                        k, bad = clsmerge(k, i.cls)
                        if bad:
                            die('invalid input')

            if r is not None:
                a = b.jmp.arg
                if a.type == RTMP and a.val == t:
                    b.jmp.arg = r

        defs = frozenset(u)
        while stk:
            tm.visit = t
            b = stk.pop()
            u.discard(b.id)
            for fb in b.fron:
                fb.visit += 1
                if fb.visit == 1:
                    counted.append(fb)
                    if fb.in_.has(t):
                        fb.phi = new_phi(fn, cls=k, to=TMP(t), link=fb.phi)
                        if fb.id not in defs and fb.id not in u:
                            u.add(fb.id)
                            stk.append(fb)


@dc.dataclass(slots=True)
@dc.no_gc(True)
@dc.arena(True)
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
    stk[t] = fn.arena.alloc(_Name, r1, b, stk[t])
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


def _renblk1(ctx: Context, b: Blk, stk: list[_Name | None], fn: Fn) -> None:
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


def _renblk(ctx: Context, b: Blk, stk: list[_Name | None], fn: Fn) -> None:
    # qbe's recursion down the dominator tree, as a loop (cfg._porec says why): each block renamed before the blocks
    # it dominates, those in their order - nothing is undone on the way back up (_getstk looks past the names of
    # blocks that do not dominate), so there is no way back up to keep
    todo = [b]
    while todo:
        b = todo.pop()
        _renblk1(ctx, b, stk, fn)
        at = len(todo)
        s1 = b.dom
        while s1 is not None:
            todo.insert(at, s1)  # (the first of them on top: the next one renamed)
            s1 = s1.dlink


def ssa(ctx: Context, fn: Fn) -> bool:
    """Require rpo and use."""

    nt = fn.ntmp
    stk: list[_Name | None] = [None] * nt
    d = ctx.debug['L']
    ctx.debug['L'] = False
    fill_dom(fn)
    if ctx.debug['N']:
        sys.stderr.write('\n> Dominators:\n')
        b1 = fn.start
        while b1 is not None:
            if b1.dom is not None:
                sys.stderr.write(f'{b1.name:>10}:')
                db: Blk | None = b1.dom
                while db is not None:
                    sys.stderr.write(f' {db.name}')
                    db = db.dlink

                sys.stderr.write('\n')
            b1 = b1.link

    _phiins(ctx, fn)

    # _renblk renames the temporaries _phiins left a visit mark on, and tests every reference in the function to find
    # them: with no mark on any temporary - the usual case for code that came in SSA form - it has nothing to do
    renamed = any(t.visit for t in fn.tmp)
    if renamed:
        _renblk(ctx, nn(fn.start), stk, fn)
    ctx.debug['L'] = d
    if ctx.debug['N']:
        sys.stderr.write('\n> After SSA construction:\n')
        dump.print_fn(ctx, fn, sys.stderr)

    return renamed or fn.ntmp != nt


def _phicheck(p: Phi, b: Blk, t: Ref) -> bool:
    for n in range(p.narg):
        if req(p.arg[n], t):
            b1 = p.blk[n]
            if b1 is not b and not sdom(b, b1):
                return True

    return False


def _usecheck(ctx: Context, fn: Fn, t: Tmp, b: Blk, r: Ref, i: Ins | None) -> None:
    """ssacheck's check of each use of one definition: of r (the temporary t), in b, by the instruction i or a phi."""

    for un in range(t.nuse):
        u = nn(t.use)[un]
        bu = fn.rpo[u.bid]
        if u.type == UPHI:
            if _phicheck(nn(u.u_phi), b, r):
                _ssa_err(ctx, t, bu)

        elif bu is b:
            if i is not None and u.type == UINS and nn(u.u_ins).iid <= i.iid:
                _ssa_err(ctx, t, bu)

        elif not sdom(b, bu):
            _ssa_err(ctx, t, bu)


def ssacheck(ctx: Context, fn: Fn) -> None:
    """Require use and ssa."""

    tmp = fn.tmp
    rpo = fn.rpo
    for t in tmp[TMP0:]:
        if t.ndef > 1:
            err(ctx, f'ssa temporary %{t.name} defined more than once')

        if t.nuse > 0 and t.ndef == 0:
            bu = rpo[nn(t.use)[0].bid]
            _ssa_err(ctx, t, bu)

    # Whether the defining block dominates the block of a use is asked of sdom() in qbe, once per use: a walk up the
    # dominator tree from the use, to the root for what the start block defines. For an instruction's result the
    # question is answered here from a numbering of the tree (dom_spans) - the same checks in the same order, as
    # _usecheck spells them. Where the numbering does not stand for sdom(), _usecheck does the work.
    first, last = dom_spans(fn) or ([], [])
    nrpo = len(first)
    b = fn.start
    while b is not None:
        p = b.phi
        while p is not None:
            r = p.to
            _usecheck(ctx, fn, tmp[r.val], b, r, None)
            p = p.link

        bid = b.id
        numbered = 0 <= bid < nrpo and rpo[bid] is b
        lo = first[bid] if numbered else -1
        hi = last[bid] if numbered else -1
        for i in b.ins:
            r = i.to
            if r.type != RTMP or r.val == 0:  # rtype(i.to) != RTMP
                continue
            t = tmp[r.val]
            use = t.use
            if not numbered or use is None or len(use) != t.nuse:
                _usecheck(ctx, fn, t, b, r, i)
                continue

            iid = i.iid
            for u in use:
                fu = first[u.bid]
                ty = u.type
                if ty == UPHI:
                    if _phicheck(u.u_phi or nn(u.u_phi), b, r):
                        _ssa_err(ctx, t, rpo[u.bid])

                elif fu == lo:  # in b
                    if ty == UINS and (u.u_ins or nn(u.u_ins)).iid <= iid:
                        _ssa_err(ctx, t, rpo[u.bid])

                elif not lo < fu <= hi:
                    _ssa_err(ctx, t, rpo[u.bid])
        b = b.link


def _ssa_err(ctx: Context, t: Tmp, bu: Blk) -> None:
    if t.visit:
        die(f'%{t.name} violates ssa invariant')
    else:
        err(ctx, f'ssa temporary %{t.name} is used undefined in @{bu.name}')
