"""
amd64 instruction selection - the translation of qbe's ``amd64/isel.c``.

Checks constant placement, keeps immediates in 32 bits, exposes machine register constraints (division, shifts),
implements fast locals, and recognizes complex addressing modes through the mgen-generated matcher tables (transcribed
verbatim; interpreted by util.runmatch).

Invariant: the use counts that are used in _sel() must be sound.
"""
import sys
import typing as ta

from .. import dump
from ..bits import MASK32
from ..bits import fits_symbol_offset
from ..cfg import uniq_blks
from ..check import check
from ..check import die
from ..check import err
from ..check import nn
from ..emit import stashbits
from ..ops import NOP
from ..ops import OXSEL
from ..ops import J
from ..ops import O
from ..ops import is_atomic_load
from ..ops import is_atomic_op
from ..ops import is_atomic_store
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
from ..types import INT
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
from ..types import ref_type
from ..types import ref_val
from ..types import req
from ..types import rsval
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
from ..util import emiti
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


def _noimm(r: Ref, fn: Fn) -> bool:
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


def _hascon(r: Ref, fn: Fn) -> Con | None:
    if ref_type(r) == RCON:
        return fn.con[ref_val(r)]
    if ref_type(r) == RMEM:
        return fn.mem[ref_val(r)].offset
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
_SATOMIC_RMW = 13
_SCMPXCHG = 14
_SPOPCNT = 15


def _selkind(op: int) -> int:
    if op in (O.div, O.rem, O.udiv, O.urem):
        return _SDIV
    if op in (O.sar, O.shr, O.shl, O.rotl, O.rotr):
        return _SSHIFT
    if op == O.popcnt:
        return _SPOPCNT
    if op == O.uwtof:
        return _SUWTOF
    if op == O.ultof:
        return _SULTOF
    if op in (O.stoui, O.dtoui):
        return _SFTOU
    if op == O.casb:
        return _SCASB
    if O.xchgb <= op <= O.xaddl:
        return _SATOMIC_RMW
    if O.cmpxchgb <= op <= O.cmpxchgl:
        return _SCMPXCHG
    if op == O.nop:
        return _SNOP
    if is_store(op) or is_atomic_store(op):
        return _SSTORE
    if is_load(op) or is_atomic_load(op):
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
            O.readtp,
            O.ctz,
            O.clz,
            O.bswap,
            O.fence,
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
    next((pat for pat in (
        _POBIS,
        _POBI1,
        _PBIS,
        _POIS,
        _PBI1,
    ) if m & (1 << pat)), -1) for m in _MATCH
)
_HASPOB: ta.Sequence[bool] = tuple(bool(m & (1 << _POB)) for m in _MATCH)

_ZFLAG: ta.Sequence[bool] = tuple(bool(o.zflag) for o in amd64_op())
_LFLAG: ta.Sequence[bool] = tuple(bool(o.lflag) for o in amd64_op())
_SHIFTS: ta.AbstractSet[int] = frozenset((O.shl, O.shr, O.sar))
_MEM_CLOBBER: ta.Sequence[bool] = tuple(
    is_store(op) or is_atomic_op(op) or op in (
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
_FOLD_COMM_ALU: ta.AbstractSet[int] = frozenset((
    O.add,
    O.and_,
    O.or_,
    O.xor,
    O.mul,
))

_RMW_ALU_MAP: ta.Mapping[int, int] = frozendict({
    O.add: O.xaddm,
    O.sub: O.xsubm,
    O.and_: O.xandm,
    O.or_: O.xorm,
    O.xor: O.xxorm,
})

_XRMW_OPS: ta.AbstractSet[int] = frozenset(_RMW_ALU_MAP.values())


def _shift_sets_flags(i: Ins, fn: Fn) -> bool:
    r = i.arg1
    if ref_type(r) != RCON:
        return False
    c = fn.con[ref_val(r)]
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
        self._next_jt = 0

    def _fixarg(self, r0: Ref, k: int, i: Ins | None, n: int, fn: Fn) -> Ref:
        """qbe fixarg(); n identifies which arg slot r0 came from (C compares the Ref pointer), -1 for phi args."""

        rt = ref_type(r0)
        if rt == RTMP:
            # (a temporary is the usual argument, and only one that names a fast local needs anything)
            if ref_val(r0) == 0:
                return r0
            s = fn.tmp[ref_val(r0)].slot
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
        if rt == RCON and k >> 1 == 0 and (cb := fn.con[ref_val(r0)]).type == CBITS:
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

            if is_xsel(op) or op in (O.ctz, O.clz, O.popcnt):
                check(i is not None)
                r1 = new_tmp(ctx, 'isel', nn(i).cls, fn)
                emit(ctx, O.copy, nn(i).cls, r1, r0, R)
                return r1

            return r0

        t_ = ctx.T
        r1 = r0
        if rt == RCON and kbase(k) == 1:
            fc = fn.con[ref_val(r0)]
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
            a = Addr(Con())
            a.offset.type = CADDR
            nb = stashbits(ctx, fc.bits, 8 if kwide(k) else 4)
            # quote the name so that we do not add symbol prefixes on the apple target variant
            buf = f'"{t_.asloc}fp{nb}"'
            a.offset.sym = Sym(a.offset.sym.type, intern(ctx, buf))
            fn.mem.append(a)

        elif op == _OCALL and n == 0 and rt == RCON and fn.con[ref_val(r0)].type != CADDR:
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
                and (
                    (c.sym.type & SEXT) or
                    (t_.apple and c.sym.type == STHR) or
                    not fits_symbol_offset(c.bits)
                )
        ):
            r1 = new_tmp(ctx, 'isel', KL, fn)
            if c.bits:
                r2 = new_tmp(ctx, 'isel', KL, fn)
                # The addend is applied after the GOT load. It may need a register itself.
                add = Ins(O.add, KL, r1, r2, get_con(c.bits, fn))
                emiti(ctx, add, copy=False)
                self._fixarg_at(add, 1, KL, fn)
            else:
                r2 = r1

            if t_.apple and (c.sym.type & STHR):
                fn.leaf = False  # the TLV resolver needs a call-aligned stack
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
                m = fn.mem[ref_val(r0)]
                m.offset.type = CUNDEF
                m.base = r1
                r1 = r0

        elif (
                not ((is_store(op) or op in _XRMW_OPS) and n == 1) and
                not is_load(op) and
                op != _OCALL and
                rt == RCON and
                fn.con[ref_val(r0)].type == CADDR
        ):
            # turn address operands into lea/mov instructions
            r1 = new_tmp(ctx, 'isel', KL, fn)
            emit(ctx, O.addr, KL, r1, r0, R)

        elif rt == RMEM:
            # eliminate memory operands of the form $foo(%rip, ...)
            m = fn.mem[ref_val(r0)]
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
        if n == 0:
            i.arg0 = self._fixarg(i.arg0, k, i, 0, fn)
        else:
            i.arg1 = self._fixarg(i.arg1, k, i, 1, fn)

    def _seladdr(self, r0: Ref, tn: ta.Mapping[int, Num], fn: Fn) -> Ref:
        if ref_type(r0) == RTMP and ref_val(r0) != 0:
            if tn.get(ref_val(r0), NUM_TMP)[0] < 4:
                # No pattern matches these numbers (_MATCH is 0: a temporary that is not a sum): the address is the
                # temporary itself, or its fast local's slot. As a base it is used as often as it was as an argument.
                t = fn.tmp[ref_val(r0)]
                s = t.slot
                if s == -1:
                    fn.mem.append(Addr(Con(), r0, R, 1))
                else:
                    t.nuse -= 1
                    fn.mem.append(Addr(Con(), SLOT(s), R, 1))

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

    def _cmpswap(self, a0: Ref, op: int) -> bool:
        if op in (NCMPI + CFLT, NCMPI + CFLE):
            return True
        if op in (NCMPI + CFGT, NCMPI + CFGE):
            return False
        return ref_type(a0) == RCON

    def _load_matches(self, li: Ins, k: int, byte_ok: bool) -> bool:
        op = li.op
        if byte_ok:
            return (
                op in (O.loadub, O.loadsb, O.loaduh, O.loadsh, O.loaduw, O.loadsw) or
                (op == O.load and li.cls in (KW, KL))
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

        r = target.arg0 if arg_idx == 0 else target.arg1
        if ref_type(r) != RTMP or ref_val(r) < TMP0:
            return False
        t = fn.tmp[ref_val(r)]
        if t.nuse != 1 or t.bid != b.id or t.slot != -1 or t.def_ is None:
            return False
        li = t.def_
        if not self._load_matches(li, k, byte_ok):
            return False
        la = li.arg0
        use_con64 = False
        if ref_type(la) == RTMP and ref_val(la) >= TMP0:
            pass
        elif ref_type(la) == RCON:
            con = fn.con[ref_val(la)]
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
            fn.mem.append(Addr(Con(), rbase, R, 1))
            mref = MEM(len(fn.mem) - 1)
        else:
            mref = self._seladdr(la, tn, fn)
            if ref_type(mref) != RMEM:
                return False
        if arg_idx == 0:
            target.arg0 = mref
        else:
            target.arg1 = mref
        t.nuse = 0
        nopify(li)
        return True

    def _try_fold_rmw(
            self,
            i: Ins,
            b: Blk,
            idx: int,
            tn: ta.Mapping[int, Num],
            fn: Fn,
    ) -> bool:
        """
        Fold a single-use same-block `load; add/sub/and/or/xor; store` to the same address into one amd64
        memory-destination RMW instruction (`addq $1, 16(%rdi)` etc.).
        """

        if i.op not in (O.storew, O.storel):
            return False

        k = KW if i.op == O.storew else KL
        r1 = i.arg0
        if ref_type(r1) != RTMP or ref_val(r1) < TMP0:
            return False

        tmp = fn.tmp
        t1 = tmp[ref_val(r1)]
        if t1.nuse != 1 or t1.bid != b.id or t1.slot != -1 or t1.def_ is None:
            return False

        ai = t1.def_
        if ai.cls != k:
            return False

        xop = _RMW_ALU_MAP.get(ai.op)
        if xop is None:
            return False

        # Locate `ai` before `i` with no memory clobber or flag-setting instruction in between.
        bins = b.ins
        ai_idx = -1
        for j in range(idx - 1, -1, -1):
            ins_j = bins[j]
            if ins_j is ai:
                ai_idx = j
                break

            op_j = ins_j.op
            if _MEM_CLOBBER[op_j] or _ZFLAG[op_j] or ISCMP[op_j][0]:
                return False

        if ai_idx < 0:
            return False

        # Find which operand of `ai` is the single-use matching load from `i.arg1`.
        addr = i.arg1
        candidates: tuple[tuple[Ref, Ref], ...] = (
            ((ai.arg0, ai.arg1),)
            if ai.op == O.sub else
            ((ai.arg0, ai.arg1), (ai.arg1, ai.arg0))
        )
        matched: tuple[Ins, int, Ref] | None = None
        for r0, rhs in candidates:
            if req(r0, rhs) or ref_type(r0) != RTMP or ref_val(r0) < TMP0:
                continue

            t0 = tmp[ref_val(r0)]
            if t0.nuse != 1 or t0.bid != b.id or t0.slot != -1 or t0.def_ is None:
                continue

            li = t0.def_
            if k == KL:
                if li.op != O.load or li.cls != KL:
                    continue

            else:
                if li.op not in (O.load, O.loadsw, O.loaduw) or li.cls != KW:
                    continue

            if not req(li.arg0, addr):
                continue

            if ref_type(rhs) == RTMP and 0 < ref_val(rhs) < TMP0:
                continue

            if ref_type(rhs) == RCON and fn.con[ref_val(rhs)].type != CBITS:
                continue

            matched = (li, ref_val(r0), rhs)
            break

        if matched is None:
            return False

        li, r0_val, rhs = matched

        # Verify `li` precedes `ai` with no intervening memory clobber.
        found_li = False
        for j in range(ai_idx - 1, -1, -1):
            ins_j = bins[j]
            if ins_j is li:
                found_li = True
                break

            if _MEM_CLOBBER[ins_j.op]:
                return False

        if not found_li:
            return False

        mref = self._seladdr(addr, tn, fn)
        rmw = Ins(xop, k, R, rhs, mref)
        self._emit_table(rmw, fn)

        tmp[r0_val].nuse = 0
        t1.nuse = 0
        if ref_type(addr) == RTMP and ref_val(addr) >= TMP0:
            tmp[ref_val(addr)].nuse -= 1

        nopify(ai)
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

        if c not in (CIEQ, CINE) or ref_type(r) != RTMP or ref_val(r) < TMP0:
            return False
        t = fn.tmp[ref_val(r)]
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
            a0: Ref,
            a1: Ref,
            k: int,
            swap: bool,
            fn: Fn,
            b: Blk | None = None,
            emit_pos: int = 0,
            tn: ta.Mapping[int, Num] | None = None,
    ) -> None:
        ctx = self._ctx
        if swap:
            a0, a1 = a1, a0
        emit(ctx, O.xcmp, k, R, a1, a0)
        icmp = ctx.insb[ctx.curi]
        if ref_type(a0) == RCON:
            check(k != KW)
            icmp.arg1 = new_tmp(ctx, 'isel', k, fn)
            emit(ctx, O.copy, k, icmp.arg1, a0, R)
            cur = ctx.insb[ctx.curi]
            self._fixarg_at(cur, 0, k, fn)

        folded = False
        if b is not None and tn is not None:
            if ref_type(icmp.arg0) == RTMP:
                folded = self._try_fold_load(icmp, 0, k, b, emit_pos, tn, fn)
            if not folded and kbase(k) == 0 and ref_type(icmp.arg1) == RTMP:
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
        if (
                ref_type(to) == RTMP and ref_val(to) >= TMP0
                and tmp[ref_val(to)].nuse == 0 and not is_atomic_op(i.op)
        ):
            # an unused result, and no register among the operands
            a0, a1 = i.arg0, i.arg1
            if (
                    not (ref_type(a0) == RTMP and 0 < ref_val(a0) < TMP0) and
                    not (ref_type(a1) == RTMP and 0 < ref_val(a1) < TMP0)
            ):
                if ref_type(a0) == RTMP and ref_val(a0) != 0:
                    tmp[ref_val(a0)].nuse -= 1
                if ref_type(a1) == RTMP and ref_val(a1) != 0:
                    tmp[ref_val(a1)].nuse -= 1
                return

        if i.op == O.coldmap:
            site = fn.cold_sites[rsval(i.arg0)]
            svals = site.vals
            for vi in range(len(svals)):
                vr = svals[vi]
                if ref_type(vr) == RTMP and (rv := ref_val(vr)) >= TMP0:
                    sl = fn.tmp[rv].slot
                    if sl != -1:
                        if not site.val_is_addr:
                            site.val_is_addr = [False] * len(svals)
                        svals[vi] = SLOT(sl)
                        site.val_is_addr[vi] = True
            emiti(self._ctx, i)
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
                    a0, a1 = i.arg0, i.arg1
                    if ref_type(a0) == RTMP and ref_val(a0) >= TMP0 and ref_type(a1) == RTMP and ref_val(a1) >= TMP0:
                        if not self._try_fold_load(i, 1, k, b, idx, tn, fn):
                            if self._try_fold_load(i, 0, k, b, idx, tn, fn):
                                i.arg0, i.arg1 = i.arg1, i.arg0
                elif op == O.sub:
                    a0, a1 = i.arg0, i.arg1
                    if ref_type(a0) == RTMP and ref_val(a0) >= TMP0 and ref_type(a1) == RTMP and ref_val(a1) >= TMP0:
                        self._try_fold_load(i, 1, k, b, idx, tn, fn)
                elif op == O.xtest:
                    a0, a1 = i.arg0, i.arg1
                    byte_ok = (
                        ref_type(a0) == RCON
                        and fn.con[ref_val(a0)].type == CBITS
                        and (0 <= fn.con[ref_val(a0)].bits <= 127 or fn.con[ref_val(a0)].bits == 0xFF)
                    )
                    if ref_type(a1) == RTMP and ref_val(a1) >= TMP0:
                        if not self._try_fold_load(i, 1, k, b, idx, tn, fn, byte_ok=byte_ok):
                            if not byte_ok and ref_type(a0) == RTMP and ref_val(a0) >= TMP0:
                                if self._try_fold_load(i, 0, k, b, idx, tn, fn):
                                    i.arg0, i.arg1 = i.arg1, i.arg0
            acls = optab[i.op].argcls
            k = i.cls
            r = i.arg0
            if ref_type(r) != RTMP or tmp[ref_val(r)].slot != -1:
                i.arg0 = self._fixarg(r, acls[0][k], i, 0, fn)
            r = i.arg1
            if ref_type(r) != RTMP or tmp[ref_val(r)].slot != -1:
                i.arg1 = self._fixarg(r, acls[1][k], i, 1, fn)
            return

        if kind == _SLOAD:
            i.arg0 = self._seladdr(i.arg0, tn, fn)
            self._emit_table(i, fn)
            return

        if kind == _SSTORE:
            if b is not None and self._try_fold_rmw(i, b, idx, tn, fn):
                return

            if ref_type(i.arg0) == RCON:
                if i.op == O.stored:
                    i.op = O.storel
                if i.op == O.stores:
                    i.op = O.storew

            i.arg1 = self._seladdr(i.arg1, tn, fn)
            self._emit_table(i, fn)
            return

        if kind == _SNOP:
            return

        # (What the paths above emit has no fast local left as an argument - _fixarg has seen every one - so only what
        # the paths below emit is checked for one, at the end.)
        ctx = self._ctx
        i0 = ctx.curi
        if kind == _SDIV:
            if not self._sel_div(i, fn):
                return
        elif kind == _SCASB:
            self._sel_casb(i, tn, fn)
        elif kind == _SATOMIC_RMW:
            self._sel_atomic_rmw(i, tn, fn)
        elif kind == _SCMPXCHG:
            self._sel_cmpxchg(i, tn, fn)
        elif kind == _SSHIFT:
            if not self._sel_shift(i, fn):
                return
        elif kind == _SPOPCNT:
            if not self._sel_popcnt(i, fn):
                return
        elif kind == _SUWTOF:
            r0 = new_tmp(ctx, 'utof', KL, fn)
            emit(ctx, O.sltof, i.cls, i.to, r0, R)
            emit(ctx, O.extuw, KL, r0, i.arg0, R)
            self._fixarg_at(ctx.insb[ctx.curi], 0, i.cls, fn)
        elif kind == _SULTOF:
            self._sel_ultof(i, tn, fn)
        elif kind == _SFTOU:
            if not self._sel_ftou(i, fn):
                return
        elif kind == _SALLOC:
            salloc(ctx, i.to, i.arg0, fn)
        elif kind == _SCMP:
            self._sel_cmp(i, tn, fn, b, idx)
        else:
            die(f'unknown instruction {optab[i.op].name}')

        insb = ctx.insb
        p = i0
        while p > ctx.curi:
            p -= 1
            a0, a1 = insb[p].arg0, insb[p].arg1
            if ref_type(a0) == RTMP and tmp[ref_val(a0)].slot != -1:
                check(False)
            if ref_type(a1) == RTMP and tmp[ref_val(a1)].slot != -1:
                check(False)

    def _sel_div(self, i: Ins, fn: Fn) -> bool:
        ctx = self._ctx
        k = i.cls
        if kbase(k) == 1:
            # (a float division: QBE's `if (KBASE(k) == 1) goto Emit`)
            self._emit_table(i, fn)
            return False

        if i.op in (O.div, O.udiv):
            r0, r1 = TMP(RAX), TMP(RDX)
        else:
            r0, r1 = TMP(RDX), TMP(RAX)

        emit(ctx, O.copy, k, i.to, r0, R)
        emit(ctx, O.copy, k, R, r1, R)
        if ref_type(i.arg1) == RCON:
            # immediates not allowed for divisions in x86
            r0 = new_tmp(ctx, 'isel', k, fn)
        else:
            r0 = i.arg1

        if fn.tmp[ref_val(r0)].slot != -1:
            err(ctx, f'unlikely argument %{fn.tmp[ref_val(r0)].name} in {optab[i.op].name}')

        if i.op in (O.div, O.rem):
            emit(ctx, O.xidiv, k, R, r0, R)
            emit(ctx, O.sign, k, TMP(RDX), TMP(RAX), R)
        else:
            emit(ctx, O.xdiv, k, R, r0, R)
            emit(ctx, O.copy, k, TMP(RDX), CON_Z, R)

        emit(ctx, O.copy, k, TMP(RAX), i.arg0, R)
        self._fixarg_at(ctx.insb[ctx.curi], 0, k, fn)
        if ref_type(i.arg1) == RCON:
            emit(ctx, O.copy, k, r0, i.arg1, R)
        return True

    def _sel_casb(self, i: Ins, tn: ta.Mapping[int, Num], fn: Fn) -> None:
        ctx = self._ctx
        check(ref_type(i.arg1) == RCON and fn.con[ref_val(i.arg1)].type == CBITS)
        packed = fn.con[ref_val(i.arg1)].bits
        exp = packed & 0xFF
        des = (packed >> 8) & 0xFF
        addr_m = self._seladdr(i.arg0, tn, fn)
        r_des = new_tmp(ctx, 'cas', KW, fn)
        if i.to != R:
            emit(ctx, O.flagieq, KW, i.to, R, R)
        emit(ctx, O.copy, KW, R, TMP(RAX), R)
        emit(ctx, O.xcasb, KW, R, addr_m, r_des)
        self._fixarg_at(ctx.insb[ctx.curi], 0, KL, fn)
        emit(ctx, O.copy, KW, TMP(RAX), get_con(exp, fn), R)
        emit(ctx, O.copy, KW, r_des, get_con(des, fn), R)

    _ATOMIC_RMW_MAP: ta.ClassVar[ta.Mapping[int, tuple[int, int]]] = frozendict({
        O.xchgb: (O.xxchgb, KW),
        O.xchgh: (O.xxchgh, KW),
        O.xchgw: (O.xxchgw, KW),
        O.xchgl: (O.xxchgl, KL),
        O.xaddb: (O.xxaddb, KW),
        O.xaddh: (O.xxaddh, KW),
        O.xaddw: (O.xxaddw, KW),
        O.xaddl: (O.xxaddl, KL),
    })

    _CMPXCHG_MAP: ta.ClassVar[ta.Mapping[int, tuple[int, int, int, int]]] = frozendict({
        O.cmpxchgb: (O.xcmpxchgb, O.loadub, KW, 1),
        O.cmpxchgh: (O.xcmpxchgh, O.loaduh, KW, 2),
        O.cmpxchgw: (O.xcmpxchgw, O.loaduw, KW, 4),
        O.cmpxchgl: (O.xcmpxchgl, O.load, KL, 8),
    })

    def _sel_atomic_rmw(self, i: Ins, tn: ta.Mapping[int, Num], fn: Fn) -> None:
        ctx = self._ctx
        xop, k = self._ATOMIC_RMW_MAP[i.op]
        addr_m = self._seladdr(i.arg1, tn, fn)
        emit(ctx, O.copy, k, i.to, TMP(RAX), R)
        emit(ctx, xop, k, R, addr_m, R)
        self._fixarg_at(ctx.insb[ctx.curi], 0, KL, fn)
        emit(ctx, O.copy, k, TMP(RAX), i.arg0, R)
        self._fixarg_at(ctx.insb[ctx.curi], 0, k, fn)

    def _sel_cmpxchg(self, i: Ins, tn: ta.Mapping[int, Num], fn: Fn) -> None:
        ctx = self._ctx
        xop, load_op, k, stride = self._CMPXCHG_MAP[i.op]
        addr_m = self._seladdr(i.arg0, tn, fn)
        r_pair = i.arg1
        if ref_type(r_pair) != RTMP or fn.tmp[ref_val(r_pair)].slot != -1:
            r_p0 = new_tmp(ctx, 'casp', KL, fn)
        else:
            r_p0 = r_pair
        r_p1 = new_tmp(ctx, 'casp', KL, fn)
        r_des = new_tmp(ctx, 'cas', k, fn)

        emit(ctx, O.copy, k, i.to, TMP(RAX), R)
        emit(ctx, xop, k, R, addr_m, r_des)
        self._fixarg_at(ctx.insb[ctx.curi], 0, KL, fn)
        emit(ctx, load_op, k, TMP(RAX), r_p0, R)
        emit(ctx, load_op, k, r_des, r_p1, R)
        emit(ctx, O.add, KL, r_p1, r_p0, get_con(stride, fn))
        if r_p0 != r_pair:
            emit(ctx, O.copy, KL, r_p0, r_pair, R)
            self._fixarg_at(ctx.insb[ctx.curi], 0, KL, fn)

    def _sel_popcnt(self, i: Ins, fn: Fn) -> bool:
        ctx = self._ctx
        if ctx.T.popcnt:
            self._emit_table(i, fn)
            return False

        # Portable baseline fallback (x86-64-v1 without POPCNT): branchless 12-op multiply-SWAR popcount.
        k = i.cls
        x = i.arg0
        seq: list[Ins] = []
        if ref_type(x) != RTMP or fn.tmp[ref_val(x)].slot != -1:
            rx = new_tmp(ctx, 'pop', k, fn)
            seq.append(Ins(O.copy, k, rx, x, R))
        else:
            rx = x

        if k == KL:
            c5 = get_con(0x5555555555555555, fn)
            c3_val = 0x3333333333333333
            c0f = get_con(0x0F0F0F0F0F0F0F0F, fn)
            c01 = get_con(0x0101010101010101, fn)
            sh_final = 56
            rm3 = new_tmp(ctx, 'pop', KL, fn)
            seq.append(Ins(O.copy, KL, rm3, get_con(c3_val, fn), R))
            c3: Ref = rm3
        else:
            c5 = get_con(0x55555555, fn)
            c3 = get_con(0x33333333, fn)
            c0f = get_con(0x0F0F0F0F, fn)
            c01 = get_con(0x01010101, fn)
            sh_final = 24

        t1 = new_tmp(ctx, 'pop', k, fn)
        t2 = new_tmp(ctx, 'pop', k, fn)
        x1 = new_tmp(ctx, 'pop', k, fn)
        t3 = new_tmp(ctx, 'pop', k, fn)
        t4 = new_tmp(ctx, 'pop', k, fn)
        t5 = new_tmp(ctx, 'pop', k, fn)
        x2 = new_tmp(ctx, 'pop', k, fn)
        t6 = new_tmp(ctx, 'pop', k, fn)
        t7 = new_tmp(ctx, 'pop', k, fn)
        x3 = new_tmp(ctx, 'pop', k, fn)
        t8 = new_tmp(ctx, 'pop', k, fn)

        seq.extend((
            Ins(O.shr, k, t1, rx, get_con(1, fn)),
            Ins(O.and_, k, t2, t1, c5),
            Ins(O.sub, k, x1, rx, t2),
            Ins(O.and_, k, t3, x1, c3),
            Ins(O.shr, k, t4, x1, get_con(2, fn)),
            Ins(O.and_, k, t5, t4, c3),
            Ins(O.add, k, x2, t3, t5),
            Ins(O.shr, k, t6, x2, get_con(4, fn)),
            Ins(O.add, k, t7, x2, t6),
            Ins(O.and_, k, x3, t7, c0f),
            Ins(O.mul, k, t8, x3, c01),
            Ins(O.shr, k, i.to, t8, get_con(sh_final, fn)),
        ))

        for sub in reversed(seq):
            self._emit_table(sub, fn)

        return True

    def _sel_shift(self, i: Ins, fn: Fn) -> bool:
        ctx = self._ctx
        k = i.cls
        r0 = i.arg1
        if ref_type(r0) == RCON:
            c = fn.con[ref_val(r0)]
            if c.type == CBITS and type(c.bits) is int:
                mask = 63 if k == KL else 31
                n = c.bits & mask
                if n == 0:
                    i.op = O.copy
                    i.arg1 = R
                elif n != c.bits:
                    i.arg1 = get_con(n, fn)
                self._emit_table(i, fn)
                return False

        if ref_type(r0) == RTMP and fn.tmp[ref_val(r0)].slot != -1:
            err(ctx, f'unlikely argument %{fn.tmp[ref_val(r0)].name} in {optab[i.op].name}')
        i.arg1 = TMP(RCX)
        emit(ctx, O.copy, KW, R, TMP(RCX), R)
        self._emiti(i)
        emit(ctx, O.copy, KW, TMP(RCX), r0, R)
        self._fixarg_at(i, 0, argcls(i, 0), fn)
        return True

    def _sel_ultof(self, i: Ins, tn: ta.Mapping[int, Num], fn: Fn) -> None:
        # %mask =l and %arg.0, 1
        # %isbig =l shr %arg.0, 63
        # %divided =l shr %arg.0, %isbig
        # %or =l or %mask, %divided
        # %float =d sltof %or
        # %cast =l cast %float
        # %addend =l shl %isbig, 52
        # %sum =l add %cast, %addend
        # %result =d cast %sum
        ctx = self._ctx
        k = i.cls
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
        emit(ctx, O.shr, KL, tmps[2], i.arg0, tmps[1])
        i2 = ctx.insb[ctx.curi]
        ctx.curi += 1
        self._sel(i2, tn, fn)
        emit(ctx, O.shr, KL, tmps[1], i.arg0, get_con(63, fn))
        self._fixarg_at(ctx.insb[ctx.curi], 0, KL, fn)
        emit(ctx, O.and_, KL, tmps[0], i.arg0, get_con(1, fn))
        self._fixarg_at(ctx.insb[ctx.curi], 0, KL, fn)

    def _sel_ftou(self, i: Ins, fn: Fn) -> bool:
        ctx = self._ctx
        k = i.cls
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
            return False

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
        emit(ctx, O.add, kc, r0, tmp4, i.arg0)
        i1 = ctx.insb[ctx.curi]  # _fixarg() can change curi
        self._fixarg_at(i1, 0, kc, fn)
        self._fixarg_at(i1, 1, kc, fn)
        emit(ctx, O.sar, KL, tmps[1], tmps[0], get_con(63, fn))
        emit(ctx, i.op, KL, tmps[0], i.arg0, R)
        self._fixarg_at(ctx.insb[ctx.curi], 0, KL, fn)
        return True

    def _sel_cmp(self, i: Ins, tn: ta.Mapping[int, Num], fn: Fn, b: Blk | None, idx: int) -> None:
        ctx = self._ctx
        k = i.cls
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
            other = i.arg0 if req(i.arg1, CON_Z) else (i.arg1 if req(i.arg0, CON_Z) else R)
            if not req(other, R):
                emit(ctx, O.flagieq + x, k, i.to, R, R)
                if (
                        self._try_sel_and_test(b, other, kc, x, idx, idx, tn, fn)
                        or self._try_sel_byte_zero(b, other, x, idx, tn, fn)
                ):
                    return
                ctx.curi += 1

        swap = self._cmpswap(i.arg0, x)
        if swap:
            x = cmpop(x)
        emit(ctx, O.flagieq + x, k, i.to, R, R)
        self._selcmp(i.arg0, i.arg1, kc, swap, fn, b, idx, tn)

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
        acls = optab[i.op].argcls
        k = i.cls
        # (_fixarg leaves a temporary that names no fast local as it is: most arguments)
        r = i.arg0
        if ref_type(r) != RTMP or tmp[ref_val(r)].slot != -1:
            i.arg0 = self._fixarg(r, acls[0][k], i, 0, fn)
        r = i.arg1
        if ref_type(r) != RTMP or tmp[ref_val(r)].slot != -1:
            i.arg1 = self._fixarg(r, acls[1][k], i, 1, fn)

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
        r = b.ins[isel0].arg0
        check(rtype(r) == RTMP)
        t = fn.tmp[ref_val(r)]
        # Check if any xsel operand's `_fixarg` materialization can clobber EFLAGS (e.g., GOT+offset `add`, TLS).
        xsel_clobbers_flags = False
        for si in range(isel0 + 1, idx + 1):
            sins = b.ins[si]
            for sarg in (sins.arg0, sins.arg1):
                if (sc := _hascon(sarg, fn)) is not None and sc.type == CADDR and (
                    (sc.sym.type & STHR)
                    or ((sc.sym.type & SEXT) and sc.bits != 0)
                    or not fits_symbol_offset(sc.bits)
                ):
                    xsel_clobbers_flags = True
                    break
            if xsel_clobbers_flags:
                break

        fi = self._flagi(b, 0, isel0, fn)
        if fi != -1 and not ISCMP[b.ins[fi].op][0] and b.ins[fi].cls != KW:
            # jnz/sel0 tests the low 32 bits (KW); a 64-bit (KL) non-compare sets ZF from all 64 bits.
            fi = -1
        if fi != -1 and xsel_clobbers_flags:
            # Do not reuse flags from an earlier instruction when xsel materialization clobbers EFLAGS;
            # keep fi only if it is a single-use integer compare that will emit a fresh cmp/test below.
            fok, _fk, fc = is_cmp(b.ins[fi].op)
            if not (fok and t.nuse == 1 and fc not in (NCMPI + CFEQ, NCMPI + CFNE)):
                fi = -1
        cr0: Ref = R
        cr1: Ref = R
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
                cr0 = r
                cr1 = CON_Z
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
                    if t.nuse == 1 and c2 in (CIEQ, CINE) and k2 in (KW, KL):
                        other = (
                            fins.arg0 if req(fins.arg1, CON_Z) else
                            (fins.arg1 if req(fins.arg0, CON_Z) else R)
                        )
                        if not req(other, R) and (ta_res := self._find_and_test(b, other, k2, c2, fi, fn)) is not None:
                            di, tk, ta0, ta1 = ta_res
                            c = c2
                            gentest = (tk, ta0, ta1)
                            nopify(di)
                            nopify(fins)

                    if gentest is None:
                        k, c = k2, c2
                        swap = self._cmpswap(fins.arg0, c)
                        if swap:
                            c = cmpop(c)

                        if t.nuse == 1:
                            gencmp = True
                            cr0 = fins.arg0
                            cr1 = fins.arg1
                            nopify(fins)

            elif fins.op == O.and_ and t.nuse == 1 and (rtype(fins.arg0) == RTMP or rtype(fins.arg1) == RTMP):
                fins.op = O.xtest
                fins.to = R
                if rtype(fins.arg1) == RCON:
                    fins.arg0, fins.arg1 = fins.arg1, fins.arg0

                if fins.cls == KL and ref_type(fins.arg0) == RCON:
                    con = fn.con[ref_val(fins.arg0)]
                    if con.type == CBITS and 0 <= con.bits <= 0x7FFFFFFF:
                        fins.cls = KW

            else:
                # since flags are not tracked in liveness, the result of the flag-setting instruction has to be marked
                # as live
                if t.nuse == 1:
                    gencpy = True

        # Emit xsels first (at the bottom of the reverse buffer), then the compare/test immediately above them,
        # then any materializations for xsel operands above the compare/test so EFLAGS stays untouched and adjacent.
        xsels: list[Ins] = []
        isel1 = idx
        while isel0 < isel1:
            ins1 = b.ins[isel1]
            ins1.op = OXSEL + c
            if not xsel_clobbers_flags:
                self._sel(ins1, tn, fn)
            else:
                self._emiti(ins1)
                xsels.append(ins1)
            isel1 -= 1

        check(not (gencmp and gencpy))
        if gentest is not None:
            tk, ta0, ta1 = gentest
            emit(self._ctx, O.xtest, tk, R, ta0, ta1)
            itest = self._ctx.insb[self._ctx.curi]
            byte_ok = (
                ref_type(itest.arg0) == RCON
                and fn.con[ref_val(itest.arg0)].type == CBITS
                and 0 <= fn.con[ref_val(itest.arg0)].bits <= 127
            )
            if ref_type(itest.arg1) == RTMP and ref_val(itest.arg1) >= TMP0:
                if not self._try_fold_load(itest, 1, tk, b, isel0, tn, fn, byte_ok=byte_ok):
                    if not byte_ok and ref_type(itest.arg0) == RTMP and ref_val(itest.arg0) >= TMP0:
                        if self._try_fold_load(itest, 0, tk, b, isel0, tn, fn):
                            itest.arg0, itest.arg1 = itest.arg1, itest.arg0
            self._fixarg_at(itest, 0, tk, fn)
            self._fixarg_at(itest, 1, tk, fn)

        elif gencmp:
            self._selcmp(cr0, cr1, k, swap, fn, b, isel0, tn)

        if gencpy:
            emit(self._ctx, O.copy, KW, R, r, R)

        if xsels:
            tmp = fn.tmp
            for ins1 in xsels:
                acls = optab[ins1.op].argcls
                xk = ins1.cls
                a0 = ins1.arg0
                if ref_type(a0) != RTMP or tmp[ref_val(a0)].slot != -1:
                    ins1.arg0 = self._fixarg(a0, acls[0][xk], ins1, 0, fn)
                a1 = ins1.arg1
                if ref_type(a1) != RTMP or tmp[ref_val(a1)].slot != -1:
                    ins1.arg1 = self._fixarg(a1, acls[1][xk], ins1, 1, fn)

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

        if c not in (CIEQ, CINE) or k not in (KW, KL) or ref_type(r) != RTMP or ref_val(r) < TMP0:
            return None
        t = fn.tmp[ref_val(r)]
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

            if ins_j.op in (O.call, O.coldmap):
                return None

        if not found:
            return None
        a0, a1 = di.arg0, di.arg1
        if (ref_type(a0) == RTMP and 0 < ref_val(a0) < TMP0) or (ref_type(a1) == RTMP and 0 < ref_val(a1) < TMP0):
            return None
        if ref_type(a0) != RTMP and ref_type(a1) != RTMP:
            return None
        if ref_type(a1) == RCON:
            a0, a1 = a1, a0

        if ref_type(a0) == RCON:
            con = fn.con[ref_val(a0)]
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
            ref_type(itest.arg0) == RCON
            and fn.con[ref_val(itest.arg0)].type == CBITS
            and 0 <= fn.con[ref_val(itest.arg0)].bits <= 127
        )
        if ref_type(itest.arg1) == RTMP and ref_val(itest.arg1) >= TMP0:
            if not self._try_fold_load(itest, 1, tk, b, emit_pos, tn, fn, byte_ok=byte_ok):
                if not byte_ok and ref_type(itest.arg0) == RTMP and ref_val(itest.arg0) >= TMP0:
                    if self._try_fold_load(itest, 0, tk, b, emit_pos, tn, fn):
                        itest.arg0, itest.arg1 = itest.arg1, itest.arg0
        self._fixarg_at(itest, 0, tk, fn)
        self._fixarg_at(itest, 1, tk, fn)
        nopify(di)
        return True

    def _seljmp(self, b: Blk, tn: ta.Mapping[int, Num], fn: Fn) -> bool:
        if b.jmp.type in (J.ret0, J.jmp, J.hlt):
            return False
        if b.jmp.type == J.jmptab:
            r = b.jmp.arg
            targets = nn(b.targets)
            if rtype(r) == RCON:
                jc = fn.con[ref_val(r)]
                idx_v = (jc.bits & MASK32) if (jc.type == CBITS and type(jc.bits) is int) else 0
                if not 0 <= idx_v < len(targets):
                    idx_v = 0
                b.jmp.type = J.jmp
                b.jmp.arg = R
                b.s1 = targets[idx_v]
                b.targets = None
                return True
            jt_id = self._next_jt
            self._next_jt += 1
            b.jmp.bit = jt_id
            idx64 = new_tmp(self._ctx, 'jti', KL, fn)
            base = new_tmp(self._ctx, 'jtb', KL, fn)
            off = new_tmp(self._ctx, 'jto', KL, fn)
            tgt = new_tmp(self._ctx, 'jtt', KL, fn)
            m = Addr(offset=Con(), base=base, index=idx64, scale=4)
            fn.mem.append(m)
            mref = MEM(len(fn.mem) - 1)
            b.jmp.arg = tgt
            # Emitted in reverse order because `isel` walks backwards into `ctx.insb`.
            emit(self._ctx, O.add, KL, tgt, off, base)
            emit(self._ctx, O.loadsw, KL, off, mref, R)
            emit(self._ctx, O.jtaddr, KL, base, INT(jt_id), R)
            emit(self._ctx, O.extuw, KL, idx64, r, R)
            self._fixarg_at(self._ctx.insb[self._ctx.curi], 0, KW, fn)
            return False
        check(b.jmp.type == J.jnz)
        r = b.jmp.arg
        t = fn.tmp[ref_val(r)]
        b.jmp.arg = R
        check(rtype(r) == RTMP)
        if b.s1 is b.s2:
            chuse(r, -1, fn)
            b.jmp.type = J.jmp
            b.s2 = None
            return True

        if b.ins and b.ins[-1].op == O.casb and b.ins[-1].to == r and t.nuse == 1:
            # cmpxchg already leaves success in ZF. Keep the operation and the implicit RAX use.
            b.ins[-1].to = R
            b.jmp.type = J.jfieq
            return False

        fi = self._flagi(b, 0, b.nins, fn)
        if fi != -1 and not ISCMP[b.ins[fi].op][0] and b.ins[fi].cls != KW:
            # jnz tests the low 32 bits (KW); a 64-bit (KL) non-compare sets ZF from all 64 bits.
            fi = -1
        if fi == -1 or not req(b.ins[fi].to, r):
            if (
                    self._try_sel_and_test(b, r, KW, CINE, b.nins, b.nins, tn, fn) or
                    self._try_sel_byte_zero(b, r, CINE, b.nins, tn, fn)
            ):
                b.jmp.type = J.jfieq + CINE
                return False

            self._selcmp(r, CON_Z, KW, False, fn, b, b.nins, tn)
            b.jmp.type = J.jfieq + CINE
            return False

        fins = b.ins[fi]
        ok, k, c = is_cmp(fins.op)
        if ok and c != NCMPI + CFEQ and c != NCMPI + CFNE:  # see sel(), selsel()
            if t.nuse == 1 and c in (CIEQ, CINE) and k in (KW, KL):
                other = fins.arg0 if req(fins.arg1, CON_Z) else (fins.arg1 if req(fins.arg0, CON_Z) else R)
                if not req(other, R) and (
                        self._try_sel_and_test(b, other, k, c, fi, b.nins, tn, fn) or
                        self._try_sel_byte_zero(b, other, c, b.nins, tn, fn)
                ):
                    nopify(fins)
                    b.jmp.type = J.jfieq + c
                    return False

            swap = self._cmpswap(fins.arg0, c)
            if swap:
                c = cmpop(c)

            if t.nuse == 1:
                self._selcmp(fins.arg0, fins.arg1, k, swap, fn, b, b.nins, tn)
                nopify(fins)

            b.jmp.type = J.jfieq + c

        elif fins.op == O.and_ and t.nuse == 1 and (rtype(fins.arg0) == RTMP or rtype(fins.arg1) == RTMP):
            fins.op = O.xtest
            fins.to = R
            b.jmp.type = J.jfieq + CINE
            if rtype(fins.arg1) == RCON:
                fins.arg0, fins.arg1 = fins.arg1, fins.arg0

            if fins.cls == KL and ref_type(fins.arg0) == RCON:
                con = fn.con[ref_val(fins.arg0)]
                if con.type == CBITS and 0 <= con.bits <= 0x7FFFFFFF:
                    fins.cls = KW

        else:
            # since flags are not tracked in liveness, the result of the flag-setting instruction has to be marked as
            # live
            if t.nuse == 1:
                emit(self._ctx, O.copy, KW, R, r, R)
            b.jmp.type = J.jfieq + CINE
        return False

    def _anumber_global(self, gnum: dict[int, Num], fn: Fn) -> None:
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

    def _anumber(self, tn: dict[int, Num], b: Blk, fn: Fn, saved: list[tuple[int, Num | None]] | None = None) -> None:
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

    def _adisp(self, c: Con, tn: ta.Mapping[int, Num], r: Ref, fn: Fn, s: int) -> Ref:
        v = [R] * 2
        while ref_type(r) != RTMP or ref_val(r) != 0:
            check(ref_type(r) == RTMP)
            n = _refn(r, tn, fn.con)
            if not _HASPOB[n]:
                break
            runmatch(_MATCHER[_POB], tn, r, v)
            check(rtype(v[0]) == RCON)
            if not self._add_disp(c, fn.con[ref_val(v[0])], s):  # (qbe: `if (!addcon(...)) break;`)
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
            rb = self._adisp(co, tn, rb, fn, 1)
        else:
            ro = ri = rs = R
            rb = self._adisp(co, tn, r, fn, 1)
            if co.type != CUNDEF:
                # displacements were folded: what they are added to is matched on its own, and they go to its offset
                if ref_type(rb) == RTMP and ref_val(rb) != 0 and tn.get(ref_val(rb), NUM_TMP)[0] < 4:
                    # (The usual sum, a temporary that is not one itself and a constant. That temporary matches as
                    # _seladdr's first case does - itself, or its fast local's slot, and no offset - so the offset is
                    # the displacements: co, which is in range and nobody else's.)
                    sl = fn.tmp[ref_val(rb)].slot
                    return Addr(co, rb if sl == -1 else SLOT(sl), R, 1)

                if (a := self._amatch(tn, rb, fn)) is not None:
                    return a if self._add_disp(a.offset, co, 1) else None

        if not req(ro, R):
            check(rtype(ro) == RCON)
            c = fn.con[ref_val(ro)]
            if not self._add_disp(co, c, 1):
                return None

        if not req(rs, R):
            check(rtype(rs) == RCON)
            c = fn.con[ref_val(rs)]
            check(c.type == CBITS)
            s = c.bits

        if ref_type(ri) != RTMP or ref_val(ri) != 0:
            ri = self._adisp(co, tn, ri, fn, s)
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

    def amd64_isel(self, fn: Fn) -> bool:
        """Instruction selection; requires use counts (as given by parsing)."""

        # assign slots to fast allocs
        b = nn(fn.start)
        # specific to NAlign == 3 (or change n=4 and sz /= 4 below)
        al: int = O.alloc4
        n = 4
        while al <= O.alloc16:
            for i in b.ins:
                if i.op == al:
                    if rtype(i.arg0) != RCON:
                        break
                    sz = fn.con[ref_val(i.arg0)].bits
                    if sz < 0 or sz >= (1 << 31) - 1 - 15:
                        err(self._ctx, f'invalid alloc size {sz}')
                    sz = (sz + n - 1) & -n
                    sz //= 4
                    if sz > (1 << 31) - 1 - fn.slot:
                        die('alloc too large')
                    fn.tmp[ref_val(i.to)].slot = fn.slot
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
        abort = ctx.check_abort
        blk_i = 0
        cfg_changed = False
        self._next_jt = 0
        b_walk = fn.start
        while b_walk is not None:
            if abort is not None and (blk_i & 127) == 0:
                abort()
            blk_i += 1
            ctx.curi = 0
            succs_i: ta.Sequence[Blk | None] = (
                uniq_blks(b_walk.targets) if b_walk.targets is not None else (b_walk.s1, b_walk.s2)
            )
            for sb in succs_i:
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
            if self._seljmp(b_walk, num, fn):
                cfg_changed = True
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
                # Keep this scan in the pass itself. A generator would resume in ceval for each instruction.
                for i in b.ins:
                    if (
                            ref_type(i.to) == RTMP and
                            ref_val(i.to) in global_keys and
                            tmp[ref_val(i.to)].nuse == 0
                    ):
                        break
                else:
                    continue
                out_ins: list[Ins] = []
                for i in reversed(b.ins):
                    if (
                            ref_type(i.to) == RTMP and
                            ref_val(i.to) in global_keys and
                            tmp[ref_val(i.to)].nuse == 0 and
                            i.op in (O.add, O.sub, O.shl, O.mul)
                    ):
                        ar0 = i.arg0
                        if ref_type(ar0) == RTMP and ref_val(ar0) >= TMP0:
                            tmp[ref_val(ar0)].nuse -= 1
                        ar1 = i.arg1
                        if ref_type(ar1) == RTMP and ref_val(ar1) >= TMP0:
                            tmp[ref_val(ar1)].nuse -= 1
                        continue
                    out_ins.append(i)
                out_ins.reverse()
                b.ins = out_ins

        if ctx.debug['I']:
            sys.stderr.write('\n> After instruction selection:\n')
            dump.print_fn(ctx, fn, sys.stderr)
        return cfg_changed


def amd64_isel(ctx: Context, fn: Fn) -> bool:
    return _Amd64Isel(ctx).amd64_isel(fn)
