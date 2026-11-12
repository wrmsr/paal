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
from .types import Blk
from .types import BSet
from .types import Fn
from .types import Ref
from .types import Tmp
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


def _bset(r: Ref, b: Blk, nlv: list[int], tmp: list[Tmp]) -> None:
    if r.type != RTMP or r.val == 0:  # (rtype(r) != RTMP, inlined: a hot call)
        return
    b.gen.set(r.val)
    if not b.in_.has(r.val):
        nlv[kbase(tmp[r.val].cls)] += 1
        b.in_.set(r.val)


def fill_live(ctx: Context, f: Fn) -> None:
    """Liveness analysis; requires rpo computation."""

    t_ = ctx.T
    u = BSet(f.ntmp)
    v = BSet(f.ntmp)
    for b in iter_blks(f):
        b.in_.init(f.ntmp)
        b.out.init(f.ntmp)
        b.gen.init(f.ntmp)
    chg = True
    while True:
        for n in range(f.nblk - 1, -1, -1):
            b = f.rpo[n]

            u.copy(b.out)
            if b.s1 is not None:
                liveon(v, b, b.s1)
                b.out.union(v)
            if b.s2 is not None:
                liveon(v, b, b.s2)
                b.out.union(v)
            if not b.out.equal(u):
                chg = True

            nlv = [0, 0]
            b.out.t[0] |= t_.rglob
            b.in_.copy(b.out)
            for t in b.in_:
                nlv[kbase(f.tmp[t].cls)] += 1
            if rtype(b.jmp.arg) == RCALL:
                check(b.in_.count() == t_.nrglob and b.in_.t[0] == t_.rglob)
                b.in_.t[0] |= nn(t_.retregs)(b.jmp.arg, nlv)
            else:
                _bset(b.jmp.arg, b, nlv, f.tmp)
            for k in range(2):
                b.nlive[k] = nlv[k]
            for idx in range(b.nins - 1, -1, -1):
                i = b.ins[idx]
                if i.op == O.call and rtype(i.arg[1]) == RCALL:
                    m = [0, 0]
                    b.in_.t[0] &= MASK64 ^ nn(t_.retregs)(i.arg[1], m)
                    for k in range(2):
                        nlv[k] -= m[k]
                        # caller-save registers are used by the callee, in that sense, right in the middle of the call,
                        # they are live:
                        nlv[k] += t_.nrsave[k]
                        if nlv[k] > b.nlive[k]:
                            b.nlive[k] = nlv[k]
                    b.in_.t[0] |= nn(t_.argregs)(i.arg[1], m)
                    for k in range(2):
                        nlv[k] -= t_.nrsave[k]
                        nlv[k] += m[k]
                if i.to.type != RTMP or i.to.val != 0:  # not req(i.to, R)
                    if i.to.type != RTMP:  # check(rtype(i.to) == RTMP)
                        check(False)
                    t = i.to.val
                    if b.in_.has(t):
                        nlv[kbase(f.tmp[t].cls)] -= 1
                    b.gen.set(t)
                    b.in_.clr(t)
                for k in range(2):
                    if i.arg[k].type == RMEM:  # (rtype differs from .type only for the null ref, an RTMP)
                        ma = f.mem[i.arg[k].val]
                        _bset(ma.base, b, nlv, f.tmp)
                        _bset(ma.index, b, nlv, f.tmp)
                    else:
                        _bset(i.arg[k], b, nlv, f.tmp)
                for k in range(2):
                    if nlv[k] > b.nlive[k]:
                        b.nlive[k] = nlv[k]
        if chg:
            chg = False
            continue
        break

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
