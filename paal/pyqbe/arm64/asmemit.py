"""
arm64 emission through pyasm - not in C: ``arm64_emitfn``'s twin (emit.py), assembling with pyasm's Arm64Assembler
instead of writing asm text.

The emitter subclasses emit.py's, so frame layout, slot offsets, ``_fixarg`` and the ``_OMAP`` table walk are emit.py's
own. What differs is the output: ``_emitf`` reads the same templates (each compiled once to a mnemonic and operand
specs) into ``Arm64Assembler.emit`` calls, and what emit.py writes by hand - constants and addresses, the frame, the
jumps - is written here as assembler calls. Every instruction is the one pyasm's text frontend would read from emit.py's
line, already in its canonical spelling (``b.eq`` for ``beq``, a condition for ``cset``'s operand, page modifiers on
symbols), and blocks are assembler Labels, so branches patch exactly as the text's do.
"""
import functools
import typing as ta

from ...pyasm.arm64.assembler import Arm64Assembler
from ...pyasm.arm64.operands import Arm64Condition
from ...pyasm.arm64.operands import Arm64MemOffset
from ...pyasm.arm64.operands import Arm64MemPostIndex
from ...pyasm.arm64.operands import Arm64MemPreIndex
from ...pyasm.arm64.operands import Arm64ShiftedImmediate
from ...pyasm.arm64.registers import Arm64Register
from ...pyasm.arm64.registers import Arm64Registers
from ...pyasm.errors import UnsupportedFeatureError
from ...pyasm.labels import Label
from ...pyasm.relocations import SymbolRef
from ...pyasm.relocations import SymbolRefModifier
from ..asmemit import AsmOut
from ..asmemit import symbol_name
from ..bits import MASK64
from ..bits import bit
from ..check import check
from ..check import die
from ..load import loadsz
from ..load import storesz
from ..ops import JJF
from ..ops import J
from ..ops import O
from ..ops import is_load
from ..ops import is_store
from ..types import CADDR
from ..types import CBITS
from ..types import KD
from ..types import KL
from ..types import KS
from ..types import KW
from ..types import NCMP
from ..types import RCON
from ..types import RSLOT
from ..types import RTMP
from ..types import SEXT
from ..types import SEXTTHR
from ..types import SGLO
from ..types import SLOT
from ..types import STHR
from ..types import TMP
from ..types import Blk
from ..types import Con
from ..types import Fn
from ..types import Ins
from ..types import R
from ..types import is_reg
from ..types import kbase
from ..types import kwide
from ..types import req
from ..types import rtype
from ..util import Context
from ..util import str_
from .emit import _CTOA  # noqa: PLC2701
from .emit import _E  # noqa: PLC2701
from .emit import _V31  # noqa: PLC2701
from .emit import _Arm64Emitfn  # noqa: PLC2701
from .emit import _rname  # noqa: PLC2701
from .isel import arm64_logimm
from .types import IP1
from .types import R18
from .types import V0


##


_REGISTERS: ta.Mapping[str, Arm64Register] = {
    r.name: r for r in vars(Arm64Registers).values() if isinstance(r, Arm64Register)
}

_X16 = Arm64Registers.X16
_X29 = Arm64Registers.X29
_X30 = Arm64Registers.X30
_SP = Arm64Registers.SP

_CONDITIONS: ta.Mapping[str, Arm64Condition] = {c.name.lower(): c for c in Arm64Condition}

_KOVERRIDES: ta.Mapping[str, int] = {
    'W': KW,
    'L': KL,
    'S': KS,
    'D': KD,
}


@functools.cache
def _reg(r: int, k: int) -> Arm64Register:
    return _REGISTERS[_rname(r, k)]


##
# _emitf's templates, compiled: each line of one to a mnemonic and its operand specs.


class _Spec(ta.NamedTuple):
    kind: str          # '=' / '0' (a register), '1' (register or immediate), '?' (scratch), 'M' (memory), 'lit'
    arg: ta.Any = None  # the ref ('=', '0', '1') for M, the literal operand for lit
    k: int | None = None  # a %W/%L/%S/%D class override


def _compile_operand(tok: str) -> _Spec:
    if not tok.startswith('%'):
        if (reg := _REGISTERS.get(tok)) is not None:
            return _Spec('lit', reg)
        if (cond := _CONDITIONS.get(tok)) is not None:
            return _Spec('lit', cond)
        return die(f'invalid template operand {tok!r}')
    i = 1
    k = None
    while tok[i] in _KOVERRIDES:
        k = _KOVERRIDES[tok[i]]
        i += 1
    c = tok[i]
    if c == 'M':
        return _Spec('M', tok[i + 1])
    if c in ('=', '0', '1', '?'):
        return _Spec(c, k=k)
    return die(f'invalid escape {tok!r}')


@functools.cache
def _compile(s: str) -> tuple[tuple[str, tuple[_Spec, ...]], ...]:
    out = []
    for line in s.split('\n'):
        mnemonic, _, rest = line.strip().replace('\t', ' ').partition(' ')
        out.append((mnemonic, tuple(_compile_operand(t.strip()) for t in rest.split(',')) if rest else ()))
    return tuple(out)


class _Arm64AsmEmitfn(_Arm64Emitfn):
    def __init__(self, ctx: Context, out: AsmOut) -> None:
        super().__init__(ctx)

        self._out = out
        self._asm = ta.cast(Arm64Assembler, out.assembler)
        self._labels: dict[int, Label] = {}

    def _label(self, b: Blk | None) -> Label:
        bid = self._bid(b)
        if (l := self._labels.get(bid)) is None:
            l = self._labels[bid] = self._asm.label()
        return l

    #

    def _operand(self, sp: _Spec, i: Ins, e: _E) -> ta.Any:
        k = i.cls if sp.k is None else sp.k
        kind = sp.kind
        if kind == '=' or kind == '0':
            r = i.to if kind == '=' else i.arg[0]
            check(is_reg(r) or req(r, TMP(_V31)))
            return _reg(r.val, k)
        if kind == '1':
            r = i.arg[1]
            rt = rtype(r)
            if rt == RTMP:
                check(is_reg(r))
                return _reg(r.val, k)
            if rt == RCON:
                c = e.fn.con[r.val]
                n = c.bits
                check(c.type == CBITS)
                if (n & MASK64) >> 24:
                    check(arm64_logimm(n, k))
                    return n & MASK64
                if n & 0xFFF000:
                    check(not (n & ~0xFFF000))
                    return Arm64ShiftedImmediate(n >> 12, 12)
                check(not (n & ~0xFFF))
                return n
            return die('invalid second argument')
        if kind == '?':
            return _reg(IP1 if kbase(k) == 0 else _V31, k)
        if kind == 'M':
            r = i.to if sp.arg == '=' else i.arg[int(sp.arg)]
            rt = rtype(r)
            if rt == RTMP:
                check(is_reg(r))
                return Arm64MemOffset(_reg(r.val, KL), 0)
            if rt == RSLOT:
                return Arm64MemOffset(_X29, self._slot(r, e))
            return die('todo (arm emit): unhandled ref')
        return sp.arg

    def _emitf(self, s: str, i: Ins, e: _E) -> None:
        for mnemonic, specs in _compile(s):
            self._asm.emit(mnemonic, *[self._operand(sp, i, e) for sp in specs])

    def _loadaddr_asm(self, c: Con, rn: Arm64Register) -> None:
        asm = self._asm
        name = symbol_name(self._ctx, str_(self._ctx, c.sym.id))
        if c.sym.type == SGLO:
            # (`adrp R, S` and `add R, R, #:lo12:S`, or their @page/@pageoff spellings: the same instructions)
            asm.emit('adrp', rn, SymbolRef(name, c.bits, SymbolRefModifier.PAGE))
            asm.emit('add', rn, rn, SymbolRef(name, c.bits, SymbolRefModifier.PAGEOFF))
        elif c.sym.type in (SEXTTHR, STHR):
            raise UnsupportedFeatureError('thread-local storage is not supported')
        elif c.sym.type == SEXT:
            # qbe 80d745c: an extern's offset is added after the GOT load (isel splits it off), never folded in here
            check(c.bits == 0)
            asm.emit('adrp', rn, SymbolRef(name, 0, SymbolRefModifier.GOT_PAGE))
            asm.emit('ldr', rn, Arm64MemOffset(rn, SymbolRef(name, 0, SymbolRefModifier.GOT_PAGEOFF)))
        else:
            die('unreachable')

    def _loadcon(self, c: Con, r: int, k: int, e: _E) -> None:
        asm = self._asm
        w = kwide(k)
        n = c.bits
        if c.type == CADDR:
            self._loadaddr_asm(c, _reg(r, KL))
            return
        rn = _reg(r, k)
        check(c.type == CBITS)
        if not w:
            n = ((n & 0xFFFFFFFF) ^ 0x80000000) - 0x80000000
        if (n | 0xFFFF) == -1 or arm64_logimm(n, k):
            asm.emit('mov', rn, n)
        else:
            asm.emit('mov', rn, n & 0xFFFF)
            sh = 16
            n >>= 16
            while n:
                if (not w and sh == 32) or sh == 64:
                    break
                asm.emit('movk', rn, Arm64ShiftedImmediate(n & 0xFFFF, sh))
                sh += 16
                n >>= 16

    def _emitins(self, i: Ins, e: _E) -> None:  # noqa: C901
        asm = self._asm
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
            rn = _reg(i.to.val, KL)
            s = self._slot(i.arg[0], e)
            if s <= 4095:
                asm.emit('add', rn, _X29, s)
            elif s <= 65535:
                asm.emit('mov', rn, s)
                asm.emit('add', rn, _X29, rn)
            else:
                asm.emit('mov', rn, s & 0xFFFF)
                asm.emit('movk', rn, Arm64ShiftedImmediate(s >> 16, 16))
                asm.emit('add', rn, _X29, rn)
            return
        if i.op == O.call and rtype(i.arg[0]) == RCON:
            c = e.fn.con[i.arg[0].val]
            if c.type != CADDR or (c.sym.type & STHR) or c.bits:
                die('invalid call argument')
            asm.emit('bl', SymbolRef(symbol_name(self._ctx, str_(self._ctx, c.sym.id))))
            return
        if i.op == O.salloc:
            self._emitf('sub sp, sp, %0', i, e)
            if not req(i.to, R):
                self._emitf('mov %=, sp', i, e)
            return
        if i.op == O.dbgloc:
            return  # (debug info: no code)
        if is_load(i.op):
            self._fixarg(i, 0, loadsz(i), IP1, e)
        if is_store(i.op):
            t = -1 if self._ctx.T.apple else R18
            if self._fixarg(i, 1, storesz(i), t, e):
                if req(i.arg[0], TMP(IP1)):
                    w = i.cls == KW
                    asm.emit('fmov', _reg(_V31, KS if w else KD), _reg(IP1, KW if w else KL))
                    i.arg[0] = TMP(_V31)
                    i.op = O.stores + (i.cls - KW)
                self._fixarg(i, 1, storesz(i), IP1, e)
        self._emitins_table(i, e)

    def _sp_add(self, mnemonic: str, n: int) -> None:
        # `add`/`sub sp, sp, n` for a frame adjustment: an immediate, or through x16 when it is too big for one
        asm = self._asm
        if n <= 4095:
            asm.emit(mnemonic, _SP, _SP, n)
        elif n <= 65535:
            asm.emit('mov', _X16, n)
            asm.emit(mnemonic, _SP, _SP, _X16)
        else:
            asm.emit('mov', _X16, n & 0xFFFF)
            asm.emit('movk', _X16, Arm64ShiftedImmediate(n >> 16, 16))
            asm.emit(mnemonic, _SP, _SP, _X16)

    def arm64_asmemitfn(self, fn: Fn) -> None:  # noqa: C901
        from .targ import ARM64_RCLOB

        asm = self._asm
        e = _E(ta.cast(ta.TextIO, None), fn)
        if self._ctx.T.apple:
            e.fn.lnk.align = 4
        self._out.begin_function(self._ctx, e.fn.name, e.fn.lnk)
        asm.emit('hint', 34)
        self._framelayout(e)

        if e.fn.vararg and not self._ctx.T.apple:
            for n in range(7, -1, -1):
                asm.emit('str', _REGISTERS[f'q{n}'], Arm64MemPreIndex(_SP, -16))
            for n in range(7, -1, -2):
                asm.emit('stp', _REGISTERS[f'x{n - 1}'], _REGISTERS[f'x{n}'], Arm64MemPreIndex(_SP, -16))

        if e.frame + 16 <= 512:
            asm.emit('stp', _X29, _X30, Arm64MemPreIndex(_SP, -(e.frame + 16)))
        else:
            self._sp_add('sub', e.frame)
            asm.emit('stp', _X29, _X30, Arm64MemPreIndex(_SP, -16))
        asm.emit('mov', _X29, _SP)
        s = (e.frame - e.padding) // 4
        for r in ARM64_RCLOB:
            if e.fn.reg & bit(r):
                s -= 2
                i = Ins(O.stored if r >= V0 else O.storel, 0, R, [TMP(r), SLOT(s)])
                self._emitins(i, e)

        b: Blk | None = e.fn.start
        while b is not None:
            # (every block gets its label - binding one costs no code - where the text writes only those jumped to)
            asm.bind(self._label(b))
            for i in b.ins:
                self._emitins(i.copy(), e)
            jt = b.jmp.type
            if jt == J.hlt:
                asm.emit('brk', 1000)
            elif jt == J.ret0:
                s = (e.frame - e.padding) // 4
                for r in ARM64_RCLOB:
                    if e.fn.reg & bit(r):
                        s -= 2
                        i = Ins(O.load, KD if r >= V0 else KL, TMP(r), [SLOT(s), R])
                        self._emitins(i, e)
                if e.fn.dynalloc:
                    asm.emit('mov', _SP, _X29)
                o = e.frame + 16
                if e.fn.vararg and not self._ctx.T.apple:
                    o += 192
                if o <= 504:
                    asm.emit('ldp', _X29, _X30, Arm64MemPostIndex(_SP, o))
                else:
                    asm.emit('ldp', _X29, _X30, Arm64MemPostIndex(_SP, 16))
                    self._sp_add('add', o - 16)
                asm.emit('ret')
            elif jt == J.jmp:
                if b.s1 is not b.link:
                    asm.emit('b', self._label(b.s1))
            else:
                c = jt - JJF
                if c < 0 or c > NCMP:
                    die(f'unhandled jump {jt}')
                if b.link is b.s2:
                    b.s1, b.s2 = b.s2, b.s1
                    n = 0
                else:
                    n = 1
                asm.emit(f'b.{_CTOA[c][n]}', self._label(b.s2))
                if b.s1 is not b.link:
                    asm.emit('b', self._label(b.s1))
            b = b.link
        self._ctx[self._id0] += e.fn.nblk
        self._out.end_function()


def arm64_asmemitfn(ctx: Context, fn: Fn, out: AsmOut) -> None:
    _Arm64AsmEmitfn(ctx, out).arm64_asmemitfn(fn)
