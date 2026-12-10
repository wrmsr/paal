"""
amd64 instruction selection — the translation of qbe's ``amd64/isel.c``.

Checks constant placement, keeps immediates in 32 bits, exposes machine register constraints (division, shifts),
implements fast locals, and recognizes complex addressing modes through the mgen-generated matcher tables (transcribed
verbatim; interpreted by util.runmatch).

Invariant: the use counts that are used in _sel() must be sound.
"""
import sys
import typing as ta

from .. import dump
from ..check import check
from ..check import die
from ..check import err
from ..check import nn
from ..emit import stashbits
from ..ops import NOP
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
from ..types import CIEQ
from ..types import CINE
from ..types import CON_Z
from ..types import CUNDEF
from ..types import KD
from ..types import KL
from ..types import KS
from ..types import KW
from ..types import MEM
from ..types import NCMPI
from ..types import RCON
from ..types import RMEM
from ..types import RTMP
from ..types import SEXT
from ..types import SLOT
from ..types import STHR
from ..types import TMP
from ..types import TMP0
from ..types import Addr
from ..types import Blk
from ..types import Con
from ..types import Fn
from ..types import Ins
from ..types import R
from ..types import Ref
from ..types import Sym
from ..types import kbase
from ..types import kwide
from ..types import req
from ..types import rtype
from ..util import ISCMP
from ..util import NUM_TMP
from ..util import Context
from ..util import Num
from ..util import add_con
from ..util import argcls
from ..util import chuse
from ..util import cmpop
from ..util import emit
from ..util import get_con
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


def _refn(r: Ref, tn: ta.Mapping[int, Num], con: list[Con]) -> int:
    t = r.type
    if t == RTMP:
        if r.val == 0:
            return -(1 << 31)
        return tn.get(r.val, NUM_TMP)[0]

    if t == RCON:
        c = con[r.val]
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
    if r.type != RCON:
        return False
    c = fn.con[r.val]
    if c.type == CADDR:
        # we only support the 'small' code model of the ABI, this means that we can always address data with
        # 32bits
        return False

    if c.type == CBITS:
        return c.bits < -(1 << 31) or c.bits > (1 << 31) - 1
    return die('invalid constant')


def _hascon(r: Ref, fn: Fn) -> Con | None:
    if r.type == RCON:
        return fn.con[r.val]
    if r.type == RMEM:
        return fn.mem[r.val].offset
    return None


# What _sel does with an instruction, per op.
_SXXX = 0  # no selection: an op that never reaches isel
_SEMIT = 1  # emitted as it is, its arguments fixed
_SLOAD = 2
_SSTORE = 3
_SNOP = 4
_SCMP = 5
_SDIV = 6
_SSHIFT = 7
_SUWTOF = 8
_SULTOF = 9
_SFTOU = 10
_SALLOC = 11
_SCASB = 12


def _selkind(op: int) -> int:
    if op in (O.div, O.rem, O.udiv, O.urem):
        return _SDIV
    if op in (O.sar, O.shr, O.shl):
        return _SSHIFT
    if op == O.uwtof:
        return _SUWTOF
    if op == O.ultof:
        return _SULTOF
    if op in (O.stoui, O.dtoui):
        return _SFTOU
    if op == O.casb:
        return _SCASB
    if op == O.nop:
        return _SNOP
    if is_store(op) or op in (O.stlrl, O.stlrb):
        return _SSTORE
    if is_load(op) or op == O.ldarl:
        return _SLOAD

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
            O.truncd,
            O.cast,
    ) or is_xsel(op) or is_ext(op):
        return _SEMIT

    if op in (O.alloc4, O.alloc8, O.alloc16):
        return _SALLOC
    if ISCMP[op][0]:
        return _SCMP
    return _SXXX


_SELKIND: ta.Sequence[int] = tuple(_selkind(op) for op in range(NOP))

# the first of the addressing patterns _amatch tries, in its order, that a number matches (-1: none), and whether the
# number matches the displacement pattern _adisp folds
_FIRSTPAT: ta.Sequence[int] = tuple(
    next((pat for pat in (_POBIS, _POBI1, _PBIS, _POIS, _PBI1) if m & (1 << pat)), -1) for m in _MATCH
)
_HASPOB: ta.Sequence[bool] = tuple(bool(m & (1 << _POB)) for m in _MATCH)

_ZFLAG: ta.Sequence[bool] = tuple(bool(o.zflag) for o in amd64_op())
_LFLAG: ta.Sequence[bool] = tuple(bool(o.lflag) for o in amd64_op())
_SHIFTS: ta.AbstractSet[int] = frozenset((O.shl, O.shr, O.sar))
_MEM_CLOBBER: ta.Sequence[bool] = tuple(
    is_store(op) or op in (
        O.call, O.casb, O.xcasb, O.ldarl, O.stlrl, O.stlrb, O.salloc, O.blit0, O.blit1, O.vastart, O.vaarg,
    )
    for op in range(NOP)
)
_FOLD_COMM_ALU: ta.AbstractSet[int] = frozenset((O.add, O.and_, O.or_, O.xor, O.mul))


def _shift_sets_flags(i: Ins, fn: Fn) -> bool:
    r = i.arg[1]
    if r.type != RCON:
        return False
    c = fn.con[r.val]
    bits = c.bits
    return c.type == CBITS and type(bits) is int and (bits & (63 if i.cls == KL else 31)) != 0


# the ops _opn numbers; every other op's result is a plain temporary to the matchers (2)
_OPNOPS: ta.Sequence[bool] = tuple(op in (O.add, O.mul) for op in range(NOP))

_OCALL = int(O.call)
_OCOPY = int(O.copy)
_OSEL0 = int(O.sel0)
_OSEL1 = int(O.sel1)


class _Amd64Isel:
    def __init__(self, ctx: Context) -> None:
        super().__init__()

        self._ctx = ctx

    def _fixarg(self, r0: Ref, k: int, i: Ins | None, n: int, fn: Fn) -> Ref:
        """qbe fixarg(); n identifies which arg slot r0 came from (C compares the Ref pointer), -1 for phi args."""

        rt = r0.type
        if rt == RTMP:
            # (a temporary is the usual argument, and only one that names a fast local needs anything)
            if r0.val == 0:
                return r0
            s = fn.tmp[r0.val].slot
            if s == -1:
                return r0
            # load fast locals' addresses into temporaries right before the instruction
            r1 = new_tmp(self._ctx, 'isel', KL, fn)
            emit(self._ctx, O.addr, KL, r1, SLOT(s), R)
            return r1

        if rt != RCON and rt != RMEM:
            return r0

        ctx = self._ctx
        op = i.op if i is not None else _OCOPY
        if rt == RCON and k >> 1 == 0 and (cb := fn.con[r0.val]).type == CBITS:
            # An integer constant, the usual one. Of the cases below it can only be the three that follow, and is in
            # none of them most of the time.
            if op == _OCALL and n == 0:
                # use a temporary register so that we produce an indirect call
                r1 = new_tmp(ctx, 'isel', KL, fn)
                emit(ctx, O.copy, KL, r1, r0, R)
                return r1

            if op != _OCOPY and k == KL and (cb.bits < -(1 << 31) or cb.bits > (1 << 31) - 1):
                # load constants that do not fit in a 32bit signed integer into a long temporary
                r1 = new_tmp(ctx, 'isel', KL, fn)
                emit(ctx, O.copy, KL, r1, r0, R)
                return r1

            if is_xsel(op):
                check(i is not None)
                r1 = new_tmp(ctx, 'isel', nn(i).cls, fn)
                emit(ctx, O.copy, nn(i).cls, r1, r0, R)
                return r1

            return r0

        t_ = ctx.T
        r1 = r0
        if rt == RCON and kbase(k) == 1:
            fc = fn.con[r0.val]
            if fc.type == CBITS and fc.bits == 0:
                # +0.0 (all zero bits; not -0.0) zeroes an xmm register directly via xorps/xorpd, avoiding .rodata.
                if op == _OCOPY:
                    return CON_Z
                r1 = new_tmp(ctx, 'isel', k, fn)
                emit(ctx, O.copy, k, r1, CON_Z, R)
                return r1

            if fc.type == CBITS and ctx.options['textonly']:
                # Text-only JIT code cannot reference .rodata (.LfpN): materialize float bits via GPR -> XMM cast.
                ik = KL if kwide(k) else KW
                r1 = new_tmp(ctx, 'isel', k, fn)
                r2 = new_tmp(ctx, 'isel', ik, fn)
                emit(ctx, O.cast, k, r1, r2, R)
                emit(ctx, O.copy, ik, r2, new_con(Con(type=CBITS, bits=fc.bits), fn), R)
                return r1

            # load floating points from memory slots, they can't be used as immediates
            r1 = MEM(fn.nmem)
            a = fn.arena.alloc(Addr, fn.arena.alloc(Con))
            a.offset.type = CADDR
            nb = stashbits(ctx, fc.bits, 8 if kwide(k) else 4)
            # quote the name so that we do not add symbol prefixes on the apple target variant
            buf = f'"{t_.asloc}fp{nb}"'
            a.offset.sym = fn.arena.alloc(Sym, a.offset.sym.type, intern(ctx, buf))
            fn.mem.append(a)

        elif op == _OCALL and n == 0 and rt == RCON and fn.con[r0.val].type != CADDR:
            # use a temporary register so that we produce an indirect call
            r1 = new_tmp(ctx, 'isel', KL, fn)
            emit(ctx, O.copy, KL, r1, r0, R)

        elif op != _OCOPY and k == KL and _noimm(r0, fn):
            # load constants that do not fit in a 32bit signed integer into a long temporary
            r1 = new_tmp(ctx, 'isel', KL, fn)
            emit(ctx, O.copy, KL, r1, r0, R)

        elif (
                op != _OCALL
                and (c := _hascon(r0, fn)) is not None
                and c.type == CADDR
                and ((c.sym.type & SEXT) or (t_.apple and c.sym.type == STHR))
        ):
            r1 = new_tmp(ctx, 'isel', KL, fn)
            if c.bits:
                r2 = new_tmp(ctx, 'isel', KL, fn)
                cc = Con(type=CBITS, bits=c.bits)
                r3 = new_con(cc, fn)
                emit(ctx, O.add, KL, r1, r2, r3)
            else:
                r2 = r1

            if t_.apple and (c.sym.type & STHR):
                emit(ctx, O.copy, KL, r2, TMP(RAX), R)
                r2 = new_tmp(ctx, 'isel', KL, fn)
                r3 = new_tmp(ctx, 'isel', KL, fn)
                emit(ctx, O.call, 0, R, r3, CALL(17))
                emit(ctx, O.copy, KL, TMP(RDI), r2, R)
                emit(ctx, O.load, KL, r3, r2, R)

            cc = c.copy()
            cc.bits = 0
            r3 = new_con(cc, fn)
            emit(ctx, O.addr, KL, r2, r3, R)
            if rt == RMEM:
                m = fn.mem[r0.val]
                m.offset.type = CUNDEF
                m.base = r1
                r1 = r0

        elif (
                not (is_store(op) and n == 1) and
                not is_load(op) and
                op != _OCALL and
                rt == RCON and
                fn.con[r0.val].type == CADDR
        ):
            # turn address operands into lea/mov instructions
            r1 = new_tmp(ctx, 'isel', KL, fn)
            emit(ctx, O.addr, KL, r1, r0, R)

        elif rt == RMEM:
            # eliminate memory operands of the form $foo(%rip, ...)
            m = fn.mem[r0.val]
            if req(m.base, R) and m.offset.type == CADDR:
                rb = new_tmp(ctx, 'isel', KL, fn)
                emit(ctx, O.addr, KL, rb, new_con(m.offset.copy(), fn), R)
                m.offset.type = CUNDEF
                m.base = rb

        elif is_xsel(op):
            check(i is not None)
            r1 = new_tmp(ctx, 'isel', nn(i).cls, fn)
            emit(ctx, O.copy, nn(i).cls, r1, r0, R)

        return r1

    def _fixarg_at(self, i: Ins, n: int, k: int, fn: Fn) -> None:
        i.arg[n] = self._fixarg(i.arg[n], k, i, n, fn)

    def _seladdr(self, r0: Ref, tn: ta.Mapping[int, Num], fn: Fn) -> Ref:
        if r0.type == RTMP and r0.val != 0:
            if tn.get(r0.val, NUM_TMP)[0] < 4:
                # No pattern matches these numbers (_MATCH is 0: a temporary that is not a sum): the address is the
                # temporary itself, or its fast local's slot. As a base it is used as often as it was as an argument.
                t = fn.tmp[r0.val]
                s = t.slot
                ar = fn.arena
                if s == -1:
                    fn.mem.append(ar.alloc(Addr, ar.alloc(Con), r0, R, 1))
                else:
                    t.nuse -= 1
                    fn.mem.append(ar.alloc(Addr, ar.alloc(Con), SLOT(s), R, 1))

                return MEM(len(fn.mem) - 1)

            a = self._amatch(tn, r0, fn)
            if a is None:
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
        return arg[0].type == RCON

    def _load_matches(self, li: Ins, k: int, byte_ok: bool) -> bool:
        op = li.op
        if byte_ok:
            return op in (O.loadub, O.loadsb, O.loaduh, O.loadsh, O.loaduw, O.loadsw) or (
                op == O.load and li.cls in (KW, KL)
            )
        if op == O.load:
            return li.cls == k or (k == KW and li.cls == KL)
        if k == KW and op in (O.loaduw, O.loadsw):
            return True
        return False

    def _try_fold_load(
            self,
            target: Ins,
            arg_idx: int,
            k: int,
            b: Blk,
            emit_pos: int,
            tn: ta.Mapping[int, Num],
            fn: Fn,
            *,
            byte_ok: bool = False,
    ) -> bool:
        """Fold a single-use same-block load into an amd64 memory operand when no memory barrier intervenes."""

        r = target.arg[arg_idx]
        if r.type != RTMP or r.val < TMP0:
            return False
        t = fn.tmp[r.val]
        if t.nuse != 1 or t.bid != b.id or t.slot != -1 or t.def_ is None:
            return False
        li = t.def_
        if not self._load_matches(li, k, byte_ok):
            return False
        la = li.arg[0]
        use_con64 = False
        if la.type == RTMP and la.val >= TMP0:
            pass
        elif la.type == RCON:
            con = fn.con[la.val]
            if con.type == CBITS and type(con.bits) is int and (con.bits < -(1 << 31) or con.bits > (1 << 31) - 1):
                use_con64 = True
            else:
                return False
        else:
            return False

        ins = b.ins
        found = False
        for j in range(emit_pos - 1, -1, -1):
            ins_j = ins[j]
            if ins_j is li:
                found = True
                break
            if _MEM_CLOBBER[ins_j.op]:
                return False

        if not found:
            return False

        if use_con64:
            rbase = new_tmp(self._ctx, 'isel', KL, fn)
            emit(self._ctx, O.copy, KL, rbase, la, R)
            ar = fn.arena
            fn.mem.append(ar.alloc(Addr, ar.alloc(Con), rbase, R, 1))
            mref = MEM(len(fn.mem) - 1)
        else:
            mref = self._seladdr(la, tn, fn)
            if mref.type != RMEM:
                return False
        target.arg[arg_idx] = mref
        t.nuse = 0
        nopify(li)
        return True

    def _try_sel_byte_zero(
            self,
            b: Blk,
            r: Ref,
            c: int,
            emit_pos: int,
            tn: ta.Mapping[int, Num],
            fn: Fn,
    ) -> bool:
        """Fuse single-use same-block loadub/loadsb == 0 / != 0 into `cmpb $0, mem` (via xtest $0xFF, mem)."""

        if c not in (CIEQ, CINE) or r.type != RTMP or r.val < TMP0:
            return False
        t = fn.tmp[r.val]
        if t.nuse != 1 or t.bid != b.id or t.slot != -1 or t.def_ is None:
            return False
        if t.def_.op not in (O.loadub, O.loadsb):
            return False
        emit(self._ctx, O.xtest, KW, R, get_con(0xFF, fn), r)
        itest = self._ctx.insb[self._ctx.curi]
        if not self._try_fold_load(itest, 1, KW, b, emit_pos, tn, fn, byte_ok=True):
            self._ctx.curi += 1
            return False
        self._fixarg_at(itest, 0, KW, fn)
        self._fixarg_at(itest, 1, KW, fn)
        return True

    def _selcmp(
            self,
            arg: list[Ref],
            k: int,
            swap: bool,
            fn: Fn,
            b: Blk | None = None,
            emit_pos: int = 0,
            tn: ta.Mapping[int, Num] | None = None,
    ) -> None:
        ctx = self._ctx
        if swap:
            arg[0], arg[1] = arg[1], arg[0]
        emit(ctx, O.xcmp, k, R, arg[1], arg[0])
        icmp = ctx.insb[ctx.curi]
        if arg[0].type == RCON:
            check(k != KW)
            icmp.arg[1] = new_tmp(ctx, 'isel', k, fn)
            emit(ctx, O.copy, k, icmp.arg[1], arg[0], R)
            cur = ctx.insb[ctx.curi]
            self._fixarg_at(cur, 0, k, fn)

        folded = False
        if b is not None and tn is not None:
            if icmp.arg[0].type == RTMP:
                folded = self._try_fold_load(icmp, 0, k, b, emit_pos, tn, fn)
            if not folded and kbase(k) == 0 and icmp.arg[1].type == RTMP:
                self._try_fold_load(icmp, 1, k, b, emit_pos, tn, fn)

        self._fixarg_at(icmp, 0, k, fn)
        self._fixarg_at(icmp, 1, k, fn)

    def _sel(self, i: Ins, tn: ta.Mapping[int, Num], fn: Fn, b: Blk | None = None, idx: int = 0) -> None:  # noqa: C901
        """
        qbe sel(), of an instruction the caller gives up (qbe passes a copy): it is changed in place, and where it is
        emitted as it is, it is the instruction itself that goes to the buffer.
        """

        to = i.to
        tmp = fn.tmp
        if to.type == RTMP and to.val >= TMP0 and tmp[to.val].nuse == 0 and i.op not in (O.casb, O.ldarl):
            # an unused result, and no register among the operands
            a0, a1 = i.arg
            if not (a0.type == RTMP and 0 < a0.val < TMP0) and not (a1.type == RTMP and 0 < a1.val < TMP0):
                if a0.type == RTMP and a0.val != 0:
                    tmp[a0.val].nuse -= 1
                if a1.type == RTMP and a1.val != 0:
                    tmp[a1.val].nuse -= 1
                return

        kind = _SELKIND[i.op]
        if kind == _SEMIT:
            ctx = self._ctx
            curi = ctx.curi - 1
            if -curi > len(ctx.insb):
                ctx.grow_insb(-curi)
            ctx.curi = curi
            ctx.insb[curi] = i
            if b is not None:
                op = i.op
                k = i.cls
                if op in _FOLD_COMM_ALU:
                    a0, a1 = i.arg
                    if a0.type == RTMP and a0.val >= TMP0 and a1.type == RTMP and a1.val >= TMP0:
                        if not self._try_fold_load(i, 1, k, b, idx, tn, fn):
                            if self._try_fold_load(i, 0, k, b, idx, tn, fn):
                                i.arg[0], i.arg[1] = i.arg[1], i.arg[0]
                elif op == O.sub:
                    a0, a1 = i.arg
                    if a0.type == RTMP and a0.val >= TMP0 and a1.type == RTMP and a1.val >= TMP0:
                        self._try_fold_load(i, 1, k, b, idx, tn, fn)
                elif op == O.xtest:
                    a0, a1 = i.arg
                    byte_ok = (
                        a0.type == RCON
                        and fn.con[a0.val].type == CBITS
                        and (0 <= fn.con[a0.val].bits <= 127 or fn.con[a0.val].bits == 0xFF)
                    )
                    if a1.type == RTMP and a1.val >= TMP0:
                        if not self._try_fold_load(i, 1, k, b, idx, tn, fn, byte_ok=byte_ok):
                            if not byte_ok and a0.type == RTMP and a0.val >= TMP0:
                                if self._try_fold_load(i, 0, k, b, idx, tn, fn):
                                    i.arg[0], i.arg[1] = i.arg[1], i.arg[0]
            arg = i.arg
            acls = optab[i.op].argcls
            k = i.cls
            r = arg[0]
            if r.type != RTMP or tmp[r.val].slot != -1:
                arg[0] = self._fixarg(r, acls[0][k], i, 0, fn)
            r = arg[1]
            if r.type != RTMP or tmp[r.val].slot != -1:
                arg[1] = self._fixarg(r, acls[1][k], i, 1, fn)
            return

        if kind == _SLOAD:
            i.arg[0] = self._seladdr(i.arg[0], tn, fn)
            self._emit_table(i, fn)
            return

        if kind == _SSTORE:
            if i.arg[0].type == RCON:
                if i.op == O.stored:
                    i.op = O.storel
                if i.op == O.stores:
                    i.op = O.storew

            i.arg[1] = self._seladdr(i.arg[1], tn, fn)
            self._emit_table(i, fn)
            return

        if kind == _SNOP:
            return

        # (What the paths above emit has no fast local left as an argument - _fixarg has seen every one - so only what
        # the paths below emit is checked for one, at the end.)
        ctx = self._ctx
        i0 = ctx.curi
        k = i.cls
        if kind == _SDIV:
            if kbase(k) == 1:
                # (a float division: QBE's `if (KBASE(k) == 1) goto Emit`)
                self._emit_table(i, fn)
                return

            if i.op in (O.div, O.udiv):
                r0, r1 = TMP(RAX), TMP(RDX)
            else:
                r0, r1 = TMP(RDX), TMP(RAX)

            emit(ctx, O.copy, k, i.to, r0, R)
            emit(ctx, O.copy, k, R, r1, R)
            if i.arg[1].type == RCON:
                # immediates not allowed for divisions in x86
                r0 = new_tmp(ctx, 'isel', k, fn)
            else:
                r0 = i.arg[1]

            if fn.tmp[r0.val].slot != -1:
                err(ctx, f'unlikely argument %{fn.tmp[r0.val].name} in {optab[i.op].name}')

            if i.op in (O.div, O.rem):
                emit(ctx, O.xidiv, k, R, r0, R)
                emit(ctx, O.sign, k, TMP(RDX), TMP(RAX), R)
            else:
                emit(ctx, O.xdiv, k, R, r0, R)
                emit(ctx, O.copy, k, TMP(RDX), CON_Z, R)

            emit(ctx, O.copy, k, TMP(RAX), i.arg[0], R)
            cur = ctx.insb[ctx.curi]
            self._fixarg_at(cur, 0, k, fn)
            if i.arg[1].type == RCON:
                emit(ctx, O.copy, k, r0, i.arg[1], R)

        elif kind == _SCASB:
            check(i.arg[1].type == RCON and fn.con[i.arg[1].val].type == CBITS)
            packed = fn.con[i.arg[1].val].bits
            exp = packed & 0xFF
            des = (packed >> 8) & 0xFF
            addr_m = self._seladdr(i.arg[0], tn, fn)
            r_des = new_tmp(ctx, 'cas', KW, fn)
            emit(ctx, O.flagieq, KW, i.to, R, R)
            emit(ctx, O.copy, KW, R, TMP(RAX), R)
            emit(ctx, O.xcasb, KW, R, addr_m, r_des)
            cur = ctx.insb[ctx.curi]
            self._fixarg_at(cur, 0, KL, fn)
            emit(ctx, O.copy, KW, TMP(RAX), get_con(exp, fn), R)
            emit(ctx, O.copy, KW, r_des, get_con(des, fn), R)

        elif kind == _SSHIFT:
            r0 = i.arg[1]
            if r0.type == RCON:
                c = fn.con[r0.val]
                if c.type == CBITS and type(c.bits) is int:
                    mask = 63 if k == KL else 31
                    n = c.bits & mask
                    if n == 0:
                        i.op = O.copy
                        i.arg[1] = R
                    elif n != c.bits:
                        i.arg[1] = get_con(n, fn)
                    self._emit_table(i, fn)
                    return

            if r0.type == RTMP and fn.tmp[r0.val].slot != -1:
                err(ctx, f'unlikely argument %{fn.tmp[r0.val].name} in {optab[i.op].name}')
            i.arg[1] = TMP(RCX)
            emit(ctx, O.copy, KW, R, TMP(RCX), R)
            self._emiti(i)
            emit(ctx, O.copy, KW, TMP(RCX), r0, R)
            self._fixarg_at(i, 0, argcls(i, 0), fn)

        elif kind == _SUWTOF:
            r0 = new_tmp(ctx, 'utof', KL, fn)
            emit(ctx, O.sltof, k, i.to, r0, R)
            emit(ctx, O.extuw, KL, r0, i.arg[0], R)
            cur = ctx.insb[ctx.curi]
            self._fixarg_at(cur, 0, k, fn)

        elif kind == _SULTOF:
            # %mask =l and %arg.0, 1
            # %isbig =l shr %arg.0, 63
            # %divided =l shr %arg.0, %isbig
            # %or =l or %mask, %divided
            # %float =d sltof %or
            # %cast =l cast %float
            # %addend =l shl %isbig, 52
            # %sum =l add %cast, %addend
            # %result =d cast %sum
            r0 = new_tmp(ctx, 'utof', k, fn)
            if k == KS:
                kc, sh = KW, 23
            else:
                kc, sh = KL, 52

            tmps = (
                [new_tmp(ctx, 'utof', KL, fn) for _ in range(4)] +
                [new_tmp(ctx, 'utof', kc, fn) for _ in range(3)]
            )
            emit(ctx, O.cast, k, i.to, tmps[6], R)
            emit(ctx, O.add, kc, tmps[6], tmps[4], tmps[5])
            emit(ctx, O.shl, kc, tmps[5], tmps[1], get_con(sh, fn))
            emit(ctx, O.cast, kc, tmps[4], r0, R)
            emit(ctx, O.sltof, k, r0, tmps[3], R)
            emit(ctx, O.or_, KL, tmps[3], tmps[0], tmps[2])
            emit(ctx, O.shr, KL, tmps[2], i.arg[0], tmps[1])
            i2 = ctx.insb[ctx.curi]
            ctx.curi += 1
            self._sel(i2, tn, fn)
            emit(ctx, O.shr, KL, tmps[1], i.arg[0], get_con(63, fn))
            cur = ctx.insb[ctx.curi]
            self._fixarg_at(cur, 0, KL, fn)
            emit(ctx, O.and_, KL, tmps[0], i.arg[0], get_con(1, fn))
            cur = ctx.insb[ctx.curi]
            self._fixarg_at(cur, 0, KL, fn)

        elif kind == _SFTOU:
            if i.op == O.stoui:
                i.op = O.stosi
                kc = KS
                tmp4 = get_con(0xDF000000, fn)
            else:
                i.op = O.dtosi
                kc = KD
                tmp4 = get_con(0xC3E0000000000000, fn)

            if k == KW:
                r0 = new_tmp(ctx, 'ftou', KL, fn)
                emit(ctx, O.copy, KW, i.to, r0, R)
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
            r0 = new_tmp(ctx, 'ftou', kc, fn)
            tmps = [new_tmp(ctx, 'ftou', KL, fn) for _ in range(4)]
            emit(ctx, O.or_, KL, i.to, tmps[0], tmps[3])
            emit(ctx, O.and_, KL, tmps[3], tmps[2], tmps[1])
            emit(ctx, i.op, KL, tmps[2], r0, R)
            emit(ctx, O.add, kc, r0, tmp4, i.arg[0])
            i1 = ctx.insb[ctx.curi]  # _fixarg() can change curi
            self._fixarg_at(i1, 0, kc, fn)
            self._fixarg_at(i1, 1, kc, fn)
            emit(ctx, O.sar, KL, tmps[1], tmps[0], get_con(63, fn))
            emit(ctx, i.op, KL, tmps[0], i.arg[0], R)
            cur = ctx.insb[ctx.curi]
            self._fixarg_at(cur, 0, KL, fn)

        elif kind == _SALLOC:
            salloc(ctx, i.to, i.arg[0], fn)

        elif kind == _SCMP:
            _, kc, x = ISCMP[i.op]
            if x == NCMPI + CFEQ:
                # zf is set when operands are unordered, so we may have to check pf
                r0 = new_tmp(ctx, 'isel', KW, fn)
                r1 = new_tmp(ctx, 'isel', KW, fn)
                emit(ctx, O.and_, KW, i.to, r0, r1)
                emit(ctx, O.flagfo, k, r1, R, R)
                i.to = r0

            elif x == NCMPI + CFNE:
                r0 = new_tmp(ctx, 'isel', KW, fn)
                r1 = new_tmp(ctx, 'isel', KW, fn)
                emit(ctx, O.or_, KW, i.to, r0, r1)
                emit(ctx, O.flagfuo, k, r1, R, R)
                i.to = r0

            if b is not None and x in (CIEQ, CINE) and kc in (KW, KL):
                other = i.arg[0] if req(i.arg[1], CON_Z) else (i.arg[1] if req(i.arg[0], CON_Z) else R)
                if not req(other, R):
                    emit(ctx, O.flagieq + x, k, i.to, R, R)
                    if (
                            self._try_sel_and_test(b, other, kc, x, idx, idx, tn, fn)
                            or self._try_sel_byte_zero(b, other, x, idx, tn, fn)
                    ):
                        # Validate no fast local left, as at bottom of _sel
                        insb = ctx.insb
                        p = i0
                        while p > ctx.curi:
                            p -= 1
                            a0, a1 = insb[p].arg
                            if a0.type == RTMP and tmp[a0.val].slot != -1:
                                check(False)
                            if a1.type == RTMP and tmp[a1.val].slot != -1:
                                check(False)
                        return
                    ctx.curi += 1

            swap = self._cmpswap(i.arg, x)
            if swap:
                x = cmpop(x)
            emit(ctx, O.flagieq + x, k, i.to, R, R)
            self._selcmp(i.arg, kc, swap, fn, b, idx, tn)

        else:
            die(f'unknown instruction {optab[i.op].name}')

        insb = ctx.insb
        p = i0
        while p > ctx.curi:
            p -= 1
            a0, a1 = insb[p].arg
            if a0.type == RTMP and tmp[a0.val].slot != -1:
                check(False)
            if a1.type == RTMP and tmp[a1.val].slot != -1:
                check(False)

    def _emiti(self, i: Ins) -> None:
        # util.emiti without the copy, for an instruction _sel was given
        ctx = self._ctx
        curi = ctx.curi - 1
        if -curi > len(ctx.insb):
            ctx.grow_insb(-curi)
        ctx.curi = curi
        ctx.insb[curi] = i

    def _emit_table(self, i: Ins, fn: Fn) -> None:
        # the Emit: tail of qbe's sel()
        ctx = self._ctx
        curi = ctx.curi - 1
        if -curi > len(ctx.insb):
            ctx.grow_insb(-curi)
        ctx.curi = curi
        ctx.insb[curi] = i
        tmp = fn.tmp
        arg = i.arg
        acls = optab[i.op].argcls
        k = i.cls
        # (_fixarg leaves a temporary that names no fast local as it is: most arguments)
        r = arg[0]
        if r.type != RTMP or tmp[r.val].slot != -1:
            arg[0] = self._fixarg(r, acls[0][k], i, 0, fn)
        r = arg[1]
        if r.type != RTMP or tmp[r.val].slot != -1:
            arg[1] = self._fixarg(r, acls[1][k], i, 1, fn)

    def _flagi(self, b: Blk, i0: int, i: int, fn: Fn) -> int:
        """
        Index of the flag-setting instruction before position i, or -1.

        Not in qbe: a shift sets the flags only when its count is not zero - x86 leaves them as they were for a count
        of zero - so only a shift by a constant that is not zero modulo the width is one. A `jnz` on the result of a
        shift by a register took the branch the instruction *before* the shift had set up, when the count was zero.
        """

        ins = b.ins
        while i > i0:
            i -= 1
            op = ins[i].op
            if _ZFLAG[op]:
                if op in _SHIFTS and not _shift_sets_flags(ins[i], fn):
                    return -1
                return i

            if _LFLAG[op]:
                continue
            return -1

        return -1

    def _selsel(self, fn: Fn, b: Blk, idx: int, tn: ta.Mapping[int, Num]) -> int:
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
        fi = self._flagi(b, 0, isel0, fn)
        if fi != -1 and not ISCMP[b.ins[fi].op][0] and b.ins[fi].cls != KW:
            # jnz/sel0 tests the low 32 bits (KW); a 64-bit (KL) non-compare sets ZF from all 64 bits.
            fi = -1
        cr = [R, R]
        gencmp = False
        gencpy = False
        gentest: tuple[int, Ref, Ref] | None = None
        swap = False
        k = KW
        c = CINE
        if fi == -1 or not req(b.ins[fi].to, r):
            if (ta_res := self._find_and_test(b, r, KW, CINE, isel0, fn)) is not None:
                di, tk, ta0, ta1 = ta_res
                gentest = (tk, ta0, ta1)
                nopify(di)
            else:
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
                    fused = False
                    if t.nuse == 1 and c2 in (CIEQ, CINE) and k2 in (KW, KL):
                        other = (
                            fins.arg[0] if req(fins.arg[1], CON_Z)
                            else (fins.arg[1] if req(fins.arg[0], CON_Z) else R)
                        )
                        if not req(other, R) and (ta_res := self._find_and_test(b, other, k2, c2, fi, fn)) is not None:
                            di, tk, ta0, ta1 = ta_res
                            c = c2
                            gentest = (tk, ta0, ta1)
                            nopify(di)
                            nopify(fins)
                            fused = True

                    if not fused:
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

                if fins.cls == KL and fins.arg[0].type == RCON:
                    con = fn.con[fins.arg[0].val]
                    if con.type == CBITS and 0 <= con.bits <= 0x7FFFFFFF:
                        fins.cls = KW

            else:
                # since flags are not tracked in liveness, the result of the flag-setting instruction has to be marked
                # as live
                if t.nuse == 1:
                    gencpy = True

        # generate conditional moves
        isel1 = idx
        while isel0 < isel1:
            ins1 = b.ins[isel1]
            ins1.op = OXSEL + c
            self._sel(ins1, tn, fn)
            isel1 -= 1

        check(not (gencmp and gencpy))
        if gentest is not None:
            tk, ta0, ta1 = gentest
            emit(self._ctx, O.xtest, tk, R, ta0, ta1)
            itest = self._ctx.insb[self._ctx.curi]
            byte_ok = (
                itest.arg[0].type == RCON
                and fn.con[itest.arg[0].val].type == CBITS
                and 0 <= fn.con[itest.arg[0].val].bits <= 127
            )
            if itest.arg[1].type == RTMP and itest.arg[1].val >= TMP0:
                if not self._try_fold_load(itest, 1, tk, b, isel0, tn, fn, byte_ok=byte_ok):
                    if not byte_ok and itest.arg[0].type == RTMP and itest.arg[0].val >= TMP0:
                        if self._try_fold_load(itest, 0, tk, b, isel0, tn, fn):
                            itest.arg[0], itest.arg[1] = itest.arg[1], itest.arg[0]
            self._fixarg_at(itest, 0, tk, fn)
            self._fixarg_at(itest, 1, tk, fn)

        elif gencmp:
            self._selcmp(cr, k, swap, fn, b, isel0, tn)

        if gencpy:
            emit(self._ctx, O.copy, KW, R, r, R)
        nopify(b.ins[isel0])
        return isel0

    def _find_and_test(
            self,
            b: Blk,
            r: Ref,
            k: int,
            c: int,
            limit: int,
            fn: Fn,
    ) -> tuple[Ins, int, Ref, Ref] | None:
        """Find a single-use same-block `and` tested against zero that lowers directly to `xtest`."""

        if c not in (CIEQ, CINE) or k not in (KW, KL) or r.type != RTMP or r.val < TMP0:
            return None
        t = fn.tmp[r.val]
        if t.nuse != 1 or t.bid != b.id or t.def_ is None or t.def_.op != O.and_:
            return None
        di = t.def_
        # Locate di in b.ins[:limit] without crossing a call (which would extend operands across a call boundary).
        found = False
        for j in range(limit - 1, -1, -1):
            ins_j = b.ins[j]
            if ins_j is di:
                found = True
                break

            if ins_j.op == O.call:
                return None

        if not found:
            return None
        a0, a1 = di.arg
        if (a0.type == RTMP and 0 < a0.val < TMP0) or (a1.type == RTMP and 0 < a1.val < TMP0):
            return None
        if a0.type != RTMP and a1.type != RTMP:
            return None
        if a1.type == RCON:
            a0, a1 = a1, a0

        if a0.type == RCON:
            con = fn.con[a0.val]
            if con.type != CBITS:
                return None

            if di.cls == KL and k == KW:
                if not 0 <= con.bits <= 0x7FFFFFFF:
                    return None
                tk = KW

            elif di.cls == k:
                tk = KW if 0 <= con.bits <= 0x7FFFFFFF else k

            else:
                return None
        else:
            if di.cls != k:
                return None
            tk = k

        return di, tk, a0, a1

    def _try_sel_and_test(
            self,
            b: Blk,
            r: Ref,
            k: int,
            c: int,
            limit: int,
            emit_pos: int,
            tn: ta.Mapping[int, Num],
            fn: Fn,
    ) -> bool:
        """Fuse a single-use same-block `and` tested against zero into `xtest` (including KL `and` + KW test)."""

        res = self._find_and_test(b, r, k, c, limit, fn)
        if res is None:
            return False
        di, tk, a0, a1 = res
        emit(self._ctx, O.xtest, tk, R, a0, a1)
        itest = self._ctx.insb[self._ctx.curi]
        byte_ok = (
            itest.arg[0].type == RCON
            and fn.con[itest.arg[0].val].type == CBITS
            and 0 <= fn.con[itest.arg[0].val].bits <= 127
        )
        if itest.arg[1].type == RTMP and itest.arg[1].val >= TMP0:
            if not self._try_fold_load(itest, 1, tk, b, emit_pos, tn, fn, byte_ok=byte_ok):
                if not byte_ok and itest.arg[0].type == RTMP and itest.arg[0].val >= TMP0:
                    if self._try_fold_load(itest, 0, tk, b, emit_pos, tn, fn):
                        itest.arg[0], itest.arg[1] = itest.arg[1], itest.arg[0]
        self._fixarg_at(itest, 0, tk, fn)
        self._fixarg_at(itest, 1, tk, fn)
        nopify(di)
        return True

    def _seljmp(self, b: Blk, tn: ta.Mapping[int, Num], fn: Fn) -> None:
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

        fi = self._flagi(b, 0, b.nins, fn)
        if fi != -1 and not ISCMP[b.ins[fi].op][0] and b.ins[fi].cls != KW:
            # jnz tests the low 32 bits (KW); a 64-bit (KL) non-compare sets ZF from all 64 bits.
            fi = -1
        if fi == -1 or not req(b.ins[fi].to, r):
            if (
                    self._try_sel_and_test(b, r, KW, CINE, b.nins, b.nins, tn, fn)
                    or self._try_sel_byte_zero(b, r, CINE, b.nins, tn, fn)
            ):
                b.jmp.type = J.jfieq + CINE
                return

            self._selcmp([r, CON_Z], KW, False, fn, b, b.nins, tn)
            b.jmp.type = J.jfieq + CINE
            return

        fins = b.ins[fi]
        ok, k, c = is_cmp(fins.op)
        if ok and c != NCMPI + CFEQ and c != NCMPI + CFNE:  # see sel(), selsel()
            if t.nuse == 1 and c in (CIEQ, CINE) and k in (KW, KL):
                other = fins.arg[0] if req(fins.arg[1], CON_Z) else (fins.arg[1] if req(fins.arg[0], CON_Z) else R)
                if not req(other, R) and (
                        self._try_sel_and_test(b, other, k, c, fi, b.nins, tn, fn)
                        or self._try_sel_byte_zero(b, other, c, b.nins, tn, fn)
                ):
                    nopify(fins)
                    b.jmp.type = J.jfieq + c
                    return

            swap = self._cmpswap(fins.arg, c)
            if swap:
                c = cmpop(c)

            if t.nuse == 1:
                self._selcmp(fins.arg, k, swap, fn, b, b.nins, tn)
                nopify(fins)

            b.jmp.type = J.jfieq + c

        elif fins.op == O.and_ and t.nuse == 1 and (rtype(fins.arg[0]) == RTMP or rtype(fins.arg[1]) == RTMP):
            fins.op = O.xtest
            fins.to = R
            b.jmp.type = J.jfieq + CINE
            if rtype(fins.arg[1]) == RCON:
                fins.arg[0], fins.arg[1] = fins.arg[1], fins.arg[0]

            if fins.cls == KL and fins.arg[0].type == RCON:
                con = fn.con[fins.arg[0].val]
                if con.type == CBITS and 0 <= con.bits <= 0x7FFFFFFF:
                    fins.cls = KW

        else:
            # since flags are not tracked in liveness, the result of the flag-setting instruction has to be marked as
            # live
            if t.nuse == 1:
                emit(self._ctx, O.copy, KW, R, r, R)
            b.jmp.type = J.jfieq + CINE

    def _anumber_global(self, gnum: dict[int, Num], fn: Fn) -> None:
        """
        Pre-populate 1-register 64-bit addressing expressions (`base +/- imm32`, `idx * 2/4/8`, `idx << 1/2/3`)
        across the whole function in RPO order so cross-block addresses fold into `[base + disp]` and
        `disp(base, idx, scale)` without increasing register pressure.
        """

        con = fn.con
        tmp = fn.tmp
        get = gnum.get
        for b in fn.rpo[:fn.nblk]:
            for i in b.ins:
                if i.cls != KL:
                    continue
                to = i.to
                if to.type != RTMP or to.val < TMP0:
                    continue
                tt = tmp[to.val]
                if tt.ndef != 1 or tt.slot != -1:
                    continue
                op = i.op
                l, r = i.arg
                if op == O.add:
                    if l.type == RCON:
                        l, r = r, l
                    if l.type != RTMP or l.val < TMP0 or tmp[l.val].ndef != 1 or r.type != RCON:
                        continue
                    c = con[r.val]
                    if c.type != CBITS or type(c.bits) is not int or not -(1 << 31) <= c.bits <= (1 << 31) - 1:
                        continue
                    nl = get(l.val, NUM_TMP)[0]
                    nr = 0 if c.bits in (8, 4, 2, 1) else 1
                    gnum[to.val] = (_opn(O.add, nl, nr), nl, nr, l, r)

                elif op == O.sub:
                    if l.type != RTMP or l.val < TMP0 or tmp[l.val].ndef != 1 or r.type != RCON:
                        continue
                    c = con[r.val]
                    if c.type != CBITS or type(c.bits) is not int or not -(1 << 31) < c.bits <= (1 << 31) - 1:
                        continue
                    neg = -c.bits
                    nl = get(l.val, NUM_TMP)[0]
                    nr_neg = 0 if neg in (8, 4, 2, 1) else 1
                    gnum[to.val] = (_opn(O.add, nl, nr_neg), nl, nr_neg, l, get_con(neg, fn))

                elif op == O.mul:
                    if l.type == RCON:
                        l, r = r, l
                    if l.type != RTMP or l.val < TMP0 or tmp[l.val].ndef != 1 or r.type != RCON:
                        continue
                    c = con[r.val]
                    if c.type != CBITS or c.bits not in (2, 4, 8):
                        continue
                    nl = get(l.val, NUM_TMP)[0]
                    gnum[to.val] = (_opn(O.mul, nl, 0), nl, 0, l, r)

                elif op == O.shl:
                    if l.type != RTMP or l.val < TMP0 or tmp[l.val].ndef != 1 or r.type != RCON:
                        continue
                    c = con[r.val]
                    if c.type != CBITS or c.bits not in (1, 2, 3):
                        continue
                    nl = get(l.val, NUM_TMP)[0]
                    if nl >= 2:
                        gnum[to.val] = (3, nl, 0, l, get_con(1 << c.bits, fn))

    def _anumber(self, tn: dict[int, Num], b: Blk, fn: Fn, saved: list[tuple[int, Num | None]] | None = None) -> None:
        con = fn.con
        get = tn.get
        for i in b.ins:
            to = i.to
            if to.type != RTMP or to.val == 0:
                continue
            if saved is not None:
                saved.append((to.val, get(to.val)))
            l, r = i.arg
            # (_refn of each operand, in place: this is every instruction of the function)
            t = l.type
            if t == RTMP:
                nl = get(l.val, NUM_TMP)[0] if l.val != 0 else -(1 << 31)

            elif t == RCON:
                c = con[l.val]
                nl = 0 if c.type == CBITS and c.bits in (8, 4, 2, 1) else 1

            else:
                nl = -(1 << 31)

            t = r.type
            if t == RTMP:
                nr = get(r.val, NUM_TMP)[0] if r.val != 0 else -(1 << 31)

            elif t == RCON:
                c = con[r.val]
                nr = 0 if c.type == CBITS and c.bits in (8, 4, 2, 1) else 1

            else:
                nr = -(1 << 31)

            op = i.op
            if _OPNOPS[op]:
                tn[to.val] = (_opn(op, nl, nr), nl, nr, l, r)

            elif op == O.shl and i.cls == KL and nl >= 2 and r.type == RCON:
                c = con[r.val]
                if c.type == CBITS and c.bits in (1, 2, 3):
                    # Treat `shl %idx, 1/2/3` identically to `mul %idx, 2/4/8` for SIB scale matching.
                    tn[to.val] = (3, nl, 0, l, get_con(1 << c.bits, fn))
                else:
                    tn[to.val] = (2, nl, nr, l, r)

            elif op == O.sub and i.cls == KL and r.type == RCON:
                c = con[r.val]
                if c.type == CBITS and -(1 << 31) < c.bits <= (1 << 31) - 1:
                    neg = -c.bits
                    nr_neg = 0 if neg in (8, 4, 2, 1) else 1
                    tn[to.val] = (_opn(O.add, nl, nr_neg), nl, nr_neg, l, get_con(neg, fn))
                else:
                    tn[to.val] = (2, nl, nr, l, r)

            else:
                tn[to.val] = (2, nl, nr, l, r)

    def _adisp(self, c: Con, tn: ta.Mapping[int, Num], r: Ref, fn: Fn, s: int) -> Ref:
        v = [R] * 2
        while r.type != RTMP or r.val != 0:
            check(r.type == RTMP)
            n = _refn(r, tn, fn.con)
            if not _HASPOB[n]:
                break
            runmatch(_MATCHER[_POB], tn, r, v)
            check(rtype(v[0]) == RCON)
            if not self._add_disp(c, fn.con[v[0].val], s):  # (qbe: `if (!addcon(...)) break;`)
                break
            r = v[1]

        return r

    def _add_disp(self, c0: Con, c1: Con, m: int) -> bool:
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

    def _amatch(self, tn: ta.Mapping[int, Num], r: Ref, fn: Fn) -> Addr | None:
        """qbe amatch(): the addressing mode the sum r computes, or None."""

        if r.type != RTMP or r.val == 0:
            return None

        n = _refn(r, tn, fn.con)
        p = _FIRSTPAT[n]
        ar = fn.arena
        co = ar.alloc(Con)
        s = 1
        if p >= 0:
            v = [R] * 4
            runmatch(_MATCHER[p], tn, r, v)
            ro, rb, ri, rs = v
            rb = self._adisp(co, tn, rb, fn, 1)
        else:
            ro = ri = rs = R
            rb = self._adisp(co, tn, r, fn, 1)
            if co.type != CUNDEF:
                # displacements were folded: what they are added to is matched on its own, and they go to its offset
                if rb.type == RTMP and rb.val != 0 and tn.get(rb.val, NUM_TMP)[0] < 4:
                    # (The usual sum, a temporary that is not one itself and a constant. That temporary matches as
                    # _seladdr's first case does - itself, or its fast local's slot, and no offset - so the offset is
                    # the displacements: co, which is in range and nobody else's.)
                    sl = fn.tmp[rb.val].slot
                    return ar.alloc(Addr, co, rb if sl == -1 else SLOT(sl), R, 1)

                if (a := self._amatch(tn, rb, fn)) is not None:
                    return a if self._add_disp(a.offset, co, 1) else None

        if not req(ro, R):
            check(rtype(ro) == RCON)
            c = fn.con[ro.val]
            if not self._add_disp(co, c, 1):
                return None

        if not req(rs, R):
            check(rtype(rs) == RCON)
            c = fn.con[rs.val]
            check(c.type == CBITS)
            s = c.bits

        if ri.type != RTMP or ri.val != 0:
            ri = self._adisp(co, tn, ri, fn, s)
        base = rb
        index = ri

        if rtype(ri) == RTMP and fn.tmp[ri.val].slot != -1:
            if s != 1 or fn.tmp[rb.val].slot != -1:
                return None
            base = ri
            index = rb

        if not req(base, R):
            check(rtype(base) == RTMP)
            sl = fn.tmp[base.val].slot
            if sl != -1:
                base = SLOT(sl)

        return ar.alloc(Addr, co, base, index, s)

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
        ctx = self._ctx
        num: dict[int, Num] = {}
        self._anumber_global(num, fn)
        global_keys = set(num)
        saved: list[tuple[int, Num | None]] = []
        b_walk = fn.start
        while b_walk is not None:
            ctx.curi = 0
            for sb in (b_walk.s1, b_walk.s2):
                if sb is None:
                    break
                p = sb.phi
                while p is not None:
                    a = 0
                    while p.blk[a] is not b_walk:
                        a += 1
                        check(a < p.narg)

                    p.arg[a] = self._fixarg(p.arg[a], p.cls, None, -1, fn)
                    p = p.link

            saved.clear()
            self._anumber(num, b_walk, fn, saved)
            self._seljmp(b_walk, num, fn)
            ins = b_walk.ins
            idx = len(ins)
            while idx != 0:
                idx -= 1
                i = ins[idx]
                op = i.op
                if op == _OSEL0:
                    check(False)

                if op == _OSEL1:
                    idx = self._selsel(fn, b_walk, idx, num)
                else:
                    self._sel(i, num, fn, b_walk, idx)

            for k_sv, v_sv in reversed(saved):
                if v_sv is None:
                    num.pop(k_sv, None)
                else:
                    num[k_sv] = v_sv

            # (the instructions in the buffer become the block's own: nothing reads a slot before writing it)
            b_walk.ins = ctx.get_ins()
            b_walk = b_walk.link

        if global_keys:
            tmp = fn.tmp
            for b in reversed(fn.rpo[:fn.nblk]):
                if not any(
                        i.to.type == RTMP and i.to.val in global_keys and tmp[i.to.val].nuse == 0
                        for i in b.ins
                ):
                    continue
                out_ins: list[Ins] = []
                for i in reversed(b.ins):
                    if (
                            i.to.type == RTMP
                            and i.to.val in global_keys
                            and tmp[i.to.val].nuse == 0
                            and i.op in (O.add, O.sub, O.shl, O.mul)
                    ):
                        for ar in i.arg:
                            if ar.type == RTMP and ar.val >= TMP0:
                                tmp[ar.val].nuse -= 1
                        continue
                    out_ins.append(i)
                out_ins.reverse()
                b.ins = out_ins

        if ctx.debug['I']:
            sys.stderr.write('\n> After instruction selection:\n')
            dump.print_fn(ctx, fn, sys.stderr)


def amd64_isel(ctx: Context, fn: Fn) -> None:
    _Amd64Isel(ctx).amd64_isel(fn)
