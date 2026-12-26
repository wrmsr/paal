"""
The per-function pass pipeline — the translation of qbe's ``main.c``.

The pass sequence in ``_compile_func`` is the contract the passes rely on: each requires invariants the interleaved
fill_cfg/fill_use/fill_dom/ssacheck calls establish. Unchanged instructions can keep their use lists. The original
passes/checks retain main.c's order; docs/67's rematerialization, comparison placement and stack-slot reuse run at
their respective SSA, selection and emission boundaries. ``_func`` releases owned IR after emission or failure.
"""
import sys
import typing as ta

from . import alias
from . import cfg
from . import dump
from . import gcm
from . import gvn
from . import ifopt
from . import il
from . import live
from . import load
from . import mem
from . import rega
from . import remat
from . import simpl
from . import spill
from . import ssa
from . import stack
from .build import Builder
from .check import check
from .check import die
from .check import nn
from .emit import emitdat
from .emit import emitdbgfile
from .ops import OALLOC
from .ops import OALLOC1
from .ops import O
from .types import DEND
from .types import KL
from .types import Dat
from .types import Fn
from .types import Ins
from .types import ref_val
from .util import Context


if ta.TYPE_CHECKING:
    from .asmemit import AsmOut


##


class Driver:
    """
    The pipeline's output goes to ``outf`` as asm text (the target's ``emitfn``), or - not in C - to ``asm``, assembled
    with asm into a module (the target's ``asmemitfn``, asmemit.py): one or the other.
    """

    def __init__(
            self,
            ctx: Context,
            outf: ta.TextIO | None,
            dbg: bool = False,
            *,
            asm: AsmOut | None = None,
            check_abort: ta.Callable[[], None] | None = None,
    ) -> None:
        super().__init__()

        check((outf is None) != (asm is None), 'asm text or a asm module: one output')

        self.ctx = ctx
        self.outf = outf
        self.dbg = dbg
        self.asm = asm
        self.check_abort = check_abort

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
        if not self.ctx.insb:
            self.ctx.insb = ta.cast('list[Ins]', [None] * (8192 if fn.nblk >= 64 else 1024))
        try:
            self._compile_func(fn)
        finally:
            self.ctx.insb.clear()
            self.ctx.curi = 0
            cfg.free_fn(fn)

    def _compile_func(self, fn: Fn) -> None:
        ctx = self.ctx
        if self.dbg:
            sys.stderr.write(f'**** Function {fn.name} ****')

        if ctx.debug['P']:
            sys.stderr.write('\n> After parsing:\n')
            dump.print_fn(ctx, fn, sys.stderr)

        trusted = bool(ctx.options.get('trusted_ir'))
        fast = bool(ctx.options.get('fast'))
        check_abort = self.check_abort
        prev_abort = ctx.check_abort
        ctx.check_abort = check_abort
        try:
            self._compile_func_body(fn, trusted=trusted, fast=fast, check_abort=check_abort)
        finally:
            ctx.check_abort = prev_abort

    def _compile_func_body(
            self,
            fn: Fn,
            *,
            trusted: bool,
            fast: bool,
            check_abort: ta.Callable[[], None] | None,
    ) -> None:
        ctx = self.ctx
        t_ = ctx.T
        if check_abort is not None:
            check_abort()
        nn(t_.abi0)(ctx, fn)
        cfg.fill_cfg(fn)
        ssa.fill_use(fn)
        if check_abort is not None:
            check_abort()
        if mem.promote(ctx, fn):
            ssa.fill_use(fn)
        if ssa.ssa(ctx, fn):
            ssa.fill_use(fn)
        if not trusted:
            ssa.ssacheck(ctx, fn)
        if check_abort is not None:
            check_abort()

        if not fast:
            alias.fill_alias(fn)
            if check_abort is not None:
                check_abort()
            if load.load_opt(ctx, fn):
                ssa.fill_use(fn)
                need_alias = True
            else:
                need_alias = False
            if check_abort is not None:
                check_abort()

            # Only allocations in the entry block can participate in slot coalescing. After promotion
            # the usual JIT input has none, so it needs no alias analysis beyond load forwarding.
            if ctx.debug['M'] or any(OALLOC <= i.op <= OALLOC1 for i in nn(fn.start).ins):
                if need_alias:
                    alias.fill_alias(fn)
                if mem.coalesce(ctx, fn):
                    ssa.fill_use(fn)
            # SSA construction computed dominators. Load forwarding and slot coalescing leave all edges intact.
            if not trusted:
                ssa.ssacheck(ctx, fn)
            if check_abort is not None:
                check_abort()
            gvn.gvn(ctx, fn)
            # GVN has already rebuilt the CFG after folding jumps.
            cfg.simpl_cfg(ctx, fn)
            ssa.fill_use(fn)
            cfg.fill_dom(fn)
            if check_abort is not None:
                check_abort()
            changed = gcm.gcm(ctx, fn)
            # Until instruction selection only the optional SSA checks consume use lists or dominators.
            if not trusted:
                if changed:
                    ssa.fill_use(fn)
                ssa.ssacheck(ctx, fn)

            if t_.cansel:
                changed = ifopt.ifconvert(ctx, fn)
                old_rpo = fn.rpo
                # Even an unchanged graph can get a different RPO: GCM has updated the loop weights the traversal uses.
                cfg.fill_cfg(fn)
                if not trusted:
                    if changed or len(old_rpo) != fn.nblk or any(b.id != n for n, b in enumerate(old_rpo)):
                        ssa.fill_use(fn)
                        cfg.fill_dom(fn)
                    ssa.ssacheck(ctx, fn)
        else:
            # Keep `gvn` + `gcm` on `fast=True`: `amd64/isel` relies on `gvn`'s cmp canonicalization, and `gvn`
            # deduplicates pure ops across non-dominating sibling blocks relying on `gcm` to hoist them to a
            # common dominator. Skip `alias`, `load_opt`, `coalesce`, and `ifconvert`.
            gvn.gvn(ctx, fn)
            cfg.simpl_cfg(ctx, fn)
            ssa.fill_use(fn)
            cfg.fill_dom(fn)
            if check_abort is not None:
                check_abort()
            changed = gcm.gcm(ctx, fn)
            if not trusted:
                if changed:
                    ssa.fill_use(fn)
                ssa.ssacheck(ctx, fn)

        cfg.free_dead(fn)
        parameters = {ref_val(i.to) for i in nn(fn.start).ins if i.op == O.par and i.cls == KL}
        nn(t_.abi1)(ctx, fn)
        simpl.simpl(ctx, fn)
        cfg.fill_cfg(fn)
        if not fast:
            if check_abort is not None:
                check_abort()
            remat.rematerialize(ctx, fn, parameters)
            remat.share_wide_consts(ctx, fn)
            if check_abort is not None:
                check_abort()
            remat.sink_cold_uses(ctx, fn)
        # Branch simplification and amd64 selection need only counts and definitions. Build
        # individual use lists for other targets once the branch graph has settled.
        has_phi = ssa.count_use(fn)
        if not fast and t_.cansel:
            branches = ifopt.split_compare_branches(fn)
            if has_phi:
                branches += ifopt.thread_phi_branches(fn)
            if branches:
                cfg.fill_cfg(fn)
                has_phi = ssa.count_use(fn)
        if not t_.name.startswith('amd64'):
            ssa.scatter_use(fn, has_phi)
        if not fast:
            ifopt.place_compares(fn)

        if check_abort is not None:
            check_abort()
        nn(t_.isel)(ctx, fn)
        cfg.fill_cfg(fn)
        cfg.free_dead(fn)
        if not fast:
            ifopt.fold_guarded_updates(fn)
        cfg.fill_loop(fn)
        if check_abort is not None:
            check_abort()
        live.fill_live(ctx, fn, loops_only=not ctx.debug['L'])
        if check_abort is not None:
            check_abort()
        spill.fill_cost(ctx, fn)
        first_spill_slot = fn.slot
        fn.first_spill_slot = first_spill_slot
        if check_abort is not None:
            check_abort()
        spill.spill(ctx, fn)
        if check_abort is not None:
            check_abort()
        cold_spills = None if fast else spill.sink_cold_spills(fn, first_spill_slot, check_abort=check_abort)
        if check_abort is not None:
            check_abort()
        rega.rega(ctx, fn, cold_spills=cold_spills)
        cfg.fill_cfg(fn)
        cfg.simpl_jmp(fn)
        cfg.fill_cfg(fn)
        if fn.rpo[0] is not fn.start:
            die('start block must be first in rpo')
        if check_abort is not None:
            check_abort()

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

        if not fast or fn.slot - first_spill_slot > 512:
            prefer_high = t_.name.startswith('amd64') and (not fn.leaf or fn.dynalloc) and not fn.vararg
            stack.reuse_slots(fn, first_spill_slot, prefer_high=prefer_high, check_abort=check_abort)

        if check_abort is not None:
            check_abort()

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
        from . import parse  # noqa: PLC0415  (text frontend: not imported on the records JIT path)

        builder = self._builder(path)
        try:
            parse.Parser(builder).parse(f, path)
        finally:
            builder.close()

    def _builder(self, path: str) -> Builder:
        return Builder(
            self.ctx,
            path,
            dbgfile=self._dbgfile,
            data=self._data,
            func=self._func,
        )

    def compile_fn(self, fn: Fn) -> None:
        """Compile a pre-built `qbe.types.Fn` directly without going through `il.Record` / `Builder`."""

        self._func(fn)

    def build(
            self,
            records: ta.Iterable[il.Record],
            path: str,
    ) -> None:
        """``parse`` without the text: IL records straight to the Builder, the same callbacks run."""

        builder = self._builder(path)
        try:
            builder.feed_all(records)
        finally:
            builder.close()
