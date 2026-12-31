"""
The System V AMD64 ABI lowering - the translation of qbe's ``amd64/sysv.c``.

Classifies arguments/returns into INTEGER/SSE eightbytes (or memory), lowers calls/params/returns into register copies,
loads/stores and stack blits, and expands vastart/vaarg against the register-save area.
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
from ...ir.ops import is_par
from ...ir.ops import is_ret
from ...ir.types import CALL
from ...ir.types import CC_DEFAULT
from ...ir.types import CC_PRESERVE_GPR
from ...ir.types import CON_Z
from ...ir.types import FD
from ...ir.types import FEND
from ...ir.types import FPAD
from ...ir.types import FS
from ...ir.types import FTYP
from ...ir.types import INT
from ...ir.types import KD
from ...ir.types import KL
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
from .types import NFPS
from .types import NGPS_SYSV
from .types import R8
from .types import R9
from .types import R10
from .types import R11
from .types import R12
from .types import R13
from .types import R14
from .types import R15
from .types import RAX
from .types import RBP
from .types import RBX
from .types import RCX
from .types import RDI
from .types import RDX
from .types import RSI
from .types import XMM0
from .types import XMM1
from .types import XMM2
from .types import XMM3
from .types import XMM4
from .types import XMM5
from .types import XMM6
from .types import XMM7
from .types import XMM8
from .types import XMM9
from .types import XMM10
from .types import XMM11
from .types import XMM12
from .types import XMM13
from .types import XMM14


##


class _AClass:
    __slots__ = (
        'type',
        'inmem',
        'align',
        'size',
        'nreg',
        'cls',
        'ref',
    )

    def __init__(self) -> None:
        super().__init__()

        self.type: Typ | None = None
        self.inmem = 0
        self.align = 0
        self.size = 0
        self.nreg = 0
        self.cls = [0, 0]
        self.ref = [R, R]


##


AMD64_SYSV_RSAVE = (
    RDI,
    RSI,
    RDX,
    RCX,
    R8,
    R9,
    R10,
    R11,
    RAX,
    XMM0,
    XMM1,
    XMM2,
    XMM3,
    XMM4,
    XMM5,
    XMM6,
    XMM7,
    XMM8,
    XMM9,
    XMM10,
    XMM11,
    XMM12,
    XMM13,
    XMM14,
)
AMD64_SYSV_RCLOB = (
    RBX,
    R12,
    R13,
    R14,
    R15,
)

# layout of call's second argument (RCall)
#
#  29  15 13 12    8    4  3  0
#  |0..0|cc|x|xxxx|xxxx|xx|xx|                  range
#        |  |    |    |  |  ` gp regs returned (0..2)
#        |  |    |    |  ` sse regs returned   (0..2)
#        |  |    |    ` gp regs passed         (0..6)
#        |  |    ` sse regs passed             (0..8)
#        |  ` 1 if rax is used to pass data    (0..1)
#        ` calling convention (0=default, 1=preserve_gpr, 2=preserve_all)


_AMD64_SYSV_GPR_RSAVE_MASK = 0
for _r in AMD64_SYSV_RSAVE[:NGPS_SYSV]:
    _AMD64_SYSV_GPR_RSAVE_MASK |= 1 << _r
_AMD64_SYSV_FPR_RSAVE_MASK = 0
for _r in AMD64_SYSV_RSAVE[NGPS_SYSV:]:
    _AMD64_SYSV_FPR_RSAVE_MASK |= 1 << _r
_AMD64_SYSV_RSAVE_MASK = _AMD64_SYSV_GPR_RSAVE_MASK | _AMD64_SYSV_FPR_RSAVE_MASK


def amd64_sysv_retregs(r: Ref, p: list[int] | None) -> int:
    check(rtype(r) == RCALL)
    b = 0
    ni = ref_val(r) & 3
    nf = (ref_val(r) >> 2) & 3
    if ni >= 1:
        b |= 1 << RAX
    if ni >= 2:
        b |= 1 << RDX
    if nf >= 1:
        b |= 1 << XMM0
    if nf >= 2:
        b |= 1 << XMM1

    if p is not None:
        p[0] = ni
        p[1] = nf

    return b


def amd64_sysv_argregs(r: Ref, p: list[int] | None) -> int:
    check(rtype(r) == RCALL)
    b = 0
    ni = (ref_val(r) >> 4) & 15
    nf = (ref_val(r) >> 8) & 15
    ra = (ref_val(r) >> 12) & 1
    for j in range(ni):
        b |= 1 << AMD64_SYSV_RSAVE[j]
    for j in range(nf):
        b |= 1 << (XMM0 + j)

    if p is not None:
        p[0] = ni + ra
        p[1] = nf

    return b | ((1 << RAX) if ra else 0)


def amd64_sysv_callclobber(r: Ref, p: list[int] | None) -> int:
    check(rtype(r) == RCALL)
    cc = (ref_val(r) >> 13) & 3
    if cc == CC_DEFAULT:
        if p is not None:
            p[0] = NGPS_SYSV
            p[1] = NFPS
        return _AMD64_SYSV_RSAVE_MASK

    ret_m = amd64_sysv_retregs(r, None)
    arg_m = amd64_sysv_argregs(r, None)
    ret_g = ret_m & _AMD64_SYSV_GPR_RSAVE_MASK
    arg_g = arg_m & _AMD64_SYSV_GPR_RSAVE_MASK
    gmask = ret_g | arg_g
    # Keep at least one non-arg GPR clobbered (thus free at `O.call`) for indirect `call *%reg`.
    if not (gmask & ~arg_g):
        gmask |= (1 << RAX) if not (arg_g & (1 << RAX)) else (1 << R11)

    if cc == CC_PRESERVE_GPR:
        fmask = _AMD64_SYSV_FPR_RSAVE_MASK
        nf = NFPS
    else:
        fmask = (ret_m | arg_m) & _AMD64_SYSV_FPR_RSAVE_MASK
        nf = fmask.bit_count()

    if p is not None:
        p[0] = gmask.bit_count()
        p[1] = nf
    return gmask | fmask


##


_RETREG = (
    (RAX, RDX),
    (XMM0, XMM0 + 1),
)


class _Amd64SysvAbi:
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

    def _classify(self, a: _AClass, t: Typ, s: int) -> None:
        if t.isdark:
            a.inmem = 1
            return

        for n in range(t.nunion):
            s1 = s
            for f in t.fields[n]:
                if f.type == FEND:
                    break
                check(s1 <= 16)
                ci = s1 // 8
                if f.type == FPAD:
                    # don't change anything
                    s1 += f.len

                elif f.type in (FS, FD):
                    if a.cls[ci] == KX:
                        a.cls[ci] = KD
                    s1 += f.len

                elif f.type == FTYP:
                    self._classify(a, self._types[f.len], s1)
                    if a.inmem:
                        return
                    s1 += self._types[f.len].size

                else:  # Fb, Fh, Fw, Fl
                    a.cls[ci] = KL
                    s1 += f.len

    def _typclass(self, a: _AClass, t: Typ) -> None:
        sz = t.size
        al = 1 << t.align

        # the ABI requires sizes to be rounded up to the nearest multiple of 8, moreover it makes it easy load and
        # store structures in registers
        if al < 8:
            al = 8
        sz = (sz + al - 1) & -al

        a.type = t
        a.size = sz
        a.align = t.align

        if t.isdark or sz > 16 or sz == 0:
            # large or unaligned structures are required to be passed in memory
            a.inmem = 1
            return

        a.cls[0] = KX
        a.cls[1] = KX
        a.inmem = 0
        self._classify(a, t, 0)
        if a.inmem:
            return
        # Tail padding belongs to the object on the stack. An eightbyte with
        # no fields has NO_CLASS and consumes no argument or return register.
        a.nreg = 2 if a.cls[1] != KX else 1

    def _retr(self, reg: list[Ref], aret: _AClass) -> int:
        nr = [0, 0]
        ca = 0
        for n in range(aret.nreg):
            k = kbase(aret.cls[n])
            reg[n] = TMP(_RETREG[k][nr[k]])
            nr[k] += 1
            ca += 1 << (2 * k)

        return ca

    def _selret(self, b: Blk, fn: Fn) -> None:
        j = b.jmp.type

        if not is_ret(j) or j == J.ret0:
            return

        r0 = b.jmp.arg
        b.jmp.type = J.ret0

        if j == J.retc:
            aret = _AClass()
            self._typclass(aret, self._types[fn.retty])
            if aret.inmem:
                check(rtype(fn.retr) == RTMP)
                emit(self._buf, O.copy, KL, TMP(RAX), fn.retr, R)
                emit(self._buf, O.blit1, 0, R, INT(nn(aret.type).size), R)
                emit(self._buf, O.blit0, 0, R, r0, fn.retr)
                ca = 1
            else:
                reg = [R, R]
                ca = self._retr(reg, aret)
                if aret.nreg == 2:
                    r = new_tmp('abi', KL, fn)
                    load_aggregate(self._buf, aret.cls[1], reg[1], r, nn(aret.type).size - 8, fn)
                    emit(self._buf, O.add, KL, r, r0, get_con(8, fn))

                load_aggregate(self._buf, aret.cls[0], reg[0], r0, nn(aret.type).size, fn)
        else:
            k = j - J.retw
            if kbase(k) == 0:
                emit(self._buf, O.copy, k, TMP(RAX), r0, R)
                ca = 1
            else:
                emit(self._buf, O.copy, k, TMP(XMM0), r0, R)
                ca = 1 << 2

        b.jmp.arg = CALL(ca)

    def _argsclass(
            self,
            ins: list[Ins],
            i0: int,
            i1: int,
            ac: list[_AClass],
            op: int,
            aret: _AClass | None,
    ) -> tuple[int, Ref]:
        if aret is not None and aret.inmem:
            nint = 5  # hidden argument
        else:
            nint = 6

        nsse = 8
        varc = 0
        envc = 0
        env = R
        for idx in range(i0, i1):
            i = ins[idx]
            a = ac[idx - i0]
            o = i.op - op + O.arg
            if o == O.arg:
                if kbase(i.cls) == 0:
                    if nint > 0:
                        nint -= 1
                        a.inmem = 0
                    else:
                        a.inmem = 2
                else:
                    if nsse > 0:
                        nsse -= 1
                        a.inmem = 0
                    else:
                        a.inmem = 2

                a.align = 3
                a.size = 8
                a.cls[0] = i.cls

            elif o == O.argc:
                n = ref_val(i.arg0)
                self._typclass(a, self._types[n])
                if a.inmem:
                    continue
                ni = (a.cls[0] == KL) + (a.cls[1] == KL)
                ns = a.nreg - ni
                if nint >= ni and nsse >= ns:
                    nint -= ni
                    nsse -= ns
                else:
                    a.inmem = 1

            elif o == O.arge:
                envc = 1
                if op == O.par:
                    env = i.to
                else:
                    env = i.arg0

            elif o == O.argv:
                varc = 1

            else:
                die('unreachable')

        if varc and envc:
            err('sysv abi does not support variadic env calls')

        return ((varc | envc) << 12) | ((6 - nint) << 4) | ((8 - nsse) << 8), env

    def _rarg(self, ty: int, cnt: list[int]) -> Ref:
        if kbase(ty) == 0:
            r = TMP(AMD64_SYSV_RSAVE[cnt[0]])
            cnt[0] += 1
            return r

        r = TMP(XMM0 + cnt[1])
        cnt[1] += 1
        return r

    def _selcall(
            self,
            fn: Fn,
            ins: list[Ins],
            i0: int,
            i1: int,
            rap: list[Ins],
    ) -> None:
        """Lower the call at ins[i1] with arg instructions ins[i0:i1]; allocas are appended to rap."""

        ic = ins[i1]
        ac = [_AClass() for _ in range(i1 - i0)]
        aret = _AClass()

        has_struct_ret = rtype(ic.arg1) == RTYPE
        cc = ref_val(ic.arg1) if rtype(ic.arg1) == RINT else CC_DEFAULT
        if has_struct_ret:
            self._typclass(aret, self._types[ref_val(ic.arg1)])
            ca, env = self._argsclass(ins, i0, i1, ac, O.arg, aret)
        else:
            check(req(ic.arg1, R) or rtype(ic.arg1) == RINT)
            ca, env = self._argsclass(ins, i0, i1, ac, O.arg, None)

        stk = 0
        for a in reversed(ac):
            if a.inmem:
                if a.align > 4:
                    err('sysv abi requires alignments of 16 or less')
                stk += a.size
                if a.align == 4:
                    stk += stk & 15

        stk += stk & 15
        if stk:
            r = get_con(-stk, fn)
            emit(self._buf, O.salloc, KL, R, r, R)

        ra: Ins | None = None
        if has_struct_ret:
            if aret.inmem:
                # get the return location from eax it saves one callee-save reg
                r1 = new_tmp('abi', KL, fn)
                emit(self._buf, O.copy, KL, ic.to, TMP(RAX), R)
                ca += 1
            else:
                if aret.nreg == 2:
                    r = new_tmp('abi', KL, fn)
                    aret.ref[1] = new_tmp('abi', aret.cls[1], fn)
                    emit(self._buf, O.storel, 0, R, aret.ref[1], r)
                    emit(self._buf, O.add, KL, r, ic.to, get_con(8, fn))

                aret.ref[0] = new_tmp('abi', aret.cls[0], fn)
                emit(self._buf, O.storel, 0, R, aret.ref[0], ic.to)
                reg = [R, R]
                ca += self._retr(reg, aret)
                if aret.nreg == 2:
                    emit(self._buf, O.copy, aret.cls[1], aret.ref[1], reg[1], R)
                emit(self._buf, O.copy, aret.cls[0], aret.ref[0], reg[0], R)
                r1 = ic.to

            # allocate return pad
            # specific to NAlign == 3
            al = aret.align - 2 if aret.align >= 2 else 0
            ra = Ins(O.alloc4 + al, KL, r1, get_con(aret.size, fn), R)
            rap.append(ra)
        else:
            if kbase(ic.cls) == 0:
                emit(self._buf, O.copy, ic.cls, ic.to, TMP(RAX), R)
                ca += 1
            else:
                emit(self._buf, O.copy, ic.cls, ic.to, TMP(XMM0), R)
                ca += 1 << 2

        ca |= (cc & 3) << 13
        emit(self._buf, O.call, ic.cls, R, ic.arg0, CALL(ca))

        if not req(R, env):
            emit(self._buf, O.copy, KL, TMP(RAX), env, R)

        elif (ca >> 12) & 1:  # vararg call
            emit(self._buf, O.copy, KW, TMP(RAX), get_con((ca >> 8) & 15, fn), R)

        cnt = [0, 0]
        if ra is not None and aret.inmem:
            emit(self._buf, O.copy, KL, self._rarg(KL, cnt), ra.to, R)  # pass hidden argument

        for idx in range(i0, i1):
            i = ins[idx]
            a = ac[idx - i0]
            if i.op >= O.arge or a.inmem:
                continue
            r1 = self._rarg(a.cls[0], cnt)
            if i.op == O.argc:
                if a.nreg == 2:
                    r2 = self._rarg(a.cls[1], cnt)
                    r = new_tmp('abi', KL, fn)
                    load_aggregate(self._buf, a.cls[1], r2, r, nn(a.type).size - 8, fn)
                    emit(self._buf, O.add, KL, r, i.arg1, get_con(8, fn))

                load_aggregate(self._buf, a.cls[0], r1, i.arg1, nn(a.type).size, fn)
            else:
                emit(self._buf, O.copy, i.cls, r1, i.arg0, R)

        if not stk:
            return

        r = new_tmp('abi', KL, fn)
        off = 0
        for idx in range(i0, i1):
            i = ins[idx]
            a = ac[idx - i0]
            if i.op >= O.arge or not a.inmem:
                continue
            r1 = new_tmp('abi', KL, fn)
            if i.op == O.argc:
                if a.align == 4:
                    off += off & 15
                emit(self._buf, O.blit1, 0, R, INT(nn(a.type).size), R)
                emit(self._buf, O.blit0, 0, R, i.arg1, r1)
            else:
                emit(self._buf, O.storel, 0, R, i.arg0, r1)

            emit(self._buf, O.add, KL, r1, r, get_con(off, fn))
            off += a.size

        emit(self._buf, O.salloc, KL, r, get_con(stk, fn), R)

    def _selpar(
            self,
            fn: Fn,
            ins: list[Ins],
            i0: int,
            i1: int,
    ) -> int:
        ac = [_AClass() for _ in range(i1 - i0)]
        self._buf.curi = 0
        cnt = [0, 0]
        aret = _AClass()

        if fn.retty >= 0:
            self._typclass(aret, self._types[fn.retty])
            fa, env = self._argsclass(ins, i0, i1, ac, O.par, aret)
        else:
            fa, env = self._argsclass(ins, i0, i1, ac, O.par, None)

        fn.reg = amd64_sysv_argregs(CALL(fa), None)

        for idx in range(i0, i1):
            i = ins[idx]
            a = ac[idx - i0]
            if i.op != O.parc or a.inmem:
                continue

            if a.nreg == 2:
                r = new_tmp('abi', KL, fn)
                a.ref[1] = new_tmp('abi', KL, fn)
                emit(self._buf, O.storel, 0, R, a.ref[1], r)
                emit(self._buf, O.add, KL, r, i.to, get_con(8, fn))

            a.ref[0] = new_tmp('abi', KL, fn)
            emit(self._buf, O.storel, 0, R, a.ref[0], i.to)
            # specific to NAlign == 3
            al = a.align - 2 if a.align >= 2 else 0
            emit(self._buf, O.alloc4 + al, KL, i.to, get_con(a.size, fn), R)

        if fn.retty >= 0 and aret.inmem:
            r = new_tmp('abi', KL, fn)
            emit(self._buf, O.copy, KL, r, self._rarg(KL, cnt), R)
            fn.retr = r

        s = 4
        for idx in range(i0, i1):
            i = ins[idx]
            a = ac[idx - i0]
            if a.inmem == 1:
                if a.align > 4:
                    err('sysv abi requires alignments of 16 or less')
                if a.align == 4:
                    s = (s + 3) & -4
                fn.tmp[ref_val(i.to)].slot = -s
                s += a.size // 4
                continue

            if a.inmem == 2:
                emit(self._buf, O.load, i.cls, i.to, SLOT(-s), R)
                s += 2
                continue

            if i.op == O.pare:
                continue
            r = self._rarg(a.cls[0], cnt)
            if i.op == O.parc:
                emit(self._buf, O.copy, a.cls[0], a.ref[0], r, R)
                if a.nreg == 2:
                    r = self._rarg(a.cls[1], cnt)
                    emit(self._buf, O.copy, a.cls[1], a.ref[1], r, R)
            else:
                emit(self._buf, O.copy, i.cls, i.to, r, R)

        if not req(R, env):
            emit(self._buf, O.copy, KL, env, TMP(RAX), R)

        return fa | (s * 4) << 12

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

    def _selvaarg(self, fn: Fn, b: Blk, i: Ins) -> None:
        c4 = get_con(4, fn)
        c8 = get_con(8, fn)
        c16 = get_con(16, fn)
        ap = i.arg0
        isint = kbase(i.cls) == 0

        # @b [...]
        #        r0 =l add ap, (0 or 4)
        #        nr =l loadsw r0
        #        r1 =w cultw nr, (48 or 176)
        #        jnz r1, @breg, @bstk
        #    @breg
        #        r0 =l add ap, 16
        #        r1 =l loadl r0
        #        lreg =l add r1, nr
        #        r0 =w add nr, (8 or 16)
        #        r1 =l add ap, (0 or 4)
        #        storew r0, r1
        #    @bstk
        #        r0 =l add ap, 8
        #        lstk =l loadl r0
        #        r1 =l add lstk, 8
        #        storel r1, r0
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
        emit(self._buf, O.add, KL, r1, ap, CON_Z if isint else c4)
        emit(self._buf, O.add, KW, r0, nr, c8 if isint else c16)
        r0 = new_tmp('abi', KL, fn)
        r1 = new_tmp('abi', KL, fn)
        emit(self._buf, O.add, KL, lreg, r1, nr)
        emit(self._buf, O.load, KL, r1, r0, R)
        emit(self._buf, O.add, KL, r0, ap, c16)
        breg = self._split(fn, b)
        breg.jmp.type = J.jmp
        breg.s1 = b0

        lstk = new_tmp('abi', KL, fn)
        r0 = new_tmp('abi', KL, fn)
        r1 = new_tmp('abi', KL, fn)
        emit(self._buf, O.storel, KW, R, r1, r0)
        emit(self._buf, O.add, KL, r1, lstk, c8)
        emit(self._buf, O.load, KL, lstk, r0, R)
        emit(self._buf, O.add, KL, r0, ap, c8)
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
        c = get_con(48 if isint else 176, fn)
        emit(self._buf, O.cultw, KW, r1, nr, c)
        emit(self._buf, O.loadsw, KL, nr, r0, R)
        emit(self._buf, O.add, KL, r0, ap, CON_Z if isint else c4)

    def _selvastart(self, fn: Fn, fa: int, ap: Ref) -> None:
        gp = ((fa >> 4) & 15) * 8
        fp = 48 + ((fa >> 8) & 15) * 16
        sp = fa >> 12
        r0 = new_tmp('abi', KL, fn)
        r1 = new_tmp('abi', KL, fn)
        emit(self._buf, O.storel, KW, R, r1, r0)
        emit(self._buf, O.add, KL, r1, TMP(RBP), get_con(-176, fn))
        emit(self._buf, O.add, KL, r0, ap, get_con(16, fn))
        r0 = new_tmp('abi', KL, fn)
        r1 = new_tmp('abi', KL, fn)
        emit(self._buf, O.storel, KW, R, r1, r0)
        emit(self._buf, O.add, KL, r1, TMP(RBP), get_con(sp, fn))
        emit(self._buf, O.add, KL, r0, ap, get_con(8, fn))
        r0 = new_tmp('abi', KL, fn)
        emit(self._buf, O.storew, KW, R, get_con(fp, fn), r0)
        emit(self._buf, O.add, KL, r0, ap, get_con(4, fn))
        emit(self._buf, O.storew, KW, R, get_con(gp, fn), ap)

    def amd64_sysv_abi(self, fn: Fn) -> bool:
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

        fa = self._selpar(fn, b.ins, 0, npar)
        b.ins = [x.copy() for x in self._buf.get_ins()] + b.ins[npar:]

        # lower calls, returns, and vararg instructions
        buf = self._buf
        insb = buf.insb
        ral: list[Ins] = []
        b = nn(fn.start)
        while True:
            b1 = b.link
            if b1 is None:
                b = nn(fn.start)  # do it last
            else:
                b = b1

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
                    self._selcall(fn, bins, i0, idx, ral)
                    idx = i0

                elif kind == ACOLDMAP:
                    site = fn.cold_sites[rsval(i.arg0)]
                    if site.is_ret:
                        emit(buf, O.coldmap, KL, R, i.arg0, R)
                    else:
                        emit(buf, O.copy, KL, i.to, TMP(RAX), R)
                        emit(buf, O.coldmap, KL, R, i.arg0, CALL(1))

                elif kind == AVASTART:
                    self._selvastart(fn, fa, i.arg0)

                elif kind == AVAARG:
                    self._selvaarg(fn, b, i)
                    cfg_changed = True

                else:
                    check(False, 'unreachable')

            if b is fn.start:
                for ri in reversed(ral):
                    emiti(buf, ri)

            # (the instructions in the buffer become the block's own: nothing reads a slot before writing it)
            b.ins = buf.get_ins()
            if b is fn.start:
                break

        if self._dumper is not None and self._dumper.flags.abi:
            self._dumper.print_fn(fn, '\n> After ABI lowering:\n')
        return cfg_changed


def amd64_sysv_abi(
        fn: Fn,
        buf: InsBuf,
        types: ta.Sequence[Typ],
        target: Target,
        dumper: IrDumper | None = None,
) -> bool:
    del target
    return _Amd64SysvAbi(buf, types, dumper=dumper).amd64_sysv_abi(fn)
