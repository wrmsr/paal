"""
Liveness analysis — the translation of qbe's ``live.c``.

Backward dataflow to a fixpoint over rpo, filling Blk.in_/out/gen and the per-class max-live counts nlive[2]. The low
bitset word t[0] carries the machine-register liveness (registers are bit indices 0..63), which is where the target's
rglob/retregs/argregs sets are folded in.
"""
import sys

from .bits import MASK64
from .cfg import iter_blks
from .check import check
from .check import nn
from .ops import O
from .types import RCALL
from .types import RMEM
from .types import RTMP
from .types import TMP0
from .types import Blk
from .types import BSet
from .types import Fn
from .types import Phi
from .types import kbase
from .types import rtype
from .util import Context
from .util import dumpts


##


def liveon(v: BSet, b: Blk, s: Blk) -> None:
    v.copy(s.in_)
    p = s.phi
    while p is not None:
        if rtype(p.to) == RTMP:
            v.clr(p.to.val)
        p = p.link

    p = s.phi
    while p is not None:
        for a in range(p.narg):
            if p.blk[a] is b and rtype(p.arg[a]) == RTMP:
                v.set(p.arg[a].val)
                b.gen.set(p.arg[a].val)

        p = p.link


def fill_live(ctx: Context, f: Fn) -> None:
    """
    Liveness analysis; requires rpo computation.

    qbe walks every instruction of every block once per sweep of the fixpoint. Here a block is walked twice in all:
    once before the fixpoint, for what the walk does to any set of live temporaries - the ones it uses before
    defining (`use`), the ones it defines (`kill`), so that in = use + (out - kill) - and for `gen`; and once after
    it, with the block's final `out`, for the most that are live at once (`nlive`), counted as qbe counts them. The
    fixpoint itself is set arithmetic per block, and a block none of whose successors changed is not looked at again.
    The sets it reaches are the same: `out` only grows and `in` grows with it, so there is one least fixpoint.
    """

    t_ = ctx.T
    tmp = f.tmp
    ntmp = f.ntmp
    mem = f.mem
    rglob = t_.rglob
    retregs = nn(t_.retregs)
    argregs = nn(t_.argregs)
    nrsave = t_.nrsave
    call = O.call
    nblk = f.nblk
    rpo = f.rpo

    for b in iter_blks(f):
        b.in_.init(ntmp)
        b.out.init(ntmp)
        b.gen.init(ntmp)

    # per block (by id): what its walk uses and kills - the registers as bits, the temporaries as a set
    use_r = [0] * nblk
    kill_r = [0] * nblk
    use_s: list[set[int]] = [set() for _ in range(nblk)]
    kill_s: list[set[int]] = [set() for _ in range(nblk)]
    # the phis of a block: what they define, and per predecessor what they read on that edge (liveon(), as sets)
    phidef: list[BSet | None] = [None] * nblk
    phiarg: dict[tuple[int, int], BSet] = {}

    for n in range(nblk):
        b = rpo[n]
        bid = b.id
        if b.phi is not None:
            pd = BSet(ntmp)
            ph: Phi | None = b.phi
            while ph is not None:
                if rtype(ph.to) == RTMP:
                    pd.set(ph.to.val)

                for a in range(ph.narg):
                    pa = ph.arg[a]
                    if rtype(pa) == RTMP:
                        pb = ph.blk[a]
                        edge = phiarg.get((pb.id, bid))
                        if edge is None:
                            edge = phiarg[(pb.id, bid)] = BSet(ntmp)
                        edge.set(pa.val)
                        pb.gen.set(pa.val)

                ph = ph.link

            phidef[bid] = pd

        ur = 0
        kr = 0
        gr = 0
        us = use_s[bid]
        ks = kill_s[bid]
        gs = b.gen.s
        ja = b.jmp.arg
        if ja.type == RCALL:
            ur |= retregs(ja, None)

        elif ja.type == RTMP and ja.val != 0:
            v = ja.val
            if v >= TMP0:
                us.add(v)
                gs.add(v)
            else:
                ur |= 1 << v
                gr |= 1 << v

        ins = b.ins
        for idx in range(len(ins) - 1, -1, -1):
            i = ins[idx]
            a0, a1 = i.arg
            if i.op == call and a1.type == RCALL:
                m = retregs(a1, None)
                ur &= ~m
                kr |= m
                ur |= argregs(a1, None)

            to = i.to
            if to.type != RTMP:
                check(False)
            v = to.val
            if v != 0:  # not req(i.to, R)
                if v >= TMP0:
                    us.discard(v)
                    ks.add(v)
                    gs.add(v)
                else:
                    ur &= ~(1 << v)
                    kr |= 1 << v
                    gr |= 1 << v

            for r in (a0, a1):
                ty = r.type
                if ty == RTMP:
                    v = r.val
                    if v >= TMP0:
                        us.add(v)
                        gs.add(v)

                    elif v != 0:
                        ur |= 1 << v
                        gr |= 1 << v

                elif ty == RMEM:  # (rtype differs from .type only for the null ref, an RTMP)
                    ma = mem[r.val]
                    for r2 in (ma.base, ma.index):
                        if r2.type == RTMP:
                            v = r2.val
                            if v >= TMP0:
                                us.add(v)
                                gs.add(v)

                            elif v != 0:
                                ur |= 1 << v
                                gr |= 1 << v

        use_r[bid] = ur
        kill_r[bid] = kr
        b.gen.r |= gr
        b.out.r = rglob

    # the fixpoint. `stamp` counts the changes made to a block's `in`; a block is done again when a successor's has
    # moved on from what it last saw (-1: never done).
    stamp = [0] * nblk
    seen1 = [-1] * nblk
    seen2 = [-1] * nblk
    chg = True
    while chg:
        chg = False
        for n in range(nblk - 1, -1, -1):
            b = rpo[n]
            bid = b.id
            s1 = b.s1
            s2 = b.s2
            first = seen1[bid] == -1
            if not first and (s1 is None or seen1[bid] == stamp[s1.id]) and \
                    (s2 is None or seen2[bid] == stamp[s2.id]):
                continue

            out = b.out
            outs = out.s
            outr = out.r
            before = len(outs)
            if s1 is not None:
                seen1[bid] = stamp[s1.id]
                sin = s1.in_
                pd1 = phidef[s1.id]
                if pd1 is None:
                    outr |= sin.r
                    if sin.s:
                        outs |= sin.s
                else:
                    # liveon(): the successor's `in`, less what its phis define, plus what they read on this edge
                    outr |= sin.r & ~pd1.r
                    outs |= sin.s - pd1.s
                    pa1 = phiarg.get((bid, s1.id))
                    if pa1 is not None:
                        outr |= pa1.r
                        outs |= pa1.s
            else:
                seen1[bid] = 0

            if s2 is not None:
                seen2[bid] = stamp[s2.id]
                sin = s2.in_
                pd2 = phidef[s2.id]
                if pd2 is None:
                    outr |= sin.r
                    if sin.s:
                        outs |= sin.s
                else:
                    # liveon(): the successor's `in`, less what its phis define, plus what they read on this edge
                    outr |= sin.r & ~pd2.r
                    outs |= sin.s - pd2.s
                    pa2 = phiarg.get((bid, s2.id))
                    if pa2 is not None:
                        outr |= pa2.r
                        outs |= pa2.s

            if first or outr != out.r or len(outs) != before:
                out.r = outr
                in_ = b.in_
                nr = use_r[bid] | (outr & ~kill_r[bid])
                ks = kill_s[bid]
                ns = (outs - ks) if ks else outs.copy()
                us = use_s[bid]
                if us:
                    ns |= us

                if first or nr != in_.r or len(ns) != len(in_.s):  # (`in` only grows: the same size is the same set)
                    in_.r = nr
                    in_.s = ns
                    stamp[bid] += 1
                    chg = True

    # the most that are live at once in each block, per class: qbe's walk, with the final `out`. What is live is
    # `out` and, over it, what the walk has said so far of the temporaries the block mentions (`over`).
    freg = 0
    for t in range(TMP0):
        if kbase(tmp[t].cls) != 0:
            freg |= 1 << t

    fset = {t for t in range(TMP0, ntmp) if kbase(tmp[t].cls) != 0}
    m2 = [0, 0]
    for n in range(nblk):
        b = rpo[n]
        out = b.out
        outs = out.s
        lr = out.r
        n1 = (lr & freg).bit_count()
        if fset:
            n1 += len(outs & fset)
        nlv = [lr.bit_count() + len(outs) - n1, n1]
        over: dict[int, bool] = {}
        ja = b.jmp.arg
        if ja.type == RCALL:
            check(lr.bit_count() + len(outs) == t_.nrglob and lr == rglob)
            lr |= retregs(ja, nlv)

        elif ja.type == RTMP and ja.val != 0:
            v = ja.val
            if v >= TMP0:
                if v not in outs:
                    nlv[1 if kbase(tmp[v].cls) else 0] += 1
                    over[v] = True

            elif not (lr >> v) & 1:
                nlv[1 if kbase(tmp[v].cls) else 0] += 1
                lr |= 1 << v

        nl0, nl1 = nlv
        ins = b.ins
        for idx in range(len(ins) - 1, -1, -1):
            i = ins[idx]
            a0, a1 = i.arg
            if i.op == call and a1.type == RCALL:
                lr &= MASK64 ^ retregs(a1, m2)

                # caller-save registers are used by the callee, in that sense, right in the middle of the call, they
                # are live:
                nlv[0] += nrsave[0] - m2[0]
                nlv[1] += nrsave[1] - m2[1]
                if nlv[0] > nl0:
                    nl0 = nlv[0]
                if nlv[1] > nl1:
                    nl1 = nlv[1]
                lr |= argregs(a1, m2)
                nlv[0] += m2[0] - nrsave[0]
                nlv[1] += m2[1] - nrsave[1]

            v = i.to.val
            if v != 0:  # not req(i.to, R)
                if v >= TMP0:
                    live = over.get(v)
                    if live is None:
                        live = v in outs
                    if live:
                        nlv[1 if kbase(tmp[v].cls) else 0] -= 1
                    over[v] = False
                else:
                    if (lr >> v) & 1:
                        nlv[1 if kbase(tmp[v].cls) else 0] -= 1
                    lr &= ~(1 << v)

            for r in (a0, a1):
                ty = r.type
                if ty == RTMP:
                    v = r.val
                    if v >= TMP0:
                        live = over.get(v)
                        if live is None:
                            live = v in outs

                        if not live:
                            nlv[1 if kbase(tmp[v].cls) else 0] += 1
                            over[v] = True

                    elif v != 0 and not (lr >> v) & 1:
                        nlv[1 if kbase(tmp[v].cls) else 0] += 1
                        lr |= 1 << v

                elif ty == RMEM:
                    ma = mem[r.val]
                    for r2 in (ma.base, ma.index):
                        if r2.type == RTMP:
                            v = r2.val
                            if v >= TMP0:
                                live = over.get(v)
                                if live is None:
                                    live = v in outs

                                if not live:
                                    nlv[1 if kbase(tmp[v].cls) else 0] += 1
                                    over[v] = True

                            elif v != 0 and not (lr >> v) & 1:
                                nlv[1 if kbase(tmp[v].cls) else 0] += 1
                                lr |= 1 << v

            if nlv[0] > nl0:
                nl0 = nlv[0]
            if nlv[1] > nl1:
                nl1 = nlv[1]

        b.nlive[0] = nl0
        b.nlive[1] = nl1

    if ctx.debug['L']:
        sys.stderr.write('\n> Liveness analysis:\n')
        for b in iter_blks(f):
            sys.stderr.write(f'\t{b.name:<10}in:   ')
            dumpts(b.in_, f.tmp, sys.stderr)
            sys.stderr.write('\t          out:  ')
            dumpts(b.out, f.tmp, sys.stderr)
            sys.stderr.write('\t          gen:  ')
            dumpts(b.gen, f.tmp, sys.stderr)
            sys.stderr.write('\t          live: ')
            sys.stderr.write(f'{b.nlive[0]} {b.nlive[1]}\n')
