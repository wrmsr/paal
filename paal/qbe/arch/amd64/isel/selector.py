"""amd64 instruction selector (`_Amd64Isel` and `amd64_isel`) - the translation of qbe's ``amd64/isel.c``."""
import typing as ta

from ....analysis.cfg import uniq_blks
from ....emit.text import stashbits
from ....ir.bits import MASK32
from ....ir.bits import fits_symbol_offset
from ....ir.check import check
from ....ir.check import die
from ....ir.check import err
from ....ir.check import nn
from ....ir.dump import IrDumper
from ....ir.emitstate import EmitState
from ....ir.insbuf import InsBuf
from ....ir.insbuf import emit
from ....ir.insbuf import emiti
from ....ir.ops import OXSEL
from ....ir.ops import J
from ....ir.ops import O
from ....ir.ops import is_atomic_op
from ....ir.ops import is_load
from ....ir.ops import is_store
from ....ir.ops import is_vload
from ....ir.ops import is_vstore
from ....ir.ops import is_xsel
from ....ir.ops import optab
from ....ir.options import DEFAULT_OPTIONS
from ....ir.options import CompileOptions
from ....ir.strings import StringTable
from ....ir.types import CADDR
from ....ir.types import CALL
from ....ir.types import CBITS
from ....ir.types import CFEQ
from ....ir.types import CFNE
from ....ir.types import CIEQ
from ....ir.types import CINE
from ....ir.types import CON_Z
from ....ir.types import CUNDEF
from ....ir.types import INT
from ....ir.types import KD
from ....ir.types import KL
from ....ir.types import KS
from ....ir.types import KV
from ....ir.types import KW
from ....ir.types import MEM
from ....ir.types import NCMPI
from ....ir.types import RCON
from ....ir.types import RMEM
from ....ir.types import RTMP
from ....ir.types import SEXT
from ....ir.types import SLOT
from ....ir.types import STHR
from ....ir.types import TMP
from ....ir.types import TMP0
from ....ir.types import Addr
from ....ir.types import Blk
from ....ir.types import Con
from ....ir.types import Fn
from ....ir.types import Ins
from ....ir.types import R
from ....ir.types import Ref
from ....ir.types import Sym
from ....ir.types import Target
from ....ir.types import kbase
from ....ir.types import kwide
from ....ir.types import ref_type
from ....ir.types import ref_val
from ....ir.types import req
from ....ir.types import rsval
from ....ir.types import rtype
from ....ir.util import ISCMP
from ....ir.util import NUM_TMP
from ....ir.util import Num
from ....ir.util import argcls
from ....ir.util import chuse
from ....ir.util import cmpop
from ....ir.util import get_con
from ....ir.util import is_cmp
from ....ir.util import new_con
from ....ir.util import new_tmp
from ....ir.util import nopify
from ....ir.util import salloc
from ..types import RAX
from ..types import RCX
from ..types import RDI
from ..types import RDX
from .folding import find_and_test
from .folding import try_fold_load
from .folding import try_fold_rmw
from .folding import try_sel_and_test
from .folding import try_sel_byte_zero
from .matchers import FOLD_COMM_ALU
from .matchers import LFLAG
from .matchers import OCALL
from .matchers import OCOPY
from .matchers import OSEL0
from .matchers import OSEL1
from .matchers import SALLOC
from .matchers import SATOMIC_RMW
from .matchers import SCASB
from .matchers import SCMP
from .matchers import SCMPXCHG
from .matchers import SDIV
from .matchers import SELKIND
from .matchers import SEMIT
from .matchers import SFTOU
from .matchers import SHIFTS
from .matchers import SLOAD
from .matchers import SNOP
from .matchers import SPOPCNT
from .matchers import SSHIFT
from .matchers import SSTORE
from .matchers import SULTOF
from .matchers import SUWTOF
from .matchers import SVRED
from .matchers import SVSPLAT
from .matchers import XRMW_OPS
from .matchers import ZFLAG
from .matchers import amatch
from .matchers import anumber
from .matchers import anumber_global
from .matchers import cmpswap
from .matchers import hascon
from .matchers import noimm
from .matchers import shift_sets_flags


##


class _Amd64Isel:
    def __init__(
            self,
            buf: InsBuf,
            target: Target,
            strings: StringTable,
            emit_state: EmitState,
            *,
            options: CompileOptions = DEFAULT_OPTIONS,
            dumper: IrDumper | None = None,
            check_abort: ta.Callable[[], None] | None = None,
    ) -> None:
        super().__init__()

        self.buf = buf
        self._target = target
        self._strings = strings
        self._emit_state = emit_state
        self._options = options
        self._dumper = dumper
        self._check_abort = check_abort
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
            r1 = new_tmp('isel', KL, fn)
            emit(self.buf, O.addr, KL, r1, SLOT(s), R)
            return r1

        if rt != RCON and rt != RMEM:
            return r0

        buf = self.buf
        op = i.op if i is not None else OCOPY
        if rt == RCON and k >> 1 == 0 and (cb := fn.con[ref_val(r0)]).type == CBITS:
            # An integer constant, the usual one. Of the cases below it can only be the three that follow, and is in
            # none of them most of the time.
            if op == OCALL and n == 0:
                # use a temporary register so that we produce an indirect call
                r1 = new_tmp('isel', KL, fn)
                emit(buf, O.copy, KL, r1, r0, R)
                return r1

            if op != OCOPY and k == KL and (cb.bits < -(1 << 31) or cb.bits > (1 << 31) - 1):
                # load constants that do not fit in a 32bit signed integer into a long temporary
                r1 = new_tmp('isel', KL, fn)
                emit(buf, O.copy, KL, r1, r0, R)
                return r1

            if is_xsel(op) or op in (O.ctz, O.clz, O.popcnt):
                check(i is not None)
                r1 = new_tmp('isel', nn(i).cls, fn)
                emit(buf, O.copy, nn(i).cls, r1, r0, R)
                return r1

            return r0

        t_ = self._target
        r1 = r0
        if rt == RCON and kbase(k) == 1:
            fc = fn.con[ref_val(r0)]
            if fc.type == CBITS and fc.bits == 0:
                # +0.0 (all zero bits; not -0.0) zeroes an xmm register directly via xorps/xorpd, avoiding .rodata.
                if op == OCOPY:
                    return CON_Z
                r1 = new_tmp('isel', k, fn)
                emit(buf, O.copy, k, r1, CON_Z, R)
                return r1

            if fc.type == CBITS and self._options.textonly:
                # Text-only JIT code cannot reference .rodata (.LfpN): materialize float bits via GPR -> XMM cast.
                ik = KL if kwide(k) else KW
                r1 = new_tmp('isel', k, fn)
                r2 = new_tmp('isel', ik, fn)
                emit(buf, O.cast, k, r1, r2, R)
                emit(buf, O.copy, ik, r2, new_con(Con(type=CBITS, bits=fc.bits), fn), R)
                return r1

            # load floating points from memory slots, they can't be used as immediates
            r1 = MEM(fn.nmem)
            a = Addr(Con())
            a.offset.type = CADDR
            nb = stashbits(self._emit_state, fc.bits, 8 if kwide(k) else 4)
            # quote the name so that we do not add symbol prefixes on the apple target variant
            sbuf = f'"{t_.asloc}fp{nb}"'
            a.offset.sym = Sym(a.offset.sym.type, self._strings.intern(sbuf))
            fn.mem.append(a)

        elif op == OCALL and n == 0 and rt == RCON and fn.con[ref_val(r0)].type != CADDR:
            # use a temporary register so that we produce an indirect call
            r1 = new_tmp('isel', KL, fn)
            emit(buf, O.copy, KL, r1, r0, R)

        elif op != OCOPY and k == KL and noimm(r0, fn):
            # load constants that do not fit in a 32bit signed integer into a long temporary
            r1 = new_tmp('isel', KL, fn)
            emit(buf, O.copy, KL, r1, r0, R)

        elif (
                op != OCALL
                and (c := hascon(r0, fn)) is not None
                and c.type == CADDR
                and (
                    (c.sym.type & SEXT) or
                    (t_.apple and c.sym.type == STHR) or
                    not fits_symbol_offset(c.bits)
                )
        ):
            r1 = new_tmp('isel', KL, fn)
            if c.bits:
                r2 = new_tmp('isel', KL, fn)
                # The addend is applied after the GOT load. It may need a register itself.
                add = Ins(O.add, KL, r1, r2, get_con(c.bits, fn))
                emiti(buf, add, copy=False)
                self.fixarg_at(add, 1, KL, fn)
            else:
                r2 = r1

            if t_.apple and (c.sym.type & STHR):
                fn.leaf = False  # the TLV resolver needs a call-aligned stack
                emit(buf, O.copy, KL, r2, TMP(RAX), R)
                r2 = new_tmp('isel', KL, fn)
                r3 = new_tmp('isel', KL, fn)
                emit(buf, O.call, 0, R, r3, CALL(17))
                emit(buf, O.copy, KL, TMP(RDI), r2, R)
                emit(buf, O.load, KL, r3, r2, R)

            cc = c.copy()
            cc.bits = 0
            r3 = new_con(cc, fn)
            emit(buf, O.addr, KL, r2, r3, R)
            if rt == RMEM:
                m = fn.mem[ref_val(r0)]
                m.offset.type = CUNDEF
                m.base = r1
                r1 = r0

        elif (
                not ((is_store(op) or is_vstore(op) or op in XRMW_OPS) and n == 1) and
                not (is_load(op) or is_vload(op)) and
                op != OCALL and
                rt == RCON and
                fn.con[ref_val(r0)].type == CADDR
        ):
            # turn address operands into lea/mov instructions
            r1 = new_tmp('isel', KL, fn)
            emit(buf, O.addr, KL, r1, r0, R)

        elif rt == RMEM:
            # eliminate memory operands of the form $foo(%rip, ...)
            m = fn.mem[ref_val(r0)]
            if req(m.base, R) and m.offset.type == CADDR:
                rb = new_tmp('isel', KL, fn)
                emit(buf, O.addr, KL, rb, new_con(m.offset.copy(), fn), R)
                m.offset.type = CUNDEF
                m.base = rb

        elif is_xsel(op):
            check(i is not None)
            r1 = new_tmp('isel', nn(i).cls, fn)
            emit(buf, O.copy, nn(i).cls, r1, r0, R)

        return r1

    def fixarg_at(self, i: Ins, n: int, k: int, fn: Fn) -> None:
        if n == 0:
            i.arg0 = self._fixarg(i.arg0, k, i, 0, fn)
        else:
            i.arg1 = self._fixarg(i.arg1, k, i, 1, fn)

    def seladdr(self, r0: Ref, tn: ta.Mapping[int, Num], fn: Fn) -> Ref:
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

            a = amatch(tn, r0, fn)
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
        buf = self.buf
        if swap:
            a0, a1 = a1, a0
        emit(buf, O.xcmp, k, R, a1, a0)
        icmp = buf.insb[buf.curi]
        if ref_type(a0) == RCON:
            check(k != KW)
            icmp.arg1 = new_tmp('isel', k, fn)
            emit(buf, O.copy, k, icmp.arg1, a0, R)
            cur = buf.insb[buf.curi]
            self.fixarg_at(cur, 0, k, fn)

        folded = False
        if b is not None and tn is not None:
            if ref_type(icmp.arg0) == RTMP:
                folded = try_fold_load(self, icmp, 0, k, b, emit_pos, tn, fn)
            if not folded and kbase(k) == 0 and ref_type(icmp.arg1) == RTMP:
                try_fold_load(self, icmp, 1, k, b, emit_pos, tn, fn)

        self.fixarg_at(icmp, 0, k, fn)
        self.fixarg_at(icmp, 1, k, fn)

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
            emiti(self.buf, i)
            return

        kind = SELKIND[i.op]
        if kind == SEMIT:
            buf = self.buf
            curi = buf.curi - 1
            if -curi > len(buf.insb):
                buf.grow(-curi)
            buf.curi = curi
            buf.insb[curi] = i
            if b is not None:
                op = i.op
                k = i.cls
                if op in FOLD_COMM_ALU:
                    a0, a1 = i.arg0, i.arg1
                    if ref_type(a0) == RTMP and ref_val(a0) >= TMP0 and ref_type(a1) == RTMP and ref_val(a1) >= TMP0:
                        if not try_fold_load(self, i, 1, k, b, idx, tn, fn):
                            if try_fold_load(self, i, 0, k, b, idx, tn, fn):
                                i.arg0, i.arg1 = i.arg1, i.arg0
                elif op == O.sub:
                    a0, a1 = i.arg0, i.arg1
                    if ref_type(a0) == RTMP and ref_val(a0) >= TMP0 and ref_type(a1) == RTMP and ref_val(a1) >= TMP0:
                        try_fold_load(self, i, 1, k, b, idx, tn, fn)
                elif op == O.xtest:
                    a0, a1 = i.arg0, i.arg1
                    byte_ok = (
                        ref_type(a0) == RCON
                        and fn.con[ref_val(a0)].type == CBITS
                        and (0 <= fn.con[ref_val(a0)].bits <= 127 or fn.con[ref_val(a0)].bits == 0xFF)
                    )
                    if ref_type(a1) == RTMP and ref_val(a1) >= TMP0:
                        if not try_fold_load(self, i, 1, k, b, idx, tn, fn, byte_ok=byte_ok):
                            if not byte_ok and ref_type(a0) == RTMP and ref_val(a0) >= TMP0:
                                if try_fold_load(self, i, 0, k, b, idx, tn, fn):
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

        if kind == SLOAD:
            i.arg0 = self.seladdr(i.arg0, tn, fn)
            self.emit_table(i, fn)
            return

        if kind == SSTORE:
            if not is_vstore(i.op) and b is not None and try_fold_rmw(self, i, b, idx, tn, fn):
                return

            if ref_type(i.arg0) == RCON:
                if i.op == O.stored:
                    i.op = O.storel
                if i.op == O.stores:
                    i.op = O.storew

            i.arg1 = self.seladdr(i.arg1, tn, fn)
            self.emit_table(i, fn)
            return

        if kind == SVSPLAT:
            kc = argcls(i, 0)
            if ref_type(i.arg0) == RCON:
                r0 = new_tmp('isel', kc, fn)
                r1 = i.arg0
                i.arg0 = r0
                self._emiti(i)
                emit(self.buf, O.copy, kc, r0, r1, R)
                self.fixarg_at(self.buf.insb[self.buf.curi], 0, kc, fn)
                return
            self.emit_table(i, fn)
            return

        if kind == SVRED:
            if req(i.to, R):
                return
            if i.op in (O.vredaddd, O.vredadds) or (
                    O.vredaddl <= i.op <= O.vredxorl and not self._target.avx2
            ):
                self.emit_table(i, fn)
                return
            r0 = new_tmp('vred', KV, fn)
            emit(self.buf, O.vget0, i.cls, i.to, r0, R)
            emit(self.buf, i.op, KV, r0, i.arg0, R)
            self.fixarg_at(self.buf.insb[self.buf.curi], 0, KV, fn)
            return

        if kind == SNOP:
            return

        # (What the paths above emit has no fast local left as an argument - _fixarg has seen every one - so only what
        # the paths below emit is checked for one, at the end.)
        buf = self.buf
        i0 = buf.curi
        if kind == SDIV:
            if not self._sel_div(i, fn):
                return
        elif kind == SCASB:
            self._sel_casb(i, tn, fn)
        elif kind == SATOMIC_RMW:
            self._sel_atomic_rmw(i, tn, fn)
        elif kind == SCMPXCHG:
            self._sel_cmpxchg(i, tn, fn)
        elif kind == SSHIFT:
            if not self._sel_shift(i, fn):
                return
        elif kind == SPOPCNT:
            if not self._sel_popcnt(i, fn):
                return
        elif kind == SUWTOF:
            r0 = new_tmp('utof', KL, fn)
            emit(buf, O.sltof, i.cls, i.to, r0, R)
            emit(buf, O.extuw, KL, r0, i.arg0, R)
            self.fixarg_at(buf.insb[buf.curi], 0, i.cls, fn)
        elif kind == SULTOF:
            self._sel_ultof(i, tn, fn)
        elif kind == SFTOU:
            if not self._sel_ftou(i, fn):
                return
        elif kind == SALLOC:
            salloc(buf, i.to, i.arg0, fn)
        elif kind == SCMP:
            self._sel_cmp(i, tn, fn, b, idx)
        else:
            die(f'unknown instruction {optab[i.op].name}')

        insb = buf.insb
        p = i0
        while p > buf.curi:
            p -= 1
            a0, a1 = insb[p].arg0, insb[p].arg1
            if ref_type(a0) == RTMP and tmp[ref_val(a0)].slot != -1:
                check(False)
            if ref_type(a1) == RTMP and tmp[ref_val(a1)].slot != -1:
                check(False)

    def _sel_div(self, i: Ins, fn: Fn) -> bool:
        buf = self.buf
        k = i.cls
        if kbase(k) == 1:
            # (a float division: QBE's `if (KBASE(k) == 1) goto Emit`)
            self.emit_table(i, fn)
            return False

        if i.op in (O.div, O.udiv):
            r0, r1 = TMP(RAX), TMP(RDX)
        else:
            r0, r1 = TMP(RDX), TMP(RAX)

        emit(buf, O.copy, k, i.to, r0, R)
        emit(buf, O.copy, k, R, r1, R)
        if ref_type(i.arg1) == RCON:
            # immediates not allowed for divisions in x86
            r0 = new_tmp('isel', k, fn)
        else:
            r0 = i.arg1

        if fn.tmp[ref_val(r0)].slot != -1:
            err(f'unlikely argument %{fn.tmp[ref_val(r0)].name} in {optab[i.op].name}')

        if i.op in (O.div, O.rem):
            emit(buf, O.xidiv, k, R, r0, R)
            emit(buf, O.sign, k, TMP(RDX), TMP(RAX), R)
        else:
            emit(buf, O.xdiv, k, R, r0, R)
            emit(buf, O.copy, k, TMP(RDX), CON_Z, R)

        emit(buf, O.copy, k, TMP(RAX), i.arg0, R)
        self.fixarg_at(buf.insb[buf.curi], 0, k, fn)
        if ref_type(i.arg1) == RCON:
            emit(buf, O.copy, k, r0, i.arg1, R)
        return True

    def _sel_casb(self, i: Ins, tn: ta.Mapping[int, Num], fn: Fn) -> None:
        buf = self.buf
        check(ref_type(i.arg1) == RCON and fn.con[ref_val(i.arg1)].type == CBITS)
        packed = fn.con[ref_val(i.arg1)].bits
        exp = packed & 0xFF
        des = (packed >> 8) & 0xFF
        addr_m = self.seladdr(i.arg0, tn, fn)
        r_des = new_tmp('cas', KW, fn)
        if i.to != R:
            emit(buf, O.flagieq, KW, i.to, R, R)
        emit(buf, O.copy, KW, R, TMP(RAX), R)
        emit(buf, O.xcasb, KW, R, addr_m, r_des)
        self.fixarg_at(buf.insb[buf.curi], 0, KL, fn)
        emit(buf, O.copy, KW, TMP(RAX), get_con(exp, fn), R)
        emit(buf, O.copy, KW, r_des, get_con(des, fn), R)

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
        buf = self.buf
        xop, k = self._ATOMIC_RMW_MAP[i.op]
        addr_m = self.seladdr(i.arg1, tn, fn)
        emit(buf, O.copy, k, i.to, TMP(RAX), R)
        emit(buf, xop, k, R, addr_m, R)
        self.fixarg_at(buf.insb[buf.curi], 0, KL, fn)
        emit(buf, O.copy, k, TMP(RAX), i.arg0, R)
        self.fixarg_at(buf.insb[buf.curi], 0, k, fn)

    def _sel_cmpxchg(self, i: Ins, tn: ta.Mapping[int, Num], fn: Fn) -> None:
        buf = self.buf
        xop, load_op, k, stride = self._CMPXCHG_MAP[i.op]
        addr_m = self.seladdr(i.arg0, tn, fn)
        r_pair = i.arg1
        if ref_type(r_pair) != RTMP or fn.tmp[ref_val(r_pair)].slot != -1:
            r_p0 = new_tmp('casp', KL, fn)
        else:
            r_p0 = r_pair
        r_p1 = new_tmp('casp', KL, fn)
        r_des = new_tmp('cas', k, fn)

        emit(buf, O.copy, k, i.to, TMP(RAX), R)
        emit(buf, xop, k, R, addr_m, r_des)
        self.fixarg_at(buf.insb[buf.curi], 0, KL, fn)
        emit(buf, load_op, k, TMP(RAX), r_p0, R)
        emit(buf, load_op, k, r_des, r_p1, R)
        emit(buf, O.add, KL, r_p1, r_p0, get_con(stride, fn))
        if r_p0 != r_pair:
            emit(buf, O.copy, KL, r_p0, r_pair, R)
            self.fixarg_at(buf.insb[buf.curi], 0, KL, fn)

    def _sel_popcnt(self, i: Ins, fn: Fn) -> bool:
        if self._target.popcnt:
            self.emit_table(i, fn)
            return False

        # Portable baseline fallback (x86-64-v1 without POPCNT): branchless 12-op multiply-SWAR popcount.
        k = i.cls
        x = i.arg0
        seq: list[Ins] = []
        if ref_type(x) != RTMP or fn.tmp[ref_val(x)].slot != -1:
            rx = new_tmp('pop', k, fn)
            seq.append(Ins(O.copy, k, rx, x, R))
        else:
            rx = x

        if k == KL:
            c5 = get_con(0x5555555555555555, fn)
            c3_val = 0x3333333333333333
            c0f = get_con(0x0F0F0F0F0F0F0F0F, fn)
            c01 = get_con(0x0101010101010101, fn)
            sh_final = 56
            rm3 = new_tmp('pop', KL, fn)
            seq.append(Ins(O.copy, KL, rm3, get_con(c3_val, fn), R))
            c3: Ref = rm3
        else:
            c5 = get_con(0x55555555, fn)
            c3 = get_con(0x33333333, fn)
            c0f = get_con(0x0F0F0F0F, fn)
            c01 = get_con(0x01010101, fn)
            sh_final = 24

        t1 = new_tmp('pop', k, fn)
        t2 = new_tmp('pop', k, fn)
        x1 = new_tmp('pop', k, fn)
        t3 = new_tmp('pop', k, fn)
        t4 = new_tmp('pop', k, fn)
        t5 = new_tmp('pop', k, fn)
        x2 = new_tmp('pop', k, fn)
        t6 = new_tmp('pop', k, fn)
        t7 = new_tmp('pop', k, fn)
        x3 = new_tmp('pop', k, fn)
        t8 = new_tmp('pop', k, fn)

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
            self.emit_table(sub, fn)

        return True

    def _sel_shift(self, i: Ins, fn: Fn) -> bool:
        buf = self.buf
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
                self.emit_table(i, fn)
                return False

        if ref_type(r0) == RTMP and fn.tmp[ref_val(r0)].slot != -1:
            err(f'unlikely argument %{fn.tmp[ref_val(r0)].name} in {optab[i.op].name}')
        i.arg1 = TMP(RCX)
        emit(buf, O.copy, KW, R, TMP(RCX), R)
        self._emiti(i)
        emit(buf, O.copy, KW, TMP(RCX), r0, R)
        self.fixarg_at(i, 0, argcls(i, 0), fn)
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
        buf = self.buf
        k = i.cls
        r0 = new_tmp('utof', k, fn)
        if k == KS:
            kc, sh = KW, 23
        else:
            kc, sh = KL, 52

        tmps = (
            [new_tmp('utof', KL, fn) for _ in range(4)] +
            [new_tmp('utof', kc, fn) for _ in range(3)]
        )
        emit(buf, O.cast, k, i.to, tmps[6], R)
        emit(buf, O.add, kc, tmps[6], tmps[4], tmps[5])
        emit(buf, O.shl, kc, tmps[5], tmps[1], get_con(sh, fn))
        emit(buf, O.cast, kc, tmps[4], r0, R)
        emit(buf, O.sltof, k, r0, tmps[3], R)
        emit(buf, O.or_, KL, tmps[3], tmps[0], tmps[2])
        emit(buf, O.shr, KL, tmps[2], i.arg0, tmps[1])
        i2 = buf.insb[buf.curi]
        buf.curi += 1
        self._sel(i2, tn, fn)
        emit(buf, O.shr, KL, tmps[1], i.arg0, get_con(63, fn))
        self.fixarg_at(buf.insb[buf.curi], 0, KL, fn)
        emit(buf, O.and_, KL, tmps[0], i.arg0, get_con(1, fn))
        self.fixarg_at(buf.insb[buf.curi], 0, KL, fn)

    def _sel_ftou(self, i: Ins, fn: Fn) -> bool:
        buf = self.buf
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
            r0 = new_tmp('ftou', KL, fn)
            emit(buf, O.copy, KW, i.to, r0, R)
            i.cls = KL
            i.to = r0
            self.emit_table(i, fn)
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
        r0 = new_tmp('ftou', kc, fn)
        tmps = [new_tmp('ftou', KL, fn) for _ in range(4)]
        emit(buf, O.or_, KL, i.to, tmps[0], tmps[3])
        emit(buf, O.and_, KL, tmps[3], tmps[2], tmps[1])
        emit(buf, i.op, KL, tmps[2], r0, R)
        emit(buf, O.add, kc, r0, tmp4, i.arg0)
        i1 = buf.insb[buf.curi]  # _fixarg() can change curi
        self.fixarg_at(i1, 0, kc, fn)
        self.fixarg_at(i1, 1, kc, fn)
        emit(buf, O.sar, KL, tmps[1], tmps[0], get_con(63, fn))
        emit(buf, i.op, KL, tmps[0], i.arg0, R)
        self.fixarg_at(buf.insb[buf.curi], 0, KL, fn)
        return True

    def _sel_cmp(self, i: Ins, tn: ta.Mapping[int, Num], fn: Fn, b: Blk | None, idx: int) -> None:
        buf = self.buf
        k = i.cls
        _, kc, x = ISCMP[i.op]
        if x == NCMPI + CFEQ:
            # zf is set when operands are unordered, so we may have to check pf
            r0 = new_tmp('isel', KW, fn)
            r1 = new_tmp('isel', KW, fn)
            emit(buf, O.and_, KW, i.to, r0, r1)
            emit(buf, O.flagfo, k, r1, R, R)
            i.to = r0

        elif x == NCMPI + CFNE:
            r0 = new_tmp('isel', KW, fn)
            r1 = new_tmp('isel', KW, fn)
            emit(buf, O.or_, KW, i.to, r0, r1)
            emit(buf, O.flagfuo, k, r1, R, R)
            i.to = r0

        if b is not None and x in (CIEQ, CINE) and kc in (KW, KL):
            other = i.arg0 if req(i.arg1, CON_Z) else (i.arg1 if req(i.arg0, CON_Z) else R)
            if not req(other, R):
                emit(buf, O.flagieq + x, k, i.to, R, R)
                if (
                        try_sel_and_test(self, b, other, kc, x, idx, idx, tn, fn)
                        or try_sel_byte_zero(self, b, other, x, idx, tn, fn)
                ):
                    return
                buf.curi += 1

        swap = cmpswap(i.arg0, x)
        if swap:
            x = cmpop(x)
        emit(buf, O.flagieq + x, k, i.to, R, R)
        self._selcmp(i.arg0, i.arg1, kc, swap, fn, b, idx, tn)

    def _emiti(self, i: Ins) -> None:
        # util.emiti without the copy, for an instruction _sel was given
        buf = self.buf
        curi = buf.curi - 1
        if -curi > len(buf.insb):
            buf.grow(-curi)
        buf.curi = curi
        buf.insb[curi] = i

    def emit_table(self, i: Ins, fn: Fn) -> None:
        # the Emit: tail of qbe's sel()
        buf = self.buf
        curi = buf.curi - 1
        if -curi > len(buf.insb):
            buf.grow(-curi)
        buf.curi = curi
        buf.insb[curi] = i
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
            if ZFLAG[op]:
                if op in SHIFTS and not shift_sets_flags(ins[i], fn):
                    return -1
                return i

            if LFLAG[op]:
                ins_i = ins[i]
                for arg in (ins_i.arg0, ins_i.arg1):
                    if (sc := hascon(arg, fn)) is not None and sc.type == CADDR and (
                        (sc.sym.type & STHR)
                        or ((sc.sym.type & SEXT) and sc.bits != 0)
                        or not fits_symbol_offset(sc.bits)
                    ):
                        return -1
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
                if (sc := hascon(sarg, fn)) is not None and sc.type == CADDR and (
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
            if (ta_res := find_and_test(b, r, KW, CINE, isel0, fn)) is not None:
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
                        if not req(other, R) and (ta_res := find_and_test(b, other, k2, c2, fi, fn)) is not None:
                            di, tk, ta0, ta1 = ta_res
                            c = c2
                            gentest = (tk, ta0, ta1)
                            nopify(di)
                            nopify(fins)

                    if gentest is None:
                        k, c = k2, c2
                        swap = cmpswap(fins.arg0, c)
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
            emit(self.buf, O.xtest, tk, R, ta0, ta1)
            itest = self.buf.insb[self.buf.curi]
            byte_ok = (
                ref_type(itest.arg0) == RCON
                and fn.con[ref_val(itest.arg0)].type == CBITS
                and 0 <= fn.con[ref_val(itest.arg0)].bits <= 127
            )
            if ref_type(itest.arg1) == RTMP and ref_val(itest.arg1) >= TMP0:
                if not try_fold_load(self, itest, 1, tk, b, isel0, tn, fn, byte_ok=byte_ok):
                    if not byte_ok and ref_type(itest.arg0) == RTMP and ref_val(itest.arg0) >= TMP0:
                        if try_fold_load(self, itest, 0, tk, b, isel0, tn, fn):
                            itest.arg0, itest.arg1 = itest.arg1, itest.arg0
            self.fixarg_at(itest, 0, tk, fn)
            self.fixarg_at(itest, 1, tk, fn)

        elif gencmp:
            self._selcmp(cr0, cr1, k, swap, fn, b, isel0, tn)

        if gencpy:
            emit(self.buf, O.copy, KW, R, r, R)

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
            idx64 = new_tmp('jti', KL, fn)
            base = new_tmp('jtb', KL, fn)
            off = new_tmp('jto', KL, fn)
            tgt = new_tmp('jtt', KL, fn)
            m = Addr(offset=Con(), base=base, index=idx64, scale=4)
            fn.mem.append(m)
            mref = MEM(len(fn.mem) - 1)
            b.jmp.arg = tgt
            # Emitted in reverse order because `isel` walks backwards into `buf.insb`.
            emit(self.buf, O.add, KL, tgt, off, base)
            emit(self.buf, O.loadsw, KL, off, mref, R)
            emit(self.buf, O.jtaddr, KL, base, INT(jt_id), R)
            emit(self.buf, O.extuw, KL, idx64, r, R)
            self.fixarg_at(self.buf.insb[self.buf.curi], 0, KW, fn)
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
                    try_sel_and_test(self, b, r, KW, CINE, b.nins, b.nins, tn, fn) or
                    try_sel_byte_zero(self, b, r, CINE, b.nins, tn, fn)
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
                        try_sel_and_test(self, b, other, k, c, fi, b.nins, tn, fn) or
                        try_sel_byte_zero(self, b, other, c, b.nins, tn, fn)
                ):
                    nopify(fins)
                    b.jmp.type = J.jfieq + c
                    return False

            swap = cmpswap(fins.arg0, c)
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
                emit(self.buf, O.copy, KW, R, r, R)
            b.jmp.type = J.jfieq + CINE
        return False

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
                        err(f'invalid alloc size {sz}')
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
        buf = self.buf
        num: dict[int, Num] = {}
        anumber_global(num, fn)
        global_keys = set(num)
        saved: list[tuple[int, Num | None]] = []
        abort = self._check_abort
        blk_i = 0
        cfg_changed = False
        self._next_jt = 0
        b_walk = fn.start
        while b_walk is not None:
            if abort is not None and (blk_i & 127) == 0:
                abort()
            blk_i += 1
            buf.curi = 0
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
            anumber(num, b_walk, fn, saved)
            if self._seljmp(b_walk, num, fn):
                cfg_changed = True
            ins = b_walk.ins
            idx = len(ins)
            while idx != 0:
                idx -= 1
                i = ins[idx]
                op = i.op
                if op == OSEL0:
                    check(False)

                if op == OSEL1:
                    idx = self._selsel(fn, b_walk, idx, num)
                else:
                    self._sel(i, num, fn, b_walk, idx)

            for k_sv, v_sv in reversed(saved):
                if v_sv is None:
                    num.pop(k_sv, None)
                else:
                    num[k_sv] = v_sv

            # (the instructions in the buffer become the block's own: nothing reads a slot before writing it)
            b_walk.ins = buf.get_ins()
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

        if self._dumper is not None and self._dumper.flags.isel:
            self._dumper.print_fn(fn, '\n> After instruction selection:\n')
        return cfg_changed


def amd64_isel(
        fn: Fn,
        buf: InsBuf,
        target: Target,
        strings: StringTable,
        emit_state: EmitState,
        options: CompileOptions = DEFAULT_OPTIONS,
        dumper: IrDumper | None = None,
        check_abort: ta.Callable[[], None] | None = None,
) -> bool:
    return _Amd64Isel(
        buf,
        target,
        strings,
        emit_state,
        options=options,
        dumper=dumper,
        check_abort=check_abort,
    ).amd64_isel(fn)
