"""
Shared arm64 emission tables, frame/slot layout, and instruction dispatch base.

Both the text assembly emitter (`arm64/emit.py`) and the direct binary assembler emitter (`arm64/asmemit.py`)
inherit from `Arm64EmitBase` as equal peers without importing each other.
"""
import abc
import typing as ta

from ....utils.abstract import Abstract
from ...emit.text import branch_targets
from ...emit.text import plan_tail_duplication
from ...ir.bits import MASK32
from ...ir.bits import MASK64
from ...ir.bits import bit
from ...ir.check import check
from ...ir.check import die
from ...ir.emitstate import EmitKey
from ...ir.emitstate import EmitState
from ...ir.ops import NOP
from ...ir.ops import OFLAG
from ...ir.ops import OXSEL
from ...ir.ops import J
from ...ir.ops import O
from ...ir.ops import is_load
from ...ir.ops import is_store
from ...ir.ops import is_vec
from ...ir.ops import optab
from ...ir.options import DEFAULT_OPTIONS
from ...ir.options import CompileOptions
from ...ir.options import StackMapSink
from ...ir.strings import StringTable
from ...ir.types import CBITS
from ...ir.types import CFEQ
from ...ir.types import CFGE
from ...ir.types import CFGT
from ...ir.types import CFLE
from ...ir.types import CFLT
from ...ir.types import CFNE
from ...ir.types import CFO
from ...ir.types import CFUO
from ...ir.types import CIEQ
from ...ir.types import CINE
from ...ir.types import CISGE
from ...ir.types import CISGT
from ...ir.types import CISLE
from ...ir.types import CISLT
from ...ir.types import CIUGE
from ...ir.types import CIUGT
from ...ir.types import CIULE
from ...ir.types import CIULT
from ...ir.types import CON_Z
from ...ir.types import KD
from ...ir.types import KL
from ...ir.types import KS
from ...ir.types import KV
from ...ir.types import KW
from ...ir.types import KX
from ...ir.types import NCMPI
from ...ir.types import RCON
from ...ir.types import RMEM
from ...ir.types import RSLOT
from ...ir.types import SLOT
from ...ir.types import TMP
from ...ir.types import Addr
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
from ...opt.load import loadsz
from ...opt.load import storesz
from .types import IP1
from .types import LR
from .types import R0
from .types import R18
from .types import SP
from .types import V0
from .types import V30


##


class Arm64EmitEnv:
    """Per-function emission state shared by arm64 text and binary emitters."""

    __slots__ = (
        'f',
        'fn',
        'frame',
        'padding',
        'pool',
        'pool_order',
        'use_pool',
        'jt0',
    )

    def __init__(self, fn: Fn, f: ta.TextIO | None = None) -> None:
        super().__init__()

        self.fn = fn
        self.f = f
        self.frame = 0
        self.padding = 0
        self.use_pool = False
        self.jt0 = 0
        self.pool: dict[int, int] = {}
        self.pool_order: list[int] = []

    def pool_entry(self, u64: int) -> int:
        pid = self.pool.get(u64)
        if pid is None:
            pid = len(self.pool_order)
            self.pool[u64] = pid
            self.pool_order.append(u64)

        return pid


class Id0Key(EmitKey[int]):
    _default = 0


class Lit0Key(EmitKey[int]):
    _default = 0


class Cas0Key(EmitKey[int]):
    _default = 0


class Cm0Key(EmitKey[int]):
    _default = 0


class Jt0Key(EmitKey[int]):
    _default = 0


CMP: ta.Sequence[tuple[int, str, str]] = (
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

CTOA: ta.Mapping[int, tuple[str, str]] = frozendict({c: (s, n) for c, s, n in CMP})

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

V31 = 0x1FFFFFFF  # local name for V31
FPR_MASK = (1 << (V30 + 1)) - (1 << V0)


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
        (O.vstore, KW, 'str %Q0, %M1'),
        (O.loadsb, _KI, 'ldrsb %=, %M0'),
        (O.loadub, _KI, 'ldrb %W=, %M0'),
        (O.loadsh, _KI, 'ldrsh %=, %M0'),
        (O.loaduh, _KI, 'ldrh %W=, %M0'),
        (O.loadsw, KW, 'ldr %=, %M0'),
        (O.loadsw, KL, 'ldrsw %=, %M0'),
        (O.loaduw, _KI, 'ldr %W=, %M0'),
        (O.load, _KA, 'ldr %=, %M0'),
        (O.vload, KV, 'ldr %=, %M0'),
        (O.ldarl, KL, 'ldar %L=, %M0'),
        (O.ldarw, _KI, 'ldar %W=, %M0'),
        (O.ldarh, _KI, 'ldarh %W=, %M0'),
        (O.ldarb, _KI, 'ldarb %W=, %M0'),
        (O.extsb, _KI, 'sxtb %=, %W0'),
        (O.extub, _KI, 'uxtb %W=, %W0'),
        (O.extsh, _KI, 'sxth %=, %W0'),
        (O.extuh, _KI, 'uxth %W=, %W0'),
        (O.extsw, KL, 'sxtw %L=, %W0'),
        (O.extuw, KL, 'mov %W=, %W0'),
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
    omap.extend((OFLAG + c, _KI, f'cset %=, {s}') for c, s, _ in CMP)
    omap.extend((OXSEL + c, _KI, f'csel %=, %0, %1, {s}') for c, s, _ in CMP)
    omap.append((NOP, 0, ''))
    return tuple(omap)


OMAP = _build_omap()


def omap_format(op: int, cls: int) -> str | None:
    # qbe's search of the table: the first row for the op that takes the class
    for o, c, fmt in OMAP:
        if o == NOP:
            break
        if o == op and (c in (cls, _KA) or (c == _KI and kbase(cls) == 0)):
            return fmt

    return None


# that search's answer for every op in the table and each supported class
OMAP_FORMATS: ta.Mapping[tuple[int, int], str] = frozendict({
    (int(op), cls): fmt
    for op in sorted({o for o, _, _ in OMAP if o != NOP})
    for cls in (KW, KL, KS, KD, KV)
    if (fmt := omap_format(op, cls)) is not None
})

UNSCALED_FORMATS: ta.Mapping[tuple[int, int], str] = frozendict({
    (op, cls): (fmt.replace('ldr', 'ldur', 1) if (is_load(op) or op == O.vload) else fmt.replace('str', 'stur', 1))
    for (op, cls), fmt in OMAP_FORMATS.items()
    if is_load(op) or op == O.vload or is_store(op) or op == O.vstore
})

VEC_BIN_OPS: ta.Mapping[int, tuple[str, str]] = frozendict({
    O.vaddl: ('add', '2d'),
    O.vsubl: ('sub', '2d'),
    O.vand: ('and', '16b'),
    O.vor: ('orr', '16b'),
    O.vxor: ('eor', '16b'),
    O.vaddd: ('fadd', '2d'),
    O.vsubd: ('fsub', '2d'),
    O.vmuld: ('fmul', '2d'),
    O.vdivd: ('fdiv', '2d'),
    O.vmind: ('fmin', '2d'),
    O.vmaxd: ('fmax', '2d'),
    O.vaddw: ('add', '4s'),
    O.vsubw: ('sub', '4s'),
    O.vmulw: ('mul', '4s'),
    O.vminsw: ('smin', '4s'),
    O.vmaxsw: ('smax', '4s'),
    O.vminuw: ('umin', '4s'),
    O.vmaxuw: ('umax', '4s'),
    O.vadds: ('fadd', '4s'),
    O.vsubs: ('fsub', '4s'),
    O.vmuls: ('fmul', '4s'),
    O.vdivs: ('fdiv', '4s'),
    O.vmins: ('fmin', '4s'),
    O.vmaxs: ('fmax', '4s'),
    O.vaddh: ('add', '8h'),
    O.vsubh: ('sub', '8h'),
    O.vmulh: ('mul', '8h'),
    O.vminsh: ('smin', '8h'),
    O.vmaxsh: ('smax', '8h'),
    O.vminuh: ('umin', '8h'),
    O.vmaxuh: ('umax', '8h'),
    O.vaddb: ('add', '16b'),
    O.vsubb: ('sub', '16b'),
    O.vminsb: ('smin', '16b'),
    O.vmaxsb: ('smax', '16b'),
    O.vminub: ('umin', '16b'),
    O.vmaxub: ('umax', '16b'),
})

VEC_UNARY_OPS: ta.Mapping[int, tuple[str, str]] = frozendict({
    O.vnegl: ('neg', '2d'),
    O.vnegw: ('neg', '4s'),
    O.vnegh: ('neg', '8h'),
    O.vnegb: ('neg', '16b'),
    O.vnegd: ('fneg', '2d'),
    O.vnegs: ('fneg', '4s'),
    O.vabsd: ('fabs', '2d'),
    O.vabss: ('fabs', '4s'),
    O.vabsl: ('abs', '2d'),
    O.vabsw: ('abs', '4s'),
    O.vabsh: ('abs', '8h'),
    O.vabsb: ('abs', '16b'),
    O.vsqrtd: ('fsqrt', '2d'),
    O.vswtofs: ('scvtf', '4s'),
    O.vstosiw: ('fcvtzs', '4s'),
})

# Widening vector loads: (load_size_bytes, ((mnem, dst_arr, src_arr), ...))
VEC_LOAD_WIDEN: ta.Mapping[int, tuple[int, tuple[tuple[str, str, str], ...]]] = frozendict({
    O.vloadzxbw: (8, (('uxtl', '8h', '8b'),)),
    O.vloadsxbw: (8, (('sxtl', '8h', '8b'),)),
    O.vloadzxbd: (4, (('uxtl', '8h', '8b'), ('uxtl', '4s', '4h'))),
    O.vloadsxbd: (4, (('sxtl', '8h', '8b'), ('sxtl', '4s', '4h'))),
    O.vloadzxwd: (8, (('uxtl', '4s', '4h'),)),
    O.vloadsxwd: (8, (('sxtl', '4s', '4h'),)),
    O.vloadzxbq: (2, (('uxtl', '8h', '8b'), ('uxtl', '4s', '4h'), ('uxtl', '2d', '2s'))),
    O.vloadsxbq: (2, (('sxtl', '8h', '8b'), ('sxtl', '4s', '4h'), ('sxtl', '2d', '2s'))),
    O.vloadzxwq: (4, (('uxtl', '4s', '4h'), ('uxtl', '2d', '2s'))),
    O.vloadsxwq: (4, (('sxtl', '4s', '4h'), ('sxtl', '2d', '2s'))),
    O.vloadzxdq: (8, (('uxtl', '2d', '2s'),)),
    O.vloadsxdq: (8, (('sxtl', '2d', '2s'),)),
    O.vloadsd: (8, (('fcvtl', '2d', '2s'),)),
})

# Narrowing vector stores: (store_size_bytes, ((mnem, dst_arr, src_arr), ...))
VEC_STORE_NARROW: ta.Mapping[int, tuple[int, tuple[tuple[str, str, str], ...]]] = frozendict({
    O.vstorehb: (8, (('xtn', '8b', '8h'),)),
    O.vstoredb: (4, (('xtn', '4h', '4s'), ('xtn', '8b', '8h'))),
    O.vstoredh: (8, (('xtn', '4h', '4s'),)),
    O.vstoreqw: (8, (('xtn', '2s', '2d'),)),
    O.vstoreqh: (4, (('xtn', '2s', '2d'), ('xtn', '4h', '4s'))),
    O.vstoreds: (8, (('fcvtn', '2s', '2d'),)),
})

VEC_SHIFT_OPS: ta.Mapping[int, tuple[str, str]] = frozendict({
    O.vshll: ('shl', '2d'),
    O.vshrl: ('ushr', '2d'),
    O.vshlw: ('shl', '4s'),
    O.vshrw: ('ushr', '4s'),
    O.vsarw: ('sshr', '4s'),
    O.vshlh: ('shl', '8h'),
    O.vshrh: ('ushr', '8h'),
    O.vsarh: ('sshr', '8h'),
})

VEC_RED_INT_OPS: ta.Mapping[int, str] = frozendict({
    O.vredaddl: 'add',
    O.vredandl: 'and',
    O.vredorl: 'orr',
    O.vredxorl: 'eor',
})

VEC_RED_BIT32_OPS: ta.Mapping[int, str] = frozendict({
    O.vredandw: 'and',
    O.vredorw: 'orr',
    O.vredxorw: 'eor',
})

VEC_RED_BIT16_OPS: ta.Mapping[int, str] = frozendict({
    O.vredandh: 'and',
    O.vredorh: 'orr',
    O.vredxorh: 'eor',
})

VEC_RED_BIT8_OPS: ta.Mapping[int, str] = frozendict({
    O.vredandb: 'and',
    O.vredorb: 'orr',
    O.vredxorb: 'eor',
})


def vreg_idx(r: Ref) -> int:
    rv = ref_val(r)
    if rv == V31:
        return 31
    check(V0 <= rv <= V30)
    return rv - V0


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
    check(m.scale in (1, 2, 4, 8, 16))
    return ref_val(m.base), ref_val(m.index), m.scale.bit_length() - 1


def rname(r: int, k: int) -> str:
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
        if k == KV:
            return f'q{r - V0}'
        return die('invalid class')

    if r == V31:
        if k == KS:
            return 's31'
        if k == KD:
            return 'd31'
        if k == KV:
            return 'q31'
        return die('invalid class')

    return die('invalid register')


def movwide_ops(n: int, w: int) -> list[tuple[str, int, int]]:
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


class Arm64EmitBase(Abstract):
    """Shared arm64 frame layout, tail-duplication planning, and instruction dispatch for text and binary emitters."""

    def __init__(
            self,
            target: Target,
            strings: StringTable,
            emit_state: EmitState,
            *,
            options: CompileOptions = DEFAULT_OPTIONS,
            stackmap_sink: StackMapSink | None = None,
    ) -> None:
        super().__init__()

        self._target = target
        self._strings = strings
        self._emit_state = emit_state
        self._options = options
        self._stackmap_sink = stackmap_sink

    def _slot(self, r: Ref, e: Arm64EmitEnv) -> int:
        s = rsval(r)
        if s == -1:
            return 16 + e.frame

        if s < 0:
            if e.fn.vararg and not self._target.apple:
                return 16 + e.frame + 192 - (s + 2)
            return 16 + e.frame - (s + 2)

        return 16 + e.padding + 4 * s

    def _can_use_pool(self, fn: Fn) -> bool:
        """
        Enable per-function PC-relative 64-bit literal pools in `.text` for self-contained JIT code (`textonly`),
        guarded against AArch64 `ldr Xt, label`'s +-1 MiB PC-relative range.
        """

        if not self._options.textonly:
            return False
        nins = 0
        b = fn.start
        while b is not None:
            nins += len(b.ins)
            b = b.link

        return nins * 16 + fn.nblk * 40 + len(fn.con) * 8 + len(fn.cold_sites) * 200 < 900_000

    def _fixmem(self, i: Ins, n: int, e: Arm64EmitEnv) -> Ins:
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
            if not self._target.apple:
                t = R18
            elif i.arg0 == TMP(IP1):
                # Apple reserves x18. Free ip1 for the address without truncating a
                # long to a word. Store instructions have class KW at either width.
                check(i.op in (O.storew, O.storel))
                k = KD if sz == 8 else KS
                self._emitins_table(Ins(O.cast, k, TMP(V31), TMP(IP1)), e)
                i.arg0 = TMP(V31)
                i.op = O.storew + k

        self._emitins(Ins(O.addr, KL, TMP(t), r), e)
        if n == 0:
            i.arg0 = TMP(t)
        else:
            i.arg1 = TMP(t)
        return i

    def _emitcopy(self, i: Ins, e: Arm64EmitEnv) -> None:
        if i.to == i.arg0:
            return
        src = i.arg0
        rt = ref_type(src)
        if i.cls == KV:
            if ref_type(i.to) == RSLOT:
                if not is_reg(src):
                    check(rt == RSLOT)
                    self._emitins(Ins(O.load, KV, TMP(V31), src), e)
                    src = TMP(V31)
                self._emitins(Ins(O.vstore, KW, R, src, i.to), e)
                return
            check(is_reg(i.to))
            if rt == RSLOT:
                i = Ins(O.load, KV, i.to, src)
                i = self._fixmem(i, 0, e)
                self._emitins_table(i, e)
                return
            check(is_reg(src))
            self._emit_vec(i, e)
            return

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

    def _emitins(self, i: Ins, e: Arm64EmitEnv) -> None:  # noqa: C901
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
            self._emit_addr(i, e)
            return

        if i.op == O.call and rtype(i.arg0) == RCON:
            self._emit_call_con(i, e)
            return

        if i.op == O.salloc:
            self._emitf('sub sp, sp, %0', i, e)
            if not req(i.to, R):
                self._emitf('mov %=, sp', i, e)
            return

        if i.op == O.dbgloc:
            self._emit_dbgloc(i, e)
            return

        if i.op == O.retaddr:
            self._emit_retaddr(i, e)
            return

        if i.op == O.readtp:
            self._emit_readtp(i, e)
            return

        if i.op in (O.casb, O.xcasb):
            self._emit_casb(i, e)
            return

        if O.xchgb <= i.op <= O.xaddl:
            self._emit_atomic_rmw(i, e)
            return

        if O.xcmpxchgb <= i.op <= O.xcmpxchgl:
            self._emit_xcmpxchg(i, e)
            return

        if i.op == O.jtaddr:
            self._emit_jtaddr(i, e)
            return

        if (is_vec(i.op) and i.op not in (O.vload, O.vstore)) or (i.cls == KV and i.op == O.swap):
            self._emit_vec(i, e)
            return

        if is_load(i.op) or i.op == O.vload:
            i = self._fixmem(i, 0, e)

        elif is_store(i.op) or i.op == O.vstore:
            i = self._fixmem(i, 1, e)

        self._emitins_table(i, e)

    def _emitins_table(self, i: Ins, e: Arm64EmitEnv) -> None:
        if i.op == O.acmp and i.to != R:
            self._emitf('subs %=, %0, %1', i, e)
            return
        if i.op == O.acmn and i.to != R:
            self._emitf('adds %=, %0, %1', i, e)
            return

        # most instructions are just pulled out of the table OMAP
        unscaled = False
        if (is_load(i.op) or i.op == O.vload) and ref_type(i.arg0) == RMEM:
            m = e.fn.mem[ref_val(i.arg0)]
            if req(m.index, R):
                _, off = mem_operand(m)
                unscaled = off < 0 or (off % loadsz(i)) != 0

        elif (is_store(i.op) or i.op == O.vstore) and ref_type(i.arg1) == RMEM:
            m = e.fn.mem[ref_val(i.arg1)]
            if req(m.index, R):
                _, off = mem_operand(m)
                unscaled = off < 0 or (off % storesz(i)) != 0

        if unscaled:
            fmt: str | None = UNSCALED_FORMATS.get((i.op, i.cls))
        else:
            fmt = OMAP_FORMATS.get((i.op, i.cls))

        if fmt is None:
            # (not in the table - or a class that is none of the four, which the search has its own answer for)
            fmt = omap_format(i.op, i.cls)
            if fmt is None:
                die(f'no match for {optab[i.op].name}({"wlsd???v"[i.cls]})')
            if unscaled:
                if is_load(i.op) or i.op == O.vload:
                    fmt = fmt.replace('ldr', 'ldur', 1)
                else:
                    fmt = fmt.replace('str', 'stur', 1)

        self._emitf(fmt, i, e)

    def _framelayout(self, e: Arm64EmitEnv) -> None:
        from .targ import ARM64_RCLOB

        o = 0
        for r in ARM64_RCLOB:
            o += 1 & (e.fn.reg >> r)
        f = e.fn.slot
        f = (f + 3) & -4
        o += o & 1
        e.padding = 4 * (f - e.fn.slot)
        e.frame = 4 * f + 8 * o

    def _omit_fp(self, e: Arm64EmitEnv) -> bool:
        fn = e.fn
        if self._options.no_omit_fp:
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

    def _rclob_plan(self, e: Arm64EmitEnv) -> list[tuple[str, int, int, int]]:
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
            e: Arm64EmitEnv,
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
    def _block_max_offsets(e: Arm64EmitEnv, dup_ids: ta.AbstractSet[int] = frozenset()) -> dict[int, int] | None:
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

    def _jzreg(self, b: Blk, k: int, e: Arm64EmitEnv) -> int:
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

    @abc.abstractmethod
    def _emitf(self, s: str, i: Ins, e: Arm64EmitEnv) -> None:
        raise NotImplementedError

    @abc.abstractmethod
    def _loadcon(self, c: Con, r: int, k: int, e: Arm64EmitEnv) -> None:
        raise NotImplementedError

    @abc.abstractmethod
    def _emit_addr(self, i: Ins, e: Arm64EmitEnv) -> None:
        raise NotImplementedError

    @abc.abstractmethod
    def _emit_call_con(self, i: Ins, e: Arm64EmitEnv) -> None:
        raise NotImplementedError

    @abc.abstractmethod
    def _emit_dbgloc(self, i: Ins, e: Arm64EmitEnv) -> None:
        raise NotImplementedError

    @abc.abstractmethod
    def _emit_retaddr(self, i: Ins, e: Arm64EmitEnv) -> None:
        raise NotImplementedError

    @abc.abstractmethod
    def _emit_readtp(self, i: Ins, e: Arm64EmitEnv) -> None:
        raise NotImplementedError

    @abc.abstractmethod
    def _emit_casb(self, i: Ins, e: Arm64EmitEnv) -> None:
        raise NotImplementedError

    @abc.abstractmethod
    def _emit_atomic_rmw(self, i: Ins, e: Arm64EmitEnv) -> None:
        raise NotImplementedError

    @abc.abstractmethod
    def _emit_xcmpxchg(self, i: Ins, e: Arm64EmitEnv) -> None:
        raise NotImplementedError

    @abc.abstractmethod
    def _emit_jtaddr(self, i: Ins, e: Arm64EmitEnv) -> None:
        raise NotImplementedError

    @abc.abstractmethod
    def _emit_vec(self, i: Ins, e: Arm64EmitEnv) -> None:
        raise NotImplementedError
