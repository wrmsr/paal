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
import struct
import typing as ta

from ....asm.arch.amd64.assembler import Amd64Assembler
from ....asm.arch.amd64.encoding import encode_amd64
from ....asm.arch.amd64.operands import RIP
from ....asm.arch.amd64.operands import Amd64Memory
from ....asm.arch.amd64.operands import Amd64Segment
from ....asm.arch.amd64.registers import Amd64Register
from ....asm.arch.amd64.registers import Amd64RegisterClass
from ....asm.arch.amd64.registers import Amd64Registers
from ....asm.labels import Label
from ....asm.objfmts.dwarf import CfiDefCfa
from ....asm.objfmts.dwarf import CfiDefCfaOffset
from ....asm.objfmts.dwarf import CfiDefCfaRegister
from ....asm.objfmts.dwarf import CfiOffset
from ....asm.objfmts.dwarf import CfiRememberState
from ....asm.objfmts.dwarf import CfiRestoreState
from ....asm.relocations import SymbolRef
from ....asm.relocations import SymbolRefModifier
from ...emit.asm import AsmOut
from ...emit.asm import InsMemo
from ...emit.asm import TemplateCache
from ...emit.asm import ins_memo
from ...emit.asm import remember
from ...emit.asm import symbol_name
from ...emit.text import ColdTramp
from ...emit.text import branch_targets
from ...emit.text import plan_coldmaps
from ...emit.text import plan_tail_duplication
from ...emit.text import stashbits
from ...ir.bits import bit
from ...ir.check import check
from ...ir.check import die
from ...ir.emitstate import EmitState
from ...ir.ops import JJF
from ...ir.ops import J
from ...ir.ops import O
from ...ir.options import DEFAULT_OPTIONS
from ...ir.options import CompileOptions
from ...ir.options import StackMapSink
from ...ir.strings import StringTable
from ...ir.types import CADDR
from ...ir.types import CBITS
from ...ir.types import CUNDEF
from ...ir.types import NCMP
from ...ir.types import RCON
from ...ir.types import RMEM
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
from ...ir.types import Mem
from ...ir.types import R
from ...ir.types import Ref
from ...ir.types import Target
from ...ir.types import is_reg
from ...ir.types import kwide
from ...ir.types import ref_type
from ...ir.types import ref_val
from ...ir.types import req
from ...ir.types import rsval
from ...ir.types import rtype
from ...ir.util import add_con
from .emitbase import CTOA
from .emitbase import FPR_MASK
from .emitbase import NEGMASK
from .emitbase import RNAME
from .emitbase import SBYTE
from .emitbase import SLONG
from .emitbase import SSHORT
from .emitbase import SWORD
from .emitbase import SXMM
from .emitbase import SYMM
from .emitbase import Amd64EmitBase
from .emitbase import Amd64EmitEnv
from .emitbase import SysvId0Key
from .emitbase import nn_id
from .lea import lea_adds
from .sysv import AMD64_SYSV_RCLOB
from .sysv import AMD64_SYSV_RSAVE
from .types import R12
from .types import R13
from .types import R14
from .types import R15
from .types import RBP
from .types import RBX
from .types import RSP
from .types import XMM0
from .types import XMM15


##


_REGISTERS: ta.Mapping[str, Amd64Register] = frozendict({
    r.name: r for r in vars(Amd64Registers).values() if isinstance(r, Amd64Register)
})
_PACK_I32 = struct.Struct('<i').pack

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

_JCC: ta.Mapping[int, tuple[str, str]] = frozendict({c: (f'j{s}', f'j{n}') for c, (s, n) in CTOA.items()})

_SIZES: ta.Mapping[str, int] = frozendict({
    'D': SXMM,
    'S': SXMM,
    'X': SXMM,
    'Y': SYMM,
    'L': SLONG,
    'W': SWORD,
    'H': SSHORT,
    'B': SBYTE,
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
    if tok.startswith('$'):
        return _Spec('lit', lit=int(tok[1:]))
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


_GP_REGISTERS = frozendict({r: tuple(_REGISTERS[n] for n in names) for r, names in RNAME.items()})
_FP_REGISTERS = tuple(_REGISTERS[f'xmm{r}'] for r in range(XMM15 - XMM0 + 1))
_YMM_REGISTERS = tuple(_REGISTERS[f'ymm{r}'] for r in range(XMM15 - XMM0 + 1))

_TEMPLATE_CACHE: TemplateCache[tuple[_Line, ...]] = TemplateCache(_compile)
_TEMPLATES = _TEMPLATE_CACHE.entries


def _reg(r: int, sz: int) -> Amd64Register:
    # (emit.py's _regtoa, to the register itself)
    check(r <= XMM15)
    if r >= XMM0:
        return _YMM_REGISTERS[r - XMM0] if sz == SYMM else _FP_REGISTERS[r - XMM0]
    return _GP_REGISTERS[r][sz]


class _Amd64SysvAsmEmitfn(Amd64EmitBase):
    def __init__(
            self,
            target: Target,
            strings: StringTable,
            emit_state: EmitState,
            out: AsmOut,
            *,
            options: CompileOptions = DEFAULT_OPTIONS,
            stackmap_sink: StackMapSink | None = None,
            check_abort: ta.Callable[[], None] | None = None,
    ) -> None:
        super().__init__(
            target,
            strings,
            emit_state,
            options=options,
            stackmap_sink=stackmap_sink,
        )

        self._out = out
        self._check_abort = check_abort
        self._asm = ta.cast(Amd64Assembler, out.assembler)
        self._put = self._asm.buffer.put
        self._labels: dict[int, Label] = {}
        self._jt_labels: dict[int, Label] = {}

        # what `_emit` has assembled for the Ins being emitted, while that is being kept for the memo
        self._rec: bytes | None = None

    def _label(self, b: Blk | None) -> Label:
        bid = nn_id(b)
        if (l := self._labels.get(bid)) is None:
            l = self._labels[bid] = Label()
        return l

    def _jt_label(self, jid: int) -> Label:
        if (l := self._jt_labels.get(jid)) is None:
            l = self._jt_labels[jid] = Label()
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
        data, relocs = encode_amd64(mnemonic, operands, lock=lock)
        self._put(data, relocs)
        if (rec := self._rec) is not None:
            # Most instructions emit once. Retain those bytes directly and stop
            # recording as soon as any component requires relocation.
            self._rec = None if relocs else rec + data

    def _emit(self, mnemonic: str, *operands: ta.Any) -> None:
        self._emit_ops(mnemonic, operands)

    #

    def _con(self, con: Con) -> int | SymbolRef:
        # emit.py's _emitcon, as an operand value
        if con.type == CADDR:
            if con.sym.type == STHR:
                check(not self._target.apple)
                return SymbolRef(
                    symbol_name(self._target, self._strings.str_(con.sym.id)),
                    con.bits,
                    SymbolRefModifier.TPOFF,
                )
            check((con.sym.type & ~SEXT) == SGLO)
            return SymbolRef(symbol_name(self._target, self._strings.str_(con.sym.id)), con.bits)

        if con.type == CBITS:
            return con.bits
        return die('unreachable')

    def _slot_mem(self, ref: Ref, e: Amd64EmitEnv, delta: int = 0) -> Amd64Memory:
        return Amd64Memory(_reg(e.fp, SLONG), None, 1, self._slot(ref, e) + delta)

    def _slotless(self, m: Mem, e: Amd64EmitEnv) -> Mem:
        # emit.py's _emit_mem's mutation of a Mem: one based on a slot becomes one based on the frame pointer
        if rtype(m.base) == RSLOT:
            off = Con(type=CBITS, bits=self._slot(m.base, e))
            add_con(m.offset, off, 1)
            m.base = TMP(e.fp)

        return m

    def _mem(self, ref: Ref, e: Amd64EmitEnv) -> Amd64Memory:
        # emit.py's _emit_mem (mutations of the Mem included), as the operand its text reads as
        m = self._slotless(e.fn.mem[ref_val(ref)], e)
        disp: int | SymbolRef = 0 if m.offset.type == CUNDEF else self._con(m.offset)
        seg = Amd64Segment.FS if (m.offset.type == CADDR and m.offset.sym.type == STHR) else None
        if not req(m.base, R):
            base: Amd64Register | None = _reg(ref_val(m.base), SLONG)

        elif m.offset.type == CADDR and seg is None:
            base = RIP

        else:
            base = None

        if base is RIP:
            return Amd64Memory(RIP, None, 1, disp)
        if not req(m.index, R):
            return Amd64Memory(base, _reg(ref_val(m.index), SLONG), m.scale, disp, seg)
        return Amd64Memory(base, None, 1, disp, seg)

    def _operand(self, sp: _Spec, i: Ins, e: Amd64EmitEnv) -> ta.Any:  # noqa: C901
        kind = sp.kind
        if kind == 'ref':
            ref = self._getarg(sp.which, i)
            sz = sp.sz if sp.sz is not None else (SLONG if kwide(i.cls) else SWORD)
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
                    if off.sym.type == STHR:
                        return Amd64Memory(None, None, 1, v, Amd64Segment.FS)
                    return Amd64Memory(RIP, None, 1, v)
                return Amd64Memory(None, None, 1, v)

            if rt == RTMP:
                check(is_reg(ref))
                return Amd64Memory(_reg(ref_val(ref), SLONG), None, 1, 0)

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
        if kind == 'tls':
            return Amd64Memory(None, None, 1, 0, Amd64Segment.FS)
        return die(f'unhandled operand spec kind {kind!r}')

    def _emitf(self, s: str, i: Ins, e: Amd64EmitEnv) -> None:
        if s[0] == '+' and req(i.arg1, i.to):
            i = Ins(i.op, i.cls, i.to, i.arg1, i.arg0)

        if s[0] in ('+', '-'):
            check(
                not req(i.arg1, i.to) or req(i.arg0, i.to),
                'cannot convert to 2-address',
            )
            self._emitcopy(i.to, i.arg0, i.cls, e)
            s = s[1:]

        lines = _TEMPLATES.get(s)
        if lines is None:
            lines = _TEMPLATE_CACHE.populate(s)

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

    def _emit_neg_mask(self, i: Ins, e: Amd64EmitEnv) -> None:
        mask = SymbolRef(f'{self._target.asloc}fp{stashbits(self._emit_state, NEGMASK[i.cls], 16)}')
        self._emit(f'xorp{"xxsd"[i.cls]}', Amd64Memory(RIP, None, 1, mask), _reg(ref_val(i.to), SLONG))

    def _emit_symbol_addr(self, i: Ins, e: Amd64EmitEnv) -> None:
        con = e.fn.con[ref_val(i.arg0)]
        check(is_reg(i.to) and con.type == CADDR)
        sym = symbol_name(self._target, self._strings.str_(con.sym.id))
        reg_to = _reg(ref_val(i.to), SLONG)
        if self._target.apple and (con.sym.type & STHR):
            tlvp = SymbolRef(sym, 0, SymbolRefModifier.TLVP)
            self._emit('movq', Amd64Memory(RIP, None, 1, tlvp), reg_to)
            return

        if self._target.windows and con.sym.type != SGLO:
            die('extern/thread unsupported on amd64_win')

        if con.sym.type == STHR:
            self._emit('movq', Amd64Memory(None, None, 1, 0, Amd64Segment.FS), reg_to)
            tpoff = SymbolRef(sym, con.bits, SymbolRefModifier.TPOFF)
            self._emit('leaq', Amd64Memory(reg_to, None, 1, tpoff), reg_to)
            return

        if con.sym.type == SEXTTHR:
            check(not con.bits)
            self._emit('movq', Amd64Memory(None, None, 1, 0, Amd64Segment.FS), reg_to)
            got_tp = SymbolRef(sym, 0, SymbolRefModifier.GOTTPOFF)
            self._emit('addq', Amd64Memory(RIP, None, 1, got_tp), reg_to)
            return

        if con.sym.type == SEXT:
            # load address from the GOT
            check(not con.bits)
            got = SymbolRef(sym, 0, SymbolRefModifier.GOTPCREL)
            self._emit('movq', Amd64Memory(RIP, None, 1, got), reg_to)
            return

        self._emit_table(i, e)

    def _emit_call_con(self, i: Ins, e: Amd64EmitEnv) -> None:
        v = self._con(e.fn.con[ref_val(i.arg0)])
        if isinstance(v, SymbolRef):
            # a direct call to a symbol: through the PLT, as the text frontend relocates one
            self._emit('callq', SymbolRef(v.name, v.addend, SymbolRefModifier.PLT))
        else:
            self._emit('callq', Amd64Memory(None, None, 1, v))

    def _emit_dbgloc(self, i: Ins, e: Amd64EmitEnv) -> None:
        self._rec = None
        self._out.dbgloc(ref_val(i.arg0), ref_val(i.arg1))

    def _emit_retaddr(self, i: Ins, e: Amd64EmitEnv) -> None:
        check(e.fp == RBP and is_reg(i.to))
        self._emit('movq', Amd64Memory(_reg(RBP, SLONG), None, 1, 8), _reg(ref_val(i.to), SLONG))

    def _emit_readtp(self, i: Ins, e: Amd64EmitEnv) -> None:
        check(is_reg(i.to))
        seg = Amd64Segment.GS if self._target.apple else Amd64Segment.FS
        self._emit('movq', Amd64Memory(None, None, 1, 0, seg), _reg(ref_val(i.to), SLONG))

    def _emit_jtaddr(self, i: Ins, e: Amd64EmitEnv) -> None:
        check(is_reg(i.to))
        self._rec = None
        jt_lbl = self._jt_label(rsval(i.arg0))
        dst_reg = _reg(ref_val(i.to), SLONG)

        def _patch_jtaddr(
                pc: int,
                resolve: ta.Callable[[Label], int],
                _l: Label = jt_lbl,
                _r: Amd64Register = dst_reg,
        ) -> bytes:
            return encode_amd64('leaq', (Amd64Memory(RIP, None, 1, resolve(_l) - (pc + 7)), _r))[0]

        self._asm.buffer.put_patch(7, _patch_jtaddr)

    def _ref_key(self, r: Ref, e: Amd64EmitEnv) -> ta.Hashable:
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
                    return (c.bits << 3) | 2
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

    def _emit_epilogue_asm(self, e: Amd64EmitEnv) -> None:
        fn = e.fn
        rbp = _reg(RBP, SLONG)
        rsp = _reg(RSP, SLONG)
        emit_cfi = self._options.emit_eh_frame
        if emit_cfi and (e.fp == RBP or e.fsz or e.nclob):
            self._out.record_cfi(CfiRememberState())
        if fn.dynalloc:
            self._emit('movq', rbp, rsp)
            self._emit('subq', e.fsz + e.nclob * 8, rsp)

        for r in reversed(AMD64_SYSV_RCLOB):
            if fn.reg & bit(r):
                itmp = Ins(0, 0, R, TMP(r), R)
                self._emitf('popq %L0', itmp, e)

        if e.fp == RBP:
            self._emit('leave')
            if emit_cfi:
                self._out.record_cfi(CfiDefCfa(7, 8))

        elif e.fsz:
            self._emit('addq', e.fsz, rsp)
            if emit_cfi:
                self._out.record_cfi(CfiDefCfa(7, 8))

        elif emit_cfi and e.nclob:
            self._out.record_cfi(CfiDefCfa(7, 8))

        if e.uses_avx2:
            self._emit('vzeroupper')

        self._emit('ret')
        if emit_cfi and (e.fp == RBP or e.fsz or e.nclob):
            self._out.record_cfi(CfiRestoreState())

    def _emit_cold_tramp_asm(self, tr: ColdTramp, lbl: Label, e: Amd64EmitEnv) -> None:
        fn = e.fn
        check(e.fp == RBP)
        rbp = _reg(RBP, SLONG)
        rsp = _reg(RSP, SLONG)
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
        if e.uses_avx2:
            self._emit('vzeroupper')
        mask = tr.live_regs
        sparse = tr.sparse_regs
        for r in range(1, 16):
            if not sparse or (mask & (1 << r)):
                self._emit('movq', _reg(r, SLONG), Amd64Memory(rsp, None, 1, 8 * r))
        if tr.uses_fpr:
            for x in range(15):
                if not sparse or (mask & (1 << (XMM0 + x))):
                    self._emit('movsd', _FP_REGISTERS[x], Amd64Memory(rsp, None, 1, 8 * (XMM0 + x)))

        c_ctx = fn.con[ref_val(tr.ctx)]
        if tr.ctx_indirect:
            check(c_ctx.type == CADDR)
            self._emit('movq', Amd64Memory(RIP, None, 1, self._con(c_ctx)), rdi)
        elif c_ctx.type == CADDR:
            if c_ctx.sym.type == SEXT:
                check(not c_ctx.bits)
                sym_nm = symbol_name(self._target, self._strings.str_(c_ctx.sym.id))
                got = SymbolRef(sym_nm, 0, SymbolRefModifier.GOTPCREL)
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
        e = Amd64EmitEnv(fn)
        e.uses_avx2 = self._fn_uses_avx2(fn)
        emit_cfi = self._options.emit_eh_frame
        self._out.begin_function(self._target, fn.name, fn.lnk)
        self._emit('endbr64')
        rbp = _reg(RBP, SLONG)
        rsp = _reg(RSP, SLONG)
        if not fn.leaf or fn.vararg or fn.dynalloc or self._options.no_omit_fp:
            e.fp = RBP
            self._emit('pushq', rbp)
            if emit_cfi:
                self._out.record_cfi(CfiDefCfaOffset(16))
                self._out.record_cfi(CfiOffset(6, 16))
            self._emit('movq', rsp, rbp)
            if emit_cfi:
                self._out.record_cfi(CfiDefCfaRegister(6))
        else:
            e.fp = RSP

        self._sysv_framesz(e)
        if e.fsz:
            self._emit('subq', e.fsz, rsp)
            if emit_cfi and e.fp == RSP:
                self._out.record_cfi(CfiDefCfaOffset(8 + e.fsz))

        if fn.vararg:
            o = -176
            for r in AMD64_SYSV_RSAVE[:6]:
                self._emit('movq', _reg(r, SLONG), Amd64Memory(rbp, None, 1, o))
                o += 8

            for n in range(8):
                self._emit('movaps', _REGISTERS[f'xmm{n}'], Amd64Memory(rbp, None, 1, o))
                o += 16

        for r in AMD64_SYSV_RCLOB:
            if fn.reg & bit(r):
                itmp = Ins(0, 0, R, TMP(r), R)
                self._emitf('pushq %L0', itmp, e)
                e.nclob += 1
                if emit_cfi:
                    dreg = _AMD64_DWARF_REG[r]
                    if e.fp == RBP:
                        self._out.record_cfi(CfiOffset(dreg, 16 + e.fsz + 8 * e.nclob))
                    else:
                        cfa_off = 8 + e.fsz + 8 * e.nclob
                        self._out.record_cfi(CfiDefCfaOffset(cfa_off))
                        self._out.record_cfi(CfiOffset(dreg, cfa_off))

        tramp_of_site: dict[int, int] = {}
        tramps: list[ColdTramp] = []
        cm_labels: list[Label] = []
        if fn.cold_sites:
            tramp_of_site, tramps = plan_coldmaps(
                self._target,
                fn,
                lambda ref: self._slot(ref, e),
                FPR_MASK,
                stackmap_sink=self._stackmap_sink,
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
        memo: InsMemo = ins_memo(
            self._emit_state,
            (self._target.name, self._target.avx2, e.uses_avx2, self._options.textonly, e.fp),
        )
        buf = asm.buffer

        lbl = False
        jtables: list[tuple[int, list[Blk]]] = []
        emitted_jts: set[int] = set()
        dup_ids, dead_ids = plan_tail_duplication(
            fn,
            allow_ret=(not fn.dynalloc and e.nclob <= 2),
            allow_jmptab=True,
        )

        def _emit_blk_ins_asm(blk: Blk, *, skip_dbgloc: bool) -> None:
            run_data: bytearray | None = None
            for i in blk.ins:
                op_i = i.op
                if op_i == O.dbgloc:
                    if not skip_dbgloc:
                        self._out.dbgloc(ref_val(i.arg0), ref_val(i.arg1))
                        run_data = None
                    continue

                if op_i == O.jtaddr:
                    self._emit_jtaddr(i, e)
                    run_data = None
                    continue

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
                elif a1 == 0 and to < 64 and 0 <= cls_i <= 3 and op_i < 256:
                    k0 = self._ref_key(a0, e)
                    if type(k0) is int and -0x20000000000 <= k0 < 0x20000000000:
                        key = (1 << 58) | (op_i << 50) | (cls_i << 48) | (to << 42) | (k0 & 0x3FFFFFFFFFF)
                    else:
                        key = ((op_i << 4) | (cls_i & 0xF), to << 3, k0, 0)
                elif to == 0 and a0 < 64 and 0 <= cls_i <= 3 and op_i < 256:
                    k1 = self._ref_key(a1, e)
                    if type(k1) is int and -0x20000000000 <= k1 < 0x20000000000:
                        key = (2 << 58) | (op_i << 50) | (cls_i << 48) | (a0 << 42) | (k1 & 0x3FFFFFFFFFF)
                    else:
                        key = ((op_i << 4) | (cls_i & 0xF), 0, a0 << 3, k1)
                elif to < 64 and a0 < 64 and 0 <= cls_i <= 3 and op_i < 256:
                    k1 = self._ref_key(a1, e)
                    if type(k1) is int and -0x800000000 <= k1 < 0x800000000:
                        key = (3 << 58) | (op_i << 50) | (cls_i << 48) | (to << 42) | (a0 << 36) | (k1 & 0xFFFFFFFFF)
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

                self._rec = b''
                self._emitins(i, e)
                if self._rec is not None:
                    remember(memo, key, self._rec)
                self._rec = None
                run_data = None

        def _emit_jmptab_asm(tb: Blk) -> None:
            jid = tb.jmp.bit
            if jid not in emitted_jts:
                emitted_jts.add(jid)
                jtables.append((jid, tb.targets or []))
            ja = tb.jmp.arg
            if is_reg(ja):
                self._emit('jmpq', _reg(ref_val(ja), SLONG))
            elif rtype(ja) == RSLOT:
                self._emit('jmpq', self._slot_mem(ja, e))
            else:
                die(f'invalid jmptab target {ja}')

        def _emit_jmp_or_dup_asm(dst: Blk | None) -> None:
            if dst is not None and id(dst) in dup_ids:
                _emit_blk_ins_asm(dst, skip_dbgloc=True)
                if dst.jmp.type == J.ret0:
                    self._emit_epilogue_asm(e)
                else:
                    _emit_jmptab_asm(dst)
            else:
                asm.emit('jmp', self._label(dst))

        abort = self._check_abort
        blk_i = 0
        b: Blk | None = fn.start
        while b is not None:
            if abort is not None and (blk_i & 127) == 0:
                abort()
            blk_i += 1
            if id(b) in dead_ids:
                b = b.link
                continue
            if lbl or b.npred > 1:
                for pb in b.pred:
                    if pb.id >= b.id:
                        asm.align(16)  # (the text's `.p2align 4` ahead of a loop header's label)
                        break
            buf.bind(self._label(b))
            _emit_blk_ins_asm(b, skip_dbgloc=False)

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
                    _emit_jmp_or_dup_asm(b.s1)
                else:
                    lbl = False

            elif jt == J.jmptab:
                _emit_jmptab_asm(b)

            else:
                c = jt - JJF
                if 0 <= c <= NCMP:
                    n, target, other = branch_targets(b)
                    asm.emit(_JCC[c][n], self._label(target))
                    if other is not b.link:
                        _emit_jmp_or_dup_asm(other)
                    else:
                        lbl = False
                else:
                    die(f'unhandled jump {jt}')

            b = b.link

        for tr, tlbl in zip(tramps, cm_labels):
            self._emit_cold_tramp_asm(tr, tlbl, e)

        if jtables:
            asm.align(4)
            for jid, tgts in jtables:
                jlbl = self._jt_label(jid)
                buf.bind(jlbl)
                for tb in tgts:
                    tlbl = self._label(tb)

                    def _patch_jt_entry(
                            pc: int,
                            resolve: ta.Callable[[Label], int],
                            _t: Label = tlbl,
                            _base: Label = jlbl,
                    ) -> bytes:
                        return _PACK_I32(resolve(_t) - resolve(_base))

                    buf.put_patch(4, _patch_jt_entry)

        self._emit_state[SysvId0Key] += fn.nblk
        self._out.end_function()


def amd64_sysv_asmemitfn(
        fn: Fn,
        target: Target,
        strings: StringTable,
        emit_state: EmitState,
        out: AsmOut,
        options: CompileOptions = DEFAULT_OPTIONS,
        stackmap_sink: StackMapSink | None = None,
        check_abort: ta.Callable[[], None] | None = None,
) -> None:
    lea_adds(fn)
    _Amd64SysvAsmEmitfn(
        target,
        strings,
        emit_state,
        out,
        options=options,
        stackmap_sink=stackmap_sink,
        check_abort=check_abort,
    ).amd64_sysv_asmemitfn(fn)


# System V AMD64 ABI Table 3.36 DWARF register numbers for QBE callee-saved GPRs (`AMD64_SYSV_RCLOB`).
_AMD64_DWARF_REG: ta.Mapping[int, int] = frozendict({
    RBX: 3,
    R12: 12,
    R13: 13,
    R14: 14,
    R15: 15,
})
