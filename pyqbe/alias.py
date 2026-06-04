"""
Pointer alias analysis — the translation of qbe's ``alias.c``.

Classifies every temp's provenance (stack local / escaping local / constant / symbol / unknown) with base+offset
tracking, answers may/must-alias queries, and records per-slot store masks for the memory passes.
"""
from .bits import MASK64
from .cfg import iter_blks
from .check import check
from .check import die
from .check import nn
from .ops import J
from .ops import O
from .ops import is_load
from .ops import is_store
from .types import ABOT
from .types import ACON
from .types import AESC
from .types import ALOC
from .types import ASYM
from .types import AUNK
from .types import CADDR
from .types import CBITS
from .types import MAY_ALIAS
from .types import MUST_ALIAS
from .types import NBIT
from .types import NO_ALIAS
from .types import RCON
from .types import RINT
from .types import RTMP
from .types import RTYPE
from .types import Alias
from .types import Fn
from .types import R
from .types import Ref
from .types import astack
from .types import req
from .types import rsval
from .types import rtype
from .types import symeq


##


def getalias(a: Alias, r: Ref, fn: Fn) -> None:
    t = rtype(r)
    if t == RTMP:
        a.set_from(fn.tmp[r.val].alias)
        if astack(a.type):
            a.type = nn(a.slot).type
        check(a.type != ABOT)
    elif t == RCON:
        c = fn.con[r.val]
        if c.type == CADDR:
            a.type = ASYM
            a.sym = c.sym
        else:
            a.type = ACON
        a.offset = c.bits
        a.slot = None
    else:
        die('unreachable')


def alias(p: Ref, op: int, sp: int, q: Ref, sq: int, fn: Fn) -> tuple[int, int]:
    """qbe alias(): returns (NO_ALIAS/MAY_ALIAS/MUST_ALIAS, delta)."""

    ap = Alias()
    aq = Alias()
    getalias(ap, p, fn)
    getalias(aq, q, fn)
    ap.offset += op
    # when delta is meaningful (ovlap == 1), we do not overflow int because sp and sq are bounded by 2^28
    delta = ap.offset - aq.offset
    ovlap = ap.offset < aq.offset + sq and aq.offset < ap.offset + sp

    if astack(ap.type) and astack(aq.type):
        # if both are offsets of the same stack slot, they alias iif they overlap
        if ap.base == aq.base and ovlap:
            return MUST_ALIAS, delta
        return NO_ALIAS, delta

    if ap.type == ASYM and aq.type == ASYM:
        # they conservatively alias if the symbols are different, or they alias for sure if they overlap
        if not symeq(ap.sym, aq.sym):
            return MAY_ALIAS, delta
        if ovlap:
            return MUST_ALIAS, delta
        return NO_ALIAS, delta

    if (ap.type == ACON and aq.type == ACON) or (ap.type == aq.type and ap.base == aq.base):
        check(ap.type in (ACON, AUNK))
        # if they have the same base, we can rely on the offsets only
        if ovlap:
            return MUST_ALIAS, delta
        return NO_ALIAS, delta

    # if one of the two is unknown there may be aliasing unless the other is provably local
    if ap.type == AUNK and aq.type != ALOC:
        return MAY_ALIAS, delta
    if aq.type == AUNK and ap.type != ALOC:
        return MAY_ALIAS, delta

    return NO_ALIAS, delta


def escapes(r: Ref, fn: Fn) -> bool:
    if rtype(r) != RTMP:
        return True
    a = fn.tmp[r.val].alias
    return not astack(a.type) or nn(a.slot).type == AESC


def _esc(r: Ref, fn: Fn) -> None:
    check(rtype(r) <= RTYPE)
    if rtype(r) == RTMP:
        a = fn.tmp[r.val].alias
        if astack(a.type):
            nn(a.slot).type = AESC


def _store(r: Ref, sz: int, fn: Fn) -> None:
    if rtype(r) == RTMP:
        a = fn.tmp[r.val].alias
        if a.slot is not None:
            check(astack(a.type))
            off = a.offset
            if sz >= NBIT or off < 0 or off >= NBIT:
                m = MASK64
            else:
                m = (((1 << sz) - 1) << off) & MASK64
            a.slot.loc_m |= m


def fill_alias(fn: Fn) -> None:
    from .load import storesz  # deferred: alias<->load reference cycle (as in C)

    for t in range(fn.ntmp):
        fn.tmp[t].alias.type = ABOT
    for n in range(fn.nblk):
        b = fn.rpo[n]
        p = b.phi
        while p is not None:
            check(rtype(p.to) == RTMP)
            pa = fn.tmp[p.to.val].alias
            check(pa.type == ABOT)
            pa.type = AUNK
            pa.base = p.to.val
            pa.offset = 0
            pa.slot = None
            p = p.link
        idx = 0
        while idx < b.nins:
            i = b.ins[idx]
            a: Alias | None = None
            if not req(i.to, R):
                check(rtype(i.to) == RTMP)
                a = fn.tmp[i.to.val].alias
                check(a.type == ABOT)
                if O.alloc4 <= i.op <= O.alloc16:
                    a.type = ALOC
                    a.slot = a
                    a.loc_sz = -1
                    if rtype(i.arg[0]) == RCON:
                        c = fn.con[i.arg[0].val]
                        x = c.bits
                        if c.type == CBITS and 0 <= x <= NBIT:
                            a.loc_sz = x
                else:
                    a.type = AUNK
                    a.slot = None
                a.base = i.to.val
                a.offset = 0
            if i.op == O.copy:
                getalias(nn(a), i.arg[0], fn)
            if i.op == O.add:
                a0 = Alias()
                a1 = Alias()
                getalias(a0, i.arg[0], fn)
                getalias(a1, i.arg[1], fn)
                if a0.type == ACON:
                    nn(a).set_from(a1)
                    nn(a).offset += a0.offset
                elif a1.type == ACON:
                    nn(a).set_from(a0)
                    nn(a).offset += a1.offset
            if (req(i.to, R) or nn(a).type == AUNK) and i.op != O.blit0:
                if not is_load(i.op):
                    _esc(i.arg[0], fn)
                if not is_store(i.op) and i.op != O.argc:
                    _esc(i.arg[1], fn)
            if i.op == O.blit0:
                idx += 1
                i1 = b.ins[idx]
                check(i1.op == O.blit1)
                check(rtype(i1.arg[0]) == RINT)
                sz = abs(rsval(i1.arg[0]))
                _store(i.arg[1], sz, fn)
            if is_store(i.op):
                _store(i.arg[1], storesz(i), fn)
            idx += 1
        if b.jmp.type != J.retc:
            _esc(b.jmp.arg, fn)
    for b in iter_blks(fn):
        p = b.phi
        while p is not None:
            for n2 in range(p.narg):
                _esc(p.arg[n2], fn)
            p = p.link
