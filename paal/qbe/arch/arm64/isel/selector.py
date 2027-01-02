"""arm64 instruction selector (`_Arm64Isel` and `arm64_isel`) - the translation of qbe's ``arm64/isel.c``."""
import typing as ta

from ....analysis.cfg import uniq_blks
from ....emit.text import stashbits
from ....ir.bits import MASK32
from ....ir.bits import MASK64
from ....ir.bits import fits_symbol_offset
from ....ir.bits import wrap32
from ....ir.check import check
from ....ir.check import err
from ....ir.check import nn
from ....ir.dump import IrDumper
from ....ir.emitstate import EmitState
from ....ir.insbuf import InsBuf
from ....ir.insbuf import emit
from ....ir.insbuf import emiti
from ....ir.ops import JJF
from ....ir.ops import OFLAG
from ....ir.ops import OXSEL
from ....ir.ops import J
from ....ir.ops import O
from ....ir.ops import is_atomic_op
from ....ir.ops import is_atomic_store
from ....ir.ops import is_load
from ....ir.ops import is_store
from ....ir.ops import is_vshift
from ....ir.ops import optab
from ....ir.options import DEFAULT_OPTIONS
from ....ir.options import CompileOptions
from ....ir.strings import StringTable
from ....ir.types import CADDR
from ....ir.types import CALL
from ....ir.types import CBITS
from ....ir.types import CIEQ
from ....ir.types import CINE
from ....ir.types import CISGE
from ....ir.types import CISGT
from ....ir.types import CISLE
from ....ir.types import CISLT
from ....ir.types import CON
from ....ir.types import CON_Z
from ....ir.types import INT
from ....ir.types import KL
from ....ir.types import KW
from ....ir.types import MEM
from ....ir.types import RCON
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
from ....ir.util import cmpop
from ....ir.util import get_con
from ....ir.util import is_cmp
from ....ir.util import new_con
from ....ir.util import new_tmp
from ....ir.util import nopify
from ....ir.util import salloc
from ..types import R0
from .addressing import ARM64_CMPXCHG_MAP
from .addressing import IMM_ADD
from .addressing import IMM_LOGICAL
from .addressing import IMM_NONE
from .addressing import IMM_SHIFT
from .addressing import IMM_SUB
from .addressing import IMMKIND
from .addressing import INHI12
from .addressing import INLO12
from .addressing import IPHI12
from .addressing import IPLO12
from .addressing import JZERO
from .addressing import SALLOC
from .addressing import SCALL
from .addressing import SCASB
from .addressing import SCMP
from .addressing import SCMPXCHG
from .addressing import SELKIND
from .addressing import SEMIT
from .addressing import SNOP
from .addressing import SPOPCNT
from .addressing import SROT
from .addressing import arm64_logimm
from .addressing import find_and_test
from .addressing import imm
from .addressing import is_zero_const
from .addressing import seladdr
from .addressing import zerocmp


##


class _Arm64Isel:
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

        self._buf = buf
        self._target = target
        self._strings = strings
        self._emit_state = emit_state
        self._options = options
        self._dumper = dumper
        self._check_abort = check_abort
        self._next_jt = 0

    def _fixarg(self, r: Ref, k: int, phi: bool, fn: Fn) -> Ref:
        t_ = self._target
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
                r1 = new_tmp('isel', KL, fn)
                ret = r1
                if c.bits:
                    r2 = new_tmp('isel', KL, fn)
                    add = Ins(O.add, KL, r1, r2, get_con(c.bits, fn))
                    emiti(self._buf, add, copy=False)
                    if not self._selimm(add, IMM_ADD, fn):
                        add.arg1 = self._fixarg(add.arg1, KL, False, fn)
                    r1 = r2

                if t_.apple and (c.sym.type & STHR):
                    fn.leaf = False  # the TLV resolver overwrites the link register
                    emit(self._buf, O.copy, KL, r1, TMP(R0), R)
                    r1 = new_tmp('isel', KL, fn)
                    r2 = new_tmp('isel', KL, fn)
                    emit(self._buf, O.call, 0, R, r1, CALL(33))
                    emit(self._buf, O.copy, KL, TMP(R0), r2, R)
                    emit(self._buf, O.load, KL, r1, r2, R)
                    r1 = r2

                cc = c.copy()
                cc.bits = 0
                r3 = new_con(cc, fn)
                emit(self._buf, O.copy, KL, r1, r3, R)
                return ret

            if kbase(k) == 0 and phi:
                return r0
            r1 = new_tmp('isel', k, fn)
            if kbase(k) == 0:
                emit(self._buf, O.copy, k, r1, r0, R)

            elif c.bits == 0:
                # +0.0 (all zero bits; not -0.0) loads directly from wzr/xzr via fmov, avoiding .rodata + adrp/ldr.
                emit(self._buf, O.cast, k, r1, CON_Z, R)

            elif self._options.textonly:
                # Text-only JIT code cannot reference .rodata (.LfpN): materialize float bits via GPR -> fmov.
                ik = KL if kwide(k) else KW
                r2 = new_tmp('isel', ik, fn)
                emit(self._buf, O.cast, k, r1, r2, R)
                emit(self._buf, O.copy, ik, r2, new_con(Con(type=CBITS, bits=c.bits), fn), R)

            else:
                n = stashbits(self._emit_state, c.bits, 8 if kwide(k) else 4)
                cc = Con(type=CADDR)
                buf = f'"{t_.asloc}fp{n}"'
                cc.sym = Sym(cc.sym.type, self._strings.intern(buf))
                fn.con.append(cc)
                r2 = new_tmp('isel', KL, fn)
                emit(self._buf, O.load, k, r1, r2, R)
                emit(self._buf, O.copy, KL, r2, CON(fn.ncon - 1), R)

            return r1

        if ref_type(r0) == RTMP and ref_val(r0) != 0:
            s = fn.tmp[ref_val(r0)].slot
            if s == -1:
                return r0
            r1 = new_tmp('isel', KL, fn)
            emit(self._buf, O.addr, KL, r1, SLOT(s), R)
            return r1

        return r0

    def _selcmp(self, a0: Ref, a1: Ref, k: int, fn: Fn) -> bool:
        if kbase(k) == 1:
            emit(self._buf, O.afcmp, k, R, a0, a1)
            iarg = self._buf.insb[self._buf.curi]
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
            cls_, n = imm(c, k)
            if cls_ in (IPLO12, IPHI12):
                fix = False

            elif cls_ in (INLO12, INHI12):
                cmp = O.acmn
                r = get_con(n, fn)
                fix = False

        emit(self._buf, cmp, k, R, a0, r)
        iarg = self._buf.insb[self._buf.curi]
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
        Not in qbe. Whether the second argument of an integer instruction - of class Kw or Kl, one of `IMMKIND`'s -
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
            if ref_type(r) != RCON or kind in (IMM_SUB, IMM_SHIFT):
                return False
            swap = True

        c = fn.con[ref_val(r)]
        bits = c.bits
        if c.type != CBITS or type(bits) is not int:
            return False
        op = i.op
        if kind == IMM_LOGICAL:
            mask = MASK64 if k == KL else MASK32
            if op == O.xor and (bits & mask) == mask:
                # Bitwise NOT (`xor x, -1`) lowers directly to `mvn Rd, Rm`.
                n = -1

            elif arm64_logimm(bits, k):
                n = bits

            else:
                return False

        elif kind == IMM_SHIFT:
            n = bits & (63 if k == KL else 31)
            if not n:
                return False  # (`lsl #0` is no instruction of its own: a shift by nothing is left as it was)

        else:
            cls_, n = imm(c, k)
            if cls_ in (INLO12, INHI12):
                op = O.sub if kind == IMM_ADD else O.add

            elif cls_ not in (IPLO12, IPHI12):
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

        buf = self._buf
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
            emiti(buf, i)
            return

        kind = SELKIND[i.op]
        if kind == SALLOC:
            i0pos = buf.curi - 1
            salloc(buf, i.to, i.arg0, fn)
            i0 = buf.insb[i0pos]
            i0.arg0 = self._fixarg(i0.arg0, KL, False, fn)
            return

        if kind == SCMP:
            _, ck, cc = ISCMP[i.op]
            emit(buf, OFLAG, i.cls, i.to, R, R)
            i0 = buf.insb[buf.curi]
            if cc in (CIEQ, CINE) and ck in (KW, KL) and (x := zerocmp(i.arg0, i.arg1, ck, fn)) is not None:
                if (ta_res := find_and_test(b, x, ck, idx, fn)) is not None:
                    and_def, test_k, test_a0, test_a1 = ta_res
                    i0.op = OFLAG + cc
                    emit(buf, O.xtest, test_k, R, test_a0, test_a1)
                    nopify(and_def)
                    return

            if self._selcmp(i.arg0, i.arg1, ck, fn):
                i0.op = OFLAG + cmpop(cc)
            else:
                i0.op = OFLAG + cc

            return

        if kind == SCASB:
            check(ref_type(i.arg1) == RCON and fn.con[ref_val(i.arg1)].type == CBITS)
            packed = fn.con[ref_val(i.arg1)].bits
            exp = packed & 0xFF
            des = (packed >> 8) & 0xFF
            addr = i.arg0
            if des == 0:
                emit(buf, O.casb, KW, i.to, addr, get_con(exp, fn))
                i0 = buf.insb[buf.curi]
                if ref_type(addr) != RTMP or fn.tmp[ref_val(addr)].slot != -1:
                    i0.arg0 = self._fixarg(addr, KL, False, fn)
            else:
                r_des = new_tmp('cas', KW, fn)
                emit(buf, O.xcasb, KW, i.to, addr, r_des)
                i0 = buf.insb[buf.curi]
                if ref_type(addr) != RTMP or fn.tmp[ref_val(addr)].slot != -1:
                    i0.arg0 = self._fixarg(addr, KL, False, fn)
                emit(buf, O.copy, KW, r_des, get_con((exp << 8) | des, fn), R)

            return

        if kind == SCMPXCHG:
            xop, load_op, ck, stride = ARM64_CMPXCHG_MAP[i.op]
            addr = i.arg0
            r_pair = i.arg1
            if ref_type(addr) != RTMP or fn.tmp[ref_val(addr)].slot != -1:
                r_addr = new_tmp('cas', KL, fn)
            else:
                r_addr = addr
            if ref_type(r_pair) != RTMP or fn.tmp[ref_val(r_pair)].slot != -1:
                r_p0 = new_tmp('casp', KL, fn)
            else:
                r_p0 = r_pair
            r_p1 = new_tmp('casp', KL, fn)
            r_des = new_tmp('cas', ck, fn)

            emit(buf, O.copy, ck, i.to, TMP(R0), R)
            emit(buf, xop, ck, R, r_addr, r_des)
            emit(buf, load_op, ck, TMP(R0), r_p0, R)
            emit(buf, load_op, ck, r_des, r_p1, R)
            emit(buf, O.add, KL, r_p1, r_p0, get_con(stride, fn))
            if r_p0 != r_pair:
                emit(buf, O.copy, KL, r_p0, r_pair, R)
                i_cp = buf.insb[buf.curi]
                i_cp.arg0 = self._fixarg(r_pair, KL, False, fn)
            if r_addr != addr:
                emit(buf, O.copy, KL, r_addr, addr, R)
                i_ca = buf.insb[buf.curi]
                i_ca.arg0 = self._fixarg(addr, KL, False, fn)
            return

        if kind == SROT:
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
                    kind = SEMIT

            if kind == SROT and i.op == O.rotl:
                rneg = new_tmp('rot', KW, fn)
                i.op = O.rotr
                i.arg1 = rneg
                curi = buf.curi - 1
                if -curi > len(buf.insb):
                    buf.grow(-curi)
                buf.curi = curi
                buf.insb[curi] = i
                i.arg0 = self._fixarg(i.arg0, k, False, fn)
                self._sel(Ins(O.neg, KW, rneg, r1, R), fn, b, -1)
                return

        if kind == SPOPCNT:
            # Portable ARMv8.0-A branchless multiply-SWAR popcount (bitmasks encode as single logical immediates).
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
                self._sel(sub, fn, b, -1)
            return

        if kind == SNOP:
            return
        if not self._target.lse and O.xaddb <= i.op <= O.xaddl and req(i.to, R):
            # ARM64 LL/SC xadd needs a scratch destination register disjoint from val and addr.
            i.to = new_tmp('rmw', KL if i.op == O.xaddl else KW, fn)
        curi = buf.curi - 1
        if -curi > len(buf.insb):
            buf.grow(-curi)
        buf.curi = curi
        buf.insb[curi] = i
        if kind == SCALL and self._callable(i.arg0, fn):
            return
        # (_fixarg leaves a temporary that names no fast local as it is: most arguments)
        tmp = fn.tmp
        k = i.cls
        imm = k in (KW, KL) and (ik := IMMKIND[i.op]) != IMM_NONE and self._selimm(i, ik, fn)
        acls = optab[i.op].argcls
        r = i.arg0
        rt = ref_type(r)
        rv = ref_val(r)
        if (is_load(i.op) or i.op == O.vload) and rt == RTMP and rv >= TMP0 and tmp[rv].slot != -1:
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

        if imm or is_vshift(i.op):
            return
        r = i.arg1
        rt = ref_type(r)
        rv = ref_val(r)
        if (is_store(i.op) or i.op == O.vstore) and rt == RTMP and rv >= TMP0 and tmp[rv].slot != -1:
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
                    emit(self._buf, O.xtest, tk, R, a0, get_con(mask, fn))
                    b.jmp.type = J.jfieq if want_zero else J.jfine
                    nopify(di)
                    return True

            return False

        if ref_type(a1) == RTMP and ref_val(a1) >= TMP0 and fn.tmp[ref_val(a1)].slot == -1 and di.cls == k:
            emit(self._buf, O.xtest, k, R, a0, a1)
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
            jt_id = self._next_jt
            self._next_jt += 1
            b.jmp.bit = jt_id
            idx64 = new_tmp('jti', KL, fn)
            base = new_tmp('jtb', KL, fn)
            off = new_tmp('jto', KL, fn)
            tgt = new_tmp('jtt', KL, fn)
            m = Addr(offset=Con(type=CBITS, bits=0), base=base, index=idx64, scale=4)
            fn.mem.append(m)
            mref = MEM(len(fn.mem) - 1)
            b.jmp.arg = tgt
            # Emitted in reverse order because `isel` walks backwards into `buf.insb`.
            emit(self._buf, O.add, KL, tgt, off, base)
            emit(self._buf, O.loadsw, KL, off, mref, R)
            emit(self._buf, O.jtaddr, KL, base, INT(jt_id), R)
            emit(self._buf, O.extuw, KL, idx64, r, R)
            i_ext = self._buf.insb[self._buf.curi]
            if ref_type(r) != RTMP or fn.tmp[ref_val(r)].slot != -1:
                i_ext.arg0 = self._fixarg(r, KW, False, fn)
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
                if cc in (CIEQ, CINE) and ck in (KW, KL) and (x := zerocmp(ir.arg0, ir.arg1, ck, fn)) is not None:
                    if self._try_sel_and_branch(b, x, ck, cc == CIEQ, ir_idx, fn):
                        nopify(ir)
                        return False

                    # (not in qbe) whether an integer is zero is a branch's own test - cbz, cbnz: no compare, no flags
                    b.jmp.type = JZERO[ck][cc]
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
                if c2 in (CIEQ, CINE) and ck in (KW, KL) and (x := zerocmp(a0, a1, ck, fn)) is not None:
                    if (ta_res := find_and_test(b, x, ck, ir_idx, fn)) is not None:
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
                if (ta_res := find_and_test(b, r, KW, isel0, fn)) is not None:
                    and_def, test_k, test_a0, test_a1 = ta_res
                    cc = CINE
                    mode = 2
                    nopify(and_def)

        swapped = mode == 1 and kbase(cmp_k) == 0 and rtype(cmp_a0) == RCON
        if swapped:
            cc = cmpop(cc)

        # Emit xsels first (at the bottom of the reverse buffer), then the compare/test immediately above them,
        # then any materializations for xsel operands above the compare/test so NZCV stays untouched and adjacent.
        buf = self._buf
        xsels: list[Ins] = []
        isel1 = idx
        while isel0 < isel1:
            ins1 = b.ins[isel1]
            ins1.op = OXSEL + cc
            curi = buf.curi - 1
            if -curi > len(buf.insb):
                buf.grow(-curi)
            buf.curi = curi
            buf.insb[curi] = ins1
            xsels.append(ins1)
            isel1 -= 1

        if mode == 2:
            emit(buf, O.xtest, test_k, R, test_a0, test_a1)
        else:
            check(self._selcmp(cmp_a0, cmp_a1, cmp_k, fn) == swapped)

        tmp = fn.tmp
        for ins1 in xsels:
            k = ins1.cls
            a0 = ins1.arg0
            if is_zero_const(a0, k, fn):
                ins1.arg0 = CON_Z
            elif ref_type(a0) != RTMP or tmp[ref_val(a0)].slot != -1:
                ins1.arg0 = self._fixarg(a0, k, False, fn)
            a1 = ins1.arg1
            if is_zero_const(a1, k, fn):
                ins1.arg1 = CON_Z
            elif ref_type(a1) != RTMP or tmp[ref_val(a1)].slot != -1:
                ins1.arg1 = self._fixarg(a1, k, False, fn)

        nopify(b.ins[isel0])
        return isel0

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
                        err(f'invalid alloc size {sz}')
                    sz = (sz + n - 1) & -n
                    sz //= 4
                    fn.tmp[ref_val(i.to)].slot = fn.slot
                    fn.slot += sz
                    nopify(i)

            al += 1
            n *= 2

        seladdr(fn)

        buf = self._buf
        sel = self._sel
        abort = self._check_abort
        blk_i = 0
        cfg_changed = False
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
            b_walk.ins = buf.get_ins()
            b_walk = b_walk.link

        if self._dumper is not None and self._dumper.flags.isel:
            self._dumper.print_fn(fn, '\n> After instruction selection:\n')
        return cfg_changed


def arm64_isel(
        fn: Fn,
        buf: InsBuf,
        target: Target,
        strings: StringTable,
        emit_state: EmitState,
        options: CompileOptions = DEFAULT_OPTIONS,
        dumper: IrDumper | None = None,
        check_abort: ta.Callable[[], None] | None = None,
) -> bool:
    return _Arm64Isel(
        buf,
        target,
        strings,
        emit_state,
        options=options,
        dumper=dumper,
        check_abort=check_abort,
    ).arm64_isel(fn)
