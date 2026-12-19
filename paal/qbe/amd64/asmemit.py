"""
amd64 (sysv) emission through asm - not in C: ``amd64_sysv_emitfn``'s twin (emit.py), assembling with asm's
Amd64Assembler instead of writing asm text.

The emitter subclasses emit.py's, so frame size, slot offsets, the 2-address conversion and the ``_OMAP`` table walk are
emit.py's own. What differs is the output: ``_emitf`` reads the same templates (each compiled once to a mnemonic and
operand specs) into instructions for asm's encoder, whose bytes go into the Amd64Assembler's buffer, and what emit.py
writes by hand - the frame, calls, addresses, the jumps - is assembled here likewise. Every instruction is the one
asm's text frontend would read from emit.py's line, in the spelling it would settle on (a bare
``mov``/``cmov``/``cvtsi2s*`` gets its width suffix, a sized mov's immediate is taken modulo its size, a call to a
symbol goes through the PLT), and blocks are assembler Labels, so jumps relax exactly as the text's do. The ``movl
$N>>32, 4+slot`` half of a 64-bit constant's store is computed here, not written as an expression.

All of that happens once for an Ins: what it assembled to is kept (asmemit.py's memo), and the block loop takes the
bytes from there when the same Ins comes again.
"""
import typing as ta

from ...asm.amd64.assembler import Amd64Assembler
from ...asm.amd64.encoding import encode_amd64
from ...asm.amd64.operands import RIP
from ...asm.amd64.operands import Amd64Memory
from ...asm.amd64.registers import Amd64Register
from ...asm.amd64.registers import Amd64RegisterClass
from ...asm.amd64.registers import Amd64Registers
from ...asm.errors import UnsupportedFeatureError
from ...asm.labels import Label
from ...asm.relocations import SymbolRef
from ...asm.relocations import SymbolRefModifier
from ...clean import defer_clean_warm
from ...clean import is_scratch_thread
from ..asmemit import AsmOut
from ..asmemit import Encoded
from ..asmemit import InsMemo
from ..asmemit import ins_memo
from ..asmemit import remember
from ..asmemit import symbol_name
from ..bits import bit
from ..check import check
from ..check import die
from ..emit import ColdTramp
from ..emit import plan_coldmaps
from ..emit import stashbits
from ..ops import JJF
from ..ops import OXSEL
from ..ops import J
from ..ops import O
from ..ops import is_xsel
from ..types import CADDR
from ..types import CBITS
from ..types import CUNDEF
from ..types import KD
from ..types import KL
from ..types import KS
from ..types import NCMP
from ..types import RCON
from ..types import RMEM
from ..types import RSLOT
from ..types import RTMP
from ..types import SEXT
from ..types import SGLO
from ..types import STHR
from ..types import TMP
from ..types import Blk
from ..types import Con
from ..types import Fn
from ..types import Ins
from ..types import Mem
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
from ..util import add_con
from ..util import str_
from .emit import _CMOV  # noqa: PLC2701
from .emit import _CTOA  # noqa: PLC2701
from .emit import _E  # noqa: PLC2701
from .emit import _NEGMASK  # noqa: PLC2701
from .emit import _RNAME  # noqa: PLC2701
from .emit import _SBYTE  # noqa: PLC2701
from .emit import _SLONG  # noqa: PLC2701
from .emit import _SSHORT  # noqa: PLC2701
from .emit import _SWORD  # noqa: PLC2701
from .emit import _Amd64SysvEmitfn  # noqa: PLC2701
from .emit import nn_id
from .lea import lea_adds
from .sysv import AMD64_SYSV_RCLOB
from .sysv import AMD64_SYSV_RSAVE
from .types import RBP
from .types import RSP
from .types import XMM0
from .types import XMM15


##


_REGISTERS: ta.Mapping[str, Amd64Register] = frozendict({
    r.name: r for r in vars(Amd64Registers).values() if isinstance(r, Amd64Register)
})

_GPR = Amd64RegisterClass.GPR
_WIDTH_SUFFIXES: ta.Mapping[int, str] = frozendict({
    8: 'b',
    16: 'w',
    32: 'l',
    64: 'q',
})

# gas and llvm-mc take a sized mov's immediate modulo its operand size (asm's text frontend does too)
_TRUNCATING_MOVS: ta.Mapping[str, int] = frozendict({
    'movb': 8,
    'movw': 16,
    'movl': 32,
})

_CLSTOA = (
    'l',
    'q',
    'ss',
    'sd',
)

_JCC: ta.Mapping[int, tuple[str, str]] = frozendict({c: (f'j{s}', f'j{n}') for c, (s, n) in _CTOA.items()})

_SIZES: ta.Mapping[str, int] = frozendict({
    'D': _SLONG,  # (does not matter for floats)
    'S': _SLONG,
    'L': _SLONG,
    'W': _SWORD,
    'H': _SSHORT,
    'B': _SBYTE,
})


##
# _emitf's templates, compiled: each line of one to its mnemonic parts and operand specs.


class _Spec(ta.NamedTuple):
    kind: str             # 'ref' (%0, %L=, ...), 'M' (memory), 'hi32' (%0>>32), 'plus4' (4+%=), 'lit', 'tls'
    which: str = ''       # '0' / '1' / '='
    sz: int | None = None  # a register size override (None: the class's)
    lit: ta.Any = None


class _Line(ta.NamedTuple):
    mnemonic: tuple[str, str] | str  # (prefix, suffix) around %k, or the whole mnemonic
    specs: tuple[_Spec, ...]


def _compile_operand(tok: str) -> _Spec:
    tok = tok.lstrip('*')  # (an AT&T indirect call's target: the register itself, to the assembler)
    if tok == '%%fs:0':
        return _Spec('tls')
    if tok.startswith('%%'):
        return _Spec('lit', lit=_REGISTERS[tok[2:]])
    if tok.startswith('4+%'):
        return _Spec('plus4', tok[3])
    if tok.endswith('>>32'):
        return _Spec('hi32', tok[1])
    check(tok.startswith('%'), f'invalid template operand {tok!r}')
    c = tok[1]
    if c == 'M':
        return _Spec('M', tok[2])
    if c in ('0', '1', '='):
        return _Spec('ref', c)
    if c in _SIZES:
        return _Spec('ref', tok[2], _SIZES[c])
    return die(f'invalid format specifier {tok!r}')


def _compile(s: str) -> tuple[_Line, ...]:
    out = []
    for line in s.split('\n'):
        mnemonic, _, rest = line.strip().partition(' ')
        if mnemonic == 'lock':
            mn2, _, rest = rest.lstrip().partition(' ')
            mnemonic = 'lock ' + mn2

        pre, k, post = mnemonic.partition('%k')
        specs = tuple(_compile_operand(t.strip()) for t in rest.split(',')) if rest else ()
        out.append(_Line((pre, post) if k else mnemonic, specs))

    return tuple(out)


_GP_REGISTERS = frozendict({r: tuple(_REGISTERS[n] for n in names) for r, names in _RNAME.items()})
_FP_REGISTERS = tuple(_REGISTERS[f'xmm{r}'] for r in range(XMM15 - XMM0 + 1))

_TEMPLATES: dict[str, tuple[_Line, ...]] = {}


def _warm_template(s: str) -> None:
    if s not in _TEMPLATES:
        _TEMPLATES.setdefault(s, _compile(s))


def _get_template(s: str) -> tuple[_Line, ...]:
    lines = _TEMPLATES.get(s)
    if lines is not None:
        return lines
    built = _compile(s)
    if is_scratch_thread():
        defer_clean_warm(_warm_template, s)
        return built
    return _TEMPLATES.setdefault(s, built)


def _reg(r: int, sz: int) -> Amd64Register:
    # (emit.py's _regtoa, to the register itself)
    check(r <= XMM15)
    if r >= XMM0:
        return _FP_REGISTERS[r - XMM0]
    return _GP_REGISTERS[r][sz]


class _Amd64SysvAsmEmitfn(_Amd64SysvEmitfn):
    def __init__(self, ctx: Context, out: AsmOut) -> None:
        super().__init__(ctx)

        self._out = out
        self._asm = ta.cast(Amd64Assembler, out.assembler)
        self._put = self._asm.buffer.put
        self._labels: dict[int, Label] = {}

        # what `_emit` has assembled for the Ins being emitted, while that is being kept for the memo
        self._rec: list[Encoded] | None = None

    def _label(self, b: Blk | None) -> Label:
        bid = nn_id(b)
        if (l := self._labels.get(bid)) is None:
            l = self._labels[bid] = Label()
        return l

    def _emit_ops(self, mnemonic: str, operands: tuple[ta.Any, ...]) -> None:
        lock = False
        if mnemonic.startswith('lock '):
            lock = True
            mnemonic = mnemonic[5:]

        # the spelling asm's text frontend settles a gas mnemonic on (its _normalize_mnemonic), and the sized-mov
        # immediate truncation gas and llvm-mc do
        if mnemonic == 'mov' or mnemonic.startswith('cmov') or mnemonic in ('cvtsi2ss', 'cvtsi2sd'):
            for o in operands:
                if isinstance(o, Amd64Register) and o.cls is _GPR:
                    mnemonic += _WIDTH_SUFFIXES[o.width]
                    break

        if (bits := _TRUNCATING_MOVS.get(mnemonic)) is not None and operands and isinstance(operands[0], int):
            operands = (operands[0] & ((1 << bits) - 1), *operands[1:])
        enc = encode_amd64(mnemonic, operands, lock=lock)
        self._put(*enc)
        if (rec := self._rec) is not None:
            rec.append(enc)

    def _emit(self, mnemonic: str, *operands: ta.Any) -> None:
        self._emit_ops(mnemonic, operands)

    #

    def _con(self, con: Con) -> int | SymbolRef:
        # emit.py's _emitcon, as an operand value
        if con.type == CADDR:
            if con.sym.type == STHR:
                raise UnsupportedFeatureError('thread-local storage is not supported')
            check((con.sym.type & ~SEXT) == SGLO)
            return SymbolRef(symbol_name(self._ctx, str_(self._ctx, con.sym.id)), con.bits)

        if con.type == CBITS:
            return con.bits
        return die('unreachable')

    def _slot_mem(self, ref: Ref, e: _E, delta: int = 0) -> Amd64Memory:
        return Amd64Memory(_reg(e.fp, _SLONG), None, 1, self._slot(ref, e) + delta)

    def _slotless(self, m: Mem, e: _E) -> Mem:
        # emit.py's _emit_mem's mutation of a Mem: one based on a slot becomes one based on the frame pointer
        if rtype(m.base) == RSLOT:
            off = Con(type=CBITS, bits=self._slot(m.base, e))
            add_con(m.offset, off, 1)
            m.base = TMP(e.fp)

        return m

    def _mem(self, ref: Ref, e: _E) -> Amd64Memory:
        # emit.py's _emit_mem (mutations of the Mem included), as the operand its text reads as
        m = self._slotless(e.fn.mem[ref_val(ref)], e)
        disp: int | SymbolRef = 0 if m.offset.type == CUNDEF else self._con(m.offset)
        if not req(m.base, R):
            base: Amd64Register | None = _reg(ref_val(m.base), _SLONG)

        elif m.offset.type == CADDR:
            base = RIP

        else:
            base = None

        if base is RIP:
            return Amd64Memory(RIP, None, 1, disp)
        if not req(m.index, R):
            return Amd64Memory(base, _reg(ref_val(m.index), _SLONG), m.scale, disp)
        return Amd64Memory(base, None, 1, disp)

    def _operand(self, sp: _Spec, i: Ins, e: _E) -> ta.Any:  # noqa: C901
        kind = sp.kind
        if kind == 'ref':
            ref = self._getarg(sp.which, i)
            sz = sp.sz if sp.sz is not None else (_SLONG if kwide(i.cls) else _SWORD)
            rt = rtype(ref)
            if rt == RTMP:
                check(is_reg(ref))
                return _reg(ref_val(ref), sz)

            if rt == RSLOT:
                return self._slot_mem(ref, e)
            if rt == RMEM:
                return self._mem(ref, e)
            if rt == RCON:
                return self._con(e.fn.con[ref_val(ref)])
            return die('unreachable')

        if kind == 'M':
            ref = self._getarg(sp.which, i)
            rt = rtype(ref)
            if rt == RMEM:
                return self._mem(ref, e)
            if rt == RSLOT:
                return self._slot_mem(ref, e)

            if rt == RCON:
                off = e.fn.con[ref_val(ref)]
                v = self._con(off)
                if off.type == CADDR:
                    return Amd64Memory(RIP, None, 1, v)
                return Amd64Memory(None, None, 1, v)

            if rt == RTMP:
                check(is_reg(ref))
                return Amd64Memory(_reg(ref_val(ref), _SLONG), None, 1, 0)

            return die('unreachable')

        if kind == 'hi32':
            ref = self._getarg(sp.which, i)
            check(rtype(ref) == RCON)
            c = e.fn.con[ref_val(ref)]
            check(c.type == CBITS)
            return c.bits >> 32

        if kind == 'plus4':
            ref = self._getarg(sp.which, i)
            check(rtype(ref) == RSLOT)
            return self._slot_mem(ref, e, 4)

        if kind == 'lit':
            return sp.lit
        raise UnsupportedFeatureError('thread-local storage is not supported')

    def _emitf(self, s: str, i: Ins, e: _E) -> None:
        if s[0] == '+' and req(i.arg1, i.to):
            i.arg0, i.arg1 = i.arg1, i.arg0

        if s[0] in ('+', '-'):
            check(
                not req(i.arg1, i.to) or req(i.arg0, i.to),
                'cannot convert to 2-address',
            )
            self._emitcopy(i.to, i.arg0, i.cls, e)
            s = s[1:]

        lines = _TEMPLATES.get(s)
        if lines is None:
            lines = _get_template(s)

        for line in lines:
            mn = line.mnemonic
            mnemonic = mn if isinstance(mn, str) else mn[0] + _CLSTOA[i.cls] + mn[1]
            specs = line.specs
            ns = len(specs)
            if ns == 2:
                ops: tuple[ta.Any, ...] = (self._operand(specs[0], i, e), self._operand(specs[1], i, e))
            elif ns == 1:
                ops = (self._operand(specs[0], i, e),)
            elif ns == 0:
                ops = ()
            elif ns == 3:
                ops = (
                    self._operand(specs[0], i, e),
                    self._operand(specs[1], i, e),
                    self._operand(specs[2], i, e),
                )
            else:
                ops = tuple(self._operand(sp, i, e) for sp in specs)
            self._emit_ops(mnemonic, ops)

    def _emitins(self, i: Ins, e: _E) -> None:  # noqa: C901
        if i.op == O.nop:
            return

        if i.op == O.mul:
            if rtype(i.arg1) == RCON:
                i.arg0, i.arg1 = i.arg1, i.arg0

            if kbase(i.cls) == 0 and rtype(i.arg0) == RCON and rtype(i.arg1) == RTMP:
                self._emitf('imul%k %0, %1, %=', i, e)
                return

            self._emit_table(i, e)
            return

        if i.op == O.sub:
            if req(i.to, i.arg1) and not req(i.arg0, i.to):
                if kbase(i.cls) == 1 and self._ctx.options['textonly']:
                    i.arg1 = TMP(XMM15)
                    self._emitf('mov%k %=, %1', i, e)
                    self._emitf('mov%k %0, %=', i, e)
                    i.arg0 = i.to
                    self._emit_table(i, e)
                    return

                ineg = Ins(O.neg, i.cls, i.to, i.to, R)
                self._emitins(ineg, e)
                self._emitf('add%k %0, %=', i, e)
                return

            self._emit_table(i, e)
            return

        if i.op == O.neg:
            if not req(i.to, i.arg0):
                self._emitf('mov%k %0, %=', i, e)

            if kbase(i.cls) == 0:
                self._emitf('neg%k %=', i, e)
            else:
                mask = SymbolRef(f'{self._ctx.T.asloc}fp{stashbits(self._ctx, _NEGMASK[i.cls], 16)}')
                self._emit(f'xorp{"xxsd"[i.cls]}', Amd64Memory(RIP, None, 1, mask), _reg(ref_val(i.to), _SLONG))

            return

        if i.op == O.div:
            if req(i.to, i.arg1):
                i.arg1 = TMP(XMM15)
                self._emitf('mov%k %=, %1', i, e)
                self._emitf('mov%k %0, %=', i, e)
                i.arg0 = i.to

            self._emit_table(i, e)
            return

        if i.op == O.copy:
            check(rtype(i.to) != RMEM)
            if req(i.to, R) or req(i.arg0, R):
                return
            if req(i.to, i.arg0):
                return
            t0 = rtype(i.arg0)
            if kbase(i.cls) == 1 and t0 == RCON:
                check(e.fn.con[ref_val(i.arg0)].type == CBITS and e.fn.con[ref_val(i.arg0)].bits == 0)
                if is_reg(i.to):
                    r_to = _reg(ref_val(i.to), _SLONG)
                    self._emit('xorps' if i.cls == KS else 'xorpd', r_to, r_to)
                else:
                    self._emit('movl' if i.cls == KS else 'movq', 0, self._slot_mem(i.to, e))

                return

            if i.cls == KL and t0 == RCON and e.fn.con[ref_val(i.arg0)].type == CBITS:
                val = e.fn.con[ref_val(i.arg0)].bits
                if is_reg(i.to) and 0 <= val <= 0xFFFFFFFF:
                    self._emitf('movl %W0, %W=', i, e)
                    return

                if rtype(i.to) == RSLOT and (val < -(1 << 31) or val > (1 << 31) - 1):
                    self._emitf('movl %0, %=', i, e)
                    self._emitf('movl %0>>32, 4+%=', i, e)
                    return

            if is_reg(i.to) and t0 == RCON and e.fn.con[ref_val(i.arg0)].type == CADDR:
                self._emitf('lea%k %M0, %=', i, e)
                return

            if rtype(i.to) == RSLOT and t0 in (RSLOT, RMEM):
                i.cls = KD if kwide(i.cls) else KS
                i.arg1 = TMP(XMM15)
                self._emitf('mov%k %0, %1', i, e)
                self._emitf('mov%k %1, %=', i, e)
                return

            self._emitf('mov%k %0, %=', i, e)
            return

        if i.op == O.addr:
            if rtype(i.arg0) != RCON:
                self._emit_table(i, e)
                return

            con = e.fn.con[ref_val(i.arg0)]
            check(is_reg(i.to) and con.type == CADDR)
            if con.sym.type & STHR:
                raise UnsupportedFeatureError('thread-local storage is not supported')
            if self._ctx.T.windows and con.sym.type != SGLO:
                die('extern/thread unsupported on amd64_win')

            if con.sym.type == SEXT:
                # load address from the GOT
                check(not con.bits)
                got = SymbolRef(symbol_name(self._ctx, str_(self._ctx, con.sym.id)), 0, SymbolRefModifier.GOTPCREL)
                self._emit('movq', Amd64Memory(RIP, None, 1, got), _reg(ref_val(i.to), _SLONG))
                return

            self._emit_table(i, e)
            return

        if i.op == O.call:
            rt = rtype(i.arg0)
            if rt == RCON:
                v = self._con(e.fn.con[ref_val(i.arg0)])
                if isinstance(v, SymbolRef):
                    # a direct call to a symbol: through the PLT, as the text frontend relocates one
                    self._emit('callq', SymbolRef(v.name, v.addend, SymbolRefModifier.PLT))
                else:
                    self._emit('callq', Amd64Memory(None, None, 1, v))

            elif rt == RTMP:
                self._emitf('callq *%L0', i, e)

            elif rt == RMEM:
                self._emitf('callq *%M0', i, e)

            else:
                die('invalid call argument')

            return

        if i.op == O.salloc:
            check(e.fp == RBP)
            self._emitf('subq %L0, %%rsp', i, e)
            if not req(i.to, R):
                self._emitcopy(i.to, TMP(RSP), KL, e)
            return

        if i.op == O.swap:
            if kbase(i.cls) == 0:
                self._emit_table(i, e)
                return

            self._emitcopy(TMP(XMM15), i.arg0, i.cls, e)
            self._emitcopy(i.arg0, i.arg1, i.cls, e)
            self._emitcopy(i.arg1, TMP(XMM15), i.cls, e)
            return

        if i.op == O.dbgloc:
            return  # (debug info: no code)

        if i.op == O.retaddr:
            check(e.fp == RBP and is_reg(i.to))
            self._emit('movq', Amd64Memory(_reg(RBP, _SLONG), None, 1, 8), _reg(ref_val(i.to), _SLONG))
            return

        if is_xsel(i.op):
            if req(i.to, i.arg1):
                self._emitf(_CMOV[i.op - OXSEL][0], i, e)
            else:
                if not req(i.to, i.arg0):
                    self._emitf('mov %0, %=', i, e)
                self._emitf(_CMOV[i.op - OXSEL][1], i, e)

            return

        if i.op == O.xtest and rtype(i.arg0) == RCON:
            c = e.fn.con[ref_val(i.arg0)]
            if c.type == CBITS:
                if 0 <= c.bits <= 127:
                    if is_reg(i.arg1):
                        self._emitf('testb %0, %B1', i, e)
                        return

                    if rtype(i.arg1) in (RSLOT, RMEM):
                        self._emitf('testb %0, %M1', i, e)
                        return

                elif c.bits == 0xFF:
                    if is_reg(i.arg1):
                        self._emit('cmpb', 0, _reg(ref_val(i.arg1), _SBYTE))
                        return

                    if rtype(i.arg1) == RSLOT:
                        self._emit('cmpb', 0, self._slot_mem(i.arg1, e))
                        return

                    if rtype(i.arg1) == RMEM:
                        self._emit('cmpb', 0, self._mem(i.arg1, e))
                        return

        self._emit_table(i, e)

    def _ref_key(self, r: Ref, e: _E) -> ta.Hashable:
        """
        The part of an Ins's memo key (asmemit.py) for a ref that is not a temporary: what emitting the Ins reads
        through the ref - a constant's bits, a slot's offset from the frame pointer, the parts of an address, which is
        first brought to the form `_mem` leaves it in - or None for what is not to be keyed on (`con_key`). Nothing is
        raised here: the key of a ref with something wrong about it is None, and `_emitins` is left to find it, if it
        looks.
        """

        try:
            t = ref_type(r)
            if t == RCON:
                c = e.fn.con[ref_val(r)]
                if c.type == CBITS and type(c.bits) is int:
                    return (RCON, c.bits)
                return None
            if t == RSLOT:
                return (self._slot(r, e) << 3) | 1

            if t == RMEM:
                m = self._slotless(e.fn.mem[ref_val(r)], e)
                mo = m.offset
                if mo.type == CUNDEF:
                    disp = 0
                elif mo.type == CBITS and type(mo.bits) is int:
                    disp = mo.bits
                else:
                    return None
                mb = m.base
                mi = m.index
                sc = m.scale
                if mb < 64 and mi < 64 and 0 <= sc <= 8:
                    return (((disp << 16) | (sc << 12) | (mi << 6) | mb) << 3) | 3
                return (RMEM, ref_type(mb), ref_val(mb), ref_type(mi), ref_val(mi), sc, disp)

            return (t, ref_val(r))
        except Exception:  # noqa: BLE001
            return None

    def _emit_epilogue_asm(self, e: _E) -> None:
        fn = e.fn
        rbp = _reg(RBP, _SLONG)
        rsp = _reg(RSP, _SLONG)
        if fn.dynalloc:
            self._emit('movq', rbp, rsp)
            self._emit('subq', e.fsz + e.nclob * 8, rsp)

        for r in reversed(AMD64_SYSV_RCLOB):
            if fn.reg & bit(r):
                itmp = Ins(0, 0, R, TMP(r), R)
                self._emitf('popq %L0', itmp, e)

        if e.fp == RBP:
            self._emit('leave')

        elif e.fsz:
            self._emit('addq', e.fsz, rsp)

        self._emit('ret')

    def _emit_cold_tramp_asm(self, tr: ColdTramp, lbl: Label, e: _E) -> None:
        fn = e.fn
        check(e.fp == RBP)
        rbp = _reg(RBP, _SLONG)
        rsp = _reg(RSP, _SLONG)
        rdi = Amd64Registers.RDI
        edi = Amd64Registers.EDI
        rsi = Amd64Registers.RSI
        rdx = Amd64Registers.RDX
        ecx = Amd64Registers.ECX
        rax = Amd64Registers.RAX
        eax = Amd64Registers.EAX
        save_sz = (272 if tr.uses_fpr else 144) if tr.is_ret else (280 if tr.uses_fpr else 152)

        self._asm.buffer.bind(lbl)
        self._emit('subq', save_sz, rsp)
        for r in range(1, 16):
            self._emit('movq', _reg(r, _SLONG), Amd64Memory(rsp, None, 1, 8 * r))
        if tr.uses_fpr:
            for x in range(15):
                self._emit('movsd', _FP_REGISTERS[x], Amd64Memory(rsp, None, 1, 8 * (XMM0 + x)))

        c_ctx = fn.con[ref_val(tr.ctx)]
        if tr.ctx_indirect:
            check(c_ctx.type == CADDR)
            self._emit('movq', Amd64Memory(RIP, None, 1, self._con(c_ctx)), rdi)
        elif c_ctx.type == CADDR:
            if c_ctx.sym.type == SEXT:
                check(not c_ctx.bits)
                got = SymbolRef(symbol_name(self._ctx, str_(self._ctx, c_ctx.sym.id)), 0, SymbolRefModifier.GOTPCREL)
                self._emit('movq', Amd64Memory(RIP, None, 1, got), rdi)
            else:
                self._emit('leaq', Amd64Memory(RIP, None, 1, self._con(c_ctx)), rdi)
        else:
            check(c_ctx.type == CBITS)
            if 0 <= c_ctx.bits <= 0xFFFFFFFF:
                self._emit('movl', c_ctx.bits, edi)
            else:
                self._emit('movq', c_ctx.bits, rdi)

        self._emit('movq', rbp, rsi)
        self._emit('movq', rsp, rdx)
        self._emit('movl', Amd64Memory(rsp, None, 1, save_sz - 8), ecx)

        c_h = fn.con[ref_val(tr.handler)]
        if tr.handler_indirect:
            check(c_h.type == CADDR)
            self._emit('callq', Amd64Memory(RIP, None, 1, self._con(c_h)))
        elif c_h.type == CADDR:
            v = self._con(c_h)
            check(isinstance(v, SymbolRef))
            v_sym = ta.cast(SymbolRef, v)
            self._emit('callq', SymbolRef(v_sym.name, v_sym.addend, SymbolRefModifier.PLT))
        else:
            check(c_h.type == CBITS)
            if 0 <= c_h.bits <= 0xFFFFFFFF:
                self._emit('movl', c_h.bits, eax)
            else:
                self._emit('movq', c_h.bits, rax)
            self._emit('callq', rax)

        if tr.is_ret:
            if not fn.dynalloc:
                self._emit('addq', save_sz, rsp)
            self._emit_epilogue_asm(e)
        else:
            self._emit('addq', save_sz, rsp)
            self._emit('ret')

    def amd64_sysv_asmemitfn(self, fn: Fn) -> None:  # noqa: C901
        asm = self._asm
        e = _E(ta.cast(ta.TextIO, None), fn)
        self._out.begin_function(self._ctx, fn.name, fn.lnk)
        self._emit('endbr64')
        rbp = _reg(RBP, _SLONG)
        rsp = _reg(RSP, _SLONG)
        if not fn.leaf or fn.vararg or fn.dynalloc:
            e.fp = RBP
            self._emit('pushq', rbp)
            self._emit('movq', rsp, rbp)
        else:
            e.fp = RSP

        self._sysv_framesz(e)
        if e.fsz:
            self._emit('subq', e.fsz, rsp)

        if fn.vararg:
            o = -176
            for r in AMD64_SYSV_RSAVE[:6]:
                self._emit('movq', _reg(r, _SLONG), Amd64Memory(rbp, None, 1, o))
                o += 8

            for n in range(8):
                self._emit('movaps', _REGISTERS[f'xmm{n}'], Amd64Memory(rbp, None, 1, o))
                o += 16

        for r in AMD64_SYSV_RCLOB:
            if fn.reg & bit(r):
                itmp = Ins(0, 0, R, TMP(r), R)
                self._emitf('pushq %L0', itmp, e)
                e.nclob += 1

        tramp_of_site: dict[int, int] = {}
        tramps: list[ColdTramp] = []
        cm_labels: list[Label] = []
        if fn.cold_sites:
            tramp_of_site, tramps = plan_coldmaps(
                self._ctx, fn, lambda ref: self._slot(ref, e), self._FPR_MASK,
            )
            cm_labels = [Label() for _ in tramps]
            self._out.record_stackmaps(
                fn.name,
                {fn.cold_sites[sidx].site_id: tuple(fn.cold_sites[sidx].locs) for sidx in tramp_of_site},
            )

        # The memo of what an Ins assembles to (asmemit.py). The key is the Ins - its op, its class, its refs: a
        # temporary's number, and of any other ref what `_ref_key` says - and that, the frame pointer and the textonly
        # option (the memo's flavor) are all `_emitins` reads to write its instructions. The one thing it writes that
        # they do not decide, the float negation's reference to its mask constant, relocates, and so is not kept.
        memo: InsMemo = ins_memo(self._ctx, ('amd64', bool(self._ctx.options.get('textonly')), e.fp))
        buf = asm.buffer

        lbl = False
        b: Blk | None = fn.start
        while b is not None:
            if (lbl or b.npred > 1) and any(pb.id >= b.id for pb in b.pred):
                asm.align(16)  # (the text's `.p2align 4` ahead of a loop header's label)
            buf.bind(self._label(b))
            run_data: bytearray | None = None
            for i in b.ins:
                op_i = i.op
                if op_i == O.coldmap:
                    sidx = rsval(i.arg0)
                    site = fn.cold_sites[sidx]
                    tlbl = cm_labels[tramp_of_site[sidx]]
                    if site.is_ret:
                        self._emit('movl', site.site_id, Amd64Memory(rsp, None, 1, -8))
                        asm.emit('jmp', tlbl)
                    else:
                        self._emit('movl', site.site_id, Amd64Memory(rsp, None, 1, -16))

                        def _patch_call(
                                pc: int,
                                resolve: ta.Callable[[Label], int],
                                _l: Label = tlbl,
                        ) -> bytes:
                            return encode_amd64('callq', (resolve(_l) - (pc + 5),))[0]

                        buf.put_patch(5, _patch_call)
                    run_data = None
                    continue

                to = i.to
                a0 = i.arg0
                a1 = i.arg1
                cls_i = i.cls
                if ((to | a0 | a1) >> 6) == 0:
                    key: ta.Hashable = (op_i << 21) | ((cls_i & 7) << 18) | (to << 12) | (a0 << 6) | a1
                elif a1 == 0 and to < 64 and 0 <= cls_i <= 3:
                    k0 = self._ref_key(a0, e)
                    if type(k0) is int and -0x8000000000 <= k0 < 0x8000000000:
                        key = (1 << 56) | (op_i << 48) | (cls_i << 46) | (to << 40) | (k0 & 0xFFFFFFFFFF)
                    else:
                        key = ((op_i << 4) | (cls_i & 0xF), to << 3, k0, 0)
                elif to == 0 and a0 < 64 and 0 <= cls_i <= 3:
                    k1 = self._ref_key(a1, e)
                    if type(k1) is int and -0x8000000000 <= k1 < 0x8000000000:
                        key = (2 << 56) | (op_i << 48) | (cls_i << 46) | (a0 << 40) | (k1 & 0xFFFFFFFFFF)
                    else:
                        key = ((op_i << 4) | (cls_i & 0xF), 0, a0 << 3, k1)
                elif to < 64 and a0 < 64 and 0 <= cls_i <= 3:
                    k1 = self._ref_key(a1, e)
                    if type(k1) is int and -0x200000000 <= k1 < 0x200000000:
                        key = (3 << 56) | (op_i << 48) | (cls_i << 46) | (to << 40) | (a0 << 34) | (k1 & 0x3FFFFFFFF)
                    else:
                        key = ((op_i << 4) | (cls_i & 0xF), to << 3, a0 << 3, k1)
                else:
                    kt = to << 3 if ref_type(to) == RTMP else self._ref_key(to, e)
                    k0 = a0 << 3 if ref_type(a0) == RTMP else self._ref_key(a0, e)
                    k1 = a1 << 3 if ref_type(a1) == RTMP else self._ref_key(a1, e)
                    key = ((op_i << 4) | (cls_i & 0xF), kt, k0, k1)
                data = memo.get(key)
                if data is not None:
                    if run_data is None:
                        run_data = buf.ensure_run_data()
                    run_data.extend(data)
                    continue

                rec: list[Encoded] = []
                self._rec = rec
                self._emitins(i.copy(), e)
                if self._rec is not None:
                    remember(memo, key, rec)
                self._rec = None
                run_data = None

            lbl = True
            if b.ins and b.ins[-1].op == O.coldmap and fn.cold_sites[rsval(b.ins[-1].arg0)].is_ret:
                b = b.link
                continue
            jt = b.jmp.type
            if jt == J.hlt:
                self._emit('ud2')

            elif jt == J.ret0:
                self._emit_epilogue_asm(e)

            elif jt == J.jmp:
                if b.s1 is not b.link:
                    asm.emit('jmp', self._label(b.s1))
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

                    asm.emit(_JCC[c][n], self._label(b.s2))
                    if b.s1 is not b.link:
                        asm.emit('jmp', self._label(b.s1))
                    else:
                        lbl = False
                else:
                    die(f'unhandled jump {jt}')

            b = b.link

        for tr, tlbl in zip(tramps, cm_labels):
            self._emit_cold_tramp_asm(tr, tlbl, e)

        self._ctx[self._sysv_id0] += fn.nblk
        self._out.end_function()


def amd64_sysv_asmemitfn(ctx: Context, fn: Fn, out: AsmOut) -> None:
    lea_adds(fn)
    _Amd64SysvAsmEmitfn(ctx, out).amd64_sysv_asmemitfn(fn)
