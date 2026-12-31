"""rv64 assembly emission - the translation of qbe's ``rv64/emit.c``."""
import typing as ta

from ...emit.text import branch_targets
from ...emit.text import elf_emitfnfin
from ...emit.text import emitdbgloc
from ...emit.text import emitfnlnk
from ...ir.bits import bit
from ...ir.check import check
from ...ir.check import die
from ...ir.emitstate import EmitKey
from ...ir.emitstate import EmitState
from ...ir.ops import NOP
from ...ir.ops import J
from ...ir.ops import O
from ...ir.ops import is_load
from ...ir.ops import is_store
from ...ir.ops import optab
from ...ir.options import DEFAULT_OPTIONS
from ...ir.options import CompileOptions
from ...ir.options import StackMapSink
from ...ir.strings import StringTable
from ...ir.types import CADDR
from ...ir.types import CBITS
from ...ir.types import KD
from ...ir.types import KL
from ...ir.types import KS
from ...ir.types import KW
from ...ir.types import RCON
from ...ir.types import RSLOT
from ...ir.types import RTMP
from ...ir.types import SEXT
from ...ir.types import SEXTTHR
from ...ir.types import SGLO
from ...ir.types import STHR
from ...ir.types import TMP
from ...ir.types import Blk
from ...ir.types import Con
from ...ir.types import Fn
from ...ir.types import Ins
from ...ir.types import R
from ...ir.types import Ref
from ...ir.types import Target
from ...ir.types import is_reg
from ...ir.types import kbase
from ...ir.types import kwide
from ...ir.types import ref_val
from ...ir.types import req
from ...ir.types import rsval
from ...ir.types import rtype
from .types import A0
from .types import A7
from .types import FA0
from .types import FP
from .types import FS0
from .types import FT0
from .types import FT11
from .types import GP
from .types import RA
from .types import S1
from .types import SP
from .types import T0
from .types import T6
from .types import TP


##


_KI = -1  # matches Kw and Kl
_KA = -2  # matches all classes


def _build_omap() -> tuple[tuple[int, int, str], ...]:
    return (
        (O.add, _KI, 'add%k %=, %0, %1'),
        (O.add, _KA, 'fadd.%k %=, %0, %1'),
        (O.sub, _KI, 'sub%k %=, %0, %1'),
        (O.sub, _KA, 'fsub.%k %=, %0, %1'),
        (O.neg, _KI, 'neg%k %=, %0'),
        (O.neg, _KA, 'fneg.%k %=, %0'),
        (O.div, _KI, 'div%k %=, %0, %1'),
        (O.div, _KA, 'fdiv.%k %=, %0, %1'),
        (O.rem, _KI, 'rem%k %=, %0, %1'),
        (O.rem, KL, 'rem %=, %0, %1'),
        (O.udiv, _KI, 'divu%k %=, %0, %1'),
        (O.urem, _KI, 'remu%k %=, %0, %1'),
        (O.mul, _KI, 'mul%k %=, %0, %1'),
        (O.mul, _KA, 'fmul.%k %=, %0, %1'),
        (O.and_, _KI, 'and %=, %0, %1'),
        (O.or_, _KI, 'or %=, %0, %1'),
        (O.xor, _KI, 'xor %=, %0, %1'),
        (O.sar, _KI, 'sra%k %=, %0, %1'),
        (O.shr, _KI, 'srl%k %=, %0, %1'),
        (O.shl, _KI, 'sll%k %=, %0, %1'),
        (O.csltl, _KI, 'slt %=, %0, %1'),
        (O.cultl, _KI, 'sltu %=, %0, %1'),
        (O.ceqs, _KI, 'feq.s %=, %0, %1'),
        (O.cges, _KI, 'fge.s %=, %0, %1'),
        (O.cgts, _KI, 'fgt.s %=, %0, %1'),
        (O.cles, _KI, 'fle.s %=, %0, %1'),
        (O.clts, _KI, 'flt.s %=, %0, %1'),
        (O.ceqd, _KI, 'feq.d %=, %0, %1'),
        (O.cged, _KI, 'fge.d %=, %0, %1'),
        (O.cgtd, _KI, 'fgt.d %=, %0, %1'),
        (O.cled, _KI, 'fle.d %=, %0, %1'),
        (O.cltd, _KI, 'flt.d %=, %0, %1'),
        (O.storeb, KW, 'sb %0, %M1'),
        (O.storeh, KW, 'sh %0, %M1'),
        (O.storew, KW, 'sw %0, %M1'),
        (O.storel, _KI, 'sd %0, %M1'),
        (O.stores, KW, 'fsw %0, %M1'),
        (O.stored, KW, 'fsd %0, %M1'),
        (O.loadsb, _KI, 'lb %=, %M0'),
        (O.loadub, _KI, 'lbu %=, %M0'),
        (O.loadsh, _KI, 'lh %=, %M0'),
        (O.loaduh, _KI, 'lhu %=, %M0'),
        (O.loadsw, _KI, 'lw %=, %M0'),
        # riscv64 always sign-extends 32-bit values stored in 64-bit registers
        (O.loaduw, KW, 'lw %=, %M0'),
        (O.loaduw, KL, 'lwu %=, %M0'),
        (O.load, KW, 'lw %=, %M0'),
        (O.load, KL, 'ld %=, %M0'),
        (O.load, KS, 'flw %=, %M0'),
        (O.load, KD, 'fld %=, %M0'),
        (O.extsb, _KI, 'sext.b %=, %0'),
        (O.extub, _KI, 'zext.b %=, %0'),
        (O.extsh, _KI, 'sext.h %=, %0'),
        (O.extuh, _KI, 'zext.h %=, %0'),
        (O.extsw, KL, 'sext.w %=, %0'),
        (O.extuw, KL, 'zext.w %=, %0'),
        (O.truncd, KS, 'fcvt.s.d %=, %0'),
        (O.exts, KD, 'fcvt.d.s %=, %0'),
        (O.sqrtd, KD, 'fsqrt.d %=, %0'),
        (O.stosi, KW, 'fcvt.w.s %=, %0, rtz'),
        (O.stosi, KL, 'fcvt.l.s %=, %0, rtz'),
        (O.stoui, KW, 'fcvt.wu.s %=, %0, rtz'),
        (O.stoui, KL, 'fcvt.lu.s %=, %0, rtz'),
        (O.dtosi, KW, 'fcvt.w.d %=, %0, rtz'),
        (O.dtosi, KL, 'fcvt.l.d %=, %0, rtz'),
        (O.dtoui, KW, 'fcvt.wu.d %=, %0, rtz'),
        (O.dtoui, KL, 'fcvt.lu.d %=, %0, rtz'),
        (O.swtof, _KA, 'fcvt.%k.w %=, %0'),
        (O.uwtof, _KA, 'fcvt.%k.wu %=, %0'),
        (O.sltof, _KA, 'fcvt.%k.l %=, %0'),
        (O.ultof, _KA, 'fcvt.%k.lu %=, %0'),
        (O.cast, KW, 'fmv.x.w %=, %0'),
        (O.cast, KL, 'fmv.x.d %=, %0'),
        (O.cast, KS, 'fmv.w.x %=, %0'),
        (O.cast, KD, 'fmv.d.x %=, %0'),
        (O.copy, _KI, 'mv %=, %0'),
        (O.copy, _KA, 'fmv.%k %=, %0'),
        (O.swap, _KI, 'mv %?, %0\n\tmv %0, %1\n\tmv %1, %?'),
        (O.swap, _KA, 'fmv.%k %?, %0\n\tfmv.%k %0, %1\n\tfmv.%k %1, %?'),
        (O.reqz, _KI, 'seqz %=, %0'),
        (O.rnez, _KI, 'snez %=, %0'),
        (O.call, KW, 'jalr %0'),
        (NOP, 0, ''),
    )


def _build_formats() -> ta.Mapping[tuple[int, int], str]:
    # Preserve the first matching row, including integer rows preceding a catch-all.
    formats: dict[tuple[int, int], str] = {}
    for op, cls, fmt in _build_omap():
        if op == NOP:
            break
        for k in (KW, KL, KS, KD):
            if cls in (k, _KA) or (cls == _KI and kbase(k) == 0):
                formats.setdefault((int(op), k), fmt)
    return frozendict(formats)


_OMAP_FORMATS = _build_formats()


def _build_rname() -> ta.Mapping[int, str]:
    rn = {
        FP: 'fp',
        SP: 'sp',
        GP: 'gp',
        TP: 'tp',
        RA: 'ra',
        T6: 't6',
        FT11: 'ft11',
    }
    for n in range(6):
        rn[T0 + n] = f't{n}'
    for n in range(8):
        rn[A0 + n] = f'a{n}'
    for n in range(11):
        rn[S1 + n] = f's{n + 1}'
    for n in range(11):
        rn[FT0 + n] = f'ft{n}'
    for n in range(8):
        rn[FA0 + n] = f'fa{n}'
    for n in range(12):
        rn[FS0 + n] = f'fs{n}'
    return frozendict(rn)


_RNAME = _build_rname()


class _Rv64Emitfn:
    def __init__(
            self,
            target: Target,
            strings: StringTable,
            emit_state: EmitState,
    ) -> None:
        super().__init__()

        self._target = target
        self._strings = strings
        self._emit_state = emit_state

    def _slot(self, r: Ref, fn: Fn) -> int:
        s = rsval(r)
        check(s <= fn.slot)
        if s < 0:
            return 8 * -s
        return -4 * (fn.slot - s)

    def _emitaddr(self, c: Con, f: ta.TextIO) -> None:
        check((c.sym.type & ~SEXT) == SGLO)
        f.write(self._strings.str_(c.sym.id))
        if c.bits:
            # qbe e786f06 - TODO upstream: fix isel to ensure no offset for SGlo
            if c.sym.type & SEXT:
                die('extern with offset is not supported')
            f.write(f'+{c.bits}')

    def _emitf(self, s: str, i: Ins, fn: Fn, f: ta.TextIO) -> None:
        clschr = ('w', 'l', 's', 'd')

        f.write('\t')
        pc = 0
        while True:
            k = i.cls
            while pc < len(s) and s[pc] != '%':
                f.write(s[pc])
                pc += 1

            if pc >= len(s):
                f.write('\n')
                return

            pc += 1  # skip '%'
            c = s[pc]
            pc += 1
            if c == '?':
                if kbase(k) == 0:
                    f.write('t6')
                else:
                    f.write('ft11')

            elif c == 'k':
                if i.cls != KL:
                    f.write(clschr[i.cls])

            elif c in ('=', '0'):
                r = i.to if c == '=' else i.arg0
                check(is_reg(r))
                f.write(_RNAME[ref_val(r)])

            elif c == '1':
                r = i.arg1
                rt = rtype(r)
                if rt == RTMP:
                    check(is_reg(r))
                    f.write(_RNAME[ref_val(r)])

                elif rt == RCON:
                    pcn = fn.con[ref_val(r)]
                    check(pcn.type == CBITS)
                    check(-2048 <= pcn.bits < 2048)
                    f.write(str(pcn.bits))

                else:
                    die('invalid second argument')

            elif c == 'M':
                c = s[pc]
                pc += 1
                check(c in ('0', '1'))
                r = i.arg0 if c == '0' else i.arg1
                rt = rtype(r)
                if rt == RTMP:
                    f.write(f'0({_RNAME[ref_val(r)]})')

                elif rt == RCON:
                    pcn = fn.con[ref_val(r)]
                    check(pcn.type == CADDR)
                    self._emitaddr(pcn, f)
                    if is_store(i.op) or (is_load(i.op) and kbase(i.cls) == 1):
                        # store (and float load) pseudo-instructions need a temporary register in which to load
                        # the address
                        f.write(', t6')

                elif rt == RSLOT:
                    offset = self._slot(r, fn)
                    check(-2048 <= offset <= 2047)
                    f.write(f'{offset}(fp)')

                else:
                    die('invalid address argument')

            else:
                die('invalid escape')

    def _loadaddr(self, c: Con, rn: str, f: ta.TextIO) -> None:
        if c.sym.type in (SGLO, SEXT):
            # qbe e786f06: pc-relative for both - lla (auipc + addi) for a global, lga (auipc + ld from the GOT) for an
            # extern - so PIE links work
            f.write(f'\t{"lga" if c.sym.type == SEXT else "lla"} {rn}, ')
            self._emitaddr(c, f)
            f.write('\n')

        elif c.sym.type == STHR:
            off = f'+{c.bits}' if c.bits else ''
            f.write(f'\tlui {rn}, %tprel_hi({self._strings.str_(c.sym.id)}){off}\n')
            f.write(f'\tadd {rn}, {rn}, tp, %tprel_add({self._strings.str_(c.sym.id)}){off}\n')
            f.write(f'\taddi {rn}, {rn}, %tprel_lo({self._strings.str_(c.sym.id)}){off}\n')

        elif c.sym.type == SEXTTHR:
            die('extern thread unavailable on rv64')

        else:
            die('unreachable')

    def _loadcon(self, c: Con, r: int, k: int, f: ta.TextIO) -> None:
        rn = _RNAME[r]
        if c.type == CADDR:
            self._loadaddr(c, rn, f)

        elif c.type == CBITS:
            n = c.bits
            if not kwide(k):
                n = ((n & 0xFFFFFFFF) ^ 0x80000000) - 0x80000000
            f.write(f'\tli {rn}, {n}\n')

        else:
            die('invalid constant')

    def _fixmem(self, i: Ins, n: int, fn: Fn, f: ta.TextIO) -> Ins:
        r = i.arg0 if n == 0 else i.arg1
        if rtype(r) == RCON:
            c = fn.con[ref_val(r)]
            if c.type != CADDR or c.sym.type == SGLO:
                return i
            self._loadcon(c, T6, KL, f)
        elif rtype(r) == RSLOT:
            s = self._slot(r, fn)
            if -2048 <= s < 2048:
                return i
            f.write(f'\tli t6, {s}\n')
            f.write('\tadd t6, fp, t6\n')
        else:
            return i

        if n == 0:
            return Ins(i.op, i.cls, i.to, TMP(T6), i.arg1)
        return Ins(i.op, i.cls, i.to, i.arg0, TMP(T6))

    def _copy_to_slot(self, i: Ins, fn: Fn, f: ta.TextIO) -> None:
        src = i.arg0
        k = i.cls
        if rtype(src) == RSLOT:
            # A parallel move can have both ends spilled. Use the reserved FP scratch for the
            # raw bits, leaving t6 available to form either address outside the 12-bit range.
            k = KD if kwide(k) else KS
            self._emitins(Ins(O.load, k, TMP(FT11), src), fn, f)
            src = TMP(FT11)
        elif rtype(src) == RCON:
            self._loadcon(fn.con[ref_val(src)], T6, k, f)
            src = TMP(T6)
            if kbase(k) or not -2048 <= self._slot(i.to, fn) < 2048:
                k = KD if kwide(k) else KS
                self._emitins_table(Ins(O.cast, k, TMP(FT11), src), fn, f)
                src = TMP(FT11)
        check(is_reg(src))
        self._emitins(Ins(O.storew + k, KW, R, src, i.to), fn, f)

    def _emitins(self, i: Ins, fn: Fn, f: ta.TextIO) -> None:
        if i.op == O.copy:
            if req(i.to, i.arg0):
                return

            if rtype(i.to) == RSLOT:
                self._copy_to_slot(i, fn, f)
                return

            check(is_reg(i.to))
            rt0 = rtype(i.arg0)
            if rt0 == RCON:
                self._loadcon(fn.con[ref_val(i.arg0)], ref_val(i.to), i.cls, f)
                return

            if rt0 == RSLOT:
                i = Ins(O.load, i.cls, i.to, i.arg0)
                i = self._fixmem(i, 0, fn, f)
                self._emitins_table(i, fn, f)
                return

            check(is_reg(i.arg0))
            self._emitins_table(i, fn, f)
            return

        if i.op == O.nop:
            return

        if i.op == O.addr:
            check(rtype(i.arg0) == RSLOT)
            rn = _RNAME[ref_val(i.to)]
            s = self._slot(i.arg0, fn)
            if -2048 <= s < 2048:
                f.write(f'\tadd {rn}, fp, {s}\n')
            else:
                f.write(f'\tli {rn}, {s}\n\tadd {rn}, fp, {rn}\n')

            return

        if i.op == O.call:
            rt = rtype(i.arg0)
            if rt == RCON:
                con = fn.con[ref_val(i.arg0)]
                if con.type != CADDR or (con.sym.type & STHR) or con.bits:
                    die('invalid call argument')
                f.write(f'\tcall {self._strings.str_(con.sym.id)}\n')

            elif rt == RTMP:
                self._emitf('jalr %0', i, fn, f)

            else:
                die('invalid call argument')

            return

        if i.op == O.salloc:
            self._emitf('sub sp, sp, %0', i, fn, f)
            if not req(i.to, R):
                self._emitf('mv %=, sp', i, fn, f)
            return

        if i.op == O.dbgloc:
            emitdbgloc(self._emit_state, ref_val(i.arg0), ref_val(i.arg1), f)
            return

        if is_load(i.op):
            i = self._fixmem(i, 0, fn, f)

        elif is_store(i.op):
            i = self._fixmem(i, 1, fn, f)

        self._emitins_table(i, fn, f)

    def _emitins_table(self, i: Ins, fn: Fn, f: ta.TextIO) -> None:
        fmt = _OMAP_FORMATS.get((i.op, i.cls))
        if fmt is None:
            die(f'no match for {optab[i.op].name}({"wlsd"[i.cls]})')
        self._emitf(fmt, i, fn, f)

    # Stack-frame layout:
    #
    #   +=============+
    #   | varargs     |
    #   |  save area  |
    #   +-------------+
    #   |  saved ra   |
    #   |  saved fp   |
    #   +-------------+ <- fp
    #   |    ...      |
    #   | spill slots |
    #   |    ...      |
    #   +-------------+
    #   |    ...      |
    #   |   locals    |
    #   |    ...      |
    #   +-------------+
    #   |   padding   |
    #   +-------------+
    #   | callee-save |
    #   |  registers  |
    #   +=============+

    class _id0(EmitKey[int]):  # noqa
        _default = 0

    def rv64_emitfn(self, fn: Fn, f: ta.TextIO) -> None:  # noqa: C901
        from .targ import RV64_RCLOB

        emitfnlnk(self._target, fn.name, fn.lnk, f)

        if fn.vararg:
            # TODO: only need space for registers unused by named arguments
            f.write('\tadd sp, sp, -64\n')
            for r in range(A0, A7 + 1):
                f.write(f'\tsd {_RNAME[r]}, {8 * (r - A0)}(sp)\n')

        f.write('\tsd fp, -16(sp)\n')
        f.write('\tsd ra, -8(sp)\n')
        f.write('\tadd fp, sp, -16\n')

        frame = (16 + 4 * fn.slot + 15) & ~15
        for r in RV64_RCLOB:
            if fn.reg & bit(r):
                frame += 8

        frame = (frame + 15) & ~15

        if frame <= 2048:
            f.write(f'\tadd sp, sp, -{frame}\n')
        else:
            f.write(f'\tli t6, {frame}\n\tsub sp, sp, t6\n')

        off = 0
        for r in RV64_RCLOB:
            if fn.reg & bit(r):
                f.write(f'\t{"sd" if r < FT0 else "fsd"} {_RNAME[r]}, {off}(sp)\n')
                off += 8

        lbl = False
        b: Blk | None = fn.start
        while b is not None:
            if lbl or b.npred > 1:
                f.write(f'.L{self._emit_state[self._id0] + b.id}:\n')
            if b.comments:
                for note in b.comments:
                    f.write(f'\t# {note}\n')
            for i in b.ins:
                self._emitins(i, fn, f)
            lbl = True
            jt = b.jmp.type
            if jt == J.hlt:
                f.write('\tebreak\n')

            elif jt == J.ret0:
                if fn.dynalloc:
                    if frame - 16 <= 2048:
                        f.write(f'\tadd sp, fp, -{frame - 16}\n')
                    else:
                        f.write(f'\tli t6, {frame - 16}\n\tsub sp, fp, t6\n')

                off = 0
                for r in RV64_RCLOB:
                    if fn.reg & bit(r):
                        f.write(f'\t{"ld" if r < FT0 else "fld"} {_RNAME[r]}, {off}(sp)\n')
                        off += 8

                f.write(f'\tadd sp, fp, {16 + int(fn.vararg) * 64}\n\tld ra, 8(fp)\n\tld fp, 0(fp)\n\tret\n')

            elif jt == J.jmp:
                if b.s1 is not b.link:
                    f.write(f'\tj .L{self._emit_state[self._id0] + self._bid(b.s1)}\n')
                else:
                    lbl = False

            elif jt == J.jnz:
                n, target, other = branch_targets(b)
                arg = b.jmp.arg
                if rtype(arg) == RSLOT:
                    self._emitins(Ins(O.load, KW, TMP(T6), arg), fn, f)
                    arg = TMP(T6)

                check(is_reg(arg))
                f.write(
                    f'\tb{"eq" if n else "ne"}z '
                    f'{_RNAME[ref_val(arg)]}, .L{self._emit_state[self._id0] + self._bid(target)}\n',
                )
                if other is not b.link:
                    f.write(f'\tj .L{self._emit_state[self._id0] + self._bid(other)}\n')
                else:
                    lbl = False

            else:
                die(f'unhandled jump {jt}')

            b = b.link

        self._emit_state[self._id0] += fn.nblk
        elf_emitfnfin(fn.name, f)

    def _bid(self, b: Blk | None) -> int:
        check(b is not None)
        return b.id  # type: ignore[union-attr]


def rv64_emitfn(
        fn: Fn,
        target: Target,
        strings: StringTable,
        emit_state: EmitState,
        f: ta.TextIO,
        options: CompileOptions = DEFAULT_OPTIONS,
        stackmap_sink: StackMapSink | None = None,
) -> None:
    del options, stackmap_sink
    _Rv64Emitfn(target, strings, emit_state).rv64_emitfn(fn, f)
