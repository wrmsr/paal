"""
amd64 assembly emission — the translation of qbe's ``amd64/emit.c``.

Most instructions render through the format table ``_OMAP`` interpreted by ``_emitf`` (with the 2-address conversion
prefixes ``+``/``-``); the special cases (mul/sub/neg/div/copy/addr/call/salloc/swap/cmov) are handled in ``_emitins``.
Frame layout and prologue/epilogue per sysv/winabi variant.
"""
import typing as ta

from ..bits import MASK64
from ..bits import bit
from ..check import check
from ..check import die
from ..emit import elf_emitfnfin
from ..emit import emitdbgloc
from ..emit import emitfnlnk
from ..emit import stashbits
from ..ops import JJF
from ..ops import NOP
from ..ops import OXSEL
from ..ops import J
from ..ops import O
from ..ops import is_xsel
from ..ops import optab
from ..types import CADDR
from ..types import CBITS
from ..types import CFGE
from ..types import CFGT
from ..types import CFLE
from ..types import CFLT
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
from ..types import CUNDEF
from ..types import KD
from ..types import KL
from ..types import KS
from ..types import KW
from ..types import NCMP
from ..types import NCMPI
from ..types import RCON
from ..types import RMEM
from ..types import RSLOT
from ..types import RTMP
from ..types import SEXT
from ..types import SEXTTHR
from ..types import SGLO
from ..types import STHR
from ..types import TMP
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
from ..util import add_con
from ..util import str_
from .lea import lea_adds
from .sysv import AMD64_SYSV_RCLOB
from .sysv import AMD64_SYSV_RSAVE
from .types import RBP
from .types import RSP
from .types import XMM0
from .types import XMM15


##


# Also pool standalone 64-bit movabsq -> movq .Llit(%rip), %reg in textonly mode (A/B tunable).
POOL_MOV: bool = False


class _E:
    __slots__ = ('f', 'fn', 'fp', 'fsz', 'nclob', 'pool', 'pool_order')

    def __init__(self, f: ta.TextIO, fn: Fn) -> None:
        super().__init__()

        self.f = f
        self.fn = fn
        self.fp = 0
        self.fsz = 0
        self.nclob = 0
        self.pool: dict[int, int] = {}
        self.pool_order: list[int] = []

    def pool_entry(self, u64: int) -> int:
        pid = self.pool.get(u64)
        if pid is None:
            pid = len(self.pool_order)
            self.pool[u64] = pid
            self.pool_order.append(u64)
        return pid


# (cmp code, set suffix, negated suffix)
_CMP: ta.Sequence[tuple[int, str, str]] = (
    (CIULE, 'be', 'a'),
    (CIULT, 'b', 'ae'),
    (CISLE, 'le', 'g'),
    (CISLT, 'l', 'ge'),
    (CISGT, 'g', 'le'),
    (CISGE, 'ge', 'l'),
    (CIUGT, 'a', 'be'),
    (CIUGE, 'ae', 'b'),
    (CIEQ, 'z', 'nz'),
    (CINE, 'nz', 'z'),
    (NCMPI + CFLE, '?', '?'),
    (NCMPI + CFLT, '?', '?'),
    (NCMPI + CFGT, 'a', 'be'),
    (NCMPI + CFGE, 'ae', 'b'),
    (NCMPI + CFO, 'np', 'p'),
    (NCMPI + CFUO, 'p', 'np'),
)

_SLONG = 0
_SWORD = 1
_SSHORT = 2
_SBYTE = 3

_KI = -1  # matches Kw and Kl
_KA = -2  # matches all classes


def _build_omap() -> tuple[tuple[int, int, str], ...]:
    omap: list[tuple[int, int, str]] = [
        (O.add, _KA, '+add%k %1, %='),
        (O.sub, _KA, '-sub%k %1, %='),
        (O.and_, _KI, '+and%k %1, %='),
        (O.or_, _KI, '+or%k %1, %='),
        (O.xor, _KI, '+xor%k %1, %='),
        (O.sar, _KI, '-sar%k %B1, %='),
        (O.shr, _KI, '-shr%k %B1, %='),
        (O.shl, _KI, '-shl%k %B1, %='),
        (O.mul, _KI, '+imul%k %1, %='),
        (O.mul, KS, '+mulss %1, %='),
        (O.mul, KD, '+mulsd %1, %='),
        (O.div, _KA, '-div%k %1, %='),
        (O.storel, _KA, 'movq %L0, %M1'),
        (O.storew, _KA, 'movl %W0, %M1'),
        (O.storeh, _KA, 'movw %H0, %M1'),
        (O.storeb, _KA, 'movb %B0, %M1'),
        (O.stores, _KA, 'movss %S0, %M1'),
        (O.stored, _KA, 'movsd %D0, %M1'),
        (O.load, _KA, 'mov%k %M0, %='),
        (O.loadsw, KL, 'movslq %M0, %L='),
        (O.loadsw, KW, 'movl %M0, %W='),
        (O.loaduw, _KI, 'movl %M0, %W='),
        (O.loadsh, _KI, 'movsw%k %M0, %='),
        (O.loaduh, _KI, 'movzwl %M0, %W='),
        (O.loadsb, _KI, 'movsb%k %M0, %='),
        (O.loadub, _KI, 'movzbl %M0, %W='),
        (O.extsw, KL, 'movslq %W0, %L='),
        (O.extuw, KL, 'movl %W0, %W='),
        (O.extsh, _KI, 'movsw%k %H0, %='),
        (O.extuh, _KI, 'movzwl %H0, %W='),
        (O.extsb, _KI, 'movsb%k %B0, %='),
        (O.extub, _KI, 'movzbl %B0, %W='),
        (O.exts, KD, 'cvtss2sd %0, %='),
        (O.truncd, KS, 'cvtsd2ss %0, %='),
        (O.stosi, _KI, 'cvttss2si%k %0, %='),
        (O.dtosi, _KI, 'cvttsd2si%k %0, %='),
        (O.swtof, _KA, 'cvtsi2%k %W0, %='),
        (O.sltof, _KA, 'cvtsi2%k %L0, %='),
        (O.cast, _KI, 'movq %D0, %L='),
        (O.cast, _KA, 'movq %L0, %D='),
        (O.addr, _KI, 'lea%k %M0, %='),
        (O.swap, _KI, 'xchg%k %0, %1'),
        (O.sign, KL, 'cqto'),
        (O.sign, KW, 'cltd'),
        (O.xdiv, _KI, 'div%k %0'),
        (O.xidiv, _KI, 'idiv%k %0'),
        (O.xcmp, KS, 'ucomiss %S0, %S1'),
        (O.xcmp, KD, 'ucomisd %D0, %D1'),
        (O.xcmp, _KI, 'cmp%k %0, %1'),
        (O.xtest, _KI, 'test%k %0, %1'),
    ]
    omap.extend(
        (O.flagieq + c, _KI, f'set{s} %B=\n\tmovzbl %B=, %W=')
        for c, s, _ in _CMP
    )
    omap.extend([
        (O.flagfeq, _KI, 'setz %B=\n\tmovzbl %B=, %W='),
        (O.flagfne, _KI, 'setnz %B=\n\tmovzbl %B=, %W='),
        (NOP, 0, ''),
    ])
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

_CMOV: ta.Mapping[int, tuple[str, str]] = {
    c: (f'cmov{s0} %0, %=', f'cmov{s1} %1, %=')
    for c, s0, s1 in _CMP
}

_RNAME: ta.Mapping[int, tuple[str, str, str, str]] = {
    1: ('rax', 'eax', 'ax', 'al'),
    10: ('rbx', 'ebx', 'bx', 'bl'),
    2: ('rcx', 'ecx', 'cx', 'cl'),
    3: ('rdx', 'edx', 'dx', 'dl'),
    4: ('rsi', 'esi', 'si', 'sil'),
    5: ('rdi', 'edi', 'di', 'dil'),
    15: ('rbp', 'ebp', 'bp', 'bpl'),
    16: ('rsp', 'esp', 'sp', 'spl'),
    6: ('r8', 'r8d', 'r8w', 'r8b'),
    7: ('r9', 'r9d', 'r9w', 'r9b'),
    8: ('r10', 'r10d', 'r10w', 'r10b'),
    9: ('r11', 'r11d', 'r11w', 'r11b'),
    11: ('r12', 'r12d', 'r12w', 'r12b'),
    12: ('r13', 'r13d', 'r13w', 'r13b'),
    13: ('r14', 'r14d', 'r14w', 'r14b'),
    14: ('r15', 'r15d', 'r15w', 'r15b'),
}


_NEGMASK = {
    KS: 0x80000000,
    KD: 0x8000000000000000,
}


_CTOA: ta.Mapping[int, tuple[str, str]] = {c: (s, n) for c, s, n in _CMP}


class _Amd64Emitfn:
    class _lit0(ContextKey[int]):  # noqa
        _default = 0

    def __init__(self, ctx: Context) -> None:
        super().__init__()

        self._ctx = ctx

    def _slot(self, r: Ref, e: _E) -> int:
        s = rsval(r)
        check(s <= e.fn.slot)
        # specific to NAlign == 3
        if s < 0:
            if e.fp == RSP:
                return 4 * -s - 8 + e.fsz + e.nclob * 8
            return 4 * -s
        if e.fp == RSP:
            return 4 * s + e.nclob * 8
        if e.fn.vararg:
            if self._ctx.T.windows:
                return -4 * (e.fn.slot - s)
            return -176 + -4 * (e.fn.slot - s)
        return -4 * (e.fn.slot - s)

    def _emitcon(self, con: Con, e: _E) -> None:
        if con.type == CADDR:
            l = str_(self._ctx, con.sym.id)
            p = '' if l.startswith('"') else self._ctx.T.assym
            if con.sym.type == STHR:
                check(not self._ctx.T.apple)
                e.f.write(f'%fs:{p}{l}@tpoff')
            else:
                check((con.sym.type & ~SEXT) == SGLO)
                e.f.write(f'{p}{l}')
            if con.bits:
                e.f.write(f'{con.bits:+}')
        elif con.type == CBITS:
            e.f.write(str(con.bits))
        else:
            die('unreachable')

    def _regtoa(self, reg: int, sz: int) -> str:
        check(reg <= XMM15)
        if reg >= XMM0:
            return f'xmm{reg - XMM0}'
        return _RNAME[reg][sz]

    def _getarg(self, c: str, i: Ins) -> Ref:
        if c == '0':
            return i.arg[0]
        if c == '1':
            return i.arg[1]
        if c == '=':
            return i.to
        return die(f'invalid arg letter {c}')

    def _emitcopy(self, r1: Ref, r2: Ref, k: int, e: _E) -> None:
        icp = Ins(O.copy, k, r1, [r2, R])
        self._emitins(icp, e)

    def _emitf(self, s: str, i: Ins, e: _E) -> None:  # noqa: C901
        clstoa = ('l', 'q', 'ss', 'sd')
        if s[0] == '+' and req(i.arg[1], i.to):
            i.arg = [i.arg[1], i.arg[0]]
        if s[0] in ('+', '-'):
            check(
                not req(i.arg[1], i.to) or req(i.arg[0], i.to),
                'cannot convert to 2-address',
            )
            self._emitcopy(i.to, i.arg[0], i.cls, e)
            s = s[1:]

        e.f.write('\t')
        pc = 0
        while True:
            # copy literal chars up to '%'
            while pc < len(s) and s[pc] != '%':
                e.f.write(s[pc])
                pc += 1
            if pc >= len(s):
                e.f.write('\n')
                return
            pc += 1  # skip '%'
            c = s[pc]
            pc += 1
            if c == '%':
                e.f.write('%')
                continue
            if c == 'k':
                e.f.write(clstoa[i.cls])
                continue
            if c in ('0', '1', '='):
                sz = _SLONG if kwide(i.cls) else _SWORD
                pc -= 1
            elif c in ('D', 'S'):
                sz = _SLONG  # does not matter for floats
            elif c == 'L':
                sz = _SLONG
            elif c == 'W':
                sz = _SWORD
            elif c == 'H':
                sz = _SSHORT
            elif c == 'B':
                sz = _SBYTE
            elif c == 'M':
                c = s[pc]
                pc += 1
                ref = self._getarg(c, i)
                rt = rtype(ref)
                if rt == RMEM:
                    self._emit_mem(ref, e)
                elif rt == RSLOT:
                    e.f.write(f'{self._slot(ref, e)}(%{self._regtoa(e.fp, _SLONG)})')
                elif rt == RCON:
                    off = e.fn.con[ref.val]
                    self._emitcon(off, e)
                    if off.type == CADDR and off.sym.type != STHR:
                        e.f.write('(%rip)')
                elif rt == RTMP:
                    check(is_reg(ref))
                    e.f.write(f'(%{self._regtoa(ref.val, _SLONG)})')
                else:
                    die('unreachable')
                continue
            else:
                die(f'invalid format specifier %{c}')
            # Ref:
            c = s[pc]
            pc += 1
            ref = self._getarg(c, i)
            rt = rtype(ref)
            if rt == RTMP:
                check(is_reg(ref))
                e.f.write(f'%{self._regtoa(ref.val, sz)}')
            elif rt == RSLOT:
                e.f.write(f'{self._slot(ref, e)}(%{self._regtoa(e.fp, _SLONG)})')
            elif rt == RMEM:
                self._emit_mem(ref, e)
            elif rt == RCON:
                e.f.write('$')
                self._emitcon(e.fn.con[ref.val], e)
            else:
                die('unreachable')

    def _emit_mem(self, ref: Ref, e: _E) -> None:
        m = e.fn.mem[ref.val]
        if m.scale == -1:
            pid = e.pool_entry(m.offset.bits & MASK64)
            e.f.write(f'{self._ctx.T.asloc}lit{self._ctx[self._lit0] + pid}(%rip)')
            return
        if rtype(m.base) == RSLOT:
            off = Con(type=CBITS, bits=self._slot(m.base, e))
            add_con(m.offset, off, 1)
            m.base = TMP(e.fp)
        if m.offset.type != CUNDEF:
            self._emitcon(m.offset, e)
        e.f.write('(')
        if not req(m.base, R):
            e.f.write(f'%{self._regtoa(m.base.val, _SLONG)}')
        elif m.offset.type == CADDR:
            e.f.write('%rip')
        if not req(m.index, R):
            e.f.write(f', %{self._regtoa(m.index.val, _SLONG)}, {m.scale}')
        e.f.write(')')

    def _emitins(self, i: Ins, e: _E) -> None:  # noqa: C901
        if i.op == O.nop:
            # just do nothing for nops, they are inserted by some passes
            return
        if i.op == O.mul:
            # here, we try to use the 3-addresss form of multiplication when possible
            if rtype(i.arg[1]) == RCON:
                i.arg = [i.arg[1], i.arg[0]]
            if kbase(i.cls) == 0 and rtype(i.arg[0]) == RCON and rtype(i.arg[1]) == RTMP:
                # only available for ints
                self._emitf('imul%k %0, %1, %=', i, e)
                return
            self._emit_table(i, e)
            return
        if i.op == O.sub:
            # we have to use the negation trick to handle some 3-address subtractions
            if req(i.to, i.arg[1]) and not req(i.arg[0], i.to):
                if kbase(i.cls) == 1 and self._ctx.options['textonly']:
                    # (the textonly extension) subtract from xmm15 holding the subtrahend, as div does
                    i.arg[1] = TMP(XMM15)
                    self._emitf('mov%k %=, %1', i, e)
                    self._emitf('mov%k %0, %=', i, e)
                    i.arg[0] = i.to
                    self._emit_table(i, e)
                    return
                ineg = Ins(O.neg, i.cls, i.to, [i.to, R])
                self._emitins(ineg, e)
                self._emitf('add%k %0, %=', i, e)
                return
            self._emit_table(i, e)
            return
        if i.op == O.neg:
            if not req(i.to, i.arg[0]):
                self._emitf('mov%k %0, %=', i, e)
            if kbase(i.cls) == 0:
                self._emitf('neg%k %=', i, e)
            else:
                e.f.write(
                    f'\txorp{"xxsd"[i.cls]} '
                    f'{self._ctx.T.asloc}fp{stashbits(self._ctx, _NEGMASK[i.cls], 16)}(%rip), '
                    f'%{self._regtoa(i.to.val, _SLONG)}\n',
                )
            return
        if i.op == O.div:
            # use xmm15 to adjust the instruction when the conversion to 2-address in emitf() would fail
            if req(i.to, i.arg[1]):
                i.arg[1] = TMP(XMM15)
                self._emitf('mov%k %=, %1', i, e)
                self._emitf('mov%k %0, %=', i, e)
                i.arg[0] = i.to
            self._emit_table(i, e)
            return
        if i.op == O.copy:
            # copies are used for many things; see my note to understand how to load big constants:
            # https://c9x.me/notes/2015-09-19.html
            check(rtype(i.to) != RMEM)
            if req(i.to, R) or req(i.arg[0], R):
                return
            if req(i.to, i.arg[0]):
                return
            t0 = rtype(i.arg[0])
            if i.cls == KL and t0 == RCON and e.fn.con[i.arg[0].val].type == CBITS:
                val = e.fn.con[i.arg[0].val].bits
                if is_reg(i.to) and 0 <= val <= 0xFFFFFFFF:
                    self._emitf('movl %W0, %W=', i, e)
                    return
                if is_reg(i.to) and POOL_MOV and self._ctx.options.get('textonly') and (
                        val < -(1 << 31) or val > 0xFFFFFFFF
                ):
                    pid = e.pool_entry(val & MASK64)
                    e.f.write(f'\tmovq {self._ctx.T.asloc}lit{self._ctx[self._lit0] + pid}(%rip), '
                              f'%{self._regtoa(i.to.val, _SLONG)}\n')
                    return
                if rtype(i.to) == RSLOT and (val < -(1 << 31) or val > (1 << 31) - 1):
                    self._emitf('movl %0, %=', i, e)
                    self._emitf('movl %0>>32, 4+%=', i, e)
                    return
            if is_reg(i.to) and t0 == RCON and e.fn.con[i.arg[0].val].type == CADDR:
                self._emitf('lea%k %M0, %=', i, e)
                return
            if rtype(i.to) == RSLOT and t0 in (RSLOT, RMEM):
                i.cls = KD if kwide(i.cls) else KS
                i.arg[1] = TMP(XMM15)
                self._emitf('mov%k %0, %1', i, e)
                self._emitf('mov%k %1, %=', i, e)
                return
            # conveniently, the assembler knows if it should use movabsq when reading movq
            self._emitf('mov%k %0, %=', i, e)
            return
        if i.op == O.addr:
            if rtype(i.arg[0]) != RCON:
                self._emit_table(i, e)
                return
            con = e.fn.con[i.arg[0].val]
            check(is_reg(i.to) and con.type == CADDR)
            sym = str_(self._ctx, con.sym.id)
            if self._ctx.T.apple and (con.sym.type & STHR):
                p = '' if sym.startswith('"') else self._ctx.T.assym
                e.f.write(f'\tmovq {p}{sym}@tlvp(%rip), %{self._regtoa(i.to.val, _SLONG)}\n')
                return
            if self._ctx.T.windows and con.sym.type != SGLO:
                die('extern/thread unsupported on amd64_win')
            if con.sym.type == STHR:
                # derive the symbol address from the TCB address at offset 0 of %fs
                self._emitf('movq %%fs:0, %L=', i, e)
                p = '' if sym.startswith('"') else self._ctx.T.assym
                e.f.write(f'\tleaq {p}{sym}@tpoff')
                if con.bits:
                    e.f.write(f'{con.bits:+}')
                e.f.write(f'(%{self._regtoa(i.to.val, _SLONG)}), %{self._regtoa(i.to.val, _SLONG)}\n')
                return
            if con.sym.type == SEXTTHR:
                # initial-exec TLS: load offset from GOT, add to thread-base register
                check(not con.bits)
                self._emitf('movq %%fs:0, %L=', i, e)
                p = '' if sym.startswith('"') else self._ctx.T.assym
                e.f.write(f'\taddq {p}{sym}@gottpoff(%rip), %{self._regtoa(i.to.val, _SLONG)}\n')
                return
            if con.sym.type == SEXT:
                # load address from the GOT
                check(not con.bits)
                p = '' if sym.startswith('"') else self._ctx.T.assym
                e.f.write(f'\tmovq {p}{sym}@gotpcrel(%rip), %{self._regtoa(i.to.val, _SLONG)}\n')
                return
            self._emit_table(i, e)
            return
        if i.op == O.call:
            # calls simply have a weird syntax in AT&T assembly...
            rt = rtype(i.arg[0])
            if rt == RCON:
                con = e.fn.con[i.arg[0].val]
                e.f.write('\tcallq ')
                self._emitcon(con, e)
                if con.type == CADDR and (con.sym.type & SEXT) and not self._ctx.T.apple:
                    e.f.write('@plt')
                e.f.write('\n')
            elif rt == RTMP:
                self._emitf('callq *%L0', i, e)
            elif rt == RMEM:
                self._emitf('callq *%M0', i, e)
            else:
                die('invalid call argument')
            return
        if i.op == O.salloc:
            # there is no good reason why this is here; maybe we should split Osalloc in 2 different instructions
            # depending on the result
            check(e.fp == RBP)
            self._emitf('subq %L0, %%rsp', i, e)
            if not req(i.to, R):
                self._emitcopy(i.to, TMP(RSP), KL, e)
            return
        if i.op == O.swap:
            if kbase(i.cls) == 0:
                self._emit_table(i, e)
                return
            # for floats, there is no swap instruction so we use xmm15 as a temporary
            self._emitcopy(TMP(XMM15), i.arg[0], i.cls, e)
            self._emitcopy(i.arg[0], i.arg[1], i.cls, e)
            self._emitcopy(i.arg[1], TMP(XMM15), i.cls, e)
            return
        if i.op == O.dbgloc:
            emitdbgloc(self._ctx, i.arg[0].val, i.arg[1].val, e.f)
            return
        if is_xsel(i.op):
            if req(i.to, i.arg[1]):
                self._emitf(_CMOV[i.op - OXSEL][0], i, e)
            else:
                if not req(i.to, i.arg[0]):
                    self._emitf('mov %0, %=', i, e)
                self._emitf(_CMOV[i.op - OXSEL][1], i, e)
            return
        if i.op == O.xtest and rtype(i.arg[0]) == RCON:
            c = e.fn.con[i.arg[0].val]
            if c.type == CBITS and 0 <= c.bits <= 127:
                if is_reg(i.arg[1]):
                    self._emitf('testb %0, %B1', i, e)
                    return
                if rtype(i.arg[1]) in (RSLOT, RMEM):
                    self._emitf('testb %0, %M1', i, e)
                    return
        self._emit_table(i, e)

    def _emit_table(self, i: Ins, e: _E) -> None:
        # most instructions are just pulled out of the table _OMAP
        fmt = _OMAP_FORMATS.get((i.op, i.cls))
        if fmt is None:
            # (not in the table - or a class that is none of the four, which the search has its own answer for)
            fmt = _omap_format(i.op, i.cls)
            if fmt is None:
                die(f'no match for {optab[i.op].name}({"wlsd"[i.cls]})')
        self._emitf(fmt, i, e)


class _Amd64SysvEmitfn(_Amd64Emitfn):
    class _sysv_id0(ContextKey[int]):  # noqa
        _default = 0

    def _sysv_framesz(self, e: _E) -> None:
        # specific to NAlign == 3
        o = 0
        if not e.fn.leaf:
            for rc in AMD64_SYSV_RCLOB:
                o ^= e.fn.reg >> rc
            o &= 1
        f = e.fn.slot
        f = (f + 3) & -4
        if f > 0 and e.fp == RSP and e.fn.salign == 4:
            f += 2
        e.fsz = 4 * f + 8 * o + 176 * int(e.fn.vararg)

    def amd64_sysv_emitfn(self, fn: Fn, f: ta.TextIO) -> None:
        e = _E(f, fn)
        emitfnlnk(self._ctx, fn.name, fn.lnk, f)
        f.write('\tendbr64\n')
        if not fn.leaf or fn.vararg or fn.dynalloc:
            e.fp = RBP
            f.write('\tpushq %rbp\n\tmovq %rsp, %rbp\n')
        else:
            e.fp = RSP
        self._sysv_framesz(e)
        if e.fsz:
            f.write(f'\tsubq ${e.fsz}, %rsp\n')
        if fn.vararg:
            o = -176
            for r in AMD64_SYSV_RSAVE[:6]:
                f.write(f'\tmovq %{_RNAME[r][0]}, {o}(%rbp)\n')
                o += 8
            for n in range(8):
                f.write(f'\tmovaps %xmm{n}, {o}(%rbp)\n')
                o += 16
        for r in AMD64_SYSV_RCLOB:
            if fn.reg & bit(r):
                itmp = Ins(0, 0, R, [TMP(r), R])
                self._emitf('pushq %L0', itmp, e)
                e.nclob += 1

        lbl = False
        b: Blk | None = fn.start
        while b is not None:
            if lbl or b.npred > 1:
                if any(pb.id >= b.id for pb in b.pred):
                    f.write('.p2align 4\n')
                f.write(f'{self._ctx.T.asloc}bb{self._ctx[self._sysv_id0] + b.id}:\n')
            for note in b.comments:
                f.write(f'\t# {note}\n')
            for i in b.ins:
                self._emitins(i.copy(), e)
            lbl = True
            jt = b.jmp.type
            if jt == J.hlt:
                f.write('\tud2\n')
            elif jt == J.ret0:
                if fn.dynalloc:
                    f.write(f'\tmovq %rbp, %rsp\n\tsubq ${e.fsz + e.nclob * 8}, %rsp\n')
                for r in reversed(AMD64_SYSV_RCLOB):
                    if fn.reg & bit(r):
                        itmp = Ins(0, 0, R, [TMP(r), R])
                        self._emitf('popq %L0', itmp, e)
                if e.fp == RBP:
                    f.write('\tleave\n')
                elif e.fsz:
                    f.write(f'\taddq ${e.fsz}, %rsp\n')
                f.write('\tret\n')
            elif jt == J.jmp:
                if b.s1 is not b.link:
                    f.write(f'\tjmp {self._ctx.T.asloc}bb{self._ctx[self._sysv_id0] + nn_id(b.s1)}\n')
                else:
                    lbl = False
            else:
                c = jt - JJF
                if 0 <= c <= NCMP:
                    if b.link is b.s2:
                        b.s1, b.s2 = b.s2, b.s1
                        n = 0
                    else:
                        n = 1
                    f.write(f'\tj{_CTOA[c][n]} {self._ctx.T.asloc}bb{self._ctx[self._sysv_id0] + nn_id(b.s2)}\n')
                    # Jmp:
                    if b.s1 is not b.link:
                        f.write(f'\tjmp {self._ctx.T.asloc}bb{self._ctx[self._sysv_id0] + nn_id(b.s1)}\n')
                    else:
                        lbl = False
                else:
                    die(f'unhandled jump {jt}')
            b = b.link
        self._ctx[self._sysv_id0] += fn.nblk
        if e.pool_order:
            lit0 = self._ctx[self._lit0]
            asloc = self._ctx.T.asloc
            f.write('\t.balign 8\n')
            for pid, val in enumerate(e.pool_order):
                f.write(f'{asloc}lit{lit0 + pid}:\n\t.quad {val}\n')
            self._ctx[self._lit0] = lit0 + len(e.pool_order)
        if not self._ctx.T.apple:
            elf_emitfnfin(self._ctx, fn.name, f)


def amd64_sysv_emitfn(ctx: Context, fn: Fn, f: ta.TextIO) -> None:
    lea_adds(fn)
    _Amd64SysvEmitfn(ctx).amd64_sysv_emitfn(fn, f)


def nn_id(b: Blk | None) -> int:
    check(b is not None)
    return b.id  # type: ignore[union-attr]


class _Amd64WinabiEmitfn(_Amd64Emitfn):
    class _winabi_id0(ContextKey[int]):  # noqa
        _default = 0

    def _winabi_framesz(self, e: _E) -> None:
        from .winabi import AMD64_WINABI_RCLOB

        # specific to NAlign == 3
        o = 0
        if not e.fn.leaf:
            for rc in AMD64_WINABI_RCLOB:
                o ^= e.fn.reg >> rc
            o &= 1
        f = e.fn.slot
        f = (f + 3) & -4
        if f > 0 and e.fp == RSP and e.fn.salign == 4:
            f += 2
        e.fsz = 4 * f + 8 * o

    def amd64_winabi_emitfn(self, fn: Fn, f: ta.TextIO) -> None:
        from .winabi import AMD64_WINABI_RCLOB

        e = _E(f, fn)
        emitfnlnk(self._ctx, fn.name, fn.lnk, f)
        f.write('\tendbr64\n')
        if fn.vararg:
            f.write('\tmovq %rcx, 0x8(%rsp)\n')
            f.write('\tmovq %rdx, 0x10(%rsp)\n')
            f.write('\tmovq %r8, 0x18(%rsp)\n')
            f.write('\tmovq %r9, 0x20(%rsp)\n')
        if not fn.leaf or fn.vararg or fn.dynalloc:
            e.fp = RBP
            f.write('\tpushq %rbp\n\tmovq %rsp, %rbp\n')
        else:
            e.fp = RSP
        self._winabi_framesz(e)
        if e.fsz:
            f.write(f'\tsubq ${e.fsz}, %rsp\n')
        for r in AMD64_WINABI_RCLOB:
            if fn.reg & bit(r):
                itmp = Ins(0, 0, R, [TMP(r), R])
                self._emitf('pushq %L0', itmp, e)
                e.nclob += 1

        lbl = False
        b: Blk | None = fn.start
        while b is not None:
            if lbl or b.npred > 1:
                f.write(f'{self._ctx.T.asloc}bb{self._ctx[self._winabi_id0] + b.id}:\n')
            for note in b.comments:
                f.write(f'\t# {note}\n')
            for i in b.ins:
                self._emitins(i.copy(), e)
            lbl = True
            jt = b.jmp.type
            if jt == J.hlt:
                f.write('\tud2\n')
            elif jt == J.ret0:
                if fn.dynalloc:
                    f.write(f'\tmovq %rbp, %rsp\n\tsubq ${e.fsz + e.nclob * 8}, %rsp\n')
                for r in reversed(AMD64_WINABI_RCLOB):
                    if fn.reg & bit(r):
                        itmp = Ins(0, 0, R, [TMP(r), R])
                        self._emitf('popq %L0', itmp, e)
                if e.fp == RBP:
                    f.write('\tleave\n')
                elif e.fsz:
                    f.write(f'\taddq ${e.fsz}, %rsp\n')
                f.write('\tret\n')
            elif jt == J.jmp:
                if b.s1 is not b.link:
                    f.write(f'\tjmp {self._ctx.T.asloc}bb{self._ctx[self._winabi_id0] + nn_id(b.s1)}\n')
                else:
                    lbl = False
            else:
                c = jt - JJF
                if 0 <= c <= NCMP:
                    if b.link is b.s2 or c >= NCMPI:
                        b.s1, b.s2 = b.s2, b.s1
                        n = 0
                    else:
                        n = 1
                    f.write(
                        f'\tj{_CTOA[c][n]} {self._ctx.T.asloc}bb{self._ctx[self._winabi_id0] + nn_id(b.s2)}\n',
                    )
                    if b.s1 is not b.link:
                        f.write(f'\tjmp {self._ctx.T.asloc}bb{self._ctx[self._winabi_id0] + nn_id(b.s1)}\n')
                    else:
                        lbl = False
                else:
                    die(f'unhandled jump {jt}')
            b = b.link
        self._ctx[self._winabi_id0] += fn.nblk


def amd64_winabi_emitfn(ctx: Context, fn: Fn, f: ta.TextIO) -> None:
    lea_adds(fn)
    _Amd64WinabiEmitfn(ctx).amd64_winabi_emitfn(fn, f)
