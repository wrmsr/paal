# ruff: noqa: SLF001
"""
Shared machinery — the translation of qbe's ``util.c`` (plus the globals from ``main.c``).

Holds the deliberately-global, single-threaded scratch state the C compiler shares across translation units: the
instruction buffer ``insb``/``curi`` (``curi`` is an integer cursor; backward emission via ``emit`` decrements it from
``NINS``), the aggregate type table ``typ``, the string interning table, the selected target ``T``, and the debug-flag
map. ``curi`` and ``T`` are reassigned, so other modules must access them as ``util.curi``/``util.T``.

qbe's pool allocators (``alloc``/``freeall``) and growable vectors (``vnew``/``vgrow``) have no counterpart here:
objects are constructed directly and lists grow natively. Wherever C copies ``Ins`` structs by value out of the scratch
buffer (``idup``/``add_ins``/``emiti``), this port copies the objects, preserving value semantics.
"""
import dataclasses as dc
import typing as ta

from .bits import wrap64
from .check import check
from .check import die
from .check import err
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
from .types import TMP
from .types import TMP0
from .types import Blk
from .types import BSet
from .types import Con
from .types import Fn
from .types import Ins
from .types import NumTable
from .types import Phi
from .types import R
from .types import Ref
from .types import Sym
from .types import Target
from .types import Tmp
from .types import Typ
from .types import rtype


T = ta.TypeVar('T')
U = ta.TypeVar('U')


##
# Global state (qbe util.c statics + main.c globals).


_NOT_SET = object()


class ContextKey(ta.Generic[T]):
    @dc.dataclass(frozen=True)
    class Factory(ta.Generic[U]):
        fn: ta.Callable[[Context], U]

        def __call__(self, ctx: Context) -> U:
            return self.fn(ctx)

    _default: T | Factory[T] = ta.cast(ta.Any, _NOT_SET)

    @ta.final
    def __new__(cls):
        raise TypeError


class Context:
    def __init__(self) -> None:
        super().__init__()

        # The aggregate type table (qbe's `Typ *typ`). Mutated in place only (never reassigned), so direct imports stay
        # valid.
        self.typ: list[Typ] = []

        # The instruction scratch buffer (qbe's `Ins insb[NIns], *curi`). One shared zero Ins fills unused slots,
        # mirroring C's zero-initialized static array; slots are only ever written by whole-object reassignment.
        self.insb: list[Ins] = [Ins()] * NINS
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
        }

        # String interning table (qbe's itbl); ids are dense indices here, opaque handles either way.
        self._intern_ids: dict[str, int] = {}
        self._intern_strs: list[str] = []

        # new_tmp's static name counter.
        self._tmp_counter: int = 0

        self.storage: dict[type[ContextKey], ta.Any] = {}

        self.inpath: str = '-'
        self.lnum: int = 0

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


def add_ins(vins: list[Ins], i: Ins) -> None:
    if i.op == O.nop:
        return
    vins.append(i.copy())


def add_bins(vins: list[Ins], b: Blk) -> None:
    for i in b.ins:
        add_ins(vins, i)


def is_cmp(op: int) -> tuple[bool, int, int]:
    """qbe iscmp(): (is-comparison, operand class, comparison code)."""

    if OCMPW <= op <= OCMPW1:
        return True, KW, op - OCMPW
    if OCMPL <= op <= OCMPL1:
        return True, KL, op - OCMPL
    if OCMPS <= op <= OCMPS1:
        return True, KS, NCMPI + op - OCMPS
    if OCMPD <= op <= OCMPD1:
        return True, KD, NCMPI + op - OCMPD
    return False, 0, 0


def igroup(b: Blk, n: int) -> tuple[int, int]:
    """
    qbe igroup(): the half-open index range [i0, i1) of the instruction group containing b.ins[n] (blit pairs,
    par/arg runs, call+args, sel runs).
    """

    ie = b.nins
    i = n
    op = b.ins[i].op
    if op == O.blit0:
        return i, i + 2
    if op == O.blit1:
        return i - 1, i + 1
    if is_par(op):
        while i > 0 and is_par(b.ins[i - 1].op):
            i -= 1
        i0 = i
        while i < ie and is_par(b.ins[i].op):
            i += 1
        return i0, i
    if op == O.call or is_arg(op):
        while i > 0 and is_arg(b.ins[i - 1].op):
            i -= 1
        i0 = i
        while i < ie and b.ins[i].op != O.call:
            i += 1
        check(i < ie)
        return i0, i + 1
    if op == O.sel1:
        while i > 0 and b.ins[i - 1].op == O.sel1:
            i -= 1
        i -= 1
        check(b.ins[i].op == O.sel0)
        op = O.sel0
    if op == O.sel0:
        i0 = i
        i += 1
        while i < ie and b.ins[i].op == O.sel1:
            i += 1
        return i0, i
    return n, n + 1


def argcls(i: Ins, n: int) -> int:
    return optab[i.op].argcls[n][i.cls]


def emit(ctx: Context, op: int, k: int, to: Ref, arg0: Ref, arg1: Ref) -> None:
    if ctx.curi == 0:
        die('emit, too many instructions')
    ctx.curi -= 1
    ctx.insb[ctx.curi] = Ins(op, k, to, [arg0, arg1])


def emiti(ctx: Context, i: Ins) -> None:
    emit(ctx, i.op, i.cls, i.to, i.arg[0], i.arg[1])


def nopify(i: Ins) -> None:
    """C's `*i = (Ins){.op = Onop}` — zero the instruction in place (iid is positional, so it survives)."""

    i.op = O.nop
    i.cls = 0
    i.to = R
    i.arg = [R, R]


def idup(b: Blk, ins: ta.Iterable[Ins]) -> None:
    b.ins = [i.copy() for i in ins]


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
    t1 = phicls(t1, tmp)
    tmp[t].phi = t1
    return t1


def phiargn(p: Phi | None, b: Blk) -> int:
    if p is not None:
        for n in range(p.narg):
            if p.blk[n] is b:
                return n
    return -1


def phiarg(p: Phi, b: Blk) -> Ref:
    n = phiargn(p, b)
    check(n != -1, 'block not found')
    return p.arg[n]


def new_tmp(ctx: Context, prfx: str | None, k: int, fn: Fn) -> Ref:
    t = fn.ntmp
    tmp = Tmp()
    fn.tmp.append(tmp)
    if prfx is not None:
        ctx._tmp_counter += 1
        tmp.name = f'{prfx}.{ctx._tmp_counter}'
    tmp.cls = k
    tmp.slot = -1
    tmp.nuse = 1
    tmp.ndef = 1
    return TMP(t)


def chuse(r: Ref, du: int, fn: Fn) -> None:
    if rtype(r) == RTMP:
        fn.tmp[r.val].nuse += du


def _index_cons(fn: Fn) -> None:
    # qbe scans fn.con from 1 for the first constant equal to the wanted one, on every newcon/getcon: quadratic in the
    # constants, which paal's code has thousands of (every baked address). The same answer from a dict of first indices
    # - brought up to date with whatever was appended since (isel appends constants too; nothing rewrites one).
    for i in range(fn.con_indexed, fn.ncon):
        c = fn.con[i]
        fn.con_index.setdefault((c.type, c.sym.type, c.sym.id, c.bits), i)
        if c.type == CBITS:
            fn.con_bits.setdefault(c.bits, i)
    fn.con_indexed = fn.ncon


def new_con(c0: Con, fn: Fn) -> Ref:
    c0.bits = wrap64(c0.bits)
    _index_cons(fn)
    i = fn.con_index.get((c0.type, c0.sym.type, c0.sym.id, c0.bits))
    if i is not None:
        return CON(i)
    fn.con.append(c0.copy())
    return CON(fn.ncon - 1)


def get_con(val: int, fn: Fn) -> Ref:
    val = wrap64(val)
    _index_cons(fn)
    c = fn.con_bits.get(val)
    if c is not None:
        return CON(c)
    fn.con.append(Con(type=CBITS, bits=val))
    return CON(fn.ncon - 1)


def add_con(c0: Con, c1: Con, m: int) -> bool:
    if m != 1 and c1.type == CADDR:
        return False
    if c0.type == CUNDEF:
        c0.type = c1.type
        c0.sym = Sym(c1.sym.type, c1.sym.id)
        c0.flt = c1.flt
        c0.bits = wrap64(c1.bits * m)
    else:
        if c1.type == CADDR:
            if c0.type == CADDR:
                return False
            c0.type = CADDR
            c0.sym = Sym(c1.sym.type, c1.sym.id)
        c0.bits = wrap64(c0.bits + c1.bits * m)
    return True


def is_con_bits(fn: Fn, r: Ref) -> int | None:
    """qbe isconbits(): the CBits payload of r, or None."""

    if rtype(r) == RCON:
        c = fn.con[r.val]
        if c.type == CBITS:
            return c.bits
    return None


def salloc(ctx: Context, rt: Ref, rs: Ref, fn: Fn) -> None:
    # we need to make sure the stack remains aligned (rsp = 0) mod 16
    fn.dynalloc = True
    if rtype(rs) == RCON:
        sz = fn.con[rs.val].bits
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
        if fn.tmp[rs.val].slot != -1:
            err(ctx, f'unlikely alloc argument %{fn.tmp[rs.val].name} for %{fn.tmp[rt.val].name}')


def dumpts(bs: BSet, tmp: list[Tmp], f: ta.TextIO) -> None:
    f.write('[')
    for t in bs.iter_from(TMP0):
        f.write(f' {tmp[t].name}')
    f.write(' ]\n')


def runmatch(code: ta.Sequence[int], tn: NumTable, ref: Ref, var: list[Ref]) -> None:
    """The mgen-generated matcher bytecode interpreter (see amd64/isel.py)."""

    check(rtype(ref) == RTMP)
    stk: list[Ref] = []
    pc = 0
    while (bc := code[pc]) != 0:
        if bc in (1, 2):  # pushsym, push
            check(len(stk) < 20)
            check(rtype(ref) == RTMP)
            nl = tn[ref.val].nl
            nr = tn[ref.val].nr
            if bc == 1 and nl > nr:
                stk.append(tn[ref.val].l)
                ref = tn[ref.val].r
            else:
                stk.append(tn[ref.val].r)
                ref = tn[ref.val].l
            pc += 1
        elif bc == 3:  # set
            pc += 1
            var[code[pc]] = ref
            if code[pc + 1] == 0:
                return
            # fall through to pop
            check(len(stk) > 0)
            ref = stk.pop()
            pc += 1
        elif bc == 4:  # pop
            check(len(stk) > 0)
            ref = stk.pop()
            pc += 1
        elif bc == 5:  # switch
            check(rtype(ref) == RTMP)
            n = tn[ref.val].n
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
            check(bc >= 10)
            pc = bc - 10
