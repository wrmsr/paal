"""
Render a MIR Function for qbe: as qbe IL records (``render_records``), which ``qbe.build.Builder`` takes directly with
no text in the middle, and as QBE IL text (``render_function``), which renders those exact records via ``qbe.il.render``
— the form a worker process is sent, and the one to read. Because ``render_function`` formats ``render_records``, there
is one renderer and the text always parses back to the exact same records.
"""
import typing as ta

from ..qbe import il
from ..qbe.bits import wrap64
from ..qbe.ops import J
from ..qbe.ops import O
from ..qbe.types import CADDR
from ..qbe.types import CBITS
from ..qbe.types import CON
from ..qbe.types import INT
from ..qbe.types import KD
from ..qbe.types import KL
from ..qbe.types import KS
from ..qbe.types import KW
from ..qbe.types import KX
from ..qbe.types import SGLO
from ..qbe.types import SYM_ZERO
from ..qbe.types import TMP
from ..qbe.types import TMP0
from ..qbe.types import Blk
from ..qbe.types import BSet
from ..qbe.types import ColdSite
from ..qbe.types import Con
from ..qbe.types import Fn
from ..qbe.types import Ins as QbeIns
from ..qbe.types import Jmp as QbeJmp
from ..qbe.types import Lnk
from ..qbe.types import Phi as QbePhi
from ..qbe.types import R
from ..qbe.types import Ref
from ..qbe.types import Sym
from ..qbe.types import Tmp
from ..qbe.types import ref_val
from ..qbe.util import Context
from ..qbe.util import intern
from ..qbe.util import new_con
from ..qbe.util import set_inpath
from ..qbe.util import set_lnum
from ..utils import check
from ..utils.arena import Arena
from .nodes import Add
from .nodes import Alloc
from .nodes import And
from .nodes import Bin
from .nodes import Block
from .nodes import Call
from .nodes import CasB
from .nodes import Cmp
from .nodes import ColdCall
from .nodes import ColdExit
from .nodes import Comment
from .nodes import Const
from .nodes import Conv
from .nodes import Copy
from .nodes import Div
from .nodes import Function
from .nodes import Jmp
from .nodes import Jnz
from .nodes import Load
from .nodes import Macro
from .nodes import Mul
from .nodes import Or
from .nodes import Phi
from .nodes import Rem
from .nodes import Ret
from .nodes import RetAddr
from .nodes import Sar
from .nodes import Shl
from .nodes import Shr
from .nodes import Store
from .nodes import Sub
from .nodes import Temp
from .nodes import Ty
from .nodes import Udiv
from .nodes import Urem
from .nodes import Xor


##


def comment_text(text: str) -> str:
    # one line, and nothing either text format reads as more than a comment (asm strips /* ... */ blocks first)
    return ' '.join(text.replace('/*', '/ *').replace('*/', '* /').splitlines())


def block_name(label: str, cold: ta.Container[str] = ()) -> str:
    # a cold block's label carries the `.cold` suffix in the IL (docs/54): the layout hint qbe honours - such blocks
    # are laid out after every other block of the function - and the text wall carries it as plain label spelling
    return f'{label}.cold' if label in cold else label


def layout(fn: Function) -> list[Block]:
    """
    The blocks in emission order (docs/54): the hot ones as built, then the cold ones - a guard's miss, a generic
    fallback, a deopt, an error pad - so the path a hit takes is contiguous code. Every block ends in its own
    terminator, so the order is layout only; the entry block is never cold.
    """

    return [b for b in fn.blocks if not b.cold] + [b for b in fn.blocks if b.cold]


##


_CLS_W = il.Cls.W
_CLS_L = il.Cls.L
_CLS_S = il.Cls.S
_CLS_D = il.Cls.D
_MNEMONICS = il.MNEMONICS

_CLS: ta.Mapping[Ty, il.Cls] = {
    Ty.W: _CLS_W,
    Ty.L: _CLS_L,
    Ty.S: _CLS_S,
    Ty.D: _CLS_D,
}

_BIN_CLASSES: tuple[type[Bin], ...] = (
    Add, Sub, Mul, Div, Udiv, Rem, Urem, And, Or, Xor, Shl, Sar, Shr,
)
_BIN_OPS_O: dict[type, O] = {cls: _MNEMONICS[cls.op] for cls in _BIN_CLASSES}

_LOAD_OPS: ta.Mapping[Ty, O] = {ty: _MNEMONICS[f'load{ty.value}'] for ty in Ty}
_STORE_OPS: ta.Mapping[Ty, O] = {ty: _MNEMONICS[f'store{ty.value}'] for ty in Ty}


class _Records:
    def __init__(self, fn: Function) -> None:
        super().__init__()

        self._symbols: ta.Mapping[int, str] | None = fn.meta.get('symbols')
        self._cold = {b.label for b in fn.blocks if b.cold}
        self._out: list[il.Record] = []

        # one operand record per temp / constant (records compare by value: this only saves allocations)
        self._temps: dict[str, il.Temp] = {}
        self._ints: dict[int, il.Int] = {}

    def _int(self, v: int) -> il.Int:
        if (c := self._ints.get(v)) is None:
            c = self._ints[v] = il.Int(wrap64(v))  # (as the lexer reads a constant: modulo 2**64, signed)
        return c

    def _value(self, v: ta.Any) -> il.Operand:
        vt = type(v)
        if vt is Temp:
            name = v.name
            temps = self._temps
            t = temps.get(name)
            if t is None:
                t = temps[name] = il.Temp(name)
            return t

        if vt is Const:
            return self._int(v.value)

        raise TypeError(v)

    def _block_name(self, label: str) -> str:
        return block_name(label, self._cold)

    def _note(self, value: ta.Any) -> None:
        # a known address (a helper, a CPython function) annotated with its name when comments are on (docs/47)
        if self._symbols and type(value) is Const and (name := self._symbols.get(value.value)) is not None:
            self._out.append(il.Comment(name.strip()))

    def _cold_target(self, addr: int, sym: str | None, off: int, indirect: bool) -> il.ColdTarget:
        if sym is not None:
            return il.ColdTarget(il.SymRef(sym, off), indirect=indirect)
        return il.ColdTarget(self._int(addr), indirect=False)

    def _inst(self, inst: ta.Any) -> None:
        out = self._out
        inst_t = type(inst)

        if inst_t is Load:
            ty = inst.ty
            op = _MNEMONICS[inst.op] if inst.op is not None else (O.loadsw if ty is Ty.W else O.load)
            cls = _CLS_L if ty is Ty.L else (_CLS_W if ty is Ty.W else (_CLS_D if ty is Ty.D else _CLS_S))
            out.append(il.Ins(op, (self._value(inst.addr),), il.Def(inst.dst.name, cls)))

        elif inst_t is Store:
            ty = inst.ty
            op = (
                _MNEMONICS[inst.op] if inst.op is not None
                else (O.storel if ty is Ty.L else (O.storew if ty is Ty.W else (O.stored if ty is Ty.D else O.stores)))
            )
            out.append(il.Ins(op, (self._value(inst.val), self._value(inst.addr))))

        elif inst_t is Add:
            ty = inst.ty
            cls = _CLS_L if ty is Ty.L else (_CLS_W if ty is Ty.W else (_CLS_D if ty is Ty.D else _CLS_S))
            out.append(il.Ins(
                O.add,
                (self._value(inst.lhs), self._value(inst.rhs)),
                il.Def(inst.dst.name, cls),
            ))

        elif inst_t is Cmp:
            ty = inst.ty
            cls = _CLS_L if ty is Ty.L else (_CLS_W if ty is Ty.W else (_CLS_D if ty is Ty.D else _CLS_S))
            out.append(il.Ins(
                _MNEMONICS[inst.op],
                (self._value(inst.lhs), self._value(inst.rhs)),
                il.Def(inst.dst.name, cls),
            ))

        elif inst_t is Copy:
            ty = inst.ty
            cls = _CLS_L if ty is Ty.L else (_CLS_W if ty is Ty.W else (_CLS_D if ty is Ty.D else _CLS_S))
            out.append(il.Ins(O.copy, (self._value(inst.src),), il.Def(inst.dst.name, cls)))
            if self._symbols:
                self._note(inst.src)

        elif inst_t is Call:
            iargs = inst.args
            nargs = len(iargs)
            if nargs == 0:
                args: tuple[il.Arg, ...] = ()
            elif nargs == 1:
                a0 = iargs[0]
                t0 = a0.ty
                args = (il.Arg(
                    _CLS_L if t0 is Ty.L else (_CLS_W if t0 is Ty.W else (_CLS_D if t0 is Ty.D else _CLS_S)),
                    self._value(a0.val),
                ),)
            elif nargs == 2:
                a0 = iargs[0]
                t0 = a0.ty
                a1 = iargs[1]
                t1 = a1.ty
                args = (
                    il.Arg(
                        _CLS_L if t0 is Ty.L else (_CLS_W if t0 is Ty.W else (_CLS_D if t0 is Ty.D else _CLS_S)),
                        self._value(a0.val),
                    ),
                    il.Arg(
                        _CLS_L if t1 is Ty.L else (_CLS_W if t1 is Ty.W else (_CLS_D if t1 is Ty.D else _CLS_S)),
                        self._value(a1.val),
                    ),
                )
            else:
                args = tuple([
                    il.Arg(
                        _CLS_L if a.ty is Ty.L else (
                            _CLS_W if a.ty is Ty.W else (_CLS_D if a.ty is Ty.D else _CLS_S)
                        ),
                        self._value(a.val),
                    )
                    for a in iargs
                ])
            if inst.dst is not None:
                ty = check.not_none(inst.ty)
                cls = _CLS_L if ty is Ty.L else (_CLS_W if ty is Ty.W else (_CLS_D if ty is Ty.D else _CLS_S))
                dst: il.Def | None = il.Def(inst.dst.name, cls)
            else:
                dst = None
            out.append(il.Call(self._value(inst.fn), args, dst))
            if self._symbols:
                self._note(inst.fn)

        elif (bin_op := _BIN_OPS_O.get(inst_t)) is not None:
            ty = inst.ty
            cls = _CLS_L if ty is Ty.L else (_CLS_W if ty is Ty.W else (_CLS_D if ty is Ty.D else _CLS_S))
            out.append(il.Ins(
                bin_op,
                (self._value(inst.lhs), self._value(inst.rhs)),
                il.Def(inst.dst.name, cls),
            ))

        elif inst_t is Phi:
            ty = inst.ty
            cls = _CLS_L if ty is Ty.L else (_CLS_W if ty is Ty.W else (_CLS_D if ty is Ty.D else _CLS_S))
            out.append(il.Phi(
                il.Def(inst.dst.name, cls),
                tuple([(self._block_name(lbl), self._value(v)) for lbl, v in inst.incoming]),
            ))

        elif inst_t is Conv:
            ty = inst.ty
            cls = _CLS_L if ty is Ty.L else (_CLS_W if ty is Ty.W else (_CLS_D if ty is Ty.D else _CLS_S))
            out.append(il.Ins(_MNEMONICS[inst.op], (self._value(inst.src),), il.Def(inst.dst.name, cls)))

        elif inst_t is Alloc:
            out.append(il.Ins(O.alloc8, (self._int(inst.size),), il.Def(inst.dst.name, _CLS_L)))

        elif inst_t is Comment:
            out.append(il.Comment(comment_text(inst.text).strip()))

        elif inst_t is CasB:
            out.append(il.Ins(
                O.casb, (self._value(inst.addr), self._value(inst.packed)), il.Def(inst.dst.name, _CLS_W),
            ))

        elif inst_t is RetAddr:
            out.append(il.Ins(O.retaddr, (), il.Def(inst.dst.name, _CLS_L)))

        elif inst_t is ColdCall:
            h_t = self._cold_target(inst.handler, inst.handler_sym, inst.handler_off, inst.handler_indirect)
            c_t = self._cold_target(inst.ctx, inst.ctx_sym, inst.ctx_off, inst.ctx_indirect)
            dst_cm: il.Def | None = il.Def(inst.dst.name, _CLS_L) if inst.dst is not None else None
            out.append(il.ColdMap(
                inst.site_id, h_t, c_t, tuple(self._value(v) for v in inst.vals), is_ret=False, dst=dst_cm,
            ))

        elif isinstance(inst, Bin):
            ty = inst.ty
            cls = _CLS_L if ty is Ty.L else (_CLS_W if ty is Ty.W else (_CLS_D if ty is Ty.D else _CLS_S))
            out.append(il.Ins(
                _MNEMONICS[inst.op],
                (self._value(inst.lhs), self._value(inst.rhs)),
                il.Def(inst.dst.name, cls),
            ))

        elif isinstance(inst, Macro):
            raise TypeError(f'unexpanded macro {inst_t.__name__} reached the renderer (run the expansion pass)')

        else:
            raise TypeError(inst)

    def _term(self, term: ta.Any) -> None:
        tt = type(term)
        if tt is Jmp:
            self._out.append(il.Jmp(self._block_name(term.target)))

        elif tt is Jnz:
            self._out.append(il.Jnz(
                self._value(term.cond),
                self._block_name(term.if_true),
                self._block_name(term.if_false),
            ))

        elif tt is Ret:
            self._out.append(il.Ret(None if term.value is None else self._value(term.value)))

        elif tt is ColdExit:
            h_t = self._cold_target(term.handler, term.handler_sym, term.handler_off, term.handler_indirect)
            c_t = self._cold_target(term.ctx, term.ctx_sym, term.ctx_off, term.ctx_indirect)
            self._out.append(il.ColdMap(
                term.site_id, h_t, c_t, tuple(self._value(v) for v in term.vals), is_ret=True, dst=None,
            ))

        else:
            raise TypeError(term)

    def _block(self, block: Block) -> None:
        term = check.not_none(block.term, lambda: f'block @{block.label} has no terminator')
        self._out.append(il.Label(self._block_name(block.label)))
        for i in block.insts:
            self._inst(i)
        self._term(term)

    def function(self, fn: Function) -> list[il.Record]:
        params = tuple(il.Param(_CLS[p.ty], p.temp.name) for p in fn.params)
        self._out.append(il.FuncBegin(fn.name, _CLS[fn.ret] if fn.ret is not None else None, params))
        for block in layout(fn):
            self._block(block)
        self._out.append(il.FuncEnd())
        return self._out


def render_records(fn: Function) -> list[il.Record]:
    """A MIR Function as qbe IL records, for ``qbe.build.Builder`` without text in the middle."""

    return _Records(fn).function(fn)


def render_function(fn: Function) -> str:
    """A MIR Function as QBE IL text: ``render_records(fn)`` formatted by ``qbe.il.render``."""

    return il.render(render_records(fn))


##
# Direct MIR -> qbe.types.Fn construction (zero il.Record allocations, zero Builder dispatch).


_TY_K: dict[Ty, int] = {
    Ty.W: KW,
    Ty.L: KL,
    Ty.S: KS,
    Ty.D: KD,
}
_MNEMONICS_INT: dict[str, int] = {k: int(v) for k, v in il.MNEMONICS.items()}
_BIN_OPS_INT: dict[type, int] = {cls: int(_MNEMONICS[cls.op]) for cls in _BIN_CLASSES}
_LOAD_OPS_INT: dict[Ty, int] = {ty: int(il.MNEMONICS[f'load{ty.value}']) for ty in Ty}
_STORE_OPS_INT: dict[Ty, int] = {ty: int(il.MNEMONICS[f'store{ty.value}']) for ty in Ty}

_OADD = int(O.add)
_OLOADL = _LOAD_OPS_INT[Ty.L]
_OLOADW = _LOAD_OPS_INT[Ty.W]
_OLOADD = _LOAD_OPS_INT[Ty.D]
_OLOADS = _LOAD_OPS_INT[Ty.S]
_OSTOREL = _STORE_OPS_INT[Ty.L]
_OSTOREW = _STORE_OPS_INT[Ty.W]
_OSTORED = _STORE_OPS_INT[Ty.D]
_OSTORES = _STORE_OPS_INT[Ty.S]

_OPAR = int(O.par)
_OCOPY = int(O.copy)
_OCASB = int(O.casb)
_ORETADDR = int(O.retaddr)
_OALLOC8 = int(O.alloc8)
_OARG = int(O.arg)
_OCALL = int(O.call)
_OCOLDMAP = int(O.coldmap)
_JJMP = int(J.jmp)
_JJNZ = int(J.jnz)
_JRET0 = int(J.ret0)
_JRETW = int(J.retw)
_K0 = 9
_INT_MIN = -(1 << 63)
_INT_MAX = (1 << 63) - 1


def _qbe_tmpref_new(arena: Arena, tmph: dict[str, Ref], tmps: list[Tmp], name: str) -> Ref:
    idx = len(tmps)
    tmps.append(arena.alloc(Tmp, name, None, -1, 0, 1, 1, 0, 0, -1, KX))
    r = TMP(idx)
    tmph[name] = r
    return r


def _qbe_tmpref(arena: Arena, tmph: dict[str, Ref], tmps: list[Tmp], name: str) -> Ref:
    r = tmph.get(name)
    if r is not None:
        return r
    return _qbe_tmpref_new(arena, tmph, tmps, name)


def _qbe_con(arena: Arena, con_refs: dict[int, Ref], con: list[Con], v: int) -> Ref:
    if not (_INT_MIN <= v <= _INT_MAX):
        v = wrap64(v)
    r = con_refs.get(v)
    if r is not None:
        return r
    idx = len(con)
    con.append(arena.alloc(Con, CBITS, SYM_ZERO, v))
    r = CON(idx)
    con_refs[v] = r
    return r


def _qbe_val(
        arena: Arena,
        tmph: dict[str, Ref],
        tmps: list[Tmp],
        con_refs: dict[int, Ref],
        con: list[Con],
        v: ta.Any,
) -> Ref:
    vt = type(v)
    if vt is Temp:
        name = v.name
        r = tmph.get(name)
        if r is not None:
            return r
        return _qbe_tmpref_new(arena, tmph, tmps, name)
    if vt is Const:
        return _qbe_con(arena, con_refs, con, v.value)
    raise TypeError(v)


def _qbe_set_cls(tmps: list[Tmp], r: Ref, k: int) -> None:
    t = tmps[ref_val(r)]
    k1 = t.cls
    if k1 == KX:
        t.cls = k
    elif k1 != k and ((k1 == KW and k == KL) or (k1 == KL and k == KW)):
        t.cls = KW


def _qbe_blk(arena: Arena, blkh: dict[str, Blk], blks: list[Blk], cold: set[str], label: str) -> Blk:
    b = blkh.get(label)
    if b is not None:
        return b
    b = arena.alloc(
        Blk,
        jmp=arena.alloc(QbeJmp),
        in_=arena.alloc(BSet),
        out=arena.alloc(BSet),
        gen=arena.alloc(BSet),
    )
    b.id = len(blks)
    blks.append(b)
    b.name = f'{label}.cold' if label in cold else label
    blkh[label] = b
    return b


def _qbe_cold_target(
        ctx: Context,
        curf: Fn,
        arena: Arena,
        con_refs: dict[int, Ref],
        con: list[Con],
        addr: int,
        sym: str | None,
        off: int,
) -> Ref:
    if sym is not None:
        c = Con(type=CADDR, sym=Sym(type=SGLO, id=intern(ctx, sym)), bits=wrap64(off))
        return new_con(c, curf)
    return _qbe_con(arena, con_refs, con, addr)


def build_qbe_fn(fn: Function, ctx: Context, path: str = '<paal-mir>') -> Fn:
    """
    Build a ``qbe.types.Fn`` directly from a legalized MIR ``Function``, bypassing ``il.Record`` construction and
    ``qbe.build.Builder``. Preserves exact temporary, block, and constant numbering for bit-identical codegen.
    """

    if not fn.blocks:
        raise ValueError('empty function')

    set_inpath(ctx, path)
    set_lnum(ctx, 1)
    ctx.typ.clear()
    ctx.curi = 0

    curf = Fn()
    arena = curf.arena
    tmps = curf.tmp
    fpr0 = ctx.T.fpr0
    fpr_end = fpr0 + ctx.T.nfpr
    for i in range(TMP0):
        tmps.append(arena.alloc(
            Tmp, '', None, -1, 0, 1, 1, 0, 0, -1, KD if fpr0 <= i < fpr_end else KL,
        ))

    con = curf.con
    con.append(arena.alloc(Con, CBITS, SYM_ZERO, 0xDEADDEAD))  # UNDEF
    con.append(arena.alloc(Con, CBITS, SYM_ZERO, 0))
    con_refs: dict[int, Ref] = {0: CON(1)}

    curf.lnk = arena.alloc(Lnk, align=16)
    curf.leaf = True
    curf.retty = KX
    curf.name = fn.name
    curf.vararg = False

    ty_k = _TY_K
    rcls = _K0 if fn.ret is None else ty_k[fn.ret]

    tmph: dict[str, Ref] = {}
    blkh: dict[str, Blk] = {}
    blks = curf.blks
    cold = {b.label for b in fn.blocks if b.cold}
    want_comments = bool(ctx.options.get('comments'))
    symbols: ta.Mapping[int, str] | None = fn.meta.get('symbols') if want_comments else None

    mnemonics = _MNEMONICS_INT
    bin_ops = _BIN_OPS_INT
    ty_l = Ty.L
    ty_w = Ty.W
    ty_d = Ty.D

    insb: list[QbeIns] = []
    for p in fn.params:
        pty = p.ty
        pk = KL if pty is ty_l else (KW if pty is ty_w else (KD if pty is ty_d else KS))
        pr = _qbe_tmpref(arena, tmph, tmps, p.temp.name)
        insb.append(arena.alloc(QbeIns, _OPAR, pk, pr, R, R))
        _qbe_set_cls(tmps, pr, pk)

    blink: Blk | None = None
    for block in layout(fn):
        term: ta.Any = check.not_none(block.term, lambda: f'block @{block.label} has no terminator')
        curb = _qbe_blk(arena, blkh, blks, cold, block.label)
        if blink is None:
            curf.start = curb
        else:
            blink.link = curb
        plink: QbePhi | None = None

        inst: ta.Any
        for inst in block.insts:
            inst_t = type(inst)
            if inst_t is Load:
                r = _qbe_tmpref(arena, tmph, tmps, inst.dst.name)
                ty = inst.ty
                k = KL if ty is ty_l else (KW if ty is ty_w else (KD if ty is ty_d else KS))
                a0 = _qbe_val(arena, tmph, tmps, con_refs, con, inst.addr)
                iop = inst.op
                op = mnemonics[iop] if iop is not None else (
                    _OLOADL if ty is ty_l else (_OLOADW if ty is ty_w else (_OLOADD if ty is ty_d else _OLOADS))
                )
                insb.append(arena.alloc(QbeIns, op, k, r, a0, R))
                _qbe_set_cls(tmps, r, k)

            elif inst_t is Store:
                a0 = _qbe_val(arena, tmph, tmps, con_refs, con, inst.val)
                a1 = _qbe_val(arena, tmph, tmps, con_refs, con, inst.addr)
                iop = inst.op
                if iop is not None:
                    op = mnemonics[iop]
                else:
                    ty = inst.ty
                    op = (
                        _OSTOREL if ty is ty_l
                        else (_OSTOREW if ty is ty_w else (_OSTORED if ty is ty_d else _OSTORES))
                    )
                insb.append(arena.alloc(QbeIns, op, KW, R, a0, a1))

            elif inst_t is Add:
                r = _qbe_tmpref(arena, tmph, tmps, inst.dst.name)
                ty = inst.ty
                k = KL if ty is ty_l else (KW if ty is ty_w else (KD if ty is ty_d else KS))
                a0 = _qbe_val(arena, tmph, tmps, con_refs, con, inst.lhs)
                a1 = _qbe_val(arena, tmph, tmps, con_refs, con, inst.rhs)
                insb.append(arena.alloc(QbeIns, _OADD, k, r, a0, a1))
                _qbe_set_cls(tmps, r, k)

            elif inst_t is Cmp:
                r = _qbe_tmpref(arena, tmph, tmps, inst.dst.name)
                ty = inst.ty
                k = KL if ty is ty_l else (KW if ty is ty_w else (KD if ty is ty_d else KS))
                a0 = _qbe_val(arena, tmph, tmps, con_refs, con, inst.lhs)
                a1 = _qbe_val(arena, tmph, tmps, con_refs, con, inst.rhs)
                insb.append(arena.alloc(QbeIns, mnemonics[inst.op], k, r, a0, a1))
                _qbe_set_cls(tmps, r, k)

            elif inst_t is Copy:
                r = _qbe_tmpref(arena, tmph, tmps, inst.dst.name)
                ty = inst.ty
                k = KL if ty is ty_l else (KW if ty is ty_w else (KD if ty is ty_d else KS))
                a0 = _qbe_val(arena, tmph, tmps, con_refs, con, inst.src)
                insb.append(arena.alloc(QbeIns, _OCOPY, k, r, a0, R))
                _qbe_set_cls(tmps, r, k)
                if want_comments and symbols and type(inst.src) is Const:
                    if (sname := symbols.get(inst.src.value)) is not None:
                        if curb.comments is None:
                            curb.comments = [sname.strip()]
                        else:
                            curb.comments.append(sname.strip())

            elif inst_t is Call:
                if inst.dst is not None:
                    r = _qbe_tmpref(arena, tmph, tmps, inst.dst.name)
                    ty = check.not_none(inst.ty)
                    k = KL if ty is ty_l else (KW if ty is ty_w else (KD if ty is ty_d else KS))
                else:
                    r = R
                    k = KW
                curf.leaf = False
                fn_ref = _qbe_val(arena, tmph, tmps, con_refs, con, inst.fn)
                for ca in inst.args:
                    ar = _qbe_val(arena, tmph, tmps, con_refs, con, ca.val)
                    caty = ca.ty
                    cak = KL if caty is ty_l else (KW if caty is ty_w else (KD if caty is ty_d else KS))
                    insb.append(arena.alloc(QbeIns, _OARG, cak, R, ar, R))
                insb.append(arena.alloc(QbeIns, _OCALL, k, r, fn_ref, R))
                if inst.dst is not None:
                    _qbe_set_cls(tmps, r, k)
                if want_comments and symbols and type(inst.fn) is Const:
                    if (sname := symbols.get(inst.fn.value)) is not None:
                        if curb.comments is None:
                            curb.comments = [sname.strip()]
                        else:
                            curb.comments.append(sname.strip())

            elif (bin_op := bin_ops.get(inst_t)) is not None:
                r = _qbe_tmpref(arena, tmph, tmps, inst.dst.name)
                ty = inst.ty
                k = KL if ty is ty_l else (KW if ty is ty_w else (KD if ty is ty_d else KS))
                a0 = _qbe_val(arena, tmph, tmps, con_refs, con, inst.lhs)
                a1 = _qbe_val(arena, tmph, tmps, con_refs, con, inst.rhs)
                insb.append(arena.alloc(QbeIns, bin_op, k, r, a0, a1))
                _qbe_set_cls(tmps, r, k)

            elif inst_t is Conv:
                r = _qbe_tmpref(arena, tmph, tmps, inst.dst.name)
                ty = inst.ty
                k = KL if ty is ty_l else (KW if ty is ty_w else (KD if ty is ty_d else KS))
                a0 = _qbe_val(arena, tmph, tmps, con_refs, con, inst.src)
                insb.append(arena.alloc(QbeIns, mnemonics[inst.op], k, r, a0, R))
                _qbe_set_cls(tmps, r, k)

            elif inst_t is Phi:
                r = _qbe_tmpref(arena, tmph, tmps, inst.dst.name)
                ty = inst.ty
                k = KL if ty is ty_l else (KW if ty is ty_w else (KD if ty is ty_d else KS))
                pblks: list[Blk] = []
                pargs: list[Ref] = []
                for lbl, v in inst.incoming:
                    pblks.append(_qbe_blk(arena, blkh, blks, cold, lbl))
                    pargs.append(_qbe_val(arena, tmph, tmps, con_refs, con, v))
                qp = arena.alloc(QbePhi, to=r, cls=k, arg=pargs, blk=pblks)
                curf.phis.append(qp)
                if plink is None:
                    curb.phi = qp
                else:
                    plink.link = qp
                plink = qp
                tmps[ref_val(r)].cls = k

            elif inst_t is Comment:
                if want_comments:
                    if curb.comments is None:
                        curb.comments = [comment_text(inst.text).strip()]
                    else:
                        curb.comments.append(comment_text(inst.text).strip())

            elif inst_t is Alloc:
                r = _qbe_tmpref(arena, tmph, tmps, inst.dst.name)
                a0 = _qbe_con(arena, con_refs, con, inst.size)
                insb.append(arena.alloc(QbeIns, _OALLOC8, KL, r, a0, R))
                _qbe_set_cls(tmps, r, KL)

            elif inst_t is CasB:
                r = _qbe_tmpref(arena, tmph, tmps, inst.dst.name)
                a0 = _qbe_val(arena, tmph, tmps, con_refs, con, inst.addr)
                a1 = _qbe_val(arena, tmph, tmps, con_refs, con, inst.packed)
                insb.append(arena.alloc(QbeIns, _OCASB, KW, r, a0, a1))
                _qbe_set_cls(tmps, r, KW)

            elif inst_t is RetAddr:
                r = _qbe_tmpref(arena, tmph, tmps, inst.dst.name)
                curf.leaf = False
                insb.append(arena.alloc(QbeIns, _ORETADDR, KL, r, R, R))
                _qbe_set_cls(tmps, r, KL)

            elif inst_t is ColdCall:
                curf.leaf = False
                h_ref = _qbe_cold_target(
                    ctx, curf, arena, con_refs, con, inst.handler, inst.handler_sym, inst.handler_off,
                )
                c_ref = _qbe_cold_target(ctx, curf, arena, con_refs, con, inst.ctx, inst.ctx_sym, inst.ctx_off)
                vals_q = [_qbe_val(arena, tmph, tmps, con_refs, con, v) for v in inst.vals]
                sidx = len(curf.cold_sites)
                curf.cold_sites.append(ColdSite(
                    site_id=inst.site_id,
                    handler=h_ref,
                    ctx=c_ref,
                    handler_indirect=inst.handler_indirect,
                    ctx_indirect=inst.ctx_indirect,
                    is_ret=False,
                    vals=vals_q,
                ))
                if inst.dst is not None:
                    r = _qbe_tmpref(arena, tmph, tmps, inst.dst.name)
                    insb.append(arena.alloc(QbeIns, _OCOLDMAP, KL, r, INT(sidx), R))
                    _qbe_set_cls(tmps, r, KL)
                else:
                    insb.append(arena.alloc(QbeIns, _OCOLDMAP, KL, R, INT(sidx), R))

            elif isinstance(inst, Bin):
                r = _qbe_tmpref(arena, tmph, tmps, inst.dst.name)
                ty = inst.ty
                k = KL if ty is ty_l else (KW if ty is ty_w else (KD if ty is ty_d else KS))
                a0 = _qbe_val(arena, tmph, tmps, con_refs, con, inst.lhs)
                a1 = _qbe_val(arena, tmph, tmps, con_refs, con, inst.rhs)
                insb.append(arena.alloc(QbeIns, mnemonics[inst.op], k, r, a0, a1))
                _qbe_set_cls(tmps, r, k)

            elif isinstance(inst, Macro):
                raise TypeError(f'unexpanded macro {inst_t.__name__} reached the renderer (run the expansion pass)')

            else:
                raise TypeError(inst)

        tt = type(term)
        if tt is Jmp:
            curb.jmp.type = _JJMP
            curb.s1 = _qbe_blk(arena, blkh, blks, cold, term.target)

        elif tt is Jnz:
            curb.jmp.type = _JJNZ
            curb.jmp.arg = _qbe_val(arena, tmph, tmps, con_refs, con, term.cond)
            curb.s1 = _qbe_blk(arena, blkh, blks, cold, term.if_true)
            curb.s2 = _qbe_blk(arena, blkh, blks, cold, term.if_false)

        elif tt is Ret:
            if term.value is None:
                curb.jmp.type = _JRET0
            else:
                if rcls == _K0:
                    raise ValueError('return value in a function that returns nothing')
                curb.jmp.type = _JRETW + rcls
                curb.jmp.arg = _qbe_val(arena, tmph, tmps, con_refs, con, term.value)

        elif tt is ColdExit:
            curf.leaf = False
            h_ref = _qbe_cold_target(ctx, curf, arena, con_refs, con, term.handler, term.handler_sym, term.handler_off)
            c_ref = _qbe_cold_target(ctx, curf, arena, con_refs, con, term.ctx, term.ctx_sym, term.ctx_off)
            vals_q = [_qbe_val(arena, tmph, tmps, con_refs, con, v) for v in term.vals]
            sidx = len(curf.cold_sites)
            curf.cold_sites.append(ColdSite(
                site_id=term.site_id,
                handler=h_ref,
                ctx=c_ref,
                handler_indirect=term.handler_indirect,
                ctx_indirect=term.ctx_indirect,
                is_ret=True,
                vals=vals_q,
            ))
            insb.append(arena.alloc(QbeIns, _OCOLDMAP, KL, R, INT(sidx), R))
            curb.jmp.type = _JRET0

        else:
            raise TypeError(term)

        curb.ins = insb
        insb = []
        blink = curb

    curf.nblk = len(blks)
    return curf
