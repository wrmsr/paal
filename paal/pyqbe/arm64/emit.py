"""
arm64 assembly emission — the translation of qbe's ``arm64/emit.c``.

The ``_emitf`` interpreter turns the first space of each format into a tab (qbe's column convention), handles the
%W/%L/%S/%D class overrides and the %? scratch register (ip1 / v31), and prints arm64 immediates with the lsl-12
form. Frame layout per the diagram in the C source.
"""
import typing as ta

from ..bits import MASK32
from ..bits import MASK64
from ..bits import bit
from ..check import check
from ..check import die
from ..emit import elf_emitfnfin
from ..emit import emitdbgloc
from ..emit import emitfnlnk
from ..ops import JJF
from ..ops import NOP
from ..ops import OFLAG
from ..ops import J
from ..ops import O
from ..ops import is_load
from ..ops import is_store
from ..ops import optab
from ..types import CADDR
from ..types import CBITS
from ..types import CFEQ
from ..types import CFGE
from ..types import CFGT
from ..types import CFLE
from ..types import CFLT
from ..types import CFNE
from ..types import CFO
from ..types import CFUO
from ..types import CIEQ
from ..types import CINE
from ..types import CISGE
from ..types import CISGT
from ..types import CISLE
from ..types import CISLT
from ..types import CIUGE
from ..types import CIUGT
from ..types import CIULE
from ..types import CIULT
from ..types import KD
from ..types import KL
from ..types import KS
from ..types import KW
from ..types import KX
from ..types import NCMP
from ..types import NCMPI
from ..types import RCON
from ..types import RMEM
from ..types import RSLOT
from ..types import RTMP
from ..types import SEXT
from ..types import SEXTTHR
from ..types import SGLO
from ..types import SLOT
from ..types import STHR
from ..types import TMP
from ..types import Addr
from ..types import Blk
from ..types import Con
from ..types import Fn
from ..types import Ins
from ..types import R
from ..types import Ref
from ..types import is_reg
from ..types import kbase
from ..types import kwide
from ..types import req
from ..types import rsval
from ..types import rtype
from ..util import Context
from ..util import ContextKey
from ..util import str_
from .isel import arm64_logimm
from .types import IP1
from .types import LR
from .types import R0
from .types import R18
from .types import SP
from .types import V0
from .types import V30


##


class _E:
    __slots__ = ('f', 'fn', 'frame', 'padding')

    def __init__(self, f: ta.TextIO, fn: Fn) -> None:
        super().__init__()

        self.f = f
        self.fn = fn
        self.frame = 0
        self.padding = 0


_CMP: ta.Sequence[tuple[int, str, str]] = (
    (CIEQ, 'eq', 'ne'),
    (CINE, 'ne', 'eq'),
    (CISGE, 'ge', 'lt'),
    (CISGT, 'gt', 'le'),
    (CISLE, 'le', 'gt'),
    (CISLT, 'lt', 'ge'),
    (CIUGE, 'cs', 'cc'),
    (CIUGT, 'hi', 'ls'),
    (CIULE, 'ls', 'hi'),
    (CIULT, 'cc', 'cs'),
    (NCMPI + CFEQ, 'eq', 'ne'),
    (NCMPI + CFGE, 'ge', 'lt'),
    (NCMPI + CFGT, 'gt', 'le'),
    (NCMPI + CFLE, 'ls', 'hi'),
    (NCMPI + CFLT, 'mi', 'pl'),
    (NCMPI + CFNE, 'ne', 'eq'),
    (NCMPI + CFO, 'vc', 'vs'),
    (NCMPI + CFUO, 'vs', 'vc'),
)

# the instructions whose constant second argument is a bitmask immediate (isel's _IMM_LOGICAL), not an arithmetic one
LOGICAL_OPS: ta.AbstractSet[int] = frozenset([O.and_, O.or_, O.xor])

# jnz and its kin (ops.J), which arm64 selection leaves where a branch tests a register itself: the branch taken to s1
# when the test holds, the one taken to s2 when it does not, and the class the register is tested in
JZERO: ta.Mapping[int, tuple[tuple[str, str], int]] = {
    J.jnz: (('cbnz', 'cbz'), KW),
    J.jz: (('cbz', 'cbnz'), KW),
    J.jnzl: (('cbnz', 'cbz'), KL),
    J.jzl: (('cbz', 'cbnz'), KL),
}

_KI = -1  # matches Kw and Kl
_KA = -2  # matches all classes


def _build_omap() -> tuple[tuple[int, int, str], ...]:
    omap: list[tuple[int, int, str]] = [
        (O.add, _KI, 'add %=, %0, %1'),
        (O.add, _KA, 'fadd %=, %0, %1'),
        (O.sub, _KI, 'sub %=, %0, %1'),
        (O.sub, _KA, 'fsub %=, %0, %1'),
        (O.neg, _KI, 'neg %=, %0'),
        (O.neg, _KA, 'fneg %=, %0'),
        (O.and_, _KI, 'and %=, %0, %1'),
        (O.or_, _KI, 'orr %=, %0, %1'),
        (O.xor, _KI, 'eor %=, %0, %1'),
        (O.sar, _KI, 'asr %=, %0, %1'),
        (O.shr, _KI, 'lsr %=, %0, %1'),
        (O.shl, _KI, 'lsl %=, %0, %1'),
        (O.mul, _KI, 'mul %=, %0, %1'),
        (O.mul, _KA, 'fmul %=, %0, %1'),
        (O.div, _KI, 'sdiv %=, %0, %1'),
        (O.div, _KA, 'fdiv %=, %0, %1'),
        (O.udiv, _KI, 'udiv %=, %0, %1'),
        (O.rem, _KI, 'sdiv %?, %0, %1\n\tmsub\t%=, %?, %1, %0'),
        (O.urem, _KI, 'udiv %?, %0, %1\n\tmsub\t%=, %?, %1, %0'),
        (O.copy, _KI, 'mov %=, %0'),
        (O.copy, _KA, 'fmov %=, %0'),
        (O.swap, _KI, 'mov %?, %0\n\tmov\t%0, %1\n\tmov\t%1, %?'),
        (O.swap, _KA, 'fmov %?, %0\n\tfmov\t%0, %1\n\tfmov\t%1, %?'),
        (O.storeb, KW, 'strb %W0, %M1'),
        (O.storeh, KW, 'strh %W0, %M1'),
        (O.storew, KW, 'str %W0, %M1'),
        (O.storel, KW, 'str %L0, %M1'),
        (O.stores, KW, 'str %S0, %M1'),
        (O.stored, KW, 'str %D0, %M1'),
        (O.loadsb, _KI, 'ldrsb %=, %M0'),
        (O.loadub, _KI, 'ldrb %W=, %M0'),
        (O.loadsh, _KI, 'ldrsh %=, %M0'),
        (O.loaduh, _KI, 'ldrh %W=, %M0'),
        (O.loadsw, KW, 'ldr %=, %M0'),
        (O.loadsw, KL, 'ldrsw %=, %M0'),
        (O.loaduw, _KI, 'ldr %W=, %M0'),
        (O.load, _KA, 'ldr %=, %M0'),
        (O.extsb, _KI, 'sxtb %=, %W0'),
        (O.extub, _KI, 'uxtb %W=, %W0'),
        (O.extsh, _KI, 'sxth %=, %W0'),
        (O.extuh, _KI, 'uxth %W=, %W0'),
        (O.extsw, _KI, 'sxtw %L=, %W0'),
        (O.extuw, _KI, 'mov %W=, %W0'),
        (O.exts, KD, 'fcvt %=, %S0'),
        (O.truncd, KS, 'fcvt %=, %D0'),
        (O.cast, KW, 'fmov %=, %S0'),
        (O.cast, KL, 'fmov %=, %D0'),
        (O.cast, KS, 'fmov %=, %W0'),
        (O.cast, KD, 'fmov %=, %L0'),
        (O.stosi, _KA, 'fcvtzs %=, %S0'),
        (O.stoui, _KA, 'fcvtzu %=, %S0'),
        (O.dtosi, _KA, 'fcvtzs %=, %D0'),
        (O.dtoui, _KA, 'fcvtzu %=, %D0'),
        (O.swtof, _KA, 'scvtf %=, %W0'),
        (O.uwtof, _KA, 'ucvtf %=, %W0'),
        (O.sltof, _KA, 'scvtf %=, %L0'),
        (O.ultof, _KA, 'ucvtf %=, %L0'),
        (O.call, KW, 'blr %L0'),
        (O.acmp, _KI, 'cmp %0, %1'),
        (O.acmn, _KI, 'cmn %0, %1'),
        (O.afcmp, _KA, 'fcmpe %0, %1'),
    ]
    omap.extend((OFLAG + c, _KI, f'cset %=, {s}') for c, s, _ in _CMP)
    omap.append((NOP, 0, ''))
    return tuple(omap)


_OMAP = _build_omap()


def _omap_format(op: int, cls: int) -> str | None:
    # qbe's search of the table: the first row for the op that takes the class
    for o, c, fmt in _OMAP:
        if o == NOP:
            break
        if o == op and (c in (cls, _KA) or (c == _KI and kbase(cls) == 0)):
            return fmt
    return None


# that search's answer for every op in the table and each of the four classes
_OMAP_FORMATS: ta.Mapping[tuple[int, int], str] = {
    (op, cls): fmt
    for op in sorted({o for o, _, _ in _OMAP if o != NOP})
    for cls in (KW, KL, KS, KD)
    if (fmt := _omap_format(op, cls)) is not None
}

_V31 = 0x1FFFFFFF  # local name for V31


def mem_operand(m: Addr) -> tuple[int, int]:
    """
    Not in qbe. A load's or a store's memory operand as selection makes them (isel's _seladdr): its base register and
    its offset from it - which selection has checked against the access's size.
    """

    check(is_reg(m.base) and req(m.index, R) and m.offset.type == CBITS)
    return m.base.val, m.offset.bits


def _rname(r: int, k: int) -> str:
    if r == SP:
        check(k == KL)
        return 'sp'
    if R0 <= r <= LR:
        if k == KW:
            return f'w{r - R0}'
        if k in (KX, KL):
            return f'x{r - R0}'
        return die('invalid class')
    if V0 <= r <= V30:
        if k == KS:
            return f's{r - V0}'
        if k in (KX, KD):
            return f'd{r - V0}'
        return die('invalid class')
    if r == _V31:
        if k == KS:
            return 's31'
        if k == KD:
            return 'd31'
        return die('invalid class')
    return die('invalid register')


_CTOA: ta.Mapping[int, tuple[str, str]] = {c: (s, n) for c, s, n in _CMP}


class _Arm64Emitfn:
    def __init__(self, ctx: Context) -> None:
        super().__init__()

        self._ctx = ctx

    def _slot(self, r: Ref, e: _E) -> int:
        s = rsval(r)
        if s == -1:
            return 16 + e.frame
        if s < 0:
            if e.fn.vararg and not self._ctx.T.apple:
                return 16 + e.frame + 192 - (s + 2)
            return 16 + e.frame - (s + 2)
        return 16 + e.padding + 4 * s

    def _emitf(self, s: str, i: Ins, e: _E) -> None:
        e.f.write('\t')

        sp = False
        pc = 0
        while True:
            k = i.cls
            while pc < len(s) and s[pc] != '%':
                c = s[pc]
                if c == ' ' and not sp:
                    e.f.write('\t')
                    sp = True
                else:
                    e.f.write(c)
                pc += 1
            if pc >= len(s):
                e.f.write('\n')
                return
            pc += 1  # skip '%'
            while True:
                c = s[pc]
                pc += 1
                if c == 'W':
                    k = KW
                    continue
                if c == 'L':
                    k = KL
                    continue
                if c == 'S':
                    k = KS
                    continue
                if c == 'D':
                    k = KD
                    continue
                break
            if c == '?':
                if kbase(k) == 0:
                    e.f.write(_rname(IP1, k))
                else:
                    e.f.write(_rname(_V31, k))
            elif c in ('=', '0'):
                r = i.to if c == '=' else i.arg[0]
                check(is_reg(r) or req(r, TMP(_V31)))
                e.f.write(_rname(r.val, k))
            elif c == '1':
                r = i.arg[1]
                rt = rtype(r)
                if rt == RTMP:
                    check(is_reg(r))
                    e.f.write(_rname(r.val, k))
                elif rt == RCON:
                    pc2 = e.fn.con[r.val]
                    n = pc2.bits
                    check(pc2.type == CBITS)
                    if i.op in LOGICAL_OPS:
                        # (not in qbe) a bitmask immediate, as wide as the instruction
                        n &= MASK64 if k == KL else MASK32
                        check(arm64_logimm(n, k))
                        e.f.write(f'#{n}')
                    elif (n & ((1 << 64) - 1)) >> 24:
                        check(arm64_logimm(n, k))
                        e.f.write(f'#{n & ((1 << 64) - 1)}')
                    elif n & 0xFFF000:
                        check(not (n & ~0xFFF000))
                        e.f.write(f'#{n >> 12}, lsl #12')
                    else:
                        check(not (n & ~0xFFF))
                        e.f.write(f'#{n}')
                else:
                    die('invalid second argument')
            elif c == 'M':
                c = s[pc]
                pc += 1
                check(c in ('0', '1', '='))
                r = i.to if c == '=' else i.arg[int(c)]
                rt = rtype(r)
                if rt == RTMP:
                    check(is_reg(r))
                    e.f.write(f'[{_rname(r.val, KL)}]')
                elif rt == RSLOT:
                    e.f.write(f'[x29, {self._slot(r, e)}]')
                elif rt == RMEM:
                    base, off = mem_operand(e.fn.mem[r.val])
                    e.f.write(f'[{_rname(base, KL)}, #{off}]')
                else:
                    die('todo (arm emit): unhandled ref')
            else:
                die('invalid escape')

    def _loadaddr(self, c: Con, rn: str, e: _E) -> None:
        if c.sym.type == SGLO:
            if self._ctx.T.apple:
                s = '\tadrp\tR, S@pageO\n\tadd\tR, R, S@pageoffO\n'
            else:
                s = '\tadrp\tR, SO\n\tadd\tR, R, #:lo12:SO\n'
        elif c.sym.type in (SEXTTHR, STHR):
            if c.sym.type == SEXTTHR and not self._ctx.T.apple:
                die('extern thread unavailable on arm64')
            if self._ctx.T.apple:
                s = '\tadrp\tR, S@tlvppage\n\tldr\tR, [R, S@tlvppageoff]\n'
            else:
                s = '\tmrs\tR, tpidr_el0\n\tadd\tR, R, #:tprel_hi12:SO, lsl #12\n\tadd\tR, R, #:tprel_lo12_nc:SO\n'
        elif c.sym.type == SEXT:
            # qbe 80d745c: an extern's offset is added after the GOT load (isel splits it off), never folded in here
            check(c.bits == 0)
            if self._ctx.T.apple:
                s = '\tadrp\tR, S@gotpage\n\tldr\tR, [R, S@gotpageoff]\n'
            else:
                s = '\tadrp\tR, :got:S\n\tldr\tR, [R, #:got_lo12:S]\n'
        else:
            s = die('unreachable')

        l = str_(self._ctx, c.sym.id)
        p = '' if l.startswith('"') else self._ctx.T.assym
        for ch in s:
            if ch == 'R':
                e.f.write(rn)
            elif ch == 'S':
                e.f.write(p)
                e.f.write(l)
            elif ch == 'O':
                if c.bits:
                    # TODO, handle large offsets
                    e.f.write(f'+{c.bits}')
            else:
                e.f.write(ch)

    def _loadcon(self, c: Con, r: int, k: int, e: _E) -> None:
        w = kwide(k)
        rn = _rname(r, k)
        n = c.bits
        if c.type == CADDR:
            rn = _rname(r, KL)
            self._loadaddr(c, rn, e)
            return
        check(c.type == CBITS)
        if not w:
            n = ((n & 0xFFFFFFFF) ^ 0x80000000) - 0x80000000
        if (n | 0xFFFF) == -1 or arm64_logimm(n, k):
            e.f.write(f'\tmov\t{rn}, #{n}\n')
        else:
            e.f.write(f'\tmov\t{rn}, #{n & 0xFFFF}\n')
            sh = 16
            n >>= 16
            while n:
                if (not w and sh == 32) or sh == 64:
                    break
                e.f.write(f'\tmovk\t{rn}, #{hex(n & 0xFFFF)}, lsl #{sh}\n')
                sh += 16
                n >>= 16

    def _fixarg(self, i: Ins, n: int, sz: int, t: int, e: _E) -> bool:
        r = i.arg[n]
        if rtype(r) == RSLOT:
            s = self._slot(r, e)
            if s > sz * 4095:
                if t < 0:
                    return True
                i2 = Ins(O.addr, KL, TMP(t), [r, R])
                self._emitins(i2, e)
                i.arg[n] = TMP(t)
        return False

    def _emitins(self, i: Ins, e: _E) -> None:  # noqa: C901
        from ..load import loadsz
        from ..load import storesz

        if i.op == O.nop:
            return
        if i.op == O.copy:
            if req(i.to, i.arg[0]):
                return
            if rtype(i.to) == RSLOT:
                r = i.to
                if not is_reg(i.arg[0]):
                    i.to = TMP(IP1)
                    self._emitins(i, e)
                    i.arg[0] = i.to
                i.op = O.storew + i.cls
                i.cls = KW
                i.arg[1] = r
                self._emitins(i, e)
                return
            check(is_reg(i.to))
            rt = rtype(i.arg[0])
            if rt == RCON:
                c = e.fn.con[i.arg[0].val]
                self._loadcon(c, i.to.val, i.cls, e)
                return
            if rt == RSLOT:
                i.op = O.load
                self._emitins_table(i, e)
                return
            check(i.to.val != IP1)
            self._emitins_table(i, e)
            return
        if i.op == O.addr:
            check(rtype(i.arg[0]) == RSLOT)
            rn = _rname(i.to.val, KL)
            s = self._slot(i.arg[0], e)
            if s <= 4095:
                e.f.write(f'\tadd\t{rn}, x29, #{s}\n')
            elif s <= 65535:
                e.f.write(f'\tmov\t{rn}, #{s}\n\tadd\t{rn}, x29, {rn}\n')
            else:
                e.f.write(f'\tmov\t{rn}, #{s & 0xFFFF}\n\tmovk\t{rn}, #{s >> 16}, lsl #16\n\tadd\t{rn}, x29, {rn}\n')
            return
        if i.op == O.call and rtype(i.arg[0]) == RCON:
            c = e.fn.con[i.arg[0].val]
            if c.type != CADDR or (c.sym.type & STHR) or c.bits:
                die('invalid call argument')
            l = str_(self._ctx, c.sym.id)
            p = '' if l.startswith('"') else self._ctx.T.assym
            e.f.write(f'\tbl\t{p}{l}\n')
            return
        if i.op == O.salloc:
            self._emitf('sub sp, sp, %0', i, e)
            if not req(i.to, R):
                self._emitf('mov %=, sp', i, e)
            return
        if i.op == O.dbgloc:
            emitdbgloc(self._ctx, i.arg[0].val, i.arg[1].val, e.f)
            return
        if is_load(i.op):
            self._fixarg(i, 0, loadsz(i), IP1, e)
        if is_store(i.op):
            t = -1 if self._ctx.T.apple else R18
            if self._fixarg(i, 1, storesz(i), t, e):
                if req(i.arg[0], TMP(IP1)):
                    e.f.write(f'\tfmov\t{"ds"[i.cls == KW]}31, {"xw"[i.cls == KW]}17\n')
                    i.arg[0] = TMP(_V31)
                    i.op = O.stores + (i.cls - KW)
                self._fixarg(i, 1, storesz(i), IP1, e)
        self._emitins_table(i, e)

    def _emitins_table(self, i: Ins, e: _E) -> None:
        # most instructions are just pulled out of the table _OMAP
        fmt = _OMAP_FORMATS.get((i.op, i.cls))
        if fmt is None:
            # (not in the table - or a class that is none of the four, which the search has its own answer for)
            fmt = _omap_format(i.op, i.cls)
            if fmt is None:
                die(f'no match for {optab[i.op].name}({"wlsd"[i.cls]})')
        self._emitf(fmt, i, e)

    def _framelayout(self, e: _E) -> None:
        from .targ import ARM64_RCLOB

        o = 0
        for r in ARM64_RCLOB:
            o += 1 & (e.fn.reg >> r)
        f = e.fn.slot
        f = (f + 3) & -4
        o += o & 1
        e.padding = 4 * (f - e.fn.slot)
        e.frame = 4 * f + 8 * o

    # Stack-frame layout:
    #
    #   +=============+
    #   | varargs     |
    #   |  save area  |
    #   +-------------+
    #   | callee-save |  ^
    #   |  registers  |  |
    #   +-------------+  |
    #   |    ...      |  |
    #   | spill slots |  |
    #   |    ...      |  | e->frame
    #   +-------------+  |
    #   |    ...      |  |
    #   |   locals    |  |
    #   |    ...      |  |
    #   +-------------+  |
    #   | e->padding  |  v
    #   +-------------+
    #   |  saved x29  |
    #   |  saved x30  |
    #   +=============+ <- x29

    class _id0(ContextKey[int]):  # noqa
        _default = 0

    def arm64_emitfn(self, fn: Fn, out: ta.TextIO) -> None:  # noqa: C901
        from .targ import ARM64_RCLOB

        e = _E(out, fn)
        if self._ctx.T.apple:
            e.fn.lnk.align = 4
        emitfnlnk(self._ctx, e.fn.name, e.fn.lnk, e.f)
        e.f.write('\thint\t#34\n')
        self._framelayout(e)

        if e.fn.vararg and not self._ctx.T.apple:
            for n in range(7, -1, -1):
                e.f.write(f'\tstr\tq{n}, [sp, -16]!\n')
            for n in range(7, -1, -2):
                e.f.write(f'\tstp\tx{n - 1}, x{n}, [sp, -16]!\n')

        if e.frame + 16 <= 512:
            e.f.write(f'\tstp\tx29, x30, [sp, -{e.frame + 16}]!\n')
        elif e.frame <= 4095:
            e.f.write(f'\tsub\tsp, sp, #{e.frame}\n\tstp\tx29, x30, [sp, -16]!\n')
        elif e.frame <= 65535:
            e.f.write(f'\tmov\tx16, #{e.frame}\n\tsub\tsp, sp, x16\n\tstp\tx29, x30, [sp, -16]!\n')
        else:
            e.f.write(
                f'\tmov\tx16, #{e.frame & 0xFFFF}\n'
                f'\tmovk\tx16, #{e.frame >> 16}, lsl #16\n'
                f'\tsub\tsp, sp, x16\n'
                f'\tstp\tx29, x30, [sp, -16]!\n',
            )
        e.f.write('\tmov\tx29, sp\n')
        s = (e.frame - e.padding) // 4
        for r in ARM64_RCLOB:
            if e.fn.reg & bit(r):
                s -= 2
                i = Ins(O.stored if r >= V0 else O.storel, 0, R, [TMP(r), SLOT(s)])
                self._emitins(i, e)

        lbl = False
        b: Blk | None = e.fn.start
        while b is not None:
            if lbl or b.npred > 1:
                e.f.write(f'{self._ctx.T.asloc}{self._ctx[self._id0] + b.id}:\n')
            for note in b.comments:
                e.f.write(f'\t// {note}\n')
            for i in b.ins:
                self._emitins(i.copy(), e)
            lbl = True
            jt = b.jmp.type
            if jt == J.hlt:
                e.f.write('\tbrk\t#1000\n')
            elif jt == J.ret0:
                s = (e.frame - e.padding) // 4
                for r in ARM64_RCLOB:
                    if e.fn.reg & bit(r):
                        s -= 2
                        i = Ins(O.load, KD if r >= V0 else KL, TMP(r), [SLOT(s), R])
                        self._emitins(i, e)
                if e.fn.dynalloc:
                    e.f.write('\tmov sp, x29\n')
                o = e.frame + 16
                if e.fn.vararg and not self._ctx.T.apple:
                    o += 192
                if o <= 504:
                    e.f.write(f'\tldp\tx29, x30, [sp], {o}\n')
                elif o - 16 <= 4095:
                    e.f.write(f'\tldp\tx29, x30, [sp], 16\n\tadd\tsp, sp, #{o - 16}\n')
                elif o - 16 <= 65535:
                    e.f.write(f'\tldp\tx29, x30, [sp], 16\n\tmov\tx16, #{o - 16}\n\tadd\tsp, sp, x16\n')
                else:
                    e.f.write(
                        f'\tldp\tx29, x30, [sp], 16\n'
                        f'\tmov\tx16, #{(o - 16) & 0xFFFF}\n'
                        f'\tmovk\tx16, #{(o - 16) >> 16}, lsl #16\n'
                        f'\tadd\tsp, sp, x16\n',
                    )
                e.f.write('\tret\n')
            elif jt == J.jmp:
                if b.s1 is not b.link:
                    e.f.write(f'\tb\t{self._ctx.T.asloc}{self._ctx[self._id0] + self._bid(b.s1)}\n')
                else:
                    lbl = False
            elif jt in JZERO:
                # (not in qbe) jnz and its kin: a register tested by the branch itself
                mns, jk = JZERO[jt]
                rn = _rname(self._jzreg(b, jk, e), jk)
                if b.link is b.s2:
                    b.s1, b.s2 = b.s2, b.s1
                    n = 0
                else:
                    n = 1
                e.f.write(f'\t{mns[n]}\t{rn}, {self._ctx.T.asloc}{self._ctx[self._id0] + self._bid(b.s2)}\n')
                if b.s1 is not b.link:
                    e.f.write(f'\tb\t{self._ctx.T.asloc}{self._ctx[self._id0] + self._bid(b.s1)}\n')
                else:
                    lbl = False
            else:
                c = jt - JJF
                if c < 0 or c > NCMP:
                    die(f'unhandled jump {jt}')
                if b.link is b.s2:
                    b.s1, b.s2 = b.s2, b.s1
                    n = 0
                else:
                    n = 1
                e.f.write(f'\tb{_CTOA[c][n]}\t{self._ctx.T.asloc}{self._ctx[self._id0] + self._bid(b.s2)}\n')
                if b.s1 is not b.link:
                    e.f.write(f'\tb\t{self._ctx.T.asloc}{self._ctx[self._id0] + self._bid(b.s1)}\n')
                else:
                    lbl = False
            b = b.link
        self._ctx[self._id0] += e.fn.nblk
        if not self._ctx.T.apple:
            elf_emitfnfin(self._ctx, fn.name, out)

    def _jzreg(self, b: Blk, k: int, e: _E) -> int:
        """The register a jnz (or one of its kin) tests: its argument's - loaded into ip1 first, if it was spilled."""

        r = b.jmp.arg
        if rtype(r) == RSLOT:
            self._emitins(Ins(O.load, k, TMP(IP1), [r, R]), e)
            return IP1
        check(is_reg(r))
        return r.val

    def _bid(self, b: Blk | None) -> int:
        check(b is not None)
        return b.id  # type: ignore[union-attr]


def arm64_emitfn(ctx: Context, fn: Fn, out: ta.TextIO) -> None:  # noqa: C901
    _Arm64Emitfn(ctx).arm64_emitfn(fn, out)
