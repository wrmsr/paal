"""A code object to native code through the graph: lift, the passes, lower, the shared back end."""
import struct
import threading
import types
import typing as ta

from ... import _rt
from ...bytecode.decoding import DecodedCode
from ...bytecode.decoding import UnsupportedError
from ...bytecode.decoding import decode
from ...bytecode.decoding import is_instrumented
from ...bytecode.naming import bytecode_notes
from ...bytecode.naming import sym_name
from ...clean import EMPTY_DICT
from ...clean import clone_clean
from ...codedicts import dicts_by_address
from ...codeinfo import CodeInfo
from ...compiler import CompiledCode
from ...cpy.pipeline import legalize
from ...llpy.astcache import AstCache
from ...marks import marks_of
from ...mir.backend import InsMemoCache
from ...mir.backend import InsMemos
from ...mir.backend import assemble
from ...mir.backend import comments_enabled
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
from ...utils import check
from ...utils import dataclasses as dc
from ...workers.base import check_compile_cancelled
from ...workers.threads import is_scratch_thread
from ..ir.graphs import ForIter
from ..ir.graphs import Graph
from ..ir.graphs import Leave
from ..ir.ops import BackEdge
from ..ir.ops import CheckBreaker
from ..ir.ops import Const
from ..ir.ops import ConstFloat
from ..ir.ops import Generic
from ..ir.ops import GuardIs
from ..ir.ops import GuardNoFrameObject
from ..ir.ops import GuardType
from ..ir.ops import GuardUnshadowed
from ..ir.ops import IntBinary
from ..ir.ops import IntUnary
from ..ir.ops import LoadField
from ..ir.ops import Release
from ..ir.ops import UnboxedRetShape
from ..ir.ops import UnboxInt
from ..ir.printing import format_graph
from ..ir.verifying import verify
from ..lifting.calls import BUILTIN_KINDS
from ..lifting.errors import HirUnsupportedError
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
from ..lowering.entries import CALL_BOUND
from ..lowering.entries import CALL_FOUND
from ..lowering.entries import CALL_KNOWN
from ..lowering.entries import CALL_VEC
from ..lowering.entries import FOR_ITER_STUB
from ..lowering.entries import SEND_STUB
from ..lowering.entries import stubs
from ..lowering.frameless import FRAMELESS_MAX_MACHINE_BYTES
from ..lowering.frameless import UNBOXED_MAX_MACHINE_BYTES
from ..lowering.frameless import can_frameless
from ..lowering.frameless import can_frameless_coro
from ..lowering.frameless import compute_unboxed_plan
from ..lowering.frameless import compute_unboxed_sig  # noqa: F401
from ..lowering.frameless import frameless_waiting_states
from ..lowering.frameless import unboxed_waiting_states
from ..lowering.inputs import NO_LOWER_HOOKS
from ..lowering.inputs import LowerFeedback
from ..lowering.inputs import LowerHooks
from ..lowering.inputs import LowerOptions
from ..lowering.inputs import LowerTarget
from ..lowering.inputs import LowerVariant
from ..lowering.mirlowering import Lowerer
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
    allow_instrumented: bool = False


def made_from(
        md: ta.Mapping[str, ta.Any],
        *,
        dicts: tuple[dict, dict] | None = None,
        resolve_code: ta.Callable[[int], types.CodeType | None] | None = None,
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
) -> Graph:
    """The graph of `code` as it is lowered: lifted, then every pass, verified after each."""

    ci = CodeInfo.from_raw(_rt.get_code_info(code))
    try:
        decoded = decode(code, refuse_instrumented=not made.allow_instrumented)
    except UnsupportedError as e:
        raise HirUnsupportedError(e.reason, e.detail) from None

    dicts, site_plans = made.dicts, made.site_plans
    graph = lift(
        LiftTarget(
            code=code,
            decoded=decoded,
            nlocalsplus=ci.nlocalsplus,
        ),
        LiftFeedback(
            profile=made.profile,
            profiles=made.profiles,
            calls=site_plans.calls if site_plans is not None else NO_CALL_PLANS,
            spliced=made.spliced,
            despecialized=made.despecialize,
            big_ints=made.big_ints,
            managed_dict=made.managed_dict,
            recording=made.recording,
        ),
        LiftEnvironment(
            observed=made.observed,
            dicts=dicts,
            # (the planner compiled for these very dicts: the lowering then checks them at entry)
            watched=(
                site_plans is not None and
                dicts is not None and
                site_plans.watch_dicts == (id(dicts[0]), id(dicts[1]))
            ),
            speculates=made.tier.speculates,
            direct_entries=direct_entries,
            allow_instrumented=made.allow_instrumented,
        ),
        LiftCallbacks(
            plan_callee=plan_calls if made.tier.speculates else None,
            # (what the rule for an instruction left as it is can run - lowering.generic - and after which of them a
            # debugger is asked after)
            runnable=generic.supported,
            calls_python=generic.runs_a_call,
            check_abort=check_abort,
            frameless_cache=made.frameless_cache,
            unboxed_sig_cache=made.unboxed_sig_cache,
        ),
    )

    try:
        graph.relocating = relocating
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

    var_cells = lo.deps.body_cells
    var_words = lo.assets.words.detach()
    var_deps = lo.deps.deps if lo.deps.deps.has_deps else None
    var_deferred = list(lo.assets.deferred_tuples)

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
        )
    except QbeDieError:
        var_machine = None
    finally:
        var_mir.dispose()
        var_ir.dispose()

    if var_machine is None:
        return None, (), [], 0

    deopt_bytes = 0
    if lo.assets.deopt_table.has_sites:
        lo.assets.deopt_table.patch_locs(var_smaps)
        deopt_bytes = lo.assets.deopt_table.table_bytes
    var_deopt_rw = lo.assets.deopt_table.keepalive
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
    comments = comments_enabled()  # (diagnostics only: annotations, never different code - docs/47)
    tier, site_plans = made.tier, made.site_plans
    graph = build_graph(
        code,
        made,
        passes=passes,
        direct_entries=direct_entries,
        strict_heap=strict_heap,
        check_abort=abort_cb,
    )
    ast_cache = AstCache()
    owns_ins_memos = ins_memos is None
    eff_ins_memos: InsMemos = InsMemoCache() if ins_memos is None else ins_memos
    try:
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
            )
            if lowerer.assets.deopt_table.has_sites:
                lowerer.assets.deopt_table.patch_locs(normal_smaps)
        finally:
            mir.dispose()
            ir.dispose()

        deopt_table_rw = lowerer.assets.deopt_table.keepalive
        deopt_table_bytes = lowerer.assets.deopt_table.table_bytes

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
                )
                deopt_table_bytes += fl_deopt_bytes
                if fl_deferred:
                    lowerer.assets.deferred_tuples.extend(fl_deferred)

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
                        )
                        if ub_machine is not None:
                            ub_sig = cand_ub_sig
                            ub_shape = cand_ub_shape
                            deopt_table_bytes += ub_deopt_bytes
                            if ub_deferred:
                                lowerer.assets.deferred_tuples.extend(ub_deferred)

        return Generated(
            normal_machine,
            graph,
            format_graph(graph) if with_text else '',
            len(ops) - generic,
            generic,
            lowerer.mir.leaves,
            lowerer.mir.sides,
            lowerer.deps.body_cells,
            lowerer.assets.words,
            lowerer.deps.deps if lowerer.deps.deps.has_deps else None,
            fl_machine,
            fl_keep,
            tuple(lowerer.assets.deferred_tuples) if lowerer.assets.deferred_tuples else (),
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


_WARM_LOCK = threading.Lock()
_WARMED_BASE = False
_WARMED_BACKEND = False
_WARMED_LAYOUT = False
_WARMED_STUBS = False


def warm_compiler(
        *,
        direct_entries: bool = False,
        run_scratch: ta.Callable[..., ta.Any] | None = None,
        run_clean: ta.Callable[[ta.Callable[[], ta.Any]], ta.Any] | None = None,
        check_stop: ta.Callable[[], bool] | None = None,
        include_backend: bool = True,
) -> None:
    """
    Eagerly load one-shot compiler modules and global tables (`qbe`, `asm`, `llpy`, `entries`) on the clean `paal-jit`
    coordinator thread (or shared `paal-clean` committer thread) before dispatching scratch compiles so those permanent
    objects never land in scratch or per-worker dispatcher segments. When `run_scratch` is provided, the 6 direct-entry
    stubs are compiled on the ephemeral scratch thread and only the tiny `Stubs` namedtuple is committed onto the clean
    heap, keeping the clean coordinator's mimalloc heap dense.
    """

    global _WARMED_STUBS
    installed = _rt.is_installed()
    if (
        _WARMED_BASE and
        (not include_backend or _WARMED_BACKEND) and
        (not installed or (_WARMED_LAYOUT and (not direct_entries or _WARMED_STUBS)))
    ):
        return

    with _WARM_LOCK:
        if not _WARMED_BASE or (include_backend and not _WARMED_BACKEND) or (installed and not _WARMED_LAYOUT):
            def _warm_imports_and_layouts() -> None:
                global _WARMED_BASE, _WARMED_BACKEND, _WARMED_LAYOUT
                if not _WARMED_BASE:
                    import codecs  # noqa: PLC0415
                    import tokenize as _tokenize  # noqa: F401, PLC0415
                    import traceback as _traceback  # noqa: F401, PLC0415

                    from ...cpy.layout import array_layout as _array_layout  # noqa: PLC0415
                    from ...cpy.layout import bytearray_layout as _bytearray_layout  # noqa: PLC0415
                    from ...cpy.layout import lru_cache_layout as _lru_cache_layout  # noqa: PLC0415
                    from ...cpy.layout import object_layout as _object_layout  # noqa: PLC0415
                    from ...llpy.stubs import ensure_loaded as _ensure_ll_loaded  # noqa: PLC0415
                    from ...mir.asan import asan_addrs as _asan_addrs  # noqa: PLC0415
                    from ...mir.backend import _ensure_backend_loaded  # noqa: PLC0415
                    from ...mir.tsan import tsan_addrs as _tsan_addrs  # noqa: PLC0415
                    from ...symbols import _get_resolve_preserve  # noqa: PLC0415
                    from ...symbols import _get_resolve_stub  # noqa: PLC0415
                    from ..ir.verifyrules import default_verify_op_matcher as _default_verify_op_matcher  # noqa: E501, PLC0415
                    from ..lifting.calls import _ensure_abc_setup  # noqa: PLC0415
                    from ..lifting.calls import default_builtin_method_matcher as _default_builtin_method_matcher  # noqa: E501, PLC0415
                    from ..lifting.calls import default_builtin_plain_matcher as _default_builtin_plain_matcher  # noqa: E501, PLC0415
                    from ..lifting.lifter import default_control_matcher as _default_control_matcher  # noqa: PLC0415
                    from ..lifting.lifter import default_instr_matcher as _default_instr_matcher  # noqa: PLC0415
                    from ..lowering import deoptemit as _deoptemit  # noqa: F401, PLC0415
                    from ..lowering import deoptvm as _deoptvm  # noqa: F401, PLC0415
                    from ..lowering.builtinlower import (
                        default_framed_builtin_matcher as _default_framed_builtin_matcher,  # noqa: E501, PLC0415
                    )
                    from ..lowering.builtinlower import (
                        default_frameless_builtin_matcher as _default_frameless_builtin_matcher,  # noqa: E501, PLC0415
                    )
                    from ..lowering.calls import _ensure_partial_setup  # noqa: PLC0415
                    from ..lowering.corerules import default_lower_table as _default_lower_table  # noqa: PLC0415
                    from ..lowering.framelessrules import (
                        default_frameless_allow_matcher as _default_frameless_allow_matcher,  # noqa: E501, PLC0415
                    )
                    from ..lowering.termrules import default_term_matcher as _default_term_matcher  # noqa: PLC0415
                    from ..lowering.termrules import default_viter_lower_matcher as _default_viter_lower_matcher  # noqa: E501, PLC0415
                    from ..passes.escape.fusions import default_container_fusions as _default_container_fusions  # noqa: E501, PLC0415
                    from ..passes.escape.fusions import default_tuple_splice_fusions as _default_tuple_splice_fusions  # noqa: E501, PLC0415
                    from ..passes.escape.pea.foldoprules import default_fold_op_matcher as _default_fold_op_matcher  # noqa: E501, PLC0415
                    from ..passes.escape.pea.steprules import default_pea_step_matcher as _default_pea_step_matcher  # noqa: E501, PLC0415
                    from ..passes.foldrules import default_fold_fusions as _default_fold_fusions  # noqa: PLC0415
                    from ..passes.foldrules import default_fold_matcher as _default_fold_matcher  # noqa: PLC0415
                    from ..passes.guardrules import default_imm_guard_matcher as _default_imm_guard_matcher  # noqa: E501, PLC0415
                    from ..passes.hoisting import default_entry_fact_matcher as _default_entry_fact_matcher  # noqa: E501, PLC0415
                    from ..passes.hoisting import default_hoist_op_matcher as _default_hoist_op_matcher  # noqa: E501, PLC0415
                    from ..passes.loadrules import default_mut_effect_matcher as _default_mut_effect_matcher  # noqa: E501, PLC0415
                    from ..passes.loadrules import default_mut_read_matcher as _default_mut_read_matcher  # noqa: E501, PLC0415
                    from ..passes.rangerules import default_range_matcher as _default_range_matcher  # noqa: PLC0415
                    from ..passes.refcounts import default_quiet_effect_matcher as _default_quiet_effect_matcher  # noqa: E501, PLC0415

                    arch = get_native_target().arch
                    if include_backend and not _WARMED_BACKEND:
                        from ...llpy.preserve import warm_preserve as _warm_preserve  # noqa: PLC0415

                        if arch in ('amd64', 'arm64'):
                            _ensure_backend_loaded(arch)
                        _warm_preserve(arch)
                        _WARMED_BACKEND = True
                    dc.replace(Inputs())
                    _object_layout()
                    _array_layout()
                    _bytearray_layout()
                    _lru_cache_layout()
                    _get_resolve_preserve()
                    _get_resolve_stub()
                    _asan_addrs()
                    _tsan_addrs()
                    _default_verify_op_matcher()
                    _ensure_abc_setup()
                    _default_builtin_method_matcher()
                    _default_builtin_plain_matcher()
                    _default_instr_matcher()
                    _default_control_matcher()
                    _ensure_partial_setup()
                    _ensure_ll_loaded()
                    _default_lower_table()
                    _default_framed_builtin_matcher()
                    _default_frameless_builtin_matcher()
                    _default_frameless_allow_matcher()
                    _default_term_matcher()
                    _default_viter_lower_matcher()
                    _default_fold_matcher()
                    _default_fold_fusions()
                    _default_imm_guard_matcher()
                    _default_entry_fact_matcher()
                    _default_hoist_op_matcher()
                    _default_mut_read_matcher()
                    _default_mut_effect_matcher()
                    _default_quiet_effect_matcher()
                    _default_range_matcher()
                    _default_container_fusions()
                    _default_tuple_splice_fusions()
                    _default_fold_op_matcher()
                    _default_pea_step_matcher()
                    codecs.lookup('ascii')
                    codecs.lookup('utf-8')
                    for _fmt in ('<I', '<II', '<d', '<q', '<Q', '<BBI'):
                        struct.calcsize(_fmt)
                    _WARMED_BASE = True
                if include_backend and not _WARMED_BACKEND:
                    from ...llpy.preserve import warm_preserve as _warm_preserve  # noqa: PLC0415
                    from ...mir.backend import _ensure_backend_loaded as _ensure_be  # noqa: PLC0415

                    arch = get_native_target().arch
                    if arch in ('amd64', 'arm64'):
                        _ensure_be(arch)
                    _warm_preserve(arch)
                    _WARMED_BACKEND = True
                if installed and not _WARMED_LAYOUT:
                    from ..lowering.entries import layout as _entry_layout  # noqa: PLC0415

                    _entry_layout()
                    _WARMED_LAYOUT = True

            if run_clean is not None:
                run_clean(_warm_imports_and_layouts)
            else:
                _warm_imports_and_layouts()

        check_compile_cancelled()
        if check_stop is not None and check_stop():
            return

        if installed and direct_entries and not _WARMED_STUBS:
            from ..lowering import entries as _entries  # noqa: PLC0415

            tgt = get_native_target()
            with _entries._STUBS_LOCK:  # noqa: SLF001
                if not _entries._STUBS:  # noqa: SLF001
                    lay = _entries.layout()
                    if run_scratch is not None and lay.code_extra_index < (1 << 63):
                        def _build() -> _entries.Stubs:
                            return _entries.build_stubs_uninstalled(SymbolTable(_rt.get_helper_addrs()), tgt)

                        def _commit(built: _entries.Stubs) -> _entries.Stubs:
                            clean_built = clone_clean(built)
                            _entries._STUBS.append(clean_built)  # noqa: SLF001
                            return clean_built

                        run_scratch(_build, _commit)
                    else:
                        built = _entries.build_stubs_uninstalled(SymbolTable(_rt.get_helper_addrs()), tgt)
                        if lay.code_extra_index < (1 << 63):
                            _entries._STUBS.append(built)  # noqa: SLF001
            _WARMED_STUBS = True


@dc.dataclass(frozen=True, slots=True)
class CompileReport:
    """
    Read-only snapshot of an actual HIR compilation (populated only when an explicit `on_compile` instrumentation
    hook is registered; zero overhead otherwise).
    """

    qualname: str
    tier: str
    kind: str
    code_bytes: int
    frameless: bool
    leaves: int
    generic: int
    op_counts: tuple[tuple[str, int], ...]
    unchecked_int_ops: tuple[tuple[str, int], ...]
    graph_text: str

    def count(self, op_name: str) -> int:
        for k, v in self.op_counts:
            if k == op_name:
                return v
        return 0

    def unchecked_count(self, int_op: str | None = None) -> int:
        if int_op is None:
            return sum(v for _, v in self.unchecked_int_ops)
        for k, v in self.unchecked_int_ops:
            if k == int_op:
                return v
        return 0


_BITOP_OPS = frozenset(('lshift', 'rshift', 'and', 'or', 'xor'))
_ARITH_REPROF_OPS = frozenset({
    0, 1, 2, 3, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14, 15, 16, 18, 19, 20, 21, 22, 23, 24, 25, 26,
})


def _collect_leave_sites(
        graph: Graph,
) -> tuple[set[int], set[int], set[int], set[int], set[int]]:
    """
    Where the code can leave for the interpreter, by the instruction the interpreter then goes on from - which is
    how the runtime counts a leave. Two kinds, told apart because what a storm at each asks for differs: a guard
    that nothing took a frame object while Python ran (the answer is the lifter's `observed`), and everything
    else - a typed instruction's guard, a plan under an instruction left as it is (the answer is that instruction
    lifted as itself: `despecialize`).
    """

    frame_guards: set[int] = set()
    site_leaves: set[int] = set()
    int_binary_sites: set[int] = set()
    bitop_int_sites: set[int] = set()
    inline_attr_sites: set[int] = set()
    for block in graph.reachable():
        for op in block.ops:
            if isinstance(op, Release) and op.quiet and not op.observed and op.state is not None:
                site_leaves.add(op.state.instr.resume_offset)

            elif isinstance(op, Release) and not op.check_frame:
                continue

            elif isinstance(op, (GuardNoFrameObject, Release)):
                # (a non-quiet Release's way out is the same question, asked after a finalizer ran)
                frame_guards.add(check.not_none(op.state).instr.offset)

            elif isinstance(op, (BackEdge, CheckBreaker)):
                # Periodic back-edge and post-call eval-breaker checks are never despecializable speculation guards;
                # only frame-object materialization during a pending-locals signal handler warrants `observed=True`.
                if op.state is not None and op.state.pending:
                    frame_guards.add(op.state.instr.offset)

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
                    op.valid_offset > 0 and
                    not op.managed_dict
                ):
                    inline_attr_sites.add(op.state.instr.offset)

        if isinstance(block.term, Leave) and block.term.state is not None:
            if (
                block.term.state.callee is not None or
                block.term.state.instr.opinfo.name in (
                    'POP_JUMP_IF_FALSE',
                    'POP_JUMP_IF_TRUE',
                    'POP_JUMP_IF_NONE',
                    'POP_JUMP_IF_NOT_NONE',
                )
            ):
                site_leaves.add(block.term.state.instr.offset)
        elif isinstance(block.term, ForIter):
            if block.term.state is not None:
                site_leaves.add(block.term.state.instr.offset)
            frame_guards.add(block.term.body_at.offset)
            frame_guards.add(block.term.exhausted_at.offset)

    return frame_guards, site_leaves, int_binary_sites, bitop_int_sites, inline_attr_sites


def _collect_reprofilable_sites(graph: Graph, made: Inputs) -> tuple[int, ...]:
    recv_probe = the(Receivers)
    op_probe = the(OperandTypes)
    callee_probe = the(Callees)

    dynamic_callee_sites: set[int] = (
        set(made.miss_store.offsets(Callees.name)) if made.miss_store is not None else set()
    )
    if made.miss_store is None:
        for blk in graph.reachable():
            for op in blk.ops:
                if (
                    isinstance(op, (GuardIs, GuardType)) and
                    op.state is not None and
                    op.state.callee is None and
                    op.state.instr.opinfo.name in ('CALL', 'CALL_KW')
                ):
                    dynamic_callee_sites.add(op.state.instr.offset)

    reprof: list[int] = []
    for instr in graph.decoded.instrs:
        if instr.offset in graph.despecialized:
            continue

        if (
            instr.offset in dynamic_callee_sites and
            instr.opinfo.name in ('CALL', 'CALL_KW') and
            callee_probe.watches(instr) is not None
        ):
            reprof.append((instr.offset << 2) | 2)
            continue

        if instr.offset in graph.spliced:
            continue

        if recv_probe.watches(instr) is not None:
            reprof.append(instr.offset << 2)

        elif (
            (
                instr.opinfo.name == 'COMPARE_OP' or
                (instr.opinfo.name == 'BINARY_OP' and instr.oparg in _ARITH_REPROF_OPS) or
                instr.opinfo.name in ('STORE_SUBSCR', 'UNARY_INVERT', 'UNARY_NEGATIVE', 'GET_ITER')
            ) and
            op_probe.watches(instr) is not None
        ):
            reprof.append((instr.offset << 2) | 1)

    reprof.sort()
    return tuple(reprof) if reprof else ()


def _pack_code_memory(gen: Generated, *, pool: str = 'optimized') -> tuple[_rt.CodeMemory, int | None, int | None, int]:
    fl_off: int | None = None
    ub_off: int | None = None
    total_sz = len(gen.machine)
    if gen.frameless_machine is not None:
        fl_off = -(-total_sz // 16) * 16
        total_sz = fl_off + len(gen.frameless_machine)
    if gen.unboxed_machine is not None:
        ub_off = -(-total_sz // 16) * 16
        total_sz = ub_off + len(gen.unboxed_machine)
    mem = _rt.CodeMemory(total_sz, pool=pool)
    mem.write(0, gen.machine)
    if fl_off is not None and gen.frameless_machine is not None:
        mem.write(fl_off, gen.frameless_machine)
    if ub_off is not None and gen.unboxed_machine is not None:
        mem.write(ub_off, gen.unboxed_machine)
    mem.make_executable()
    return mem, fl_off, ub_off, total_sz


def _collect_pins(
        graph: Graph,
        deferred_tuples: tuple[tuple[ta.Any, tuple[ta.Any, ...]], ...],
) -> tuple[tuple[ta.Any, ...], tuple[tuple[ta.Any, tuple[ta.Any, ...]], ...]]:
    # Pin every `Const`/`ConstFloat` object embedded by raw address into native code: CPython's `code.replace()` can
    # re-intern `co_consts` in place and drop an earlier float/const object that the code object used to hold.
    # Skip compile-synthesized tuples (`synth_tuples`), which are materialized on the clean heap via `deferred_tuples`.
    synth_tuples = graph.synth_tuples
    seen_pins = {id(p) for p in graph.pins}
    for blk in graph.blocks:
        for op in blk.ops:
            if (
                isinstance(op, (Const, ConstFloat)) and
                id(op.obj) not in seen_pins and
                id(op.obj) not in synth_tuples
            ):
                seen_pins.add(id(op.obj))
                graph.pins.append(op.obj)

    pins: tuple[ta.Any, ...] = tuple(graph.pins) if graph.pins else ()
    if deferred_tuples and not is_scratch_thread():
        pins_list = list(pins)
        for cell, items in deferred_tuples:
            clean_t = tuple(x for x in items)
            if type(cell) is _rt.RawWords:
                cell.write_u64(0, id(clean_t))
            else:
                struct.pack_into('<Q', cell, 0, id(clean_t))
            pins_list.append(cell)
            pins_list.append(clean_t)
        pins = tuple(pins_list)
        deferred_tuples = ()
    return pins, deferred_tuples


def _build_compile_report(
        code: types.CodeType,
        gen: Generated,
        tier: Tier,
        *,
        code_bytes: int,
        frameless: bool,
) -> CompileReport:
    op_counts_d: dict[str, int] = {}
    unchk_d: dict[str, int] = {}
    for blk in gen.graph.reachable():
        for op in blk.ops:
            nm = type(op).__name__
            op_counts_d[nm] = op_counts_d.get(nm, 0) + 1
            if isinstance(op, IntBinary) and not op.checked:
                unchk_d[op.op] = unchk_d.get(op.op, 0) + 1
    return CompileReport(
        qualname=code.co_qualname,
        tier=tier.name,
        kind=tier.kind,
        code_bytes=code_bytes,
        frameless=frameless,
        leaves=gen.leaves,
        generic=gen.generic,
        op_counts=tuple(sorted(op_counts_d.items())),
        unchecked_int_ops=tuple(sorted(unchk_d.items())),
        graph_text=format_graph(gen.graph),
    )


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
) -> CompiledCode:
    """`generate` for the native target, as executable memory and the metadata the runtime keeps with it."""

    tier, spliced, site_plans = made.tier, made.spliced, made.site_plans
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
    )

    frame_guards, site_leaves, int_binary_sites, bitop_int_sites, inline_attr_sites = _collect_leave_sites(gen.graph)
    pool = 'optimized' if tier.speculates else 'transient'
    mem, fl_off, ub_off, code_bytes = _pack_code_memory(gen, pool=pool)
    reprofilable_sites = _collect_reprofilable_sites(gen.graph, made)
    pins, deferred_tuples = _collect_pins(gen.graph, gen.deferred_tuples)

    if report_out is not None:
        report_out.append(_build_compile_report(
            code,
            gen,
            tier,
            code_bytes=code_bytes,
            frameless=fl_off is not None,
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
