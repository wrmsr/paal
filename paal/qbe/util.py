# ruff: noqa: SLF001
"""
Shared machinery — the translation of qbe's ``util.c`` (plus the globals from ``main.c``).

Each Context owns its instruction scratch buffer, aggregate type table, interned strings, target and debug flags.
Backward emission decrements ``curi`` from zero: a negative index into ``insb``. The buffer grows at its front, so
saved negative indices remain valid through a call that emits more instructions. NINS is still the emission limit.

qbe's pool allocators (``alloc``/``freeall``) and growable vectors (``vnew``/``vgrow``) have no counterpart here:
objects are constructed directly and lists grow natively. Wherever C copies ``Ins`` structs by value out of the scratch
buffer (``idup``/``add_ins``/``emiti``), these helpers copy the objects, preserving value semantics. A pass that fills
the buffer with a block's new instructions may instead make the buffer's objects the block's own
(``b.ins = ctx.get_ins()``), and put an instruction it is done with into the buffer as it is: a slot is never
read before it is written again, so nothing else gets to see the shared object.
"""
import typing as ta

from ..utils import dataclasses as dc
from ..utils.arena import Arena
from .bits import wrap64
from .check import check
from .check import die
from .check import err
from .ops import NOP
from .ops import OCMPD
from .ops import OCMPD1
from .ops import OCMPL
from .ops import OCMPL1
from .ops import OCMPS
from .ops import OCMPS1
from .ops import OCMPW
from .ops import OCMPW1
from .ops import O
from .ops import is_arg
from .ops import is_par
from .ops import optab
from .types import CADDR
from .types import CBITS
from .types import CFEQ
from .types import CFGE
from .types import CFGT
from .types import CFLE
from .types import CFLT
from .types import CFNE
from .types import CFO
from .types import CFUO
from .types import CIEQ
from .types import CINE
from .types import CISGE
from .types import CISGT
from .types import CISLE
from .types import CISLT
from .types import CIUGE
from .types import CIUGT
from .types import CIULE
from .types import CIULT
from .types import CON
from .types import CUNDEF
from .types import KD
from .types import KL
from .types import KS
from .types import KW
from .types import KX
from .types import NCMP
from .types import NCMPI
from .types import NINS
from .types import RCON
from .types import RTMP
from .types import SYM_ZERO
from .types import TMP
from .types import TMP0
from .types import Alias
from .types import Blk
from .types import BSet
from .types import Con
from .types import Fn
from .types import Hint
from .types import Ins
from .types import Phi
from .types import R
from .types import Ref
from .types import Target
from .types import Tmp
from .types import Typ
from .types import ref_type
from .types import ref_val
from .types import rtype


T = ta.TypeVar('T')
U = ta.TypeVar('U')


##
# Global state (qbe util.c statics + main.c globals).


_NOT_SET = object()


class ContextKey(ta.Generic[T]):
    @dc.dataclass(frozen=True, slots=True)
    class Factory(ta.Generic[U]):
        fn: ta.Callable[[Context], U]

        def __call__(self, ctx: Context) -> U:
            return self.fn(ctx)

    _default: T | Factory[T] = ta.cast(ta.Any, _NOT_SET)

    @ta.final
    def __new__(cls):
        raise TypeError


class Context:
    __slots__ = (
        'typ',
        'insb',
        'curi',
        'T',
        'debug',
        'options',
        '_intern_ids',
        '_intern_strs',
        '_tmp_counter',
        'storage',
        'inpath',
        'lnum',
        'arena',
    )

    def __init__(self) -> None:
        super().__init__()

        # The aggregate type table (qbe's `Typ *typ`). Mutated in place only (never reassigned), so direct imports stay
        # valid.
        self.typ: list[Typ] = []

        # The instruction scratch buffer, indexed backward from its end: curi is a negative index, or zero when
        # empty. Growing at the front keeps saved indices valid, including ones held by a caller of emit().
        self.insb: list[Ins] = []
        self.curi: int = 0

        # The selected target (qbe main.c's `Target T`), set via set_target() before compiling.
        self.T: Target = Target(name='')

        # Debug-dump flags (qbe main.c's `char debug['Z'+1]`).
        self.debug: dict[str, bool] = {chr(c): False for c in range(ord('A'), ord('Z') + 1)}

        # Options beyond upstream qbe (paal extensions; all default off, so default output stays byte-identical to
        # qbe's):
        #   'ssa_input':
        #     the caller promises every temp has a single definition that dominates its uses (paal's generated IL does,
        #     by construction). SSA construction then skips phi insertion for such temps instead of rescanning the whole
        #     function per temp - linear instead of quadratic on SSA-form input. The output is equivalent but not
        #     byte-identical to upstream's (upstream renames those temps, which shifts register allocation tie-breaks),
        #     which is why it is opt-in.
        self.options: dict[str, bool] = {
            'ssa_input': False,
            # an extension for diagnostics: keep the IL's `#` comments, each on the block it appears in, and write them
            # after that block's label in the asm. They never enter the IR - no pass sees them - so the code is the same
            # either way.
            'comments': False,
            # an extension for code that cannot carry a data section (paal's jitted code): amd64's float subtraction
            # into its subtrahend's register goes through the reserved xmm15, as division does, instead of negating -
            # which reads a sign mask from a data-section constant.
            'textonly': False,
            # caller promises records/IR are already well-formed and well-typed (paal's MIR -> records path):
            # skips builder regex/typecheck validation and intermediate ssacheck passes; output is byte-identical.
            'trusted_ir': False,
        }

        # String interning table (qbe's itbl); ids are dense indices here, opaque handles either way.
        self._intern_ids: dict[str, int] = {}
        self._intern_strs: list[str] = []

        # new_tmp's static name counter.
        self._tmp_counter: int = 0

        self.storage: dict[type[ContextKey], ta.Any] = {}

        self.inpath: str = '-'
        self.lnum: int = 0
        self.arena: Arena = Arena()

    def grow_insb(self, needed: int) -> None:
        if needed > NINS:
            die('emit, too many instructions')
        size = max(64, 1 << (needed - 1).bit_length())
        self.insb[:0] = ta.cast('list[Ins]', [None] * (size - len(self.insb)))

    def get_ins(self) -> list[Ins]:
        return self.insb[self.curi:] if self.curi else []

    def __getitem__(self, key: type[ContextKey[T]]) -> T:
        try:
            return self.storage[key]
        except KeyError:
            if (dfl := key._default) is _NOT_SET:  # noqa
                raise
            if isinstance(dfl, ContextKey.Factory):
                dfl = dfl(self)
            self.storage[key] = dfl
            return dfl

    @ta.overload
    def get(self, key: type[ContextKey[T]], default: U) -> T | U:
        ...

    @ta.overload
    def get(self, key: type[ContextKey[T]]) -> T | None:
        ...

    def get(self, key, default=None):
        return self.storage.get(key, default)

    def __setitem__(self, key: type[ContextKey[T]], value: T) -> None:
        self.storage[key] = value

    def __delitem__(self, key: type[ContextKey[T]]) -> None:
        del self.storage[key]


##


def set_target(ctx: Context, t: Target) -> None:
    ctx.T = t


def set_inpath(ctx: Context, p: str) -> None:
    ctx.inpath = p


def set_lnum(ctx: Context, n: int) -> None:
    ctx.lnum = n


##


def strhash(s: str) -> int:
    """qbe's hash(): h = c + 17*h over the bytes, as uint32."""

    h = 0
    for c in s.encode('utf-8'):
        h = (c + 17 * h) & 0xFFFFFFFF
    return h


def intern(ctx: Context, s: str) -> int:
    i = ctx._intern_ids.get(s)
    if i is None:
        i = len(ctx._intern_strs)
        ctx._intern_ids[s] = i
        ctx._intern_strs.append(s)

    return i


def str_(ctx: Context, id_: int) -> str:
    check(id_ < len(ctx._intern_strs))
    return ctx._intern_strs[id_]


##


_ONOP = int(O.nop)


def add_ins(vins: list[Ins], i: Ins, arena: Arena | None = None) -> None:
    if i.op != _ONOP:
        if arena is not None:
            vins.append(arena.alloc(Ins, i.op, i.cls, i.to, i.arg0, i.arg1, i.iid))
        else:
            vins.append(Ins(i.op, i.cls, i.to, i.arg0, i.arg1, i.iid))


def add_bins(vins: list[Ins], b: Blk, arena: Arena | None = None) -> None:
    if arena is not None:
        for i in b.ins:
            if i.op != _ONOP:
                vins.append(arena.alloc(Ins, i.op, i.cls, i.to, i.arg0, i.arg1, i.iid))
    else:
        for i in b.ins:
            if i.op != _ONOP:
                vins.append(Ins(i.op, i.cls, i.to, i.arg0, i.arg1, i.iid))


def _build_iscmp() -> tuple[tuple[bool, int, int], ...]:
    tab = [(False, 0, 0)] * NOP
    for op in range(OCMPW, OCMPW1 + 1):
        tab[op] = (True, KW, op - OCMPW)
    for op in range(OCMPL, OCMPL1 + 1):
        tab[op] = (True, KL, op - OCMPL)
    for op in range(OCMPS, OCMPS1 + 1):
        tab[op] = (True, KS, NCMPI + op - OCMPS)
    for op in range(OCMPD, OCMPD1 + 1):
        tab[op] = (True, KD, NCMPI + op - OCMPD)
    return tuple(tab)


# is_cmp's answer per op: it is asked of every instruction, several times a compile
ISCMP: ta.Sequence[tuple[bool, int, int]] = _build_iscmp()


def is_cmp(op: int) -> tuple[bool, int, int]:
    """qbe iscmp(): (is-comparison, operand class, comparison code)."""

    return ISCMP[op]


def igroup(b: Blk, n: int) -> tuple[int, int]:
    """
    qbe igroup(): the half-open index range [i0, i1) of the instruction group containing b.ins[n] (blit pairs,
    par/arg runs, call+args, sel runs).
    """

    ins = b.ins
    op = ins[n].op
    if not GROUPED[op]:
        return n, n + 1
    ie = len(ins)
    i = n
    if op == O.blit0:
        return i, i + 2
    if op == O.blit1:
        return i - 1, i + 1

    if is_par(op):
        while i > 0 and is_par(ins[i - 1].op):
            i -= 1
        i0 = i
        while i < ie and is_par(ins[i].op):
            i += 1
        return i0, i

    if op == O.call or is_arg(op):
        while i > 0 and is_arg(ins[i - 1].op):
            i -= 1
        i0 = i
        while i < ie and ins[i].op != O.call:
            i += 1
        check(i < ie)
        return i0, i + 1

    if op == O.sel1:
        while i > 0 and ins[i - 1].op == O.sel1:
            i -= 1
        i -= 1
        check(ins[i].op == O.sel0)
        op = O.sel0

    if op == O.sel0:
        i0 = i
        i += 1
        while i < ie and ins[i].op == O.sel1:
            i += 1
        return i0, i

    return n, n + 1


# the ops igroup groups with their neighbours; every other instruction is a group of its own
GROUPED: ta.Sequence[bool] = tuple(
    op in (O.blit0, O.blit1, O.call, O.sel0, O.sel1) or is_par(op) or is_arg(op) for op in range(NOP)
)


def argcls(i: Ins, n: int) -> int:
    return optab[i.op].argcls[n][i.cls]


def emit(ctx: Context, op: int, k: int, to: Ref, arg0: Ref, arg1: Ref) -> None:
    curi = ctx.curi - 1
    if -curi > len(ctx.insb):
        ctx.grow_insb(-curi)
    ctx.curi = curi
    ctx.insb[curi] = ctx.arena.alloc(Ins, op, k, to, arg0, arg1)


def emiti(ctx: Context, i: Ins, *, copy: bool = True) -> None:
    """Emit a struct copy, or take ownership when the caller is finished with this instruction."""

    curi = ctx.curi - 1
    if -curi > len(ctx.insb):
        ctx.grow_insb(-curi)
    ctx.curi = curi
    if copy:
        ctx.insb[curi] = ctx.arena.alloc(Ins, i.op, i.cls, i.to, i.arg0, i.arg1)
    else:
        i.iid = 0  # the same positional marker as emiti's freshly constructed copy
        ctx.insb[curi] = i


def nopify(i: Ins) -> None:
    """C's `*i = (Ins){.op = Onop}` — zero the instruction in place (iid is positional, so it survives)."""

    i.op = O.nop
    i.cls = 0
    i.to = R
    i.arg0, i.arg1 = R, R


def idup(b: Blk, ins: ta.Iterable[Ins], arena: Arena | None = None) -> None:
    if arena is not None:
        b.ins = [arena.alloc(Ins, i.op, i.cls, i.to, i.arg0, i.arg1, i.iid) for i in ins]
    else:
        b.ins = [Ins(i.op, i.cls, i.to, i.arg0, i.arg1, i.iid) for i in ins]


# (negation, swap) per comparison code; -1 negation for float codes (qbe cmptab).
_CMPTAB: ta.Sequence[tuple[int, int]] = (
    (CINE, CIEQ),        # Cieq
    (CIEQ, CINE),        # Cine
    (CISLT, CISLE),      # Cisge
    (CISLE, CISLT),      # Cisgt
    (CISGT, CISGE),      # Cisle
    (CISGE, CISGT),      # Cislt
    (CIULT, CIULE),      # Ciuge
    (CIULE, CIULT),      # Ciugt
    (CIUGT, CIUGE),      # Ciule
    (CIUGE, CIUGT),      # Ciult
    (-1, NCMPI + CFEQ),  # NCmpI+Cfeq
    (-1, NCMPI + CFLE),  # NCmpI+Cfge
    (-1, NCMPI + CFLT),  # NCmpI+Cfgt
    (-1, NCMPI + CFGE),  # NCmpI+Cfle
    (-1, NCMPI + CFGT),  # NCmpI+Cflt
    (-1, NCMPI + CFNE),  # NCmpI+Cfne
    (-1, NCMPI + CFO),   # NCmpI+Cfo
    (-1, NCMPI + CFUO),  # NCmpI+Cfuo
)


def cmpop(c: int) -> int:
    """The swapped-operands variant of comparison c."""

    check(0 <= c < NCMP)
    return _CMPTAB[c][1]


def cmpwlneg(op: int) -> int:
    """The negated variant of a w/l comparison op."""

    if OCMPW <= op <= OCMPW1:
        return _CMPTAB[op - OCMPW][0] + OCMPW
    check(OCMPL <= op <= OCMPL1, 'not a wl comparison')
    return _CMPTAB[op - OCMPL][0] + OCMPL


def clsmerge(k1: int, k: int) -> tuple[int, bool]:
    """qbe clsmerge(): merge class k into k1, returning (merged class, error?)."""

    if k1 == KX:
        return k, False
    if (k1 == KW and k == KL) or (k1 == KL and k == KW):
        return KW, False
    return k1, k1 != k


def phicls(t: int, tmp: list[Tmp]) -> int:
    t1 = tmp[t].phi
    if not t1:
        return t
    r = t1
    while True:
        nxt = tmp[r].phi
        if not nxt:
            break
        r = nxt
    cur = t
    while cur != r:
        nxt = tmp[cur].phi
        tmp[cur].phi = r
        cur = nxt
    return r


def phiargn(p: Phi | None, b: Blk) -> int:
    if p is not None:
        for n, pb in enumerate(p.blk):
            if pb is b:
                return n

    return -1


def phiarg(p: Phi, b: Blk) -> Ref:
    n = phiargn(p, b)
    check(n != -1, 'block not found')
    return p.arg[n]


def new_tmp(ctx: Context, prfx: str | None, k: int, fn: Fn) -> Ref:
    tmps = fn.tmp
    t = len(tmps)
    arena = fn.arena
    if prfx is not None:
        ctx._tmp_counter = n = ctx._tmp_counter + 1
        name = f'{prfx}.{n}'
    else:
        name = ''
    # (name, def_, use, ndef, nuse, bid, cost, slot, cls, hint, phi, alias)
    tmps.append(arena.alloc(
        Tmp, name, None, -1, 0, 1, 1, 0, 0, -1, k, arena.alloc(Hint), 0, arena.alloc(Alias),
    ))
    return TMP(t)


def chuse(r: Ref, du: int, fn: Fn) -> None:
    if ref_type(r) == RTMP and ref_val(r) != 0:
        fn.tmp[ref_val(r)].nuse += du


def _index_cons(fn: Fn) -> None:
    # qbe scans fn.con from 1 for the first constant equal to the wanted one, on every newcon/getcon: quadratic in the
    # constants, which paal's code has thousands of (every baked address). The same answer from a dict of first indices
    # - brought up to date with whatever was appended since (isel appends constants too; nothing rewrites one).
    con = fn.con
    con_index = fn.con_index
    con_bits = fn.con_bits
    for i in range(fn.con_indexed, len(con)):
        c = con[i]
        con_index.setdefault((c.type, c.sym.type, c.sym.id, c.bits), i)
        if c.type == CBITS:
            con_bits.setdefault(c.bits, i)

    fn.con_indexed = len(con)


def new_con(c0: Con, fn: Fn) -> Ref:
    bits = c0.bits
    if not -0x8000000000000000 <= bits <= 0x7FFFFFFFFFFFFFFF:
        bits = wrap64(bits)
    c0.bits = bits
    con = fn.con
    if fn.con_indexed != len(con):
        _index_cons(fn)
    sym = c0.sym
    i = fn.con_index.get((c0.type, sym.type, sym.id, bits))
    if i is None:
        i = len(con)
        con.append(fn.arena.alloc(Con, c0.type, sym, bits, c0.flt))

    return CON(i)


def get_con(val: int, fn: Fn) -> Ref:
    if not -0x8000000000000000 <= val <= 0x7FFFFFFFFFFFFFFF:
        val = wrap64(val)
    con = fn.con
    if fn.con_indexed != len(con):
        _index_cons(fn)
    i = fn.con_bits.get(val)
    if i is None:
        i = len(con)
        con.append(fn.arena.alloc(Con, CBITS, SYM_ZERO, val))

    return CON(i)


def add_con(c0: Con, c1: Con, m: int) -> bool:
    if m != 1 and c1.type == CADDR:
        return False

    if c0.type == CUNDEF:
        c0.type = c1.type
        c0.sym = c1.sym
        c0.flt = c1.flt
        c0.bits = wrap64(c1.bits * m)
    else:
        if c1.type == CADDR:
            if c0.type == CADDR:
                return False
            c0.type = CADDR
            c0.sym = c1.sym

        c0.bits = wrap64(c0.bits + c1.bits * m)

    return True


def is_con_bits(fn: Fn, r: Ref) -> int | None:
    """qbe isconbits(): the CBits payload of r, or None."""

    if ref_type(r) == RCON:
        c = fn.con[ref_val(r)]
        if c.type == CBITS:
            return c.bits

    return None


def salloc(ctx: Context, rt: Ref, rs: Ref, fn: Fn) -> None:
    # we need to make sure the stack remains aligned (rsp = 0) mod 16
    fn.dynalloc = True
    if rtype(rs) == RCON:
        sz = fn.con[ref_val(rs)].bits
        if sz < 0 or sz >= 2**31 - 1 - 15:
            err(ctx, f'invalid alloc size {sz}')
        sz = (sz + 15) & -16
        emit(ctx, O.salloc, KL, rt, get_con(sz, fn), R)
    else:
        # r0 = (r + 15) & -16
        r0 = new_tmp(ctx, 'isel', KL, fn)
        r1 = new_tmp(ctx, 'isel', KL, fn)
        emit(ctx, O.salloc, KL, rt, r0, R)
        emit(ctx, O.and_, KL, r0, r1, get_con(-16, fn))
        emit(ctx, O.add, KL, r1, rs, get_con(15, fn))
        if fn.tmp[ref_val(rs)].slot != -1:
            err(ctx, f'unlikely alloc argument %{fn.tmp[ref_val(rs)].name} for %{fn.tmp[ref_val(rt)].name}')


def dumpts(bs: BSet, tmp: list[Tmp], f: ta.TextIO) -> None:
    f.write('[')
    for t in bs.iter_from(TMP0):
        f.write(f' {tmp[t].name}')
    f.write(' ]\n')


# The isel matcher's view of a temporary (qbe struct Num): its number, its operands' numbers, its operands. A block's
# table maps the temporaries the block defines; any other temporary is NUM_TMP.
Num: ta.TypeAlias = tuple[int, int, int, Ref, Ref]
NUM_TMP: Num = (2, 0, 0, R, R)


def runmatch(code: ta.Sequence[int], tn: ta.Mapping[int, Num], ref: Ref, var: list[Ref]) -> None:
    """The mgen-generated matcher bytecode interpreter (see amd64/isel.py)."""

    if ref_type(ref) != RTMP or ref_val(ref) == 0:
        check(False)
    stk: list[Ref] = []
    pc = 0
    get = tn.get
    while (bc := code[pc]) != 0:
        if bc == 1 or bc == 2:  # pushsym, push
            if len(stk) >= 20 or ref_type(ref) != RTMP or ref_val(ref) == 0:
                check(False)
            _, nl, nr, l, r = get(ref_val(ref), NUM_TMP)
            if bc == 1 and nl > nr:
                stk.append(l)
                ref = r
            else:
                stk.append(r)
                ref = l

            pc += 1

        elif bc == 3:  # set
            pc += 1
            var[code[pc]] = ref
            if code[pc + 1] == 0:
                return
            # fall through to pop
            if not stk:
                check(False)
            ref = stk.pop()
            pc += 1

        elif bc == 4:  # pop
            if not stk:
                check(False)
            ref = stk.pop()
            pc += 1

        elif bc == 5:  # switch
            if ref_type(ref) != RTMP or ref_val(ref) == 0:
                check(False)
            n = get(ref_val(ref), NUM_TMP)[0]
            s = pc + 1
            i = code[s]
            s += 1
            while i > 0:
                matched = n == code[s]
                s += 1
                if matched:
                    break
                s += 1
                i -= 1

            pc += code[s]

        else:  # jump
            if bc < 10:
                check(False)
            pc = bc - 10
