"""
arm64 assembly emission - the translation of qbe's ``arm64/emit.c``.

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
from ..emit import ColdTramp
from ..emit import branch_targets
from ..emit import elf_emitfnfin
from ..emit import emitdbgloc
from ..emit import emitfnlnk
from ..emit import plan_coldmaps
from ..emit import plan_tail_duplication
from ..load import loadsz
from ..load import storesz
from ..ops import JJF
from ..ops import NOP
from ..ops import OFLAG
from ..ops import OXSEL
from ..ops import J
from ..ops import O
from ..ops import is_load
from ..ops import is_store
from ..ops import is_xsel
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
from ..types import CON_Z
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
from ..types import ref_type
from ..types import ref_val
from ..types import req
from ..types import rsval
from ..types import rtype
from ..util import Context
from ..util import ContextKey
from ..util import str_
from .isel import arm64_logimm
from .pair import XZR_REG
from .pair import MemPair
from .pair import MulAcc
from .pair import pair_block
from .types import IP0
from .types import IP1
from .types import LR
from .types import R0
from .types import R18
from .types import SP
from .types import V0
from .types import V30


##


class _E:
    __slots__ = (
        'f',
        'fn',
        'frame',
        'padding',
        'use_pool',
        'pool',
        'pool_order',
    )

    def __init__(self, f: ta.TextIO, fn: Fn) -> None:
        super().__init__()

        self.f = f
        self.fn = fn
        self.frame = 0
        self.padding = 0
        self.use_pool = False
        self.pool: dict[int, int] = {}
        self.pool_order: list[int] = []

    def pool_entry(self, u64: int) -> int:
        pid = self.pool.get(u64)
        if pid is None:
            pid = len(self.pool_order)
            self.pool[u64] = pid
            self.pool_order.append(u64)

        return pid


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
LOGICAL_OPS: ta.AbstractSet[int] = frozenset([
    O.and_,
    O.or_,
    O.xor,
    O.xtest,
])

# jnz and its kin (ops.J), which arm64 selection leaves where a branch tests a register itself: the branch taken to s1
# when the test holds, the one taken to s2 when it does not, and the class the register is tested in
JZERO: ta.Mapping[int, tuple[tuple[str, str], int]] = frozendict({
    J.jnz: (('cbnz', 'cbz'), KW),
    J.jz: (('cbz', 'cbnz'), KW),
    J.jnzl: (('cbnz', 'cbz'), KL),
    J.jzl: (('cbz', 'cbnz'), KL),
})

# bit-test branches: (tbz/tbnz mnemonics, fallback b.cc conditions when target exceeds +-32 KB range)
JTBIT: ta.Mapping[int, tuple[tuple[str, str], tuple[str, str]]] = frozendict({
    J.jtbz: (('tbz', 'tbnz'), ('eq', 'ne')),
    J.jtbnz: (('tbnz', 'tbz'), ('ne', 'eq')),
})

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
        (O.rotr, _KI, 'ror %=, %0, %1'),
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
        (O.stlrl, _KA, 'stlr %L0, %M1'),
        (O.stlrw, _KA, 'stlr %W0, %M1'),
        (O.stlrh, _KA, 'stlrh %W0, %M1'),
        (O.stlrb, _KA, 'stlrb %W0, %M1'),
        (O.fence, _KA, 'dmb ish'),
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
        (O.ldarl, KL, 'ldar %L=, %M0'),
        (O.ldarw, _KI, 'ldar %W=, %M0'),
        (O.ldarh, _KI, 'ldarh %W=, %M0'),
        (O.ldarb, _KI, 'ldarb %W=, %M0'),
        (O.extsb, _KI, 'sxtb %=, %W0'),
        (O.extub, _KI, 'uxtb %W=, %W0'),
        (O.extsh, _KI, 'sxth %=, %W0'),
        (O.extuh, _KI, 'uxth %W=, %W0'),
        (O.extsw, _KI, 'sxtw %L=, %W0'),
        (O.extuw, _KI, 'mov %W=, %W0'),
        (O.exts, KD, 'fcvt %=, %S0'),
        (O.sqrtd, KD, 'fsqrt %=, %0'),
        (O.ctz, _KI, 'rbit %=, %0\n\tclz %=, %='),
        (O.clz, _KI, 'clz %=, %0'),
        (O.bswap, _KI, 'rev %=, %0'),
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
        (O.xtest, _KI, 'tst %0, %1'),
        (O.afcmp, _KA, 'fcmpe %0, %1'),
    ]
    omap.extend((OFLAG + c, _KI, f'cset %=, {s}') for c, s, _ in _CMP)
    omap.extend((OXSEL + c, _KI, f'csel %=, %0, %1, {s}') for c, s, _ in _CMP)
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
_OMAP_FORMATS: ta.Mapping[tuple[int, int], str] = frozendict({
    (int(op), cls): fmt
    for op in sorted({o for o, _, _ in _OMAP if o != NOP})
    for cls in (KW, KL, KS, KD)
    if (fmt := _omap_format(op, cls)) is not None
})

_UNSCALED_FORMATS: ta.Mapping[tuple[int, int], str] = frozendict({
    (op, cls): (fmt.replace('ldr', 'ldur', 1) if is_load(op) else fmt.replace('str', 'stur', 1))
    for (op, cls), fmt in _OMAP_FORMATS.items()
    if is_load(op) or is_store(op)
})

_V31 = 0x1FFFFFFF  # local name for V31


def mem_operand(m: Addr) -> tuple[int, int]:
    """
    Not in qbe. A load's or a store's constant-offset memory operand as selection makes them (isel's _seladdr):
    its base register and its offset from it - which selection has checked against the access's size.
    """

    check(is_reg(m.base) and req(m.index, R) and m.offset.type == CBITS)
    return ref_val(m.base), m.offset.bits


def mem_reg_operand(m: Addr) -> tuple[int, int, int] | None:
    """Return `(base, index, shift)` for a register-offset `Addr`, or `None` for constant-offset."""

    if req(m.index, R):
        return None
    check(is_reg(m.base) and is_reg(m.index) and m.offset.type == CBITS and m.offset.bits == 0)
    check(m.scale in (1, 2, 4, 8))
    return ref_val(m.base), ref_val(m.index), m.scale.bit_length() - 1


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


_CTOA: ta.Mapping[int, tuple[str, str]] = frozendict({c: (s, n) for c, s, n in _CMP})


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
                r = i.to if c == '=' else i.arg0
                if (
                        c == '0' and ref_type(r) == RCON
                        and e.fn.con[ref_val(r)].type == CBITS and e.fn.con[ref_val(r)].bits == 0
                ):
                    e.f.write('xzr' if k == KL else 'wzr')
                else:
                    check(is_reg(r) or req(r, TMP(_V31)))
                    e.f.write(_rname(ref_val(r), k))

            elif c == '1':
                r = i.arg1
                rt = rtype(r)
                if rt == RTMP:
                    check(is_reg(r))
                    e.f.write(_rname(ref_val(r), k))

                elif rt == RCON:
                    pc2 = e.fn.con[ref_val(r)]
                    n = pc2.bits
                    check(pc2.type == CBITS)
                    if is_xsel(i.op):
                        check(n == 0)
                        e.f.write('xzr' if k == KL else 'wzr')

                    elif i.op in LOGICAL_OPS:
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
                r = i.to if c == '=' else (i.arg0 if c == '0' else i.arg1)
                rt = rtype(r)
                if rt == RTMP:
                    check(is_reg(r))
                    e.f.write(f'[{_rname(ref_val(r), KL)}]')

                elif rt == RSLOT:
                    e.f.write(f'[x29, {self._slot(r, e)}]')

                elif rt == RMEM:
                    m = e.fn.mem[ref_val(r)]
                    if (ro := mem_reg_operand(m)) is not None:
                        base_r, idx_r, sh = ro
                        if sh:
                            e.f.write(f'[{_rname(base_r, KL)}, {_rname(idx_r, KL)}, lsl #{sh}]')
                        else:
                            e.f.write(f'[{_rname(base_r, KL)}, {_rname(idx_r, KL)}]')
                    else:
                        base, off = mem_operand(m)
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
            if self._ctx.T.apple:
                s = '\tadrp\tR, S@tlvppage\n\tldr\tR, [R, S@tlvppageoff]\n'
            elif c.sym.type == SEXTTHR:
                check(c.bits == 0)
                s = (
                    '\tmrs\tR, tpidr_el0\n'
                    '\tadrp\tx16, :gottprel:S\n'
                    '\tldr\tx16, [x16, #:gottprel_lo12:S]\n'
                    '\tadd\tR, R, x16\n'
                )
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

    @staticmethod
    def _movwide_ops(n: int, w: int) -> list[tuple[str, int, int]]:
        """Optimal (mnemonic, imm16, shift) sequence for an integer constant not representable by a single mov."""

        nchunks = 4 if w else 2
        u = n & (MASK64 if w else MASK32)
        chunks = [(u >> (16 * i)) & 0xFFFF for i in range(nchunks)]
        ones = chunks.count(0xFFFF)
        zeros = chunks.count(0)
        ops: list[tuple[str, int, int]] = []
        if ones > zeros:
            first = True
            for i, ch in enumerate(chunks):
                if ch != 0xFFFF:
                    if first:
                        ops.append(('movn', (~ch) & 0xFFFF, 16 * i))
                        first = False
                    else:
                        ops.append(('movk', ch, 16 * i))
        else:
            first = True
            for i, ch in enumerate(chunks):
                if ch != 0:
                    if first:
                        ops.append(('movz', ch, 16 * i))
                        first = False
                    else:
                        ops.append(('movk', ch, 16 * i))

        if not ops:
            ops.append(('movz', 0, 0))
        return ops

    class _lit0(ContextKey[int]):  # noqa
        _default = 0

    class _cas0(ContextKey[int]):  # noqa
        _default = 0

    class _cm0(ContextKey[int]):  # noqa
        _default = 0

    class _jt0(ContextKey[int]):  # noqa
        _default = 0

    _FPR_MASK = (1 << (V30 + 1)) - (1 << V0)

    def _can_use_pool(self, fn: Fn) -> bool:
        """
        Enable per-function PC-relative 64-bit literal pools in `.text` for self-contained JIT code (`textonly`),
        guarded against AArch64 `ldr Xt, label`'s +-1 MiB PC-relative range.
        """

        if not self._ctx.options.get('textonly'):
            return False
        nins = 0
        b = fn.start
        while b is not None:
            nins += len(b.ins)
            b = b.link

        return nins * 16 + fn.nblk * 40 + len(fn.con) * 8 + len(fn.cold_sites) * 200 < 900_000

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
            ops = self._movwide_ops(n, w)
            if w and e.use_pool and len(ops) >= 3:
                pid = e.pool_entry(n & MASK64)
                e.f.write(f'\tldr\t{rn}, {self._ctx.T.asloc}lit{self._ctx[self._lit0] + pid}\n')
                return

            for mnem, imm16, sh in ops:
                if sh:
                    e.f.write(f'\t{mnem}\t{rn}, #{hex(imm16)}, lsl #{sh}\n')
                else:
                    e.f.write(f'\t{mnem}\t{rn}, #{imm16}\n')

    def _fixmem(self, i: Ins, n: int, e: _E) -> Ins:
        r = i.arg0 if n == 0 else i.arg1
        if ref_type(r) != RSLOT:
            return i
        s = self._slot(r, e)
        sz = loadsz(i) if n == 0 else storesz(i)
        if s <= sz * 4095 and s % sz == 0:
            return i

        # An encodable operand can use the selected instruction unchanged.
        i = i.copy()
        t = IP1
        if n == 1:
            if not self._ctx.T.apple:
                t = R18
            elif i.arg0 == TMP(IP1):
                # Apple reserves x18. Free ip1 for the address without truncating a
                # long to a word. Store instructions have class KW at either width.
                check(i.op in (O.storew, O.storel))
                k = KD if sz == 8 else KS
                self._emitins_table(Ins(O.cast, k, TMP(_V31), TMP(IP1)), e)
                i.arg0 = TMP(_V31)
                i.op = O.storew + k

        self._emitins(Ins(O.addr, KL, TMP(t), r), e)
        if n == 0:
            i.arg0 = TMP(t)
        else:
            i.arg1 = TMP(t)
        return i

    def _emitcopy(self, i: Ins, e: _E) -> None:
        if i.to == i.arg0:
            return
        src = i.arg0
        rt = ref_type(src)
        if ref_type(i.to) == RSLOT:
            k = i.cls
            if not is_reg(src):
                # Move the bits through ip1 even for floating-point slots. Loads and stores
                # both need the normal address expansion for large frames.
                k = KL if kwide(k) else KW
                if rt == RSLOT:
                    self._emitins(Ins(O.load, k, TMP(IP1), src), e)
                    src = TMP(IP1)
                else:
                    check(rt == RCON)
                    c = e.fn.con[ref_val(src)]
                    if c.type == CBITS and c.bits == 0:
                        src = CON_Z
                    else:
                        self._loadcon(c, IP1, k, e)
                        src = TMP(IP1)
            self._emitins(Ins(O.storew + k, KW, R, src, i.to), e)
            return

        check(is_reg(i.to))
        if rt == RCON:
            self._loadcon(e.fn.con[ref_val(src)], ref_val(i.to), i.cls, e)
            return
        if rt == RSLOT:
            i = Ins(O.load, i.cls, i.to, src)
            i = self._fixmem(i, 0, e)
        else:
            check(ref_val(i.to) != IP1)
        self._emitins_table(i, e)

    def _emitins(self, i: Ins, e: _E) -> None:  # noqa: C901
        if i.op == O.nop:
            return

        if (
                i.op == O.xor and
                ref_type(i.arg1) == RCON and
                e.fn.con[ref_val(i.arg1)].type == CBITS and
                (
                    (e.fn.con[ref_val(i.arg1)].bits & (MASK64 if i.cls == KL else MASK32)) ==
                    (MASK64 if i.cls == KL else MASK32)
                )
        ):
            self._emitf('mvn %=, %0', i, e)
            return

        if i.op == O.copy:
            self._emitcopy(i, e)
            return

        if i.op == O.addr:
            check(rtype(i.arg0) == RSLOT)
            rn = _rname(ref_val(i.to), KL)
            s = self._slot(i.arg0, e)
            if s <= 4095:
                e.f.write(f'\tadd\t{rn}, x29, #{s}\n')

            elif s <= 65535:
                e.f.write(f'\tmov\t{rn}, #{s}\n\tadd\t{rn}, x29, {rn}\n')

            else:
                e.f.write(f'\tmov\t{rn}, #{s & 0xFFFF}\n\tmovk\t{rn}, #{s >> 16}, lsl #16\n\tadd\t{rn}, x29, {rn}\n')

            return

        if i.op == O.call and rtype(i.arg0) == RCON:
            c = e.fn.con[ref_val(i.arg0)]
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
            emitdbgloc(self._ctx, ref_val(i.arg0), ref_val(i.arg1), e.f)
            return

        if i.op == O.retaddr:
            check(is_reg(i.to))
            e.f.write(f'\tldr\t{_rname(ref_val(i.to), KL)}, [x29, #8]\n')
            return

        if i.op == O.readtp:
            check(is_reg(i.to))
            sysreg = 'tpidrro_el0' if self._ctx.T.apple else 'tpidr_el0'
            e.f.write(f'\tmrs\t{_rname(ref_val(i.to), KL)}, {sysreg}\n')
            return

        if i.op in (O.casb, O.xcasb):
            check((req(i.to, R) or is_reg(i.to)) and is_reg(i.arg0))
            addr = _rname(ref_val(i.arg0), KL)
            cset = f'\tcset\t{_rname(ref_val(i.to), KW)}, eq\n' if not req(i.to, R) else ''
            if self._ctx.T.lse:
                if i.op == O.casb:
                    exp = e.fn.con[ref_val(i.arg1)].bits
                    e.f.write(
                        f'\tmov\tw17, #{exp}\n'
                        f'\tcasalb\tw17, wzr, [{addr}]\n'
                        f'\tcmp\tw17, #{exp}\n'
                        f'{cset}',
                    )
                else:
                    check(is_reg(i.arg1))
                    des_s = _rname(ref_val(i.arg1), KW)
                    e.f.write(
                        f'\tlsr\tw17, {des_s}, #8\n'
                        f'\tcasalb\tw17, {des_s}, [{addr}]\n'
                        f'\tcmp\tw17, {des_s}, lsr #8\n'
                        f'{cset}',
                    )
                return

            cid = self._ctx[self._cas0]
            self._ctx[self._cas0] = cid + 1
            loc = self._ctx.T.asloc
            la = f'{loc}cas{cid}a'
            lb = f'{loc}cas{cid}b'
            if i.op == O.casb:
                des_s = 'wzr'
                expected = f'#{e.fn.con[ref_val(i.arg1)].bits}'
            else:
                check(is_reg(i.arg1))
                des_s = _rname(ref_val(i.arg1), KW)
                expected = f'{des_s}, lsr #8'
            e.f.write(
                f'{la}:\n'
                f'\tldaxrb\tw17, [{addr}]\n'
                f'\tcmp\tw17, {expected}\n'
                f'\tb.ne\t{lb}\n'
                f'\tstlxrb\tw17, {des_s}, [{addr}]\n'
                f'\tcbnz\tw17, {la}\n'
                f'{lb}:\n'
                f'{cset}',
            )
            return

        if O.xchgb <= i.op <= O.xaddl:
            self._emit_atomic_rmw(i, e)
            return

        if O.xcmpxchgb <= i.op <= O.xcmpxchgl:
            self._emit_xcmpxchg(i, e)
            return

        if is_load(i.op):
            i = self._fixmem(i, 0, e)

        elif is_store(i.op):
            i = self._fixmem(i, 1, e)

        self._emitins_table(i, e)

    def _emit_atomic_rmw(self, i: Ins, e: _E) -> None:
        check((req(i.to, R) or is_reg(i.to)) and is_reg(i.arg0) and is_reg(i.arg1))
        op = i.op
        is_add = op >= O.xaddb
        idx = (op - O.xaddb) if is_add else (op - O.xchgb)
        sfx = ('b', 'h', '', '')[idx]
        k = KL if idx == 3 else KW
        val_s = _rname(ref_val(i.arg0), k)
        addr_s = _rname(ref_val(i.arg1), KL)
        if req(i.to, R):
            # ARMv8.1 LSE disables acquire ordering when Rt is wzr/xzr; use reserved scratch IP1 (w17/x17).
            dst_s = 'x17' if k == KL else 'w17'
        else:
            dst_s = _rname(ref_val(i.to), k)
        if self._ctx.T.lse:
            mn = ('ldaddal' if is_add else 'swpal') + sfx
            e.f.write(f'\t{mn}\t{val_s}, {dst_s}, [{addr_s}]\n')
            return
        cid = self._ctx[self._cas0]
        self._ctx[self._cas0] = cid + 1
        la = f'{self._ctx.T.asloc}cas{cid}a'
        r16 = 'x16' if k == KL else 'w16'
        r17 = 'x17' if k == KL else 'w17'
        if not is_add:
            tail = '' if req(i.to, R) else f'\tmov\t{dst_s}, {r17}\n'
            e.f.write(
                f'{la}:\n'
                f'\tldaxr{sfx}\t{r17}, [{addr_s}]\n'
                f'\tstlxr{sfx}\tw16, {val_s}, [{addr_s}]\n'
                f'\tcbnz\tw16, {la}\n'
                f'{tail}',
            )
        else:
            tail = '' if req(i.to, R) else f'\tsub\t{dst_s}, {r16}, {val_s}\n'
            e.f.write(
                f'{la}:\n'
                f'\tldaxr{sfx}\t{r17}, [{addr_s}]\n'
                f'\tadd\t{r16}, {r17}, {val_s}\n'
                f'\tstlxr{sfx}\tw17, {r16}, [{addr_s}]\n'
                f'\tcbnz\tw17, {la}\n'
                f'{tail}',
            )

    def _emit_xcmpxchg(self, i: Ins, e: _E) -> None:
        check(is_reg(i.arg0) and is_reg(i.arg1))
        idx = i.op - O.xcmpxchgb
        sfx = ('b', 'h', '', '')[idx]
        k = KL if idx == 3 else KW
        addr_s = _rname(ref_val(i.arg0), KL)
        des_s = _rname(ref_val(i.arg1), k)
        r0 = 'x0' if k == KL else 'w0'
        if self._ctx.T.lse:
            e.f.write(f'\tcasal{sfx}\t{r0}, {des_s}, [{addr_s}]\n')
            return
        cid = self._ctx[self._cas0]
        self._ctx[self._cas0] = cid + 1
        loc = self._ctx.T.asloc
        la = f'{loc}cas{cid}a'
        lb = f'{loc}cas{cid}b'
        r17 = 'x17' if k == KL else 'w17'
        e.f.write(
            f'{la}:\n'
            f'\tldaxr{sfx}\t{r17}, [{addr_s}]\n'
            f'\tcmp\t{r17}, {r0}\n'
            f'\tb.ne\t{lb}\n'
            f'\tstlxr{sfx}\tw16, {des_s}, [{addr_s}]\n'
            f'\tcbnz\tw16, {la}\n'
            f'{lb}:\n'
            f'\tmov\t{r0}, {r17}\n',
        )

    def _emitins_table(self, i: Ins, e: _E) -> None:
        if i.op == O.acmp and i.to != R:
            self._emitf('subs %=, %0, %1', i, e)
            return
        if i.op == O.acmn and i.to != R:
            self._emitf('adds %=, %0, %1', i, e)
            return

        # most instructions are just pulled out of the table _OMAP
        unscaled = False
        if is_load(i.op) and ref_type(i.arg0) == RMEM:
            m = e.fn.mem[ref_val(i.arg0)]
            if req(m.index, R):
                _, off = mem_operand(m)
                unscaled = off < 0 or (off % loadsz(i)) != 0

        elif is_store(i.op) and ref_type(i.arg1) == RMEM:
            m = e.fn.mem[ref_val(i.arg1)]
            if req(m.index, R):
                _, off = mem_operand(m)
                unscaled = off < 0 or (off % storesz(i)) != 0

        if unscaled:
            fmt: str | None = _UNSCALED_FORMATS.get((i.op, i.cls))
        else:
            fmt = _OMAP_FORMATS.get((i.op, i.cls))

        if fmt is None:
            # (not in the table - or a class that is none of the four, which the search has its own answer for)
            fmt = _omap_format(i.op, i.cls)
            if fmt is None:
                die(f'no match for {optab[i.op].name}({"wlsd"[i.cls]})')
            if unscaled:
                fmt = fmt.replace('ldr', 'ldur', 1) if is_load(i.op) else fmt.replace('str', 'stur', 1)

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

    def _omit_fp(self, e: _E) -> bool:
        fn = e.fn
        if self._ctx.options.get('no_omit_fp'):
            return False
        # Even a leaf can use x30, e.g. as the scratch for a parallel move. The
        # saved link register is outside e.frame and ret still needs its old value.
        if not fn.leaf or fn.vararg or fn.dynalloc or e.frame != 0 or fn.reg & bit(LR):
            return False
        b = fn.start
        while b is not None:
            if ref_type(b.jmp.arg) == RSLOT:
                return False

            for i in b.ins:
                if ref_type(i.to) == RSLOT or ref_type(i.arg0) == RSLOT or ref_type(i.arg1) == RSLOT:
                    return False

            b = b.link

        return True

    def _rclob_plan(self, e: _E) -> list[tuple[str, int, int, int]]:
        """Plan callee-saved register save/restore ops, pairing consecutive GPRs into stp/ldp when offset fits."""

        from .targ import ARM64_RCLOB

        entries: list[tuple[int, int]] = []
        s = (e.frame - e.padding) // 4
        for r in ARM64_RCLOB:
            if e.fn.reg & bit(r):
                s -= 2
                entries.append((r, s))

        plan: list[tuple[str, int, int, int]] = []
        idx = 0
        n = len(entries)
        while idx < n:
            r0, s0 = entries[idx]
            if idx + 1 < n and (r0 < V0) == (entries[idx + 1][0] < V0):
                r1, s1 = entries[idx + 1]
                off = self._slot(SLOT(s1), e)
                if 0 <= off <= 504 and (off & 7) == 0:
                    plan.append(('pair', r1, r0, off))
                    idx += 2
                    continue

            plan.append(('single', r0, s0, 0))
            idx += 1

        return plan

    @staticmethod
    def _plan_arm64_tail_dup(
            e: _E,
            rclob_plan: ta.Sequence[tuple[str, int, int, int]],
    ) -> tuple[bool, set[int], set[int]]:
        est_bytes = 0
        b_sz = e.fn.start
        while b_sz is not None:
            est_bytes += len(b_sz.ins) * 12 + 32 + (len(b_sz.targets) * 4 if b_sz.targets is not None else 0)
            b_sz = b_sz.link
        inline_jt = est_bytes >= 700_000
        allow_ret = not e.fn.dynalloc and len(rclob_plan) <= 2
        allow_jmptab = est_bytes < 500_000
        dup_ids, dead_ids = plan_tail_duplication(
            e.fn,
            allow_ret=allow_ret,
            allow_jmptab=allow_jmptab,
        )
        if dup_ids and allow_jmptab:
            extra = 0
            b_ck = e.fn.start
            while b_ck is not None:
                jt = b_ck.jmp.type
                if jt == J.jmp:
                    s1 = b_ck.s1
                    if s1 is not b_ck.link and s1 is not None and id(s1) in dup_ids:
                        extra += len(s1.ins) * 12 + 32
                elif jt not in (J.ret0, J.hlt, J.jmptab):
                    _, _, other = branch_targets(b_ck)
                    if other is not b_ck.link and other is not None and id(other) in dup_ids:
                        extra += len(other.ins) * 12 + 32
                b_ck = b_ck.link
            if est_bytes + extra >= 700_000:
                dup_ids, dead_ids = plan_tail_duplication(
                    e.fn,
                    allow_ret=allow_ret,
                    allow_jmptab=False,
                )
        return inline_jt, dup_ids, dead_ids

    @staticmethod
    def _block_max_offsets(e: _E, dup_ids: ta.AbstractSet[int] = frozenset()) -> dict[int, int] | None:
        """
        Conservative per-block start/end byte upper-bound positions, used only when the function has tbz/tbnz
        branches (whose 14-bit signed offset is +-32 KB). Returning None means no tbz/tbnz exists in the function.
        """

        has_tb = False
        b = e.fn.start
        while b is not None:
            if b.jmp.type in JTBIT:
                has_tb = True
                break

            b = b.link

        if not has_tb:
            return None

        # Worst-case byte count per QBE instruction (copy of 64-bit con / store-to-far-slot / swap <= 24 bytes)
        # and per block terminator (<= 32 bytes including epilogue).
        offs: dict[int, int] = {}
        pos = 0
        b = e.fn.start
        while b is not None:
            offs[b.id] = pos
            pos += len(b.ins) * 16 + 40 + (len(b.targets) * 4 if b.targets is not None else 0)
            if dup_ids:
                jt = b.jmp.type
                if jt == J.jmp and b.s1 is not b.link and b.s1 is not None and id(b.s1) in dup_ids:
                    pos += len(b.s1.ins) * 16 + 40
                elif jt not in (J.jmp, J.ret0, J.hlt, J.jmptab):
                    _, _, other = branch_targets(b)
                    if other is not b.link and other is not None and id(other) in dup_ids:
                        pos += len(other.ins) * 16 + 40
            b = b.link

        offs[-1] = pos
        return offs

    @staticmethod
    def _tbz_in_range(tb_off: dict[int, int] | None, b: Blk, target: Blk | None) -> bool:
        if tb_off is None or target is None:
            return False
        # Include b's own conservative body span when branching forward/backward.
        b_start = tb_off[b.id]
        b_end = tb_off[b.link.id] if b.link is not None else tb_off[-1]
        t_start = tb_off[target.id]
        dist = max(abs(b_start - t_start), abs(b_end - t_start))
        return dist < 28000

    def _emit_epilogue(self, e: _E, omit_fp: bool, rclob_plan: list[tuple[str, int, int, int]]) -> None:
        if not omit_fp:
            for kind, a, b_arg, off in rclob_plan:
                if kind == 'pair':
                    rk = KD if a >= V0 else KL
                    e.f.write(f'\tldp\t{_rname(a, rk)}, {_rname(b_arg, rk)}, [x29, #{off}]\n')
                else:
                    i = Ins(O.load, KD if a >= V0 else KL, TMP(a), SLOT(b_arg), R)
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

    def _emit_cold_tramp(
            self,
            tr: ColdTramp,
            cm_lbl: str,
            e: _E,
            omit_fp: bool,
            rclob_plan: list[tuple[str, int, int, int]],
    ) -> None:
        fn = e.fn
        check(not omit_fp)
        save_sz = 512 if tr.uses_fpr else 256
        e.f.write(f'{cm_lbl}:\n')
        e.f.write(f'\tsub\tsp, sp, #{save_sz}\n')
        mask = tr.live_regs
        sparse = tr.sparse_regs
        for k in range(15):
            r_lo = R0 + 2 * k
            r_hi = r_lo + 1
            want_lo = not sparse or bool(mask & (1 << r_lo))
            want_hi = not sparse or bool(mask & (1 << r_hi))
            if want_lo and want_hi:
                e.f.write(f'\tstp\tx{2 * k}, x{2 * k + 1}, [sp, #{8 * r_lo}]\n')
            elif want_lo:
                e.f.write(f'\tstr\tx{2 * k}, [sp, #{8 * r_lo}]\n')
            elif want_hi:
                e.f.write(f'\tstr\tx{2 * k + 1}, [sp, #{8 * r_hi}]\n')
        if not tr.is_ret or not sparse or (mask & (1 << LR)):
            e.f.write('\tstr\tx30, [sp, #248]\n')
        if tr.uses_fpr:
            for k in range(15):
                r_lo = V0 + 2 * k
                r_hi = r_lo + 1
                want_lo = not sparse or bool(mask & (1 << r_lo))
                want_hi = not sparse or bool(mask & (1 << r_hi))
                if want_lo and want_hi:
                    e.f.write(f'\tstp\td{2 * k}, d{2 * k + 1}, [sp, #{8 * r_lo}]\n')
                elif want_lo:
                    e.f.write(f'\tstr\td{2 * k}, [sp, #{8 * r_lo}]\n')
                elif want_hi:
                    e.f.write(f'\tstr\td{2 * k + 1}, [sp, #{8 * r_hi}]\n')
            if not sparse or (mask & (1 << V30)):
                e.f.write('\tstr\td30, [sp, #504]\n')

        e.f.write('\tmov\tx1, x29\n')
        e.f.write('\tadd\tx2, sp, #0\n')
        e.f.write('\tmov\tw3, w17\n')

        c_ctx = fn.con[ref_val(tr.ctx)]
        if tr.ctx_indirect:
            check(c_ctx.type == CADDR)
            self._loadaddr(c_ctx, 'x0', e)
            e.f.write('\tldr\tx0, [x0]\n')
        else:
            self._loadcon(c_ctx, R0, KL, e)

        c_h = fn.con[ref_val(tr.handler)]
        if tr.handler_indirect:
            check(c_h.type == CADDR)
            self._loadaddr(c_h, 'x16', e)
            e.f.write('\tldr\tx16, [x16]\n\tblr\tx16\n')
        elif c_h.type == CADDR:
            if (c_h.sym.type & STHR) or c_h.bits:
                die('invalid coldmap handler')
            l = str_(self._ctx, c_h.sym.id)
            p = '' if l.startswith('"') else self._ctx.T.assym
            e.f.write(f'\tbl\t{p}{l}\n')
        else:
            check(c_h.type == CBITS)
            self._loadcon(c_h, IP0, KL, e)
            e.f.write('\tblr\tx16\n')

        if tr.is_ret:
            if not fn.dynalloc:
                e.f.write(f'\tadd\tsp, sp, #{save_sz}\n')
            self._emit_epilogue(e, omit_fp, rclob_plan)
        else:
            e.f.write(f'\tldr\tx30, [sp, #248]\n\tadd\tsp, sp, #{save_sz}\n\tret\n')

    def arm64_emitfn(self, fn: Fn, out: ta.TextIO) -> None:  # noqa: C901
        e = _E(out, fn)
        e.use_pool = self._can_use_pool(fn)
        if self._ctx.T.apple:
            e.fn.lnk.align = 4
        emitfnlnk(self._ctx, e.fn.name, e.fn.lnk, e.f)
        e.f.write('\thint\t#34\n')
        self._framelayout(e)
        omit_fp = self._omit_fp(e)
        rclob_plan = [] if omit_fp else self._rclob_plan(e)
        inline_jt, dup_ids, dead_ids = self._plan_arm64_tail_dup(e, rclob_plan)
        tb_off = self._block_max_offsets(e, dup_ids)

        if e.fn.vararg and not self._ctx.T.apple:
            for n in range(7, -1, -1):
                e.f.write(f'\tstr\tq{n}, [sp, -16]!\n')
            for n in range(7, -1, -2):
                e.f.write(f'\tstp\tx{n - 1}, x{n}, [sp, -16]!\n')

        if not omit_fp:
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
            for kind, a, b_arg, off in rclob_plan:
                if kind == 'pair':
                    rk = KD if a >= V0 else KL
                    e.f.write(f'\tstp\t{_rname(a, rk)}, {_rname(b_arg, rk)}, [x29, #{off}]\n')
                else:
                    i = Ins(O.stored if a >= V0 else O.storel, 0, R, TMP(a), SLOT(b_arg))
                    self._emitins(i, e)

        def slot_offset(ref: Ref) -> int:
            return self._slot(ref, e)

        tramp_of_site: dict[int, int] = {}
        tramps: list[ColdTramp] = []
        cm0 = self._ctx[self._cm0]
        if fn.cold_sites:
            tramp_of_site, tramps = plan_coldmaps(
                self._ctx, fn, slot_offset, self._FPR_MASK,
            )

        jt0 = self._ctx[self._jt0]
        jt_next = jt0
        jtables: list[tuple[str, list[Blk]]] = []
        jt_lbl_by_blk: dict[int, str] = {}
        asloc = self._ctx.T.asloc
        bb0 = self._ctx[self._id0]

        def _emit_blk_body(blk: Blk, *, skip_dbgloc: bool) -> None:
            paired = pair_block(blk.ins, e.fn, slot_offset, blk)
            for item in (blk.ins if paired is None else paired):
                if isinstance(item, MemPair):
                    mnem = 'stp' if item.is_store else ('ldpsw' if item.signed_word else 'ldp')
                    zname = 'wzr' if item.cls == KW else 'xzr'
                    rn1 = zname if item.r1 == XZR_REG else _rname(item.r1, item.cls)
                    rn2 = zname if item.r2 == XZR_REG else _rname(item.r2, item.cls)
                    bname = _rname(item.base, KL)
                    mem = f'[{bname}]' if item.off == 0 else f'[{bname}, #{item.off}]'
                    e.f.write(f'\t{mnem}\t{rn1}, {rn2}, {mem}\n')
                elif isinstance(item, MulAcc):
                    mnem = 'msub' if item.is_sub else 'madd'
                    e.f.write(
                        f'\t{mnem}\t{_rname(item.rd, item.cls)}, {_rname(item.rn, item.cls)}, '
                        f'{_rname(item.rm, item.cls)}, {_rname(item.ra, item.cls)}\n',
                    )
                elif item.op == O.coldmap:
                    sidx = rsval(item.arg0)
                    site = fn.cold_sites[sidx]
                    sid = site.site_id & 0xFFFFFFFF
                    if sid <= 0xFFFF:
                        e.f.write(f'\tmov\tw17, #{sid}\n')
                    else:
                        e.f.write(f'\tmovz\tw17, #{sid & 0xFFFF}\n\tmovk\tw17, #{hex(sid >> 16)}, lsl #16\n')
                    cm_lbl = f'{self._ctx.T.asloc}cm{cm0 + tramp_of_site[sidx]}'
                    e.f.write(f'\t{"b" if site.is_ret else "bl"}\t{cm_lbl}\n')
                elif skip_dbgloc and item.op == O.dbgloc:
                    continue
                else:
                    self._emitins(item, e)

        def _emit_jmptab(tb: Blk) -> None:
            nonlocal jt_next
            rn = _rname(self._jzreg(tb, KW, e), KW)
            tgts = tb.targets or []
            if inline_jt:
                jlbl = f'{asloc}jt{jt_next}'
                jt_next += 1
                e.f.write(
                    f'\tadr\tx16, {jlbl}\n'
                    f'\tmov\tw17, {rn}\n'
                    f'\tldrsw\tx17, [x16, x17, lsl #2]\n'
                    f'\tadd\tx16, x16, x17\n'
                    f'\tbr\tx16\n',
                )
                e.f.write(f'{jlbl}:\n')
                for t in tgts:
                    e.f.write(f'\t.word {asloc}{bb0 + self._bid(t)} - {jlbl}\n')
                return
            jlbl = jt_lbl_by_blk.get(id(tb), '')
            if not jlbl:
                jlbl = f'{asloc}jt{jt_next}'
                jt_next += 1
                jt_lbl_by_blk[id(tb)] = jlbl
                jtables.append((jlbl, tgts))
            e.f.write(
                f'\tadr\tx16, {jlbl}\n'
                f'\tmov\tw17, {rn}\n'
                f'\tldrsw\tx17, [x16, x17, lsl #2]\n'
                f'\tadd\tx16, x16, x17\n'
                f'\tbr\tx16\n',
            )

        def _emit_b_or_dup(dst: Blk | None) -> None:
            if dst is not None and id(dst) in dup_ids:
                _emit_blk_body(dst, skip_dbgloc=True)
                if dst.jmp.type == J.ret0:
                    self._emit_epilogue(e, omit_fp, rclob_plan)
                else:
                    _emit_jmptab(dst)
            else:
                e.f.write(f'\tb\t{self._ctx.T.asloc}{self._ctx[self._id0] + self._bid(dst)}\n')

        jt_targets: set[int] = set()
        b_jt = e.fn.start
        while b_jt is not None:
            if b_jt.targets is not None:
                for tb in b_jt.targets:
                    jt_targets.add(id(tb))
            b_jt = b_jt.link

        lbl = False
        b: Blk | None = e.fn.start
        while b is not None:
            if id(b) in dead_ids:
                b = b.link
                continue
            if lbl or b.npred > 1 or id(b) in jt_targets:
                e.f.write(f'{self._ctx.T.asloc}{self._ctx[self._id0] + b.id}:\n')
            if b.comments:
                for note in b.comments:
                    e.f.write(f'\t// {note}\n')
            _emit_blk_body(b, skip_dbgloc=False)

            lbl = True
            if b.ins and b.ins[-1].op == O.coldmap and fn.cold_sites[rsval(b.ins[-1].arg0)].is_ret:
                b = b.link
                continue
            jt = b.jmp.type
            if jt == J.hlt:
                e.f.write('\tbrk\t#1000\n')

            elif jt == J.ret0:
                self._emit_epilogue(e, omit_fp, rclob_plan)

            elif jt == J.jmp:
                if b.s1 is not b.link:
                    _emit_b_or_dup(b.s1)
                else:
                    lbl = False

            elif jt == J.jmptab:
                _emit_jmptab(b)

            else:
                n, target, other = branch_targets(b)
                dest = f'{self._ctx.T.asloc}{self._ctx[self._id0] + self._bid(target)}'
                if jt in JZERO:
                    mns, jk = JZERO[jt]
                    rn = _rname(self._jzreg(b, jk, e), jk)
                    e.f.write(f'\t{mns[n]}\t{rn}, {dest}\n')

                elif jt in JTBIT:
                    mns, bccs = JTBIT[jt]
                    bit_idx = b.jmp.bit
                    jk = KW if bit_idx < 32 else KL
                    rn = _rname(self._jzreg(b, jk, e), jk)
                    if self._tbz_in_range(tb_off, b, target):
                        e.f.write(f'\t{mns[n]}\t{rn}, #{bit_idx}, {dest}\n')
                    else:
                        e.f.write(f'\ttst\t{rn}, #{1 << bit_idx}\n\tb{bccs[n]}\t{dest}\n')

                else:
                    c = jt - JJF
                    if c < 0 or c > NCMP:
                        die(f'unhandled jump {jt}')
                    e.f.write(f'\tb{_CTOA[c][n]}\t{dest}\n')

                if other is not b.link:
                    _emit_b_or_dup(other)
                else:
                    lbl = False

            b = b.link

        if tramps:
            for tr in tramps:
                self._emit_cold_tramp(tr, f'{self._ctx.T.asloc}cm{cm0 + tr.tid}', e, omit_fp, rclob_plan)
            self._ctx[self._cm0] = cm0 + len(tramps)

        self._ctx[self._id0] += e.fn.nblk
        if e.pool_order:
            lit0 = self._ctx[self._lit0]
            e.f.write('\t.balign 8\n')
            for pid, val in enumerate(e.pool_order):
                e.f.write(f'{asloc}lit{lit0 + pid}:\n\t.quad {val}\n')
            self._ctx[self._lit0] = lit0 + len(e.pool_order)

        if jtables:
            e.f.write('\t.balign 4\n')
            for jlbl, tgts in jtables:
                e.f.write(f'{jlbl}:\n')
                for tb in tgts:
                    e.f.write(f'\t.word {asloc}{bb0 + self._bid(tb)} - {jlbl}\n')
        if jt_next != jt0:
            self._ctx[self._jt0] = jt_next

        if not self._ctx.T.apple:
            elf_emitfnfin(self._ctx, fn.name, out)

    def _jzreg(self, b: Blk, k: int, e: _E) -> int:
        """The register a jnz (or one of its kin) tests: its argument's - loaded into ip1 first, if it was spilled."""

        r = b.jmp.arg
        if rtype(r) == RSLOT:
            self._emitins(Ins(O.load, k, TMP(IP1), r, R), e)
            return IP1

        check(is_reg(r))
        return ref_val(r)

    def _bid(self, b: Blk | None) -> int:
        check(b is not None)
        return b.id  # type: ignore[union-attr]


def arm64_emitfn(ctx: Context, fn: Fn, out: ta.TextIO) -> None:  # noqa: C901
    _Arm64Emitfn(ctx).arm64_emitfn(fn, out)
