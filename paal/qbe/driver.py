"""
The per-function pass pipeline - the translation of qbe's ``main.c``.

The pass sequence in ``_compile_func`` is the contract the passes rely on: each requires invariants the interleaved
fill_cfg/fill_use/fill_dom/ssacheck calls establish. Unchanged instructions can keep their use lists. The original
passes/checks retain main.c's order; docs/67's rematerialization, comparison placement and stack-slot reuse run at
their respective SSA, selection and emission boundaries. ``_func`` releases owned IR after emission or failure.
"""
import sys
import typing as ta

from .analysis import alias
from .analysis import cfg
from .analysis import live
from .analysis import ssa
from .analysis.analyses import Analyses
from .emit.text import emitdat
from .emit.text import emitdbgfile
from .frontend import il
from .frontend.build import Builder
from .ir.check import check
from .ir.check import die
from .ir.check import nn
from .ir.dump import IrDumper
from .ir.emitstate import EmitState
from .ir.insbuf import InsBuf
from .ir.ops import OALLOC
from .ir.ops import OALLOC1
from .ir.ops import O
from .ir.options import DEFAULT_OPTIONS
from .ir.options import EMPTY_DEBUG
from .ir.options import CompileOptions
from .ir.options import DebugFlags
from .ir.options import StackMapSink
from .ir.strings import StringTable
from .ir.types import DEND
from .ir.types import KL
from .ir.types import Dat
from .ir.types import Fn
from .ir.types import Target
from .ir.types import Typ
from .ir.types import ref_val
from .opt import gcm
from .opt import gvn
from .opt import ifopt
from .opt import load
from .opt import mem
from .opt import remat
from .opt import simpl
from .opt import vect
from .regalloc import rega
from .regalloc import spill
from .regalloc import stack


if ta.TYPE_CHECKING:
    from .emit.asm import AsmOut


##


class Driver:
    """
    The pipeline's output goes to ``outf`` as asm text (the target's ``emitfn``), or - not in C - to ``asm``, assembled
    with asm into a module (the target's ``asmemitfn``, asmemit.py): one or the other.
    """

    def __init__(
            self,
            target: Target,
            outf: ta.TextIO | None = None,
            dbg: bool = False,
            *,
            asm: AsmOut | None = None,
            options: CompileOptions = DEFAULT_OPTIONS,
            debug: DebugFlags = EMPTY_DEBUG,
            strings: StringTable | None = None,
            types: list[Typ] | None = None,
            emit_state: EmitState | None = None,
            stackmap_sink: StackMapSink | None = None,
            analysis_stats: dict[str, int] | None = None,
            check_abort: ta.Callable[[], None] | None = None,
    ) -> None:
        super().__init__()

        check((outf is None) != (asm is None), 'asm text or a asm module: one output')

        self.target = target
        self.outf = outf
        self.dbg = dbg
        self.asm = asm
        self.options = options
        self.debug = debug
        self.strings = strings if strings is not None else StringTable()
        self.types: list[Typ] = types if types is not None else []
        self.emit_state = emit_state if emit_state is not None else EmitState()
        self.stackmap_sink = stackmap_sink
        self.analysis_stats = analysis_stats
        self.check_abort = check_abort

        self._insbuf = InsBuf()
        self._tmp_counter = 0
        self._dumper: IrDumper | None = IrDumper(self.strings, self.types, debug) if debug.any else None

    def _data(self, d: Dat) -> None:
        if self.dbg:
            return

        if self.asm is not None:
            self.asm.emitdat(self.target, d)
            return

        outf = nn(self.outf)
        emitdat(self.target, self.emit_state, d, outf)
        if d.type == DEND:
            outf.write('/* end data */\n\n')

    def _func(self, fn: Fn) -> None:
        self._insbuf.ensure_init(fn.nblk)
        fn.tmp_counter = self._tmp_counter
        try:
            self._compile_func(fn)
        finally:
            self._tmp_counter = fn.tmp_counter
            self._insbuf.clear()
            cfg.free_fn(fn)

    def _compile_func(self, fn: Fn) -> None:
        if self.dbg:
            sys.stderr.write(f'**** Function {fn.name} ****')

        if self._dumper is not None and self.debug.parse:
            self._dumper.print_fn(fn, '\n> After parsing:\n')

        self._compile_func_body(
            fn,
            trusted=self.options.trusted_ir,
            fast=self.options.fast,
            check_abort=self.check_abort,
        )

    def _run_ssa_phase(
            self,
            fn: Fn,
            analyses: Analyses,
            *,
            trusted: bool,
            check_abort: ta.Callable[[], None] | None,
    ) -> None:
        t_ = self.target
        if check_abort is not None:
            check_abort()
        nn(t_.abi0)(fn, self._insbuf, self._dumper)
        analyses.ensure_cfg('after_abi0')
        analyses.ensure_use_lists('after_abi0')
        if check_abort is not None:
            check_abort()
        changed, uses_preserved = mem.promote_ex(fn, dumper=self._dumper)
        if changed:
            if uses_preserved:
                analyses.record_repair('promote_dead_only')
            else:
                analyses.invalidate_uses()
        analyses.ensure_use_lists('after_promote')
        ssa_changed = ssa.ssa(
            fn,
            t_,
            ssa_input=self.options.ssa_input,
            dumper=self._dumper,
        )
        analyses.mark_dom_valid()
        if ssa_changed:
            analyses.invalidate_uses()
        analyses.ensure_use_lists('after_ssa')
        if not trusted:
            ssa.ssacheck(fn)

    def _run_gvn_gcm(
            self,
            fn: Fn,
            analyses: Analyses,
            *,
            trusted: bool,
            check_abort: ta.Callable[[], None] | None,
    ) -> None:
        gvn_rebuilt, gvn_loop = gvn.gvn_ex(
            fn,
            self.target,
            trusted_ir=trusted,
            dumper=self._dumper,
            check_abort=check_abort,
        )
        if gvn_rebuilt:
            analyses.mark_cfg_valid()
        elif gvn_loop:
            analyses.invalidate_cfg_order()
        if cfg.simpl_cfg(fn, dumper=self._dumper):
            analyses.mark_cfg_valid()
        analyses.invalidate_uses()
        analyses.ensure_cfg('after_simpl_cfg')
        analyses.ensure_use_lists('after_simpl_cfg')
        analyses.ensure_dom('after_simpl_cfg')
        if check_abort is not None:
            check_abort()
        changed, loop_changed = gcm.gcm_ex(
            fn,
            self._insbuf,
            dumper=self._dumper,
            check_abort=check_abort,
        )
        if changed:
            analyses.invalidate_uses()
        # Until instruction selection only the optional SSA checks consume use lists or dominators.
        if not trusted:
            if changed:
                analyses.refresh_use_lists_on_current_cfg('after_gcm')
            ssa.ssacheck(fn)
        if loop_changed:
            analyses.invalidate_cfg_order()

    def _run_opt_phase(
            self,
            fn: Fn,
            analyses: Analyses,
            *,
            trusted: bool,
            fast: bool,
            check_abort: ta.Callable[[], None] | None,
    ) -> None:
        t_ = self.target
        if check_abort is not None:
            check_abort()

        if not fast:
            alias.fill_alias(fn)
            if check_abort is not None:
                check_abort()
            if load.load_opt(fn, dumper=self._dumper):
                analyses.invalidate_uses()
                need_alias = True
            else:
                need_alias = False
            if check_abort is not None:
                check_abort()

            # Only allocations in the entry block can participate in slot coalescing. After promotion
            # the usual JIT input has none, so it needs no alias analysis beyond load forwarding.
            if self.debug.mem or any(OALLOC <= i.op <= OALLOC1 for i in nn(fn.start).ins):
                analyses.ensure_use_lists('before_coalesce')
                if need_alias:
                    alias.fill_alias(fn)
                if mem.coalesce(fn, dumper=self._dumper):
                    analyses.invalidate_uses()
            analyses.ensure_use_lists('before_gvn')
            # SSA construction computed dominators. Load forwarding and slot coalescing leave all edges intact.
            if not trusted:
                analyses.ensure_dom('before_ssacheck_2')
                ssa.ssacheck(fn)
            if check_abort is not None:
                check_abort()

        # Keep `gvn` + `gcm` on `fast=True`: `amd64/isel` relies on `gvn`'s cmp canonicalization, and `gvn`
        # deduplicates pure ops across non-dominating sibling blocks relying on `gcm` to hoist them to a
        # common dominator.
        self._run_gvn_gcm(fn, analyses, trusted=trusted, check_abort=check_abort)

        if not fast and t_.cansel:
            changed = False
            old_rpo = fn.rpo
            for _ in range(2):
                if not ifopt.ifconvert(fn, dumper=self._dumper):
                    break
                changed = True
                analyses.invalidate_cfg()
                analyses.ensure_cfg('after_ifconvert')
                if cfg.simpl_cfg(fn, dumper=self._dumper):
                    analyses.mark_cfg_valid()
                else:
                    break
            # Even an unchanged graph can get a different RPO if GCM changed loop weights.
            analyses.ensure_cfg('after_ifconvert')
            if not trusted:
                if changed or len(old_rpo) != fn.nblk or any(b.id != n for n, b in enumerate(old_rpo)):
                    analyses.ensure_use_lists('after_ifconvert')
                    analyses.ensure_dom('after_ifconvert')
                ssa.ssacheck(fn)

        if (
            not fast and
            self.options.vectorize and
            t_.vbytes and
            (
                (self._dumper is not None and self._dumper.flags.vect) or
                vect.has_candidate_loop(fn, fast_math=self.options.vectorize_fast_math)
            )
        ):
            analyses.ensure_use_lists('before_vect')
            if vect.vectorize(
                    fn,
                    t_,
                    fast_math=self.options.vectorize_fast_math,
                    dumper=self._dumper,
                    check_abort=check_abort,
            ):
                analyses.invalidate_cfg()
                analyses.invalidate_uses()
                analyses.ensure_cfg('after_vect')
                analyses.ensure_use_lists('after_vect')
                analyses.ensure_dom('after_vect')
                if not trusted:
                    ssa.ssacheck(fn)

    def _run_isel_phase(
            self,
            fn: Fn,
            analyses: Analyses,
            *,
            fast: bool,
            check_abort: ta.Callable[[], None] | None,
    ) -> None:
        t_ = self.target
        cfg.free_dead(fn)
        parameters = {ref_val(i.to) for i in nn(fn.start).ins if i.op == O.par and i.cls == KL}
        abi_cfg = nn(t_.abi1)(fn, self._insbuf, self.types, t_, self._dumper)
        simpl_cfg_ch = simpl.simpl(fn, self._insbuf, t_)
        analyses.invalidate_uses()
        if abi_cfg is None or abi_cfg or simpl_cfg_ch is None or simpl_cfg_ch:
            analyses.invalidate_cfg()
        analyses.ensure_cfg('after_simpl')
        if not fast:
            if check_abort is not None:
                check_abort()
            remat.rematerialize(fn, parameters, check_abort=check_abort)
            remat.share_wide_consts(fn, t_)
            if check_abort is not None:
                check_abort()
            remat.sink_cold_uses(fn, check_abort=check_abort)
        # Branch simplification and amd64 selection need only counts and definitions. Build
        # individual use lists for other targets once the branch graph has settled.
        has_phi = analyses.ensure_counts('before_branches')
        if not fast and t_.cansel:
            branches = ifopt.split_compare_branches(fn)
            if has_phi:
                branches += ifopt.thread_phi_branches(fn)
            if branches:
                analyses.invalidate_cfg()
                analyses.ensure_cfg('after_branches')
                has_phi = analyses.ensure_counts('after_branches')
            if ifopt.fold_range_branches(fn):
                analyses.invalidate_cfg()
                analyses.ensure_cfg('after_branches')
                has_phi = analyses.ensure_counts('after_branches')
        if t_.isel_needs_use_lists:
            analyses.ensure_use_lists('before_isel')
        if not fast:
            ifopt.place_compares(fn)

        if check_abort is not None:
            check_abort()
        isel_cfg = nn(t_.isel)(
            fn,
            self._insbuf,
            t_,
            self.strings,
            self.emit_state,
            self.options,
            self._dumper,
            check_abort,
        )
        analyses.invalidate_uses()
        if isel_cfg is None or isel_cfg:
            analyses.invalidate_cfg()
        analyses.ensure_cfg('after_isel')
        cfg.free_dead(fn)
        if not fast:
            ifopt.fold_guarded_updates(fn)

    def _run_regalloc_and_emit(
            self,
            fn: Fn,
            analyses: Analyses,
            *,
            fast: bool,
            check_abort: ta.Callable[[], None] | None,
    ) -> None:
        t_ = self.target
        if cfg.fill_loop(fn):
            analyses.invalidate_cfg_order()
        if check_abort is not None:
            check_abort()
        live.fill_live(
            fn,
            t_,
            loops_only=not self.debug.live,
            dumper=self._dumper,
            check_abort=check_abort,
        )
        if check_abort is not None:
            check_abort()
        spill.fill_cost(fn, dumper=self._dumper)
        first_spill_slot = fn.slot
        fn.first_spill_slot = first_spill_slot
        if check_abort is not None:
            check_abort()
        spill.spill(
            fn,
            self._insbuf,
            t_,
            dumper=self._dumper,
            check_abort=check_abort,
        )
        if check_abort is not None:
            check_abort()
        cold_spills = None if fast else spill.sink_cold_spills(fn, first_spill_slot, check_abort=check_abort)
        if check_abort is not None:
            check_abort()
        if rega.rega(
                fn,
                self._insbuf,
                t_,
                cold_spills=cold_spills,
                dumper=self._dumper,
                check_abort=check_abort,
        ):
            analyses.invalidate_cfg()
        analyses.ensure_cfg('after_rega')
        cfg.simpl_jmp(fn)
        cfg.fill_cfg(fn)
        if fn.rpo[0] is not fn.start:
            die('start block must be first in rpo')
        if check_abort is not None:
            check_abort()

        # Block layout: reverse postorder, as qbe lays blocks out - except that blocks whose label ends in `.unlikely`
        # (softer branch-probability hint) or `.cold` (rare deopt/error pad) are placed after normal blocks in that
        # order, so the hot path is contiguous code. Every block ends in its own terminator (emit adds the jump a
        # non-fall-through successor needs), so the order is layout only. An extension over qbe.
        rpo = fn.rpo[:fn.nblk]
        order = (
            [b for b in rpo if not b.name.endswith(('.unlikely', '.cold'))] +
            [b for b in rpo if b.name.endswith('.unlikely')] +
            [b for b in rpo if b.name.endswith('.cold')]
        )
        for n in range(fn.nblk):
            if n == fn.nblk - 1:
                order[n].link = None
            else:
                order[n].link = order[n + 1]

        # Under `fast=True`, still compact spill frames above 512 B (128 four-byte slots): larger uncompacted
        # frames overflow an 8 MiB C stack on deep recursion / generator chains (`test_generator_chain_resume.py`).
        if not fast or fn.slot - first_spill_slot > 128:
            prefer_high = t_.prefer_high_slots and (not fn.leaf or fn.dynalloc) and not fn.vararg
            stack.reuse_slots(
                fn,
                first_spill_slot,
                prefer_high=prefer_high,
                vbytes=t_.vbytes or 16,
                check_abort=check_abort,
            )

        if check_abort is not None:
            check_abort()

        if self.dbg:
            sys.stderr.write('\n')

        elif self.asm is not None:
            nn(t_.asmemitfn)(
                fn,
                t_,
                self.strings,
                self.emit_state,
                self.asm,
                self.options,
                self.stackmap_sink,
                check_abort,
            )

        else:
            outf = nn(self.outf)
            nn(t_.emitfn)(
                fn,
                t_,
                self.strings,
                self.emit_state,
                outf,
                self.options,
                self.stackmap_sink,
            )
            outf.write(f'/* end function {fn.name} */\n\n')

    def _compile_func_body(
            self,
            fn: Fn,
            *,
            trusted: bool,
            fast: bool,
            check_abort: ta.Callable[[], None] | None,
    ) -> None:
        analyses = Analyses(
            fn,
            verify=self.options.verify_analyses,
            stats=self.analysis_stats,
        )
        self._run_ssa_phase(fn, analyses, trusted=trusted, check_abort=check_abort)
        self._run_opt_phase(fn, analyses, trusted=trusted, fast=fast, check_abort=check_abort)
        self._run_isel_phase(fn, analyses, fast=fast, check_abort=check_abort)
        self._run_regalloc_and_emit(fn, analyses, fast=fast, check_abort=check_abort)

    def _dbgfile(self, fn: str) -> None:
        if self.asm is not None:
            self.asm.dbgfile(fn)
            return
        emitdbgfile(self.strings, self.emit_state, fn, nn(self.outf))

    def parse(
            self,
            f: ta.TextIO,
            path: str,
    ) -> None:
        from .frontend import parse  # noqa: PLC0415  (text frontend: not imported on the records JIT path)

        builder = self._builder(path)
        try:
            parse.Parser(builder).parse(f, path)
        finally:
            builder.close()

    def _builder(self, path: str) -> Builder:
        return Builder(
            self.target,
            self.strings,
            self.types,
            path,
            options=self.options,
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
