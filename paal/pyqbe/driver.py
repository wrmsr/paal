"""
The per-function pass pipeline — the translation of qbe's ``main.c``.

The pass sequence in ``_func`` is the contract the passes rely on (each requires invariants the interleaved
fill_cfg/fill_use/fill_dom/ssacheck calls establish); it must match main.c exactly.
"""
import sys
import typing as ta

from . import alias
from . import cfg
from . import gcm
from . import gvn
from . import ifopt
from . import il
from . import live
from . import load
from . import mem
from . import parse
from . import rega
from . import simpl
from . import spill
from . import ssa
from .check import check
from .check import die
from .check import nn
from .emit import emitdat
from .emit import emitdbgfile
from .types import DEND
from .types import Dat
from .types import Fn
from .util import Context


if ta.TYPE_CHECKING:
    from .asmemit import AsmOut


##


class Driver:
    """
    The pipeline's output goes to ``outf`` as asm text (the target's ``emitfn``), or - not in C - to ``asm``, assembled
    with pyasm into a module (the target's ``asmemitfn``, asmemit.py): one or the other.
    """

    def __init__(
            self,
            ctx: Context,
            outf: ta.TextIO | None,
            dbg: bool = False,
            *,
            asm: AsmOut | None = None,
    ) -> None:
        super().__init__()

        check((outf is None) != (asm is None), 'asm text or a pyasm module: one output')

        self.ctx = ctx
        self.outf = outf
        self.dbg = dbg
        self.asm = asm

    def _data(self, d: Dat) -> None:
        if self.dbg:
            return
        if self.asm is not None:
            self.asm.emitdat(self.ctx, d)
            return
        outf = nn(self.outf)
        emitdat(self.ctx, d, outf)
        if d.type == DEND:
            outf.write('/* end data */\n\n')

    def _func(self, fn: Fn) -> None:
        ctx = self.ctx
        t_ = ctx.T
        if self.dbg:
            sys.stderr.write(f'**** Function {fn.name} ****')
        if ctx.debug['P']:
            sys.stderr.write('\n> After parsing:\n')
            parse.print_fn(ctx, fn, sys.stderr)
        nn(t_.abi0)(ctx, fn)
        cfg.fill_cfg(fn)
        ssa.fill_use(fn)
        mem.promote(ctx, fn)
        ssa.fill_use(fn)
        ssa.ssa(ctx, fn)
        ssa.fill_use(fn)
        ssa.ssacheck(ctx, fn)
        alias.fill_alias(fn)
        load.load_opt(ctx, fn)
        ssa.fill_use(fn)
        alias.fill_alias(fn)
        mem.coalesce(ctx, fn)
        ssa.fill_use(fn)
        cfg.fill_dom(fn)
        ssa.ssacheck(ctx, fn)
        gvn.gvn(ctx, fn)
        cfg.fill_cfg(fn)
        cfg.simpl_cfg(ctx, fn)
        ssa.fill_use(fn)
        cfg.fill_dom(fn)
        gcm.gcm(ctx, fn)
        ssa.fill_use(fn)
        ssa.ssacheck(ctx, fn)
        if t_.cansel:
            ifopt.ifconvert(ctx, fn)
            cfg.fill_cfg(fn)
            ssa.fill_use(fn)
            cfg.fill_dom(fn)
            ssa.ssacheck(ctx, fn)
        nn(t_.abi1)(ctx, fn)
        simpl.simpl(ctx, fn)
        cfg.fill_cfg(fn)
        ssa.fill_use(fn)
        nn(t_.isel)(ctx, fn)
        cfg.fill_cfg(fn)
        live.fill_live(ctx, fn)
        cfg.fill_loop(fn)
        spill.fill_cost(ctx, fn)
        spill.spill(ctx, fn)
        rega.rega(ctx, fn)
        cfg.fill_cfg(fn)
        cfg.simpl_jmp(fn)
        cfg.fill_cfg(fn)
        if fn.rpo[0] is not fn.start:
            die('start block must be first in rpo')
        # Block layout: reverse postorder, as qbe lays blocks out - except that a block whose label ends in `.cold` (a
        # layout hint a producer spells into the label: a guard's miss, a fallback, an error pad) goes after every other
        # block of the function, so the hot path is contiguous code. Every block ends in its own terminator (emit adds
        # the jump a non-fall-through successor needs), so the order is layout only. An extension over qbe.
        order = [b for b in fn.rpo[:fn.nblk] if not b.name.endswith('.cold')] + \
                [b for b in fn.rpo[:fn.nblk] if b.name.endswith('.cold')]
        for n in range(fn.nblk):
            if n == fn.nblk - 1:
                order[n].link = None
            else:
                order[n].link = order[n + 1]
        if self.dbg:
            sys.stderr.write('\n')
        elif self.asm is not None:
            nn(t_.asmemitfn)(ctx, fn, self.asm)
        else:
            outf = nn(self.outf)
            nn(t_.emitfn)(ctx, fn, outf)
            outf.write(f'/* end function {fn.name} */\n\n')

    def _dbgfile(self, fn: str) -> None:
        if self.asm is not None:
            return  # (debug info is text only)
        emitdbgfile(self.ctx, fn, nn(self.outf))

    def parse(
            self,
            f: ta.TextIO,
            path: str,
    ) -> None:
        parse.parse(
            self.ctx,
            f,
            path,
            self._dbgfile,
            self._data,
            self._func,
        )

    def build(
            self,
            records: ta.Iterable[il.Record],
            path: str,
    ) -> None:
        """``parse`` without the text: IL records straight to the Builder, the same callbacks run."""

        parse.Builder(
            self.ctx,
            path,
            dbgfile=self._dbgfile,
            data=self._data,
            func=self._func,
        ).feed_all(records)
