"""
The AAPCS64 ABI lowering - the translation of qbe's ``arm64/abi.c``.

Classifies aggregates (HFA detection included), lowers calls/params/returns to register copies and stack
loads/stores/blits, expands vastart/vaarg (apple and standard variants), and provides the apple pre-pass that
inserts the sub-word sign extensions C expects.
"""
import typing as ta

from ...analysis.cfg import new_blk
from ...analysis.cfg import new_phi
from ...analysis.cfg import uniq_blks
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
from ...ir.ops import is_argbh
from ...ir.ops import is_par
from ...ir.ops import is_parbh
from ...ir.ops import is_ret
from ...ir.ops import is_retbh
from ...ir.types import CALL
from ...ir.types import CC_DEFAULT
from ...ir.types import CC_PRESERVE_GPR
from ...ir.types import CON_Z
from ...ir.types import FD
from ...ir.types import FEND
from ...ir.types import FS
from ...ir.types import FTYP
from ...ir.types import INT
from ...ir.types import KD
from ...ir.types import KL
from ...ir.types import KS
from ...ir.types import KW
from ...ir.types import KX
from ...ir.types import RCALL
from ...ir.types import RINT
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
from ...ir.types import req
from ...ir.types import rsval
from ...ir.types import rtype
from ...ir.util import get_con
from ...ir.util import idup
from ...ir.util import new_tmp
from ...opt.abi import ABI_KIND
from ...opt.abi import ACALL
from ...opt.abi import ACOLDMAP
from ...opt.abi import AVAARG
from ...opt.abi import AVASTART
from ...opt.abi import AXXX
from ...opt.abi import load_aggregate
from .types import FP
from .types import IP0
from .types import IP1
from .types import LR
from .types import NFPS
from .types import NGPS
from .types import R0
from .types import R8
from .types import R9
from .types import R18
from .types import SP
from .types import V0


##


_CSTK = 1  # pass on the stack
_CPTR = 2  # replaced by a pointer


class _Class:
    __slots__ = (
        'class_',
        'ishfa',
        'hfa_base',
        'hfa_size',
        'size',
        'align',
        't',
        'nreg',
        'ngp',
        'nfp',
        'reg',
        'cls',
    )

    def __init__(self) -> None:
        super().__init__()

        self.class_ = 0
        self.ishfa = False
        self.hfa_base = 0
        self.hfa_size = 0
        self.size = 0
        self.align = 0
        self.t: Typ | None = None
        self.nreg = 0
        self.ngp = 0
        self.nfp = 0
        self.reg = [0, 0, 0, 0]
        self.cls = [0, 0, 0, 0]


# sized like C's gpreg[12]/fpreg[12]: the tail zeros are junk registers read (and discarded) when classification
# runs out of real ones
_GPREG = (
    R0,
    R0 + 1,
    R0 + 2,
    R0 + 3,
    R0 + 4,
    R0 + 5,
    R0 + 6,
    R0 + 7,
    0,
    0,
    0,
    0,
)
_FPREG = (
    V0,
    V0 + 1,
    V0 + 2,
    V0 + 3,
    V0 + 4,
    V0 + 5,
    V0 + 6,
    V0 + 7,
    0,
    0,
    0,
    0,
)

_STORE = frozendict({
    KW: O.storew,
    KL: O.storel,
    KS: O.stores,
    KD: O.stored,
})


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
        self.stk = stk


# layout of call's second argument (RCall)
#
#  29    25      17 15 14 13    9    5   2  0
#  |0..|xxxxxxxx|cc|x|x|xxxx|xxxx|xxx|xx|       range
#       |        |  | |    |    |   |  ` gp regs returned (0..2)
#       |        |  | |    |    |   ` fp regs returned    (0..4)
#       |        |  | |    |    ` gp regs passed          (0..8)
#       |        |  | |     ` fp regs passed              (0..8)
#       |        |  | ` indirect result register x8 used  (0..1)
#       |        |  ` env pointer passed in x9            (0..1)
#       |        ` calling convention (0=default, 1=preserve_gpr, 2=preserve_all)
#       ` skipped GP arg regs (bitmask over x0..x7 for AAPCS64 C.8 align-16 even-reg padding)


_ARM64_RGLOB_MASK = (1 << FP) | (1 << SP) | (1 << IP1) | (1 << R18)
_ARM64_GPR_RSAVE_MASK = 0
for _r in (*range(R0, R0 + 16), IP0, IP1, R18, LR):
    _ARM64_GPR_RSAVE_MASK |= 1 << _r
_ARM64_FPR_RSAVE_MASK = 0
for _r in (*range(V0, V0 + 8), *range(V0 + 16, V0 + 31)):
    _ARM64_FPR_RSAVE_MASK |= 1 << _r
_ARM64_RSAVE_MASK = _ARM64_GPR_RSAVE_MASK | _ARM64_FPR_RSAVE_MASK


def arm64_retregs(r: Ref, p: list[int] | None) -> int:
    check(rtype(r) == RCALL)
    ngp = ref_val(r) & 3
    nfp = (ref_val(r) >> 2) & 7
    if p is not None:
        p[0] = ngp
        p[1] = nfp

    b = 0
    for n in range(ngp):
        b |= 1 << (R0 + n)
    for n in range(nfp):
        b |= 1 << (V0 + n)
    return b


def arm64_argregs(r: Ref, p: list[int] | None) -> int:
    check(rtype(r) == RCALL)
    ngp = (ref_val(r) >> 5) & 15
    nfp = (ref_val(r) >> 9) & 15
    x8 = (ref_val(r) >> 13) & 1
    x9 = (ref_val(r) >> 14) & 1
    skipped = (ref_val(r) >> 17) & 0xff
    gp = ((1 << ngp) - 1) & ~skipped
    if p is not None:
        p[0] = gp.bit_count() + x8 + x9
        p[1] = nfp

    return (gp << R0) | (((1 << nfp) - 1) << V0) | (x8 << R8) | (x9 << R9)


def arm64_callclobber(r: Ref, p: list[int] | None) -> int:
    check(rtype(r) == RCALL)
    cc = (ref_val(r) >> 15) & 3
    if cc == CC_DEFAULT:
        if p is not None:
            p[0] = NGPS
            p[1] = NFPS
        return _ARM64_RSAVE_MASK

    ret_m = arm64_retregs(r, None)
    arg_m = arm64_argregs(r, None)
    # `IP0` (x16, call target / veneer scratch) and `LR` (x30, overwritten by `bl`/`blr`) are always clobbered.
    # `IP1` and `R18` are already in `rglob` (counted in `b.r`), so exclude `_ARM64_RGLOB_MASK` from `gmask`.
    gmask = (((ret_m | arg_m) & _ARM64_GPR_RSAVE_MASK) | (1 << IP0) | (1 << LR)) & ~_ARM64_RGLOB_MASK
    if cc == CC_PRESERVE_GPR:
        fmask = _ARM64_FPR_RSAVE_MASK
        nf = NFPS
    else:
        fmask = (ret_m | arg_m) & _ARM64_FPR_RSAVE_MASK
        nf = fmask.bit_count()

    if p is not None:
        p[0] = gmask.bit_count()
        p[1] = nf
    return gmask | fmask


class _Arm64Abi:
    def __init__(
            self,
            buf: InsBuf,
            types: ta.Sequence[Typ] = (),
            *,
            apple: bool = False,
            dumper: IrDumper | None = None,
    ) -> None:
        super().__init__()

        self._buf = buf
        self._types = types
        self._apple = apple
        self._dumper = dumper

    def _isfloatv(self, t: Typ, cls: list[int]) -> bool:
        if t.isdark:
            return False

        max_sz = 0
        for n in range(t.nunion):
            sz = 0
            for f in t.fields[n]:
                if f.type == FEND:
                    break

                if f.type == FS:
                    if cls[0] == KD:
                        return False
                    cls[0] = KS
                    sz += 4

                elif f.type == FD:
                    if cls[0] == KS:
                        return False
                    cls[0] = KD
                    sz += 8

                elif f.type == FTYP:
                    sub = self._types[f.len]
                    if not self._isfloatv(sub, cls):
                        return False
                    sz += sub.size

                else:
                    return False

            if sz > max_sz:
                max_sz = sz

        return max_sz == t.size

    def _typclass(self, c: _Class, t: Typ, gp: tuple[int, ...], fp: tuple[int, ...]) -> None:
        sz = (t.size + 7) & -8
        c.t = t
        c.class_ = 0
        c.ngp = 0
        c.nfp = 0
        c.align = 8

        if t.align > 4:
            err('alignments larger than 16 are not supported')

        c.size = sz
        hfa_base = [KX]
        c.ishfa = self._isfloatv(t, hfa_base)
        c.hfa_base = hfa_base[0]
        hfasz = t.size // (8 if kwide(c.hfa_base) else 4)  # kwide(Kx) == 1, as in C
        c.ishfa = c.ishfa and not t.isdark and 0 < hfasz <= 4
        c.hfa_size = hfasz

        if c.ishfa:
            for n in range(hfasz):
                c.reg[n] = fp[n]
                c.cls[n] = c.hfa_base
                c.nfp += 1

            c.nreg = hfasz

        elif t.isdark or sz > 16 or sz == 0:
            # large structs are replaced by a pointer to some caller-allocated memory
            c.class_ |= _CPTR
            c.size = 8
            c.ngp = 1
            c.reg[0] = gp[0]
            c.cls[0] = KL

        else:
            if t.align == 4:
                c.align = 16
            n = 0
            while n < sz // 8:
                c.reg[n] = gp[n]
                c.cls[n] = KL
                c.ngp += 1
                n += 1

            c.nreg = n

    def _sttmps(self, tmp: list[Ref], toff: int, cls: list[int], nreg: int, mem: Ref, fn: Fn) -> None:
        check(nreg <= 4)
        off = 0
        for n in range(nreg):
            tmp[toff + n] = new_tmp('abi', cls[n], fn)
            r = new_tmp('abi', KL, fn)
            emit(self._buf, _STORE[cls[n]], 0, R, tmp[toff + n], r)
            emit(self._buf, O.add, KL, r, mem, get_con(off, fn))
            off += 8 if kwide(cls[n]) else 4

    def _ldregs(self, c: _Class, mem: Ref, fn: Fn) -> None:
        off = 0
        for i in range(c.nreg):
            r = new_tmp('abi', KL, fn)
            load_aggregate(self._buf, c.cls[i], TMP(c.reg[i]), r, nn(c.t).size - off, fn)
            emit(self._buf, O.add, KL, r, mem, get_con(off, fn))
            off += 8 if kwide(c.cls[i]) else 4

    def _selret(self, b: Blk, fn: Fn) -> None:
        j = b.jmp.type

        if not is_ret(j) or j == J.ret0:
            return

        r = b.jmp.arg
        b.jmp.type = J.ret0

        if j == J.retc:
            cr = _Class()
            self._typclass(cr, self._types[fn.retty], _GPREG, _FPREG)
            if cr.class_ & _CPTR:
                check(rtype(fn.retr) == RTMP)
                emit(self._buf, O.blit1, 0, R, INT(nn(cr.t).size), R)
                emit(self._buf, O.blit0, 0, R, r, fn.retr)
                cty = 0
            else:
                self._ldregs(cr, r, fn)
                cty = (cr.nfp << 2) | cr.ngp
        else:
            k = j - J.retw
            if kbase(k) == 0:
                emit(self._buf, O.copy, k, TMP(R0), r, R)
                cty = 1
            else:
                emit(self._buf, O.copy, k, TMP(V0), r, R)
                cty = 1 << 2

        b.jmp.arg = CALL(cty)

    def _argsclass(self, ins: list[Ins], i0: int, i1: int, carg: list[_Class]) -> int:
        va = False
        envc = 0
        skipped = 0
        gpi = 0
        fpi = 0
        ngp = 8
        nfp = 8
        for idx in range(i0, i1):
            i = ins[idx]
            c = carg[idx - i0]
            if i.op in (
                    O.argsb,
                    O.argub,
                    O.parsb,
                    O.parub,
                    O.argsh,
                    O.arguh,
                    O.parsh,
                    O.paruh,
                    O.par,
                    O.arg,
            ):
                if i.op in (O.argsb, O.argub, O.parsb, O.parub):
                    c.size = 1

                elif i.op in (O.argsh, O.arguh, O.parsh, O.paruh):
                    c.size = 2

                else:
                    c.size = 8
                    if self._apple and not kwide(i.cls):
                        c.size = 4

                c.align = c.size
                c.cls[0] = i.cls
                if va:
                    c.class_ |= _CSTK
                    c.size = 8
                    c.align = 8

                elif kbase(i.cls) == 0 and ngp > 0:
                    ngp -= 1
                    c.reg[0] = _GPREG[gpi]
                    gpi += 1

                elif kbase(i.cls) == 1 and nfp > 0:
                    nfp -= 1
                    c.reg[0] = _FPREG[fpi]
                    fpi += 1

                else:
                    c.class_ |= _CSTK

            elif i.op in (O.parc, O.argc):
                t = self._types[ref_val(i.arg0)]
                self._typclass(c, t, _GPREG[gpi:], _FPREG[fpi:])
                if va:
                    # Apple ARM64 passes all variadic arguments (including composites and indirect pointers) on stack.
                    c.class_ |= _CSTK
                    continue
                # AAPCS64 C.8 (standard ELF, not Apple ABI): a 16-byte-aligned non-HFA composite <= 16B
                # aligns NGRN to the next even GPR (x0:x1, x2:x3, x4:x5, x6:x7) or goes wholly on the stack.
                pad_gp = (
                    1
                    if (
                        not self._apple
                        and not c.ishfa
                        and not (c.class_ & _CPTR)
                        and c.align == 16
                        and (gpi & 1)
                    )
                    else 0
                )
                if c.ngp + pad_gp <= ngp:
                    if c.nfp <= nfp:
                        if pad_gp:
                            skipped |= 1 << gpi
                            gpi += 1
                            ngp -= 1
                            self._typclass(c, t, _GPREG[gpi:], _FPREG[fpi:])
                        ngp -= c.ngp
                        nfp -= c.nfp
                        gpi += c.ngp
                        fpi += c.nfp
                        continue

                    nfp = 0
                else:
                    ngp = 0

                c.class_ |= _CSTK

            elif i.op in (O.pare, O.arge):
                c.reg[0] = R9
                c.cls[0] = KL
                envc = 1

            elif i.op == O.argv:
                va = self._apple

            else:
                die('unreachable')

        return skipped << 17 | envc << 14 | gpi << 5 | fpi << 9

    def _stkblob(self, r: Ref, c: _Class, fn: Fn, ilp: list[Ins]) -> None:
        al = nn(c.t).align - 2  # NAlign == 3
        if al < 0:
            al = 0
        sz = nn(c.t).size if c.class_ & _CPTR else c.size
        ilp.append(Ins(O.alloc4 + al, KL, r, get_con(sz, fn), R))

    def _align(self, x: int, al: int) -> int:
        return (x + al - 1) & -al

    def _selcall(self, fn: Fn, ins: list[Ins], i0: int, i1: int, ilp: list[Ins]) -> None:
        ic = ins[i1]
        ca = [_Class() for _ in range(i1 - i0)]
        cty = self._argsclass(ins, i0, i1, ca)

        stk = 0
        for idx in range(i0, i1):
            i = ins[idx]
            c = ca[idx - i0]
            if c.class_ & _CPTR:
                i.arg0 = new_tmp('abi', KL, fn)
                self._stkblob(i.arg0, c, fn, ilp)
                i.op = O.arg

            if c.class_ & _CSTK:
                stk = self._align(stk, c.align)
                stk += c.size

        stk = self._align(stk, 16)
        rstk = get_con(stk, fn)
        if stk:
            emit(self._buf, O.add, KL, TMP(SP), TMP(SP), rstk)

        cr = _Class()
        has_struct_ret = rtype(ic.arg1) == RTYPE
        cc = ref_val(ic.arg1) if rtype(ic.arg1) == RINT else CC_DEFAULT
        if has_struct_ret:
            self._typclass(cr, self._types[ref_val(ic.arg1)], _GPREG, _FPREG)
            self._stkblob(ic.to, cr, fn, ilp)
            cty |= (cr.nfp << 2) | cr.ngp
            if cr.class_ & _CPTR:
                # spill & rega expect calls to be followed by copies from regs, so we emit a dummy
                cty |= 1 << 13 | 1
                emit(self._buf, O.copy, KW, R, TMP(R0), R)
            else:
                tmp = [R] * 4
                self._sttmps(tmp, 0, cr.cls, cr.nreg, ic.to, fn)
                for n in range(cr.nreg):
                    r = TMP(cr.reg[n])
                    emit(self._buf, O.copy, cr.cls[n], tmp[n], r, R)
        else:
            check(req(ic.arg1, R) or rtype(ic.arg1) == RINT)
            if kbase(ic.cls) == 0:
                emit(self._buf, O.copy, ic.cls, ic.to, TMP(R0), R)
                cty |= 1
            else:
                emit(self._buf, O.copy, ic.cls, ic.to, TMP(V0), R)
                cty |= 1 << 2

        cty |= (cc & 3) << 15
        emit(self._buf, O.call, 0, R, ic.arg0, CALL(cty))

        if cty & (1 << 13):
            # struct return argument
            emit(self._buf, O.copy, KL, TMP(R8), ic.to, R)

        for idx in range(i0, i1):
            i = ins[idx]
            c = ca[idx - i0]
            if c.class_ & _CSTK:
                continue
            if i.op == O.arg or i.op == O.arge or is_argbh(i.op):
                emit(self._buf, O.copy, c.cls[0], TMP(c.reg[0]), i.arg0, R)
            if i.op == O.argc:
                self._ldregs(c, i.arg1, fn)

        # populate the stack
        off = 0
        for idx in range(i0, i1):
            i = ins[idx]
            c = ca[idx - i0]
            if not (c.class_ & _CSTK):
                continue
            off = self._align(off, c.align)
            r = new_tmp('abi', KL, fn)
            if i.op == O.arg or is_argbh(i.op):
                if c.size == 1:
                    op = O.storeb

                elif c.size == 2:
                    op = O.storeh

                elif c.size in (4, 8):
                    op = _STORE[c.cls[0]]

                else:
                    op = die('unreachable')

                emit(self._buf, op, 0, R, i.arg0, r)
            else:
                check(i.op == O.argc)
                emit(self._buf, O.blit1, 0, R, INT(nn(c.t).size), R)
                emit(self._buf, O.blit0, 0, R, i.arg1, r)

            emit(self._buf, O.add, KL, r, TMP(SP), get_con(off, fn))
            off += c.size

        if stk:
            emit(self._buf, O.sub, KL, TMP(SP), TMP(SP), rstk)

        for idx in range(i0, i1):
            i = ins[idx]
            c = ca[idx - i0]
            if c.class_ & _CPTR:
                emit(self._buf, O.blit1, 0, R, INT(nn(c.t).size), R)
                emit(self._buf, O.blit0, 0, R, i.arg1, i.arg0)

    def _selpar(self, fn: Fn, ins: list[Ins], i0: int, i1: int) -> _Params:
        ca = [_Class() for _ in range(i1 - i0)]
        self._buf.curi = 0

        cty = self._argsclass(ins, i0, i1, ca)
        fn.reg = arm64_argregs(CALL(cty), None)

        il: list[Ins] = []
        tmp = [R] * 16
        t = 0
        for idx in range(i0, i1):
            i = ins[idx]
            c = ca[idx - i0]
            if i.op != O.parc or (c.class_ & (_CPTR | _CSTK)):
                continue
            self._sttmps(tmp, t, c.cls, c.nreg, i.to, fn)
            self._stkblob(i.to, c, fn, il)
            t += c.nreg

        for ins_il in reversed(il):
            emiti(self._buf, ins_il)

        if fn.retty >= 0:
            cr = _Class()
            self._typclass(cr, self._types[fn.retty], _GPREG, _FPREG)
            if cr.class_ & _CPTR:
                fn.retr = new_tmp('abi', KL, fn)
                emit(self._buf, O.copy, KL, fn.retr, TMP(R8), R)
                fn.reg |= 1 << R8

        t = 0
        off = 0
        for idx in range(i0, i1):
            i = ins[idx]
            c = ca[idx - i0]
            if i.op == O.parc and not (c.class_ & _CPTR):
                if c.class_ & _CSTK:
                    off = self._align(off, c.align)
                    fn.tmp[ref_val(i.to)].slot = -(off + 2)
                    off += c.size
                else:
                    for n in range(c.nreg):
                        r = TMP(c.reg[n])
                        emit(self._buf, O.copy, c.cls[n], tmp[t], r, R)
                        t += 1

            elif c.class_ & _CSTK:
                off = self._align(off, c.align)
                if is_parbh(i.op):
                    op = O.loadsb + (i.op - O.parsb)
                else:
                    op = O.load

                emit(self._buf, op, c.cls[0], i.to, SLOT(-(off + 2)), R)
                off += c.size

            else:
                emit(self._buf, O.copy, c.cls[0], i.to, TMP(c.reg[0]), R)

        return _Params(
            stk=self._align(off, 8),
            ngp=(cty >> 5) & 15,
            nfp=(cty >> 9) & 15,
        )

    def _split(self, fn: Fn, b: Blk) -> Blk:
        fn.nblk += 1
        bn = new_blk(fn)
        idup(bn, self._buf.get_ins())
        self._buf.curi = 0
        b.visit += 1
        bn.visit = b.visit
        bn.name = f'{b.name}.{b.visit}'
        bn.loop = b.loop
        bn.link = b.link
        b.link = bn
        return bn

    def _chpred(self, b: Blk, bp: Blk, bp1: Blk) -> None:
        p = b.phi
        while p is not None:
            a = 0
            while p.blk[a] is not bp:
                a += 1
                check(a < p.narg)

            p.blk[a] = bp1
            p = p.link

    def _apple_selvaarg(self, fn: Fn, b: Blk, i: Ins) -> None:
        c8 = get_con(8, fn)
        ap = i.arg0
        stk8 = new_tmp('abi', KL, fn)
        stk = new_tmp('abi', KL, fn)

        emit(self._buf, O.storel, 0, R, stk8, ap)
        emit(self._buf, O.add, KL, stk8, stk, c8)
        emit(self._buf, O.load, i.cls, i.to, stk, R)
        emit(self._buf, O.load, KL, stk, ap, R)

    def _arm64_selvaarg(self, fn: Fn, b: Blk, i: Ins) -> None:
        c8 = get_con(8, fn)
        c16 = get_con(16, fn)
        c24 = get_con(24, fn)
        c28 = get_con(28, fn)
        ap = i.arg0
        isgp = kbase(i.cls) == 0

        # @b [...]
        #        r0 =l add ap, (24 or 28)
        #        nr =l loadsw r0
        #        r1 =w csltw nr, 0
        #        jnz r1, @breg, @bstk
        #    @breg
        #        r0 =l add ap, (8 or 16)
        #        r1 =l loadl r0
        #        lreg =l add r1, nr
        #        r0 =w add nr, (8 or 16)
        #        r1 =l add ap, (24 or 28)
        #        storew r0, r1
        #    @bstk
        #        lstk =l loadl ap
        #        r0 =l add lstk, 8
        #        storel r0, ap
        #    @b0
        #        %loc =l phi @breg %lreg, @bstk %lstk
        #        i->to =(i->cls) load %loc

        loc = new_tmp('abi', KL, fn)
        emit(self._buf, O.load, i.cls, i.to, loc, R)
        b0 = self._split(fn, b)
        b0.jmp.type = b.jmp.type
        b0.jmp.arg = b.jmp.arg
        b0.s1 = b.s1
        b0.s2 = b.s2
        b0.targets = b.targets
        b.targets = None
        if b0.s1 is not None:
            self._chpred(b0.s1, b, b0)
        if b0.s2 is not None and b0.s2 is not b0.s1:
            self._chpred(b0.s2, b, b0)
        if b0.targets is not None:
            for tb in uniq_blks(b0.targets):
                self._chpred(tb, b, b0)

        lreg = new_tmp('abi', KL, fn)
        nr = new_tmp('abi', KL, fn)
        r0 = new_tmp('abi', KW, fn)
        r1 = new_tmp('abi', KL, fn)
        emit(self._buf, O.storew, KW, R, r0, r1)
        emit(self._buf, O.add, KL, r1, ap, c24 if isgp else c28)
        emit(self._buf, O.add, KW, r0, nr, c8 if isgp else c16)
        r0 = new_tmp('abi', KL, fn)
        r1 = new_tmp('abi', KL, fn)
        emit(self._buf, O.add, KL, lreg, r1, nr)
        emit(self._buf, O.load, KL, r1, r0, R)
        emit(self._buf, O.add, KL, r0, ap, c8 if isgp else c16)
        breg = self._split(fn, b)
        breg.jmp.type = J.jmp
        breg.s1 = b0

        lstk = new_tmp('abi', KL, fn)
        r0 = new_tmp('abi', KL, fn)
        emit(self._buf, O.storel, KW, R, r0, ap)
        emit(self._buf, O.add, KL, r0, lstk, c8)
        emit(self._buf, O.load, KL, lstk, ap, R)
        bstk = self._split(fn, b)
        bstk.jmp.type = J.jmp
        bstk.s1 = b0

        b0.phi = new_phi(
            fn,
            cls=KL,
            to=loc,
            arg=[lstk, lreg],
            blk=[bstk, breg],
        )
        r0 = new_tmp('abi', KL, fn)
        r1 = new_tmp('abi', KW, fn)
        b.jmp.type = J.jnz
        b.jmp.arg = r1
        b.s1 = breg
        b.s2 = bstk
        emit(self._buf, O.csltw, KW, r1, nr, CON_Z)
        emit(self._buf, O.loadsw, KL, nr, r0, R)
        emit(self._buf, O.add, KL, r0, ap, c24 if isgp else c28)

    def _apple_selvastart(self, fn: Fn, p: _Params, ap: Ref) -> None:
        off = get_con(p.stk, fn)
        stk = new_tmp('abi', KL, fn)
        arg = new_tmp('abi', KL, fn)

        emit(self._buf, O.storel, 0, R, arg, ap)
        emit(self._buf, O.add, KL, arg, stk, off)
        emit(self._buf, O.addr, KL, stk, SLOT(-1), R)

    def _arm64_selvastart(self, fn: Fn, p: _Params, ap: Ref) -> None:
        rsave = new_tmp('abi', KL, fn)

        r0 = new_tmp('abi', KL, fn)
        emit(self._buf, O.storel, KW, R, r0, ap)
        emit(self._buf, O.add, KL, r0, rsave, get_con(p.stk + 192, fn))

        r0 = new_tmp('abi', KL, fn)
        r1 = new_tmp('abi', KL, fn)
        emit(self._buf, O.storel, KW, R, r1, r0)
        emit(self._buf, O.add, KL, r1, rsave, get_con(64, fn))
        emit(self._buf, O.add, KL, r0, ap, get_con(8, fn))

        r0 = new_tmp('abi', KL, fn)
        r1 = new_tmp('abi', KL, fn)
        emit(self._buf, O.storel, KW, R, r1, r0)
        emit(self._buf, O.add, KL, r1, rsave, get_con(192, fn))
        emit(self._buf, O.addr, KL, rsave, SLOT(-1), R)
        emit(self._buf, O.add, KL, r0, ap, get_con(16, fn))

        r0 = new_tmp('abi', KL, fn)
        emit(self._buf, O.storew, KW, R, get_con((p.ngp - 8) * 8, fn), r0)
        emit(self._buf, O.add, KL, r0, ap, get_con(24, fn))

        r0 = new_tmp('abi', KL, fn)
        emit(self._buf, O.storew, KW, R, get_con((p.nfp - 8) * 16, fn), r0)
        emit(self._buf, O.add, KL, r0, ap, get_con(28, fn))

    def arm64_abi(self, fn: Fn) -> bool:
        cfg_changed = False
        b_walk = fn.start
        while b_walk is not None:
            b_walk.visit = 0
            b_walk = b_walk.link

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
        buf = self._buf
        insb = buf.insb
        il: list[Ins] = []
        b = nn(fn.start)
        while True:
            b1 = b.link
            b = b1 if b1 is not None else nn(fn.start)  # do it last
            if b.visit:
                if b is fn.start:
                    break
                continue

            buf.curi = 0
            self._selret(b, fn)
            bins = b.ins
            idx = len(bins)
            while idx != 0:
                idx -= 1
                i = bins[idx]
                kind = ABI_KIND[i.op]
                if kind == AXXX:
                    # (emiti, of the instruction itself: its block is being made anew, of what is in the buffer)
                    curi = buf.curi - 1
                    if -curi > len(insb):
                        buf.grow(-curi)
                    buf.curi = curi
                    insb[curi] = i

                elif kind == ACALL:
                    i0 = idx
                    while i0 > 0 and is_arg(bins[i0 - 1].op):
                        i0 -= 1
                    self._selcall(fn, bins, i0, idx, il)
                    idx = i0

                elif kind == ACOLDMAP:
                    site = fn.cold_sites[rsval(i.arg0)]
                    if site.is_ret:
                        emit(buf, O.coldmap, KL, R, i.arg0, R)
                    else:
                        emit(buf, O.copy, KL, i.to, TMP(R0), R)
                        emit(buf, O.coldmap, KL, R, i.arg0, CALL(1))

                elif kind == AVASTART:
                    if self._apple:
                        self._apple_selvastart(fn, p, i.arg0)
                    else:
                        self._arm64_selvastart(fn, p, i.arg0)

                elif kind == AVAARG:
                    if self._apple:
                        self._apple_selvaarg(fn, b, i)
                    else:
                        self._arm64_selvaarg(fn, b, i)
                        cfg_changed = True

                else:
                    die('unreachable')

            if b is fn.start:
                for ri in reversed(il):
                    emiti(buf, ri)

            # (the instructions in the buffer become the block's own: nothing reads a slot before writing it)
            b.ins = buf.get_ins()
            if b is fn.start:
                break

        if self._dumper is not None and self._dumper.flags.abi:
            self._dumper.print_fn(fn, '\n> After ABI lowering:\n')
        return cfg_changed

    def apple_extsb(self, fn: Fn) -> None:
        """abi0 for apple target; introduces necessary sign extensions in calls and returns."""

        b = fn.start
        while b is not None:
            self._buf.curi = 0
            j = b.jmp.type
            if is_retbh(j):
                r = new_tmp('abi', KW, fn)
                op = O.extsb + (j - J.retsb)
                emit(self._buf, op, KW, r, b.jmp.arg, R)
                b.jmp.arg = r
                b.jmp.type = J.retw

            idx = b.nins
            while idx > 0:
                idx -= 1
                i = b.ins[idx]
                emiti(self._buf, i)
                if i.op != O.call:
                    continue
                i0 = idx
                i1 = idx
                while i0 > 0 and is_arg(b.ins[i0 - 1].op):
                    i0 -= 1
                idx2 = i1
                while idx2 > i0:
                    idx2 -= 1
                    i = b.ins[idx2]
                    emiti(self._buf, i)
                    if is_argbh(i.op):
                        i.to = new_tmp('abi', KL, fn)
                        self._buf.insb[self._buf.curi].arg0 = i.to

                idx2 = i1
                while idx2 > i0:
                    idx2 -= 1
                    i = b.ins[idx2]
                    if is_argbh(i.op):
                        op = O.extsb + (i.op - O.argsb)
                        emit(self._buf, op, KW, i.to, i.arg0, R)

                idx = i0

            idup(b, self._buf.get_ins())
            b = b.link

        if self._dumper is not None and self._dumper.flags.abi:
            self._dumper.print_fn(fn, '\n> After Apple pre-ABI:\n')


def arm64_abi(
        fn: Fn,
        buf: InsBuf,
        types: ta.Sequence[Typ],
        target: Target,
        dumper: IrDumper | None = None,
) -> bool:
    return _Arm64Abi(buf, types, apple=target.apple, dumper=dumper).arm64_abi(fn)


def apple_extsb(
        fn: Fn,
        buf: InsBuf,
        dumper: IrDumper | None = None,
) -> None:
    _Arm64Abi(buf, apple=True, dumper=dumper).apple_extsb(fn)
