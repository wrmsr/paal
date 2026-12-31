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

from ...asm.arm64.assembler import Arm64Assembler
from ...asm.arm64.encoding import encode_arm64
from ...asm.arm64.operands import Arm64Barrier
from ...asm.arm64.operands import Arm64Condition
from ...asm.arm64.operands import Arm64MemOffset
from ...asm.arm64.operands import Arm64MemPostIndex
from ...asm.arm64.operands import Arm64MemPreIndex
from ...asm.arm64.operands import Arm64MemReg
from ...asm.arm64.operands import Arm64RegShift
from ...asm.arm64.operands import Arm64ShiftedImmediate
from ...asm.arm64.operands import Arm64ShiftKind
from ...asm.arm64.operands import Arm64SysReg
from ...asm.arm64.registers import Arm64Register
from ...asm.arm64.registers import Arm64Registers
from ...asm.labels import Label
from ...asm.objfmts.dwarf import CfiDefCfa
from ...asm.objfmts.dwarf import CfiDefCfaOffset
from ...asm.objfmts.dwarf import CfiDefCfaRegister
from ...asm.objfmts.dwarf import CfiOffset
from ...asm.objfmts.dwarf import CfiRememberState
from ...asm.objfmts.dwarf import CfiRestore
from ...asm.objfmts.dwarf import CfiRestoreState
from ...asm.relocations import SymbolRef
from ...asm.relocations import SymbolRefModifier
from ...workers.threads import defer_clean_warm
from ...workers.threads import is_scratch_thread
from ..asmemit import AsmOut
from ..asmemit import InsMemo
from ..asmemit import ins_memo
from ..asmemit import remember
from ..asmemit import symbol_name
from ..bits import MASK32
from ..bits import MASK64
from ..check import check
from ..check import die
from ..emit import ColdTramp
from ..emit import branch_targets
from ..emit import plan_coldmaps
from ..ops import JJF
from ..ops import J
from ..ops import O
from ..ops import is_load
from ..ops import is_store
from ..ops import is_xsel
from ..types import CADDR
from ..types import CBITS
from ..types import KD
from ..types import KL
from ..types import KS
from ..types import KW
from ..types import KX
from ..types import NCMP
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
from ..util import str_
from .emit import _CTOA  # noqa: PLC2701
from .emit import _E  # noqa: PLC2701
from .emit import _V31  # noqa: PLC2701
from .emit import JTBIT
from .emit import JZERO
from .emit import LOGICAL_OPS
from .emit import _Arm64Emitfn  # noqa: PLC2701
from .emit import _rname  # noqa: PLC2701
from .emit import mem_operand
from .emit import mem_reg_operand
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

_BCC: ta.Mapping[int, tuple[str, str]] = frozendict({c: (f'b.{s}', f'b.{n}') for c, (s, n) in _CTOA.items()})

_KOVERRIDES: ta.Mapping[str, int] = frozendict({
    'W': KW,
    'L': KL,
    'S': KS,
    'D': KD,
})


_REGISTER_TABLE = frozendict({
    **{(r, k): _REGISTERS[_rname(r, k)] for r in range(R0, LR + 1) for k in (KX, KW, KL)},
    **{(r, k): _REGISTERS[_rname(r, k)] for r in range(V0, V30 + 1) for k in (KX, KS, KD)},
    **{(_V31, k): _REGISTERS[_rname(_V31, k)] for k in (KS, KD)},
    (SP, KL): _SP,
})


def _reg(r: int, k: int) -> Arm64Register:
    try:
        return _REGISTER_TABLE[r, k]
    except KeyError:
        return _REGISTERS[_rname(r, k)]  # preserve _rname's checks for an invalid register/class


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


_TEMPLATES: dict[str, tuple[tuple[str, tuple[_Spec, ...]], ...]] = {}


def _warm_template(s: str) -> None:
    if s not in _TEMPLATES:
        _TEMPLATES.setdefault(s, _compile(s))


def _get_template(s: str) -> tuple[tuple[str, tuple[_Spec, ...]], ...]:
    lines = _TEMPLATES.get(s)
    if lines is not None:
        return lines
    built = _compile(s)
    if is_scratch_thread():
        defer_clean_warm(_warm_template, s)
        return built
    return _TEMPLATES.setdefault(s, built)


class _Arm64AsmEmitfn(_Arm64Emitfn):
    def __init__(self, ctx: Context, out: AsmOut) -> None:
        super().__init__(ctx)

        self._out = out
        self._asm = ta.cast(Arm64Assembler, out.assembler)
        self._put = self._asm.buffer.put
        self._labels: dict[int, Label] = {}
        self._lit_labels: dict[int, Label] = {}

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

    def _operand(self, sp: _Spec, i: Ins, e: _E) -> ta.Any:
        k = i.cls if sp.k is None else sp.k
        kind = sp.kind
        if kind == '=' or kind == '0':
            r = i.to if kind == '=' else i.arg0
            if (
                    kind == '0' and ref_type(r) == RCON
                    and e.fn.con[ref_val(r)].type == CBITS and e.fn.con[ref_val(r)].bits == 0
            ):
                return Arm64Registers.XZR if k == KL else Arm64Registers.WZR
            check(is_reg(r) or req(r, TMP(_V31)))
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
            return _reg(IP1 if kbase(k) == 0 else _V31, k)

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

    def _emitf(self, s: str, i: Ins, e: _E) -> None:
        lines = _TEMPLATES.get(s)
        if lines is None:
            lines = _get_template(s)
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
        name = symbol_name(self._ctx, str_(self._ctx, c.sym.id))
        if c.sym.type == SGLO:
            # (`adrp R, S` and `add R, R, #:lo12:S`, or their @page/@pageoff spellings: the same instructions)
            emit('adrp', rn, SymbolRef(name, c.bits, SymbolRefModifier.PAGE))
            emit('add', rn, rn, SymbolRef(name, c.bits, SymbolRefModifier.PAGEOFF))

        elif c.sym.type in (SEXTTHR, STHR):
            if self._ctx.T.apple:
                emit('adrp', rn, SymbolRef(name, 0, SymbolRefModifier.TLVP_PAGE))
                emit('ldr', rn, Arm64MemOffset(rn, SymbolRef(name, 0, SymbolRefModifier.TLVP_PAGEOFF)))
            elif c.sym.type == SEXTTHR:
                check(c.bits == 0)
                emit('mrs', rn, Arm64SysReg.TPIDR_EL0)
                emit('adrp', _X16, SymbolRef(name, 0, SymbolRefModifier.GOTTPREL_PAGE))
                emit('ldr', _X16, Arm64MemOffset(_X16, SymbolRef(name, 0, SymbolRefModifier.GOTTPREL_LO12)))
                emit('add', rn, rn, _X16)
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

    def _loadcon(self, c: Con, r: int, k: int, e: _E) -> None:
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
            ops = self._movwide_ops(n, w)
            if w and e.use_pool and len(ops) >= 3:
                pid = e.pool_entry(n & MASK64)
                self._rec = None  # PC-relative patch: never memoize
                self._asm.emit('ldr', rn, self._lit_label(pid))
                return

            for mnem, imm16, sh in ops:
                emit(mnem, rn, Arm64ShiftedImmediate(imm16, sh))

    def _emitins(self, i: Ins, e: _E) -> None:  # noqa: C901
        emit = self._emit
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

            return

        if i.op == O.call and rtype(i.arg0) == RCON:
            c = e.fn.con[ref_val(i.arg0)]
            if c.type != CADDR or (c.sym.type & STHR) or c.bits:
                die('invalid call argument')
            emit('bl', SymbolRef(symbol_name(self._ctx, str_(self._ctx, c.sym.id))))
            return

        if i.op == O.salloc:
            self._emitf('sub sp, sp, %0', i, e)
            if not req(i.to, R):
                self._emitf('mov %=, sp', i, e)
            return

        if i.op == O.dbgloc:
            self._rec = None
            self._out.dbgloc(ref_val(i.arg0), ref_val(i.arg1))
            return

        if i.op == O.retaddr:
            check(is_reg(i.to))
            emit('ldr', _reg(ref_val(i.to), KL), Arm64MemOffset(_X29, 8))
            return

        if i.op == O.readtp:
            check(is_reg(i.to))
            sysreg = Arm64SysReg.TPIDRRO_EL0 if self._ctx.T.apple else Arm64SysReg.TPIDR_EL0
            emit('mrs', _reg(ref_val(i.to), KL), sysreg)
            return

        if i.op in (O.casb, O.xcasb):
            check((req(i.to, R) or is_reg(i.to)) and is_reg(i.arg0))
            addr_m = Arm64MemOffset(_reg(ref_val(i.arg0), KL), 0)
            w17 = Arm64Registers.W17
            if self._ctx.T.lse:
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
            return

        if O.xchgb <= i.op <= O.xaddl:
            self._emit_atomic_rmw_asm(i)
            return

        if O.xcmpxchgb <= i.op <= O.xcmpxchgl:
            self._emit_xcmpxchg_asm(i)
            return

        if is_load(i.op):
            i = self._fixmem(i, 0, e)

        elif is_store(i.op):
            i = self._fixmem(i, 1, e)

        self._emitins_table(i, e)

    def _emit_atomic_rmw_asm(self, i: Ins) -> None:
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
        if self._ctx.T.lse:
            emit(('ldaddal' if is_add else 'swpal') + sfx, val_r, dst_r, addr_m)
            return
        w16 = Arm64Registers.W16
        w17 = Arm64Registers.W17
        r16 = Arm64Registers.X16 if k == KL else w16
        r17 = Arm64Registers.X17 if k == KL else w17
        if not is_add:
            emit(f'ldaxr{sfx}', r17, addr_m)
            emit(f'stlxr{sfx}', w16, val_r, addr_m)
            emit('cbnz', w16, -8)
            if not req(i.to, R):
                emit('mov', dst_r, r17)
        else:
            emit(f'ldaxr{sfx}', r17, addr_m)
            emit('add', r16, r17, val_r)
            emit(f'stlxr{sfx}', w17, r16, addr_m)
            emit('cbnz', w17, -12)
            if not req(i.to, R):
                emit('sub', dst_r, r16, val_r)

    def _emit_xcmpxchg_asm(self, i: Ins) -> None:
        check(is_reg(i.arg0) and is_reg(i.arg1))
        emit = self._emit
        idx = i.op - O.xcmpxchgb
        sfx = ('b', 'h', '', '')[idx]
        k = KL if idx == 3 else KW
        addr_m = Arm64MemOffset(_reg(ref_val(i.arg0), KL), 0)
        des_r = _reg(ref_val(i.arg1), k)
        r0 = Arm64Registers.X0 if k == KL else Arm64Registers.W0
        if self._ctx.T.lse:
            emit(f'casal{sfx}', r0, des_r, addr_m)
            return
        w16 = Arm64Registers.W16
        r17 = Arm64Registers.X17 if k == KL else Arm64Registers.W17
        emit(f'ldaxr{sfx}', r17, addr_m)
        emit('cmp', r17, r0)
        emit('b.ne', 12)
        emit(f'stlxr{sfx}', w16, des_r, addr_m)
        emit('cbnz', w16, -16)
        emit('mov', r0, r17)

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

    def _ref_key(self, r: Ref, e: _E) -> ta.Hashable:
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

    def _emit_epilogue_asm(self, e: _E, omit_fp: bool, rclob_plan: list[tuple[str, int, int, int]]) -> None:
        emit = self._emit
        emit_cfi = bool(self._ctx.options.get('emit_eh_frame'))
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
            if e.fn.vararg and not self._ctx.T.apple:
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
            e: _E,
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
            emit('bl', SymbolRef(symbol_name(self._ctx, str_(self._ctx, c_h.sym.id))))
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
        e = _E(ta.cast(ta.TextIO, None), fn)
        e.use_pool = self._can_use_pool(fn)
        if self._ctx.T.apple:
            e.fn.lnk.align = 4
        self._out.begin_function(self._ctx, e.fn.name, e.fn.lnk)
        emit('hint', 34)
        self._framelayout(e)
        omit_fp = self._omit_fp(e)
        rclob_plan = [] if omit_fp else self._rclob_plan(e)

        emit_cfi = bool(self._ctx.options.get('emit_eh_frame'))
        cfa_sp_off = 0
        if e.fn.vararg and not self._ctx.T.apple:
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
                self._ctx, fn, slot_offset, self._FPR_MASK,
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
        memo: InsMemo = ins_memo(self._ctx, ('arm64', self._ctx.T.apple, self._ctx.T.lse, e.use_pool))
        buf = asm.buffer

        jtables: list[tuple[Label, list[Blk]]] = []
        jt_lbl_by_blk: dict[int, Label] = {}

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

                op_i = i.op
                to = i.to
                a0 = i.arg0
                a1 = i.arg1
                cls_i = i.cls
                if ((to | a0 | a1) >> 6) == 0:
                    key: ta.Hashable = (op_i << 21) | ((cls_i & 7) << 18) | (to << 12) | (a0 << 6) | a1
                elif a1 == 0 and to < 64 and 0 <= cls_i <= 3:
                    k0 = self._ref_key(a0, e)
                    if type(k0) is int and -0x20000000000 <= k0 < 0x20000000000:
                        key = (1 << 58) | (op_i << 50) | (cls_i << 48) | (to << 42) | (k0 & 0x3FFFFFFFFFF)
                    else:
                        key = ((op_i << 4) | (cls_i & 0xF), to << 3, k0, 0)
                elif to == 0 and a0 < 64 and 0 <= cls_i <= 3:
                    k1 = self._ref_key(a1, e)
                    if type(k1) is int and -0x20000000000 <= k1 < 0x20000000000:
                        key = (2 << 58) | (op_i << 50) | (cls_i << 48) | (a0 << 42) | (k1 & 0x3FFFFFFFFFF)
                    else:
                        key = ((op_i << 4) | (cls_i & 0xF), 0, a0 << 3, k1)
                elif to < 64 and a0 < 64 and 0 <= cls_i <= 3:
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
            rn = _reg(self._jzreg(tb, KW, e), KW)
            tgts = tb.targets or []
            if inline_jt:
                jlbl = Label()
                asm.emit('adr', _X16, jlbl)
                emit('mov', _W17, rn)
                emit('ldrsw', _X17, Arm64MemReg(_X16, _X17, shift=2))
                emit('add', _X16, _X16, _X17)
                emit('br', _X16)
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

            jlbl_opt = jt_lbl_by_blk.get(id(tb))
            if jlbl_opt is None:
                jlbl = Label()
                jt_lbl_by_blk[id(tb)] = jlbl
                jtables.append((jlbl, tgts))
            else:
                jlbl = jlbl_opt
            asm.emit('adr', _X16, jlbl)
            emit('mov', _W17, rn)
            emit('ldrsw', _X17, Arm64MemReg(_X16, _X17, shift=2))
            emit('add', _X16, _X16, _X17)
            emit('br', _X16)

        def _emit_b_or_dup_asm(dst: Blk | None) -> None:
            if dst is not None and id(dst) in dup_ids:
                _emit_blk_body_asm(dst, skip_dbgloc=True)
                if dst.jmp.type == J.ret0:
                    self._emit_epilogue_asm(e, omit_fp, rclob_plan)
                else:
                    _emit_jmptab_asm(dst)
            else:
                asm.emit('b', self._label(dst))

        abort = self._ctx.check_abort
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

        self._ctx[self._id0] += e.fn.nblk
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


def arm64_asmemitfn(ctx: Context, fn: Fn, out: AsmOut) -> None:
    _Arm64AsmEmitfn(ctx, out).arm64_asmemitfn(fn)


def _arm64_dwarf_reg(r: int) -> int:
    """Map a QBE arm64 register constant (`R0..R28`, `V0..V30`) to its ARM64 DWARF register number."""

    if r >= V0:
        return 64 + (r - V0)
    return r - R0
