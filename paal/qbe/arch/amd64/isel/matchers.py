"""amd64 addressing-mode matcher tables (mgen), instruction classification tables, and address numbering (`amatch`)."""
import typing as ta

from ....ir.check import check
from ....ir.check import die
from ....ir.ops import NOP
from ....ir.ops import O
from ....ir.ops import is_atomic_load
from ....ir.ops import is_atomic_op
from ....ir.ops import is_atomic_store
from ....ir.ops import is_ext
from ....ir.ops import is_load
from ....ir.ops import is_store
from ....ir.ops import is_vec
from ....ir.ops import is_vload
from ....ir.ops import is_vred
from ....ir.ops import is_vstore
from ....ir.ops import is_xsel
from ....ir.types import CADDR
from ....ir.types import CBITS
from ....ir.types import CFGE
from ....ir.types import CFGT
from ....ir.types import CFLE
from ....ir.types import CFLT
from ....ir.types import CUNDEF
from ....ir.types import KL
from ....ir.types import NCMPI
from ....ir.types import RCON
from ....ir.types import RMEM
from ....ir.types import RTMP
from ....ir.types import SLOT
from ....ir.types import TMP0
from ....ir.types import Addr
from ....ir.types import Blk
from ....ir.types import Con
from ....ir.types import Fn
from ....ir.types import Ins
from ....ir.types import R
from ....ir.types import Ref
from ....ir.types import ref_type
from ....ir.types import ref_val
from ....ir.types import req
from ....ir.types import rtype
from ....ir.util import ISCMP
from ....ir.util import NUM_TMP
from ....ir.util import Num
from ....ir.util import add_con
from ....ir.util import get_con
from ....ir.util import runmatch
from ..targ import amd64_op


##


# (with-vars (o b i s)
#   (patterns
#     (ob   (add (con o) (tmp b)))
#     (bis  (add (tmp b) (mul (tmp i) (con s 1 2 4 8))))
#     (ois  (add (con o) (mul (tmp i) (con s 1 2 4 8))))
#     (obis (add (con o) (tmp b) (mul (tmp i) (con s 1 2 4 8))))
#     (bi1  (add (tmp b) (tmp i)))
#     (obi1 (add (con o) (tmp b) (tmp i)))
# ))

_POB = 0
_PBIS = 1
_POIS = 2
_POBIS = 3
_PBI1 = 4
_POBI1 = 5

_OADDTBL: ta.Sequence[int] = (
    2,
    2, 2,
    4, 4, 5,
    6, 6, 8, 8,
    4, 4, 9, 10, 9,
    7, 7, 5, 8, 9, 5,
    4, 4, 12, 10, 12, 12, 12,
    4, 4, 9, 10, 9, 9, 12, 9,
    11, 11, 5, 8, 9, 5, 12, 9, 5,
    7, 7, 5, 8, 9, 5, 12, 9, 5, 5,
    11, 11, 5, 8, 9, 5, 12, 9, 5, 5, 5,
    4, 4, 9, 10, 9, 9, 12, 9, 9, 9, 9, 9,
    7, 7, 5, 8, 9, 5, 12, 9, 5, 5, 5, 9, 5,
)


def _opn(op: int, l: int, r: int) -> int:
    if l < r:
        l, r = r, l

    if op == O.mul:
        if l >= 2 and r == 0:
            return 3
        return 2

    if op == O.add:
        return _OADDTBL[(l + l * l) // 2 + r]
    return 2


def _refn(r: Ref, tn: ta.Mapping[int, Num], con: list[Con]) -> int:
    t = ref_type(r)
    if t == RTMP:
        if ref_val(r) == 0:
            return -(1 << 31)
        return tn.get(ref_val(r), NUM_TMP)[0]

    if t == RCON:
        c = con[ref_val(r)]
        if c.type == CBITS and c.bits in (8, 4, 2, 1):
            return 0
        return 1

    return -(1 << 31)


_MATCH: ta.Sequence[int] = (
    0, 0, 0, 0,
    1 << _POB,
    1 << _PBI1,
    (1 << _POB) | (1 << _POIS),
    (1 << _POB) | (1 << _POBI1),
    (1 << _PBI1) | (1 << _PBIS),
    (1 << _PBI1) | (1 << _POBI1),
    (1 << _PBI1) | (1 << _PBIS) | (1 << _POBI1) | (1 << _POBIS),
    (1 << _POB) | (1 << _POBI1) | (1 << _POBIS),
    (1 << _PBI1) | (1 << _POBI1) | (1 << _POBIS),
)

_MATCHER: ta.Mapping[int, ta.Sequence[int]] = frozendict({
    _PBI1: (1, 3, 1, 3, 2, 0),
    _PBIS: (
        5, 1, 8, 5, 27, 1, 5, 1, 2, 5, 13, 3, 1, 1, 3, 3, 3, 2, 0, 1,
        3, 3, 3, 2, 3, 1, 0, 1, 29,
    ),
    _POB: (1, 3, 0, 3, 1, 0),
    _POBI1: (
        5, 3, 9, 9, 10, 33, 12, 35, 45, 1, 5, 3, 11, 9, 7, 9, 4, 9,
        17, 1, 3, 0, 3, 1, 3, 2, 0, 3, 1, 1, 3, 0, 34, 1, 37, 1, 5, 2,
        5, 7, 2, 7, 8, 37, 29, 1, 3, 0, 1, 32,
    ),
    _POBIS: (
        5, 2, 10, 7, 11, 19, 49, 1, 1, 3, 3, 3, 2, 1, 3, 0, 3, 1, 0,
        1, 3, 0, 5, 1, 8, 5, 25, 1, 5, 1, 2, 5, 13, 3, 1, 1, 3, 3, 3,
        2, 0, 1, 3, 3, 3, 2, 26, 1, 51, 1, 5, 1, 6, 5, 9, 1, 3, 0, 51,
        3, 1, 1, 3, 0, 45,
    ),
    _POIS: (1, 3, 0, 1, 3, 3, 3, 2, 0),
})

# end of generated code
##


def noimm(r: Ref, fn: Fn) -> bool:
    if ref_type(r) != RCON:
        return False
    c = fn.con[ref_val(r)]
    if c.type == CADDR:
        # we only support the 'small' code model of the ABI, this means that we can always address data with
        # 32bits
        return False

    if c.type == CBITS:
        return c.bits < -(1 << 31) or c.bits > (1 << 31) - 1
    return die('invalid constant')


def hascon(r: Ref, fn: Fn) -> Con | None:
    if ref_type(r) == RCON:
        return fn.con[ref_val(r)]
    if ref_type(r) == RMEM:
        return fn.mem[ref_val(r)].offset
    return None


# What _sel does with an instruction, per op.
SXXX = 0  # no selection: an op that never reaches isel
SEMIT = 1  # emitted as it is, its arguments fixed
SLOAD = 2
SSTORE = 3
SNOP = 4
SCMP = 5
SDIV = 6
SSHIFT = 7
SUWTOF = 8
SULTOF = 9
SFTOU = 10
SALLOC = 11
SCASB = 12
SATOMIC_RMW = 13
SCMPXCHG = 14
SPOPCNT = 15
SVSPLAT = 16
SVRED = 17


def _selkind(op: int) -> int:
    if op in (O.div, O.rem, O.udiv, O.urem):
        return SDIV
    if op in (O.sar, O.shr, O.shl, O.rotl, O.rotr):
        return SSHIFT
    if op == O.popcnt:
        return SPOPCNT
    if op == O.uwtof:
        return SUWTOF
    if op == O.ultof:
        return SULTOF
    if op in (O.stoui, O.dtoui):
        return SFTOU
    if op == O.casb:
        return SCASB
    if O.xchgb <= op <= O.xaddl:
        return SATOMIC_RMW
    if O.cmpxchgb <= op <= O.cmpxchgl:
        return SCMPXCHG
    if op == O.nop:
        return SNOP
    if is_store(op) or is_vstore(op) or is_atomic_store(op):
        return SSTORE
    if is_load(op) or is_vload(op) or is_atomic_load(op):
        return SLOAD
    if O.vsplatl <= op <= O.vsplatb:
        return SVSPLAT
    if is_vred(op):
        return SVRED
    if is_vec(op):
        return SEMIT

    if op in (
            O.dbgloc,
            O.call,
            O.salloc,
            O.copy,
            O.add,
            O.sub,
            O.neg,
            O.mul,
            O.and_,
            O.or_,
            O.xor,
            O.xtest,
            O.stosi,
            O.dtosi,
            O.swtof,
            O.sltof,
            O.exts,
            O.sqrtd,
            O.retaddr,
            O.readtp,
            O.ctz,
            O.clz,
            O.bswap,
            O.fence,
            O.truncd,
            O.cast,
    ) or is_xsel(op) or is_ext(op):
        return SEMIT

    if op in (O.alloc4, O.alloc8, O.alloc16):
        return SALLOC
    if ISCMP[op][0]:
        return SCMP
    return SXXX


SELKIND: ta.Sequence[int] = tuple(_selkind(op) for op in range(NOP))

# the first of the addressing patterns _amatch tries, in its order, that a number matches (-1: none), and whether the
# number matches the displacement pattern _adisp folds
_FIRSTPAT: ta.Sequence[int] = tuple(
    next((pat for pat in (
        _POBIS,
        _POBI1,
        _PBIS,
        _POIS,
        _PBI1,
    ) if m & (1 << pat)), -1) for m in _MATCH
)
_HASPOB: ta.Sequence[bool] = tuple(bool(m & (1 << _POB)) for m in _MATCH)

ZFLAG: ta.Sequence[bool] = tuple(bool(o.zflag) for o in amd64_op())
LFLAG: ta.Sequence[bool] = tuple(bool(o.lflag) for o in amd64_op())
SHIFTS: ta.AbstractSet[int] = frozenset((O.shl, O.shr, O.sar))
MEM_CLOBBER: ta.Sequence[bool] = tuple(
    is_store(op) or is_vstore(op) or is_atomic_op(op) or op in (
        O.call,
        O.coldmap,
        O.salloc,
        O.blit0,
        O.blit1,
        O.vastart,
        O.vaarg,
    )
    for op in range(NOP)
)
FOLD_COMM_ALU: ta.AbstractSet[int] = frozenset((
    O.add,
    O.and_,
    O.or_,
    O.xor,
    O.mul,
))

RMW_ALU_MAP: ta.Mapping[int, int] = frozendict({
    O.add: O.xaddm,
    O.sub: O.xsubm,
    O.and_: O.xandm,
    O.or_: O.xorm,
    O.xor: O.xxorm,
})

XRMW_OPS: ta.AbstractSet[int] = frozenset(RMW_ALU_MAP.values())


def shift_sets_flags(i: Ins, fn: Fn) -> bool:
    r = i.arg1
    if ref_type(r) != RCON:
        return False
    c = fn.con[ref_val(r)]
    bits = c.bits
    return c.type == CBITS and type(bits) is int and (bits & (63 if i.cls == KL else 31)) != 0


# the ops _opn numbers; every other op's result is a plain temporary to the matchers (2)
_OPNOPS: ta.Sequence[bool] = tuple(op in (O.add, O.mul) for op in range(NOP))

OCALL = int(O.call)
OCOPY = int(O.copy)
OSEL0 = int(O.sel0)
OSEL1 = int(O.sel1)


def cmpswap(a0: Ref, op: int) -> bool:
    if op in (NCMPI + CFLT, NCMPI + CFLE):
        return True
    if op in (NCMPI + CFGT, NCMPI + CFGE):
        return False
    return ref_type(a0) == RCON


def anumber_global(gnum: dict[int, Num], fn: Fn) -> None:
    """
    Pre-populate 1-register 64-bit addressing expressions (`base +/- imm32`, `idx * 2/4/8`, `idx << 1/2/3`)
    across the whole function in RPO order so cross-block addresses fold into `[base + disp]` and
    `disp(base, idx, scale)` without increasing register pressure.
    """

    con = fn.con
    tmp = fn.tmp
    for b in fn.rpo[:fn.nblk]:
        for i in b.ins:
            if i.cls != KL:
                continue
            to = i.to
            if ref_type(to) != RTMP or ref_val(to) < TMP0:
                continue
            tt = tmp[ref_val(to)]
            if tt.ndef != 1 or tt.slot != -1:
                continue
            op = i.op
            l, r = i.arg0, i.arg1
            if op == O.add:
                if ref_type(l) == RCON:
                    l, r = r, l
                if ref_type(l) != RTMP or ref_val(l) < TMP0 or tmp[ref_val(l)].ndef != 1 or ref_type(r) != RCON:
                    continue
                c = con[ref_val(r)]
                if c.type != CBITS or type(c.bits) is not int or not -(1 << 31) <= c.bits <= (1 << 31) - 1:
                    continue
                nl = gnum.get(ref_val(l), NUM_TMP)[0]
                nr = 0 if c.bits in (8, 4, 2, 1) else 1
                gnum[ref_val(to)] = (_opn(O.add, nl, nr), nl, nr, l, r)

            elif op == O.sub:
                if ref_type(l) != RTMP or ref_val(l) < TMP0 or tmp[ref_val(l)].ndef != 1 or ref_type(r) != RCON:
                    continue
                c = con[ref_val(r)]
                if c.type != CBITS or type(c.bits) is not int or not -(1 << 31) < c.bits <= (1 << 31) - 1:
                    continue
                neg = -c.bits
                nl = gnum.get(ref_val(l), NUM_TMP)[0]
                nr_neg = 0 if neg in (8, 4, 2, 1) else 1
                gnum[ref_val(to)] = (_opn(O.add, nl, nr_neg), nl, nr_neg, l, get_con(neg, fn))

            elif op == O.mul:
                if ref_type(l) == RCON:
                    l, r = r, l
                if ref_type(l) != RTMP or ref_val(l) < TMP0 or tmp[ref_val(l)].ndef != 1 or ref_type(r) != RCON:
                    continue
                c = con[ref_val(r)]
                if c.type != CBITS or c.bits not in (2, 4, 8):
                    continue
                nl = gnum.get(ref_val(l), NUM_TMP)[0]
                gnum[ref_val(to)] = (_opn(O.mul, nl, 0), nl, 0, l, r)

            elif op == O.shl:
                if ref_type(l) != RTMP or ref_val(l) < TMP0 or tmp[ref_val(l)].ndef != 1 or ref_type(r) != RCON:
                    continue
                c = con[ref_val(r)]
                if c.type != CBITS or c.bits not in (1, 2, 3):
                    continue
                nl = gnum.get(ref_val(l), NUM_TMP)[0]
                if nl >= 2:
                    gnum[ref_val(to)] = (3, nl, 0, l, get_con(1 << c.bits, fn))


def anumber(tn: dict[int, Num], b: Blk, fn: Fn, saved: list[tuple[int, Num | None]] | None = None) -> None:
    con = fn.con
    for i in b.ins:
        to = i.to
        if ref_type(to) != RTMP:
            continue
        tv = ref_val(to)
        if tv == 0:
            continue
        op = i.op
        is_opn = _OPNOPS[op]
        if not is_opn and not ((op == O.shl or op == O.sub) and i.cls == KL):
            old = tn.get(tv)
            if old is not None:
                if saved is not None:
                    saved.append((tv, old))
                tn[tv] = NUM_TMP
            continue

        l, r = i.arg0, i.arg1
        # (_refn of each operand, in place: only for add/mul/KL-shl/KL-sub)
        t = ref_type(l)
        if t == RTMP:
            nl = tn.get(ref_val(l), NUM_TMP)[0] if ref_val(l) != 0 else -(1 << 31)

        elif t == RCON:
            c = con[ref_val(l)]
            nl = 0 if c.type == CBITS and c.bits in (8, 4, 2, 1) else 1

        else:
            nl = -(1 << 31)

        t = ref_type(r)
        if t == RTMP:
            nr = tn.get(ref_val(r), NUM_TMP)[0] if ref_val(r) != 0 else -(1 << 31)

        elif t == RCON:
            c = con[ref_val(r)]
            nr = 0 if c.type == CBITS and c.bits in (8, 4, 2, 1) else 1

        else:
            nr = -(1 << 31)

        entry: Num | None = None
        if is_opn:
            nv = _opn(op, nl, nr)
            if nv != 2:
                entry = (nv, nl, nr, l, r)

        elif op == O.shl and nl >= 2 and ref_type(r) == RCON:
            c = con[ref_val(r)]
            if c.type == CBITS and c.bits in (1, 2, 3):
                # Treat `shl %idx, 1/2/3` identically to `mul %idx, 2/4/8` for SIB scale matching.
                entry = (3, nl, 0, l, get_con(1 << c.bits, fn))

        elif op == O.sub and ref_type(r) == RCON:
            c = con[ref_val(r)]
            if c.type == CBITS and -(1 << 31) < c.bits <= (1 << 31) - 1:
                neg = -c.bits
                nr_neg = 0 if neg in (8, 4, 2, 1) else 1
                nv = _opn(O.add, nl, nr_neg)
                if nv != 2:
                    entry = (nv, nl, nr_neg, l, get_con(neg, fn))

        if entry is not None:
            if saved is not None:
                saved.append((tv, tn.get(tv)))
            tn[tv] = entry
        else:
            old = tn.get(tv)
            if old is not None:
                if saved is not None:
                    saved.append((tv, old))
                tn[tv] = NUM_TMP


def adisp(c: Con, tn: ta.Mapping[int, Num], r: Ref, fn: Fn, s: int) -> Ref:
    v = [R] * 2
    while ref_type(r) != RTMP or ref_val(r) != 0:
        check(ref_type(r) == RTMP)
        n = _refn(r, tn, fn.con)
        if not _HASPOB[n]:
            break
        runmatch(_MATCHER[_POB], tn, r, v)
        check(rtype(v[0]) == RCON)
        if not add_disp(c, fn.con[ref_val(v[0])], s):  # (qbe: `if (!addcon(...)) break;`)
            break
        r = v[1]

    return r


def add_disp(c0: Con, c1: Con, m: int) -> bool:
    # add_con for an addressing mode's displacement, refusing a sum outside 32 bits - a deliberate departure from
    # qbe (docs/50): qbe folds it and emits `BIG(%reg)`, which no assembler accepts (asm used to truncate it
    # silently). Refused, the addition stays an instruction, its constant loaded into a register.
    typ, sym, flt, bits = c0.type, c0.sym, c0.flt, c0.bits
    if not add_con(c0, c1, m):
        return False

    if c0.type == CBITS and (c0.bits < -(1 << 31) or c0.bits > (1 << 31) - 1):
        c0.type, c0.sym, c0.flt, c0.bits = typ, sym, flt, bits
        return False

    return True


def amatch(tn: ta.Mapping[int, Num], r: Ref, fn: Fn) -> Addr | None:
    """qbe amatch(): the addressing mode the sum r computes, or None."""

    if ref_type(r) != RTMP or ref_val(r) == 0:
        return None

    n = _refn(r, tn, fn.con)
    p = _FIRSTPAT[n]
    co = Con()
    s = 1
    if p >= 0:
        v = [R] * 4
        runmatch(_MATCHER[p], tn, r, v)
        ro, rb, ri, rs = v
        rb = adisp(co, tn, rb, fn, 1)
    else:
        ro = ri = rs = R
        rb = adisp(co, tn, r, fn, 1)
        if co.type != CUNDEF:
            # displacements were folded: what they are added to is matched on its own, and they go to its offset
            if ref_type(rb) == RTMP and ref_val(rb) != 0 and tn.get(ref_val(rb), NUM_TMP)[0] < 4:
                # (The usual sum, a temporary that is not one itself and a constant. That temporary matches as
                # _seladdr's first case does - itself, or its fast local's slot, and no offset - so the offset is
                # the displacements: co, which is in range and nobody else's.)
                sl = fn.tmp[ref_val(rb)].slot
                return Addr(co, rb if sl == -1 else SLOT(sl), R, 1)

            if (a := amatch(tn, rb, fn)) is not None:
                return a if add_disp(a.offset, co, 1) else None

    if not req(ro, R):
        check(rtype(ro) == RCON)
        c = fn.con[ref_val(ro)]
        if not add_disp(co, c, 1):
            return None

    if not req(rs, R):
        check(rtype(rs) == RCON)
        c = fn.con[ref_val(rs)]
        check(c.type == CBITS)
        s = c.bits

    if ref_type(ri) != RTMP or ref_val(ri) != 0:
        ri = adisp(co, tn, ri, fn, s)
    base = rb
    index = ri

    if rtype(ri) == RTMP and fn.tmp[ref_val(ri)].slot != -1:
        if s != 1 or fn.tmp[ref_val(rb)].slot != -1:
            return None
        base = ri
        index = rb

    if not req(base, R):
        check(rtype(base) == RTMP)
        sl = fn.tmp[ref_val(base)].slot
        if sl != -1:
            base = SLOT(sl)

    return Addr(co, base, index, s)
