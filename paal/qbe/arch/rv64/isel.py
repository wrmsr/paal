"""
rv64 instruction selection - the translation of qbe's ``rv64/isel.c``.

Fixes immediates (12-bit signed range per the rv64 op table) and slots, sign-extends l temps used as w, and lowers
comparisons onto slt/sltu/seqz/snez/xor combinations and the float compare primitives.
"""
import typing as ta

from ...analysis.cfg import iter_blks
from ...emit.text import stashbits
from ...ir.bits import fits_symbol_offset
from ...ir.check import check
from ...ir.check import die
from ...ir.check import err
from ...ir.check import nn
from ...ir.dump import IrDumper
from ...ir.emitstate import EmitState
from ...ir.insbuf import InsBuf
from ...ir.insbuf import emit
from ...ir.insbuf import emiti
from ...ir.ops import OALLOC
from ...ir.ops import OALLOC1
from ...ir.ops import J
from ...ir.ops import O
from ...ir.ops import is_load
from ...ir.ops import is_store
from ...ir.options import DEFAULT_OPTIONS
from ...ir.options import CompileOptions
from ...ir.strings import StringTable
from ...ir.types import CADDR
from ...ir.types import CBITS
from ...ir.types import CFEQ
from ...ir.types import CFGE
from ...ir.types import CFGT
from ...ir.types import CFLE
from ...ir.types import CFLT
from ...ir.types import CFNE
from ...ir.types import CFO
from ...ir.types import CFUO
from ...ir.types import CIEQ
from ...ir.types import CINE
from ...ir.types import CISGE
from ...ir.types import CISGT
from ...ir.types import CISLE
from ...ir.types import CISLT
from ...ir.types import CIUGE
from ...ir.types import CIUGT
from ...ir.types import CIULE
from ...ir.types import CIULT
from ...ir.types import CON
from ...ir.types import KL
from ...ir.types import KW
from ...ir.types import NCMPI
from ...ir.types import RCON
from ...ir.types import RTMP
from ...ir.types import SEXT
from ...ir.types import SLOT
from ...ir.types import Blk
from ...ir.types import Con
from ...ir.types import Fn
from ...ir.types import Ins
from ...ir.types import R
from ...ir.types import Ref
from ...ir.types import Sym
from ...ir.types import Target
from ...ir.types import is_reg
from ...ir.types import kbase
from ...ir.types import kwide
from ...ir.types import ref_val
from ...ir.types import rtype
from ...ir.util import argcls
from ...ir.util import get_con
from ...ir.util import idup
from ...ir.util import is_cmp
from ...ir.util import new_con
from ...ir.util import new_tmp
from ...ir.util import nopify
from ...ir.util import salloc


##


def _memarg(n: int, op: int) -> bool:
    if is_load(op) or op == O.call:
        return n == 0
    if is_store(op):
        return n == 1
    return False


def _immarg(n: int, op: int) -> bool:
    from .targ import rv64_op

    return bool(rv64_op()[op].imm) and n == 1


# When a long supplies a word, these instructions consume just the low bits.
# Keep the sign extension for 64-bit bitwise operations, copies and comparisons.
_LOW_WORD_OPS = frozenset((
    O.add, O.sub, O.mul, O.neg, O.div, O.udiv, O.rem, O.urem,
    O.shl, O.sar, O.shr, O.storeb, O.storeh, O.storew,
    O.extsb, O.extub, O.extsh, O.extuh, O.extsw, O.extuw, O.swtof, O.uwtof, O.cast,
))


class _Rv64Isel:
    def __init__(
            self,
            buf: InsBuf,
            target: Target,
            strings: StringTable,
            emit_state: EmitState,
            *,
            dumper: IrDumper | None = None,
    ) -> None:
        super().__init__()

        self._buf = buf
        self._target = target
        self._strings = strings
        self._emit_state = emit_state
        self._dumper = dumper

    def _fixarg(self, r: Ref, k: int, i: Ins | None, n: int, fn: Fn) -> Ref:
        r0 = r
        op = i.op if i is not None else O.copy
        if rtype(r0) == RCON:
            c = fn.con[ref_val(r0)]
            if c.type == CADDR and c.bits and ((c.sym.type & SEXT) or not fits_symbol_offset(c.bits)):
                # The GOT entry is for the symbol alone. Add the displacement to its value.
                base = new_tmp('isel', KL, fn)
                dst = new_tmp('isel', KL, fn)
                add = Ins(O.add, KL, dst, base, get_con(c.bits, fn))
                emiti(self._buf, add, copy=False)
                add.arg1 = self._fixarg(add.arg1, KL, add, 1, fn)
                sym = c.copy()
                sym.bits = 0
                emit(self._buf, O.copy, KL, base, new_con(sym, fn), R)
                return dst
            if c.type == CADDR and _memarg(n, op):
                return r0
            if n == 1 and op in (O.shl, O.shr, O.sar) and c.type == CBITS:
                # Match the register form's low five or six bits. The count operand is always
                # a word, so the instruction's result class determines the shift width.
                return get_con(c.bits & (63 if nn(i).cls == KL else 31), fn)
            if kbase(k) == 0 and c.type == CBITS and _immarg(n, op) and -2048 <= c.bits < 2048:
                return r0
            r1 = new_tmp('isel', k, fn)
            if kbase(k) == 1:
                # load floating points from memory slots, they can't be used as immediates
                check(c.type == CBITS)
                nb = stashbits(self._emit_state, c.bits, 8 if kwide(k) else 4)
                cc = Con(type=CADDR)
                buf = f'"{self._target.asloc}fp{nb}"'
                cc.sym = Sym(cc.sym.type, self._strings.intern(buf))
                fn.con.append(cc)
                emit(self._buf, O.load, k, r1, CON(fn.ncon - 1), R)
                return r1

            emit(self._buf, O.copy, k, r1, r0, R)
            return r1

        if rtype(r0) == RTMP:
            if is_reg(r0):
                return r0
            s = fn.tmp[ref_val(r0)].slot
            if s != -1:
                # aggregate passed by value on stack, or fast local address, replace with slot if we can
                if _memarg(n, op):
                    return SLOT(s)
                r1 = new_tmp('isel', k, fn)
                emit(self._buf, O.addr, k, r1, SLOT(s), R)
                return r1

            if k == KW and fn.tmp[ref_val(r0)].cls == KL:
                if op in _LOW_WORD_OPS:
                    return r0
                r1 = new_tmp('isel', k, fn)
                emit(self._buf, O.extsw, KL, r1, r0, R)
                return r1

            check(k == fn.tmp[ref_val(r0)].cls)
            return r0

        return r0

    def _negate(self, pr: Ref, fn: Fn) -> Ref:
        r = new_tmp('isel', KW, fn)
        emit(self._buf, O.xor, KW, pr, r, get_con(1, fn))
        return r

    def _selcmp(self, i: Ins, k: int, op: int, fn: Fn) -> None:
        if op in (CIEQ, CINE):
            r = new_tmp('isel', k, fn)
            emit(self._buf, O.reqz if op == CIEQ else O.rnez, i.cls, i.to, r, R)
            emit(self._buf, O.xor, k, r, i.arg0, i.arg1)
            icmp = self._buf.insb[self._buf.curi]
            icmp.arg0 = self._fixarg(icmp.arg0, k, icmp, 0, fn)
            icmp.arg1 = self._fixarg(icmp.arg1, k, icmp, 1, fn)
            return

        if op == CISGE:
            sign, swap, neg = True, False, True

        elif op == CISGT:
            sign, swap, neg = True, True, False

        elif op == CISLE:
            sign, swap, neg = True, True, True

        elif op == CISLT:
            sign, swap, neg = True, False, False

        elif op == CIUGE:
            sign, swap, neg = False, False, True

        elif op == CIUGT:
            sign, swap, neg = False, True, False

        elif op == CIULE:
            sign, swap, neg = False, True, True

        elif op == CIULT:
            sign, swap, neg = False, False, False

        elif op in (NCMPI + CFEQ, NCMPI + CFGE, NCMPI + CFGT, NCMPI + CFLE, NCMPI + CFLT):
            sign, swap, neg = False, False, False

        elif op in (NCMPI + CFUO, NCMPI + CFO):
            if op == NCMPI + CFUO:
                i.to = self._negate(i.to, fn)
            r0 = new_tmp('isel', i.cls, fn)
            r1 = new_tmp('isel', i.cls, fn)
            emit(self._buf, O.and_, i.cls, i.to, r0, r1)
            op2 = O.ceqd if kwide(k) else O.ceqs
            emit(self._buf, op2, i.cls, r0, i.arg0, i.arg0)
            icmp = self._buf.insb[self._buf.curi]
            icmp.arg0 = self._fixarg(icmp.arg0, k, icmp, 0, fn)
            icmp.arg1 = self._fixarg(icmp.arg1, k, icmp, 1, fn)
            emit(self._buf, op2, i.cls, r1, i.arg1, i.arg1)
            icmp = self._buf.insb[self._buf.curi]
            icmp.arg0 = self._fixarg(icmp.arg0, k, icmp, 0, fn)
            icmp.arg1 = self._fixarg(icmp.arg1, k, icmp, 1, fn)
            return

        elif op == NCMPI + CFNE:
            sign, swap, neg = False, False, True
            i.op = O.ceqd if kwide(k) else O.ceqs

        else:
            die('unknown comparison')

        if op < NCMPI:
            i.op = O.csltl if sign else O.cultl
        if swap:
            i.arg0, i.arg1 = i.arg1, i.arg0
        if neg:
            i.to = self._negate(i.to, fn)
        emiti(self._buf, i)
        icmp = self._buf.insb[self._buf.curi]
        icmp.arg0 = self._fixarg(icmp.arg0, k, icmp, 0, fn)
        icmp.arg1 = self._fixarg(icmp.arg1, k, icmp, 1, fn)

    def _sel(self, i: Ins, fn: Fn) -> None:
        if OALLOC <= i.op <= OALLOC1:
            i0pos = self._buf.curi - 1
            salloc(self._buf, i.to, i.arg0, fn)
            i0 = self._buf.insb[i0pos]
            i0.arg0 = self._fixarg(i0.arg0, KL, i0, 0, fn)
            return

        ok, ck, cc = is_cmp(i.op)
        if ok:
            self._selcmp(i, ck, cc, fn)
            return

        if i.op != O.nop:
            emiti(self._buf, i)
            i0 = self._buf.insb[self._buf.curi]  # _fixarg() can change curi
            i0.arg0 = self._fixarg(i0.arg0, argcls(i, 0), i0, 0, fn)
            i0.arg1 = self._fixarg(i0.arg1, argcls(i, 1), i0, 1, fn)

    def _seljmp(self, b: Blk, fn: Fn) -> None:
        # TODO: replace cmp+jnz with beq/bne/blt[u]/bge[u]
        if b.jmp.type == J.jnz:
            b.jmp.arg = self._fixarg(b.jmp.arg, KW, None, -1, fn)

    def rv64_isel(self, fn: Fn) -> bool:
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
                        err(f'invalid alloc size {sz}')
                    sz = (sz + n - 1) & -n
                    sz //= 4
                    if sz > (1 << 31) - 1 - fn.slot:
                        die('alloc too large')
                    fn.tmp[ref_val(i.to)].slot = fn.slot
                    fn.slot += sz
                    nopify(i)

            al += 1
            n *= 2

        for b in iter_blks(fn):
            self._buf.curi = 0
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

            self._seljmp(b, fn)
            idx = b.nins
            while idx != 0:
                idx -= 1
                self._sel(b.ins[idx].copy(), fn)

            idup(b, self._buf.get_ins())

        if self._dumper is not None and self._dumper.flags.isel:
            self._dumper.print_fn(fn, '\n> After instruction selection:\n')
        return False


def rv64_isel(
        fn: Fn,
        buf: InsBuf,
        target: Target,
        strings: StringTable,
        emit_state: EmitState,
        options: CompileOptions = DEFAULT_OPTIONS,
        dumper: IrDumper | None = None,
        check_abort: ta.Callable[[], None] | None = None,
) -> bool:
    del options, check_abort
    return _Rv64Isel(buf, target, strings, emit_state, dumper=dumper).rv64_isel(fn)
