"""
arm64 instruction selection - the translation of qbe's ``arm64/isel.c``.

Classifies immediates (12-bit, shifted, cmn-negatable), recognizes logical immediates, fixes constant/slot
arguments into registers, and lowers comparisons/conditional jumps onto cmp/cmn/fcmpe + flag reads.
"""
import sys
import typing as ta

from .. import dump
from ..bits import MASK32
from ..bits import MASK64
from ..bits import fits_symbol_offset
from ..bits import wrap32
from ..cfg import uniq_blks
from ..check import check
from ..check import err
from ..check import nn
from ..lite.bits import wrap64
from ..load import loadsz
from ..load import storesz
from ..ops import JJF
from ..ops import NOP
from ..ops import OALLOC
from ..ops import OALLOC1
from ..ops import OFLAG
from ..ops import OXSEL
from ..ops import J
from ..ops import O
from ..ops import is_atomic_op
from ..ops import is_atomic_store
from ..ops import is_load
from ..ops import is_store
from ..ops import optab
from ..types import CADDR
from ..types import CALL
from ..types import CBITS
from ..types import CIEQ
from ..types import CINE
from ..types import CISGE
from ..types import CISGT
from ..types import CISLE
from ..types import CISLT
from ..types import CON
from ..types import CON_Z
from ..types import KL
from ..types import KW
from ..types import MEM
from ..types import RCON
from ..types import RTMP
from ..types import SEXT
from ..types import SLOT
from ..types import STHR
from ..types import TMP
from ..types import TMP0
from ..types import UINS
from ..types import USE_TY_SHIFT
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
from ..util import Context
from ..util import cmpop
from ..util import emit
from ..util import emiti
from ..util import get_con
from ..util import intern
from ..util import is_cmp
from ..util import new_con
from ..util import new_tmp
from ..util import nopify
from ..util import salloc
from .types import R0


##


_IOTHER = 0
_IPLO12 = 1
_IPHI12 = 2
_IPLO24 = 3
_INLO12 = 4
_INHI12 = 5
_INLO24 = 6


def _imm(c: Con, k: int) -> tuple[int, int]:
    """qbe imm(): (classification, normalized value)."""

    if c.type != CBITS:
        return _IOTHER, 0
    n = c.bits
    if k == KW:
        n = wrap32(n)
    i = _IPLO12
    if n < 0:
        i = _INLO12
        n = wrap64(-n)  # n = -(uint64_t)n

    if (n & 0x000FFF) == n:
        return i, n
    if (n & 0xFFF000) == n:
        return i + 1, n
    if (n & 0xFFFFFF) == n:
        return i + 2, n
    return _IOTHER, n


def arm64_logimm(x: int, k: int) -> bool:
    x &= MASK64
    if k == KW:
        x = (x & 0xFFFFFFFF) | (x << 32)
    x &= MASK64
    if x & 1:
        x = x ^ MASK64
    if x == 0:
        return False
    if x == 0xAAAAAAAAAAAAAAAA:
        return True
    n = x & 0xF
    if (0x1111111111111111 * n) & MASK64 == x:
        pass
    else:
        n = x & 0xFF
        if (0x0101010101010101 * n) & MASK64 == x:
            pass
        else:
            n = x & 0xFFFF
            if (0x0001000100010001 * n) & MASK64 == x:
                pass
            else:
                n = x & 0xFFFFFFFF
                if (0x0000000100000001 * n) & MASK64 == x:
                    pass
                else:
                    n = x

    return (n & ((n + (n & ((-n) & MASK64))) & MASK64)) & MASK64 == 0


# What _sel does with an instruction, per op.
_SEMIT = 0  # emitted as it is, its arguments fixed
_SNOP = 1
_SCMP = 2
_SALLOC = 3
_SCALL = 4
_SCASB = 5
_SCMPXCHG = 6
_SROT = 7
_SPOPCNT = 8

_SELKIND: ta.Sequence[int] = tuple(
    _SALLOC if OALLOC <= op <= OALLOC1 else
    _SCMP if ISCMP[op][0] else
    _SCALL if op == O.call else
    _SCASB if op == O.casb else
    _SCMPXCHG if O.cmpxchgb <= op <= O.cmpxchgl else
    _SROT if op in (O.rotl, O.rotr) else
    _SPOPCNT if op == O.popcnt else
    _SNOP if op == O.nop else
    _SEMIT
    for op in range(NOP)
)

_ARM64_CMPXCHG_MAP: ta.Mapping[int, tuple[int, int, int, int]] = frozendict({
    O.cmpxchgb: (O.xcmpxchgb, O.loadub, KW, 1),
    O.cmpxchgh: (O.xcmpxchgh, O.loaduh, KW, 2),
    O.cmpxchgw: (O.xcmpxchgw, O.loaduw, KW, 4),
    O.cmpxchgl: (O.xcmpxchgl, O.load, KL, 8),
})

# The jump an integer's (in)equality with zero is, by the compare's class and its condition: jnz and its kin (ops.J).
_JZERO: ta.Mapping[int, ta.Mapping[int, int]] = frozendict({
    KW: frozendict({
        CIEQ: J.jz,
        CINE: J.jnz,
    }),
    KL: frozendict({
        CIEQ: J.jzl,
        CINE: J.jnzl,
    }),
})

# The integer instructions that take a constant second argument as an immediate - not in qbe, which moves every
# constant but a compare's into a register first - and which of its immediate forms each takes.
_IMM_NONE = 0
_IMM_ADD = 1  # a 12-bit immediate, or one shifted left by 12; of a negative constant, the sub of its positive
_IMM_SUB = 2  # the same, the other way
_IMM_LOGICAL = 3  # a bitmask immediate (arm64_logimm)
_IMM_SHIFT = 4  # the amount, which a register's low bits would be

_IMMKIND: ta.Sequence[int] = tuple(
    _IMM_ADD if op == O.add else
    _IMM_SUB if op == O.sub else
    _IMM_LOGICAL if op in (O.and_, O.or_, O.xor) else
    _IMM_SHIFT if op in (O.shl, O.shr, O.sar, O.rotr) else
    _IMM_NONE
    for op in range(NOP)
)


class _Arm64Isel:
    def __init__(self, ctx: Context) -> None:
        super().__init__()

        self._ctx = ctx

    def _fixarg(self, r: Ref, k: int, phi: bool, fn: Fn) -> Ref:
        t_ = self._ctx.T
        r0 = r
        if ref_type(r0) == RCON:
            c = fn.con[ref_val(r0)]

            # qbe 80d745c: an extern address (any target) or an apple thread-local is materialized in a register, and
            # any offset is added afterwards - for an extern, after the GOT load (the GOT entry is for the symbol
            # alone).
            if c.type == CADDR and (
                    (c.sym.type & SEXT) or
                    (t_.apple and (c.sym.type & STHR)) or
                    not fits_symbol_offset(c.bits)
            ):
                r1 = new_tmp(self._ctx, 'isel', KL, fn)
                ret = r1
                if c.bits:
                    r2 = new_tmp(self._ctx, 'isel', KL, fn)
                    add = Ins(O.add, KL, r1, r2, get_con(c.bits, fn))
                    emiti(self._ctx, add, copy=False)
                    if not self._selimm(add, _IMM_ADD, fn):
                        add.arg1 = self._fixarg(add.arg1, KL, False, fn)
                    r1 = r2

                if t_.apple and (c.sym.type & STHR):
                    fn.leaf = False  # the TLV resolver overwrites the link register
                    emit(self._ctx, O.copy, KL, r1, TMP(R0), R)
                    r1 = new_tmp(self._ctx, 'isel', KL, fn)
                    r2 = new_tmp(self._ctx, 'isel', KL, fn)
                    emit(self._ctx, O.call, 0, R, r1, CALL(33))
                    emit(self._ctx, O.copy, KL, TMP(R0), r2, R)
                    emit(self._ctx, O.load, KL, r1, r2, R)
                    r1 = r2

                cc = c.copy()
                cc.bits = 0
                r3 = new_con(cc, fn)
                emit(self._ctx, O.copy, KL, r1, r3, R)
                return ret

            if kbase(k) == 0 and phi:
                return r0
            r1 = new_tmp(self._ctx, 'isel', k, fn)
            if kbase(k) == 0:
                emit(self._ctx, O.copy, k, r1, r0, R)

            elif c.bits == 0:
                # +0.0 (all zero bits; not -0.0) loads directly from wzr/xzr via fmov, avoiding .rodata + adrp/ldr.
                emit(self._ctx, O.cast, k, r1, CON_Z, R)

            elif self._ctx.options['textonly']:
                # Text-only JIT code cannot reference .rodata (.LfpN): materialize float bits via GPR -> fmov.
                ik = KL if kwide(k) else KW
                r2 = new_tmp(self._ctx, 'isel', ik, fn)
                emit(self._ctx, O.cast, k, r1, r2, R)
                emit(self._ctx, O.copy, ik, r2, new_con(Con(type=CBITS, bits=c.bits), fn), R)

            else:
                from ..emit import stashbits

                n = stashbits(self._ctx, c.bits, 8 if kwide(k) else 4)
                cc = Con(type=CADDR)
                buf = f'"{t_.asloc}fp{n}"'
                cc.sym = Sym(cc.sym.type, intern(self._ctx, buf))
                fn.con.append(cc)
                r2 = new_tmp(self._ctx, 'isel', KL, fn)
                emit(self._ctx, O.load, k, r1, r2, R)
                emit(self._ctx, O.copy, KL, r2, CON(fn.ncon - 1), R)

            return r1

        if ref_type(r0) == RTMP and ref_val(r0) != 0:
            s = fn.tmp[ref_val(r0)].slot
            if s == -1:
                return r0
            r1 = new_tmp(self._ctx, 'isel', KL, fn)
            emit(self._ctx, O.addr, KL, r1, SLOT(s), R)
            return r1

        return r0

    def _selcmp(self, a0: Ref, a1: Ref, k: int, fn: Fn) -> bool:
        if kbase(k) == 1:
            emit(self._ctx, O.afcmp, k, R, a0, a1)
            iarg = self._ctx.insb[self._ctx.curi]
            iarg.arg0 = self._fixarg(iarg.arg0, k, False, fn)
            iarg.arg1 = self._fixarg(iarg.arg1, k, False, fn)
            return False

        swap = rtype(a0) == RCON
        if swap:
            a0, a1 = a1, a0
        fix = True
        cmp = O.acmp
        r = a1
        if rtype(r) == RCON:
            c = fn.con[ref_val(r)]
            cls_, n = _imm(c, k)
            if cls_ in (_IPLO12, _IPHI12):
                fix = False

            elif cls_ in (_INLO12, _INHI12):
                cmp = O.acmn
                r = get_con(n, fn)
                fix = False

        emit(self._ctx, cmp, k, R, a0, r)
        iarg = self._ctx.insb[self._ctx.curi]
        iarg.arg0 = self._fixarg(iarg.arg0, k, False, fn)
        if fix:
            iarg.arg1 = self._fixarg(iarg.arg1, k, False, fn)
        return swap

    def _callable(self, r: Ref, fn: Fn) -> bool:
        if rtype(r) == RTMP:
            return True

        if rtype(r) == RCON:
            c = fn.con[ref_val(r)]
            if c.type == CADDR and c.bits == 0:
                return True

        return False

    def _selimm(self, i: Ins, kind: int, fn: Fn) -> bool:
        """
        Not in qbe. Whether the second argument of an integer instruction - of class Kw or Kl, one of `_IMMKIND`'s -
        stays a constant: an immediate the instruction encodes, which the emitters print (`%1`). To get there the
        arguments of a commutative instruction may be swapped, an add of a negative made the sub of its positive (and
        a sub an add), and the constant replaced by the one the immediate is: its low word for a Kw instruction, a
        shift's amount taken modulo the width as the register form takes it.
        """

        k = i.cls
        r = i.arg1
        swap = False
        if ref_type(r) != RCON:
            # (commutative: a constant first goes second)
            r = i.arg0
            if ref_type(r) != RCON or kind in (_IMM_SUB, _IMM_SHIFT):
                return False
            swap = True

        c = fn.con[ref_val(r)]
        bits = c.bits
        if c.type != CBITS or type(bits) is not int:
            return False
        op = i.op
        if kind == _IMM_LOGICAL:
            mask = MASK64 if k == KL else MASK32
            if op == O.xor and (bits & mask) == mask:
                # Bitwise NOT (`xor x, -1`) lowers directly to `mvn Rd, Rm`.
                n = -1

            elif arm64_logimm(bits, k):
                n = bits

            else:
                return False

        elif kind == _IMM_SHIFT:
            n = bits & (63 if k == KL else 31)
            if not n:
                return False  # (`lsl #0` is no instruction of its own: a shift by nothing is left as it was)

        else:
            cls_, n = _imm(c, k)
            if cls_ in (_INLO12, _INHI12):
                op = O.sub if kind == _IMM_ADD else O.add

            elif cls_ not in (_IPLO12, _IPHI12):
                return False

        if swap:
            i.arg0 = i.arg1
        i.op = op
        i.arg1 = r if n == bits else get_con(n, fn)
        return True

    def _sel(self, i: Ins, fn: Fn, b: Blk, idx: int) -> None:
        """
        qbe sel(), of an instruction the caller gives up (qbe passes a copy): where it is emitted, it is the instruction
        itself that goes to the buffer, its arguments fixed in place.
        """

        ctx = self._ctx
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
            emiti(ctx, i)
            return

        kind = _SELKIND[i.op]
        if kind == _SALLOC:
            i0pos = ctx.curi - 1
            salloc(ctx, i.to, i.arg0, fn)
            i0 = ctx.insb[i0pos]
            i0.arg0 = self._fixarg(i0.arg0, KL, False, fn)
            return

        if kind == _SCMP:
            _, ck, cc = ISCMP[i.op]
            emit(ctx, OFLAG, i.cls, i.to, R, R)
            i0 = ctx.insb[ctx.curi]
            if cc in (CIEQ, CINE) and ck in (KW, KL) and (x := self._zerocmp(i.arg0, i.arg1, ck, fn)) is not None:
                if (ta_res := self._find_and_test(b, x, ck, idx, fn)) is not None:
                    and_def, test_k, test_a0, test_a1 = ta_res
                    i0.op = OFLAG + cc
                    emit(ctx, O.xtest, test_k, R, test_a0, test_a1)
                    nopify(and_def)
                    return

            if self._selcmp(i.arg0, i.arg1, ck, fn):
                i0.op = OFLAG + cmpop(cc)
            else:
                i0.op = OFLAG + cc

            return

        if kind == _SCASB:
            check(ref_type(i.arg1) == RCON and fn.con[ref_val(i.arg1)].type == CBITS)
            packed = fn.con[ref_val(i.arg1)].bits
            exp = packed & 0xFF
            des = (packed >> 8) & 0xFF
            addr = i.arg0
            if des == 0:
                emit(ctx, O.casb, KW, i.to, addr, get_con(exp, fn))
                i0 = ctx.insb[ctx.curi]
                if ref_type(addr) != RTMP or fn.tmp[ref_val(addr)].slot != -1:
                    i0.arg0 = self._fixarg(addr, KL, False, fn)
            else:
                r_des = new_tmp(ctx, 'cas', KW, fn)
                emit(ctx, O.xcasb, KW, i.to, addr, r_des)
                i0 = ctx.insb[ctx.curi]
                if ref_type(addr) != RTMP or fn.tmp[ref_val(addr)].slot != -1:
                    i0.arg0 = self._fixarg(addr, KL, False, fn)
                emit(ctx, O.copy, KW, r_des, get_con((exp << 8) | des, fn), R)

            return

        if kind == _SCMPXCHG:
            xop, load_op, ck, stride = _ARM64_CMPXCHG_MAP[i.op]
            addr = i.arg0
            r_pair = i.arg1
            if ref_type(addr) != RTMP or fn.tmp[ref_val(addr)].slot != -1:
                r_addr = new_tmp(ctx, 'cas', KL, fn)
            else:
                r_addr = addr
            if ref_type(r_pair) != RTMP or fn.tmp[ref_val(r_pair)].slot != -1:
                r_p0 = new_tmp(ctx, 'casp', KL, fn)
            else:
                r_p0 = r_pair
            r_p1 = new_tmp(ctx, 'casp', KL, fn)
            r_des = new_tmp(ctx, 'cas', ck, fn)

            emit(ctx, O.copy, ck, i.to, TMP(R0), R)
            emit(ctx, xop, ck, R, r_addr, r_des)
            emit(ctx, load_op, ck, TMP(R0), r_p0, R)
            emit(ctx, load_op, ck, r_des, r_p1, R)
            emit(ctx, O.add, KL, r_p1, r_p0, get_con(stride, fn))
            if r_p0 != r_pair:
                emit(ctx, O.copy, KL, r_p0, r_pair, R)
                i_cp = ctx.insb[ctx.curi]
                i_cp.arg0 = self._fixarg(r_pair, KL, False, fn)
            if r_addr != addr:
                emit(ctx, O.copy, KL, r_addr, addr, R)
                i_ca = ctx.insb[ctx.curi]
                i_ca.arg0 = self._fixarg(addr, KL, False, fn)
            return

        if kind == _SROT:
            k = i.cls
            mask = 63 if k == KL else 31
            r1 = i.arg1
            if ref_type(r1) == RCON:
                c = fn.con[ref_val(r1)]
                if c.type == CBITS and type(c.bits) is int:
                    n = ((-c.bits) if i.op == O.rotl else c.bits) & mask
                    if n == 0:
                        i.op = O.copy
                        i.arg1 = R
                    else:
                        i.op = O.rotr
                        i.arg1 = get_con(n, fn)
                    kind = _SEMIT

            if kind == _SROT and i.op == O.rotl:
                rneg = new_tmp(ctx, 'rot', KW, fn)
                i.op = O.rotr
                i.arg1 = rneg
                curi = ctx.curi - 1
                if -curi > len(ctx.insb):
                    ctx.grow_insb(-curi)
                ctx.curi = curi
                ctx.insb[curi] = i
                i.arg0 = self._fixarg(i.arg0, k, False, fn)
                self._sel(Ins(O.neg, KW, rneg, r1, R), fn, b, -1)
                return

        if kind == _SPOPCNT:
            # Portable ARMv8.0-A branchless multiply-SWAR popcount (bitmasks encode as single logical immediates).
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
                c3 = get_con(0x3333333333333333, fn)
                c0f = get_con(0x0F0F0F0F0F0F0F0F, fn)
                c01 = get_con(0x0101010101010101, fn)
                sh_final = 56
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
                self._sel(sub, fn, b, -1)
            return

        if kind == _SNOP:
            return
        curi = ctx.curi - 1
        if -curi > len(ctx.insb):
            ctx.grow_insb(-curi)
        ctx.curi = curi
        ctx.insb[curi] = i
        if kind == _SCALL and self._callable(i.arg0, fn):
            return
        # (_fixarg leaves a temporary that names no fast local as it is: most arguments)
        tmp = fn.tmp
        k = i.cls
        imm = k in (KW, KL) and (ik := _IMMKIND[i.op]) != _IMM_NONE and self._selimm(i, ik, fn)
        acls = optab[i.op].argcls
        r = i.arg0
        rt = ref_type(r)
        rv = ref_val(r)
        if is_load(i.op) and rt == RTMP and rv >= TMP0 and tmp[rv].slot != -1:
            i.arg0 = SLOT(tmp[rv].slot)

        elif (
                (is_store(i.op) or is_atomic_store(i.op))
                and i.op not in (O.stores, O.stored)
                and rt == RCON
                and fn.con[rv].type == CBITS
                and fn.con[rv].bits == 0
        ):
            i.arg0 = CON_Z  # emit wzr/xzr directly without materializing 0

        elif rt != RTMP or tmp[rv].slot != -1:
            i.arg0 = self._fixarg(r, acls[0][k], False, fn)

        if imm:
            return
        r = i.arg1
        rt = ref_type(r)
        rv = ref_val(r)
        if is_store(i.op) and rt == RTMP and rv >= TMP0 and tmp[rv].slot != -1:
            i.arg1 = SLOT(tmp[rv].slot)

        elif rt != RTMP or tmp[rv].slot != -1:
            i.arg1 = self._fixarg(r, acls[1][k], False, fn)

    def _try_sel_and_branch(self, b: Blk, r: Ref, k: int, want_zero: bool, limit: int, fn: Fn) -> bool:
        """Fuse single-use same-block `and` tested against zero into `tbz`/`tbnz` (single bit) or `tst` + `b.cc`."""

        if k not in (KW, KL) or ref_type(r) != RTMP or ref_val(r) < TMP0:
            return False
        t = fn.tmp[ref_val(r)]
        if t.nuse != 1 or t.bid != b.id or t.def_ is None or t.def_.op != O.and_:
            return False
        di = t.def_
        found = False
        for j in range(limit - 1, -1, -1):
            ins_j = b.ins[j]
            if ins_j is di:
                found = True
                break

            if ins_j.op in (O.call, O.coldmap) or is_atomic_op(ins_j.op):
                return False

        if not found:
            return False
        a0, a1 = di.arg0, di.arg1
        if (ref_type(a0) == RTMP and 0 < ref_val(a0) < TMP0) or (ref_type(a1) == RTMP and 0 < ref_val(a1) < TMP0):
            return False
        if ref_type(a0) == RCON:
            a0, a1 = a1, a0
        if ref_type(a0) != RTMP or ref_val(a0) < TMP0 or fn.tmp[ref_val(a0)].slot != -1:
            return False

        if ref_type(a1) == RCON:
            con = fn.con[ref_val(a1)]
            if con.type != CBITS or type(con.bits) is not int:
                return False
            mask = con.bits & (MASK64 if di.cls == KL else MASK32)
            if mask > 0 and (mask & (mask - 1)) == 0:
                bit_idx = mask.bit_length() - 1
                if di.cls == KL and k == KW and bit_idx >= 32:
                    return False
                b.jmp.type = J.jtbz if want_zero else J.jtbnz
                b.jmp.arg = a0
                b.jmp.bit = bit_idx
                nopify(di)
                return True

            if di.cls == k or (di.cls == KL and k == KW and mask <= MASK32):
                tk = KW if (mask <= MASK32 and arm64_logimm(mask, KW)) else di.cls
                if arm64_logimm(mask, tk):
                    emit(self._ctx, O.xtest, tk, R, a0, get_con(mask, fn))
                    b.jmp.type = J.jfieq if want_zero else J.jfine
                    nopify(di)
                    return True

            return False

        if ref_type(a1) == RTMP and ref_val(a1) >= TMP0 and fn.tmp[ref_val(a1)].slot == -1 and di.cls == k:
            emit(self._ctx, O.xtest, k, R, a0, a1)
            b.jmp.type = J.jfieq if want_zero else J.jfine
            nopify(di)
            return True

        return False

    def _seljmp(self, b: Blk, fn: Fn) -> bool:
        if b.jmp.type in (J.ret0, J.jmp, J.hlt):
            return False
        if b.jmp.type == J.jmptab:
            r = b.jmp.arg
            targets = nn(b.targets)
            if rtype(r) == RCON:
                c = fn.con[ref_val(r)]
                idx_v = (c.bits & MASK32) if (c.type == CBITS and type(c.bits) is int) else 0
                if not 0 <= idx_v < len(targets):
                    idx_v = 0
                b.jmp.type = J.jmp
                b.jmp.arg = R
                b.s1 = targets[idx_v]
                b.targets = None
                return True
            if rtype(r) != RTMP or ref_val(r) < TMP0 or fn.tmp[ref_val(r)].slot != -1:
                r = self._fixarg(r, KW, True, fn)
            b.jmp.arg = r
            return False
        check(b.jmp.type == J.jnz)
        r = b.jmp.arg
        use = -1
        b.jmp.arg = R
        ir = None
        ir_idx = b.nins
        rt = ref_type(r)
        rv = ref_val(r)
        for idx in range(b.nins - 1, -1, -1):
            i = b.ins[idx]
            to = i.to
            if ref_val(to) == rv and ref_type(to) == rt:
                use = fn.tmp[rv].nuse
                ir = i
                ir_idx = idx
                break

        if ir is not None and use == 1:
            if ir.op == O.casb and ir_idx == b.nins - 1:
                # Neither stlxrb nor the retry branch changes the comparison's flags.
                ir.to = R
                b.jmp.type = J.jfieq
                return False

            ok, ck, cc = is_cmp(ir.op)
            if ok:
                if cc in (CIEQ, CINE) and ck in (KW, KL) and (x := self._zerocmp(ir.arg0, ir.arg1, ck, fn)) is not None:
                    if self._try_sel_and_branch(b, x, ck, cc == CIEQ, ir_idx, fn):
                        nopify(ir)
                        return False

                    # (not in qbe) whether an integer is zero is a branch's own test - cbz, cbnz: no compare, no flags
                    b.jmp.type = _JZERO[ck][cc]
                    b.jmp.arg = x
                    nopify(ir)
                    return False

                if ck in (KW, KL) and cc in (CISLT, CISGE, CISGT, CISLE):
                    # Sign-bit compare against 0: x < 0 -> tbnz sign bit, x >= 0 -> tbz sign bit (no cmp, no flags).
                    a0, a1 = ir.arg0, ir.arg1
                    sc = cc
                    if ref_type(a0) == RCON:
                        a0, a1 = a1, a0
                        sc = cmpop(sc)

                    if (
                            sc in (CISLT, CISGE) and
                            ref_type(a0) == RTMP and
                            ref_val(a0) >= TMP0 and
                            fn.tmp[ref_val(a0)].slot == -1 and
                            ref_type(a1) == RCON and
                            fn.con[ref_val(a1)].type == CBITS and
                            type(fn.con[ref_val(a1)].bits) is int and
                            (wrap32(fn.con[ref_val(a1)].bits) if ck == KW else fn.con[ref_val(a1)].bits) == 0
                    ):
                        b.jmp.type = J.jtbnz if sc == CISLT else J.jtbz
                        b.jmp.arg = a0
                        b.jmp.bit = 63 if ck == KL else 31
                        nopify(ir)
                        return False

                if self._selcmp(ir.arg0, ir.arg1, ck, fn):
                    cc = cmpop(cc)
                b.jmp.type = JJF + cc
                nopify(ir)
                return False

            if self._try_sel_and_branch(b, r, KW, False, b.nins, fn):
                return False

        if rt == RTMP and rv >= TMP0 and fn.tmp[rv].slot == -1:
            # (not in qbe) any other value in a register: jnz as it is, its word tested by the branch (cbnz)
            b.jmp.arg = r
            return False

        self._selcmp(r, CON_Z, KW, fn)
        b.jmp.type = J.jfine
        return False

    def _zerocmp(self, x: Ref, r: Ref, k: int, fn: Fn) -> Ref | None:
        """What an integer (in)equality compares with zero, where that is a temporary a branch can test - or None."""

        if ref_type(r) != RCON:
            x, r = r, x
            if ref_type(r) != RCON:
                return None

        if ref_type(x) != RTMP or ref_val(x) < TMP0 or fn.tmp[ref_val(x)].slot != -1:
            return None
        c = fn.con[ref_val(r)]
        bits = c.bits
        if c.type != CBITS or type(bits) is not int or (wrap32(bits) if k == KW else bits) != 0:
            return None
        return x

    def _find_and_test(
            self,
            b: Blk,
            r: Ref,
            k: int,
            limit: int,
            fn: Fn,
    ) -> tuple[Ins, int, Ref, Ref] | None:
        """Find a single-use same-block `and` defining `r` before `limit` that lowers directly to `tst`."""

        if k not in (KW, KL) or ref_type(r) != RTMP or ref_val(r) < TMP0:
            return None
        t = fn.tmp[ref_val(r)]
        if t.nuse != 1 or t.bid != b.id or t.def_ is None or t.def_.op != O.and_:
            return None
        di = t.def_
        found = False
        for j in range(limit - 1, -1, -1):
            ins_j = b.ins[j]
            if ins_j is di:
                found = True
                break

            if ins_j.op in (O.call, O.coldmap) or is_atomic_op(ins_j.op):
                return None

        if not found:
            return None
        a0, a1 = di.arg0, di.arg1
        if (ref_type(a0) == RTMP and 0 < ref_val(a0) < TMP0) or (ref_type(a1) == RTMP and 0 < ref_val(a1) < TMP0):
            return None
        if ref_type(a0) == RCON:
            a0, a1 = a1, a0
        if ref_type(a0) != RTMP or ref_val(a0) < TMP0 or fn.tmp[ref_val(a0)].slot != -1:
            return None

        if ref_type(a1) == RCON:
            con = fn.con[ref_val(a1)]
            if con.type != CBITS or type(con.bits) is not int:
                return None
            mask = con.bits & (MASK64 if di.cls == KL else MASK32)
            if di.cls == k or (di.cls == KL and k == KW and mask <= MASK32):
                tk = KW if (mask <= MASK32 and arm64_logimm(mask, KW)) else di.cls
                if arm64_logimm(mask, tk):
                    return di, tk, a0, get_con(mask, fn)

            return None

        if ref_type(a1) == RTMP and ref_val(a1) >= TMP0 and fn.tmp[ref_val(a1)].slot == -1 and di.cls == k:
            return di, k, a0, a1
        return None

    @staticmethod
    def _is_zero_const(r: Ref, k: int, fn: Fn) -> bool:
        if ref_type(r) != RCON:
            return False
        c = fn.con[ref_val(r)]
        bits = c.bits
        return c.type == CBITS and type(bits) is int and (wrap32(bits) if k == KW else bits) == 0

    def _selsel(self, fn: Fn, b: Blk, idx: int) -> int:
        """Select a contiguous `sel0` + `sel1`... group into `cmp`/`fcmpe`/`tst` + `csel`."""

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
        rv = ref_val(r)
        ir: Ins | None = None
        ir_idx = isel0
        if rv >= TMP0:
            t = fn.tmp[rv]
            if t.nuse == 1 and t.bid == b.id:
                for j in range(isel0 - 1, -1, -1):
                    ins_j = b.ins[j]
                    if ref_type(ins_j.to) == RTMP and ref_val(ins_j.to) == rv:
                        ir = ins_j
                        ir_idx = j
                        break

                    if ins_j.op in (O.call, O.coldmap) or is_atomic_op(ins_j.op):
                        break

        cc = CINE
        mode = 0  # 0: cmp [r, 0] KW; 1: cmp ir; 2: xtest and_
        cmp_k = KW
        cmp_a0: Ref = r
        cmp_a1: Ref = CON_Z
        test_k = KW
        test_a0: Ref = R
        test_a1: Ref = R
        if ir is not None:
            a0, a1 = ir.arg0, ir.arg1
            no_phys = (
                not (ref_type(a0) == RTMP and 0 < ref_val(a0) < TMP0)
                and not (ref_type(a1) == RTMP and 0 < ref_val(a1) < TMP0)
            )
            ok, ck, c2 = is_cmp(ir.op)
            if ok and no_phys:
                if c2 in (CIEQ, CINE) and ck in (KW, KL) and (x := self._zerocmp(a0, a1, ck, fn)) is not None:
                    if (ta_res := self._find_and_test(b, x, ck, ir_idx, fn)) is not None:
                        and_def, test_k, test_a0, test_a1 = ta_res
                        cc = c2
                        mode = 2
                        nopify(ir)
                        nopify(and_def)

                if mode == 0:
                    cc = c2
                    cmp_k = ck
                    cmp_a0 = a0
                    cmp_a1 = a1
                    mode = 1
                    nopify(ir)

            elif ir.op == O.and_ and no_phys:
                if (ta_res := self._find_and_test(b, r, KW, isel0, fn)) is not None:
                    and_def, test_k, test_a0, test_a1 = ta_res
                    cc = CINE
                    mode = 2
                    nopify(and_def)

        swapped = mode == 1 and kbase(cmp_k) == 0 and rtype(cmp_a0) == RCON
        if swapped:
            cc = cmpop(cc)

        # Emit xsels first (at the bottom of the reverse buffer), then the compare/test immediately above them,
        # then any materializations for xsel operands above the compare/test so NZCV stays untouched and adjacent.
        ctx = self._ctx
        xsels: list[Ins] = []
        isel1 = idx
        while isel0 < isel1:
            ins1 = b.ins[isel1]
            ins1.op = OXSEL + cc
            curi = ctx.curi - 1
            if -curi > len(ctx.insb):
                ctx.grow_insb(-curi)
            ctx.curi = curi
            ctx.insb[curi] = ins1
            xsels.append(ins1)
            isel1 -= 1

        if mode == 2:
            emit(ctx, O.xtest, test_k, R, test_a0, test_a1)
        else:
            check(self._selcmp(cmp_a0, cmp_a1, cmp_k, fn) == swapped)

        tmp = fn.tmp
        for ins1 in xsels:
            k = ins1.cls
            a0 = ins1.arg0
            if self._is_zero_const(a0, k, fn):
                ins1.arg0 = CON_Z
            elif ref_type(a0) != RTMP or tmp[ref_val(a0)].slot != -1:
                ins1.arg0 = self._fixarg(a0, k, False, fn)
            a1 = ins1.arg1
            if self._is_zero_const(a1, k, fn):
                ins1.arg1 = CON_Z
            elif ref_type(a1) != RTMP or tmp[ref_val(a1)].slot != -1:
                ins1.arg1 = self._fixarg(a1, k, False, fn)

        nopify(b.ins[isel0])
        return isel0

    def _seladdr(self, fn: Fn) -> None:
        """
        Not in qbe, whose arm64 selection leaves every address in a register (its amd64 one has the like). Folds:
        1. `add base, offset` / `sub base, offset` (when every use is a non-atomic load/store whose access size can
           encode the offset as scaled uimm12 or unscaled simm9, or a fast-local slot offset) into `[base, #offset]`
           or `SLOT(...)`.
        2. `add base, idx` and `shl idx, #k; add base, shifted` (when every use is a non-atomic load/store matching
           `scale = 1 << k` for `scale in (2, 4, 8)`, or unscaled `scale = 1` for any `sz in (1, 2, 4, 8)`) into
           ARM64 register-offset addressing `[base, idx{, lsl #k}]`.
        Requires uses.
        """

        tmp = fn.tmp
        con = fn.con
        mem = fn.mem
        add = O.add
        sub = O.sub
        use_tag = fn.use_tag
        use_obj = fn.use_obj
        b = fn.start
        while b is not None:
            for i in b.ins:
                op = i.op
                if (op != add and op != sub) or i.cls != KL:
                    continue
                to = i.to
                if ref_type(to) != RTMP or ref_val(to) < TMP0:
                    continue
                t = tmp[ref_val(to)]
                nuse = t.nuse
                uoff = t.use_off
                if t.ndef != 1 or nuse == 0 or uoff < 0:
                    continue
                uend = uoff + nuse

                # Case 1: constant-offset `[base, #off]` or fast-local `SLOT(...)`
                base, r = i.arg0, i.arg1
                has_con = False
                if op == add:
                    if ref_type(r) == RCON:
                        has_con = True
                    elif ref_type(base) == RCON:
                        base, r = r, base
                        has_con = True
                elif ref_type(r) == RCON:
                    has_con = True

                if has_con:
                    if ref_type(base) != RTMP or ref_val(base) < TMP0:
                        continue
                    tb = tmp[ref_val(base)]
                    if tb.ndef != 1:
                        continue
                    c = con[ref_val(r)]
                    raw = c.bits
                    if c.type != CBITS or type(raw) is not int:
                        continue
                    off = -raw if op == sub else raw
                    if not -256 <= off <= 4095 * 8:
                        continue
                    is_local = tb.slot != -1
                    if is_local and (off < 0 or off % 4 != 0 or tb.slot + off // 4 >= fn.slot):
                        continue

                    for uidx in range(uoff, uend):
                        ui = use_obj[uidx]
                        if (use_tag[uidx] >> USE_TY_SHIFT) != UINS or ui is None:
                            break
                        ui = ta.cast(Ins, ui)

                        if is_load(ui.op):
                            sz = loadsz(ui)
                            if not req(ui.arg0, to):
                                break

                        elif is_store(ui.op):
                            sz = storesz(ui)
                            if not req(ui.arg1, to) or req(ui.arg0, to):
                                break

                        else:
                            break

                        if not is_local:
                            scaled_ok = off >= 0 and (off % sz) == 0 and off // sz <= 4095
                            unscaled_ok = -256 <= off <= 255
                            if not scaled_ok and not unscaled_ok:
                                break
                    else:
                        if is_local:
                            slot_ref = SLOT(tb.slot + off // 4)
                            for uidx in range(uoff, uend):
                                ui = ta.cast(Ins, nn(use_obj[uidx]))
                                if is_load(ui.op):
                                    ui.arg0 = slot_ref
                                else:
                                    ui.arg1 = slot_ref
                        else:
                            for uidx in range(uoff, uend):
                                ui = ta.cast(Ins, nn(use_obj[uidx]))
                                mem.append(Addr(Con(CBITS, bits=off), base, R, 1))
                                mref = MEM(len(mem) - 1)
                                if is_load(ui.op):
                                    ui.arg0 = mref
                                else:
                                    ui.arg1 = mref

                        nopify(i)
                    continue

                # Case 2: register-offset `[base, idx]` or `[base, idx, lsl #k]` (add only)
                if op != add:
                    continue
                a0, a1 = i.arg0, i.arg1
                if (
                        ref_type(a0) != RTMP or ref_val(a0) < TMP0 or
                        ref_type(a1) != RTMP or ref_val(a1) < TMP0
                ):
                    continue
                t0 = tmp[ref_val(a0)]
                t1 = tmp[ref_val(a1)]
                if t0.ndef != 1 or t1.ndef != 1 or t0.slot != -1 or t1.slot != -1:
                    continue

                # Verify every use is a non-atomic load or store of size in (1, 2, 4, 8) using `to` solely as address.
                common_sz = 0
                all_same_sz = True
                for uidx in range(uoff, uend):
                    ui = use_obj[uidx]
                    if (use_tag[uidx] >> USE_TY_SHIFT) != UINS or ui is None:
                        break
                    ui = ta.cast(Ins, ui)
                    if is_load(ui.op):
                        sz = loadsz(ui)
                        if not req(ui.arg0, to):
                            break
                    elif is_store(ui.op):
                        sz = storesz(ui)
                        if not req(ui.arg1, to) or req(ui.arg0, to):
                            break
                    else:
                        break
                    if sz not in (1, 2, 4, 8):
                        break
                    if common_sz == 0:
                        common_sz = sz
                    elif sz != common_sz:
                        all_same_sz = False
                else:
                    # Check if either operand is a single-use `shl idx, #log2(common_sz)` that we can fold in too.
                    reg_base = a0
                    reg_idx = a1
                    reg_scale = 1
                    shl_def: Ins | None = None
                    if all_same_sz and common_sz in (2, 4, 8) and not req(a0, a1):
                        want_sh = common_sz.bit_length() - 1
                        for cand_base, cand_sh in ((a0, a1), (a1, a0)):
                            ts = tmp[ref_val(cand_sh)]
                            di = ts.def_
                            if (
                                    ts.nuse == 1 and
                                    di is not None and
                                    di.op == O.shl and
                                    di.cls == KL and
                                    ref_type(di.arg0) == RTMP and
                                    ref_val(di.arg0) >= TMP0 and
                                    ref_type(di.arg1) == RCON
                            ):
                                csh = con[ref_val(di.arg1)]
                                t_raw = tmp[ref_val(di.arg0)]
                                if (
                                        csh.type == CBITS and
                                        type(csh.bits) is int and
                                        (csh.bits & 63) == want_sh and
                                        t_raw.ndef == 1 and
                                        t_raw.slot == -1
                                ):
                                    reg_base = cand_base
                                    reg_idx = di.arg0
                                    reg_scale = common_sz
                                    shl_def = di
                                    break

                    for uidx in range(uoff, uend):
                        ui = ta.cast(Ins, nn(use_obj[uidx]))
                        mem.append(Addr(Con(CBITS, bits=0), reg_base, reg_idx, reg_scale))
                        mref = MEM(len(mem) - 1)
                        if is_load(ui.op):
                            ui.arg0 = mref
                        else:
                            ui.arg1 = mref

                    nopify(i)
                    if shl_def is not None:
                        nopify(shl_def)
            b = b.link

    def arm64_isel(self, fn: Fn) -> bool:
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
                    fn.tmp[ref_val(i.to)].slot = fn.slot
                    fn.slot += sz
                    nopify(i)

            al += 1
            n *= 2

        self._seladdr(fn)

        ctx = self._ctx
        sel = self._sel
        abort = ctx.check_abort
        blk_i = 0
        cfg_changed = False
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

                    p.arg[a] = self._fixarg(p.arg[a], p.cls, True, fn)
                    p = p.link

            if self._seljmp(b_walk, fn):
                cfg_changed = True
            ins = b_walk.ins
            idx = len(ins)
            while idx != 0:
                idx -= 1
                i = ins[idx]
                op = i.op
                if op == O.sel0:
                    check(False)

                if op == O.sel1:
                    idx = self._selsel(fn, b_walk, idx)
                else:
                    sel(i, fn, b_walk, idx)

            # (the instructions in the buffer become the block's own: nothing reads a slot before writing it)
            b_walk.ins = ctx.get_ins()
            b_walk = b_walk.link

        if self._ctx.debug['I']:
            sys.stderr.write('\n> After instruction selection:\n')
            dump.print_fn(self._ctx, fn, sys.stderr)
        return cfg_changed


def arm64_isel(ctx: Context, fn: Fn) -> bool:
    return _Arm64Isel(ctx).arm64_isel(fn)
