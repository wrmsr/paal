"""
Pointer alias analysis - the translation of qbe's ``alias.c``.

Classifies every temp's provenance (stack local / escaping local / constant / symbol / unknown) with base+offset
tracking, answers may/must-alias queries, and records per-slot store masks for the memory passes.
"""
import typing as ta

from ..ir.bits import MASK64
from ..ir.check import check
from ..ir.check import die
from ..ir.check import nn
from ..ir.ops import NOP
from ..ir.ops import J
from ..ir.ops import O
from ..ir.ops import is_load
from ..ir.ops import is_store
from ..ir.ops import is_vload
from ..ir.ops import is_vstore
from ..ir.types import ABOT
from ..ir.types import ACON
from ..ir.types import AESC
from ..ir.types import ALOC
from ..ir.types import ASYM
from ..ir.types import AUNK
from ..ir.types import CADDR
from ..ir.types import CBITS
from ..ir.types import MAY_ALIAS
from ..ir.types import MUST_ALIAS
from ..ir.types import NBIT
from ..ir.types import NO_ALIAS
from ..ir.types import RCON
from ..ir.types import RINT
from ..ir.types import RTMP
from ..ir.types import RTYPE
from ..ir.types import SYM_ZERO
from ..ir.types import Alias
from ..ir.types import Fn
from ..ir.types import Ins
from ..ir.types import Ref
from ..ir.types import astack
from ..ir.types import ref_type
from ..ir.types import ref_val
from ..ir.types import rsval
from ..ir.types import rtype
from ..ir.types import symeq
from ..lite.bits import wrap64


##


def getalias(a: Alias, r: Ref, fn: Fn) -> None:
    t = ref_type(r)
    if t == RTMP and ref_val(r) != 0:
        tm = fn.tmp[ref_val(r)]
        tp = tm.alias_type
        if tp & 1:  # astack
            tp = fn.tmp[tm.alias_slot].alias_type
        check(tp != ABOT)
        a.type = tp
        a.base = tm.alias_base
        a.offset = tm.alias_offset
        a.sym = tm.alias_sym
        a.loc_sz = tm.alias_loc_sz
        a.loc_m = tm.alias_loc_m_lo | (tm.alias_loc_m_hi << 32)
        a.slot = None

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
    tmp = fn.tmp
    t = ref_type(p)
    symp = symq = None
    if t == RTMP and ref_val(p) != 0:
        a = tmp[ref_val(p)]
        tp = a.alias_type
        if tp & 1:  # astack
            tp = tmp[a.alias_slot].alias_type
        check(tp != ABOT)
        bp = a.alias_base
        offp = a.alias_offset
        if tp == ASYM:
            symp = a.alias_sym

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
        a = tmp[ref_val(q)]
        tq = a.alias_type
        if tq & 1:  # astack
            tq = tmp[a.alias_slot].alias_type
        check(tq != ABOT)
        bq = a.alias_base
        offq = a.alias_offset
        if tq == ASYM:
            symq = a.alias_sym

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

    # Offsets are relative to an arbitrary base. INT64_MAX and INT64_MIN may name adjacent bytes.
    # Compare the signed distance modulo 2**64. Access sizes are bounded by 2**28.
    delta = wrap64(offp + op - offq)
    ovlap = -sp < delta < sq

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
    tmp = fn.tmp
    a = tmp[ref_val(r)]
    return not astack(a.alias_type) or tmp[a.alias_slot].alias_type == AESC


def _esc(r: Ref, fn: Fn) -> None:
    check(rtype(r) <= RTYPE)
    if rtype(r) == RTMP:
        tmp = fn.tmp
        a = tmp[ref_val(r)]
        if astack(a.alias_type):
            tmp[a.alias_slot].alias_type = AESC


def _store(r: Ref, sz: int, fn: Fn) -> None:
    if rtype(r) == RTMP:
        tmp = fn.tmp
        a = tmp[ref_val(r)]
        sl_idx = a.alias_slot
        if sl_idx >= 0:
            check(astack(a.alias_type))
            off = a.alias_offset
            sl = tmp[sl_idx]
            if sz >= NBIT or off < 0 or off >= NBIT:
                sl.alias_loc_m_lo = 0xFFFFFFFF
                sl.alias_loc_m_hi = 0xFFFFFFFF
            else:
                m = (((1 << sz) - 1) << off) & MASK64
                sl.alias_loc_m_lo = (sl.alias_loc_m_lo & 0xFFFFFFFF) | (m & 0xFFFFFFFF)
                sl.alias_loc_m_hi = (sl.alias_loc_m_hi & 0xFFFFFFFF) | (m >> 32)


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
_ESC0: ta.Sequence[bool] = tuple(not is_load(op) and not is_vload(op) and op != O.blit0 for op in range(NOP))
_ESC1: ta.Sequence[bool] = tuple(
    not is_store(op) and not is_vstore(op) and op not in (O.argc, O.blit0) for op in range(NOP)
)
_STORE_SIZES: ta.Mapping[int, int] = frozendict({
    O.storeb: 1,
    O.storeh: 2,
    O.storew: 4,
    O.stores: 4,
    O.storel: 8,
    O.stored: 8,
    O.vstore: 16,
    O.vstorehb: 8,
    O.vstoredb: 4,
    O.vstoredh: 8,
    O.vstoreqw: 8,
    O.vstoreqh: 4,
    O.vstoreds: 8,
})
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
        t.alias_type = ABOT

    for n in range(fn.nblk):
        b = fn.rpo[n]
        p = b.phi
        while p is not None:
            to = p.to
            if ref_type(to) != RTMP or ref_val(to) == 0:
                check(False)
            tv_p = ref_val(to)
            pa = tmp[tv_p]
            if pa.alias_type != ABOT:
                check(False)
            pa.alias_type = AUNK
            pa.alias_base = tv_p
            pa.alias_offset = 0
            pa.alias_slot = -1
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
                tv = ref_val(to)
                a = tmp[tv]
                if a.alias_type != ABOT:
                    check(False)

                if _OALLOC4 <= op <= _OALLOC16:
                    a.alias_type = ALOC
                    a.alias_slot = tv
                    a.alias_loc_sz = -1
                    if ref_type(a0) == RCON:
                        c = con[ref_val(a0)]
                        x = c.bits
                        if c.type == CBITS and 0 <= x <= NBIT:
                            a.alias_loc_sz = x
                else:
                    a.alias_type = AUNK
                    a.alias_slot = -1

                a.alias_base = tv
                a.alias_offset = 0
                if op == _OCOPY:
                    rt_c = ref_type(a0)
                    if rt_c == RTMP and ref_val(a0) != 0:
                        sc = tmp[ref_val(a0)]
                        tp_c = sc.alias_type
                        if tp_c & 1:
                            tp_c = tmp[sc.alias_slot].alias_type
                        if tp_c == ABOT:
                            check(False)
                        a.alias_type = tp_c
                        a.alias_base = sc.alias_base
                        a.alias_offset = sc.alias_offset
                        a.alias_sym = sc.alias_sym
                        a.alias_loc_sz = sc.alias_loc_sz
                        a.alias_loc_m_lo = sc.alias_loc_m_lo
                        a.alias_loc_m_hi = sc.alias_loc_m_hi
                        a.alias_slot = sc.alias_slot
                    elif rt_c == RCON:
                        cc = con[ref_val(a0)]
                        if cc.type == CADDR:
                            a.alias_type = ASYM
                            a.alias_sym = cc.sym
                        else:
                            a.alias_type = ACON
                        a.alias_offset = cc.bits
                        a.alias_slot = -1
                    else:
                        die('unreachable')

                elif op == _OADD:
                    # getalias of each operand, then `a = the other one, offset by this one` if one is a constant -
                    # without the two Alias qbe fills on the way: (type, offset, and the Tmp or Con it is read from)
                    s0 = c0 = None
                    if ref_type(a0) == RTMP and ref_val(a0) != 0:
                        s0 = tmp[ref_val(a0)]
                        t0 = s0.alias_type
                        if t0 & 1:  # astack
                            t0 = tmp[s0.alias_slot].alias_type
                        if t0 == ABOT:
                            check(False)
                        off0 = s0.alias_offset

                    elif ref_type(a0) == RCON:
                        c0 = con[ref_val(a0)]
                        t0 = ASYM if c0.type == CADDR else ACON
                        off0 = c0.bits

                    else:
                        die('unreachable')

                    s1 = c1 = None
                    if ref_type(a1) == RTMP and ref_val(a1) != 0:
                        s1 = tmp[ref_val(a1)]
                        t1 = s1.alias_type
                        if t1 & 1:  # astack
                            t1 = tmp[s1.alias_slot].alias_type
                        if t1 == ABOT:
                            check(False)
                        off1 = s1.alias_offset

                    elif ref_type(a1) == RCON:
                        c1 = con[ref_val(a1)]
                        t1 = ASYM if c1.type == CADDR else ACON
                        off1 = c1.bits

                    else:
                        die('unreachable')

                    if t0 == ACON:
                        if s1 is not None:
                            a.alias_base = s1.alias_base
                            a.alias_sym = s1.alias_sym
                            a.alias_loc_sz = s1.alias_loc_sz
                            a.alias_loc_m_lo = s1.alias_loc_m_lo
                            a.alias_loc_m_hi = s1.alias_loc_m_hi
                            a.alias_slot = s1.alias_slot
                        else:
                            a.alias_base = 0
                            a.alias_sym = nn(c1).sym if t1 == ASYM else SYM_ZERO
                            a.alias_loc_sz = 0
                            a.alias_loc_m_lo = 0
                            a.alias_loc_m_hi = 0
                            a.alias_slot = -1

                        a.alias_type = t1
                        a.alias_offset = wrap64(off1 + off0)

                    elif t1 == ACON:
                        if s0 is not None:
                            a.alias_base = s0.alias_base
                            a.alias_sym = s0.alias_sym
                            a.alias_loc_sz = s0.alias_loc_sz
                            a.alias_loc_m_lo = s0.alias_loc_m_lo
                            a.alias_loc_m_hi = s0.alias_loc_m_hi
                            a.alias_slot = s0.alias_slot
                        else:
                            a.alias_base = 0
                            a.alias_sym = nn(c0).sym if t0 == ASYM else SYM_ZERO
                            a.alias_loc_sz = 0
                            a.alias_loc_m_lo = 0
                            a.alias_loc_m_hi = 0
                            a.alias_slot = -1

                        a.alias_type = t0
                        a.alias_offset = wrap64(off0 + off1)

                esc = a.alias_type == AUNK
            else:
                if op == _OCOPY or op == _OADD:  # noqa: SIM109
                    _noresult(i, fn)
                esc = True

            if op == O.coldmap:
                for vr in fn.cold_sites[rsval(a0)].vals:
                    _esc(vr, fn)
                idx += 1
                continue

            if esc:
                # (_esc of each, in place: most instructions get here)
                if _ESC0[op]:
                    if ref_type(a0) == RTMP:
                        v0 = ref_val(a0)
                        if v0 != 0:
                            ra = tmp[v0]
                            if ra.alias_type & 1:  # astack
                                tmp[ra.alias_slot].alias_type = AESC

                    elif ref_type(a0) > RTYPE:
                        check(False)

                if _ESC1[op]:
                    if ref_type(a1) == RTMP:
                        v1 = ref_val(a1)
                        if v1 != 0:
                            ra = tmp[v1]
                            if ra.alias_type & 1:  # astack
                                tmp[ra.alias_slot].alias_type = AESC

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
