"""A code object to native code through the graph: lift, the passes, lower, the shared back end."""
import types
import typing as ta

from ... import _rt
from ... import diag
from ...bytecode.decoding import DecodedCode
from ...bytecode.decoding import UnsupportedError
from ...bytecode.decoding import decode
from ...bytecode.monitoring import is_instrumented
from ...bytecode.naming import bytecode_notes
from ...bytecode.naming import sym_name
from ...clean import EMPTY_DICT
from ...codedicts import dicts_by_address
from ...codeinfo import CodeInfo
from ...compiler import CompiledCode
from ...cpy.pipeline import legalize
from ...llpy.astcache import AstCache
from ...marks import marks_of
from ...mir.backend import InsMemoCache
from ...mir.backend import InsMemos
from ...mir.backend import assemble
from ...mir.stage import Stage
from ...qbe.lite.check import QbeDieError
from ...sites.attributes import plan_super_attrs
from ...sites.caches import GlobalCacheCells
from ...sites.caches import RecordCtor
from ...sites.calls import plan_builtin_calls
from ...sites.calls import plan_c_calls
from ...sites.calls import plan_call_callees
from ...sites.calls import plan_dunder_calls
from ...sites.calls import plan_known_calls
from ...sites.calls import plan_object_inits
from ...sites.records import plan_record_ctors
from ...symbols import SymbolTable
from ...targets import Target
from ...targets import get_native_target
from ...utils import dataclasses as dc
from ...workers.base import check_compile_cancelled
from ..ir.graphs import Graph
from ..ir.ops import Generic
from ..ir.ops import UnboxedRetShape
from ..ir.printing import format_graph
from ..ir.verifying import verify
from ..lifting.calls import BUILTIN_KINDS
from ..lifting.capabilities.inliningstate import DEFAULT_INLINING_CONFIG
from ..lifting.capabilities.inliningstate import InliningConfig
from ..lifting.errors import HirUnsupportedError
from ..lifting.inlining.planner import choose_retracted_splices
from ..lifting.lifter import LiftCallbacks
from ..lifting.lifter import LiftEnvironment
from ..lifting.lifter import LiftFeedback
from ..lifting.lifter import LiftTarget
from ..lifting.lifter import lift
from ..lifting.plans import NO_CALL_PLANS
from ..lifting.plans import NO_SITE_PLANS
from ..lifting.plans import CallPlans
from ..lifting.plans import SitePlans
from ..lifting.tracking import NO_SPLICED_SITES
from ..lifting.tracking import SplicedSites
from ..lowering import generic
from ..lowering.deps import DepSet
from ..lowering.entries import stubs
from ..lowering.entrymeta import CALL_BOUND
from ..lowering.entrymeta import CALL_FOUND
from ..lowering.entrymeta import CALL_KNOWN
from ..lowering.entrymeta import CALL_VEC
from ..lowering.entrymeta import FOR_ITER_STUB
from ..lowering.entrymeta import SEND_STUB
from ..lowering.framelessplan import FRAMELESS_MAX_MACHINE_BYTES
from ..lowering.framelessplan import UNBOXED_MAX_MACHINE_BYTES
from ..lowering.framelessplan import can_frameless
from ..lowering.framelessplan import can_frameless_coro
from ..lowering.framelessplan import compute_unboxed_plan
from ..lowering.framelessplan import frameless_block_overflow
from ..lowering.framelessplan import frameless_waiting_states
from ..lowering.framelessplan import unboxed_waiting_states
from ..lowering.inputs import NO_LOWER_HOOKS
from ..lowering.inputs import LowerFeedback
from ..lowering.inputs import LowerHooks
from ..lowering.inputs import LowerOptions
from ..lowering.inputs import LowerTarget
from ..lowering.inputs import LowerVariant
from ..lowering.mirlowering import Lowerer
from ..lowering.shaperegistry import UnboxedShapeRegistry
from ..lowering.sitewords import SiteWords
from ..passes.base import Pass
from ..passes.pipelines import default_passes
from ..passes.pipelines import first_tier_passes
from ..profiling.hints import InterpreterHints
from ..profiling.kinds.callees import Callees
from ..profiling.kinds.executions import Executions
from ..profiling.kinds.operand_types import OperandTypes
from ..profiling.kinds.receivers import Receivers
from ..profiling.probes import the
from ..profiling.profile import EmptyProfile
from ..profiling.profile import Profile
from ..profiling.reading import RecordedProfile
from ..profiling.reading import SiteReadout
from ..profiling.recording import Recording
from ..profiling.store import ProfileStore
from .packaging import CompileReport
from .packaging import build_compile_report
from .packaging import collect_leave_sites
from .packaging import collect_pins
from .packaging import collect_reprofilable_sites
from .packaging import pack_code_memory
from .profitability import evaluate_graph_profitability
from .profitconfig import ProfitabilityConfig
from .tiers import BY_KIND
from .tiers import OPTIMIZING
from .tiers import Tier


##


@dc.dataclass(frozen=True, kw_only=True, slots=True)
class RefcountLoweringConfig:
    """Localized tuning for inline vs out-of-line reference-count lowering."""

    # Where a reference count is taken or dropped in line (cpy.pipeline.legalize): in every block not marked cold
    # ('hot'), in loops only ('loops'), everywhere (True), nowhere (False: a call each).
    mode: ta.Any = 'hot'
    # Functions larger than this many MIR blocks that contain loops use 'loops' instead of 'hot' so straight-line glue
    # refcounts stay compact calls while inner loops remain fully inlined, shrinking `.text` and L1i misses ~25-35%.
    large_blocks: int = 300


DEFAULT_REFCOUNT_LOWERING_CONFIG = RefcountLoweringConfig()

# Module-level defaults kept for diagnostic scripts (x/hirvary.py).
INLINE_REFCOUNTS: ta.Any = DEFAULT_REFCOUNT_LOWERING_CONFIG.mode
INLINE_REFCOUNTS_LARGE_BLOCKS: int = DEFAULT_REFCOUNT_LOWERING_CONFIG.large_blocks


def inline_refcounts_for(
        ir: ta.Any,
        speculates: bool,
        *,
        config: RefcountLoweringConfig | None = None,
) -> ta.Any:
    if not speculates:
        return False

    mode = config.mode if config is not None else INLINE_REFCOUNTS
    large_blocks = config.large_blocks if config is not None else INLINE_REFCOUNTS_LARGE_BLOCKS
    if mode == 'hot' and sum(1 for b in ir.blocks if not getattr(b, 'cold', False)) > large_blocks:
        return 'loops' if any(b.loop for b in ir.blocks) else False

    return mode


KIND = OPTIMIZING.kind  # what the optimizing tier's code is, in its metadata


@dc.dataclass(frozen=True, slots=True)
class Generated:
    """A code object's machine code for a target, and what it was made from."""

    machine: bytes = dc.field() | dc.field_options(repr_fn='short')
    graph: Graph = dc.field() | dc.field_options(repr_fn='short')
    text: str = dc.field() | dc.field_options(repr_fn='short')  # the graph as lowered, printed
    typed: int  # its instructions that are not bytecode instructions as they are
    generic: int  # ... and those that are
    leaves: int  # its typed instructions that can leave to the interpreter
    sides: int  # ... and those with a path of their own for what may run Python
    # the cells its guards on globals read - its own and those of the bodies spliced into it: kept for as long as
    # the code
    body_cells: GlobalCacheCells | None = dc.field() | dc.field_options(repr_fn='short')
    # ... and the words its sites' caches are (lowering.sitewords)
    site_words: SiteWords = dc.field() | dc.field_options(repr_fn='short')
    # ... and the watcher-driven dependency block (lowering.deps), when any guard was watcher-backed
    deps: DepSet | None = dc.field(default=None) | dc.field_options(repr_fn='short')
    # optional frameless register-passing entry bytes + keepalives (body_cells, site_words, deps)
    frameless_machine: bytes | None = dc.field(default=None) | dc.field_options(repr_fn='short')
    frameless_keepalive: ta.Any = dc.field(default=()) | dc.field_options(repr_fn='short')
    # compile-synthesized tuples (`classes_asked_about` on `paal-scratch`) to materialize on clean commit
    deferred_tuples: tuple[tuple[ta.Any, tuple[ta.Any, ...]], ...] = (
        dc.field(default=()) | dc.field_options(repr_fn='short')
    )
    # callee state addresses solely blocking `can_frameless` (so engine can retier once they gain frameless)
    fl_wait_states: tuple[int, ...] = dc.field(default=()) | dc.field_options(repr_fn='short')
    # optional typed unboxed frameless entry bytes + signature + optional multi-return shape + keepalives
    unboxed_machine: bytes | None = dc.field(default=None) | dc.field_options(repr_fn='short')
    unboxed_sig: int = 0
    unboxed_ret_shape: UnboxedRetShape | None = dc.field(default=None) | dc.field_options(repr_fn='short')
    unboxed_keepalive: ta.Any = dc.field(default=()) | dc.field_options(repr_fn='short')
    # callee state addresses whose unboxed-int readiness was unsettled at compile time
    ub_wait_states: tuple[int, ...] = dc.field(default=()) | dc.field_options(repr_fn='short')
    # read-only flat deopt mini-VM table (`_rt.RawWords`) + total deopt table bytes across normal/fl/ub
    deopt_table: ta.Any = dc.field(default=None) | dc.field_options(repr_fn='short')
    deopt_table_bytes: int = 0


def plan_calls(
        code: types.CodeType,
        profile: Profile,
        decoded: DecodedCode,
) -> tuple[CallPlans, ta.Sequence[object]]:
    """Call plans for `code` from `profile`: used both for top-level functions and for spliced bodies."""

    keep: list[object] = []

    feedback = SiteReadout(profile, decoded)  # (the profile, in the planners' terms)
    known, kept = plan_known_calls(decoded, plan_call_callees(feedback, feedback.resolved), set())
    keep += kept

    # (a builtin of a kind the graph has no instruction for is not planned as one: it is then a C callable's call)
    builtins, kept = plan_builtin_calls(decoded, feedback)
    keep += kept
    super_attrs, kept = plan_super_attrs(decoded, feedback, code)
    keep += kept

    builtins.update(plan_object_inits(decoded, super_attrs, set(known) | set(builtins)))
    builtin = {offset: plan for offset, plan in builtins.items() if plan.kind in BUILTIN_KINDS}

    taken = set(known) | set(builtin)
    dunder: dict[int, tuple[type, int, types.FunctionType]] = {}
    entries, kept = plan_dunder_calls(decoded, feedback, taken)

    by_address = {id(o): o for o in kept}
    for offset, entry in entries.items():
        cls, func = by_address.get(entry.type_addr), by_address.get(entry.func_addr)
        if isinstance(cls, type) and type(func) is types.FunctionType:
            dunder[offset] = (cls, entry.version, func)
            keep += [cls, func]

    c = plan_c_calls(decoded, feedback, taken | set(dunder))

    # Records made in place: a NamedTuple (docs/86) - each site's check of the class's `__new__` goes through a
    # cell of the runtime's, kept with the plans - and a dataclass, or a class whose `__init__` only stores its
    # fields (docs/87), which needs none: what its plan holds to is the class's version and the function's code.
    records: dict[int, tuple[RecordCtor, int]] = {}
    ctors, kept = plan_record_ctors(decoded, feedback, extended=True)
    ctors = {offset: ctor for offset, ctor in ctors.items() if offset not in taken}
    tuples = [offset for offset, ctor in ctors.items() if ctor.kind == 'tuple']
    if tuples and _rt.global_watch_available():
        cells = GlobalCacheCells.pooled(tuples, alloc=_rt.global_cells_alloc, release=_rt.global_cells_release)
        records.update((offset, (ctors[offset], cells.addr(offset))) for offset in tuples)
        keep.append(cells)

    records.update((offset, (ctor, 0)) for offset, ctor in ctors.items() if ctor.kind == 'dataclass')
    if records:
        keep += kept

    return CallPlans(
        known=known or EMPTY_DICT,
        c=c or EMPTY_DICT,
        builtin=builtin or EMPTY_DICT,
        dunder=dunder or EMPTY_DICT,
        records=records or EMPTY_DICT,
    ), keep or ()


def plan_sites(
        code: types.CodeType,
        profile: Profile,
        *,
        global_dicts: tuple[int, int] | None = None,
        despecialize: ta.AbstractSet[int] = frozenset(),
        allow_instrumented: bool = False,
) -> SitePlans | None:
    """
    What is planned of `code`'s instructions before it is lifted, from its profile - this engine's own planning
    (docs/82): the planners every engine shares (paal.sites) asked directly, for what the lifter has
    instructions for. Its calls - the site's one known function, a builtin whose work is one step, an instance
    called through its type's `__call__`, a C callable - and the pair of globals and builtins dicts the code is
    compiled for (`global_dicts`: the one pair the runtime found it running with, by address). None
    where the code cannot be decoded.
    """

    try:
        decoded = decode(code, refuse_instrumented=not allow_instrumented)
    except UnsupportedError:
        return None

    calls, keep = plan_calls(code, profile, decoded)

    # The dicts the code runs with, where the runtime found exactly one pair and can watch them (docs/55) - for
    # code that reads a global at all, and not once the entry's check of them has itself kept failing (its offset
    # is then among `despecialize`).
    watch_dicts = global_dicts if (
        global_dicts is not None and _rt.global_watch_available() and
        any(i.opinfo.name == 'LOAD_GLOBAL' for i in decoded.instrs) and
        decoded.instrs[0].offset not in despecialize
    ) else None
    return SitePlans(
        calls=calls,
        watch_dicts=watch_dicts,
        keepalive=keep,
    )


# another function's profile, for a body spliced in: None where there is none
ProfileSource: ta.TypeAlias = ta.Callable[[types.CodeType], Profile | None]


@dc.dataclass(frozen=True, slots=True)
class Forcing:
    """For tests (docs/74): make one instruction of the compile take the way out it otherwise seldom takes."""

    leave: int | None = None  # this one, of those that can leave to the interpreter, always does
    side: int | None = None  # this one, of those with a path of their own for what may run Python, always takes it


@dc.dataclass(frozen=True, kw_only=True, slots=True)
class Inputs:
    """
    What one compile of a code object is made from: its tier, and what the tier is given. A tier that speculates
    on nothing is given nothing to speculate from; what a function's history says of it (`observed`,
    `despecialize`, `spliced`) applies in any tier.
    """

    tier: Tier = OPTIMIZING
    # how the function has run - and, for the bodies of the functions it calls, how those have
    profile: Profile = dc.field(default=EmptyProfile()) | dc.field_options(repr_fn='short')
    profiles: ProfileSource | None = dc.field(default=None) | dc.field_options(repr_fn='or_none')
    # what the compile's code records (profiling.recording)
    recording: Recording | None = dc.field(default=None) | dc.field_options(repr_fn='short')
    # the globals and builtins the code is compiled for, and what `plan_sites` made of its calls
    dicts: tuple[dict, dict] | None = dc.field(default=None) | dc.field_options(repr_fn='short')
    site_plans: SitePlans | None = dc.field(default=None) | dc.field_options(repr_fn='short')
    # a frame that is looked at whenever Python runs; instructions lifted as themselves; what the engine says of
    # the sites whose bodies are spliced in
    observed: bool = False
    despecialize: ta.AbstractSet[int] = dc.field(default=frozenset()) | dc.field_options(repr_fn='short')
    big_ints: ta.AbstractSet[int] = dc.field(default=frozenset()) | dc.field_options(repr_fn='short')
    managed_dict: ta.AbstractSet[int] = dc.field(default=frozenset()) | dc.field_options(repr_fn='short')
    spliced: SplicedSites = NO_SPLICED_SITES
    use_deps: bool = True
    miss_store: ProfileStore | None = dc.field(default=None) | dc.field_options(repr_fn='short')
    callee_stores: ta.Mapping[types.CodeType, ProfileStore] | None = (
        dc.field(default=None) | dc.field_options(repr_fn='short')
    )
    frameless_cache: dict[int, bool] | None = dc.field(default=None) | dc.field_options(repr_fn='short')
    unboxed_sig_cache: dict[int, int] | None = dc.field(default=None) | dc.field_options(repr_fn='short')
    unboxed_shapes: UnboxedShapeRegistry | None = dc.field(default=None) | dc.field_options(repr_fn='short')
    allow_instrumented: bool = False
    inlining_config: InliningConfig | None = dc.field(default=None) | dc.field_options(repr_fn='short')
    profitability: ProfitabilityConfig | None = dc.field(default=None) | dc.field_options(repr_fn='short')


def made_from(
        md: ta.Mapping[str, ta.Any],
        *,
        dicts: tuple[dict, dict] | None = None,
        resolve_code: ta.Callable[[int], types.CodeType | None] | None = None,
        unboxed_shapes: UnboxedShapeRegistry | None = None,
) -> Inputs:
    """
    What the compile whose metadata is `md` was made from, read again now - to make the same compile again (a
    test's, a tool's), or one that differs from it in one thing (`dataclasses.replace`). `dicts`: the globals and
    builtins it ran with, where it was compiled for a pair (looked for by their addresses unless given).
    """

    tier = BY_KIND[md['kind']]
    store = md['profile']
    site_plans: SitePlans | None = md.get('site_plans')
    if dicts is None and site_plans is not None and site_plans.watch_dicts is not None:
        # (the pair it was compiled for, found again by address: a module's namespace and the ordinary builtins)
        dicts = dicts_by_address(*site_plans.watch_dicts)

    callees: ta.Mapping[types.CodeType, ProfileStore] = md.get('callee_profiles', {})
    callee_big_map: ta.Mapping[types.CodeType, ta.Sequence[int]] = md.get('callee_big_ints', {})
    callee_despec_map: ta.Mapping[types.CodeType, ta.Sequence[int]] = md.get('callee_despecialized', {})
    callee_md_map: ta.Mapping[types.CodeType, ta.Sequence[int]] = md.get('callee_managed_dict', {})
    # (one picture a callee, for every compile made from these inputs: its recording may still be going on)
    pictures: dict[types.CodeType, Profile] = {}

    def profiles(callee: types.CodeType) -> Profile | None:
        if callee not in callees:
            return None

        if callee not in pictures:
            pictures[callee] = RecordedProfile(
                callees[callee],
                resolve_code=resolve_code,
                big_ints=frozenset(callee_big_map.get(callee, ())),
                despecialized=frozenset(callee_despec_map.get(callee, ())),
                managed_dict=frozenset(callee_md_map.get(callee, ())),
            )

        return pictures[callee]

    probes = () if md.get('settled') else tier.probes()
    only: dict[str, frozenset[int]] = {}
    if (counted := md.get('counted_sites')):
        # (code made to count some of its sites' executions - docs/81)
        probes = (*probes, the(Executions))
        only[Executions.name] = frozenset(counted)

    if (reprofile := md.get('reprofile_sites')):
        by_probe: dict[str, set[int]] = {}
        for off, pname in reprofile:
            by_probe.setdefault(pname, set()).add(off)

        if Receivers.name in by_probe:
            if the(Receivers) not in probes:
                probes = (*probes, the(Receivers))
            only[Receivers.name] = frozenset(by_probe[Receivers.name])

        if OperandTypes.name in by_probe:
            if the(OperandTypes) not in probes:
                probes = (*probes, the(OperandTypes))
            only[OperandTypes.name] = frozenset(by_probe[OperandTypes.name])

        if Callees.name in by_probe:
            if the(Callees) not in probes:
                probes = (*probes, the(Callees))
            only[Callees.name] = frozenset(by_probe[Callees.name])

    return Inputs(
        tier=tier,
        profile=(
            RecordedProfile(store, resolve_code=resolve_code) if tier.speculates else
            InterpreterHints(md['hints']) if md.get('hints') else
            EmptyProfile()
        ),
        profiles=profiles if tier.speculates else None,
        recording=Recording(probes, store, only) if probes else None,
        dicts=dicts if tier.speculates else None,
        site_plans=site_plans,
        observed=bool(md.get('observed')),
        despecialize=frozenset(md.get('despecialized', ())),
        big_ints=frozenset(md.get('big_int_sites', ())),
        managed_dict=frozenset(md.get('managed_dict_sites', ())),
        spliced=SplicedSites(frozenset(md.get('quiet_sites', ()))),
        frameless_cache={},
        unboxed_sig_cache={},
        unboxed_shapes=unboxed_shapes,
    )


def build_graph(
        code: types.CodeType,
        made: Inputs,
        *,
        passes: ta.Sequence[Pass] | None = None,
        direct_entries: bool = True,
        strict_heap: bool = True,
        relocating: bool = False,
        check_abort: ta.Callable[[], None] | None = None,
        pass_trace_out: list[str] | None = None,
) -> Graph:
    """The graph of `code` as it is lowered: lifted, then every pass, verified after each."""

    ci = CodeInfo.from_raw(_rt.get_code_info(code))
    try:
        decoded = decode(code, refuse_instrumented=not made.allow_instrumented)
    except UnsupportedError as e:
        raise HirUnsupportedError(e.reason, e.detail) from None

    dicts, site_plans = made.dicts, made.site_plans
    inlining_cfg = made.inlining_config if made.inlining_config is not None else DEFAULT_INLINING_CONFIG
    watched = (
        site_plans is not None and
        dicts is not None and
        site_plans.watch_dicts == (id(dicts[0]), id(dicts[1]))
    )
    lift_target = LiftTarget(
        code=code,
        decoded=decoded,
        nlocalsplus=ci.nlocalsplus,
    )
    lift_feedback = LiftFeedback(
        profile=made.profile,
        profiles=made.profiles,
        calls=site_plans.calls if site_plans is not None else NO_CALL_PLANS,
        spliced=made.spliced,
        despecialized=made.despecialize,
        big_ints=made.big_ints,
        managed_dict=made.managed_dict,
        recording=made.recording,
    )
    lift_callbacks = LiftCallbacks(
        plan_callee=plan_calls if made.tier.speculates else None,
        # (what the rule for an instruction left as it is can run - lowering.generic - and after which of them a
        # debugger is asked after)
        runnable=generic.supported,
        calls_python=generic.runs_a_call,
        check_abort=check_abort,
        frameless_cache=made.frameless_cache,
        unboxed_sig_cache=made.unboxed_sig_cache,
        unboxed_shapes=made.unboxed_shapes,
    )

    def _lift_once(no_splice: frozenset[int] = frozenset()) -> Graph:
        return lift(
            lift_target,
            lift_feedback,
            LiftEnvironment(
                observed=made.observed,
                dicts=dicts,
                # (the planner compiled for these very dicts: the lowering then checks them at entry)
                watched=watched,
                speculates=made.tier.speculates,
                direct_entries=direct_entries,
                allow_instrumented=made.allow_instrumented,
                inlining=made.inlining_config,
                no_splice=no_splice,
            ),
            lift_callbacks,
        )

    graph = _lift_once()

    try:
        graph.relocating = relocating
        verify(graph)

        if (
            made.tier.speculates and
            inlining_cfg.enable_value_ranking and
            len(graph.spliced_records) >= 2 and
            not graph.observed
        ):
            fl_overflow = frameless_block_overflow(graph, code)
            retract = choose_retracted_splices(
                graph,
                inlining_cfg,
                frameless_overflow_blocks=fl_overflow,
            )
            if retract:
                _dispose_graph(graph)
                graph = _lift_once(no_splice=retract)
                graph.relocating = relocating
                graph.retracted_spliced = retract
                verify(graph)

        run_passes = (
            passes if passes is not None else
            default_passes(strict_heap=strict_heap) if made.tier.speculates else
            first_tier_passes()
        )
        changed_any = False
        for p in run_passes:
            if check_abort is not None:
                check_abort()
            if p.run(graph):
                changed_any = True
                if pass_trace_out is not None:
                    pass_trace_out.append(p.name)
                if made.tier.speculates or passes is not None:
                    verify(graph)
        if changed_any and not made.tier.speculates and passes is None:
            verify(graph)
    except BaseException:
        _dispose_graph(graph)
        raise

    return graph


def _lower_and_assemble_variant(
        graph: Graph,
        code: types.CodeType,
        made: Inputs,
        *,
        helpers: SymbolTable,
        suffix: str,
        comments: bool,
        direct_entries: bool,
        arch: str,
        cpu_caps: int | None = None,
        inline_rc: ta.Literal['loops', 'hot'] | bool,
        abort_cb: ta.Callable[[], None] | None,
        coro_start: ta.Any = None,
        unboxed_sig: int = 0,
        hooks: LowerHooks = NO_LOWER_HOOKS,
        ast_cache: AstCache | None = None,
        stage: Stage | None = None,
        ins_memos: InsMemos | None = None,
        diagnostics: diag.Diagnostics | None = None,
) -> tuple[bytes | None, ta.Any, list[tuple[_rt.RawWords, tuple[ta.Any, ...]]], int]:
    tier = made.tier
    lo = Lowerer(
        LowerTarget(
            graph=graph,
            code=code,
            helpers=helpers,
            name=sym_name(code, tier.kind) + suffix,
        ),
        LowerOptions(
            notes=bytecode_notes(code) if comments else None,
            site_plans=made.site_plans,
            direct_entries=direct_entries,
            use_deps=made.use_deps,
            arch=arch,
            check_abort=abort_cb,
        ),
        LowerVariant(
            frameless=True,
            coro_start=coro_start,
            unboxed_sig=unboxed_sig,
        ),
        LowerFeedback(
            miss_store=made.miss_store,
            callee_stores=made.callee_stores,
            unboxed_sig_cache=made.unboxed_sig_cache,
        ),
        hooks=hooks,
        ast_cache=ast_cache,
    )
    try:
        var_ir = lo.lower()
    except UnsupportedError:
        var_ir = None

    var_cells = lo.body_cells
    var_words = lo.site_words.detach()
    var_deps = lo.dep_set if lo.dep_set.has_deps else None
    var_deferred = list(lo.deferred_tuples)

    if var_ir is None:
        return None, (), [], 0

    var_mir = legalize(var_ir, helpers, inline_refcounts=inline_rc)
    var_smaps: dict[int, ta.Any] = {}
    try:
        var_machine: bytes | None = assemble(
            var_mir,
            arch,
            cpu_caps=cpu_caps,
            check_abort=abort_cb,
            stackmaps_out=var_smaps,
            stage=stage,
            ins_memos=ins_memos,
            diagnostics=diagnostics,
            vectorize=tier.speculates,
        )
    except QbeDieError:
        var_machine = None
    finally:
        var_mir.dispose()
        var_ir.dispose()

    if var_machine is None:
        return None, (), [], 0

    deopt_bytes = 0
    if lo.deopt_table.has_sites:
        lo.deopt_table.patch_locs(var_smaps)
        deopt_bytes = lo.deopt_table.table_bytes
    var_deopt_rw = lo.deopt_table.keepalive
    parts = [x for x in (var_cells, var_words, var_deps, var_deopt_rw) if x is not None]
    keep: ta.Any = tuple(parts) if len(parts) > 1 else (parts[0] if parts else ())
    return var_machine, keep, var_deferred, deopt_bytes


def generate(
        code: types.CodeType,
        made: Inputs,
        *,
        target: Target | None = None,
        passes: ta.Sequence[Pass] | None = None,
        force: Forcing | None = None,
        direct_entries: bool = False,
        strict_heap: bool = True,
        with_text: bool = True,
        check_stop: ta.Callable[[], bool] | None = None,
        helpers: SymbolTable | None = None,
        hooks: LowerHooks | None = None,
        stage: Stage | None = None,
        ins_memos: InsMemos | None = None,
        diagnostics: diag.Diagnostics | None = None,
        pass_trace_out: list[str] | None = None,
) -> Generated:
    """
    The machine code for `code` on `target` (the native one unless said - the code only runs there). Raises
    HirUnsupportedError for a function this engine does not take.
    """

    eff_hooks = NO_LOWER_HOOKS if hooks is None else hooks
    tgt = target if target is not None else get_native_target()
    check_mon = (
        target is None and
        force is None and
        not made.allow_instrumented and
        not marks_of(code).compile_under_instrumentation
    )

    def _check_abort() -> None:
        check_compile_cancelled()
        if check_stop is not None and check_stop():
            raise HirUnsupportedError('shutdown', 'runtime shutting down')
        if check_mon and is_instrumented(code):
            raise HirUnsupportedError('instrumented', 'tracing/profiling/monitoring is active; refusing')

    abort_cb = _check_abort
    if abort_cb is not None:
        abort_cb()
    eff_diag = diagnostics if diagnostics is not None else diag.get()
    comments = eff_diag.comments  # (diagnostics only: annotations, never different code - docs/47)
    tier, site_plans = made.tier, made.site_plans
    graph = build_graph(
        code,
        made,
        passes=passes,
        direct_entries=direct_entries,
        strict_heap=strict_heap,
        check_abort=abort_cb,
        pass_trace_out=pass_trace_out,
    )
    ast_cache = AstCache()
    owns_ins_memos = ins_memos is None
    eff_ins_memos: InsMemos = InsMemoCache() if ins_memos is None else ins_memos
    try:
        if (
            tier.speculates and
            target is None and
            force is None and
            made.profitability is not None and
            made.profitability.enabled and
            made.profitability.post_pass and
            (made.recording is None or not made.recording.only)
        ):
            verdict = evaluate_graph_profitability(
                graph,
                code,
                made.profitability,
                direct_entries=direct_entries,
            )
            if not verdict.profitable:
                raise HirUnsupportedError('unprofitable', verdict.detail or verdict.reason)

        if abort_cb is not None:
            abort_cb()
        helpers = SymbolTable(_rt.get_helper_addrs()) if helpers is None else helpers

        if direct_entries and target is None:
            # a loop's step over a generator goes through this engine's stub (lowering.entries), which resumes
            # compiled code directly and is the runtime's function for everything else (native code only: the stub is
            # this process's, and runs in it)
            entries = stubs(helpers, tgt)
            helpers[CALL_KNOWN] = entries.known
            helpers[CALL_FOUND] = entries.found
            helpers[CALL_BOUND] = entries.bound
            helpers[CALL_VEC] = entries.vec
            helpers[FOR_ITER_STUB] = entries.for_iter
            helpers[SEND_STUB] = entries.send

        lowerer = Lowerer(
            LowerTarget(
                graph=graph,
                code=code,
                helpers=helpers,
                name=sym_name(code, tier.kind),
            ),
            LowerOptions(
                notes=bytecode_notes(code) if comments else None,
                header=(
                    f'jit {tier.kind} {code.co_qualname}  {code.co_filename}:{code.co_firstlineno}  ({tgt.arch})'
                ) if comments else None,
                site_plans=site_plans,
                direct_entries=direct_entries,
                use_deps=target is None and force is None and made.use_deps,
                arch=tgt.arch,
                fast=not tier.speculates,
                check_abort=abort_cb,
            ),
            LowerVariant(
                force_leave=force.leave if force is not None else None,
                force_side=force.side if force is not None else None,
            ),
            LowerFeedback(
                miss_store=made.miss_store if (target is None and force is None and tier.speculates) else None,
                callee_stores=made.callee_stores if (target is None and force is None and tier.speculates) else None,
                unboxed_sig_cache=made.unboxed_sig_cache,
            ),
            hooks=eff_hooks,
            ast_cache=ast_cache,
        )

        try:
            ir = lowerer.lower()
        except UnsupportedError as e:
            raise HirUnsupportedError(e.reason, e.detail) from None

        # reference counts inline on the paths that are not cold, calls behind them (docs/66);
        # first-tier profiling code only runs a few calls before promoting, so keep its refcounts out of line to avoid
        # bloating QBE compile time on large cold functions (e.g. sympy). Large looped functions use 'loops' to cut
        # straight-line `.text` bloat and L1i pressure.
        inline_rc = inline_refcounts_for(ir, tier.speculates)
        mir = legalize(ir, helpers, inline_refcounts=inline_rc)
        try:
            if comments:
                mir.meta['symbols'] = {addr: name for name, addr in helpers.items()}
            ops = [op for b in graph.reachable() for op in b.ops if op.rep is not None or isinstance(op, Generic)]
            generic = sum(1 for op in ops if isinstance(op, Generic))
            if abort_cb is not None:
                abort_cb()
            normal_smaps: dict[int, ta.Any] = {}
            normal_machine = assemble(
                mir,
                tgt.arch,
                fast=not tier.speculates,
                cpu_caps=tgt.cpu_caps,
                check_abort=abort_cb,
                stackmaps_out=normal_smaps,
                stage=stage,
                ins_memos=eff_ins_memos,
                diagnostics=eff_diag,
                vectorize=tier.speculates,
            )
            if lowerer.deopt_table.has_sites:
                lowerer.deopt_table.patch_locs(normal_smaps)
        finally:
            mir.dispose()
            ir.dispose()

        deopt_table_rw = lowerer.deopt_table.keepalive
        deopt_table_bytes = lowerer.deopt_table.table_bytes

        fl_machine: bytes | None = None
        fl_keep: ta.Any = ()
        coro_start = None
        fl_wait_states: tuple[int, ...] = ()

        ub_machine: bytes | None = None
        ub_sig: int = 0
        ub_shape: UnboxedRetShape | None = None
        ub_keep: ta.Any = ()
        ub_wait_states: tuple[int, ...] = ()

        allow_fast_variants = (
            direct_entries and
            tier.speculates and
            force is None and
            target is None and
            (made.recording is None or not made.recording.only)
        )
        if allow_fast_variants and len(normal_machine) <= 4 * FRAMELESS_MAX_MACHINE_BYTES:
            ub_wait_states = unboxed_waiting_states(graph, code)

        if allow_fast_variants and len(normal_machine) <= FRAMELESS_MAX_MACHINE_BYTES:
            fl_eligible = can_frameless(graph, code)
            if not fl_eligible:
                coro_start = can_frameless_coro(graph, code)
            if not fl_eligible and coro_start is None:
                fl_wait_states = frameless_waiting_states(graph, code)

            if fl_eligible or coro_start is not None:
                fl_machine, fl_keep, fl_deferred, fl_deopt_bytes = _lower_and_assemble_variant(
                    graph,
                    code,
                    made,
                    helpers=helpers,
                    suffix='_fl',
                    comments=comments,
                    direct_entries=direct_entries,
                    arch=tgt.arch,
                    cpu_caps=tgt.cpu_caps,
                    inline_rc=inline_rc,
                    abort_cb=abort_cb,
                    coro_start=coro_start,
                    hooks=eff_hooks,
                    ast_cache=ast_cache,
                    stage=stage,
                    ins_memos=eff_ins_memos,
                    diagnostics=eff_diag,
                )
                deopt_table_bytes += fl_deopt_bytes
                if fl_deferred:
                    lowerer.deferred_tuples.extend(fl_deferred)

                if (
                    fl_eligible and
                    coro_start is None and
                    fl_machine is not None and
                    len(normal_machine) <= UNBOXED_MAX_MACHINE_BYTES
                ):
                    cand_ub_sig, cand_ub_shape = compute_unboxed_plan(graph, code, allow_record=True)
                    if cand_ub_sig != 0:
                        ub_machine, ub_keep, ub_deferred, ub_deopt_bytes = _lower_and_assemble_variant(
                            graph,
                            code,
                            made,
                            helpers=helpers,
                            suffix='_ub',
                            comments=comments,
                            direct_entries=direct_entries,
                            arch=tgt.arch,
                            cpu_caps=tgt.cpu_caps,
                            inline_rc=inline_rc,
                            abort_cb=abort_cb,
                            unboxed_sig=cand_ub_sig,
                            hooks=eff_hooks,
                            ast_cache=ast_cache,
                            stage=stage,
                            ins_memos=eff_ins_memos,
                            diagnostics=eff_diag,
                        )
                        if ub_machine is not None:
                            ub_sig = cand_ub_sig
                            ub_shape = cand_ub_shape
                            deopt_table_bytes += ub_deopt_bytes
                            if ub_deferred:
                                lowerer.deferred_tuples.extend(ub_deferred)

        return Generated(
            normal_machine,
            graph,
            format_graph(graph) if with_text else '',
            len(ops) - generic,
            generic,
            lowerer.leaves,
            lowerer.sides,
            lowerer.body_cells,
            lowerer.site_words,
            lowerer.dep_set if lowerer.dep_set.has_deps else None,
            fl_machine,
            fl_keep,
            tuple(lowerer.deferred_tuples) if lowerer.deferred_tuples else (),
            fl_wait_states,
            ub_machine,
            ub_sig,
            ub_shape,
            ub_keep,
            ub_wait_states,
            deopt_table_rw,
            deopt_table_bytes,
        )
    except BaseException:
        _dispose_graph(graph)
        raise
    finally:
        ast_cache.clear()
        if owns_ins_memos and isinstance(eff_ins_memos, InsMemoCache):
            eff_ins_memos.clear()


def _dispose_graph(graph: Graph) -> None:
    # Break Block <-> Terminator / Phi cycles so compiled IR is reclaimed immediately by refcounting rather than
    # lingering as cyclic garbage for stop-the-world GC passes.
    graph.dispose()


def compile_code(
        code: types.CodeType,
        made: Inputs,
        *,
        metadata: ta.Mapping[str, ta.Any] | None = None,
        passes: ta.Sequence[Pass] | None = None,
        force: Forcing | None = None,
        direct_entries: bool = False,
        strict_heap: bool = True,
        check_stop: ta.Callable[[], bool] | None = None,
        report_out: list[CompileReport] | None = None,
        helpers: SymbolTable | None = None,
        hooks: LowerHooks | None = None,
        stage: Stage | None = None,
        ins_memos: InsMemos | None = None,
        diagnostics: diag.Diagnostics | None = None,
) -> CompiledCode:
    """`generate` for the native target, as executable memory and the metadata the runtime keeps with it."""

    tier, spliced, site_plans = made.tier, made.spliced, made.site_plans
    pass_trace: list[str] | None = [] if report_out is not None else None
    gen = generate(
        code,
        made,
        passes=passes,
        force=force,
        direct_entries=direct_entries,
        strict_heap=strict_heap,
        with_text=False,
        check_stop=check_stop,
        helpers=helpers,
        hooks=hooks,
        stage=stage,
        ins_memos=ins_memos,
        diagnostics=diagnostics,
        pass_trace_out=pass_trace,
    )

    frame_guards, site_leaves, int_binary_sites, bitop_int_sites, inline_attr_sites = collect_leave_sites(gen.graph)
    pool = 'optimized' if tier.speculates else 'transient'
    mem, fl_off, ub_off, code_bytes = pack_code_memory(
        gen.machine,
        gen.frameless_machine,
        gen.unboxed_machine,
        pool=pool,
    )
    reprofilable_sites = collect_reprofilable_sites(gen.graph, made.miss_store)
    pins, deferred_tuples = collect_pins(gen.graph, gen.deferred_tuples)

    if report_out is not None:
        report_out.append(build_compile_report(
            code,
            gen.graph,
            tier,
            code_bytes=code_bytes,
            frameless=fl_off is not None,
            leaves=gen.leaves,
            generic=gen.generic,
            changed_passes=tuple(pass_trace) if pass_trace is not None else (),
        ))

    fl_code_bytes = len(gen.frameless_machine) if gen.frameless_machine is not None else 0
    ub_code_bytes = len(gen.unboxed_machine) if gen.unboxed_machine is not None else 0
    ub_wait_states = gen.ub_wait_states
    ub_wait_all = bool(ub_wait_states) and len(gen.machine) > FRAMELESS_MAX_MACHINE_BYTES
    despecialized = tuple(sorted(gen.graph.despecialized)) if gen.graph.despecialized else ()
    spliced_sites = tuple(sorted(gen.graph.spliced)) if gen.graph.spliced else ()
    has_loop = any(b.loop for b in gen.graph.blocks)
    held_back = gen.graph.held_back
    observed = gen.graph.observed
    typed_n, generic_n, leaves_n, sides_n = gen.typed, gen.generic, gen.leaves, gen.sides
    body_cells = gen.body_cells
    site_words = gen.site_words.detach()
    deps = gen.deps
    fl_keep, ub_sig, ub_shape, ub_keep = (
        gen.frameless_keepalive,
        gen.unboxed_sig,
        gen.unboxed_ret_shape,
        gen.unboxed_keepalive,
    )
    fl_wait_states = gen.fl_wait_states
    deopt_table, deopt_table_bytes = gen.deopt_table, gen.deopt_table_bytes

    _dispose_graph(gen.graph)
    del gen

    md: dict[str, ta.Any] = {
        'kind': tier.kind,
        'tier': tier.name,
        # (the words its code writes are kept for as long as the code is, whoever made the compile)
        'records_into': made.recording.store if made.recording is not None else None,
        'qualname': code.co_qualname,
        'code_bytes': code_bytes,
        'fl_code_bytes': fl_code_bytes,
        'ub_code_bytes': ub_code_bytes,
        'deopt_table_bytes': deopt_table_bytes,
        'typed': typed_n,
        'generic': generic_n,
        'leaves': leaves_n,
        'sides': sides_n,
        'has_loop': has_loop,
        'held_back': held_back,
        'observed': observed,
        'despecialized': despecialized,
        'big_int_sites': tuple(sorted(made.big_ints)) if made.big_ints else (),
        'int_binary_sites': tuple(sorted(int_binary_sites)) if int_binary_sites else (),
        'bitop_int_sites': tuple(sorted(bitop_int_sites)) if bitop_int_sites else (),
        'managed_dict_sites': tuple(sorted(made.managed_dict)) if made.managed_dict else (),
        'inline_attr_sites': tuple(sorted(inline_attr_sites)) if inline_attr_sites else (),
        # the sites spliced with ways out of their own; those whose ways out are no longer counted; and, in code
        # made to count their executions, which it counts (docs/81)
        'spliced_sites': spliced_sites,
        'quiet_sites': tuple(sorted(spliced.quiet)) if spliced.quiet else (),
        'counted_sites': (
            tuple(sorted(made.recording.only.get(Executions.name, ())))
            if made.recording is not None else ()
        ),
        'frame_guards': tuple(sorted(frame_guards)) if frame_guards else (),
        'site_leaves': tuple(sorted(site_leaves)) if site_leaves else (),
        'reprofilable_sites': reprofilable_sites,
        'body_cells': body_cells,
        'site_words': site_words,
        'deps': deps,
        'pins': pins,
        'frameless_offset': fl_off,
        'frameless_keepalive': fl_keep,
        'unboxed_offset': ub_off,
        'unboxed_sig': ub_sig,
        'unboxed_ret_shape': ub_shape,
        'unboxed_keepalive': ub_keep,
    }
    if deopt_table is not None:
        md['deopt_table'] = deopt_table
    # (kept with the code: the plans, for a compile of the same made again; and what they bake by address)
    if site_plans is None:
        md['site_plans'] = None
    else:
        cp = site_plans.calls
        has_plans = bool(
            cp.known or cp.c or cp.builtin or cp.dunder or cp.records or
            site_plans.watch_dicts or site_plans.keepalive,
        )
        md['site_plans'] = site_plans if has_plans else NO_SITE_PLANS
    if deferred_tuples:
        md['deferred_tuples'] = deferred_tuples
    if fl_wait_states:
        md['fl_wait_states'] = fl_wait_states
    if ub_wait_states:
        md['ub_wait_states'] = ub_wait_states
        if ub_wait_all:
            md['ub_wait_all'] = True
    if metadata:
        md.update(metadata)

    return CompiledCode(mem, md)
