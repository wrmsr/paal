"""
The RISC-V LP64D ABI lowering - the translation of qbe's ``rv64/abi.c``.

Flattens small float-bearing structs onto FP registers (``_fpstruct``), classifies the rest onto integer registers
or the stack (``Cstk1``/``Cstk2`` halves, ``Cptr`` for large), and lowers calls/params/returns/varargs.
"""
import typing as ta

from ...analysis.cfg import iter_blks
from ...ir.check import check
from ...ir.check import die
from ...ir.check import err
from ...ir.check import nn
from ...ir.dump import IrDumper
from ...ir.insbuf import InsBuf
from ...ir.insbuf import emit
from ...ir.insbuf import emiti
from ...ir.ops import J
from ...ir.ops import O
from ...ir.ops import is_arg
from ...ir.ops import is_par
from ...ir.ops import is_ret
from ...ir.types import CALL
from ...ir.types import FB
from ...ir.types import FD
from ...ir.types import FEND
from ...ir.types import FH
from ...ir.types import FL
from ...ir.types import FPAD
from ...ir.types import FS
from ...ir.types import FTYP
from ...ir.types import FW
from ...ir.types import INT
from ...ir.types import KD
from ...ir.types import KL
from ...ir.types import KS
from ...ir.types import KW
from ...ir.types import RCALL
from ...ir.types import RTMP
from ...ir.types import RTYPE
from ...ir.types import SLOT
from ...ir.types import TMP
from ...ir.types import Blk
from ...ir.types import Fn
from ...ir.types import Ins
from ...ir.types import R
from ...ir.types import Ref
from ...ir.types import Target
from ...ir.types import Typ
from ...ir.types import kbase
from ...ir.types import kwide
from ...ir.types import ref_val
from ...ir.types import rtype
from ...ir.util import get_con
from ...ir.util import idup
from ...ir.util import new_tmp
from ...opt.abi import load_aggregate
from .types import A0
from .types import FA0
from .types import T5


##


_CPTR = 1  # replaced by a pointer
_CSTK1 = 2  # pass first XLEN on the stack
_CSTK2 = 4  # pass second XLEN on the stack
_CSTK = _CSTK1 | _CSTK2
_CFPINT = 8  # float passed like integer


class _Class:
    __slots__ = (
        'class_',
        'type',
        'reg',
        'cls',
        'off',
        'ngp',
        'nfp',
        'nreg',
    )

    def __init__(self) -> None:
        super().__init__()

        self.class_ = 0
        self.type: Typ | None = None
        self.reg = [0, 0]
        self.cls = [0, 0]
        self.off = [0, 0]
        self.ngp = 0  # only valid after _typclass()
        self.nfp = 0  # ditto
        self.nreg = 0


class _Params:
    __slots__ = (
        'ngp',
        'nfp',
        'stk',
    )

    def __init__(self, ngp: int = 0, nfp: int = 0, stk: int = 0) -> None:
        super().__init__()

        self.ngp = ngp
        self.nfp = nfp
        self.stk = stk  # stack offset for varargs


# sized like C's gpreg[10]/fpreg[10]: the tail zeros are junk registers read (and discarded) when classification
# runs out of real ones
_GPREG = (
    A0,
    A0 + 1,
    A0 + 2,
    A0 + 3,
    A0 + 4,
    A0 + 5,
    A0 + 6,
    A0 + 7,
    0,
    0,
)
_FPREG = (
    FA0,
    FA0 + 1,
    FA0 + 2,
    FA0 + 3,
    FA0 + 4,
    FA0 + 5,
    FA0 + 6,
    FA0 + 7,
    0,
    0,
)


# layout of call's second argument (RCall)
#
#  29   12    8    4  2  0
#  |mask|x|xxxx|xxxx|xx|xx|                  range
#        |   |    |  |  ` gp regs returned (0..2)
#        |   |    |  ` fp regs returned    (0..2)
#        |   |    ` gp regs passed         (0..8)
#        |    ` fp regs passed             (0..8)
#        ` env pointer passed in t5        (0..1)
#   ` skipped integer registers (bits 13..20) for aligned variadic pairs


def rv64_retregs(r: Ref, p: list[int] | None) -> int:
    check(rtype(r) == RCALL)
    ngp = ref_val(r) & 3
    nfp = (ref_val(r) >> 2) & 3
    if p is not None:
        p[0] = ngp
        p[1] = nfp

    b = 0
    for n in range(ngp):
        b |= 1 << (A0 + n)
    for n in range(nfp):
        b |= 1 << (FA0 + n)
    return b


def rv64_argregs(r: Ref, p: list[int] | None) -> int:
    check(rtype(r) == RCALL)
    ngp = (ref_val(r) >> 4) & 15
    nfp = (ref_val(r) >> 8) & 15
    t5 = (ref_val(r) >> 12) & 1
    gp = ((1 << ngp) - 1) & ~(ref_val(r) >> 13)
    if p is not None:
        p[0] = gp.bit_count() + t5
        p[1] = nfp

    return (gp << A0) | (((1 << nfp) - 1) << FA0) | (t5 << T5)


def _align_stack_pair(c: _Class) -> bool:
    # A fully stacked pair retains its type's alignment. A split pair has just
    # one XLEN word on the stack and a large aggregate is passed by pointer.
    return c.class_ & _CSTK == _CSTK and c.type is not None and c.type.align == 4


_ST = frozendict({
    KW: O.storew,
    KL: O.storel,
    KS: O.stores,
    KD: O.stored,
})


class _Rv64Abi:
    def __init__(
            self,
            buf: InsBuf,
            types: ta.Sequence[Typ],
            *,
            dumper: IrDumper | None = None,
    ) -> None:
        super().__init__()

        self._buf = buf
        self._types = types
        self._dumper = dumper

    def _fpstruct(self, t: Typ, off: int, c: _Class) -> int:
        if t.isunion or t.isdark:
            return -1

        for f in t.fields[0]:
            if f.type == FEND:
                break

            if f.type == FPAD:
                off += f.len

            elif f.type == FTYP:
                nested = self._types[f.len]
                if self._fpstruct(nested, off, c) == -1:
                    return -1
                off += nested.size

            else:
                n = c.nfp + c.ngp
                if n == 2:
                    return -1

                if f.type in (FB, FH, FW):
                    c.cls[n] = KW
                    c.ngp += 1

                elif f.type == FL:
                    c.cls[n] = KL
                    c.ngp += 1

                elif f.type == FS:
                    c.cls[n] = KS
                    c.nfp += 1

                elif f.type == FD:
                    c.cls[n] = KD
                    c.nfp += 1

                else:
                    die('unreachable')

                c.off[n] = off
                off += f.len

        return c.nfp

    def _typclass(self, c: _Class, t: Typ, fpabi: bool, gp: tuple[int, ...], fp: tuple[int, ...]) -> None:
        c.type = t
        c.class_ = 0
        c.ngp = 0
        c.nfp = 0

        if t.align > 4:
            err('alignments larger than 16 are not supported')

        if t.isdark or t.size > 16 or t.size == 0:
            # large structs are replaced by a pointer to some caller-allocated memory
            c.class_ |= _CPTR
            c.cls[0] = KL
            c.off[0] = 0
            c.ngp = 1

        elif not fpabi or self._fpstruct(t, 0, c) <= 0:
            n = 0
            while 8 * n < t.size:
                c.cls[n] = KL
                c.off[n] = 8 * n
                n += 1

            c.nfp = 0
            c.ngp = n

        c.nreg = c.nfp + c.ngp
        gpi = 0
        fpi = 0
        for i in range(c.nreg):
            if kbase(c.cls[i]) == 0:
                c.reg[i] = gp[gpi]
                gpi += 1
            else:
                c.reg[i] = fp[fpi]
                fpi += 1

    def _sttmps(self, tmp: list[Ref], ntmp: int, c: _Class, mem: Ref, fn: Fn) -> None:
        check(ntmp > 0)
        check(ntmp <= 2)
        for i in range(ntmp):
            tmp[i] = new_tmp('abi', c.cls[i], fn)
            r = new_tmp('abi', KL, fn)
            emit(self._buf, _ST[c.cls[i]], 0, R, tmp[i], r)
            emit(self._buf, O.add, KL, r, mem, get_con(c.off[i], fn))

    def _ldregs(self, c: _Class, mem: Ref, fn: Fn) -> None:
        for i in range(c.nreg):
            r = new_tmp('abi', KL, fn)
            load_aggregate(self._buf, c.cls[i], TMP(c.reg[i]), r, nn(c.type).size - c.off[i], fn)
            emit(self._buf, O.add, KL, r, mem, get_con(c.off[i], fn))

    def _selret(self, b: Blk, fn: Fn) -> None:
        j = b.jmp.type

        if not is_ret(j) or j == J.ret0:
            return

        r = b.jmp.arg
        b.jmp.type = J.ret0

        if j == J.retc:
            cr = _Class()
            self._typclass(cr, self._types[fn.retty], True, _GPREG, _FPREG)
            if cr.class_ & _CPTR:
                check(rtype(fn.retr) == RTMP)
                emit(self._buf, O.blit1, 0, R, INT(nn(cr.type).size), R)
                emit(self._buf, O.blit0, 0, R, r, fn.retr)
                cty = 0
            else:
                self._ldregs(cr, r, fn)
                cty = (cr.nfp << 2) | cr.ngp
        else:
            k = j - J.retw
            if kbase(k) == 0:
                emit(self._buf, O.copy, k, TMP(A0), r, R)
                cty = 1
            else:
                emit(self._buf, O.copy, k, TMP(FA0), r, R)
                cty = 1 << 2

        b.jmp.arg = CALL(cty)

    def _argsclass(self, ins: list[Ins], i0: int, i1: int, carg: list[_Class], retptr: bool) -> int:
        gpi = 0
        fpi = 0
        ngp = 8
        nfp = 8
        vararg = False
        skipped = 0
        envc = 0
        if retptr:
            gpi += 1
            ngp -= 1

        for idx in range(i0, i1):
            i = ins[idx]
            c = carg[idx - i0]
            if i.op in (O.par, O.arg):
                c.cls[0] = i.cls
                if not vararg and kbase(i.cls) == 1 and nfp > 0:
                    nfp -= 1
                    c.reg[0] = _FPREG[fpi]
                    fpi += 1

                elif ngp > 0:
                    if kbase(i.cls) == 1:
                        c.class_ |= _CFPINT
                    ngp -= 1
                    c.reg[0] = _GPREG[gpi]
                    gpi += 1

                else:
                    c.class_ |= _CSTK1

            elif i.op == O.argv:
                vararg = True

            elif i.op in (O.parc, O.argc):
                t = self._types[ref_val(i.arg0)]
                # Variadic aggregates follow the integer convention. A 16-byte
                # aligned pair starts at an even register or goes wholly on the stack.
                if vararg and t.align == 4 and not t.isdark and 0 < t.size <= 16 and gpi & 1:
                    skipped |= 1 << gpi
                    gpi += 1
                    ngp -= 1
                self._typclass(c, t, not vararg, _GPREG[gpi:], _FPREG[fpi:])
                if c.nfp and (c.nfp > nfp or c.ngp > ngp):
                    self._typclass(c, t, False, _GPREG[gpi:], _FPREG[fpi:])
                check(c.nfp <= nfp)
                if c.ngp <= ngp:
                    ngp -= c.ngp
                    nfp -= c.nfp
                    gpi += c.ngp
                    fpi += c.nfp

                elif ngp > 0:
                    check(c.ngp == 2)
                    check(c.class_ == 0)
                    c.class_ |= _CSTK2
                    c.nreg = 1
                    ngp -= 1
                    gpi += 1

                else:
                    c.class_ |= _CSTK1
                    if c.nreg > 1:
                        c.class_ |= _CSTK2
                    c.nreg = 0

            elif i.op in (O.pare, O.arge):
                c.reg[0] = T5
                c.cls[0] = KL
                envc = 1

        return skipped << 13 | envc << 12 | gpi << 4 | fpi << 8

    def _stkblob(self, r: Ref, t: Typ, fn: Fn, ilp: list[Ins]) -> None:
        al = t.align - 2  # specific to NAlign == 3
        if al < 0:
            al = 0
        sz = (t.size + 7) & ~7
        ilp.append(Ins(O.alloc4 + al, KL, r, get_con(sz, fn), R))

    def _selcall(self, fn: Fn, ins: list[Ins], i0: int, i1: int, ilp: list[Ins]) -> None:
        ic = ins[i1]
        ca = [_Class() for _ in range(i1 - i0)]
        cr = _Class()

        has_struct_ret = rtype(ic.arg1) == RTYPE
        if has_struct_ret:
            self._typclass(cr, self._types[ref_val(ic.arg1)], True, _GPREG, _FPREG)

        cty = self._argsclass(ins, i0, i1, ca, bool(cr.class_ & _CPTR))
        stk = 0
        for idx in range(i0, i1):
            i = ins[idx]
            c = ca[idx - i0]
            if i.op == O.argv:
                continue

            if c.class_ & _CPTR:
                i.arg0 = new_tmp('abi', KL, fn)
                self._stkblob(i.arg0, nn(c.type), fn, ilp)
                i.op = O.arg

            if _align_stack_pair(c):
                stk += stk & 15
            if c.class_ & _CSTK1:
                stk += 8
            if c.class_ & _CSTK2:
                stk += 8

        stk += stk & 15
        if stk:
            emit(self._buf, O.salloc, KL, R, get_con(-stk, fn), R)

        if has_struct_ret:
            self._stkblob(ic.to, nn(cr.type), fn, ilp)
            cty |= (cr.nfp << 2) | cr.ngp
            if cr.class_ & _CPTR:
                # spill & rega expect calls to be followed by copies from regs, so we emit a dummy
                emit(self._buf, O.copy, KW, R, TMP(A0), R)
            else:
                tmp = [R, R]
                self._sttmps(tmp, cr.nreg, cr, ic.to, fn)
                for j in range(cr.nreg):
                    r = TMP(cr.reg[j])
                    emit(self._buf, O.copy, cr.cls[j], tmp[j], r, R)

        elif kbase(ic.cls) == 0:
            emit(self._buf, O.copy, ic.cls, ic.to, TMP(A0), R)
            cty |= 1

        else:
            emit(self._buf, O.copy, ic.cls, ic.to, TMP(FA0), R)
            cty |= 1 << 2

        emit(self._buf, O.call, 0, R, ic.arg0, CALL(cty))

        if cr.class_ & _CPTR:
            # struct return argument
            emit(self._buf, O.copy, KL, TMP(A0), ic.to, R)

        # move arguments into registers
        for idx in range(i0, i1):
            i = ins[idx]
            c = ca[idx - i0]
            if i.op == O.argv or c.class_ & _CSTK1:
                continue

            if i.op == O.argc:
                self._ldregs(c, i.arg1, fn)

            elif c.class_ & _CFPINT:
                k = KL if kwide(c.cls[0]) else KW
                r = new_tmp('abi', k, fn)
                emit(self._buf, O.copy, k, TMP(c.reg[0]), r, R)
                c.reg[0] = ref_val(r)

            else:
                emit(self._buf, O.copy, c.cls[0], TMP(c.reg[0]), i.arg0, R)

        for idx in range(i0, i1):
            i = ins[idx]
            c = ca[idx - i0]
            if c.class_ & _CFPINT:
                k = KL if kwide(c.cls[0]) else KW
                emit(self._buf, O.cast, k, TMP(c.reg[0]), i.arg0, R)

            if c.class_ & _CPTR:
                emit(self._buf, O.blit1, 0, R, INT(nn(c.type).size), R)
                emit(self._buf, O.blit0, 0, R, i.arg1, i.arg0)

        if not stk:
            return

        # populate the stack
        off = 0
        r = new_tmp('abi', KL, fn)
        for idx in range(i0, i1):
            i = ins[idx]
            c = ca[idx - i0]
            if i.op == O.argv or not (c.class_ & _CSTK):
                continue

            if i.op == O.arg:
                r1 = new_tmp('abi', KL, fn)
                emit(self._buf, O.storew + i.cls, KW, R, i.arg0, r1)
                if i.cls == KW:
                    # TODO: we only need this sign extension for l temps passed as w arguments
                    # (see rv64/isel.c:fixarg)
                    cur = self._buf.insb[self._buf.curi]
                    cur.op = O.storel
                    cur.arg0 = new_tmp('abi', KL, fn)
                    emit(self._buf, O.extsw, KL, cur.arg0, i.arg0, R)

                emit(self._buf, O.add, KL, r1, r, get_con(off, fn))
                off += 8

            if i.op == O.argc:
                if _align_stack_pair(c):
                    off += off & 15
                if c.class_ & _CSTK1:
                    r1 = new_tmp('abi', KL, fn)
                    r2 = new_tmp('abi', KL, fn)
                    emit(self._buf, O.storel, 0, R, r2, r1)
                    emit(self._buf, O.add, KL, r1, r, get_con(off, fn))
                    load_aggregate(self._buf, KL, r2, i.arg1, nn(c.type).size, fn)
                    off += 8

                if c.class_ & _CSTK2:
                    r1 = new_tmp('abi', KL, fn)
                    r2 = new_tmp('abi', KL, fn)
                    emit(self._buf, O.storel, 0, R, r2, r1)
                    emit(self._buf, O.add, KL, r1, r, get_con(off, fn))
                    r1 = new_tmp('abi', KL, fn)
                    load_aggregate(self._buf, KL, r2, r1, nn(c.type).size - 8, fn)
                    emit(self._buf, O.add, KL, r1, i.arg1, get_con(8, fn))
                    off += 8

        emit(self._buf, O.salloc, KL, r, get_con(stk, fn), R)

    def _selpar(self, fn: Fn, ins: list[Ins], i0: int, i1: int) -> _Params:
        ca = [_Class() for _ in range(i1 - i0)]
        cr = _Class()
        self._buf.curi = 0

        if fn.retty >= 0:
            self._typclass(cr, self._types[fn.retty], True, _GPREG, _FPREG)
            if cr.class_ & _CPTR:
                fn.retr = new_tmp('abi', KL, fn)
                emit(self._buf, O.copy, KL, fn.retr, TMP(A0), R)

        cty = self._argsclass(ins, i0, i1, ca, bool(cr.class_ & _CPTR))
        fn.reg = rv64_argregs(CALL(cty), None)

        il: list[Ins] = []
        tmp = [R] * 17
        t = 0
        for idx in range(i0, i1):
            i = ins[idx]
            c = ca[idx - i0]
            if c.class_ & _CFPINT:
                r = i.to
                k = c.cls[0]
                c.cls[0] = KL if kwide(k) else KW
                i.to = new_tmp('abi', k, fn)
                emit(self._buf, O.cast, k, r, i.to, R)

            if i.op == O.parc and not (c.class_ & _CPTR) and c.nreg != 0:
                nt = c.nreg
                if c.class_ & _CSTK2:
                    c.cls[1] = KL
                    c.off[1] = 8
                    check(nt == 1)
                    nt = 2

                sub = [R, R]
                self._sttmps(sub, nt, c, i.to, fn)
                for j in range(nt):
                    tmp[t + j] = sub[j]
                self._stkblob(i.to, nn(c.type), fn, il)
                t += nt

        for ins_il in reversed(il):
            emiti(self._buf, ins_il)

        t = 0
        s = 2 + 8 * int(fn.vararg)
        for idx in range(i0, i1):
            i = ins[idx]
            c = ca[idx - i0]
            if i.op == O.parc and not (c.class_ & _CPTR):
                if c.nreg == 0:
                    if _align_stack_pair(c):
                        s += s & 1
                    fn.tmp[ref_val(i.to)].slot = -s
                    s += 2 if c.class_ & _CSTK2 else 1
                    continue

                for j in range(c.nreg):
                    r = TMP(c.reg[j])
                    emit(self._buf, O.copy, c.cls[j], tmp[t], r, R)
                    t += 1

                if c.class_ & _CSTK2:
                    emit(self._buf, O.load, KL, tmp[t], SLOT(-s), R)
                    t += 1
                    s += 1

            elif c.class_ & _CSTK1:
                emit(self._buf, O.load, c.cls[0], i.to, SLOT(-s), R)
                s += 1

            else:
                emit(self._buf, O.copy, c.cls[0], i.to, TMP(c.reg[0]), R)

        return _Params(
            stk=s,
            ngp=(cty >> 4) & 15,
            nfp=(cty >> 8) & 15,
        )

    def _selvaarg(self, fn: Fn, i: Ins) -> None:
        loc = new_tmp('abi', KL, fn)
        newloc = new_tmp('abi', KL, fn)
        emit(self._buf, O.storel, KW, R, newloc, i.arg0)
        emit(self._buf, O.add, KL, newloc, loc, get_con(8, fn))
        emit(self._buf, O.load, i.cls, i.to, loc, R)
        emit(self._buf, O.load, KL, loc, i.arg0, R)

    def _selvastart(self, fn: Fn, p: _Params, ap: Ref) -> None:
        rsave = new_tmp('abi', KL, fn)
        emit(self._buf, O.storel, KW, R, rsave, ap)
        s = p.stk if p.stk > 2 + 8 * int(fn.vararg) else 2 + p.ngp
        emit(self._buf, O.addr, KL, rsave, SLOT(-s), R)

    def rv64_abi(self, fn: Fn) -> bool:
        for b in iter_blks(fn):
            b.visit = 0

        # lower parameters
        b = nn(fn.start)
        npar = 0
        for i in b.ins:
            if not is_par(i.op):
                break
            npar += 1

        p = self._selpar(fn, b.ins, 0, npar)
        b.ins = [x.copy() for x in self._buf.get_ins()] + b.ins[npar:]

        # lower calls, returns, and vararg instructions
        il: list[Ins] = []
        b = nn(fn.start)
        while True:
            b1 = b.link
            b = b1 if b1 is not None else nn(fn.start)  # do it last
            if b.visit:
                if b is fn.start:
                    break
                continue

            self._buf.curi = 0
            self._selret(b, fn)
            idx = b.nins
            while idx != 0:
                idx -= 1
                i = b.ins[idx]
                if i.op == O.call:
                    i0 = idx
                    while i0 > 0 and is_arg(b.ins[i0 - 1].op):
                        i0 -= 1
                    self._selcall(fn, b.ins, i0, idx, il)
                    idx = i0

                elif i.op == O.vastart:
                    self._selvastart(fn, p, i.arg0)

                elif i.op == O.vaarg:
                    self._selvaarg(fn, i)

                elif is_arg(i.op):
                    die('unreachable')

                else:
                    emiti(self._buf, i)

            if b is fn.start:
                for ri in reversed(il):
                    emiti(self._buf, ri)

            idup(b, self._buf.get_ins())
            if b is fn.start:
                break

        if self._dumper is not None and self._dumper.flags.abi:
            self._dumper.print_fn(fn, '\n> After ABI lowering:\n')
        return False


def rv64_abi(
        fn: Fn,
        buf: InsBuf,
        types: ta.Sequence[Typ],
        target: Target,
        dumper: IrDumper | None = None,
) -> bool:
    del target
    return _Rv64Abi(buf, types, dumper=dumper).rv64_abi(fn)
