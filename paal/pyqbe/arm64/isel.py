"""
arm64 instruction selection — the translation of qbe's ``arm64/isel.c``.

Classifies immediates (12-bit, shifted, cmn-negatable), recognizes logical immediates, fixes constant/slot
arguments into registers, and lowers comparisons/conditional jumps onto cmp/cmn/fcmpe + flag reads.
"""
import sys

from ..bits import MASK64
from ..bits import wrap32
from ..bits import wrap64
from ..cfg import iter_blks
from ..check import check
from ..check import err
from ..check import nn
from ..ops import JJF
from ..ops import OALLOC
from ..ops import OALLOC1
from ..ops import OFLAG
from ..ops import J
from ..ops import O
from ..types import CADDR
from ..types import CALL
from ..types import CBITS
from ..types import CON_Z
from ..types import KL
from ..types import KW
from ..types import NINS
from ..types import RCON
from ..types import RTMP
from ..types import SEXT
from ..types import SLOT
from ..types import STHR
from ..types import TMP
from ..types import Blk
from ..types import Con
from ..types import Fn
from ..types import Ins
from ..types import R
from ..types import Ref
from ..types import kbase
from ..types import kwide
from ..types import req
from ..types import rtype
from ..util import Context
from ..util import argcls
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


class _Arm64Isel:
    def __init__(self, ctx: Context) -> None:
        super().__init__()

        self._ctx = ctx

    def _fixarg(self, r: Ref, k: int, phi: bool, fn: Fn) -> Ref:
        t_ = self._ctx.T
        r0 = r
        if rtype(r0) == RCON:
            c = fn.con[r0.val]
            # qbe 80d745c: an extern address (any target) or an apple thread-local is materialized in a register, and
            # any offset is added afterwards - for an extern, after the GOT load (the GOT entry is for the symbol
            # alone).
            if c.type == CADDR and ((c.sym.type & SEXT) or (t_.apple and (c.sym.type & STHR))):
                r1 = new_tmp(self._ctx, 'isel', KL, fn)
                ret = r1
                if c.bits:
                    r2 = new_tmp(self._ctx, 'isel', KL, fn)
                    cc = Con(type=CBITS, bits=c.bits)
                    r3 = new_con(cc, fn)
                    emit(self._ctx, O.add, KL, r1, r2, r3)
                    r1 = r2
                if t_.apple and (c.sym.type & STHR):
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
            else:
                from ..emit import stashbits

                n = stashbits(self._ctx, c.bits, 8 if kwide(k) else 4)
                cc = Con(type=CADDR)
                buf = f'"{t_.asloc}fp{n}"'
                cc.sym.id = intern(self._ctx, buf)
                fn.con.append(cc)
                r2 = new_tmp(self._ctx, 'isel', KL, fn)
                emit(self._ctx, O.load, k, r1, r2, R)
                emit(self._ctx, O.copy, KL, r2, Ref(RCON, fn.ncon - 1), R)
            return r1
        if rtype(r0) == RTMP:
            s = fn.tmp[r0.val].slot
            if s == -1:
                return r0
            r1 = new_tmp(self._ctx, 'isel', KL, fn)
            emit(self._ctx, O.addr, KL, r1, SLOT(s), R)
            return r1
        return r0

    def _selcmp(self, arg: list[Ref], k: int, fn: Fn) -> bool:
        if kbase(k) == 1:
            emit(self._ctx, O.afcmp, k, R, arg[0], arg[1])
            iarg = self._ctx.insb[self._ctx.curi]
            iarg.arg[0] = self._fixarg(iarg.arg[0], k, False, fn)
            iarg.arg[1] = self._fixarg(iarg.arg[1], k, False, fn)
            return False
        swap = rtype(arg[0]) == RCON
        if swap:
            arg[0], arg[1] = arg[1], arg[0]
        fix = True
        cmp = O.acmp
        r = arg[1]
        if rtype(r) == RCON:
            c = fn.con[r.val]
            cls_, n = _imm(c, k)
            if cls_ in (_IPLO12, _IPHI12):
                fix = False
            elif cls_ in (_INLO12, _INHI12):
                cmp = O.acmn
                r = get_con(n, fn)
                fix = False
        emit(self._ctx, cmp, k, R, arg[0], r)
        iarg = self._ctx.insb[self._ctx.curi]
        iarg.arg[0] = self._fixarg(iarg.arg[0], k, False, fn)
        if fix:
            iarg.arg[1] = self._fixarg(iarg.arg[1], k, False, fn)
        return swap

    def _callable(self, r: Ref, fn: Fn) -> bool:
        if rtype(r) == RTMP:
            return True
        if rtype(r) == RCON:
            c = fn.con[r.val]
            if c.type == CADDR and c.bits == 0:
                return True
        return False

    def _sel(self, i: Ins, fn: Fn) -> None:
        if OALLOC <= i.op <= OALLOC1:
            i0pos = self._ctx.curi - 1
            salloc(self._ctx, i.to, i.arg[0], fn)
            i0 = self._ctx.insb[i0pos]
            i0.arg[0] = self._fixarg(i0.arg[0], KL, False, fn)
            return
        ok, ck, cc = is_cmp(i.op)
        if ok:
            emit(self._ctx, OFLAG, i.cls, i.to, R, R)
            i0 = self._ctx.insb[self._ctx.curi]
            if self._selcmp(i.arg, ck, fn):
                i0.op = OFLAG + cmpop(cc)
            else:
                i0.op = OFLAG + cc
            return
        if i.op == O.call and self._callable(i.arg[0], fn):
            emiti(self._ctx, i)
            return
        if i.op != O.nop:
            emiti(self._ctx, i)
            iarg = self._ctx.insb[self._ctx.curi]  # fixarg() can change curi
            iarg.arg[0] = self._fixarg(iarg.arg[0], argcls(i, 0), False, fn)
            iarg.arg[1] = self._fixarg(iarg.arg[1], argcls(i, 1), False, fn)

    def _seljmp(self, b: Blk, fn: Fn) -> None:
        if b.jmp.type in (J.ret0, J.jmp, J.hlt):
            return
        check(b.jmp.type == J.jnz)
        r = b.jmp.arg
        use = -1
        b.jmp.arg = R
        ir = None
        idx = b.nins
        while idx > 0:
            idx -= 1
            if req(b.ins[idx].to, r):
                use = fn.tmp[r.val].nuse
                ir = b.ins[idx]
                break
        if ir is not None and use == 1:
            ok, ck, cc = is_cmp(ir.op)
            if ok:
                if self._selcmp(ir.arg, ck, fn):
                    cc = cmpop(cc)
                b.jmp.type = JJF + cc
                nopify(ir)
                return
        self._selcmp([r, CON_Z], KW, fn)
        b.jmp.type = J.jfine

    def arm64_isel(self, fn: Fn) -> None:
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
                    fn.tmp[i.to.val].slot = fn.slot
                    fn.slot += sz
                    nopify(i)
            al += 1
            n *= 2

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
                    p.arg[a] = self._fixarg(p.arg[a], p.cls, True, fn)
                    p = p.link
            self._seljmp(b, fn)
            idx = b.nins
            while idx != 0:
                idx -= 1
                self._sel(b.ins[idx].copy(), fn)
            idup(b, self._ctx.insb[self._ctx.curi:NINS])

        if self._ctx.debug['I']:
            from .. import parse  # deferred to avoid import cycle headaches

            sys.stderr.write('\n> After instruction selection:\n')
            parse.print_fn(self._ctx, fn, sys.stderr)


def arm64_isel(ctx: Context, fn: Fn) -> None:
    _Arm64Isel(ctx).arm64_isel(fn)
