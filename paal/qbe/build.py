"""
The IR builder and typechecker — the non-textual half of qbe's ``parse.c``.

``Builder`` consumes ``il.Record`` streams directly — from paal's MIR in normal JIT compilation, or from
``parse.Parser`` when reading IL text — without importing or touching any lexer/parser code. It resolves names into
constants and types against a ``Context``, fills the instruction buffer, builds and typechecks each ``Fn``, and runs
the ``dbgfile`` / ``data`` / ``func`` callbacks.

It also enforces the structural checks that qbe's parser used to enforce by position in the grammar (a label first, phis
at a block's head, nothing after a terminator but a label, one environment, one ``...``, lexer-valid identifiers,
single-line comments), so every record stream ``Builder`` accepts renders cleanly to IL text via ``il.render`` and
parses back to equal records.
"""
import typing as ta

from . import cfg
from . import il
from .bits import wrap64
from .check import err
from .check import nn
from .ops import NPUBOP
from .ops import J
from .ops import O
from .ops import is_ret
from .ops import optab
from .types import CADDR
from .types import CBITS
from .types import DB
from .types import DEND
from .types import DH
from .types import DL
from .types import DSTART
from .types import DW
from .types import DZ
from .types import FB
from .types import FD
from .types import FEND
from .types import FH
from .types import FL
from .types import FPAD
from .types import FS
from .types import FTYP
from .types import FW
from .types import INT
from .types import KD
from .types import KL
from .types import KW
from .types import KX
from .types import NFIELD
from .types import NINS
from .types import RCON
from .types import RTMP
from .types import RTYPE
from .types import SEXT
from .types import SGLO
from .types import STHR
from .types import TMP
from .types import TMP0
from .types import TYPE
from .types import Blk
from .types import BSet
from .types import ColdSite
from .types import Con
from .types import Dat
from .types import Field
from .types import Fn
from .types import Ins
from .types import Lnk
from .types import Phi
from .types import R
from .types import Ref
from .types import Sym
from .types import Tmp
from .types import Typ
from .types import f32_to_bits
from .types import f64_to_bits
from .types import ref_type
from .types import ref_val
from .types import rsval
from .types import rtype
from .util import Context
from .util import get_con
from .util import intern
from .util import new_con
from .util import new_tmp
from .util import set_inpath
from .util import set_lnum


##
# Sub-word and aggregate classes (qbe parse.c local enum; Ksb matches Oarg/Opar/Jret). il.Cls carries the same values.


KSB = 4
KUB = 5
KSH = 6
KUH = 7
KC = 8
K0 = 9


##
# Where the Builder is in the stream: parse.c's parser states (what may come next in a function body), plus the top
# level and a data definition's body.


PXXX = 0
PLBL = 1
PPHI = 2
PINS = 3
PDAT = 4

NPRED = 63

_FIELD_LAYOUT: ta.Mapping[il.Size, tuple[int, int, int]] = {  # (field type, size, log2 alignment)
    il.Size.D: (FD, 8, 3),
    il.Size.L: (FL, 8, 3),
    il.Size.S: (FS, 4, 2),
    il.Size.W: (FW, 4, 2),
    il.Size.H: (FH, 2, 1),
    il.Size.B: (FB, 1, 0),
}

_DAT_TYPES: ta.Mapping[il.Size, int] = {
    il.Size.L: DL,
    il.Size.W: DW,
    il.Size.H: DH,
    il.Size.B: DB,
    il.Size.S: DW,
    il.Size.D: DL,
    il.Size.Z: DZ,
}

_INT_MIN = -(1 << 63)
_INT_MAX = (1 << 63) - 1

# a class specifier's class (an aggregate's is found by name)
_CLS_K: ta.Mapping[il.ClsSpec, int] = {c: int(c) for c in il.Cls}

_OSTOREB = int(O.storeb)
_OSTORED = int(O.stored)
_OVASTART = int(O.vastart)
_OSTLRL = int(O.stlrl)
_OSTLRB = int(O.stlrb)
_OLDARL = int(O.ldarl)
_OSQRTD = int(O.sqrtd)
_ORETADDR = int(O.retaddr)
_NPUBOP = int(NPUBOP)


##


class Builder:
    """
    parse.c without its lexer and grammar: records in (``feed`` / ``feed_all``), and against a Context, what parse.c
    does with what it read - temporaries, blocks, constants and types resolved by name, the instruction buffer filled,
    each function built, typechecked and passed to ``func``, each data item to ``data``, each ``dbgfile`` to
    ``dbgfile``.

    It also checks what the grammar used to enforce by where it reads (statement order, names the lexer can read,
    single-line comments), so a stream it accepts is one IL text can say: ``il.render`` spells it, and the parser reads
    that back to the same records.
    """

    def __init__(
            self,
            ctx: Context,
            path: str = '-',
            *,
            dbgfile: ta.Callable[[str], None],
            data: ta.Callable[[Dat], None],
            func: ta.Callable[[Fn], None],
    ) -> None:
        super().__init__()

        self._ctx = ctx
        self._trusted = bool(ctx.options.get('trusted_ir'))
        self._dbgfile = dbgfile
        self._data = data
        self._func = func

        set_inpath(ctx, path)
        set_lnum(ctx, 1)
        ctx.typ.clear()

        self._ps = PXXX

        # Function state (qbe parse.c statics).
        self._curf: Fn = Fn()
        self._tmph: dict[str, Ref] = {}
        # the instructions read since the last block was closed (qbe's insb, which the passes fill from its other end)
        self._insb: list[Ins] = []
        self._plink: Phi | None = None  # phi whose .link is the append slot; None -> curb.phi
        self._curb: Blk | None = None
        self._blink: Blk | None = None  # block whose .link is the append slot; None -> curf.start
        self._blkh: dict[str, Blk] = {}
        self._nblk: int = 0
        self._rcls: int = 0

        # comments read before the current function's first block (options['comments']): they go to that block
        self._pending_comments: list[str] = []

        # parse.c's one Dat per data definition, refilled and passed to the data callback for each item
        self._dat = Dat()

        # feed's dispatch: a record's own class to what reads it - the functions, not methods bound to this Builder,
        # which would make it part of a cycle: with the Context and the function it holds, it is to be freed when the
        # last reference to it goes, not when the collector next runs
        cls = type(self)
        self._readers: ta.Mapping[type, ta.Callable[[ta.Any, ta.Any], None]] = {
            il.Ins: cls._ins,
            il.Call: cls._call,
            il.Label: cls._label,
            il.Jnz: cls._jnz,
            il.Jmp: cls._jmp,
            il.Phi: cls._phi,
            il.Comment: cls._comment,
            il.Ret: cls._ret,
            il.Blit: cls._blit,
            il.ColdMap: cls._cold_map,
            il.DbgLoc: cls._dbgloc,
            il.Hlt: cls._hlt,
            il.FuncBegin: cls._func_begin,
            il.FuncEnd: cls._func_end,
            il.DataBegin: cls._data_begin,
            il.DataItem: cls._data_item,
            il.DataEnd: cls._data_end,
            il.TypeDef: cls._typedef,
            il.DbgFile: cls._dbgfile_rec,
        }

    #

    def err(self, msg: str) -> ta.NoReturn:
        err(self._ctx, msg)

    def _expect_top(self) -> None:
        if self._ps != PXXX:
            self.err('top-level definition expected')

    def _expect_body(self) -> None:
        if self._ps == PLBL:
            self.err('label or } expected')
        if self._ps != PPHI and self._ps != PINS:
            self.err('instruction outside a function body')

    #

    def _tmpref(self, name: str) -> Ref:
        r = self._tmph.get(name)
        if r is not None:
            return r
        if not self._trusted and not il.is_ident(name):
            self.err(f'invalid temporary name {name!r}')
        tmps = self._curf.tmp
        a = self._curf.arena
        # (new_tmp with no prefix, and the name: name, def_, use_off, use_cap, ndef, nuse, bid, cost, slot, cls)
        tmps.append(a.alloc(
            Tmp, name, None, -1, 0, 1, 1, 0, 0, -1, KX,
        ))
        self._tmph[name] = r = TMP(len(tmps) - 1)
        return r

    def _ref(self, v: il.Operand) -> Ref:
        if isinstance(v, il.Temp):
            # (_tmpref, without the call for a temporary seen before: most operands)
            r = self._tmph.get(v.name)
            if r is not None:
                return r
            return self._tmpref(v.name)

        if isinstance(v, il.Int):
            if not _INT_MIN <= v.value <= _INT_MAX:
                self.err(f'integer constant {v.value} is not a signed 64-bit value')

            # (new_con of the constant, without making it to look it up: the constants parsed so far that are bits have
            # no symbol, so the one equal to it is the one get_con finds - the first with these bits)
            return get_con(v.value, self._curf)

        if isinstance(v, il.Single):
            c = self._curf.arena.alloc(Con, type=CBITS, bits=f32_to_bits(v.value), flt=1)

        elif isinstance(v, il.Double):
            c = self._curf.arena.alloc(Con, type=CBITS, bits=wrap64(f64_to_bits(v.value)), flt=2)

        elif isinstance(v, il.Global):
            if not il.is_global_name(v.name):
                self.err(f'invalid symbol name {v.name!r}')
            sym = self._curf.arena.alloc(
                Sym, (SEXT if v.extern else 0) | (STHR if v.thread else 0), intern(self._ctx, v.name),
            )
            c = self._curf.arena.alloc(Con, type=CADDR, sym=sym)

        else:
            raise TypeError(v)

        return new_con(c, self._curf)

    def _findtyp(self, name: str, i: int) -> int:
        while i > 0:
            i -= 1
            if name == self._ctx.typ[i].name:
                return i

        return self.err(f'undefined type :{name}')

    def _cls(self, spec: il.ClsSpec) -> tuple[int, int]:
        """A class specifier as (k, type index) - the index is only meaningful for KC."""

        if isinstance(spec, il.Agg):
            return KC, self._findtyp(spec.name, len(self._ctx.typ))
        return int(spec), 0

    def _findblk(self, name: str) -> Blk:
        b = self._blkh.get(name)
        if b is None:
            if not self._trusted and not il.is_ident(name):
                self.err(f'invalid label name {name!r}')
            b = cfg.new_blk(self._curf)
            b.id = self._nblk
            self._nblk += 1
            b.name = name
            self._blkh[name] = b

        return b

    def _lnk(self, lnk: il.Linkage, align: int) -> Lnk:
        for s in (lnk.section, lnk.section_flags):
            if s is not None and not il.is_quoted(s):
                self.err(f'invalid section string {s!r}')

        if lnk.section_flags is not None and lnk.section is None:
            self.err('section flags without a section')
        return Lnk(
            export=lnk.export,
            thread=lnk.thread,
            common=lnk.common,
            align=align,
            sec=lnk.section,
            secf=lnk.section_flags,
        )

    #

    def _append_blk(self, b: Blk) -> None:
        if self._blink is None:
            self._curf.start = b
        else:
            self._blink.link = b

    def _append_phi(self, p: Phi) -> None:
        if self._plink is None:
            nn(self._curb).phi = p
        else:
            self._plink.link = p

        self._plink = p

    def _closeblk(self) -> None:
        nn(self._curb).ins = self._insb
        self._insb = []
        self._blink = self._curb

    def _ins_tail(self, op: int, k: int, r: Ref, arg0: Ref, arg1: Ref) -> None:
        # the Ins: label of qbe's parseline
        insb = self._insb
        if len(insb) >= NINS:
            self.err('too many instructions')
        insb.append(self._curf.arena.alloc(Ins, op, k, r, arg0, arg1))
        self._ps = PINS

    def _params(self, params: ta.Iterable[il.FuncParam]) -> None:
        insb = self._insb
        arena = self._curf.arena
        hasenv = False
        for p in params:
            if len(insb) >= NINS:
                self.err('too many instructions')

            if isinstance(p, il.EnvParam):
                if hasenv:
                    self.err('only one environment allowed')
                hasenv = True
                i = arena.alloc(Ins, O.pare, KL, self._tmpref(p.name), R, R)
            else:
                k, ty = self._cls(p.cls)
                r = self._tmpref(p.name)
                if k == KC:
                    i = arena.alloc(Ins, O.parc, KL, r, TYPE(ty), R)

                elif k >= KSB:
                    i = arena.alloc(Ins, O.parsb + (k - KSB), KW, r, R, R)

                else:
                    i = arena.alloc(Ins, O.par, k, r, R, R)

            insb.append(i)

    def _args(self, args: ta.Iterable[il.CallArg]) -> None:
        insb = self._insb
        arena = self._curf.arena
        hasenv = False
        vararg = False
        for a in args:
            if len(insb) >= NINS:
                self.err('too many instructions')

            if isinstance(a, il.VarArgs):
                if vararg:
                    self.err("only one '...' allowed")
                vararg = True
                i = arena.alloc(Ins, O.argv, 0, R, R, R)

            elif isinstance(a, il.EnvArg):
                if hasenv:
                    self.err('only one environment allowed')
                hasenv = True
                i = arena.alloc(Ins, O.arge, KL, R, self._ref(a.value), R)

            else:
                k, ty = self._cls(a.cls)
                r = self._ref(a.value)
                if k == KC:
                    i = arena.alloc(Ins, O.argc, KL, R, TYPE(ty), r)

                elif k >= KSB:
                    i = arena.alloc(Ins, O.argsb + (k - KSB), KW, R, r, R)

                else:
                    i = arena.alloc(Ins, O.arg, k, R, r, R)

            insb.append(i)

    # Function bodies (qbe parseline). Each statement resolves its names in the order parse.c read them: the result, its
    # class, then the operands left to right - the numbering of temporaries, blocks and constants depends on it.

    def _label(self, rec: il.Label) -> None:
        if self._ps not in (PLBL, PPHI, PINS):
            self.err('label outside a function body')
        b = self._findblk(rec.name)
        curb = self._curb
        if curb is not None and curb.jmp.type == J.xxx:
            self._closeblk()
            curb.jmp.type = J.jmp
            curb.s1 = b

        if b.jmp.type != J.xxx:
            self.err(f'multiple definitions of block @{b.name}')
        self._append_blk(b)
        self._curb = b
        if self._pending_comments:
            if b.comments is None:
                b.comments = list(self._pending_comments)
            else:
                b.comments += self._pending_comments
            self._pending_comments.clear()

        self._plink = None
        self._ps = PPHI

    def _phi(self, rec: il.Phi) -> None:
        self._expect_body()
        r = self._tmpref(rec.dst.name)
        k, _ = self._cls(rec.dst.cls)
        if k >= KSB:
            self.err('size class must be w, l, s, or d')
        if len(rec.incoming) > NPRED:
            self.err('too many arguments')
        blks: list[Blk] = []
        args: list[Ref] = []
        for lbl, v in rec.incoming:
            blks.append(self._findblk(lbl))
            args.append(self._ref(v))

        if self._ps != PPHI or self._curb is self._curf.start:
            self.err('unexpected phi instruction')
        self._append_phi(cfg.new_phi(self._curf, to=r, cls=k, arg=args, blk=blks))

    def _ins(self, rec: il.Ins) -> None:
        if self._ps != PPHI and self._ps != PINS:
            self._expect_body()
        op = rec.op
        if rec.dst is None:
            if not (_OSTOREB <= op <= _OSTORED or op in (_OVASTART, _OSTLRL, _OSTLRB)):
                self.err('label, instruction or jump expected')
            r = R
            k = KW
        else:
            d_name = rec.dst.name
            d_cls = rec.dst.cls
            r = self._tmpref(d_name)
            kk = _CLS_K.get(d_cls)
            if kk is None:
                k, _ = self._cls(d_cls)
            else:
                k = kk

        if not (0 < op < _NPUBOP or _OLDARL <= op <= _ORETADDR):
            self.err('invalid instruction')
        if op == _ORETADDR:
            self._curf.leaf = False
        if op == _OVASTART and not self._curf.vararg:
            self.err('cannot use vastart in non-variadic function')
        if k >= KSB:
            self.err('size class must be w, l, s, or d')
        ra = rec.args
        n = len(ra)
        if n > NPRED:
            self.err('too many arguments')
        a0 = self._ref(ra[0]) if n > 0 else R
        a1 = self._ref(ra[1]) if n > 1 else R
        insb = self._insb
        if len(insb) >= NINS:
            self.err('too many instructions')
        insb.append(self._curf.arena.alloc(Ins, op, k, r, a0, a1))
        self._ps = PINS

    def _call(self, rec: il.Call) -> None:
        self._expect_body()
        r = R
        k = KW
        ty = 0
        if rec.dst is not None:
            r = self._tmpref(rec.dst.name)
            k, ty = self._cls(rec.dst.cls)

        self._curf.leaf = False
        fn = self._ref(rec.fn)
        self._args(rec.args)
        a1 = R
        if k == KC:
            k = KL
            a1 = TYPE(ty)

        if k >= KSB:
            k = KW
        self._ins_tail(O.call, k, r, fn, a1)

    def _cold_target_ref(self, target: il.ColdTarget) -> Ref:
        ref = target.ref
        if isinstance(ref, il.Int):
            if target.indirect:
                self.err('indirect coldmap target requires symbol reference')
            return get_con(wrap64(ref.value), self._curf)
        if not il.is_global_name(ref.name):
            self.err(f'invalid global name: {ref.name!r}')
        c = Con(type=CADDR, sym=Sym(type=SGLO, id=intern(self._ctx, ref.name)), bits=wrap64(ref.offset))
        return new_con(c, self._curf)

    def _cold_map(self, rec: il.ColdMap) -> None:
        self._expect_body()
        self._curf.leaf = False
        handler_ref = self._cold_target_ref(rec.handler)
        ctx_ref = self._cold_target_ref(rec.ctx)
        vals = [self._ref(v) for v in rec.vals]
        site_idx = len(self._curf.cold_sites)
        site = ColdSite(
            site_id=rec.site_id,
            handler=handler_ref,
            ctx=ctx_ref,
            handler_indirect=rec.handler.indirect,
            ctx_indirect=rec.ctx.indirect,
            is_ret=rec.is_ret,
            vals=vals,
        )
        self._curf.cold_sites.append(site)
        if rec.is_ret:
            if rec.dst is not None:
                self.err('coldexit cannot have a destination')
            self._ins_tail(O.coldmap, KL, R, INT(site_idx), R)
            cb = nn(self._curb)
            cb.jmp.type = J.ret0
            self._closeblk()
            self._ps = PLBL
            return

        r = R
        k = KL
        if rec.dst is not None:
            r = self._tmpref(rec.dst.name)
            k, _ = self._cls(rec.dst.cls)
            if k != KL:
                self.err('coldmap destination must have class l')
        self._ins_tail(O.coldmap, k, r, INT(site_idx), R)

    def _blit(self, rec: il.Blit) -> None:
        self._expect_body()
        insb = self._insb
        src = self._ref(rec.src)
        dst = self._ref(rec.dst)
        size = self._ref(rec.size)
        if len(insb) >= NINS - 1:
            self.err('too many instructions')
        arena = self._curf.arena
        insb.append(arena.alloc(Ins, O.blit0, 0, R, src, dst))
        if rtype(size) != RCON:
            self.err('blit size must be constant')
        c = self._curf.con[ref_val(size)]
        rr = INT(c.bits)
        if c.type != CBITS or rsval(rr) < 0 or rsval(rr) != c.bits:
            self.err('invalid blit size')
        insb.append(arena.alloc(Ins, O.blit1, 0, R, rr, R))
        self._ps = PINS

    def _dbgloc(self, rec: il.DbgLoc) -> None:
        self._expect_body()
        a0 = INT(rec.line)
        if ref_val(a0) != rec.line:
            self.err('line number too big')
        a1 = INT(rec.col)
        if ref_val(a1) != rec.col:
            self.err('column number too big')
        self._ins_tail(O.dbgloc, KW, R, a0, a1)

    def _ret(self, rec: il.Ret) -> None:
        self._expect_body()
        cb = nn(self._curb)
        cb.jmp.type = J.retw + self._rcls
        if rec.value is None:
            cb.jmp.type = J.ret0
        else:
            if self._rcls == K0:
                self.err('return value in a function that returns nothing')
            cb.jmp.arg = self._ref(rec.value)

        self._closeblk()
        self._ps = PLBL

    def _jmp(self, rec: il.Jmp) -> None:
        self._expect_body()
        cb = nn(self._curb)
        cb.jmp.type = J.jmp
        cb.s1 = self._findblk(rec.target)
        if cb.s1 is self._curf.start:
            self.err('invalid jump to the start block')
        self._closeblk()
        self._ps = PLBL

    def _jnz(self, rec: il.Jnz) -> None:
        self._expect_body()
        cb = nn(self._curb)
        cb.jmp.type = J.jnz
        cb.jmp.arg = self._ref(rec.cond)
        cb.s1 = self._findblk(rec.if_true)
        cb.s2 = self._findblk(rec.if_false)
        if cb.s1 is self._curf.start or cb.s2 is self._curf.start:
            self.err('invalid jump to the start block')
        self._closeblk()
        self._ps = PLBL

    def _hlt(self, rec: il.Hlt) -> None:
        self._expect_body()
        nn(self._curb).jmp.type = J.hlt
        self._closeblk()
        self._ps = PLBL

    def _comment(self, rec: il.Comment) -> None:
        if not il.is_comment_text(rec.text):
            self.err(f'invalid comment text {rec.text!r}')
        if not self._ctx.options['comments']:
            return

        if self._curb is not None:
            if self._curb.comments is None:
                self._curb.comments = [rec.text]
            else:
                self._curb.comments.append(rec.text)
        else:
            self._pending_comments.append(rec.text)

    # Functions (qbe parsefn).

    def _func_begin(self, rec: il.FuncBegin) -> None:
        self._expect_top()
        ctx = self._ctx
        if rec.linkage.thread:
            self.err('only data may have thread linkage')
        if not il.is_global_name(rec.name):
            self.err(f'invalid function name {rec.name!r}')

        # Library use: qbe's err() exits, so its per-function tables are only cleared on success; here err() raises, and
        # a caller that carries on would find the failed function's blocks and temps still defined. Start every function
        # clean.
        self._blkh.clear()
        self._tmph.clear()

        self._curb = None
        self._nblk = 0
        ctx.curi = 0
        self._insb = []
        self._curf = curf = Fn()
        for i in range(TMP0):
            if ctx.T.fpr0 <= i < ctx.T.fpr0 + ctx.T.nfpr:
                new_tmp(ctx, None, KD, curf)
            else:
                new_tmp(ctx, None, KL, curf)

        curf.con.append(curf.arena.alloc(Con, type=CBITS, bits=0xDEADDEAD))  # UNDEF
        curf.con.append(curf.arena.alloc(Con, type=CBITS, bits=0))
        curf.lnk = self._lnk(rec.linkage, 16)
        curf.leaf = True
        self._blink = None
        curf.retty = KX
        if rec.ret is None:
            self._rcls = K0
        else:
            self._rcls, ty = self._cls(rec.ret)
            if self._rcls == KC:
                curf.retty = ty

        curf.name = rec.name
        curf.vararg = rec.vararg
        self._params(rec.params)
        self._ps = PLBL

    def _func_end(self, rec: il.FuncEnd) -> None:
        if self._ps not in (PLBL, PPHI, PINS):
            self.err('} outside a function body')
        curb = self._curb
        if curb is None:
            self.err('empty function')
        if curb.jmp.type == J.xxx:
            self.err('last block misses jump')
        curf = self._curf
        curf.mem = []
        curf.nblk = self._nblk
        curf.rpo = []
        self._blkh.clear()
        self._tmph.clear()
        if self._trusted:
            self._fill_tmp_cls(curf)
        else:
            self.typecheck(curf)

        self._ps = PXXX
        self._func(curf)

    @staticmethod
    def _fill_tmp_cls(fn: Fn) -> None:
        tmp = fn.tmp
        b = fn.start
        while b is not None:
            p = b.phi
            while p is not None:
                tmp[ref_val(p.to)].cls = p.cls
                p = p.link

            for i in b.ins:
                to = i.to
                if ref_type(to) == RTMP and ref_val(to) != 0:
                    t = tmp[ref_val(to)]
                    k1 = t.cls
                    k = i.cls
                    if k1 == KX:
                        t.cls = k

                    elif k1 != k and ((k1 == KW and k == KL) or (k1 == KL and k == KW)):
                        t.cls = KW

            b = b.link

    def usecheck(self, r: Ref, k: int, fn: Fn) -> bool:
        return rtype(r) != RTMP or fn.tmp[ref_val(r)].cls == k or (fn.tmp[ref_val(r)].cls == KL and k == KW)

    def typecheck(self, fn: Fn) -> None:
        cfg.fill_preds(fn)
        tmp = fn.tmp
        pb = BSet(fn.nblk)
        ppb = BSet(fn.nblk)
        for b in cfg.iter_blks(fn):
            p = b.phi
            while p is not None:
                tmp[ref_val(p.to)].cls = p.cls
                p = p.link

            for i in b.ins:
                to = i.to
                if ref_type(to) == RTMP and ref_val(to) != 0:
                    # (util.clsmerge of the temporary's class and the instruction's)
                    t = tmp[ref_val(to)]
                    k1 = t.cls
                    k = i.cls
                    if k1 == KX:
                        t.cls = k

                    elif k1 != k:
                        if (k1 == KW and k == KL) or (k1 == KL and k == KW):
                            t.cls = KW
                        else:
                            self.err(f'temporary %{t.name} is assigned with multiple types')

        for b in cfg.iter_blks(fn):
            pb.zero()
            for bp in b.pred:
                pb.set(bp.id)
            p = b.phi
            while p is not None:
                ppb.zero()
                t = fn.tmp[ref_val(p.to)]
                for n in range(p.narg):
                    k = t.cls
                    if ppb.has(p.blk[n].id):
                        self.err(f'multiple entries for @{p.blk[n].name} in phi %{t.name}')
                    if not self.usecheck(p.arg[n], k, fn):
                        self.err(f'invalid type for operand %{fn.tmp[ref_val(p.arg[n])].name} in phi %{t.name}')
                    ppb.set(p.blk[n].id)

                if not pb.equal(ppb):
                    self.err(f'predecessors not matched in phi %{t.name}')
                p = p.link

            for i in b.ins:
                if i.op == O.coldmap:
                    for vr in fn.cold_sites[rsval(i.arg0)].vals:
                        if ref_type(vr) == RTMP and ref_val(vr) != 0 and tmp[ref_val(vr)].cls == KX:
                            self.err(f'temporary %{tmp[ref_val(vr)].name} has no type')
                    continue
                acls = optab[i.op].argcls
                cls = i.cls
                for n in range(2):
                    k = acls[n][cls]
                    rr = i.arg0 if n == 0 else i.arg1

                    # (the usual operands pass every check below: a temporary of the class wanted, a constant, none
                    # where none is wanted)
                    if ref_type(rr) == RTMP:
                        if ref_val(rr) == 0:
                            if k == KX:
                                continue

                        elif k >= 0 and ((tk := tmp[ref_val(rr)].cls) == k or (tk == KL and k == KW)):
                            continue

                    elif ref_type(rr) == RCON and k >= 0:
                        continue

                    if k == -2:  # Ke
                        self.err(f'invalid instruction type in {optab[i.op].name}')
                    if rtype(rr) == RTYPE:
                        continue
                    if rtype(rr) != -1 and k == KX:
                        self.err(f'no {"second" if n == 1 else "first"} operand expected in {optab[i.op].name}')
                    if rtype(rr) == -1 and k != KX:
                        self.err(f'missing {"second" if n == 1 else "first"} operand in {optab[i.op].name}')

                    if not self.usecheck(rr, k, fn):
                        name = fn.tmp[ref_val(rr)].name
                        self.err(
                            f'invalid type for {"second" if n == 1 else "first"} operand %{name} in {optab[i.op].name}',
                        )

            rr = b.jmp.arg
            bad = False
            if is_ret(b.jmp.type):
                if b.jmp.type == J.retc:
                    k = KL

                elif b.jmp.type >= J.retsb:
                    k = KW

                else:
                    k = b.jmp.type - J.retw

                if not self.usecheck(rr, k, fn):
                    bad = True

            if b.jmp.type == J.jnz and not self.usecheck(rr, KW, fn):
                bad = True
            if bad:
                self.err(f'invalid type for jump argument %{fn.tmp[ref_val(rr)].name} in block @{b.name}')
            if b.s1 is not None and b.s1.jmp.type == J.xxx:
                self.err(f'block @{b.s1.name} is used undefined')
            if b.s2 is not None and b.s2.jmp.type == J.xxx:
                self.err(f'block @{b.s2.name} is used undefined')

    # Types (qbe parsetyp/parsefields).

    def _fields(self, fld: list[Field], ty: Typ, fields: ta.Sequence[il.TypeField]) -> None:
        n = 0
        sz = 0
        al = ty.align
        for f in fields:
            ty1_idx = -1
            if isinstance(f.size, il.Agg):
                type_ = FTYP
                ty1_idx = self._findtyp(f.size.name, len(self._ctx.typ) - 1)
                ty1 = self._ctx.typ[ty1_idx]
                s = ty1.size
                a = ty1.align

            elif (lay := _FIELD_LAYOUT.get(f.size)) is not None:
                type_, s, a = lay

            else:
                self.err('invalid type member specifier')

            if a > al:
                al = a
            a = (1 << a) - 1
            a = ((sz + a) & ~a) - sz
            if a:
                if n < NFIELD:
                    # padding
                    fld.append(Field(FPAD, a))
                    n += 1

            c = f.count
            sz += a + c * s
            if type_ == FTYP:
                s = ty1_idx

            while c > 0 and n < NFIELD:
                fld.append(Field(type_, s))
                c -= 1
                n += 1

        fld.append(Field(FEND, 0))
        a = 1 << al
        if sz < ty.size:
            sz = ty.size
        ty.size = (sz + a - 1) & -a
        ty.align = al

    def _typedef(self, rec: il.TypeDef) -> None:
        # be careful if extending the syntax to handle nested types: any reference to typ[] might be invalidated!
        self._expect_top()
        if not il.is_ident(rec.name):
            self.err(f'invalid type name {rec.name!r}')
        ty = Typ()
        self._ctx.typ.append(ty)
        ty.isdark = False
        ty.isunion = False
        ty.align = -1
        ty.size = 0
        ty.name = rec.name
        if rec.align is not None:
            al = 0
            v = rec.align
            while True:
                # C: for (al=0; tokval.num /= 2; al++) — truncating division
                v = -((-v) // 2) if v < 0 else v // 2
                if not v:
                    break
                al += 1

            ty.align = al

        if rec.dark_size is not None:
            if rec.variants or rec.union:
                self.err('a dark type has no fields')
            ty.isdark = True
            ty.size = rec.dark_size
            if ty.align == -1:
                self.err('dark types need alignment')
            return

        if rec.union:
            if not rec.variants:
                self.err('a union needs a variant')
            ty.isunion = True

        elif len(rec.variants) != 1:
            self.err('a type that is not a union has one variant')

        for fields in rec.variants:
            variant: list[Field] = []
            ty.fields.append(variant)
            self._fields(variant, ty, fields)

    # Data (qbe parsedat).

    def _data_begin(self, rec: il.DataBegin) -> None:
        self._expect_top()
        if not il.is_global_name(rec.name):
            self.err(f'invalid data name {rec.name!r}')
        align = 8
        if rec.align is not None:
            align = rec.align
            if align <= 0 or align > 127 or (align & (align - 1)) != 0:
                self.err('invalid alignment')

        lnk = self._lnk(rec.linkage, align)
        d = self._dat = Dat()
        d.type = DSTART
        d.name = rec.name
        d.lnk = lnk
        self._ps = PDAT
        self._data(d)

    def _data_item(self, rec: il.DataItem) -> None:
        if self._ps != PDAT:
            self.err('data item outside a data definition')
        d = self._dat
        d.type = _DAT_TYPES[rec.size]
        d.isstr = False
        d.isref = False
        d.num = 0
        d.str_ = ''
        d.ref_name = ''
        d.ref_off = 0
        v = rec.value
        if isinstance(v, il.Int):
            if not _INT_MIN <= v.value <= _INT_MAX:
                self.err(f'integer constant {v.value} is not a signed 64-bit value')
            d.num = v.value

        elif isinstance(v, il.Single):
            d.num = f32_to_bits(v.value)

        elif isinstance(v, il.Double):
            d.num = wrap64(f64_to_bits(v.value))

        elif isinstance(v, il.SymRef):
            if not il.is_global_name(v.name):
                self.err(f'invalid symbol name {v.name!r}')
            d.isref = True
            d.ref_name = v.name
            d.ref_off = v.offset

        elif isinstance(v, il.Str):
            if not il.is_quoted(v.text):
                self.err(f'invalid string literal {v.text!r}')
            d.isstr = True
            d.str_ = v.text

        else:
            raise TypeError(v)

        self._data(d)

    def _data_end(self, rec: il.DataEnd) -> None:
        if self._ps != PDAT:
            self.err('} outside a data definition')
        d = self._dat
        d.type = DEND
        self._ps = PXXX
        self._data(d)

    def _dbgfile_rec(self, rec: il.DbgFile) -> None:
        self._expect_top()
        if not il.is_quoted(rec.name):
            self.err(f'invalid string literal {rec.name!r}')
        self._dbgfile(rec.name)

    #

    def feed(self, rec: il.Record) -> None:
        self._ctx.lnum = rec.loc
        if (read := self._readers.get(type(rec))) is not None:
            read(self, rec)
            return

        # (a record of a subclass. By frequency: instructions and block structure first)
        match rec:
            case il.Ins():
                self._ins(rec)

            case il.Call():
                self._call(rec)

            case il.Label():
                self._label(rec)

            case il.Jnz():
                self._jnz(rec)

            case il.Jmp():
                self._jmp(rec)

            case il.Phi():
                self._phi(rec)

            case il.Comment():
                self._comment(rec)

            case il.Ret():
                self._ret(rec)

            case il.Blit():
                self._blit(rec)

            case il.DbgLoc():
                self._dbgloc(rec)

            case il.Hlt():
                self._hlt(rec)

            case il.FuncBegin():
                self._func_begin(rec)

            case il.FuncEnd():
                self._func_end(rec)

            case il.DataBegin():
                self._data_begin(rec)

            case il.DataItem():
                self._data_item(rec)

            case il.DataEnd():
                self._data_end(rec)

            case il.TypeDef():
                self._typedef(rec)

            case il.DbgFile():
                self._dbgfile_rec(rec)

            case _:
                raise TypeError(rec)

    def feed_all(self, records: ta.Iterable[il.Record]) -> None:
        ctx = self._ctx
        readers = self._readers
        ins_cls = il.Ins
        for rec in records:
            rt = type(rec)
            if rt is ins_cls:
                ctx.lnum = rec.loc
                self._ins(ta.cast(il.Ins, rec))
            elif (read := readers.get(rt)) is not None:
                ctx.lnum = rec.loc
                read(self, rec)
            else:
                self.feed(rec)

    def close(self) -> None:
        """Release the current graph when this builder owns its functions, including a partially read one."""

        if self._curf.blks:
            cfg.free_fn(self._curf)
