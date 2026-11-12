"""
amd64 instruction selection — the translation of qbe's ``amd64/isel.c``.

Checks constant placement, keeps immediates in 32 bits, exposes machine register constraints (division, shifts),
implements fast locals, and recognizes complex addressing modes through the mgen-generated matcher tables
(transcribed verbatim; interpreted by util.runmatch).

Invariant: the use counts that are used in _sel() must be sound.
"""
import sys
import typing as ta

from ..cfg import iter_blks
from ..check import check
from ..check import die
from ..check import err
from ..check import nn
from ..emit import stashbits
from ..ops import OXSEL
from ..ops import J
from ..ops import O
from ..ops import is_ext
from ..ops import is_load
from ..ops import is_store
from ..ops import is_xsel
from ..ops import optab
from ..types import CADDR
from ..types import CALL
from ..types import CBITS
from ..types import CFEQ
from ..types import CFGE
from ..types import CFGT
from ..types import CFLE
from ..types import CFLT
from ..types import CFNE
from ..types import CINE
from ..types import CON_Z
from ..types import CUNDEF
from ..types import KD
from ..types import KL
from ..types import KS
from ..types import KW
from ..types import MEM
from ..types import NCMPI
from ..types import NINS
from ..types import RCON
from ..types import RMEM
from ..types import RTMP
from ..types import SEXT
from ..types import SLOT
from ..types import STHR
from ..types import TMP
from ..types import Addr
from ..types import Blk
from ..types import Con
from ..types import Fn
from ..types import Ins
from ..types import NumTable
from ..types import R
from ..types import Ref
from ..types import is_reg
from ..types import kbase
from ..types import kwide
from ..types import req
from ..types import rtype
from ..util import Context
from ..util import add_con
from ..util import argcls
from ..util import chuse
from ..util import cmpop
from ..util import emit
from ..util import emiti
from ..util import get_con
from ..util import idup
from ..util import intern
from ..util import is_cmp
from ..util import new_con
from ..util import new_tmp
from ..util import nopify
from ..util import runmatch
from ..util import salloc
from .targ import amd64_op
from .types import RAX
from .types import RCX
from .types import RDI
from .types import RDX


##


##
# mgen generated code
#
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


def _refn(r: Ref, tn: NumTable, con: list[Con]) -> int:
    if rtype(r) == RTMP:
        if not tn[r.val].n:
            tn[r.val].n = 2
        return tn[r.val].n
    if rtype(r) == RCON:
        if con[r.val].type != CBITS:
            return 1
        n = con[r.val].bits
        if n in (8, 4, 2, 1):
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

_MATCHER: ta.Mapping[int, ta.Sequence[int]] = {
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
}

# end of generated code
##


def _noimm(r: Ref, fn: Fn) -> bool:
    if rtype(r) != RCON:
        return False
    c = fn.con[r.val]
    if c.type == CADDR:
        # we only support the 'small' code model of the ABI, this means that we can always address data with
        # 32bits
        return False
    if c.type == CBITS:
        return c.bits < -(1 << 31) or c.bits > (1 << 31) - 1
    return die('invalid constant')


def _rslot(r: Ref, fn: Fn) -> int:
    if rtype(r) != RTMP:
        return -1
    return fn.tmp[r.val].slot


def _hascon(r: Ref, fn: Fn) -> Con | None:
    if rtype(r) == RCON:
        return fn.con[r.val]
    if rtype(r) == RMEM:
        return fn.mem[r.val].offset
    return None


class _Amd64Isel:
    def __init__(self, ctx: Context) -> None:
        super().__init__()

        self._ctx = ctx

    def _fixarg(self, r0: Ref, k: int, i: Ins | None, n: int, fn: Fn) -> Ref:
        """qbe fixarg(); n identifies which arg slot r0 came from (C compares the Ref pointer), -1 for phi args."""

        t_ = self._ctx.T
        r1 = r0
        s = _rslot(r0, fn)
        op = i.op if i is not None else O.copy
        if kbase(k) == 1 and rtype(r0) == RCON:
            # load floating points from memory slots, they can't be used as immediates
            r1 = MEM(fn.nmem)
            a = Addr()
            a.offset.type = CADDR
            nb = stashbits(self._ctx, fn.con[r0.val].bits, 8 if kwide(k) else 4)
            # quote the name so that we do not add symbol prefixes on the apple target variant
            buf = f'"{t_.asloc}fp{nb}"'
            a.offset.sym.id = intern(self._ctx, buf)
            fn.mem.append(a)
        elif op == O.call and n == 0 and rtype(r0) == RCON and fn.con[r0.val].type != CADDR:
            # use a temporary register so that we produce an indirect call
            r1 = new_tmp(self._ctx, 'isel', KL, fn)
            emit(self._ctx, O.copy, KL, r1, r0, R)
        elif op != O.copy and k == KL and _noimm(r0, fn):
            # load constants that do not fit in a 32bit signed integer into a long temporary
            r1 = new_tmp(self._ctx, 'isel', KL, fn)
            emit(self._ctx, O.copy, KL, r1, r0, R)
        elif s != -1:
            # load fast locals' addresses into temporaries right before the instruction
            r1 = new_tmp(self._ctx, 'isel', KL, fn)
            emit(self._ctx, O.addr, KL, r1, SLOT(s), R)
        elif (
                op != O.call
                and (c := _hascon(r0, fn)) is not None
                and c.type == CADDR
                and ((c.sym.type & SEXT) or (t_.apple and c.sym.type == STHR))
        ):
            r1 = new_tmp(self._ctx, 'isel', KL, fn)
            if c.bits:
                r2 = new_tmp(self._ctx, 'isel', KL, fn)
                cc = Con(type=CBITS, bits=c.bits)
                r3 = new_con(cc, fn)
                emit(self._ctx, O.add, KL, r1, r2, r3)
            else:
                r2 = r1
            if t_.apple and (c.sym.type & STHR):
                emit(self._ctx, O.copy, KL, r2, TMP(RAX), R)
                r2 = new_tmp(self._ctx, 'isel', KL, fn)
                r3 = new_tmp(self._ctx, 'isel', KL, fn)
                emit(self._ctx, O.call, 0, R, r3, CALL(17))
                emit(self._ctx, O.copy, KL, TMP(RDI), r2, R)
                emit(self._ctx, O.load, KL, r3, r2, R)
            cc = c.copy()
            cc.bits = 0
            r3 = new_con(cc, fn)
            emit(self._ctx, O.addr, KL, r2, r3, R)
            if rtype(r0) == RMEM:
                m = fn.mem[r0.val]
                m.offset.type = CUNDEF
                m.base = r1
                r1 = r0
        elif (
                not (is_store(op) and n == 1)
                and not is_load(op)
                and op != O.call
                and rtype(r0) == RCON
                and fn.con[r0.val].type == CADDR
        ):
            # turn address operands into lea/mov instructions
            r1 = new_tmp(self._ctx, 'isel', KL, fn)
            emit(self._ctx, O.addr, KL, r1, r0, R)
        elif rtype(r0) == RMEM:
            # eliminate memory operands of the form $foo(%rip, ...)
            m = fn.mem[r0.val]
            if req(m.base, R) and m.offset.type == CADDR:
                rt = new_tmp(self._ctx, 'isel', KL, fn)
                emit(self._ctx, O.addr, KL, rt, new_con(m.offset.copy(), fn), R)
                m.offset.type = CUNDEF
                m.base = rt
        elif is_xsel(op) and rtype(r0) == RCON:
            check(i is not None)
            r1 = new_tmp(self._ctx, 'isel', nn(i).cls, fn)
            emit(self._ctx, O.copy, nn(i).cls, r1, r0, R)
        return r1

    def _fixarg_at(self, i: Ins, n: int, k: int, fn: Fn) -> None:
        i.arg[n] = self._fixarg(i.arg[n], k, i, n, fn)

    def _seladdr(self, r0: Ref, tn: NumTable, fn: Fn) -> Ref:
        if rtype(r0) == RTMP:
            a = Addr()
            if not self._amatch(a, tn, r0, fn):
                return r0
            if not req(a.base, R) and a.offset.type == CADDR:
                # apple as does not support $foo(%r0, %r1, M); try to rewrite it or bail out if impossible
                if not req(a.index, R) or rtype(a.base) != RTMP:
                    return r0
                a.index = a.base
                a.scale = 1
                a.base = R
            chuse(r0, -1, fn)
            fn.mem.append(a)
            chuse(a.base, +1, fn)
            chuse(a.index, +1, fn)
            return MEM(fn.nmem - 1)
        return r0

    def _cmpswap(self, arg: list[Ref], op: int) -> bool:
        if op in (NCMPI + CFLT, NCMPI + CFLE):
            return True
        if op in (NCMPI + CFGT, NCMPI + CFGE):
            return False
        return rtype(arg[0]) == RCON

    def _selcmp(self, arg: list[Ref], k: int, swap: bool, fn: Fn) -> None:
        if swap:
            arg[0], arg[1] = arg[1], arg[0]
        emit(self._ctx, O.xcmp, k, R, arg[1], arg[0])
        icmp = self._ctx.insb[self._ctx.curi]
        if rtype(arg[0]) == RCON:
            check(k != KW)
            icmp.arg[1] = new_tmp(self._ctx, 'isel', k, fn)
            emit(self._ctx, O.copy, k, icmp.arg[1], arg[0], R)
            cur = self._ctx.insb[self._ctx.curi]
            self._fixarg_at(cur, 0, k, fn)
        self._fixarg_at(icmp, 0, k, fn)
        self._fixarg_at(icmp, 1, k, fn)

    def _sel(self, i: Ins, tn: NumTable | None, fn: Fn) -> None:  # noqa: C901
        if (
                rtype(i.to) == RTMP
                and not is_reg(i.to)
                and not is_reg(i.arg[0])
                and not is_reg(i.arg[1])
                and fn.tmp[i.to.val].nuse == 0
        ):
            chuse(i.arg[0], -1, fn)
            chuse(i.arg[1], -1, fn)
            return
        i0 = self._ctx.curi
        k = i.cls
        if i.op in (O.div, O.rem, O.udiv, O.urem) and kbase(k) != 1:
            if i.op in (O.div, O.udiv):
                r0, r1 = TMP(RAX), TMP(RDX)
            else:
                r0, r1 = TMP(RDX), TMP(RAX)
            emit(self._ctx, O.copy, k, i.to, r0, R)
            emit(self._ctx, O.copy, k, R, r1, R)
            if rtype(i.arg[1]) == RCON:
                # immediates not allowed for divisions in x86
                r0 = new_tmp(self._ctx, 'isel', k, fn)
            else:
                r0 = i.arg[1]
            if fn.tmp[r0.val].slot != -1:
                err(self._ctx, f'unlikely argument %{fn.tmp[r0.val].name} in {optab[i.op].name}')
            if i.op in (O.div, O.rem):
                emit(self._ctx, O.xidiv, k, R, r0, R)
                emit(self._ctx, O.sign, k, TMP(RDX), TMP(RAX), R)
            else:
                emit(self._ctx, O.xdiv, k, R, r0, R)
                emit(self._ctx, O.copy, k, TMP(RDX), CON_Z, R)
            emit(self._ctx, O.copy, k, TMP(RAX), i.arg[0], R)
            cur = self._ctx.insb[self._ctx.curi]
            self._fixarg_at(cur, 0, k, fn)
            if rtype(i.arg[1]) == RCON:
                emit(self._ctx, O.copy, k, r0, i.arg[1], R)
        elif i.op in (O.sar, O.shr, O.shl):
            r0 = i.arg[1]
            if rtype(r0) == RCON:
                self._emit_table(i, fn)
                return
            if fn.tmp[r0.val].slot != -1:
                err(self._ctx, f'unlikely argument %{fn.tmp[r0.val].name} in {optab[i.op].name}')
            i.arg[1] = TMP(RCX)
            emit(self._ctx, O.copy, KW, R, TMP(RCX), R)
            emiti(self._ctx, i)
            i1 = self._ctx.insb[self._ctx.curi]
            emit(self._ctx, O.copy, KW, TMP(RCX), r0, R)
            self._fixarg_at(i1, 0, argcls(i, 0), fn)
        elif i.op == O.uwtof:
            r0 = new_tmp(self._ctx, 'utof', KL, fn)
            emit(self._ctx, O.sltof, k, i.to, r0, R)
            emit(self._ctx, O.extuw, KL, r0, i.arg[0], R)
            cur = self._ctx.insb[self._ctx.curi]
            self._fixarg_at(cur, 0, k, fn)
        elif i.op == O.ultof:
            # %mask =l and %arg.0, 1
            # %isbig =l shr %arg.0, 63
            # %divided =l shr %arg.0, %isbig
            # %or =l or %mask, %divided
            # %float =d sltof %or
            # %cast =l cast %float
            # %addend =l shl %isbig, 52
            # %sum =l add %cast, %addend
            # %result =d cast %sum
            r0 = new_tmp(self._ctx, 'utof', k, fn)
            if k == KS:
                kc, sh = KW, 23
            else:
                kc, sh = KL, 52
            tmp = (
                [new_tmp(self._ctx, 'utof', KL, fn) for _ in range(4)] +
                [new_tmp(self._ctx, 'utof', kc, fn) for _ in range(3)]
            )
            emit(self._ctx, O.cast, k, i.to, tmp[6], R)
            emit(self._ctx, O.add, kc, tmp[6], tmp[4], tmp[5])
            emit(self._ctx, O.shl, kc, tmp[5], tmp[1], get_con(sh, fn))
            emit(self._ctx, O.cast, kc, tmp[4], r0, R)
            emit(self._ctx, O.sltof, k, r0, tmp[3], R)
            emit(self._ctx, O.or_, KL, tmp[3], tmp[0], tmp[2])
            emit(self._ctx, O.shr, KL, tmp[2], i.arg[0], tmp[1])
            i2 = self._ctx.insb[self._ctx.curi]
            self._ctx.curi += 1
            self._sel(i2, None, fn)
            emit(self._ctx, O.shr, KL, tmp[1], i.arg[0], get_con(63, fn))
            cur = self._ctx.insb[self._ctx.curi]
            self._fixarg_at(cur, 0, KL, fn)
            emit(self._ctx, O.and_, KL, tmp[0], i.arg[0], get_con(1, fn))
            cur = self._ctx.insb[self._ctx.curi]
            self._fixarg_at(cur, 0, KL, fn)
        elif i.op in (O.stoui, O.dtoui):
            if i.op == O.stoui:
                i.op = O.stosi
                kc = KS
                tmp4 = get_con(0xDF000000, fn)
            else:
                i.op = O.dtosi
                kc = KD
                tmp4 = get_con(0xC3E0000000000000, fn)
            if k == KW:
                r0 = new_tmp(self._ctx, 'ftou', KL, fn)
                emit(self._ctx, O.copy, KW, i.to, r0, R)
                i.cls = KL
                i.to = r0
                self._emit_table(i, fn)
                return
            # %try0 =l {s,d}tosi %fp
            # %mask =l sar %try0, 63
            #
            #    mask is all ones if the first try was oob, all zeroes o.w.
            #
            # %fps ={s,d} sub %fp, (1<<63)
            # %try1 =l {s,d}tosi %fps
            #
            # %tmp =l and %mask, %try1
            # %res =l or %tmp, %try0
            r0 = new_tmp(self._ctx, 'ftou', kc, fn)
            tmp = [new_tmp(self._ctx, 'ftou', KL, fn) for _ in range(4)]
            emit(self._ctx, O.or_, KL, i.to, tmp[0], tmp[3])
            emit(self._ctx, O.and_, KL, tmp[3], tmp[2], tmp[1])
            emit(self._ctx, i.op, KL, tmp[2], r0, R)
            emit(self._ctx, O.add, kc, r0, tmp4, i.arg[0])
            i1 = self._ctx.insb[self._ctx.curi]  # _fixarg() can change curi
            self._fixarg_at(i1, 0, kc, fn)
            self._fixarg_at(i1, 1, kc, fn)
            emit(self._ctx, O.sar, KL, tmp[1], tmp[0], get_con(63, fn))
            emit(self._ctx, i.op, KL, tmp[0], i.arg[0], R)
            cur = self._ctx.insb[self._ctx.curi]
            self._fixarg_at(cur, 0, KL, fn)
        elif i.op == O.nop:
            pass
        elif is_store(i.op):
            if rtype(i.arg[0]) == RCON:
                if i.op == O.stored:
                    i.op = O.storel
                if i.op == O.stores:
                    i.op = O.storew
            i.arg[1] = self._seladdr(i.arg[1], nn(tn), fn)
            self._emit_table(i, fn)
        elif is_load(i.op):
            i.arg[0] = self._seladdr(i.arg[0], nn(tn), fn)
            self._emit_table(i, fn)
        elif i.op in (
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
                O.truncd,
                O.cast,
        ) or is_xsel(i.op) or is_ext(i.op) or (i.op in (O.div, O.rem, O.udiv, O.urem) and kbase(k) == 1):
            # (a float division: QBE's `if (KBASE(k) == 1) goto Emit` - the integer forms are taken above)
            self._emit_table(i, fn)
        elif i.op in (O.alloc4, O.alloc8, O.alloc16):
            salloc(self._ctx, i.to, i.arg[0], fn)
        else:
            ok, kc, x = is_cmp(i.op)
            if ok:
                if x == NCMPI + CFEQ:
                    # zf is set when operands are unordered, so we may have to check pf
                    r0 = new_tmp(self._ctx, 'isel', KW, fn)
                    r1 = new_tmp(self._ctx, 'isel', KW, fn)
                    emit(self._ctx, O.and_, KW, i.to, r0, r1)
                    emit(self._ctx, O.flagfo, k, r1, R, R)
                    i.to = r0
                elif x == NCMPI + CFNE:
                    r0 = new_tmp(self._ctx, 'isel', KW, fn)
                    r1 = new_tmp(self._ctx, 'isel', KW, fn)
                    emit(self._ctx, O.or_, KW, i.to, r0, r1)
                    emit(self._ctx, O.flagfuo, k, r1, R, R)
                    i.to = r0
                swap = self._cmpswap(i.arg, x)
                if swap:
                    x = cmpop(x)
                emit(self._ctx, O.flagieq + x, k, i.to, R, R)
                self._selcmp(i.arg, kc, swap, fn)
            else:
                die(f'unknown instruction {optab[i.op].name}')

        p = i0
        while p > self._ctx.curi:
            p -= 1
            check(_rslot(self._ctx.insb[p].arg[0], fn) == -1)
            check(_rslot(self._ctx.insb[p].arg[1], fn) == -1)

    def _emit_table(self, i: Ins, fn: Fn) -> None:
        # the Emit: tail of qbe's sel()
        emiti(self._ctx, i)
        i1 = self._ctx.insb[self._ctx.curi]  # _fixarg() can change curi
        self._fixarg_at(i1, 0, argcls(i, 0), fn)
        self._fixarg_at(i1, 1, argcls(i, 1), fn)

    def _flagi(self, b: Blk, i0: int, i: int) -> int:
        """Index of the flag-setting instruction before position i, or -1."""

        while i > i0:
            i -= 1
            op = b.ins[i].op
            if amd64_op()[op].zflag:
                return i
            if amd64_op()[op].lflag:
                continue
            return -1
        return -1

    def _selsel(self, fn: Fn, b: Blk, idx: int, tn: NumTable) -> int:
        check(b.ins[idx].op == O.sel1)
        isel0 = idx
        while isel0 > 0:
            if b.ins[isel0].op == O.sel0:
                break
            check(b.ins[isel0].op == O.sel1)
            isel0 -= 1
        check(b.ins[isel0].op == O.sel0)
        r = b.ins[isel0].arg[0]
        check(rtype(r) == RTMP)
        t = fn.tmp[r.val]
        fi = self._flagi(b, 0, isel0)
        cr = [R, R]
        gencmp = False
        gencpy = False
        swap = False
        k = KW
        c = CINE
        if fi == -1 or not req(b.ins[fi].to, r):
            gencmp = True
            cr[0] = r
            cr[1] = CON_Z
        else:
            fins = b.ins[fi]
            ok, k2, c2 = is_cmp(fins.op)
            if ok:
                if c2 in (NCMPI + CFEQ, NCMPI + CFNE):
                    # these are selected as 'and' or 'or', so we check their result with Cine
                    c = CINE
                    if t.nuse == 1:
                        gencpy = True
                else:
                    k, c = k2, c2
                    swap = self._cmpswap(fins.arg, c)
                    if swap:
                        c = cmpop(c)
                    if t.nuse == 1:
                        gencmp = True
                        cr[0] = fins.arg[0]
                        cr[1] = fins.arg[1]
                        nopify(fins)
            elif fins.op == O.and_ and t.nuse == 1 and (rtype(fins.arg[0]) == RTMP or rtype(fins.arg[1]) == RTMP):
                fins.op = O.xtest
                fins.to = R
                if rtype(fins.arg[1]) == RCON:
                    fins.arg[0], fins.arg[1] = fins.arg[1], fins.arg[0]
            else:
                # since flags are not tracked in liveness, the result of the flag-setting instruction has to be
                # marked as live
                if t.nuse == 1:
                    gencpy = True
        # generate conditional moves
        isel1 = idx
        while isel0 < isel1:
            ins1 = b.ins[isel1]
            ins1.op = OXSEL + c
            self._sel(ins1.copy(), tn, fn)
            isel1 -= 1
        check(not (gencmp and gencpy))
        if gencmp:
            self._selcmp(cr, k, swap, fn)
        if gencpy:
            emit(self._ctx, O.copy, KW, R, r, R)
        nopify(b.ins[isel0])
        return isel0

    def _seljmp(self, b: Blk, fn: Fn) -> None:
        if b.jmp.type in (J.ret0, J.jmp, J.hlt):
            return
        check(b.jmp.type == J.jnz)
        r = b.jmp.arg
        t = fn.tmp[r.val]
        b.jmp.arg = R
        check(rtype(r) == RTMP)
        if b.s1 is b.s2:
            chuse(r, -1, fn)
            b.jmp.type = J.jmp
            b.s2 = None
            return
        fi = self._flagi(b, 0, b.nins)
        if fi == -1 or not req(b.ins[fi].to, r):
            self._selcmp([r, CON_Z], KW, False, fn)
            b.jmp.type = J.jfieq + CINE
            return
        fins = b.ins[fi]
        ok, k, c = is_cmp(fins.op)
        if ok and c != NCMPI + CFEQ and c != NCMPI + CFNE:  # see sel(), selsel()
            swap = self._cmpswap(fins.arg, c)
            if swap:
                c = cmpop(c)
            if t.nuse == 1:
                self._selcmp(fins.arg, k, swap, fn)
                nopify(fins)
            b.jmp.type = J.jfieq + c
        elif fins.op == O.and_ and t.nuse == 1 and (rtype(fins.arg[0]) == RTMP or rtype(fins.arg[1]) == RTMP):
            fins.op = O.xtest
            fins.to = R
            b.jmp.type = J.jfieq + CINE
            if rtype(fins.arg[1]) == RCON:
                fins.arg[0], fins.arg[1] = fins.arg[1], fins.arg[0]
        else:
            # since flags are not tracked in liveness, the result of the flag-setting instruction has to be marked
            # as live
            if t.nuse == 1:
                emit(self._ctx, O.copy, KW, R, r, R)
            b.jmp.type = J.jfieq + CINE

    def _anumber(self, tn: NumTable, b: Blk, con: list[Con]) -> None:
        for i in b.ins:
            if rtype(i.to) != RTMP:
                continue
            n = tn[i.to.val]
            n.l = i.arg[0]
            n.r = i.arg[1]
            n.nl = _refn(n.l, tn, con)
            n.nr = _refn(n.r, tn, con)
            n.n = _opn(i.op, n.nl, n.nr)

    def _adisp(self, c: Con, tn: NumTable, r: Ref, fn: Fn, s: int) -> Ref:
        v = [R] * 2
        while not req(r, R):
            check(rtype(r) == RTMP)
            n = _refn(r, tn, fn.con)
            if not (_MATCH[n] & (1 << _POB)):
                break
            runmatch(_MATCHER[_POB], tn, r, v)
            check(rtype(v[0]) == RCON)
            if not self._add_disp(c, fn.con[v[0].val], s):  # (qbe: `if (!addcon(...)) break;`)
                break
            r = v[1]
        return r

    def _add_disp(self, c0: Con, c1: Con, m: int) -> bool:
        # add_con for an addressing mode's displacement, refusing a sum outside 32 bits - a deliberate departure from
        # qbe (docs/50): qbe folds it and emits `BIG(%reg)`, which no assembler accepts (pyasm used to truncate it
        # silently). Refused, the addition stays an instruction, its constant loaded into a register.
        saved = c0.copy()
        if not add_con(c0, c1, m):
            return False
        if c0.type == CBITS and (c0.bits < -(1 << 31) or c0.bits > (1 << 31) - 1):
            c0.type, c0.sym, c0.flt, c0.bits = saved.type, saved.sym, saved.flt, saved.bits
            return False
        return True

    def _amatch(self, a: Addr, tn: NumTable, r: Ref, fn: Fn) -> bool:
        if rtype(r) != RTMP:
            return False

        n = _refn(r, tn, fn.con)
        v = [R] * 4
        p = -1
        for pat in (_POBIS, _POBI1, _PBIS, _POIS, _PBI1):
            if _MATCH[n] & (1 << pat):
                runmatch(_MATCHER[pat], tn, r, v)
                p = pat
                break
        if p < 0:
            v[1] = r

        co = Con()
        ro = v[0]
        rb = self._adisp(co, tn, v[1], fn, 1)
        ri = v[2]
        rs = v[3]
        s = 1

        if p < 0 and co.type != CUNDEF and self._amatch(a, tn, rb, fn):
            return self._add_disp(a.offset, co, 1)
        if not req(ro, R):
            check(rtype(ro) == RCON)
            c = fn.con[ro.val]
            if not self._add_disp(co, c, 1):
                return False
        if not req(rs, R):
            check(rtype(rs) == RCON)
            c = fn.con[rs.val]
            check(c.type == CBITS)
            s = c.bits
        ri = self._adisp(co, tn, ri, fn, s)
        a.offset = co
        a.base = rb
        a.index = ri
        a.scale = s

        if rtype(ri) == RTMP and fn.tmp[ri.val].slot != -1:
            if a.scale != 1 or fn.tmp[rb.val].slot != -1:
                return False
            a.base = ri
            a.index = rb
        if not req(a.base, R):
            check(rtype(a.base) == RTMP)
            s = fn.tmp[a.base.val].slot
            if s != -1:
                a.base = SLOT(s)
        return True

    def amd64_isel(self, fn: Fn) -> None:
        """Instruction selection; requires use counts (as given by parsing)."""

        # assign slots to fast allocs
        b = nn(fn.start)
        # specific to NAlign == 3 (or change n=4 and sz /= 4 below)
        al: int = O.alloc4
        n = 4
        while al <= O.alloc16:
            for i in b.ins:
                if i.op == al:
                    if rtype(i.arg[0]) != RCON:
                        break
                    sz = fn.con[i.arg[0].val].bits
                    if sz < 0 or sz >= (1 << 31) - 1 - 15:
                        err(self._ctx, f'invalid alloc size {sz}')
                    sz = (sz + n - 1) & -n
                    sz //= 4
                    if sz > (1 << 31) - 1 - fn.slot:
                        die('alloc too large')
                    fn.tmp[i.to.val].slot = fn.slot
                    fn.slot += sz
                    fn.salign = 2 + al - O.alloc4
                    nopify(i)
            al += 1
            n *= 2

        # process basic blocks
        num = NumTable()
        for b in iter_blks(fn):
            self._ctx.curi = NINS
            for sb in (b.s1, b.s2):
                if sb is None:
                    break
                p = sb.phi
                while p is not None:
                    a = 0
                    while p.blk[a] is not b:
                        a += 1
                        check(a < p.narg)
                    p.arg[a] = self._fixarg(p.arg[a], p.cls, None, -1, fn)
                    p = p.link
            num.reset()
            self._anumber(num, b, fn.con)
            self._seljmp(b, fn)
            idx = b.nins
            while idx != 0:
                idx -= 1
                check(b.ins[idx].op != O.sel0)
                if b.ins[idx].op == O.sel1:
                    idx = self._selsel(fn, b, idx, num)
                else:
                    self._sel(b.ins[idx].copy(), num, fn)
            idup(b, self._ctx.insb[self._ctx.curi:NINS])

        if self._ctx.debug['I']:
            from .. import parse  # deferred to avoid import cycle headaches

            sys.stderr.write('\n> After instruction selection:\n')
            parse.print_fn(self._ctx, fn, sys.stderr)


def amd64_isel(ctx: Context, fn: Fn) -> None:
    _Amd64Isel(ctx).amd64_isel(fn)
