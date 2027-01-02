"""
Core data structures and constants - the translation of qbe's ``all.h``.

This is the "header" shared by the whole backend: the ``Ref`` operand value type and its helpers, the small enum-like
integer constants (classes, ref kinds, comparison codes, ...), and the mutable record types (``Ins``, ``Phi``,
``Blk``, ``Tmp``, ``Con``, ``Fn``, ``Typ``, ``Dat``, ``Target``, ...). The op enum ``O`` and the op table live in
``ops`` to avoid an import cycle; instruction/jump-type fields here are typed as plain ``int`` (``O``/``J`` are
``IntEnum`` subclasses of ``int``).
"""
import array
import struct
import typing as ta

from ...utils import dataclasses as dc
from ...utils.collections.ints.bitset import SparseBitIntSet
from ..lite.types import StackMapLoc
from .bits import MASK32
from .bits import MASK64
from .check import check


if ta.TYPE_CHECKING:
    from .dump import IrDumper
    from .emitstate import EmitState
    from .insbuf import InsBuf
    from .options import CompileOptions
    from .options import StackMapSink
    from .strings import StringTable


##
# Sizing constants (qbe all.h)


NINS = 1 << 20  # NIns: hard cap on instructions emitted per function
NALIGN = 3
NFIELD = 32  # NField
NBIT = 64  # CHAR_BIT * sizeof(bits)

RXX = 0
TMP0 = NBIT  # first non-register temporary


##
# Ref kinds (qbe enum { RTmp, ... })


RTMP = 0
RCON = 1
RINT = 2
RTYPE = 3  # last kind to come out of the parser
RSLOT = 4
RCALL = 5
RMEM = 6


##
# Type classes (qbe enum { Kx = -1, Kw, Kl, Ks, Kd })


KX = -1  # "top" class
KW = 0
KL = 1
KS = 2
KD = 3
# Native 128-bit vector class (internal only; lives in the FP/vector register bank so kbase(KV) == 1, kwide(KV) == 1,
# and KS | KV == KD | KV == KV for parallel-move cycle width promotion).
KV = 7

KE = -2  # erroneous mode (parse.c)
KM = KL  # memory pointer class


def kwide(k: int) -> int:
    return k & 1


def kbase(k: int) -> int:
    return (k >> 1) & 1


##
# Comparison codes (qbe enum CmpI / CmpF)


CIEQ = 0
CINE = 1
CISGE = 2
CISGT = 3
CISLE = 4
CISLT = 5
CIUGE = 6
CIUGT = 7
CIULE = 8
CIULT = 9
NCMPI = 10

CFEQ = 0
CFGE = 1
CFGT = 2
CFLE = 3
CFLT = 4
CFNE = 5
CFO = 6
CFUO = 7
NCMPF = 8

NCMP = NCMPI + NCMPF


##
# Sym kinds (qbe Sym.type)


SGLO = 0  # direct access
STHR = 1  # local-exec TLS
SEXT = 2  # GOT/PLT access
SEXTTHR = SEXT | STHR  # initial-exec TLS


##
# Use kinds (qbe Use.type)


UXXX = 0
UPHI = 1
UINS = 2
UJMP = 3

# Packed flat-CSR use tag layout in `Fn.use_tag` (`array('i')`): `(utype << 28) | bid`
USE_TY_SHIFT = 28
USE_BID_MASK = 0x0FFFFFFF
UPHI_TAG = UPHI << USE_TY_SHIFT
UINS_TAG = UINS << USE_TY_SHIFT
UJMP_TAG = UJMP << USE_TY_SHIFT


def _new_i32_array() -> array.array[int]:
    return array.array('i')


##
# Alias result (qbe enum { NoAlias, MayAlias, MustAlias })


NO_ALIAS = 0
MAY_ALIAS = 1
MUST_ALIAS = 2

# Alias kinds (qbe Alias.type)
ABOT = 0
ALOC = 1  # stack local
ACON = 2
AESC = 3  # stack escaping
ASYM = 4
AUNK = 6


def astack(t: int) -> int:
    return t & 1


##
# Con kinds (qbe Con.type)


CUNDEF = 0
CBITS = 1
CADDR = 2


##
# Tmp width (qbe Tmp.width; order must match Oload/Oext order)


WFULL = 0
WSB = 1
WUB = 2
WSH = 3
WUH = 4
WSW = 5
WUW = 6


##
# Field kinds (qbe Field.type)

FEND = 0
FB = 1
FH = 2
FW = 3
FL = 4
FS = 5
FD = 6
FPAD = 7
FTYP = 8


##
# Dat kinds (qbe Dat.type)


DSTART = 0
DEND = 1
DB = 2
DH = 3
DW = 4
DL = 5
DZ = 6


##
# Ref - the universal operand: a 3-bit kind + 29-bit payload packed into a u32 int.
#
# Layout: `(type << 29) | (val & 0x1FFFFFFF)`.
# Because `RTMP == 0`, `R == 0`, `TMP(t) == t`, and `0 < r < TMP0` iff `r` is a physical register.


Ref: ta.TypeAlias = int
TMP_LIMIT = 1 << 29  # TMP0 <= r < TMP_LIMIT for a virtual temporary, indexed by r itself


def make_ref(ty: int, val: int) -> Ref:
    return (ty << 29) | (val & 0x1FFFFFFF)


def ref_type(r: Ref) -> int:
    return r >> 29


def ref_val(r: Ref) -> int:
    return r & 0x1FFFFFFF


# Sentinels and constructors (qbe macros).
R: Ref = 0  # make_ref(RTMP, 0) - "no ref"
UNDEF: Ref = 0x20000000  # make_ref(RCON, 0) - uninitialized data
CON_Z: Ref = 0x20000001  # make_ref(RCON, 1) - the constant 0


def TMP(x: int) -> Ref:  # noqa: N802
    return x & 0x1FFFFFFF


def CON(x: int) -> Ref:  # noqa: N802
    return 0x20000000 | (x & 0x1FFFFFFF)


def INT(x: int) -> Ref:  # noqa: N802
    return 0x40000000 | (x & 0x1FFFFFFF)


def TYPE(x: int) -> Ref:  # noqa: N802
    return 0x60000000 | (x & 0x1FFFFFFF)


def SLOT(x: int) -> Ref:  # noqa: N802
    return 0x80000000 | (x & 0x1FFFFFFF)


def CALL(x: int) -> Ref:  # noqa: N802
    return 0xA0000000 | (x & 0x1FFFFFFF)


def MEM(x: int) -> Ref:  # noqa: N802
    return 0xC0000000 | (x & 0x1FFFFFFF)


def req(a: Ref, b: Ref) -> bool:
    return a == b


def rtype(r: Ref) -> int:
    if r == 0:  # req(r, R): the most called function of a compile
        return -1
    return r >> 29


def rsval(r: Ref) -> int:
    """Sign-extend the 29-bit val (used for RSlot/RInt)."""

    return ((r & 0x1FFFFFFF) ^ 0x10000000) - 0x10000000


def is_reg(r: Ref) -> bool:
    return 0 < r < 64  # RTMP == 0, R == 0, TMP0 == 64


##
# Float/int reinterpretation for Con.bits (qbe's union { int64 i; double d; float s; }).


_ST_F = struct.Struct('<f')
_ST_I = struct.Struct('<I')
_ST_D = struct.Struct('<d')
_ST_Q = struct.Struct('<Q')


def f32_to_bits(x: float) -> int:
    try:
        return _ST_I.unpack(_ST_F.pack(x))[0]
    except OverflowError:
        # double-to-float overflow saturates to +/-inf, like C strtof/assignment
        return 0x7F800000 if x > 0 else 0xFF800000


def bits_to_f32(b: int) -> float:
    return _ST_F.unpack(_ST_I.pack(b & MASK32))[0]


def f64_to_bits(x: float) -> int:
    return _ST_Q.unpack(_ST_D.pack(x))[0]


def bits_to_f64(b: int) -> float:
    return _ST_D.unpack(_ST_Q.pack(b & MASK64))[0]


##
# A set of temp/register indices (qbe's struct BSet, which is a bit array as wide as the function has temporaries).
# What the passes keep in one is small whatever the function's size - the temporaries live at a point, in registers at
# a point, mentioned by a block: ten or twenty, a few hundred in the largest functions, of tens of thousands - and what
# they do with it is mostly ask about, add and drop single members, once or more per instruction. So the members are
# kept sparsely: the indices under NBIT - the machine registers - as the bits of one word, `r`, which is also the word
# qbe's code reads and writes as `t[0]` (the register bitmap the targets' retregs/argregs speak); the rest in a python
# set, `s`. A single-member operation costs the same in a function of fifty temporaries and one of fifty thousand,
# where the bit array (as one python int, and before that as an array of words) made each one as long as the function
# was large.
#
# Iteration is in increasing order, as qbe's bsiter gives it, over the members as they were when it began. (bsiter
# re-reads the set at each step; nothing here changes a set it is iterating beyond dropping the member in hand.)


class _Words:
    """qbe's `bits t[]` view of a BSet: 64-bit words; word 0 is the register word, the rest are computed."""

    __slots__ = ('_s',)

    def __init__(self, s: BSet) -> None:
        super().__init__()

        self._s = s

    def __len__(self) -> int:
        return self._s.nt

    def __getitem__(self, i: int) -> int:
        if i == 0:
            return self._s.r
        check(0 < i < self._s.nt)
        w = (i - 1) << 1
        s = self._s.s
        return s.word32(w) | (s.word32(w + 1) << 32)

    def __setitem__(self, i: int, w: int) -> None:
        if i == 0:
            self._s.r = w & MASK64
            return

        check(0 < i < self._s.nt)
        wi = (i - 1) << 1
        s = self._s.s
        s.set_word32(wi, w & MASK32)
        s.set_word32(wi + 1, (w >> 32) & MASK32)

    def __iter__(self) -> ta.Iterator[int]:
        return (self[i] for i in range(self._s.nt))


@dc.dataclass(slots=True, eq=False)
@dc.class_options(no_gc=True, unboxed=True)
class BSet:
    # `cap`: capacity in bits (whole words); `r`: members under NBIT (up to bit 63 on arm64)
    cap: int = dc.field(default=0) | dc.field_options(unboxed='i32')
    r: int = dc.field(default=0) | dc.field_options(unboxed=False)
    s: SparseBitIntSet = (
        dc.field(default_factory=SparseBitIntSet) | dc.field_options(repr_fn='short')
    )  # members >= NBIT, stored shifted by -NBIT

    def __post_init__(self) -> None:
        if self.cap:
            self.cap = ((self.cap + NBIT - 1) // NBIT) * NBIT

    @property
    def nt(self) -> int:
        return self.cap // NBIT

    @property
    def t(self) -> _Words:
        return _Words(self)

    def init(self, n: int) -> None:
        self.cap = ((n + NBIT - 1) // NBIT) * NBIT
        self.r = 0
        self.s.clear()

    def zero(self) -> None:
        self.r = 0
        self.s.clear()

    def has(self, elt: int) -> bool:
        if elt >= NBIT:
            return self.s.has(elt - NBIT)
        return (self.r >> elt) & 1 != 0

    def set(self, elt: int) -> None:
        if elt >= NBIT:
            self.s.add(elt - NBIT)
        else:
            self.r |= 1 << elt

    def clr(self, elt: int) -> None:
        if elt >= NBIT:
            self.s.discard(elt - NBIT)
        else:
            self.r &= ~(1 << elt)

    def count(self) -> int:
        return self.r.bit_count() + len(self.s)

    def copy(self, b: BSet) -> None:
        if self.cap != b.cap:
            check(False)
        self.r = b.r
        self.s.copy_from(b.s)

    def union(self, b: BSet) -> None:
        if self.cap != b.cap:
            check(False)
        self.r |= b.r
        self.s.union_update(b.s)

    def inter(self, b: BSet) -> None:
        if self.cap != b.cap:
            check(False)
        self.r &= b.r
        self.s.inter_update(b.s)

    def diff(self, b: BSet) -> None:
        if self.cap != b.cap:
            check(False)
        self.r &= ~b.r
        self.s.diff_update(b.s)

    def equal(self, b: BSet) -> bool:
        if self.cap != b.cap:
            check(False)
        return self.r == b.r and self.s.equal(b.s)

    def tmps(self) -> list[int]:
        """The members from TMP0 up - the temporaries, the registers left out - in increasing order."""

        return self.s.to_list(0, NBIT)

    def __iter__(self) -> ta.Iterator[int]:
        return iter(self.iter_from(0))

    def iter_from(self, start: int) -> list[int]:
        if start >= NBIT:
            return self.s.to_list(start - NBIT, NBIT)

        out: list[int] = []
        r = self.r >> start << start
        while r:
            low = r & -r
            out.append(low.bit_length() - 1)
            r ^= low

        self.s.extend_list(out, 0, NBIT)
        return out


##
# Op descriptor (qbe struct Op). Built in ops.py.


@dc.dataclass(frozen=True, slots=True)
@dc.class_options(no_gc=True, unboxed='auto')
class Op:
    name: str
    argcls: tuple[tuple[int, ...], tuple[int, ...]]
    canfold: bool = False
    hasid: bool = False
    idval: int = 0  # identity value for arg[1]: 0 or 1
    commutes: bool = False
    assoc: bool = False
    idemp: bool = False
    cmpeqwl: bool = False
    cmplgtewl: bool = False
    eqval: int = 0  # value when args are equal: 0 or 1
    pinned: bool = False


##
# Instruction (qbe struct Ins).


@dc.dataclass(slots=True)
@dc.class_options(no_gc=True, unboxed=True)
class Ins:
    op: int = dc.field(default=0) | dc.field_options(unboxed='i32')
    cls: int = dc.field(default=0) | dc.field_options(unboxed='i32')
    to: Ref = dc.field(default=R) | dc.field_options(unboxed='u32')
    arg0: Ref = dc.field(default=R) | dc.field_options(unboxed='u32')
    arg1: Ref = dc.field(default=R) | dc.field_options(unboxed='u32')

    # not in C: the per-block index stamped by fill_use, standing in for C pointer order between two Ins of one
    # block (ssacheck use-after-def, coalesce def order, gcm grouping)
    iid: int = dc.field(default=0) | dc.field_options(unboxed='i32')

    def copy(self) -> Ins:
        return Ins(self.op, self.cls, self.to, self.arg0, self.arg1, self.iid)

    def set_from(self, o: Ins) -> None:
        """C struct assignment `*i = *o` - but iid stays, since it tracks this object's position."""

        self.op = o.op
        self.cls = o.cls
        self.to = o.to
        self.arg0 = o.arg0
        self.arg1 = o.arg1


##
# Phi node (qbe struct Phi).


@dc.dataclass(slots=True)
@dc.class_options(no_gc=True, unboxed=True)
class Phi:
    to: Ref = dc.field(default=R) | dc.field_options(unboxed='u32')
    cls: int = dc.field(default=0) | dc.field_options(unboxed='i32')
    visit: int = dc.field(default=0) | dc.field_options(unboxed='i32')
    arg: list[Ref] = dc.field(default_factory=list) | dc.field_options(repr_fn='short')
    blk: list[Blk] = dc.field(default_factory=list) | dc.field_options(repr_fn='short')
    link: Phi | None = dc.field(default=None) | dc.field_options(repr_fn='short')

    @property
    def narg(self) -> int:
        return len(self.arg)


##
# Jump (qbe Blk.jmp, a { short type; Ref arg; }).


@dc.dataclass(slots=True)
@dc.class_options(no_gc=True, unboxed=True)
class Jmp:
    type: int = dc.field(default=0) | dc.field_options(unboxed='i32')
    arg: Ref = dc.field(default=R) | dc.field_options(unboxed='u32')
    bit: int = dc.field(default=0) | dc.field_options(unboxed='i32')


##
# Use record (qbe struct Use).


@dc.dataclass(slots=True)
@dc.class_options(no_gc=True, unboxed=True)
class Use:
    type: int = dc.field(default=UXXX) | dc.field_options(unboxed='i32')
    bid: int = dc.field(default=0) | dc.field_options(unboxed='i32')
    u_ins: Ins | None = dc.field(default=None) | dc.field_options(repr_fn='or_none')  # union u.ins
    u_phi: Phi | None = dc.field(default=None) | dc.field_options(repr_fn='short')  # union u.phi


##
# Symbol (qbe struct Sym).


@dc.dataclass(frozen=True, slots=True)
@dc.class_options(no_gc=True, unboxed=True, cache_hash=True)
class Sym:
    type: int = dc.field(default=SGLO) | dc.field_options(unboxed='i32')
    id: int = dc.field(default=0) | dc.field_options(unboxed='i32')


SYM_ZERO = Sym()


def symeq(s0: Sym, s1: Sym) -> bool:
    return s0.type == s1.type and s0.id == s1.id


##
# Constant (qbe struct Con). bits holds the int64 payload; float views via the *_to_bits helpers above.


@dc.dataclass(slots=True)
@dc.class_options(no_gc=True, unboxed=True)
class Con:
    type: int = dc.field(default=CUNDEF) | dc.field_options(unboxed='i32')
    sym: Sym = dc.field(default=SYM_ZERO) | dc.field_options(inline=True)
    bits: int = 0
    flt: int = dc.field(default=0) | dc.field_options(unboxed='i32')  # 1 -> print as single, 2 -> double

    def copy(self) -> Con:
        return Con(self.type, self.sym, self.bits, self.flt)


##
# isel matcher numbering (qbe struct Num).


@dc.dataclass(slots=True)
@dc.class_options(no_gc=True, unboxed=True)
class Num:
    n: int = dc.field(default=0) | dc.field_options(unboxed='i32')
    nl: int = dc.field(default=0) | dc.field_options(unboxed='i32')
    nr: int = dc.field(default=0) | dc.field_options(unboxed='i32')
    l: Ref = dc.field(default=R) | dc.field_options(unboxed='u32')
    r: Ref = dc.field(default=R) | dc.field_options(unboxed='u32')


class NumTable:
    """
    The amd64 isel's per-temp Num table. qbe allocates it once and memsets it to zero for every block; a list of fresh
    Num objects per block made that O(blocks x temps) in Python. Entries are instead created on first access and dropped
    by reset() - the same all-zero view per block, at a cost proportional to the entries a block touches.
    """

    __slots__ = ('_d',)

    def __init__(self) -> None:
        self._d: dict[int, Num] = {}

    def __getitem__(self, i: int) -> Num:
        n = self._d.get(i)
        if n is None:
            n = self._d[i] = Num()
        return n

    def reset(self) -> None:
        self._d.clear()


##
# Alias analysis result (qbe struct Alias). The union is split into sym vs loc_{sz,m}.


@dc.dataclass(slots=True)
@dc.class_options(no_gc=True, unboxed=True)
class Alias:
    type: int = dc.field(default=ABOT) | dc.field_options(unboxed='i32')
    base: int = dc.field(default=0) | dc.field_options(unboxed='i32')
    offset: int = dc.field(default=0) | dc.field_options(unboxed='i64')
    sym: Sym = dc.field(default=SYM_ZERO) | dc.field_options(inline=True)  # union u.sym
    loc_sz: int = dc.field(default=0) | dc.field_options(unboxed='i32')  # union u.loc.sz (-1 if > NBit)
    loc_m: int = 0  # union u.loc.m (64-bit unsigned bitmask, e.g. MASK64; stays boxed)
    slot: Alias | None = dc.field(default=None) | dc.field_options(repr_fn='short')

    def set_from(self, o: Alias) -> None:
        self.type = o.type
        self.base = o.base
        self.offset = o.offset
        self.sym = o.sym
        self.loc_sz = o.loc_sz
        self.loc_m = o.loc_m
        self.slot = o.slot


##
# Temporary (qbe struct Tmp). 'def' is a python keyword, so 'def_'.


@dc.dataclass(slots=True)
@dc.class_options(no_gc=True, unboxed=True)
class Hint:
    # all-zero defaults mirror C's memset; rega initializes r/w itself
    r: int = dc.field(default=0) | dc.field_options(unboxed='i32')  # register or -1
    w: int = dc.field(default=0) | dc.field_options(unboxed='i32')  # weight (up to 2**31 - 1)
    m_lo: int = dc.field(default=0) | dc.field_options(unboxed='u32')  # bits 0..31 to avoid
    m_hi: int = dc.field(default=0) | dc.field_options(unboxed='u32')  # bits 32..63 to avoid


@dc.dataclass(slots=True)
@dc.class_options(no_gc=True, unboxed=True)
class Tmp:
    name: str = ''
    def_: Ins | None = dc.field(default=None) | dc.field_options(repr_fn='or_none')
    # -1 mirrors NULL use vector (uses not tracked)
    use_off: int = dc.field(default=-1) | dc.field_options(unboxed='i32')
    use_cap: int = dc.field(default=0) | dc.field_options(unboxed='i32')
    ndef: int = dc.field(default=0) | dc.field_options(unboxed='i32')
    nuse: int = dc.field(default=0) | dc.field_options(unboxed='i32')
    bid: int = dc.field(default=0) | dc.field_options(unboxed='i32')
    cost: int = dc.field(default=0) | dc.field_options(unboxed='u32')
    slot: int = dc.field(default=-1) | dc.field_options(unboxed='i32')
    cls: int = dc.field(default=0) | dc.field_options(unboxed='i32')
    phi: int = dc.field(default=0) | dc.field_options(unboxed='i32')
    width: int = dc.field(default=WFULL) | dc.field_options(unboxed='i32')
    visit: int = dc.field(default=0) | dc.field_options(unboxed='i32')
    gcmbid: int = dc.field(default=0) | dc.field_options(unboxed='i32')
    # Flattened Hint (all-zero defaults mirror C's memset; rega initializes hint_r/hint_w itself)
    hint_r: int = dc.field(default=0) | dc.field_options(unboxed='i32')
    hint_w: int = dc.field(default=0) | dc.field_options(unboxed='i32')
    hint_m_lo: int = dc.field(default=0) | dc.field_options(unboxed='u32')
    hint_m_hi: int = dc.field(default=0) | dc.field_options(unboxed='u32')
    # Flattened Alias (`alias_slot == -1` means None; non-negative is an index into `fn.tmp` - zero cycles!)
    alias_type: int = dc.field(default=ABOT) | dc.field_options(unboxed='i32')
    alias_base: int = dc.field(default=0) | dc.field_options(unboxed='i32')
    alias_offset: int = dc.field(default=0) | dc.field_options(unboxed='i64')
    alias_sym: Sym = dc.field(default=SYM_ZERO) | dc.field_options(inline=True)
    alias_loc_sz: int = dc.field(default=0) | dc.field_options(unboxed='i32')
    alias_loc_m_lo: int = dc.field(default=0) | dc.field_options(unboxed='u32')
    alias_loc_m_hi: int = dc.field(default=0) | dc.field_options(unboxed='u32')
    alias_slot: int = dc.field(default=-1) | dc.field_options(unboxed='i32')


##
# Addressing mode (qbe struct Addr / Mem).


@dc.dataclass(slots=True)
@dc.class_options(no_gc=True, unboxed=True)
class Addr:
    offset: Con = dc.field(default_factory=Con)
    base: Ref = dc.field(default=R) | dc.field_options(unboxed='u32')
    index: Ref = dc.field(default=R) | dc.field_options(unboxed='u32')
    scale: int = dc.field(default=0) | dc.field_options(unboxed='i32')


Mem: ta.TypeAlias = Addr


##
# Linkage (qbe struct Lnk).


@dc.dataclass(slots=True)
@dc.class_options(no_gc=True, unboxed='auto')
class Lnk:
    export: bool = False
    thread: bool = False
    common: bool = False
    align: int = dc.field(default=0) | dc.field_options(unboxed='i32')
    sec: str | None = None
    secf: str | None = None


##
# Stackmap location kinds (for generic `O.coldmap` sites).


@dc.dataclass(slots=True)
@dc.class_options(no_gc=True)
class ColdSite:
    """
    Generic cold stackmap site attached to `Fn.cold_sites` (referenced by `Ins(O.coldmap, ..., arg0=INT(idx))`).

    `vals` are observed with zero register demand: QBE keeps them live through `live`/`spill`/`stack.reuse_slots`
    without reloading spilled values or forcing hot-path spills, and records each value's resolved physical location
    in `locs` during emission.
    """

    site_id: int
    handler: Ref  # RCON (direct address/symbol, or memory address when `handler_indirect=True`)
    ctx: Ref  # RCON (direct immediate/symbol, or memory address when `ctx_indirect=True`)
    handler_indirect: bool = False
    ctx_indirect: bool = False
    is_ret: bool = True
    sparse_regs: bool = False
    vals: list[Ref] = dc.field(default_factory=list) | dc.field_options(repr_fn='short')
    val_cls: list[int] = dc.field(default_factory=list) | dc.field_options(repr_fn='short')
    val_is_addr: list[bool] = dc.field(default_factory=list) | dc.field_options(repr_fn='short')
    locs: list[StackMapLoc] = dc.field(default_factory=list) | dc.field_options(repr_fn='short')
    live_regs: int = 0


##
# Function (qbe struct Fn).


@dc.dataclass(slots=True)
class Fn:
    start: Blk | None = dc.field(default=None) | dc.field_options(repr_fn='short')
    tmp: list[Tmp] = dc.field(default_factory=list) | dc.field_options(repr_fn='short')
    con: list[Con] = dc.field(default_factory=list) | dc.field_options(repr_fn='short')
    # newcon/getcon's search of `con`, indexed (first index per key; brought up to date lazily - util._index_cons)
    con_index: dict[tuple[int, int, int, int], int] = (
        dc.field(default_factory=dict) | dc.field_options(repr_fn='short')
    )
    con_bits: dict[int, int] = dc.field(default_factory=dict) | dc.field_options(repr_fn='short')
    con_indexed: int = 1  # (con[0] is UNDEF, which the scans skip)
    mem: list[Mem] = dc.field(default_factory=list) | dc.field_options(repr_fn='short')
    nblk: int = 0
    retty: int = -1  # index in typ[], -1 if no aggregate return
    retr: Ref = R
    rpo: list[Blk] = dc.field(default_factory=list) | dc.field_options(repr_fn='short')
    reg: int = 0  # bits
    slot: int = 0
    first_spill_slot: int = -1
    salign: int = 0
    vararg: bool = False
    dynalloc: bool = False
    leaf: bool = False
    name: str = ''
    lnk: Lnk = dc.field(default_factory=Lnk)
    cold_sites: list[ColdSite] = dc.field(default_factory=list) | dc.field_options(repr_fn='short')
    tmp_counter: int = 0

    # All allocated blocks and phis, including ones later pruned or detached from the CFG. The Driver owns the function
    # and unlinks their cycles after emission; walking start/rpo alone would miss dead loops, old dominator links, and
    # detached/bailed phis.
    blks: list[Blk] = dc.field(default_factory=list, repr=False, compare=False)
    phis: list[Phi] = dc.field(default_factory=list, repr=False, compare=False)
    # Flat CSR use storage populated by `ssa.fill_use` and appended by `ssa.add_use`:
    # `use_tag[i] = (utype << 28) | bid`, `use_obj[i] = Ins | Phi | None`.
    use_tag: array.array[int] = dc.field(default_factory=_new_i32_array, repr=False, compare=False)
    use_obj: list[Ins | Phi | None] = dc.field(default_factory=list, repr=False, compare=False)
    use_len: int = dc.field(default=0, repr=False, compare=False)

    def dispose(self) -> None:
        """Break Blk <-> Phi cycles across the entire function so non-GC IR frees by refcounting."""

        self.use_obj.clear()
        self.use_len = 0
        for b in self.blks:
            p = b.phi
            if p is not None:
                while p is not None:
                    nxt = p.link
                    p.blk.clear()
                    p.link = None
                    p = nxt
                b.phi = None
            b.s1 = None
            b.s2 = None
            b.targets = None
            b.link = None
            b.idom = None
            b.dom = None
            b.dlink = None
            b.pred.clear()
            if b.fron is not None:
                b.fron.clear()
                b.fron = None
            b.ins.clear()
        for p in self.phis:
            if p.blk:
                p.blk.clear()
            p.link = None
        self.rpo.clear()
        self.start = None
        self.blks.clear()
        self.phis.clear()
        self.tmp.clear()
        self.con.clear()
        self.con_index.clear()
        self.con_bits.clear()
        self.mem.clear()
        self.cold_sites.clear()
        self.nblk = 0

    def __del__(self) -> None:
        if self.blks or self.phis or self.tmp:
            self.dispose()

    @property
    def ntmp(self) -> int:
        return len(self.tmp)

    @property
    def ncon(self) -> int:
        return len(self.con)

    @property
    def nmem(self) -> int:
        return len(self.mem)


##
# Aggregate type field + type (qbe struct Field / Typ).


@dc.dataclass(slots=True)
@dc.class_options(no_gc=True, unboxed=True)
class Field:
    type: int = dc.field(default=FEND) | dc.field_options(unboxed='i32')
    len: int = dc.field(default=0) | dc.field_options(unboxed='i32')  # or index in typ[] for FTyp


@dc.dataclass(slots=True)
@dc.class_options(no_gc=True, unboxed='auto')
class Typ:
    name: str = ''
    isdark: bool = False
    isunion: bool = False
    align: int = 0
    size: int = 0
    fields: list[list[Field]] = dc.field(default_factory=list) | dc.field_options(repr_fn='short')

    @property
    def nunion(self) -> int:
        return len(self.fields)


##
# Data fragment (qbe struct Dat). The union is split into explicit fields.


@dc.dataclass(slots=True)
@dc.class_options(no_gc=True, unboxed='auto')
class Dat:
    type: int = DSTART
    name: str = ''
    lnk: Lnk | None = None
    # u.num; floats land here as their bit patterns
    num: int = dc.field(default=0) | dc.field_options(unboxed=False)
    str_: str = ''  # u.str
    ref_name: str = ''  # u.ref.name
    ref_off: int = 0  # u.ref.off
    isref: bool = False
    isstr: bool = False


##
# Basic block (qbe struct Blk). 'in' is a python keyword, so 'in_'.


@dc.dataclass(slots=True)
@dc.class_options(no_gc=True, unboxed=True)
class Blk:
    phi: Phi | None = dc.field(default=None) | dc.field_options(repr_fn='short')
    ins: list[Ins] = dc.field(default_factory=list) | dc.field_options(repr_fn='short')
    jmp: Jmp = dc.field(default_factory=Jmp)
    s1: Blk | None = dc.field(default=None) | dc.field_options(repr_fn='short')
    s2: Blk | None = dc.field(default=None) | dc.field_options(repr_fn='short')
    targets: list[Blk] | None = dc.field(default=None) | dc.field_options(repr_fn='short')
    link: Blk | None = dc.field(default=None) | dc.field_options(repr_fn='short')

    id: int = dc.field(default=0) | dc.field_options(unboxed='i32')
    visit: int = dc.field(default=0) | dc.field_options(unboxed='i32')

    idom: Blk | None = dc.field(default=None) | dc.field_options(repr_fn='short')
    dom: Blk | None = dc.field(default=None) | dc.field_options(repr_fn='short')
    dlink: Blk | None = dc.field(default=None) | dc.field_options(repr_fn='short')
    fron: list[Blk] | None = dc.field(default=None) | dc.field_options(repr_fn='short')
    depth: int = dc.field(default=0) | dc.field_options(unboxed='i32')

    pred: list[Blk] = dc.field(default_factory=list) | dc.field_options(repr_fn='short')
    in_: BSet = dc.field(default_factory=BSet) | dc.field_options(repr_fn='short')
    out: BSet = dc.field(default_factory=BSet) | dc.field_options(repr_fn='short')
    gen: BSet = dc.field(default_factory=BSet) | dc.field_options(repr_fn='short')
    nlive0: int = dc.field(default=0) | dc.field_options(unboxed='i32')
    nlive1: int = dc.field(default=0) | dc.field_options(unboxed='i32')
    loop: int = dc.field(default=0) | dc.field_options(unboxed='i32')
    name: str = ''

    # the IL comments kept for this block (options['comments']): written after its label, never part of the IR
    comments: list[str] | None = dc.field(default=None) | dc.field_options(repr_fn='short')

    @property
    def nins(self) -> int:
        return len(self.ins)

    @property
    def nfron(self) -> int:
        return len(self.fron) if self.fron is not None else 0

    @property
    def npred(self) -> int:
        return len(self.pred)


##
# Calling conventions for `O.call` (encoded in `RINT` pre-ABI, then target `RCALL` bits post-ABI).


CC_DEFAULT = 0
CC_PRESERVE_GPR = 1
CC_PRESERVE_ALL = 2


##
# Target descriptor (qbe struct Target). Function-pointer fields hold callables.


@dc.dataclass(frozen=True, slots=True)
@dc.class_options(no_gc=True)
class Target:
    name: str
    apple: bool = False
    windows: bool = False
    gpr0: int = 0  # first general purpose reg
    ngpr: int = 0
    fpr0: int = 0  # first floating point reg
    nfpr: int = 0
    rglob: int = 0  # bits; globally live regs (e.g., sp, fp)
    nrglob: int = 0
    # bits; registers clobbered by a resuming O.coldmap call sequence before the trampoline saves regs (e.g. arm64 LR)
    coldcall_clobber: int = 0
    rsave: tuple[int, ...] = ()  # caller-save
    nrsave: tuple[int, int] = (0, 0)
    retregs: ta.Callable[[Ref, list[int] | None], int] | None = None
    argregs: ta.Callable[[Ref, list[int] | None], int] | None = None
    callclobber: ta.Callable[[Ref, list[int] | None], int] | None = None
    memargs: ta.Callable[[int], int] | None = None
    abi0: ta.Callable[[Fn, InsBuf, IrDumper | None], None] | None = None
    abi1: ta.Callable[[Fn, InsBuf, ta.Sequence[Typ], Target, IrDumper | None], bool | None] | None = None
    isel: ta.Callable[
        [Fn, InsBuf, Target, StringTable, EmitState, CompileOptions, IrDumper | None, ta.Callable[[], None] | None],
        bool | None,
    ] | None = None
    emitfn: ta.Callable[
        [Fn, Target, StringTable, EmitState, ta.TextIO, CompileOptions, StackMapSink | None],
        None,
    ] | None = None
    emitfin: ta.Callable[[Target, EmitState, ta.TextIO], None] | None = None
    # not in C: emitfn's twin that assembles with asm instead of writing asm text (asmemit.py), where there is one
    asmemitfn: ta.Callable[
        [Fn, Target, StringTable, EmitState, ta.Any, CompileOptions, StackMapSink | None, ta.Callable[[], None] | None],
        None,
    ] | None = None
    asloc: str = ''
    assym: str = ''
    cansel: bool = False
    lse: bool = False
    popcnt: bool = False
    avx2: bool = False
    two_addr: bool = False
    has_scaled_lea: bool = False
    isel_needs_use_lists: bool = True
    prefer_high_slots: bool = False
    scaled_mem_offsets: bool = False
    has_rotate: bool = True
    vbytes: int = 0  # native vector register width in bytes (0 = no vector support)
    vsave_full: bool = False  # whether callee-saved FP regs preserve full vector width across calls
    has_vmulw: bool = False  # whether 32-bit integer vector multiply (`O.vmulw`) is natively supported
