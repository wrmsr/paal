"""
Pointer alias analysis — the translation of qbe's ``alias.c``.

Classifies every temp's provenance (stack local / escaping local / constant / symbol / unknown) with base+offset
tracking, answers may/must-alias queries, and records per-slot store masks for the memory passes.
"""
import typing as ta

from .bits import MASK64
from .check import check
from .check import die
from .check import nn
from .ops import NOP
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
from .types import SYM_ZERO
from .types import Alias
from .types import Fn
from .types import Ins
from .types import Ref
from .types import astack
from .types import ref_type
from .types import ref_val
from .types import rsval
from .types import rtype
from .types import symeq


##


def getalias(a: Alias, r: Ref, fn: Fn) -> None:
    t = ref_type(r)
    if t == RTMP and ref_val(r) != 0:
        a.set_from(fn.tmp[ref_val(r)].alias)
        if a.type & 1:  # astack
            a.type = nn(a.slot).type
        check(a.type != ABOT)

    elif t == RCON:
        c = fn.con[ref_val(r)]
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

    # (getalias of p and of q, without the two Alias it fills: only a type, a base, an offset and a symbol are read)
    t = ref_type(p)
    symp = symq = None
    if t == RTMP and ref_val(p) != 0:
        a = fn.tmp[ref_val(p)].alias
        tp = a.type
        if tp & 1:  # astack
            tp = nn(a.slot).type
        check(tp != ABOT)
        bp = a.base
        offp = a.offset
        if tp == ASYM:
            symp = a.sym

    elif t == RCON:
        c = fn.con[ref_val(p)]
        if c.type == CADDR:
            tp = ASYM
            symp = c.sym
        else:
            tp = ACON

        bp = 0
        offp = c.bits

    else:
        die('unreachable')

    t = ref_type(q)
    if t == RTMP and ref_val(q) != 0:
        a = fn.tmp[ref_val(q)].alias
        tq = a.type
        if tq & 1:  # astack
            tq = nn(a.slot).type
        check(tq != ABOT)
        bq = a.base
        offq = a.offset
        if tq == ASYM:
            symq = a.sym

    elif t == RCON:
        c = fn.con[ref_val(q)]
        if c.type == CADDR:
            tq = ASYM
            symq = c.sym
        else:
            tq = ACON

        bq = 0
        offq = c.bits

    else:
        die('unreachable')

    offp += op
    # when delta is meaningful (ovlap == 1), we do not overflow int because sp and sq are bounded by 2^28
    delta = offp - offq
    ovlap = offp < offq + sq and offq < offp + sp

    if tp & 1 and tq & 1:
        # if both are offsets of the same stack slot, they alias iif they overlap
        if bp == bq and ovlap:
            return MUST_ALIAS, delta
        return NO_ALIAS, delta

    if tp == ASYM and tq == ASYM:
        # they conservatively alias if the symbols are different, or they alias for sure if they overlap
        if not symeq(nn(symp), nn(symq)):
            return MAY_ALIAS, delta
        if ovlap:
            return MUST_ALIAS, delta
        return NO_ALIAS, delta

    if (tp == ACON and tq == ACON) or (tp == tq and bp == bq):
        check(tp in (ACON, AUNK))
        # if they have the same base, we can rely on the offsets only
        if ovlap:
            return MUST_ALIAS, delta
        return NO_ALIAS, delta

    # if one of the two is unknown there may be aliasing unless the other is provably local
    if tp == AUNK and tq != ALOC:
        return MAY_ALIAS, delta
    if tq == AUNK and tp != ALOC:
        return MAY_ALIAS, delta

    return NO_ALIAS, delta


def escapes(r: Ref, fn: Fn) -> bool:
    if rtype(r) != RTMP:
        return True
    a = fn.tmp[ref_val(r)].alias
    return not astack(a.type) or nn(a.slot).type == AESC


def _esc(r: Ref, fn: Fn) -> None:
    check(rtype(r) <= RTYPE)
    if rtype(r) == RTMP:
        a = fn.tmp[ref_val(r)].alias
        if astack(a.type):
            nn(a.slot).type = AESC


def _store(r: Ref, sz: int, fn: Fn) -> None:
    if rtype(r) == RTMP:
        a = fn.tmp[ref_val(r)].alias
        if a.slot is not None:
            check(astack(a.type))
            off = a.offset
            if sz >= NBIT or off < 0 or off >= NBIT:
                m = MASK64
            else:
                m = (((1 << sz) - 1) << off) & MASK64

            a.slot.loc_m |= m


def _noresult(i: Ins, fn: Fn) -> None:
    # What qbe's fillalias does with a copy or an add that has no result (it dereferences a null Alias). The parser
    # refuses to build one, and no pass before this makes one.
    if i.op == O.copy:
        nn(None)
    a0 = Alias()
    a1 = Alias()
    getalias(a0, i.arg0, fn)
    getalias(a1, i.arg1, fn)
    if ACON in (a0.type, a1.type):
        nn(None)


# Per op: whether an instruction lets its first argument escape, its second (when it has no result, or one of unknown
# provenance); and the bytes a store writes (0: not a store).
_ESC0: ta.Sequence[bool] = tuple(not is_load(op) and op != O.blit0 for op in range(NOP))
_ESC1: ta.Sequence[bool] = tuple(not is_store(op) and op not in (O.argc, O.blit0) for op in range(NOP))
_STORE_SIZES: ta.Mapping[int, int] = {O.storeb: 1, O.storeh: 2, O.storew: 4, O.stores: 4, O.storel: 8, O.stored: 8}
STORESZ: ta.Sequence[int] = tuple(_STORE_SIZES.get(op, 0) for op in range(NOP))

_OALLOC4 = int(O.alloc4)
_OALLOC16 = int(O.alloc16)
_OCOPY = int(O.copy)
_OADD = int(O.add)
_OBLIT0 = int(O.blit0)
_COPY_ADD = (_OCOPY, _OADD)
_JRETC = int(J.retc)


def fill_alias(fn: Fn) -> None:  # noqa: C901
    tmp = fn.tmp
    con = fn.con
    for t in tmp:
        t.alias.type = ABOT

    for n in range(fn.nblk):
        b = fn.rpo[n]
        p = b.phi
        while p is not None:
            to = p.to
            if ref_type(to) != RTMP or ref_val(to) == 0:
                check(False)
            pa = tmp[ref_val(to)].alias
            if pa.type != ABOT:
                check(False)
            pa.type = AUNK
            pa.base = ref_val(to)
            pa.offset = 0
            pa.slot = None
            p = p.link

        ins = b.ins
        nins = len(ins)
        idx = 0
        while idx < nins:
            i = ins[idx]
            op = i.op
            to = i.to
            a0 = i.arg0
            a1 = i.arg1
            if ref_type(to) != RTMP or ref_val(to) != 0:
                if ref_type(to) != RTMP:
                    check(False)
                a = tmp[ref_val(to)].alias
                if a.type != ABOT:
                    check(False)

                if _OALLOC4 <= op <= _OALLOC16:
                    a.type = ALOC
                    a.slot = a
                    a.loc_sz = -1
                    if ref_type(a0) == RCON:
                        c = con[ref_val(a0)]
                        x = c.bits
                        if c.type == CBITS and 0 <= x <= NBIT:
                            a.loc_sz = x
                else:
                    a.type = AUNK
                    a.slot = None

                a.base = ref_val(to)
                a.offset = 0
                if op == _OCOPY:
                    getalias(a, a0, fn)

                elif op == _OADD:
                    # getalias of each operand, then `a = the other one, offset by this one` if one is a constant -
                    # without the two Alias qbe fills on the way: (type, offset, and the Alias or Con it is read from)
                    s0 = c0 = None
                    if ref_type(a0) == RTMP and ref_val(a0) != 0:
                        s0 = tmp[ref_val(a0)].alias
                        t0 = s0.type
                        if t0 & 1:  # astack
                            t0 = nn(s0.slot).type
                        if t0 == ABOT:
                            check(False)
                        off0 = s0.offset

                    elif ref_type(a0) == RCON:
                        c0 = con[ref_val(a0)]
                        t0 = ASYM if c0.type == CADDR else ACON
                        off0 = c0.bits

                    else:
                        die('unreachable')

                    s1 = c1 = None
                    if ref_type(a1) == RTMP and ref_val(a1) != 0:
                        s1 = tmp[ref_val(a1)].alias
                        t1 = s1.type
                        if t1 & 1:  # astack
                            t1 = nn(s1.slot).type
                        if t1 == ABOT:
                            check(False)
                        off1 = s1.offset

                    elif ref_type(a1) == RCON:
                        c1 = con[ref_val(a1)]
                        t1 = ASYM if c1.type == CADDR else ACON
                        off1 = c1.bits

                    else:
                        die('unreachable')

                    if t0 == ACON:
                        if s1 is not None:
                            a.base = s1.base
                            a.sym = s1.sym
                            a.loc_sz = s1.loc_sz
                            a.loc_m = s1.loc_m
                            a.slot = s1.slot
                        else:
                            a.base = 0
                            a.sym = nn(c1).sym if t1 == ASYM else SYM_ZERO
                            a.loc_sz = 0
                            a.loc_m = 0
                            a.slot = None

                        a.type = t1
                        a.offset = off1 + off0

                    elif t1 == ACON:
                        if s0 is not None:
                            a.base = s0.base
                            a.sym = s0.sym
                            a.loc_sz = s0.loc_sz
                            a.loc_m = s0.loc_m
                            a.slot = s0.slot
                        else:
                            a.base = 0
                            a.sym = nn(c0).sym if t0 == ASYM else SYM_ZERO
                            a.loc_sz = 0
                            a.loc_m = 0
                            a.slot = None

                        a.type = t0
                        a.offset = off0 + off1

                esc = a.type == AUNK
            else:
                if op in _COPY_ADD:
                    _noresult(i, fn)
                esc = True

            if esc:
                # (_esc of each, in place: most instructions get here)
                if _ESC0[op]:
                    if ref_type(a0) == RTMP:
                        ra = tmp[ref_val(a0)].alias
                        if ra.type & 1 and ref_val(a0) != 0:  # astack
                            nn(ra.slot).type = AESC

                    elif ref_type(a0) > RTYPE:
                        check(False)

                if _ESC1[op]:
                    if ref_type(a1) == RTMP:
                        ra = tmp[ref_val(a1)].alias
                        if ra.type & 1 and ref_val(a1) != 0:  # astack
                            nn(ra.slot).type = AESC

                    elif ref_type(a1) > RTYPE:
                        check(False)

            if op == _OBLIT0:
                idx += 1
                i1 = ins[idx]
                check(i1.op == O.blit1)
                check(rtype(i1.arg0) == RINT)
                sz = abs(rsval(i1.arg0))
                _store(a1, sz, fn)

            elif STORESZ[op]:
                _store(a1, STORESZ[op], fn)

            idx += 1

        if b.jmp.type != _JRETC:
            _esc(b.jmp.arg, fn)

    b_phi = fn.start
    while b_phi is not None:
        p = b_phi.phi
        while p is not None:
            for r in p.arg:
                _esc(r, fn)
            p = p.link
        b_phi = b_phi.link
