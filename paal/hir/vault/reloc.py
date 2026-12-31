"""
Relocatable HIR lowering, `$__pt` MIR rewriting, fail-closed constant auditing, and QBE/ASM emission.

Orchestrates:
1. Pre-lowering graph analysis (`analyzerules.analyze_graph` + `flowtypes.compute_flow_types`).
2. `RelocationLowerHooks` (`mirrewrite.RelocationLowerHooks`) capturing runtime allocations and version provenance.
3. Unmodified `legalize(ir, helpers, ...)` + post-legalize `$__pt` rewriting and constant auditing (`mirrewrite`).
4. Optional secondary frameless (`_fl`) and tertiary unboxed-int (`_ub`) relocatable parts via shared helpers.
"""
import types
import typing as ta

from ... import _rt
from ...bytecode.decoding import UnsupportedError
from ...bytecode.naming import sym_name
from ...cpy.pipeline import legalize
from ...llpy.astcache import AstCache
from ...mir.backend import InsMemoCache
from ...mir.backend import InsMemos
from ...mir.nodes import Function as MirFunction
from ...qbe.lite.check import QbeDieError
from ...qbe.lite.types import StackMapLoc
from ...symbols import SymbolTable
from ...targets import Target
from ...targets import get_native_target
from ...utils import check
from ...workers.base import check_compile_cancelled
from ..ir.graphs import ForIter
from ..ir.graphs import Graph
from ..ir.graphs import is_portably_immortal
from ..ir.ops import Generic
from ..ir.ops import GuardNoFrameObject
from ..ir.ops import GuardUnshadowed
from ..ir.ops import IntBinary
from ..ir.ops import IntUnary
from ..ir.ops import LoadField
from ..ir.ops import Release
from ..ir.ops import UnboxInt
from ..lowering.entries import stubs as entry_stubs
from ..lowering.entrymeta import CALL_BOUND
from ..lowering.entrymeta import CALL_FOUND
from ..lowering.entrymeta import CALL_KNOWN
from ..lowering.entrymeta import CALL_VEC
from ..lowering.entrymeta import FOR_ITER_STUB
from ..lowering.entrymeta import SEND_STUB
from ..lowering.entrymeta import has_direct_entry
from ..lowering.framelessplan import FRAMELESS_MAX_MACHINE_BYTES
from ..lowering.framelessplan import UNBOXED_MAX_MACHINE_BYTES
from ..lowering.framelessplan import can_frameless
from ..lowering.framelessplan import can_frameless_coro
from ..lowering.framelessplan import compute_unboxed_sig
from ..lowering.inputs import LowerOptions
from ..lowering.inputs import LowerTarget
from ..lowering.inputs import LowerVariant
from ..lowering.mirlowering import Lowerer
from ..profiling.kinds.operand_types import OperandTypes
from ..profiling.kinds.receivers import Receivers
from ..profiling.probes import the
from ..runtime.compiling import Inputs
from ..runtime.compiling import build_graph
from ..runtime.compiling import inline_refcounts_for
from ..runtime.profitability import evaluate_graph_profitability
from .analyzeseed import analyze_graph as _analyze_graph
from .artifact import CachedArtifact
from .artifact import FramelessPart
from .artifact import HelperSlot
from .artifact import HirMetadataSpec
from .artifact import PatchSlot
from .epoch import current_epoch
from .keys import VariantSpec
from .keys import code_digest
from .mirrewrite import RelocationLowerHooks
from .mirrewrite import _assemble_relocatable
from .mirrewrite import _build_deopt_table_spec
from .mirrewrite import _rewrite_mir_with_patch_table
from .reloccommon import UncacheableError
from .reloccommon import _Analysis
from .reloccommon import _is_immortal_primitive_ref
from .reloccommon import _sync_llpy_pinned_addrs
from .validation import ImmortalCheck


##
# Shared compilation helpers


_BITOP_OPS: frozenset[str] = frozenset((
    'lshift',
    'rshift',
    'and',
    'or',
    'xor',
))

_REPROF_ARITH_OPS: frozenset[int] = frozenset({
    0,
    1,
    2,
    3,
    5,
    6,
    7,
    8,
    9,
    10,
    11,
    12,
    13,
    14,
    15,
    16,
    18,
    19,
    20,
    21,
    22,
    23,
    24,
    25,
})


def _filter_immortal_meta(ir: MirFunction, analysis: _Analysis) -> None:
    """
    Record `ImmortalCheck`s for objects whose refcounts `legalize` may elide, dropping non-portably-immortal objects
    and non-immortal value-reconstructed `PrimitiveRef`s from `ir.meta['immortal']` before `legalize` runs.
    """

    imm_set = ir.meta.get('immortal')
    if not imm_set:
        return
    drop_imm: set[int] = set()
    for imm_addr in list(imm_set):
        imm_obj = analysis.obj_by_id.get(imm_addr)
        if imm_obj is None:
            continue
        if not is_portably_immortal(imm_obj):
            drop_imm.add(imm_addr)
            continue
        imm_ref = analysis.sym.symbolize(imm_obj, allow_value=True)
        if not _is_immortal_primitive_ref(imm_ref, imm_obj):
            drop_imm.add(imm_addr)
            continue

        chk = ImmortalCheck(imm_ref)
        if chk not in analysis.validations:
            analysis.validations.append(chk)

    if drop_imm:
        ir.meta['immortal'] = set(imm_set) - drop_imm


def _sync_helper_and_llpy_addrs(addr_map: dict[int, PatchSlot], helpers: ta.Mapping[str, int]) -> None:
    """Sync lazily resolved `SymbolTable` helpers and `paal.llpy.compiler` pinned constants into `addr_map`."""

    for hname, haddr in helpers.items():
        if haddr:
            addr_map.setdefault(haddr, HelperSlot(hname))
    _sync_llpy_pinned_addrs(addr_map)


def _setup_helpers(
        tgt: Target,
        *,
        target: Target | None,
        direct_entries: bool,
        cache_store: ta.Any,
        read_only: bool,
        reloc_worker: ta.Any = None,
) -> SymbolTable:
    is_native = target is None or target.arch == get_native_target().arch
    helpers: SymbolTable
    if cache_store is not None and is_native:
        from .stubs_cache import CachingSymbolTable  # noqa: PLC0415

        helpers = CachingSymbolTable(
            _rt.get_helper_addrs(),
            store=cache_store,
            target=tgt,
            read_only=read_only,
            worker=reloc_worker,
        )
    else:
        helpers = SymbolTable(_rt.get_helper_addrs())

    if not is_native:
        # Cross-arch compilation: assign deterministic placeholder non-colliding addresses for preserve wrappers
        # so they are recorded as `HelperSlot` entries without emitting native `CodeMemory` for the foreign arch.
        from ...llpy.preserve import PRESERVE_WRAPPERS  # noqa: PLC0415

        pm_base = 0x7FFF_EE10_0000
        for pi, pname in enumerate(PRESERVE_WRAPPERS):
            helpers[pname] = pm_base + pi * 0x1000

    if direct_entries:
        if is_native:
            entries = entry_stubs(helpers, tgt)
            helpers[CALL_KNOWN] = entries.known
            helpers[CALL_FOUND] = entries.found
            helpers[CALL_BOUND] = entries.bound
            helpers[CALL_VEC] = entries.vec
            helpers[FOR_ITER_STUB] = entries.for_iter
            helpers[SEND_STUB] = entries.send
        else:
            # Cross-arch compilation: assign deterministic placeholder non-colliding addresses for the 6 stubs.
            stub_base = 0x7FFF_EE00_0000
            for si, sname in enumerate((CALL_KNOWN, CALL_FOUND, CALL_BOUND, CALL_VEC, FOR_ITER_STUB, SEND_STUB)):
                helpers[sname] = stub_base + si * 0x1000
    return helpers


def _compile_secondary_part(
        *,
        graph: Graph,
        code: types.CodeType,
        made: Inputs,
        helpers: SymbolTable,
        name_suffix: str,
        arch: str,
        cpu_caps: int,
        direct_entries: bool,
        use_deps: bool,
        analysis: _Analysis,
        base_addr_map: ta.Mapping[int, PatchSlot],
        reloc_worker: ta.Any,
        ast_cache: AstCache | None = None,
        ins_memos: InsMemos | None = None,
        coro_start: ta.Any = None,
        unboxed_sig: int = 0,
) -> FramelessPart | None:
    """Compile an optional secondary frameless (`_fl`) or tertiary unboxed-int (`_ub`) relocatable entry."""

    part_analysis = _Analysis(
        sym=analysis.sym,
        addr_map=dict(base_addr_map),
        validations=analysis.validations,
        records=analysis.records,
        record_by_op=analysis.record_by_op,
        op_version_slots=analysis.op_version_slots,
        op_extra_imms=analysis.op_extra_imms,
        pin_refs=analysis.pin_refs,
        watch_dicts_refs=analysis.watch_dicts_refs,
        obj_by_id=analysis.obj_by_id,
    )

    part_hooks = RelocationLowerHooks(part_analysis)
    part_lowerer = Lowerer(
        LowerTarget(
            graph=graph,
            code=code,
            helpers=helpers,
            name=sym_name(code, made.tier.kind) + name_suffix,
        ),
        LowerOptions(
            site_plans=made.site_plans,
            direct_entries=direct_entries,
            use_deps=use_deps,
            arch=arch,
            relocating=True,
            check_abort=check_compile_cancelled,
        ),
        LowerVariant(
            frameless=True,
            coro_start=coro_start,
            unboxed_sig=unboxed_sig,
        ),
        hooks=part_hooks,
        ast_cache=ast_cache,
    )

    try:
        part_ir: MirFunction | None = part_lowerer.lower()
        part_sw = tuple(part_hooks.site_word_specs)
        part_st = tuple(part_hooks.subtype_table_specs)
        part_bc = tuple(part_hooks.body_cell_specs)
        part_dg = tuple(part_hooks.watched_globals_specs)
        part_dt = tuple(part_hooks.watched_types_specs)
        part_df = tuple(part_hooks.watched_funcs_specs)
        part_lowerer.release_deps()
    except (UnsupportedError, UncacheableError):
        return None

    if part_ir is None:
        return None

    part_mir: MirFunction | None = None
    part_rw: MirFunction | None = None
    try:
        _filter_immortal_meta(part_ir, analysis)
        part_mir = legalize(
            part_ir,
            helpers,
            inline_refcounts=inline_refcounts_for(part_ir, made.tier.speculates),
        )
        _sync_helper_and_llpy_addrs(part_analysis.addr_map, helpers)
        part_rw, part_slots = _rewrite_mir_with_patch_table(
            part_mir,
            part_analysis.addr_map,
            part_analysis.op_extra_imms,
        )
        part_smaps: dict[int, tuple[StackMapLoc, ...]] = {}
        part_text, part_pt_off, part_relocs = _assemble_relocatable(
            part_rw,
            len(part_slots),
            arch,
            cpu_caps=cpu_caps,
            worker=reloc_worker,
            stackmaps_out=part_smaps,
            ins_memos=ins_memos,
        )
        part_deopt_spec = _build_deopt_table_spec(part_lowerer.deopt_table, part_analysis.addr_map, part_smaps)
        return FramelessPart(
            text_bytes=part_text,
            pt_offset=part_pt_off,
            patch_slots=part_slots,
            arm64_relocs=part_relocs,
            site_words=part_sw,
            body_cells=part_bc,
            dep_globals=part_dg,
            dep_types=part_dt,
            dep_funcs=part_df,
            subtype_tables=part_st,
            deopt_table=part_deopt_spec,
        )
    except (UncacheableError, QbeDieError):
        return None
    finally:
        if part_rw is not None and part_rw is not part_mir:
            part_rw.dispose()
        if part_mir is not None:
            part_mir.dispose()
        part_ir.dispose()


def _collect_hir_metadata(
        code: types.CodeType,
        graph: Graph,
        made: Inputs,
        *,
        leaves: int,
        sides: int,
        has_deps: bool,
        settled: bool,
) -> HirMetadataSpec:
    """Compute exact `HirEngine`-compatible metadata fields (mirrors `runtime/compiling.py:compile_code`)."""

    frame_guards: set[int] = set()
    site_leaves: set[int] = set()
    int_binary_sites: set[int] = set()
    bitop_int_sites: set[int] = set()
    inline_attr_sites: set[int] = set()

    reachable = graph.reachable()
    ops_list = [op for b in reachable for op in b.ops if op.rep is not None or isinstance(op, Generic)]
    n_generic = sum(1 for op in ops_list if isinstance(op, Generic))

    for block in reachable:
        for op in block.ops:
            if isinstance(op, Release) and op.quiet and not op.observed and op.state is not None:
                site_leaves.add(op.state.instr.resume_offset)
            elif isinstance(op, Release) and not op.check_frame:
                continue
            elif isinstance(op, (GuardNoFrameObject, Release)):
                frame_guards.add(check.not_none(op.state).instr.offset)
            elif isinstance(op, Generic):
                site_leaves.add(op.instr.offset)
            elif op.state is not None:
                site_leaves.add(op.state.instr.offset)
                if isinstance(op, (IntBinary, IntUnary, UnboxInt)) and op.state.callee is None:
                    int_binary_sites.add(op.state.instr.offset)
                    if (
                            (isinstance(op, IntUnary) and op.op == 'invert') or
                            (isinstance(op, IntBinary) and op.op in _BITOP_OPS)
                    ):
                        bitop_int_sites.add(op.state.instr.offset)
                elif (
                        isinstance(op, (LoadField, GuardUnshadowed)) and
                        op.state.callee is None and
                        op.valid_offset > 0 and
                        not op.managed_dict
                ):
                    inline_attr_sites.add(op.state.instr.offset)

        if isinstance(block.term, ForIter):
            if block.term.state is not None:
                site_leaves.add(block.term.state.instr.offset)
            frame_guards.add(block.term.body_at.offset)
            frame_guards.add(block.term.exhausted_at.offset)

    recv_probe = the(Receivers)
    op_probe = the(OperandTypes)
    reprof: list[tuple[int, str]] = []
    for instr in graph.decoded.instrs:
        if instr.offset in graph.despecialized or instr.offset in graph.spliced:
            continue
        if recv_probe.watches(instr) is not None:
            reprof.append((instr.offset, Receivers.name))
        elif (
                (
                    instr.opinfo.name == 'COMPARE_OP' or
                    (instr.opinfo.name == 'BINARY_OP' and instr.oparg in _REPROF_ARITH_OPS) or
                    instr.opinfo.name in ('STORE_SUBSCR', 'UNARY_INVERT', 'UNARY_NEGATIVE')
                ) and
                op_probe.watches(instr) is not None
        ):
            reprof.append((instr.offset, OperandTypes.name))

    return HirMetadataSpec(
        kind=made.tier.kind,
        tier=made.tier.name,
        qualname=code.co_qualname,
        typed=len(ops_list) - n_generic,
        generic=n_generic,
        leaves=leaves,
        sides=sides,
        has_loop=any(b.loop for b in graph.blocks),
        observed=graph.observed,
        held_back=bool(graph.held_back),
        settled=settled,
        use_deps=has_deps,
        direct_entry_eligible=has_direct_entry(code),
        frame_guards=tuple(sorted(frame_guards)),
        site_leaves=tuple(sorted(site_leaves)),
        int_binary_sites=tuple(sorted(int_binary_sites)),
        inline_attr_sites=tuple(sorted(inline_attr_sites)),
        despecialized=tuple(sorted(graph.despecialized)),
        spliced_sites=tuple(sorted(graph.spliced)),
        quiet_sites=tuple(sorted(made.spliced.quiet)),
        big_int_sites=tuple(sorted(made.big_ints)),
        managed_dict_sites=tuple(sorted(made.managed_dict)),
        reprofilable_sites=tuple(sorted(reprof)),
        bitop_int_sites=tuple(sorted(bitop_int_sites)),
    )


##
# Top-level compile_relocatable entrypoint


def compile_relocatable(
        code: types.CodeType,
        made: Inputs,
        *,
        target: Target | None = None,
        direct_entries: bool = True,
        memory_model: str = 'strict',
        settled: bool = True,
        use_deps: bool = True,
        entry_mode: str | None = None,
        reloc_worker: ta.Any = None,
        cache_store: ta.Any = None,
        read_only: bool = False,
        ins_memos: InsMemos | None = None,
) -> CachedArtifact:
    """
    Build a complete, self-validating, relocatable `CachedArtifact` for `code` and `made` (`Inputs`).
    Raises `UncacheableError` (fail-closed) if any object, layout, or constant cannot be safely relocated.
    """

    if made.recording is not None:
        raise UncacheableError('recording_not_cached', 'only settled/non-recording optimizing compiles are cached')

    tgt = target if target is not None else get_native_target()
    arch = tgt.arch
    eff_caps = tgt.effective_cpu_caps
    is_native = target is None or target.arch == get_native_target().arch
    emode = entry_mode if entry_mode is not None else (_rt.entry_mode() or 'eval_frame')

    check_compile_cancelled()
    ast_cache = AstCache()
    owns_ins_memos = ins_memos is None
    eff_ins_memos: InsMemos = InsMemoCache() if ins_memos is None else ins_memos
    graph = build_graph(
        code,
        made,
        direct_entries=direct_entries,
        strict_heap=(memory_model == 'strict'),
        relocating=True,
        check_abort=check_compile_cancelled,
    )
    try:
        if (
            made.tier.speculates and
            made.profitability is not None and
            made.profitability.enabled and
            made.profitability.post_pass
        ):
            verdict = evaluate_graph_profitability(
                graph,
                code,
                made.profitability,
                direct_entries=direct_entries,
            )
            if not verdict.profitable:
                from ..lifting.errors import HirUnsupportedError  # noqa: PLC0415

                raise HirUnsupportedError('unprofitable', verdict.detail or verdict.reason)

        helpers = _setup_helpers(
            tgt,
            target=target,
            direct_entries=direct_entries,
            cache_store=cache_store,
            read_only=read_only,
            reloc_worker=reloc_worker,
        )
        own_g = made.dicts[0] if made.dicts is not None else None
        own_b = made.dicts[1] if made.dicts is not None else None
        watch_dicts = made.site_plans.watch_dicts if made.site_plans is not None else None

        analysis = _analyze_graph(
            code,
            graph,
            helpers=helpers,
            own_globals=own_g,
            own_builtins=own_b,
            watch_dicts=watch_dicts,
            site_keep=made.site_plans.keepalive if made.site_plans is not None else (),
        )
        base_addr_map = dict(analysis.addr_map)
        eff_use_deps = use_deps and made.use_deps and is_native

        hooks = RelocationLowerHooks(analysis)
        lowerer = Lowerer(
            LowerTarget(
                graph=graph,
                code=code,
                helpers=helpers,
                name=sym_name(code, made.tier.kind),
            ),
            LowerOptions(
                site_plans=made.site_plans,
                direct_entries=direct_entries,
                use_deps=eff_use_deps,
                arch=arch,
                relocating=True,
                check_abort=check_compile_cancelled,
            ),
            hooks=hooks,
            ast_cache=ast_cache,
        )

        ir = lowerer.lower()
        _filter_immortal_meta(ir, analysis)
        leaves = lowerer.leaves
        sides = lowerer.sides
        site_word_specs = tuple(hooks.site_word_specs)
        subtype_table_specs = tuple(hooks.subtype_table_specs)
        body_cell_specs = tuple(hooks.body_cell_specs)
        dep_globals = tuple(hooks.watched_globals_specs)
        dep_types = tuple(hooks.watched_types_specs)
        dep_funcs = tuple(hooks.watched_funcs_specs)
        has_deps = lowerer.dep_set.has_deps
        lowerer.release_deps()

        mir: MirFunction | None = None
        rewritten_mir: MirFunction | None = None
        try:
            inline_rc = inline_refcounts_for(ir, made.tier.speculates)
            mir = legalize(ir, helpers, inline_refcounts=inline_rc)
            _sync_helper_and_llpy_addrs(analysis.addr_map, helpers)
            rewritten_mir, patch_slots = _rewrite_mir_with_patch_table(
                mir,
                analysis.addr_map,
                analysis.op_extra_imms,
            )
            normal_smaps: dict[int, tuple[StackMapLoc, ...]] = {}
            text_bytes, pt_offset, arm64_relocs = _assemble_relocatable(
                rewritten_mir,
                len(patch_slots),
                arch,
                cpu_caps=eff_caps,
                worker=reloc_worker,
                stackmaps_out=normal_smaps,
                ins_memos=eff_ins_memos,
            )
            deopt_table_spec = _build_deopt_table_spec(lowerer.deopt_table, analysis.addr_map, normal_smaps)
        finally:
            if rewritten_mir is not None and rewritten_mir is not mir:
                rewritten_mir.dispose()
            if mir is not None:
                mir.dispose()
            ir.dispose()

        frameless_part: FramelessPart | None = None
        fl_coro_start = None
        if (
                direct_entries and
                made.tier.speculates and
                len(text_bytes) <= FRAMELESS_MAX_MACHINE_BYTES and
                (
                    (has_direct_entry(code) and can_frameless(graph, code)) or
                    (fl_coro_start := can_frameless_coro(graph, code)) is not None
                )
        ):
            frameless_part = _compile_secondary_part(
                graph=graph,
                code=code,
                made=made,
                helpers=helpers,
                name_suffix='_fl',
                arch=arch,
                cpu_caps=eff_caps,
                direct_entries=direct_entries,
                use_deps=eff_use_deps,
                analysis=analysis,
                base_addr_map=base_addr_map,
                reloc_worker=reloc_worker,
                ast_cache=ast_cache,
                ins_memos=eff_ins_memos,
                coro_start=fl_coro_start,
            )

        unboxed_part: FramelessPart | None = None
        unboxed_sig: int = 0
        if (
                frameless_part is not None and
                fl_coro_start is None and
                len(text_bytes) <= UNBOXED_MAX_MACHINE_BYTES
        ):
            cand_ub_sig = compute_unboxed_sig(graph, code)
            if cand_ub_sig != 0:
                unboxed_part = _compile_secondary_part(
                    graph=graph,
                    code=code,
                    made=made,
                    helpers=helpers,
                    name_suffix='_ub',
                    arch=arch,
                    cpu_caps=eff_caps,
                    direct_entries=direct_entries,
                    use_deps=eff_use_deps,
                    analysis=analysis,
                    base_addr_map=base_addr_map,
                    reloc_worker=reloc_worker,
                    ast_cache=ast_cache,
                    ins_memos=eff_ins_memos,
                    unboxed_sig=cand_ub_sig,
                )
                if unboxed_part is not None:
                    unboxed_sig = cand_ub_sig

        hir_meta = _collect_hir_metadata(
            code,
            graph,
            made,
            leaves=leaves,
            sides=sides,
            has_deps=has_deps,
            settled=settled,
        )
        variant = VariantSpec(
            arch=arch,
            kind=made.tier.kind,
            entry_mode=emode,
            direct_entries=direct_entries,
            observed=graph.observed,
            watched_dicts=watch_dicts is not None,
            memory_model=memory_model,
            cpu_caps=eff_caps,
        )
        return CachedArtifact(
            epoch=current_epoch(),
            code_digest=code_digest(code),
            variant=variant,
            text_bytes=text_bytes,
            pt_offset=pt_offset,
            patch_slots=patch_slots,
            arm64_relocs=arm64_relocs,
            validations=tuple(analysis.validations),
            site_words=site_word_specs,
            body_cells=body_cell_specs,
            dep_globals=dep_globals,
            dep_types=dep_types,
            dep_funcs=dep_funcs,
            records=tuple(analysis.records),
            pin_refs=tuple(analysis.pin_refs),
            hir_meta=hir_meta,
            watch_dicts_refs=analysis.watch_dicts_refs,
            frameless=frameless_part,
            subtype_tables=subtype_table_specs,
            unboxed=unboxed_part,
            unboxed_sig=unboxed_sig,
            deopt_table=deopt_table_spec,
        )
    finally:
        ast_cache.clear()
        if owns_ins_memos and isinstance(eff_ins_memos, InsMemoCache):
            eff_ins_memos.clear()
        # Break Graph cycles cleanly across every allocated block and phi so non-GC IR frees immediately.
        graph.dispose()
