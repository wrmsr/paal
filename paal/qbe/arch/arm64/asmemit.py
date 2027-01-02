"""
arm64 emission through asm - not in C: ``arm64_emitfn``'s twin (emit.py), assembling with asm's Arm64Assembler
instead of writing asm text.

The emitter subclasses emit.py's, so frame layout, slot offsets, ``_fixarg`` and the ``_OMAP`` table walk are emit.py's
own. What differs is the output: ``_emitf`` reads the same templates (each compiled once to a mnemonic and operand
specs) into instructions for asm's encoder, whose bytes go into the Arm64Assembler's buffer, and what emit.py writes
by hand - constants and addresses, the frame, the jumps - is assembled here likewise. Every instruction is the one
asm's text frontend would read from emit.py's line, already in its canonical spelling (``b.eq`` for ``beq``, a
condition for ``cset``'s operand, page modifiers on symbols), and blocks are assembler Labels, so branches patch exactly
as the text's do.

All of that happens once for an Ins: what it assembled to is kept (asmemit.py's memo), and the block loop takes the
bytes from there when the same Ins comes again.
"""
import struct
import typing as ta

from ....asm.arch.arm64.assembler import Arm64Assembler
from ....asm.arch.arm64.encoding import encode_arm64
from ....asm.arch.arm64.operands import Arm64Barrier
from ....asm.arch.arm64.operands import Arm64Condition
from ....asm.arch.arm64.operands import Arm64MemOffset
from ....asm.arch.arm64.operands import Arm64MemPostIndex
from ....asm.arch.arm64.operands import Arm64MemPreIndex
from ....asm.arch.arm64.operands import Arm64MemReg
from ....asm.arch.arm64.operands import Arm64RegShift
from ....asm.arch.arm64.operands import Arm64ShiftedImmediate
from ....asm.arch.arm64.operands import Arm64ShiftKind
from ....asm.arch.arm64.operands import Arm64SysReg
from ....asm.arch.arm64.operands import Arm64VecElem
from ....asm.arch.arm64.operands import Arm64VecElemKind
from ....asm.arch.arm64.registers import Arm64Register
from ....asm.arch.arm64.registers import Arm64Registers
from ....asm.labels import Label
from ....asm.objfmts.dwarf import CfiDefCfa
from ....asm.objfmts.dwarf import CfiDefCfaOffset
from ....asm.objfmts.dwarf import CfiDefCfaRegister
from ....asm.objfmts.dwarf import CfiOffset
from ....asm.objfmts.dwarf import CfiRememberState
from ....asm.objfmts.dwarf import CfiRestore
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
from ...ir.bits import MASK32
from ...ir.bits import MASK64
from ...ir.check import check
from ...ir.check import die
from ...ir.emitstate import EmitState
from ...ir.ops import JJF
from ...ir.ops import J
from ...ir.ops import O
from ...ir.ops import is_xsel
from ...ir.options import DEFAULT_OPTIONS
from ...ir.options import CompileOptions
from ...ir.options import StackMapSink
from ...ir.strings import StringTable
from ...ir.types import CADDR
from ...ir.types import CBITS
from ...ir.types import KD
from ...ir.types import KL
from ...ir.types import KS
from ...ir.types import KV
from ...ir.types import KW
from ...ir.types import KX
from ...ir.types import NCMP
from ...ir.types import RCON
from ...ir.types import RMEM
from ...ir.types import RSLOT
from ...ir.types import RTMP
from ...ir.types import SEXT
from ...ir.types import SEXTTHR
from ...ir.types import SGLO
from ...ir.types import SLOT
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
from ...ir.types import ref_type
from ...ir.types import ref_val
from ...ir.types import req
from ...ir.types import rsval
from ...ir.types import rtype
from .emitbase import CTOA
from .emitbase import FPR_MASK
from .emitbase import JTBIT
from .emitbase import JZERO
from .emitbase import LOGICAL_OPS
from .emitbase import V31
from .emitbase import VEC_BIN_OPS
from .emitbase import VEC_LOAD_WIDEN
from .emitbase import VEC_RED_BIT8_OPS
from .emitbase import VEC_RED_BIT16_OPS
from .emitbase import VEC_RED_BIT32_OPS
from .emitbase import VEC_RED_INT_OPS
from .emitbase import VEC_SHIFT_OPS
from .emitbase import VEC_STORE_NARROW
from .emitbase import VEC_UNARY_OPS
from .emitbase import Arm64EmitBase
from .emitbase import Arm64EmitEnv
from .emitbase import Id0Key
from .emitbase import mem_operand
from .emitbase import mem_reg_operand
from .emitbase import movwide_ops
from .emitbase import rname
from .emitbase import vreg_idx
from .isel import arm64_logimm
from .pair import XZR_REG
from .pair import MemPair
from .pair import MulAcc
from .pair import pair_block
from .types import IP0
from .types import IP1
from .types import LR
from .types import R0
from .types import SP
from .types import V0
from .types import V30


##


_REGISTERS: ta.Mapping[str, Arm64Register] = frozendict({
    r.name: r
    for r in vars(Arm64Registers).values()
    if isinstance(r, Arm64Register)
})

_X16 = Arm64Registers.X16
_X17 = Arm64Registers.X17
_W17 = Arm64Registers.W17
_X29 = Arm64Registers.X29
_X30 = Arm64Registers.X30
_SP = Arm64Registers.SP
_PACK_I32 = struct.Struct('<i').pack

_CONDITIONS: ta.Mapping[str, Arm64Condition] = frozendict({c.name.lower(): c for c in Arm64Condition})
_BARRIERS: ta.Mapping[str, Arm64Barrier] = frozendict({b.name.lower(): b for b in Arm64Barrier})

_BCC: ta.Mapping[int, tuple[str, str]] = frozendict({c: (f'b.{s}', f'b.{n}') for c, (s, n) in CTOA.items()})

_KOVERRIDES: ta.Mapping[str, int] = frozendict({
    'W': KW,
    'L': KL,
    'S': KS,
    'D': KD,
    'Q': KV,
})


_REGISTER_TABLE = frozendict({
    **{(r, k): _REGISTERS[rname(r, k)] for r in range(R0, LR + 1) for k in (KX, KW, KL)},
    **{(r, k): _REGISTERS[rname(r, k)] for r in range(V0, V30 + 1) for k in (KX, KS, KD, KV)},
    **{(V31, k): _REGISTERS[rname(V31, k)] for k in (KS, KD, KV)},
    (SP, KL): _SP,
})

_V16B: tuple[Arm64Register, ...] = tuple(_REGISTERS[f'v{n}.16b'] for n in range(32))
_V8B: tuple[Arm64Register, ...] = tuple(_REGISTERS[f'v{n}.8b'] for n in range(32))
_V8H: tuple[Arm64Register, ...] = tuple(_REGISTERS[f'v{n}.8h'] for n in range(32))
_V4H: tuple[Arm64Register, ...] = tuple(_REGISTERS[f'v{n}.4h'] for n in range(32))
_V4S: tuple[Arm64Register, ...] = tuple(_REGISTERS[f'v{n}.4s'] for n in range(32))
_V2S: tuple[Arm64Register, ...] = tuple(_REGISTERS[f'v{n}.2s'] for n in range(32))
_V2D: tuple[Arm64Register, ...] = tuple(_REGISTERS[f'v{n}.2d'] for n in range(32))
_VARR_REGS: ta.Mapping[str, tuple[Arm64Register, ...]] = frozendict({
    '2d': _V2D,
    '4s': _V4S,
    '2s': _V2S,
    '8h': _V8H,
    '4h': _V4H,
    '16b': _V16B,
    '8b': _V8B,
})
_VD0: tuple[Arm64VecElem, ...] = tuple(Arm64VecElem(n, Arm64VecElemKind.D, 0) for n in range(32))
_VD1: tuple[Arm64VecElem, ...] = tuple(Arm64VecElem(n, Arm64VecElemKind.D, 1) for n in range(32))
_VS0: tuple[Arm64VecElem, ...] = tuple(Arm64VecElem(n, Arm64VecElemKind.S, 0) for n in range(32))
_VS1: tuple[Arm64VecElem, ...] = tuple(Arm64VecElem(n, Arm64VecElemKind.S, 1) for n in range(32))
_VH0: tuple[Arm64VecElem, ...] = tuple(Arm64VecElem(n, Arm64VecElemKind.H, 0) for n in range(32))
_VB0: tuple[Arm64VecElem, ...] = tuple(Arm64VecElem(n, Arm64VecElemKind.B, 0) for n in range(32))
_D31 = Arm64Registers.D31
_S31 = Arm64Registers.S31
_H31 = Arm64Registers.H31
_B31 = Arm64Registers.B31


def _reg(r: int, k: int) -> Arm64Register:
    try:
        return _REGISTER_TABLE[r, k]
    except KeyError:
        return _REGISTERS[rname(r, k)]  # preserve rname's checks for an invalid register/class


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
        if (bar := _BARRIERS.get(tok)) is not None:
            return _Spec('lit', bar)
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


def _compile(s: str) -> tuple[tuple[str, tuple[_Spec, ...]], ...]:
    out = []
    for line in s.split('\n'):
        mnemonic, _, rest = line.strip().replace('\t', ' ').partition(' ')
        out.append((mnemonic, tuple(_compile_operand(t.strip()) for t in rest.split(',')) if rest else ()))

    return tuple(out)


_TEMPLATE_CACHE: TemplateCache[tuple[tuple[str, tuple[_Spec, ...]], ...]] = TemplateCache(_compile)
_TEMPLATES = _TEMPLATE_CACHE.entries


class _Arm64AsmEmitfn(Arm64EmitBase):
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
        self._asm = ta.cast(Arm64Assembler, out.assembler)
        self._put = self._asm.buffer.put
        self._labels: dict[int, Label] = {}
        self._lit_labels: dict[int, Label] = {}
        self._jt_labels: dict[int, Label] = {}

        # what `_emit` has assembled for the Ins being emitted, while that is being kept for the memo
        self._rec: bytes | None = None

    def _label(self, b: Blk | None) -> Label:
        bid = self._bid(b)
        if (l := self._labels.get(bid)) is None:
            l = self._labels[bid] = Label()
        return l

    def _lit_label(self, pid: int) -> Label:
        if (l := self._lit_labels.get(pid)) is None:
            l = self._lit_labels[pid] = Label()
        return l

    def _jt_label(self, jid: int) -> Label:
        if (l := self._jt_labels.get(jid)) is None:
            l = self._jt_labels[jid] = Label()
        return l

    def _emit_ops(self, mnemonic: str, operands: tuple[ta.Any, ...]) -> None:
        data, relocs = encode_arm64(mnemonic, operands)
        self._put(data, relocs)
        if (rec := self._rec) is not None:
            # Most instructions emit once. Retain those bytes directly and stop
            # recording as soon as any component requires relocation.
            self._rec = None if relocs else rec + data

    def _emit(self, mnemonic: str, *operands: ta.Any) -> None:
        self._emit_ops(mnemonic, operands)

    #

    def _operand(self, sp: _Spec, i: Ins, e: Arm64EmitEnv) -> ta.Any:
        k = i.cls if sp.k is None else sp.k
        kind = sp.kind
        if kind == '=' or kind == '0':
            r = i.to if kind == '=' else i.arg0
            if (
                    kind == '0' and ref_type(r) == RCON
                    and e.fn.con[ref_val(r)].type == CBITS and e.fn.con[ref_val(r)].bits == 0
            ):
                return Arm64Registers.XZR if k == KL else Arm64Registers.WZR
            check(is_reg(r) or req(r, TMP(V31)))
            return _reg(ref_val(r), k)

        if kind == '1':
            r = i.arg1
            rt = rtype(r)
            if rt == RTMP:
                check(is_reg(r))
                return _reg(ref_val(r), k)

            if rt == RCON:
                c = e.fn.con[ref_val(r)]
                n = c.bits
                check(c.type == CBITS)
                if is_xsel(i.op):
                    check(n == 0)
                    return Arm64Registers.XZR if k == KL else Arm64Registers.WZR

                if i.op in LOGICAL_OPS:
                    n &= MASK64 if k == KL else MASK32
                    check(arm64_logimm(n, k))
                    return n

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
            return _reg(IP1 if kbase(k) == 0 else V31, k)

        if kind == 'M':
            r = i.to if sp.arg == '=' else (i.arg0 if sp.arg == '0' else i.arg1)
            rt = rtype(r)
            if rt == RTMP:
                check(is_reg(r))
                return Arm64MemOffset(_reg(ref_val(r), KL), 0)

            if rt == RSLOT:
                return Arm64MemOffset(_X29, self._slot(r, e))

            if rt == RMEM:
                m = e.fn.mem[ref_val(r)]
                if (ro := mem_reg_operand(m)) is not None:
                    base_r, idx_r, sh = ro
                    return Arm64MemReg(_reg(base_r, KL), _reg(idx_r, KL), sh)
                base, off = mem_operand(m)
                return Arm64MemOffset(_reg(base, KL), off)

            return die('todo (arm emit): unhandled ref')

        return sp.arg

    def _emitf(self, s: str, i: Ins, e: Arm64EmitEnv) -> None:
        lines = _TEMPLATES.get(s)
        if lines is None:
            lines = _TEMPLATE_CACHE.populate(s)
        for mnemonic, specs in lines:
            ns = len(specs)
            if ns == 3:
                ops: tuple[ta.Any, ...] = (
                    self._operand(specs[0], i, e),
                    self._operand(specs[1], i, e),
                    self._operand(specs[2], i, e),
                )
            elif ns == 2:
                ops = (self._operand(specs[0], i, e), self._operand(specs[1], i, e))
            elif ns == 1:
                ops = (self._operand(specs[0], i, e),)
            elif ns == 4:
                ops = (
                    self._operand(specs[0], i, e),
                    self._operand(specs[1], i, e),
                    self._operand(specs[2], i, e),
                    self._operand(specs[3], i, e),
                )
            else:
                ops = tuple(self._operand(sp, i, e) for sp in specs)
            self._emit_ops(mnemonic, ops)

    def _loadaddr_asm(self, c: Con, rn: Arm64Register) -> None:
        emit = self._emit
        name = symbol_name(self._target, self._strings.str_(c.sym.id))
        if c.sym.type == SGLO:
            # (`adrp R, S` and `add R, R, #:lo12:S`, or their @page/@pageoff spellings: the same instructions)
            emit('adrp', rn, SymbolRef(name, c.bits, SymbolRefModifier.PAGE))
            emit('add', rn, rn, SymbolRef(name, c.bits, SymbolRefModifier.PAGEOFF))

        elif c.sym.type in (SEXTTHR, STHR):
            if self._target.apple:
                emit('adrp', rn, SymbolRef(name, 0, SymbolRefModifier.TLVP_PAGE))
                emit('ldr', rn, Arm64MemOffset(rn, SymbolRef(name, 0, SymbolRefModifier.TLVP_PAGEOFF)))
            elif c.sym.type == SEXTTHR:
                check(c.bits == 0)
                scr = Arm64Registers.X18 if rn is _X17 else _X17
                emit('mrs', rn, Arm64SysReg.TPIDR_EL0)
                emit('adrp', scr, SymbolRef(name, 0, SymbolRefModifier.GOTTPREL_PAGE))
                emit('ldr', scr, Arm64MemOffset(scr, SymbolRef(name, 0, SymbolRefModifier.GOTTPREL_LO12)))
                emit('add', rn, rn, scr)
            else:
                emit('mrs', rn, Arm64SysReg.TPIDR_EL0)
                emit('add', rn, rn, SymbolRef(name, c.bits, SymbolRefModifier.TPREL_HI12))
                emit('add', rn, rn, SymbolRef(name, c.bits, SymbolRefModifier.TPREL_LO12_NC))

        elif c.sym.type == SEXT:
            # qbe 80d745c: an extern's offset is added after the GOT load (isel splits it off), never folded in here
            check(c.bits == 0)
            emit('adrp', rn, SymbolRef(name, 0, SymbolRefModifier.GOT_PAGE))
            emit('ldr', rn, Arm64MemOffset(rn, SymbolRef(name, 0, SymbolRefModifier.GOT_PAGEOFF)))

        else:
            die('unreachable')

    def _loadcon(self, c: Con, r: int, k: int, e: Arm64EmitEnv) -> None:
        emit = self._emit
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
            emit('mov', rn, n)
        else:
            ops = movwide_ops(n, w)
            if w and e.use_pool and len(ops) >= 3:
                pid = e.pool_entry(n & MASK64)
                self._rec = None  # PC-relative patch: never memoize
                self._asm.emit('ldr', rn, self._lit_label(pid))
                return

            for mnem, imm16, sh in ops:
                emit(mnem, rn, Arm64ShiftedImmediate(imm16, sh))

    def _emit_addr(self, i: Ins, e: Arm64EmitEnv) -> None:
        emit = self._emit
        check(rtype(i.arg0) == RSLOT)
        rn = _reg(ref_val(i.to), KL)
        s = self._slot(i.arg0, e)
        if s <= 4095:
            emit('add', rn, _X29, s)

        elif s <= 65535:
            emit('mov', rn, s)
            emit('add', rn, _X29, rn)

        else:
            emit('mov', rn, s & 0xFFFF)
            emit('movk', rn, Arm64ShiftedImmediate(s >> 16, 16))
            emit('add', rn, _X29, rn)

    def _emit_call_con(self, i: Ins, e: Arm64EmitEnv) -> None:
        c = e.fn.con[ref_val(i.arg0)]
        if c.type != CADDR or (c.sym.type & STHR) or c.bits:
            die('invalid call argument')
        self._emit('bl', SymbolRef(symbol_name(self._target, self._strings.str_(c.sym.id))))

    def _emit_dbgloc(self, i: Ins, e: Arm64EmitEnv) -> None:
        self._rec = None
        self._out.dbgloc(ref_val(i.arg0), ref_val(i.arg1))

    def _emit_retaddr(self, i: Ins, e: Arm64EmitEnv) -> None:
        check(is_reg(i.to))
        self._emit('ldr', _reg(ref_val(i.to), KL), Arm64MemOffset(_X29, 8))

    def _emit_readtp(self, i: Ins, e: Arm64EmitEnv) -> None:
        check(is_reg(i.to))
        sysreg = Arm64SysReg.TPIDRRO_EL0 if self._target.apple else Arm64SysReg.TPIDR_EL0
        self._emit('mrs', _reg(ref_val(i.to), KL), sysreg)

    def _emit_casb(self, i: Ins, e: Arm64EmitEnv) -> None:
        emit = self._emit
        check((req(i.to, R) or is_reg(i.to)) and is_reg(i.arg0))
        addr_m = Arm64MemOffset(_reg(ref_val(i.arg0), KL), 0)
        w17 = Arm64Registers.W17
        if self._target.lse:
            if i.op == O.casb:
                exp = e.fn.con[ref_val(i.arg1)].bits
                emit('mov', w17, exp)
                emit('casalb', w17, Arm64Registers.WZR, addr_m)
                emit('cmp', w17, exp)
            else:
                check(is_reg(i.arg1))
                des_r = _reg(ref_val(i.arg1), KW)
                # isel packs (expected << 8) | desired. casalb uses Rs[7:0] as expected, Rt[7:0] as desired.
                emit('lsr', w17, des_r, 8)
                emit('casalb', w17, des_r, addr_m)
                emit('cmp', w17, des_r, Arm64RegShift(Arm64ShiftKind.LSR, 8))
            if not req(i.to, R):
                emit('cset', _reg(ref_val(i.to), KW), Arm64Condition.EQ)
            return

        emit('ldaxrb', w17, addr_m)
        if i.op == O.casb:
            exp = e.fn.con[ref_val(i.arg1)].bits
            des_r = Arm64Registers.WZR
            emit('cmp', w17, exp)
        else:
            check(is_reg(i.arg1))
            des_r = _reg(ref_val(i.arg1), KW)
            # isel packs (expected << 8) | desired. stlxrb consumes just the low byte.
            emit('cmp', w17, des_r, Arm64RegShift(Arm64ShiftKind.LSR, 8))
        emit('b.ne', 12)
        emit('stlxrb', w17, des_r, addr_m)
        emit('cbnz', w17, -16)
        if not req(i.to, R):
            emit('cset', _reg(ref_val(i.to), KW), Arm64Condition.EQ)

    def _emit_atomic_rmw(self, i: Ins, e: Arm64EmitEnv) -> None:
        check((req(i.to, R) or is_reg(i.to)) and is_reg(i.arg0) and is_reg(i.arg1))
        emit = self._emit
        op = i.op
        is_add = op >= O.xaddb
        idx = (op - O.xaddb) if is_add else (op - O.xchgb)
        sfx = ('b', 'h', '', '')[idx]
        k = KL if idx == 3 else KW
        val_r = _reg(ref_val(i.arg0), k)
        addr_m = Arm64MemOffset(_reg(ref_val(i.arg1), KL), 0)
        if req(i.to, R):
            # ARMv8.1 LSE disables acquire ordering when Rt is wzr/xzr; use reserved scratch IP1 (w17/x17).
            dst_r = Arm64Registers.X17 if k == KL else Arm64Registers.W17
        else:
            dst_r = _reg(ref_val(i.to), k)
        if self._target.lse:
            emit(('ldaddal' if is_add else 'swpal') + sfx, val_r, dst_r, addr_m)
            return
        w17 = Arm64Registers.W17
        r17 = Arm64Registers.X17 if k == KL else w17
        if not is_add:
            load_dst = r17 if req(i.to, R) else dst_r
            if not req(i.to, R):
                check(ref_val(i.to) != ref_val(i.arg0) and ref_val(i.to) != ref_val(i.arg1))
            emit(f'ldaxr{sfx}', load_dst, addr_m)
            emit(f'stlxr{sfx}', w17, val_r, addr_m)
            emit('cbnz', w17, -8)
        else:
            check(not req(i.to, R) and ref_val(i.to) != ref_val(i.arg0) and ref_val(i.to) != ref_val(i.arg1))
            emit(f'ldaxr{sfx}', r17, addr_m)
            emit('add', dst_r, r17, val_r)
            emit(f'stlxr{sfx}', w17, dst_r, addr_m)
            emit('cbnz', w17, -12)
            emit('sub', dst_r, dst_r, val_r)

    def _emit_xcmpxchg(self, i: Ins, e: Arm64EmitEnv) -> None:
        check(is_reg(i.arg0) and is_reg(i.arg1))
        emit = self._emit
        idx = i.op - O.xcmpxchgb
        sfx = ('b', 'h', '', '')[idx]
        k = KL if idx == 3 else KW
        addr_m = Arm64MemOffset(_reg(ref_val(i.arg0), KL), 0)
        des_r = _reg(ref_val(i.arg1), k)
        r0 = Arm64Registers.X0 if k == KL else Arm64Registers.W0
        if self._target.lse:
            emit(f'casal{sfx}', r0, des_r, addr_m)
            return
        w17 = Arm64Registers.W17
        r17 = Arm64Registers.X17 if k == KL else w17
        emit(f'ldaxr{sfx}', r17, addr_m)
        emit('cmp', r17, r0)
        emit('b.ne', 16)
        emit(f'stlxr{sfx}', w17, des_r, addr_m)
        emit('cbnz', w17, -16)
        emit('b', 8)
        emit('mov', r0, r17)

    def _emit_jtaddr(self, i: Ins, e: Arm64EmitEnv) -> None:
        check(is_reg(i.to))
        self._rec = None  # PC-relative patch: never memoize
        self._asm.emit('adr', _reg(ref_val(i.to), KL), self._jt_label(rsval(i.arg0)))

    def _emit_vec(self, i: Ins, e: Arm64EmitEnv) -> None:
        emit = self._emit
        op = i.op
        if op == O.vsplatl:
            check(is_reg(i.arg0))
            emit('dup', _V2D[vreg_idx(i.to)], _reg(ref_val(i.arg0), KL))
            return

        if op == O.vsplatd:
            emit('dup', _V2D[vreg_idx(i.to)], _VD0[vreg_idx(i.arg0)])
            return

        if op == O.vsplatw:
            check(is_reg(i.arg0))
            emit('dup', _V4S[vreg_idx(i.to)], _reg(ref_val(i.arg0), KW))
            return

        if op == O.vsplats:
            emit('dup', _V4S[vreg_idx(i.to)], _VS0[vreg_idx(i.arg0)])
            return

        if op == O.vsplath:
            check(is_reg(i.arg0))
            emit('dup', _V8H[vreg_idx(i.to)], _reg(ref_val(i.arg0), KW))
            return

        if op == O.vsplatb:
            check(is_reg(i.arg0))
            emit('dup', _V16B[vreg_idx(i.to)], _reg(ref_val(i.arg0), KW))
            return

        if op == O.vredaddd:
            emit('faddp', _reg(ref_val(i.to), KD), _V2D[vreg_idx(i.arg0)])
            return

        if op == O.vredadds:
            s = vreg_idx(i.arg0)
            emit('faddp', _V4S[31], _V4S[s], _V4S[s])
            emit('faddp', _reg(ref_val(i.to), KS), _V2S[31])
            return

        if op == O.vredaddw:
            check(is_reg(i.to))
            emit('addv', _S31, _V4S[vreg_idx(i.arg0)])
            emit('mov', _reg(ref_val(i.to), KW), _VS0[31])
            return

        if op == O.vredaddh:
            check(is_reg(i.to))
            emit('addv', _H31, _V8H[vreg_idx(i.arg0)])
            emit('umov', _reg(ref_val(i.to), KW), _VH0[31])
            return

        if op == O.vredaddb:
            check(is_reg(i.to))
            emit('addv', _B31, _V16B[vreg_idx(i.arg0)])
            emit('umov', _reg(ref_val(i.to), KW), _VB0[31])
            return

        if (red_mn := VEC_RED_INT_OPS.get(op)) is not None:
            check(is_reg(i.to))
            to = _reg(ref_val(i.to), KL)
            s = vreg_idx(i.arg0)
            emit('mov', to, _VD0[s])
            emit('mov', _X17, _VD1[s])
            emit(red_mn, to, to, _X17)
            return

        if (red_mn := VEC_RED_BIT32_OPS.get(op)) is not None:
            check(is_reg(i.to))
            to_w = _reg(ref_val(i.to), KW)
            s = vreg_idx(i.arg0)
            emit('ext', _V16B[31], _V16B[s], _V16B[s], 8)
            emit(red_mn, _V16B[31], _V16B[s], _V16B[31])
            emit('mov', to_w, _VS0[31])
            emit('mov', _W17, _VS1[31])
            emit(red_mn, to_w, to_w, _W17)
            return

        if (red_mn := VEC_RED_BIT16_OPS.get(op)) is not None:
            check(is_reg(i.to))
            to_x = _reg(ref_val(i.to), KL)
            to_w = _reg(ref_val(i.to), KW)
            s = vreg_idx(i.arg0)
            emit('ext', _V16B[31], _V16B[s], _V16B[s], 8)
            emit(red_mn, _V16B[31], _V16B[s], _V16B[31])
            emit('mov', to_x, _VD0[31])
            emit('lsr', _X17, to_x, 32)
            emit(red_mn, to_w, to_w, _W17)
            emit('lsr', _W17, to_w, 16)
            emit(red_mn, to_w, to_w, _W17)
            return

        if (red_mn := VEC_RED_BIT8_OPS.get(op)) is not None:
            check(is_reg(i.to))
            to_x = _reg(ref_val(i.to), KL)
            to_w = _reg(ref_val(i.to), KW)
            s = vreg_idx(i.arg0)
            emit('ext', _V16B[31], _V16B[s], _V16B[s], 8)
            emit(red_mn, _V16B[31], _V16B[s], _V16B[31])
            emit('mov', to_x, _VD0[31])
            emit('lsr', _X17, to_x, 32)
            emit(red_mn, to_w, to_w, _W17)
            emit('lsr', _W17, to_w, 16)
            emit(red_mn, to_w, to_w, _W17)
            emit('lsr', _W17, to_w, 8)
            emit(red_mn, to_w, to_w, _W17)
            return

        if (un := VEC_UNARY_OPS.get(op)) is not None:
            mnem, arr = un
            regs = _VARR_REGS[arr]
            emit(mnem, regs[vreg_idx(i.to)], regs[vreg_idx(i.arg0)])
            return

        if (wld := VEC_LOAD_WIDEN.get(op)) is not None:
            check(is_reg(i.arg0))
            sz, steps = wld
            d = vreg_idx(i.to)
            addr_m = Arm64MemOffset(_reg(ref_val(i.arg0), KL), 0)
            if sz == 8:
                emit('ldr', _reg(ref_val(i.to), KD), addr_m)
            elif sz == 4:
                emit('ldr', _reg(ref_val(i.to), KS), addr_m)
            else:
                emit('ldrh', _W17, addr_m)
                emit('fmov', _reg(ref_val(i.to), KS), _W17)
            for mnem, dst_arr, src_arr in steps:
                emit(mnem, _VARR_REGS[dst_arr][d], _VARR_REGS[src_arr][d])
            return

        if (nst := VEC_STORE_NARROW.get(op)) is not None:
            check(is_reg(i.arg1))
            sz, steps = nst
            src_idx = vreg_idx(i.arg0)
            addr_m = Arm64MemOffset(_reg(ref_val(i.arg1), KL), 0)
            for mnem, dst_arr, src_arr in steps:
                emit(mnem, _VARR_REGS[dst_arr][31], _VARR_REGS[src_arr][src_idx])
                src_idx = 31
            emit('str', _D31 if sz == 8 else _S31, addr_m)
            return

        if op == O.vswtofd:
            d = vreg_idx(i.to)
            s = vreg_idx(i.arg0)
            emit('xtn', _V2S[31], _V2D[s])
            emit('sxtl', _V2D[31], _V2S[31])
            emit('scvtf', _V2D[d], _V2D[31])
            return

        if op == O.vdtosiw:
            d = vreg_idx(i.to)
            s = vreg_idx(i.arg0)
            emit('fcvtzs', _V2D[31], _V2D[s])
            emit('xtn', _V2S[31], _V2D[31])
            emit('sxtl', _V2D[d], _V2S[31])
            return

        if (sh := VEC_SHIFT_OPS.get(op)) is not None:
            mnem, arr = sh
            check(rtype(i.arg1) == RCON)
            c = e.fn.con[ref_val(i.arg1)]
            check(c.type == CBITS)
            regs = _VARR_REGS[arr]
            emit(mnem, regs[vreg_idx(i.to)], regs[vreg_idx(i.arg0)], c.bits)
            return

        if op == O.copy:
            emit('mov', _V16B[vreg_idx(i.to)], _V16B[vreg_idx(i.arg0)])
            return

        if op == O.swap:
            a, b = vreg_idx(i.arg0), vreg_idx(i.arg1)
            emit('mov', _V16B[31], _V16B[a])
            emit('mov', _V16B[a], _V16B[b])
            emit('mov', _V16B[b], _V16B[31])
            return

        mnem, arr = VEC_BIN_OPS[op]
        regs = _VARR_REGS[arr]
        emit(mnem, regs[vreg_idx(i.to)], regs[vreg_idx(i.arg0)], regs[vreg_idx(i.arg1)])

    def _sp_add(self, mnemonic: str, n: int) -> None:
        # `add`/`sub sp, sp, n` for a frame adjustment: an immediate, or through x16 when it is too big for one
        emit = self._emit
        if n <= 4095:
            emit(mnemonic, _SP, _SP, n)

        elif n <= 65535:
            emit('mov', _X16, n)
            emit(mnemonic, _SP, _SP, _X16)

        else:
            emit('mov', _X16, n & 0xFFFF)
            emit('movk', _X16, Arm64ShiftedImmediate(n >> 16, 16))
            emit(mnemonic, _SP, _SP, _X16)

    def _ref_key(self, r: Ref, e: Arm64EmitEnv) -> ta.Hashable:
        """
        The part of an Ins's memo key (asmemit.py) for a ref that is not a temporary: what emitting the Ins reads
        through the ref - a constant's bits, a slot's offset from the frame pointer - or None for what is not to be
        keyed on (`con_key`). Nothing is raised here: the key of a ref with something wrong about it is None, and
        `_emitins` is left to find it, if it looks.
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
                m = e.fn.mem[ref_val(r)]
                if (ro := mem_reg_operand(m)) is not None:
                    base_r, idx_r, sh = ro
                    return (RMEM, 'reg', base_r, idx_r, sh)
                base, off = mem_operand(m)
                if 0 <= base < 64:
                    return (((off << 6) | base) << 3) | 3
                return (RMEM, base, off)
            return (t, ref_val(r))
        except Exception:  # noqa: BLE001
            return None

    def _emit_epilogue_asm(self, e: Arm64EmitEnv, omit_fp: bool, rclob_plan: list[tuple[str, int, int, int]]) -> None:
        emit = self._emit
        emit_cfi = self._options.emit_eh_frame
        if not omit_fp:
            if emit_cfi:
                self._out.record_cfi(CfiRememberState())

            for kind, a, b_arg, off in rclob_plan:
                if kind == 'pair':
                    rk = KD if a >= V0 else KL
                    emit('ldp', _reg(a, rk), _reg(b_arg, rk), Arm64MemOffset(_X29, off))
                    if emit_cfi:
                        self._out.record_cfi(CfiRestore(_arm64_dwarf_reg(a)))
                        self._out.record_cfi(CfiRestore(_arm64_dwarf_reg(b_arg)))

                else:
                    i = Ins(O.load, KD if a >= V0 else KL, TMP(a), SLOT(b_arg), R)
                    self._emitins(i, e)
                    if emit_cfi:
                        self._out.record_cfi(CfiRestore(_arm64_dwarf_reg(a)))

            if e.fn.dynalloc:
                emit('mov', _SP, _X29)

            o = e.frame + 16
            if e.fn.vararg and not self._target.apple:
                o += 192

            if o <= 504:
                emit('ldp', _X29, _X30, Arm64MemPostIndex(_SP, o))
                if emit_cfi:
                    self._out.record_cfi(CfiDefCfa(31, 0))
                    self._out.record_cfi(CfiRestore(29))
                    self._out.record_cfi(CfiRestore(30))

            else:
                emit('ldp', _X29, _X30, Arm64MemPostIndex(_SP, 16))
                if emit_cfi:
                    self._out.record_cfi(CfiDefCfa(31, o - 16))
                    self._out.record_cfi(CfiRestore(29))
                    self._out.record_cfi(CfiRestore(30))

                self._sp_add('add', o - 16)
                if emit_cfi:
                    self._out.record_cfi(CfiDefCfa(31, 0))

        emit('ret')
        if emit_cfi and not omit_fp:
            self._out.record_cfi(CfiRestoreState())

    def _emit_cold_tramp_asm(
            self,
            tr: ColdTramp,
            lbl: Label,
            e: Arm64EmitEnv,
            omit_fp: bool,
            rclob_plan: list[tuple[str, int, int, int]],
    ) -> None:
        emit = self._emit
        fn = e.fn
        check(not omit_fp)
        save_sz = 512 if tr.uses_fpr else 256
        self._asm.buffer.bind(lbl)
        emit('sub', _SP, _SP, save_sz)
        mask = tr.live_regs
        sparse = tr.sparse_regs
        for k in range(15):
            r_lo = R0 + 2 * k
            r_hi = r_lo + 1
            want_lo = not sparse or bool(mask & (1 << r_lo))
            want_hi = not sparse or bool(mask & (1 << r_hi))
            if want_lo and want_hi:
                emit('stp', _REGISTERS[f'x{2 * k}'], _REGISTERS[f'x{2 * k + 1}'], Arm64MemOffset(_SP, 8 * r_lo))
            elif want_lo:
                emit('str', _REGISTERS[f'x{2 * k}'], Arm64MemOffset(_SP, 8 * r_lo))
            elif want_hi:
                emit('str', _REGISTERS[f'x{2 * k + 1}'], Arm64MemOffset(_SP, 8 * r_hi))
        if not tr.is_ret or not sparse or (mask & (1 << LR)):
            emit('str', _X30, Arm64MemOffset(_SP, 248))
        if tr.uses_fpr:
            for k in range(15):
                r_lo = V0 + 2 * k
                r_hi = r_lo + 1
                want_lo = not sparse or bool(mask & (1 << r_lo))
                want_hi = not sparse or bool(mask & (1 << r_hi))
                if want_lo and want_hi:
                    emit('stp', _REGISTERS[f'd{2 * k}'], _REGISTERS[f'd{2 * k + 1}'], Arm64MemOffset(_SP, 8 * r_lo))
                elif want_lo:
                    emit('str', _REGISTERS[f'd{2 * k}'], Arm64MemOffset(_SP, 8 * r_lo))
                elif want_hi:
                    emit('str', _REGISTERS[f'd{2 * k + 1}'], Arm64MemOffset(_SP, 8 * r_hi))
            if not sparse or (mask & (1 << V30)):
                emit('str', _REGISTERS['d30'], Arm64MemOffset(_SP, 504))

        emit('mov', Arm64Registers.X1, _X29)
        emit('add', Arm64Registers.X2, _SP, 0)
        emit('mov', Arm64Registers.W3, Arm64Registers.W17)

        c_ctx = fn.con[ref_val(tr.ctx)]
        if tr.ctx_indirect:
            check(c_ctx.type == CADDR)
            self._loadaddr_asm(c_ctx, Arm64Registers.X0)
            emit('ldr', Arm64Registers.X0, Arm64MemOffset(Arm64Registers.X0, 0))
        else:
            self._loadcon(c_ctx, R0, KL, e)

        c_h = fn.con[ref_val(tr.handler)]
        if tr.handler_indirect:
            check(c_h.type == CADDR)
            self._loadaddr_asm(c_h, _X16)
            emit('ldr', _X16, Arm64MemOffset(_X16, 0))
            emit('blr', _X16)
        elif c_h.type == CADDR:
            if (c_h.sym.type & STHR) or c_h.bits:
                die('invalid coldmap handler')
            emit('bl', SymbolRef(symbol_name(self._target, self._strings.str_(c_h.sym.id))))
        else:
            check(c_h.type == CBITS)
            self._loadcon(c_h, IP0, KL, e)
            emit('blr', _X16)

        if tr.is_ret:
            if not fn.dynalloc:
                emit('add', _SP, _SP, save_sz)
            self._emit_epilogue_asm(e, omit_fp, rclob_plan)
        else:
            emit('ldr', _X30, Arm64MemOffset(_SP, 248))
            emit('add', _SP, _SP, save_sz)
            emit('ret')

    def arm64_asmemitfn(self, fn: Fn) -> None:  # noqa: C901
        asm = self._asm
        emit = self._emit
        e = Arm64EmitEnv(fn)
        e.use_pool = self._can_use_pool(fn)
        if self._target.apple:
            e.fn.lnk.align = 4
        self._out.begin_function(self._target, e.fn.name, e.fn.lnk)
        emit('hint', 34)
        self._framelayout(e)
        omit_fp = self._omit_fp(e)
        rclob_plan = [] if omit_fp else self._rclob_plan(e)

        emit_cfi = self._options.emit_eh_frame
        cfa_sp_off = 0
        if e.fn.vararg and not self._target.apple:
            for n in range(7, -1, -1):
                emit('str', _REGISTERS[f'q{n}'], Arm64MemPreIndex(_SP, -16))
                cfa_sp_off += 16
                if emit_cfi:
                    self._out.record_cfi(CfiDefCfaOffset(cfa_sp_off))

            for n in range(7, -1, -2):
                emit('stp', _REGISTERS[f'x{n - 1}'], _REGISTERS[f'x{n}'], Arm64MemPreIndex(_SP, -16))
                cfa_sp_off += 16
                if emit_cfi:
                    self._out.record_cfi(CfiDefCfaOffset(cfa_sp_off))

        if not omit_fp:
            cfa_off = cfa_sp_off + e.frame + 16
            if e.frame + 16 <= 512:
                emit('stp', _X29, _X30, Arm64MemPreIndex(_SP, -(e.frame + 16)))

            else:
                self._sp_add('sub', e.frame)
                if emit_cfi:
                    self._out.record_cfi(CfiDefCfaOffset(cfa_sp_off + e.frame))

                emit('stp', _X29, _X30, Arm64MemPreIndex(_SP, -16))

            if emit_cfi:
                self._out.record_cfi(CfiDefCfaOffset(cfa_off))
                self._out.record_cfi(CfiOffset(29, cfa_off))
                self._out.record_cfi(CfiOffset(30, cfa_off - 8))

            emit('mov', _X29, _SP)
            if emit_cfi:
                self._out.record_cfi(CfiDefCfaRegister(29))
            for kind, a, b_arg, off in rclob_plan:
                if kind == 'pair':
                    rk = KD if a >= V0 else KL
                    emit('stp', _reg(a, rk), _reg(b_arg, rk), Arm64MemOffset(_X29, off))
                    if emit_cfi:
                        self._out.record_cfi(CfiOffset(_arm64_dwarf_reg(a), cfa_off - off))
                        self._out.record_cfi(CfiOffset(_arm64_dwarf_reg(b_arg), cfa_off - (off + 8)))
                else:
                    i = Ins(O.stored if a >= V0 else O.storel, 0, R, TMP(a), SLOT(b_arg))
                    self._emitins(i, e)
                    if emit_cfi:
                        slot_off = self._slot(SLOT(b_arg), e)
                        self._out.record_cfi(CfiOffset(_arm64_dwarf_reg(a), cfa_off - slot_off))

        def slot_offset(ref: Ref) -> int:
            return self._slot(ref, e)

        tramp_of_site: dict[int, int] = {}
        tramps: list[ColdTramp] = []
        cm_labels: list[Label] = []
        if fn.cold_sites:
            tramp_of_site, tramps = plan_coldmaps(
                self._target,
                fn,
                slot_offset,
                FPR_MASK,
                stackmap_sink=self._stackmap_sink,
            )
            cm_labels = [Label() for _ in tramps]
            self._out.record_stackmaps(
                fn.name,
                {fn.cold_sites[sidx].site_id: tuple(fn.cold_sites[sidx].locs) for sidx in tramp_of_site},
            )

        inline_jt, dup_ids, dead_ids = self._plan_arm64_tail_dup(e, rclob_plan)
        tb_off = self._block_max_offsets(e, dup_ids)

        # The memo of what an Ins assembles to (asmemit.py). The key is the Ins - its op, its class, its refs: a
        # temporary's number, and of any other ref what `_ref_key` says - and that, and whether the target is apple's
        # (the memo's flavor), are all `_emitins` reads to write its instructions.
        memo: InsMemo = ins_memo(self._emit_state, ('arm64', self._target.apple, self._target.lse, e.use_pool))
        buf = asm.buffer

        jtables: list[tuple[Label, list[Blk]]] = []
        emitted_jts: set[int] = set()

        def _emit_blk_body_asm(blk: Blk, *, skip_dbgloc: bool) -> None:
            run_data: bytearray | None = None
            paired = pair_block(blk.ins, e.fn, slot_offset, blk)
            for item in (blk.ins if paired is None else paired):
                if isinstance(item, MemPair):
                    mnem = 'stp' if item.is_store else ('ldpsw' if item.signed_word else 'ldp')
                    zreg = Arm64Registers.WZR if item.cls == KW else Arm64Registers.XZR
                    r1 = zreg if item.r1 == XZR_REG else _reg(item.r1, item.cls)
                    r2 = zreg if item.r2 == XZR_REG else _reg(item.r2, item.cls)
                    emit(mnem, r1, r2, Arm64MemOffset(_reg(item.base, KL), item.off))
                    run_data = None
                    continue

                if isinstance(item, MulAcc):
                    emit(
                        'msub' if item.is_sub else 'madd',
                        _reg(item.rd, item.cls),
                        _reg(item.rn, item.cls),
                        _reg(item.rm, item.cls),
                        _reg(item.ra, item.cls),
                    )
                    run_data = None
                    continue

                i = item
                if i.op == O.dbgloc:
                    if not skip_dbgloc:
                        self._out.dbgloc(ref_val(i.arg0), ref_val(i.arg1))
                        run_data = None
                    continue

                if i.op == O.coldmap:
                    sidx = rsval(i.arg0)
                    site = fn.cold_sites[sidx]
                    sid = site.site_id & 0xFFFFFFFF
                    if sid <= 0xFFFF:
                        emit('mov', Arm64Registers.W17, sid)
                    else:
                        emit('movz', Arm64Registers.W17, Arm64ShiftedImmediate(sid & 0xFFFF, 0))
                        emit('movk', Arm64Registers.W17, Arm64ShiftedImmediate(sid >> 16, 16))
                    asm.emit('b' if site.is_ret else 'bl', cm_labels[tramp_of_site[sidx]])
                    run_data = None
                    continue

                if i.op == O.jtaddr:
                    self._emit_jtaddr(i, e)
                    run_data = None
                    continue

                op_i = i.op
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
            rn = _reg(self._jzreg(tb, KL, e), KL)
            emit('br', rn)
            jid = tb.jmp.bit
            tgts = tb.targets or []
            jlbl = self._jt_label(jid)
            if inline_jt:
                buf.bind(jlbl)
                for t in tgts:
                    tlbl = self._label(t)

                    def _patch_jt_entry_inline(
                            pc: int,
                            resolve: ta.Callable[[Label], int],
                            _t: Label = tlbl,
                            _base: Label = jlbl,
                    ) -> bytes:
                        return _PACK_I32(resolve(_t) - resolve(_base))

                    buf.put_patch(4, _patch_jt_entry_inline)
                return

            if jid not in emitted_jts:
                emitted_jts.add(jid)
                jtables.append((jlbl, tgts))

        def _emit_b_or_dup_asm(dst: Blk | None) -> None:
            if dst is not None and id(dst) in dup_ids:
                _emit_blk_body_asm(dst, skip_dbgloc=True)
                if dst.jmp.type == J.ret0:
                    self._emit_epilogue_asm(e, omit_fp, rclob_plan)
                else:
                    _emit_jmptab_asm(dst)
            else:
                asm.emit('b', self._label(dst))

        abort = self._check_abort
        blk_i = 0
        b: Blk | None = e.fn.start
        while b is not None:
            if abort is not None and (blk_i & 127) == 0:
                abort()
            blk_i += 1
            if id(b) in dead_ids:
                b = b.link
                continue
            # (every block gets its label - binding one costs no code - where the text writes only those jumped to)
            buf.bind(self._label(b))
            _emit_blk_body_asm(b, skip_dbgloc=False)

            if b.ins and b.ins[-1].op == O.coldmap and fn.cold_sites[rsval(b.ins[-1].arg0)].is_ret:
                b = b.link
                continue
            jt = b.jmp.type
            if jt == J.hlt:
                emit('brk', 1000)

            elif jt == J.ret0:
                self._emit_epilogue_asm(e, omit_fp, rclob_plan)

            elif jt == J.jmp:
                if b.s1 is not b.link:
                    _emit_b_or_dup_asm(b.s1)

            elif jt == J.jmptab:
                _emit_jmptab_asm(b)

            else:
                n, target, other = branch_targets(b)
                dest = self._label(target)
                if jt in JZERO:
                    mns, jk = JZERO[jt]
                    rn = _reg(self._jzreg(b, jk, e), jk)
                    asm.emit(mns[n], rn, dest)

                elif jt in JTBIT:
                    mns, bccs = JTBIT[jt]
                    bit_idx = b.jmp.bit
                    jk = KW if bit_idx < 32 else KL
                    rn = _reg(self._jzreg(b, jk, e), jk)
                    if self._tbz_in_range(tb_off, b, target):
                        asm.emit(mns[n], rn, bit_idx, dest)
                    else:
                        emit('tst', rn, 1 << bit_idx)
                        asm.emit(f'b.{bccs[n]}', dest)

                else:
                    c = jt - JJF
                    if c < 0 or c > NCMP:
                        die(f'unhandled jump {jt}')
                    asm.emit(_BCC[c][n], dest)

                if other is not b.link:
                    _emit_b_or_dup_asm(other)

            b = b.link

        for tr, tlbl in zip(tramps, cm_labels):
            self._emit_cold_tramp_asm(tr, tlbl, e, omit_fp, rclob_plan)

        self._emit_state[Id0Key] += e.fn.nblk
        if e.pool_order:
            asm.align(8)
            for pid, val in enumerate(e.pool_order):
                buf.bind(self._lit_label(pid))
                self._put(val.to_bytes(8, 'little'))

        if jtables:
            asm.align(4)
            for jlbl, tgts in jtables:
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

        self._out.end_function()


def arm64_asmemitfn(
        fn: Fn,
        target: Target,
        strings: StringTable,
        emit_state: EmitState,
        out: AsmOut,
        options: CompileOptions = DEFAULT_OPTIONS,
        stackmap_sink: StackMapSink | None = None,
        check_abort: ta.Callable[[], None] | None = None,
) -> None:
    _Arm64AsmEmitfn(
        target,
        strings,
        emit_state,
        out,
        options=options,
        stackmap_sink=stackmap_sink,
        check_abort=check_abort,
    ).arm64_asmemitfn(fn)


def _arm64_dwarf_reg(r: int) -> int:
    """Map a QBE arm64 register constant (`R0..R28`, `V0..V30`) to its ARM64 DWARF register number."""

    if r >= V0:
        return 64 + (r - V0)
    return r - R0
