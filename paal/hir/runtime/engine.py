"""
The hir engine, as the runtime sees it (paal.engines).

Every compile request of a session is this engine's to serve, and every compile it makes is its own (docs/84). A
function starts in the first tier (runtime.tiers): every instruction as itself, and what its code sees recorded
(profiling). When that code has run a while the runtime asks again, and the function is made in the next tier -
from what was recorded. What happens to it after that is its own history, kept with its code: an instruction
whose typed form keeps failing is lifted as itself the next time, a frame that turns out to be looked at is
treated as one, a body spliced in whose ways out are taken is counted and given up.

What the engine cannot compile, it does not hand to another engine. A function the first tier refuses is the
interpreter's. A function the next tier refuses keeps its first-tier code; one whose optimized code keeps
leaving, past what a recompile can answer, goes back to the first tier for good.
"""
import os
import time
import types
import typing as ta

from ... import _rt
from ...bytecode.codeattrs import code_bytes
from ...bytecode.codeattrs import warm_code_attrs
from ...clean import EMPTY_DICT
from ...clean import clone_clean
from ...clean import clone_clean_metadata
from ...clean import format_exc_clean
from ...compiler import CompiledCode
from ...compiler import CompileFailure
from ...compiler import format_instructions
from ...engines import CompileJob
from ...engines import CompileWorker
from ...runtime import CodeMap
from ...runtime import JitRuntime
from ...symbols import SymbolTable
from ...targets import Target
from ...targets import get_native_target
from ...utils import dataclasses as dc
from ...workers.base import check_compile_cancelled
from ...workers.store import ScopedStore
from ...workers.threads import is_scratch_thread
from ..lifting.errors import HirUnsupportedError
from ..lowering.entrymeta import has_direct_entry
from ..lowering.shaperegistry import UnboxedShapeRegistry
from ..profiling.store import ProfileStore
from ..profiling.store import new_profile_store
from ..profiling.store import recycle_profile_store
from ..profiling.tags import PROBE_CALLEES
from ..profiling.tags import PROBE_EXECUTIONS
from ..profiling.tags import PROBE_OPERAND_TYPES
from ..profiling.tags import PROBE_RECEIVERS
from .profitconfig import DEFAULT_PROFITABILITY_CONFIG
from .profitconfig import DISABLED_PROFITABILITY_CONFIG
from .profitconfig import ProfitabilityConfig
from .profitconfig import check_pre_tier1_profitability
from .profitconfig import default_profitability_config
from .storms import _REPROF_BITS
from .storms import DEFAULT_STORM_POLICY
from .storms import Plan
from .storms import StormPolicy
from .storms import StormReviewer
from .tiers import BY_KIND
from .tiers import ENTRY
from .tiers import TIERS
from .tiers import Tier
from .waitqueues import ScratchCalleeState
from .waitqueues import WaitQueueIndex
from .warmup import ensure_compiling_imported


if ta.TYPE_CHECKING:
    from ...mir.stage import Stage
    from ..lifting.capabilities.inliningstate import InliningConfig
    from ..lowering.inputs import LowerHooks
    from ..profiling.profile import Profile
    from ..profiling.recording import Recording
    from .packaging import CompileReport


def compile_code(*args: ta.Any, **kwargs: ta.Any) -> ta.Any:
    """Lazy forwarding entry point to `paal.hir.runtime.compiling.compile_code`."""

    from .compiling import compile_code as _compile_code  # noqa: PLC0415

    return _compile_code(*args, **kwargs)


##


# the instructions of one function lifted as themselves because a compile said their typed form cannot be made
# (HirUnsupportedError.site), at most: past that the tier refuses the function
MAX_SITES_GIVEN_UP = 16

MAX_ERRORS_KEPT = 16


def _native_keepalive(md: ta.Mapping[str, ta.Any]) -> tuple[ta.Any, ...]:
    """
    Minimal keepalive tuple passed to `_rt.attach_code` (and held in `retired_metadata` after a code object promotes
    or retiers). Pins every object referenced by raw C address from generated native code while allowing superseded
    `md` dicts, `SitePlans`/`CallPlans`, `callee_profiles`, `compile_snaps`, and diagnostics to be reclaimed at once.
    """

    sp = md.get('site_plans')
    sp_keep = sp.keepalive if sp is not None else ()
    items = (
        md.get('pins'),
        md.get('site_words'),
        md.get('body_cells'),
        md.get('deopt_table'),
        md.get('deps'),
        sp_keep,
        md.get('frameless_keepalive'),
        md.get('unboxed_keepalive'),
        md.get('records_into'),
        md.get('profile'),
        md.get('miss_store'),
    )
    return tuple(x for x in items if x)


class HirError(ta.NamedTuple):
    """A compile of this engine's that raised what it should not have."""

    qualname: str
    traceback: str


@dc.dataclass(frozen=True, slots=True)
class _CompilePrep:
    """Prepared compile inputs built before entering the scratch thread."""

    store: ProfileStore = dc.field() | dc.field_options(repr_fn='short')
    miss_store: ProfileStore | None = dc.field() | dc.field_options(repr_fn='short')
    base_made: ta.Any = dc.field() | dc.field_options(repr_fn='short')
    hinted: bool
    hints_snap: ta.Mapping[int, ta.Any] | None = dc.field() | dc.field_options(repr_fn='short')
    pre_snaps: dict[int, bytes] | None = dc.field() | dc.field_options(repr_fn='short')
    began: float


@dc.dataclass(frozen=True, slots=True)
@dc.class_options(default_repr_fn='short')
class _ScratchCompileData:
    """Scratch-heap compile result handed to `_commit_compile_result` on the clean thread."""

    compiled: CompiledCode
    callees: dict[types.CodeType, ProfileStore]
    callee_big_ints: dict[types.CodeType, tuple[int, ...]]
    callee_despecialized: dict[types.CodeType, tuple[int, ...]]
    callee_managed_dict: dict[types.CodeType, tuple[int, ...]]
    callee_splice_rev: dict[types.CodeType, int]
    waited_for: set[types.CodeType]
    report: ta.Any


@dc.dataclass(frozen=True, slots=True)
@dc.class_options(default_repr_fn='short')
class _CleanCompileData:
    """Clean-heap committed compile payload ready for metadata population and code attachment."""

    mem: _rt.CodeMemory
    md: dict[str, ta.Any]
    callees: ta.Mapping[types.CodeType, ProfileStore]
    callee_big_ints: ta.Mapping[types.CodeType, tuple[int, ...]]
    callee_despecialized: ta.Mapping[types.CodeType, tuple[int, ...]]
    callee_managed_dict: ta.Mapping[types.CodeType, tuple[int, ...]]
    callee_splice_rev: ta.Mapping[types.CodeType, int]
    waited_for: tuple[types.CodeType, ...]
    report: ta.Any


def _clone_clean_report(report: CompileReport | None) -> CompileReport | None:
    if report is None:
        return None
    from .packaging import CompileReport as _CompileReport  # noqa: PLC0415

    return _CompileReport(
        qualname=str(clone_clean(report.qualname)),
        tier=str(clone_clean(report.tier)),
        kind=str(clone_clean(report.kind)),
        code_bytes=int(report.code_bytes),
        frameless=bool(report.frameless),
        leaves=int(report.leaves),
        generic=int(report.generic),
        op_counts=tuple((str(clone_clean(k)), int(v)) for k, v in report.op_counts),
        unchecked_int_ops=tuple((str(clone_clean(k)), int(v)) for k, v in report.unchecked_int_ops),
        graph_text=str(clone_clean(report.graph_text)),
        changed_passes=tuple(str(clone_clean(p)) for p in report.changed_passes),
    )


def _commit_compile_result(raw: tuple[str, ta.Any]) -> tuple[str, ta.Any]:
    status, payload = raw
    if status != 'ok':
        a, b = payload
        return status, (a, b)

    data: _ScratchCompileData = payload
    return 'ok', _CleanCompileData(
        mem=data.compiled.mem,
        md=clone_clean_metadata(data.compiled.metadata),
        callees=dict(data.callees) if data.callees else EMPTY_DICT,
        callee_big_ints=(
            {k: tuple(v) for k, v in data.callee_big_ints.items()}
            if data.callee_big_ints else EMPTY_DICT
        ),
        callee_despecialized=(
            {k: tuple(v) for k, v in data.callee_despecialized.items()}
            if data.callee_despecialized else EMPTY_DICT
        ),
        callee_managed_dict=(
            {k: tuple(v) for k, v in data.callee_managed_dict.items()}
            if data.callee_managed_dict else EMPTY_DICT
        ),
        callee_splice_rev=(
            {k: clone_clean(v) for k, v in data.callee_splice_rev.items()}
            if data.callee_splice_rev else EMPTY_DICT
        ),
        waited_for=tuple(data.waited_for) if data.waited_for else (),
        report=_clone_clean_report(data.report),
    )


def _build_recording(plan: Plan, tier: Tier, store: ProfileStore) -> Recording | None:
    from ..profiling.kinds.callees import Callees  # noqa: PLC0415
    from ..profiling.kinds.executions import Executions  # noqa: PLC0415
    from ..profiling.kinds.operand_types import OperandTypes  # noqa: PLC0415
    from ..profiling.kinds.receivers import Receivers  # noqa: PLC0415
    from ..profiling.probes import the  # noqa: PLC0415
    from ..profiling.recording import Recording  # noqa: PLC0415

    probes = () if plan.settled else tier.probes()
    only: dict[str, frozenset[int]] = {}
    if plan.counted:
        # the sites whose executions this compile counts, whatever else its tier records (docs/81)
        probes = (*probes, the(Executions))
        only[Executions.name] = frozenset(plan.counted)

    if plan.reprofile:
        by_probe: dict[str, set[int]] = {}
        for off, pname in plan.reprofile:
            by_probe.setdefault(pname, set()).add(off)

        for probe_cls in (Receivers, OperandTypes, Callees):
            if probe_cls.name in by_probe:
                probe = the(probe_cls)
                if probe not in probes:
                    probes = (*probes, probe)
                only[probe_cls.name] = frozenset(by_probe[probe_cls.name])

    return Recording(probes, store, only) if probes else None


##


DEFAULT_MAX_BYTECODE_BYTES: int = 12288


def _default_max_bytecode_bytes() -> int:
    raw = os.environ.get('PAAL_HIR_MAX_BYTECODE')
    if raw is not None and raw.strip():
        try:
            return max(0, int(raw))
        except ValueError:
            pass
    return DEFAULT_MAX_BYTECODE_BYTES


class HirEngine:
    # its code can be reached with no eval-frame hook (paal.hookless)
    hookless = True

    def __init__(
            self,
            *,
            policy: StormPolicy = DEFAULT_STORM_POLICY,
            max_bytecode_bytes: int | None = None,
            profitability: ProfitabilityConfig | None = None,
    ) -> None:
        super().__init__()

        self._policy = policy
        self._reviewer = StormReviewer(policy)
        self.max_bytecode_bytes: int = (
            max_bytecode_bytes if max_bytecode_bytes is not None else _default_max_bytecode_bytes()
        )
        self.profitability_config: ProfitabilityConfig = (
            profitability if profitability is not None else default_profitability_config()
        )

        # Direct entries and generator resume stubs (docs/80, lowering.entries): on by default for hir.
        self.direct_entries = True
        # A vault preload can supply the compiler up front. Continue running it in self mode without
        # recursively scheduling more compiler work while compiling user code.
        self.self_enqueue = True
        self.memory_model: ta.Literal['strict', 'relaxed'] = 'strict'
        self.compiled = 0  # compiles made from a profile (observability: tests, benches)
        self.by_tier: dict[str, int] = {}  # tier's name -> compiles

        # compiles made from the interpreter's hints ('taken'); those made again from nothing because the code of
        # one had left ('wrong'), or because one could not be made at all ('failed')
        self.hints: dict[str, int] = {}
        self.refused: dict[str, int] = {}  # reason -> how many compiles
        self.errors: list[HirError] = []  # the last compiles that failed as none should

        # Explicit opt-in instrumentation hooks invoked during real compiles (tests / diagnostics).
        self.on_compile: ta.Callable[[types.CodeType, CompileReport], None] | None = None
        self.lower_hooks: LowerHooks | None = None
        self.inlining_config: InliningConfig | None = None

        self._wait_queues: WaitQueueIndex = WaitQueueIndex()
        self._unboxed_shapes: UnboxedShapeRegistry = UnboxedShapeRegistry()
        # Weakly retains Tier-1 `ProfileStore`s of small functions refused at Tier-2 as unprofitable so callers
        # can still splice them even though direct calls run in CPython's interpreter.
        self._retired_profiles: CodeMap[ProfileStore] = CodeMap()

    def set_profitability_enabled(self, enabled: bool) -> ProfitabilityConfig:
        """Toggle HIR profitability gating and return the previous `ProfitabilityConfig`."""

        prev = self.profitability_config
        self.profitability_config = DEFAULT_PROFITABILITY_CONFIG if enabled else DISABLED_PROFITABILITY_CONFIG
        return prev

    @property
    def name(self) -> str:
        return 'hir'

    @property
    def policy(self) -> StormPolicy:
        return self._policy

    @property
    def unboxed_shapes(self) -> UnboxedShapeRegistry:
        return self._unboxed_shapes

    def _make_helpers(self, target: Target) -> SymbolTable:
        return SymbolTable(_rt.get_helper_addrs())

    # Entry point and tier review

    def compile_one(
            self,
            runtime: JitRuntime,
            worker: CompileWorker,
            job: CompileJob,
    ) -> None:
        code = job.code
        prev = runtime.get_compiled_metadata(code)
        if prev is not None and not _rt.get_code_state(code)['has_code']:
            prev = None
        tier = BY_KIND.get(str(prev.get('kind'))) if prev is not None else None
        plan: Plan | None

        if prev is None or tier is None:
            max_bc = runtime.max_bytecode_bytes if runtime.max_bytecode_bytes is not None else self.max_bytecode_bytes
            if max_bc > 0:
                bc_len = len(code_bytes(code))
                if bc_len > max_bc:
                    detail = f'bytecode {bc_len}B exceeds max_bytecode_bytes={max_bc}'
                    worker.run_clean(
                        lambda: self.refused.__setitem__('too_large', self.refused.get('too_large', 0) + 1),
                    )
                    self._cannot(runtime, worker, job, None, Plan(ENTRY), False, 'too_large', detail)
                    return

            prof_cfg = self.profitability_config
            if prof_cfg.enabled and prof_cfg.pre_tier1:
                verdict = check_pre_tier1_profitability(
                    code,
                    prof_cfg,
                    allow_instrumented=worker.run_clean(lambda: runtime.compiles_under_monitoring(code)),
                )
                if not verdict.profitable:
                    worker.run_clean(
                        lambda: self.refused.__setitem__('unprofitable', self.refused.get('unprofitable', 0) + 1),
                    )
                    self._cannot(
                        runtime,
                        worker,
                        job,
                        None,
                        Plan(ENTRY),
                        False,
                        'unprofitable',
                        verdict.detail or verdict.reason,
                    )
                    return
            plan = Plan(ENTRY)  # (nothing of this engine's is attached: the function begins)

        elif not tier.speculates:
            plan, hint_wrong = self._reviewer.review_first_tier(
                code,
                prev,
                tier,
                runtime=runtime,
                left=self._left(code, prev),
            )
            if hint_wrong:
                self.hints['wrong'] = self.hints.get('wrong', 0) + 1

        else:
            # Its code is asked about again. Something to answer in the tier it is in - it keeps leaving, a count
            # has been read - is answered there; else the count it was attached with has run out, and it has run
            # long enough for the next tier, which is made knowing what the function's history says of it.
            plan = self._review(code, prev, runtime=runtime)
            if plan is None and tier.then is not None and not prev.get('settled'):
                plan = Plan(
                    TIERS[tier.then],
                    observed=bool(prev.get('observed')),
                    despecialize=frozenset(prev.get('despecialized', ())),
                    big_ints=frozenset(prev.get('big_int_sites', ())),
                    managed_dict=frozenset(prev.get('managed_dict_sites', ())),
                    storms=prev.get('storms', 0),
                    quiet=frozenset(prev.get('quiet_sites', ())),
                    use_deps=bool(prev.get('use_deps', True)),
                    dep_invalidations=int(prev.get('dep_invalidations', 0)),
                    reprofiles=int(prev.get('reprofiles', 0)),
                )

        if plan is None:
            runtime.engine_compiled_nothing()
            return

        self._compile(runtime, worker, job, prev, plan)

    @staticmethod
    def _left(code: types.CodeType, prev: ta.Mapping[str, ta.Any]) -> bool:
        """Whether the code whose metadata is `prev` has left for the interpreter since it was attached."""

        return _rt.get_code_state(code)['deopts'] - prev.get('deopts_at_compile', 0) > 0

    def _review(
            self,
            code: types.CodeType,
            prev: ta.Mapping[str, ta.Any],
            *,
            runtime: JitRuntime | None = None,
    ) -> Plan | None:
        return self._reviewer.review(code, prev, runtime=runtime)

    # One compile

    def _want_inproc_backend(self) -> bool:
        """Whether this engine compiles MIR through the in-process QBE+ASM backend."""

        return True

    def _scratch_stage(self, runtime: JitRuntime, worker: CompileWorker) -> Stage | None:
        """Optional explicit `mir.stage` override passed to `compile_code` during `_run_scratch_compile`."""

        return None

    def _prepare_compile(
            self,
            runtime: JitRuntime,
            worker: CompileWorker,
            job: CompileJob,
            prev: ta.Mapping[str, ta.Any] | None,
            plan: Plan,
    ) -> _CompilePrep | None:
        code = job.code
        dicts = job.dicts
        tier = plan.tier
        # the code object's profile: made with its first compile, kept with every one after
        store_raw = prev.get('profile') if prev is not None else None
        need_store = not isinstance(store_raw, ProfileStore)
        need_miss = tier.speculates and not plan.settled and not plan.reprofile

        check_compile_cancelled()
        if worker.is_stopping():
            return None
        ensure_compiling_imported(run_clean=worker.run_clean)
        from ..lifting.tracking import SplicedSites  # noqa: PLC0415
        from ..profiling.profile import EmptyProfile  # noqa: PLC0415
        from .compiling import Inputs  # noqa: PLC0415
        from .warmup import warm_compiler  # noqa: PLC0415

        warm_compiler(
            direct_entries=self.direct_entries and tier.speculates,
            run_scratch=worker.run_scratch,
            run_clean=worker.run_clean,
            check_stop=worker.is_stopping,
            include_backend=self._want_inproc_backend(),
        )
        check_compile_cancelled()
        if worker.is_stopping():
            return None

        def _prep_clean() -> tuple[ProfileStore, ProfileStore | None]:
            warm_code_attrs(code)
            st = new_profile_store() if need_store else ta.cast(ProfileStore, store_raw)
            ms = new_profile_store() if need_miss else None
            return st, ms

        store, miss_store = worker.run_clean(_prep_clean)

        recording = _build_recording(plan, tier, store)

        # What the tier takes for granted, it is given; a tier that speculates on nothing is given nothing.
        hinted = False  # the compile is made from the interpreter's hints
        hints_snap: ta.Mapping[int, ta.Any] | None = None
        if not tier.speculates:
            dicts = None
            if tier.hints and plan.hinted and not plan.settled:
                # what the interpreter's own specialization says of the code, there before anything of ours ran
                from ..profiling.hints import take as take_hints  # noqa: PLC0415

                raw_hints = take_hints(code, allow_instrumented=runtime.compiles_under_monitoring(code))
                if raw_hints:
                    hints_snap = raw_hints
                    hinted = True
                    self.hints['taken'] = self.hints.get('taken', 0) + 1

        base_made = Inputs(
            tier=tier,
            profile=EmptyProfile(),
            profiles=None,
            recording=recording,
            dicts=dicts,
            observed=plan.observed,
            despecialize=plan.despecialize | frozenset(off for off, _ in plan.reprofile),
            big_ints=plan.big_ints,
            managed_dict=plan.managed_dict,
            spliced=SplicedSites(plan.quiet),
            use_deps=plan.use_deps,
            miss_store=miss_store,
            unboxed_shapes=self._unboxed_shapes,
            allow_instrumented=runtime.compiles_under_monitoring(code),
            inlining_config=self.inlining_config,
            profitability=self.profitability_config if tier.speculates else None,
        )
        began = time.perf_counter()

        pre_snaps: dict[int, bytes] | None = None
        if tier.speculates and not plan.reprofile and not plan.settled:
            pre_snaps = {}
            for kind_bit, pname in ((0, PROBE_RECEIVERS), (1, PROBE_OPERAND_TYPES), (2, PROBE_CALLEES)):
                for off in store.offsets(pname):
                    raw = store.read_bytes(pname, off)
                    if raw is not None:
                        pre_snaps[(off << 2) | kind_bit] = raw

        return _CompilePrep(
            store=store,
            miss_store=miss_store,
            base_made=base_made,
            hinted=hinted,
            hints_snap=hints_snap,
            pre_snaps=pre_snaps,
            began=began,
        )

    def _run_scratch_compile(
            self,
            runtime: JitRuntime,
            worker: CompileWorker,
            job: CompileJob,
            tier: Tier,
            prep: _CompilePrep,
            burst: ScopedStore,
    ) -> tuple[str, ta.Any]:
        # Keep `s_profile` (`RecordedProfile._answers`), `cur_made`, `callee_state`, and any caught
        # exceptions/tracebacks strictly local to `jit-scratch` so zero scratch objects ever drop to refcount 0
        # on the JIT thread (preventing CPython 3.15t cross-thread freelist contamination).
        code = job.code
        dicts = job.dicts if tier.speculates else None
        is_self = job.is_self
        callee_state = ScratchCalleeState()
        if tier.speculates:
            from ..profiling.reading import RecordedProfile  # noqa: PLC0415

            s_profile: Profile = RecordedProfile(prep.store, resolve_code=runtime.resolve_code)
            cur_made = dc.replace(
                prep.base_made,
                profile=s_profile,
                profiles=callee_state.make_lookup(runtime, code, retired_profiles=self._retired_profiles),
                callee_stores=callee_state.callee_miss,
            )

        elif prep.hints_snap is not None:
            from ..profiling.hints import InterpreterHints  # noqa: PLC0415

            s_profile = InterpreterHints(prep.hints_snap)
            cur_made = dc.replace(prep.base_made, profile=s_profile)

        else:
            s_profile = prep.base_made.profile
            cur_made = prep.base_made

        try:
            enable_self = runtime.self_accel and is_scratch_thread()
            if enable_self:
                _rt.set_thread_self_accel(True, enqueue=self.self_enqueue and not is_self)
                _rt.set_thread_disabled(False)
            stage = self._scratch_stage(runtime, worker)
            if stage is None:
                stage = worker.stage
            if stage is None:
                from ...mir.backend import InsMemoCache  # noqa: PLC0415

                ins_memos: InsMemoCache | None = burst[InsMemoCache]
            else:
                ins_memos = None
            try:
                from .compiling import plan_sites  # noqa: PLC0415

                helpers = self._make_helpers(get_native_target())
                while True:
                    if tier.speculates:
                        cur_made = dc.replace(
                            cur_made,
                            site_plans=plan_sites(
                                code,
                                s_profile,
                                # (the one pair of dicts the runtime found the code running with, if it found one)
                                global_dicts=(id(dicts[0]), id(dicts[1])) if dicts is not None else None,
                                despecialize=cur_made.despecialize,
                                allow_instrumented=cur_made.allow_instrumented,
                            ),
                        )

                    try:
                        rep_out: list[CompileReport] | None = [] if self.on_compile is not None else None
                        out = compile_code(
                            code,
                            cur_made,
                            direct_entries=self.direct_entries and tier.speculates,
                            strict_heap=(self.memory_model == 'strict'),
                            check_stop=worker.is_stopping,
                            report_out=rep_out,
                            helpers=helpers,
                            hooks=self.lower_hooks,
                            stage=stage,
                            ins_memos=ins_memos,
                            diagnostics=runtime.diagnostics,
                        )
                        s_report = rep_out[0] if rep_out else None
                        return 'ok', _ScratchCompileData(
                            compiled=out,
                            callees=callee_state.callees,
                            callee_big_ints=callee_state.callee_big,
                            callee_despecialized=callee_state.callee_despec,
                            callee_managed_dict=callee_state.callee_md,
                            callee_splice_rev=callee_state.callee_rev,
                            waited_for=callee_state.waited,
                            report=s_report,
                        )

                    except HirUnsupportedError as e:
                        # one instruction whose typed form cannot be made: compiled again with it lifted as itself
                        given_up = cur_made.despecialize
                        if e.site is None or e.site in given_up or len(given_up) >= MAX_SITES_GIVEN_UP:
                            return 'unsupported', (e.reason, e.detail)
                        cur_made = dc.replace(cur_made, despecialize=frozenset(given_up) | {e.site})
            finally:
                if enable_self:
                    _rt.set_thread_disabled(True)
                    _rt.set_thread_self_accel(False)
        except MemoryError:
            raise
        except Exception as e:  # noqa: BLE001
            if runtime.raise_on_error:
                raise
            return 'error', (type(e).__name__, format_exc_clean(e))

    def _compile(
            self,
            runtime: JitRuntime,
            worker: CompileWorker,
            job: CompileJob,
            prev: ta.Mapping[str, ta.Any] | None,
            plan: Plan,
    ) -> None:
        code = job.code
        tier = plan.tier
        prep = self._prepare_compile(runtime, worker, job, prev, plan)
        if prep is None:
            return
        eff_job = job if tier.speculates else job._replace(dicts=None)

        def _commit_and_finish(raw: tuple[str, ta.Any]) -> tuple[str, ta.Any]:
            st, pl = _commit_compile_result(raw)
            if st == 'unsupported':
                u_reason, u_detail = pl
                if u_reason != 'shutdown':
                    self.refused[u_reason] = self.refused.get(u_reason, 0) + 1
                return st, (u_reason, u_detail)
            if st == 'error':
                exc_name, tb_str = pl
                reason = f'error: {exc_name}'
                self.refused[reason] = self.refused.get(reason, 0) + 1
                self.errors.append(HirError(code.co_qualname, str(tb_str)))
                del self.errors[:-MAX_ERRORS_KEPT]
                return st, (exc_name, tb_str)

            clean: _CleanCompileData = pl
            self._populate_compile_md(code, clean.md, prev, plan, prep, clean)
            self.by_tier[tier.name] = self.by_tier.get(tier.name, 0) + 1
            if tier.speculates:
                self.compiled += 1

            runtime.engine_compiled(code, clean.md, optimizing=tier.speculates, is_self=job.is_self)
            hook = self.on_compile
            if hook is not None and clean.report is not None:
                hook(code, clean.report)

            again = self._compute_reenter_again(clean.md, plan, tier, clean.waited_for)
            self._attach_compiled_code(code, clean.mem, clean.md, prev, plan, tier, again, runtime)
            if not tier.speculates:
                return 'ok', (False, [])
            return 'ok', self._update_wait_queues(code, clean.md, prev, plan, tier, clean, runtime)

        status, payload = worker.run_scratch_scoped(
            lambda burst: self._run_scratch_compile(runtime, worker, eff_job, tier, prep, burst),
            commit=_commit_and_finish,
        )
        if status == 'unsupported':
            u_reason, u_detail = payload
            if u_reason == 'shutdown':
                return
            self._cannot(runtime, worker, eff_job, prev, plan, prep.hinted, u_reason, u_detail)
            return

        if status == 'error':
            _exc_name, tb_str = payload
            self._cannot(
                runtime,
                worker,
                eff_job,
                prev,
                plan,
                prep.hinted,
                'internal_error',
                tb_str,
            )
            return

        wake_self, to_wake = payload
        if wake_self:
            _rt.request_tier_up(code)

        for caller in to_wake:
            if caller is not code:
                _rt.request_tier_up(caller)

    @staticmethod
    def _populate_compile_md(
            code: types.CodeType,
            md: dict[str, ta.Any],
            prev: ta.Mapping[str, ta.Any] | None,
            plan: Plan,
            prep: _CompilePrep,
            clean: _CleanCompileData,
    ) -> None:
        md['profile'] = prep.store
        md['miss_store'] = prep.miss_store
        md['callee_profiles'] = clean.callees
        md['callee_big_ints'] = clean.callee_big_ints
        md['callee_despecialized'] = clean.callee_despecialized
        md['callee_managed_dict'] = clean.callee_managed_dict
        md['callee_splice_rev'] = clean.callee_splice_rev
        md['retiers'] = plan.retiers
        md['storms'] = plan.storms
        md['settled'] = plan.settled
        md['use_deps'] = plan.use_deps
        md['dep_invalidations'] = plan.dep_invalidations
        md['reprofile_sites'] = (
            tuple((clone_clean(off), pn) for off, pn in plan.reprofile)
            if plan.reprofile else ()
        )
        md['reprofiles'] = plan.reprofiles
        md['instant_reprofiles'] = plan.instant_reprofiles
        prev_opt = int(prev.get('opt_compiles', 0)) if prev is not None else 0
        md['opt_compiles'] = prev_opt + 1 if plan.tier.speculates else prev_opt
        md['reprofile_snap'] = (
            clone_clean(tuple(
                (off, pn, tuple(old) if old is not None else None)
                for off, pn, old in plan.reprofile_snap
            ))
            if plan.reprofile_snap else ()
        )
        md['reprofile_int_sites'] = (
            tuple(sorted(prev.get('int_binary_sites', ())))
            if plan.reprofile and prev is not None else ()
        )
        md['reprofile_attr_sites'] = (
            tuple(sorted(prev.get('inline_attr_sites', ())))
            if plan.reprofile and prev is not None else ()
        )
        md['hints'] = clone_clean(dict(prep.hints_snap)) if prep.hints_snap is not None else None

        if prep.miss_store is not None and not prep.miss_store.has_entries:
            md['miss_store'] = None
            recycle_profile_store(prep.miss_store)

        md['compile_seconds'] = time.perf_counter() - prep.began
        if prep.pre_snaps is not None:
            snaps_flat: list[int | bytes] = []
            for entry in md.get('reprofilable_sites', ()):
                skey = (
                    entry
                    if isinstance(entry, int) else
                    (entry[0] << 2) | _REPROF_BITS.get(entry[1], 0)
                )
                if skey in prep.pre_snaps:
                    snaps_flat.append((skey + 1) - 1 if skey > 256 else skey)
                    snaps_flat.append(bytes(bytearray(prep.pre_snaps[skey])))
            if snaps_flat:
                # Flat `(int, bytes, ...)` tuple is untracked by CPython's GC (zero `dict_traverse` overhead).
                md['compile_snaps'] = tuple(snaps_flat)

        landed = _rt.get_code_state(code)
        if plan.keep_deopt_base and prev is not None and 'deopts_at_compile' in prev:
            md['deopts_at_compile'] = prev['deopts_at_compile']
            prev_deopt_sites = prev.get('deopt_sites_at_compile', EMPTY_DICT)
            md['deopt_sites_at_compile'] = dict(prev_deopt_sites) if prev_deopt_sites else EMPTY_DICT
            md['native_calls_at_compile'] = prev.get('native_calls_at_compile', landed['native_calls'])
        else:
            md['deopts_at_compile'] = landed['deopts']
            landed_deopt_sites = landed['deopt_sites']
            md['deopt_sites_at_compile'] = dict(landed_deopt_sites) if landed_deopt_sites else EMPTY_DICT
            md['native_calls_at_compile'] = landed['native_calls']

        # (a count is the code object's, and goes on from one compile to the next: this code's runs are what
        # the count gains from here)
        counted_sites = md.get('counted_sites', ())
        md['counts_at_compile'] = (
            {site: (prep.store.read(PROBE_EXECUTIONS, site) or (0,))[0] for site in counted_sites}
            if counted_sites else EMPTY_DICT
        )

    def _compute_reenter_again(
            self,
            md: ta.Mapping[str, ta.Any],
            plan: Plan,
            tier: Tier,
            waited_for: ta.Sequence[types.CodeType],
    ) -> int:
        # When the runtime asks about the function again, by entries of this code (0: only if it keeps leaving).
        p = self._policy
        if md.get('counted_sites'):
            return p.count_for  # (code made to count: read, and made again without, after this many calls of it)
        if md.get('reprofile_sites'):
            return p.reprofile_for  # (code re-profiling Receivers sites in-tier before upgrading to PIC)
        if md.get('held_back') and plan.retiers < p.max_retiers and not waited_for:
            # Fallback timer only when held_back has no tracked waited_for callees; otherwise `_waiting` wakes
            # this caller event-drivenly the instant any waited callee finishes optimizing (avoiding redundant
            # timer-driven recompiles and immediately unlocking direct/frameless/generator fast entries).
            return p.retier_after
        if plan.settled or tier.then is None:
            return 0
        if md.get('has_loop') and tier.promote_after > 4:
            # Looped functions gather many loop-body samples per call, while 4 calls keep outer branches
            # below `_COLD_BRANCH_MIN` so non-loop branches are not prematurely pruned.
            return 4
        return tier.promote_after

    def _attach_compiled_code(
            self,
            code: types.CodeType,
            compiled_mem: _rt.CodeMemory,
            md: dict[str, ta.Any],
            prev: ta.Mapping[str, ta.Any] | None,
            plan: Plan,
            tier: Tier,
            again: int,
            runtime: JitRuntime,
    ) -> None:
        # The direct entry (lowering.entries: one for the process) is made this code's too, once the code is
        # attached - where the code is one it can enter. Not for code whose calls are being counted toward another
        # compile - a direct call is not counted - nor for code made to run with its events watched.
        watched = runtime.runs_under_monitoring(code)
        deps_obj = md.get('deps')
        dep_addr = deps_obj.addr if deps_obj is not None and deps_obj.has_deps else 0
        deopt_bytes = int(md.get('deopt_table_bytes', 0))
        _rt.attach_code(code, compiled_mem, 0, _native_keepalive(md), again, watched, dep_addr, deopt_bytes)

        if not (plan.keep_deopt_base and prev is not None and 'deopts_at_compile' in prev):
            # Re-stamp deopt baseline AFTER attach_code so in-flight deopts from the retired version do not count
            # against the freshly attached code.
            attached = _rt.get_code_state(code)
            md['deopts_at_compile'] = attached['deopts']
            attached_deopt_sites = attached['deopt_sites']
            md['deopt_sites_at_compile'] = dict(attached_deopt_sites) if attached_deopt_sites else EMPTY_DICT
            md['native_calls_at_compile'] = attached['native_calls']

        from ..lowering.entries import stubs  # noqa: PLC0415

        if self.direct_entries and tier.speculates and not again and not watched:
            if has_direct_entry(code):
                tgt = get_native_target()
                _rt.set_direct_entry(code, stubs(self._make_helpers(tgt), tgt).known)
            if (fl_off := md.get('frameless_offset')) is not None:
                _rt.set_frameless_entry(code, compiled_mem.addr + fl_off)
            if (ub_off := md.get('unboxed_offset')) is not None and (ub_sig := md.get('unboxed_sig')):
                self._unboxed_shapes.register(code, _rt.code_state_addr(code), ub_sig, md.get('unboxed_ret_shape'))
                _rt.set_unboxed_entry(code, compiled_mem.addr + ub_off, ub_sig)
            else:
                self._unboxed_shapes.register(code, _rt.code_state_addr(code), 0, None)
        else:
            self._unboxed_shapes.register(code, _rt.code_state_addr(code), 0, None)

    def _update_wait_queues(
            self,
            code: types.CodeType,
            md: dict[str, ta.Any],
            prev: ta.Mapping[str, ta.Any] | None,
            plan: Plan,
            tier: Tier,
            clean: _CleanCompileData,
            runtime: JitRuntime,
    ) -> tuple[bool, list[types.CodeType]]:
        return self._wait_queues.update_after_compile(
            code,
            md,
            prev,
            plan,
            tier,
            max_retiers=self._policy.max_retiers,
            callees=clean.callees,
            callee_splice_rev=clean.callee_splice_rev,
            waited_for=clean.waited_for,
            get_metadata=runtime.get_compiled_metadata,
        )

    def _cannot(
            self,
            runtime: JitRuntime,
            worker: CompileWorker,
            job: CompileJob,
            prev: ta.Mapping[str, ta.Any] | None,
            plan: Plan,
            hinted: bool,
            reason: str,
            detail: str,
    ) -> None:
        """A compile could not be made: where the function goes."""

        if hinted:
            # It was made from the interpreter's hints: the same compile from nothing, before the function loses
            # anything for a guess. (A hint makes typed code, and typed code can ask of the back end what the
            # plain code does not: seventy locals held as machine numbers round one loop are more values across
            # an edge than its parallel move takes - docs/84.)
            self.hints['failed'] = self.hints.get('failed', 0) + 1
            self._compile(runtime, worker, job, prev, dc.replace(plan, hinted=False))
            return

        if reason == 'unprofitable':
            # Detach `hir_first` (or any prior code) so unprofitable functions run directly in CPython 3.15's
            # adaptive interpreter instead of staying stuck on profiling Tier-1 code; retain small ProfileStores
            # weakly so hot callers can still splice them.
            code_u = job.code
            prof_store = prev.get('profile') if prev is not None else None
            retain_max = self.profitability_config.retain_profile_max_bytecode

            def _commit_unprofitable() -> None:
                if (
                    isinstance(prof_store, ProfileStore) and
                    retain_max > 0 and
                    len(code_bytes(code_u)) <= retain_max
                ):
                    self._retired_profiles[code_u] = prof_store
                failure = CompileFailure(
                    reason='unprofitable',
                    detail=str(detail),
                    instructions=format_instructions(code_u),
                )
                runtime.engine_failed(code_u, failure, keep_code=False, is_self=job.is_self)

            worker.run_clean(_commit_unprofitable)
            return

        was = BY_KIND.get(str(prev.get('kind'))) if prev is not None else None
        if plan.tier.speculates and was is not None and was.speculates:
            # optimized code that could not be made again: back to the first tier, for good
            self._compile(
                runtime,
                worker,
                job,
                prev,
                Plan(ENTRY, settled=True, observed=plan.observed, storms=plan.storms),
            )
            return

        code = job.code

        def _commit_failure() -> None:
            failure = CompileFailure(reason=str(reason), detail=str(detail), instructions=format_instructions(code))
            # this engine's code is attached and still right - the first tier's, which goes on running: kept. With
            # nothing attached the function is the interpreter's from here on.
            runtime.engine_failed(code, failure, keep_code=was is not None, is_self=job.is_self)

        worker.run_clean(_commit_failure)
