"""
Relocatable artifact compilation, materialization, and profile persistence (`RelocPersister`).

Encapsulates single-pass relocatable compile + commit, dual-pass metadata persistence, and symbolic profile
serialization for `CachingHirEngine` with narrow explicit dependencies and no back-reference to the engine.
"""
import threading
import time
import types
import typing as ta

from ... import _rt
from ...clean import EMPTY_DICT
from ...clean import clone_clean
from ...clean import clone_clean_metadata
from ...clean import format_exc_clean
from ...engines import CompileJob
from ...engines import CompileWorker
from ...runtime import JitRuntime
from ...targets import Target
from ...utils import dataclasses as dc
from ...workers.store import ScopedStore
from ...workers.threads import is_scratch_thread
from ..lowering.shaperegistry import UnboxedShapeRegistry
from ..profiling.store import ProfileStore
from ..runtime.storms import Plan
from ..runtime.waitqueues import ScratchCalleeState
from .config import CacheConfig
from .config import CacheStats
from .keys import code_key_hex
from .loader import LiveHelpersCache
from .loader import LoadError
from .loader import materialize_artifact
from .routing import VaultRouter
from .stubs_cache import ensure_cached_entry_stubs


if ta.TYPE_CHECKING:
    from ..lifting.capabilities.inliningstate import InliningConfig
    from ..runtime.profitconfig import ProfitabilityConfig


##


@dc.dataclass(frozen=True, slots=True)
class RelocCompileOptions:
    """Per-compile engine flags handed to `RelocPersister` (avoids any back-reference to `CachingHirEngine`)."""

    target: Target = dc.field() | dc.field_options(repr_fn='short')
    direct_entries: bool
    memory_model: ta.Literal['strict', 'relaxed']
    self_enqueue: bool
    inlining_config: InliningConfig | None = dc.field(default=None) | dc.field_options(repr_fn='short')
    profitability: ProfitabilityConfig | None = dc.field(default=None) | dc.field_options(repr_fn='short')


@dc.dataclass(frozen=True, slots=True)
@dc.class_options(default_repr_fn='short')
class _ScratchRelocData:
    """Scratch-thread output from single-pass relocatable compilation."""

    artifact: ta.Any
    site_plans: ta.Any
    callees: dict[types.CodeType, ProfileStore]
    callee_big_ints: dict[types.CodeType, tuple[int, ...]]
    callee_despecialized: dict[types.CodeType, tuple[int, ...]]
    callee_managed_dict: dict[types.CodeType, tuple[int, ...]]
    callee_splice_rev: dict[types.CodeType, int]
    waited_for: set[types.CodeType]


@dc.dataclass(frozen=True, slots=True)
class CleanRelocData:
    """Clean-heap committed payload for single-pass relocatable compilation."""

    mem: _rt.CodeMemory = dc.field() | dc.field_options(repr_fn='short')
    md: dict[str, ta.Any] = dc.field() | dc.field_options(repr_fn='short')
    site_plans: ta.Any = dc.field() | dc.field_options(repr_fn='short')
    callees: ta.Mapping[types.CodeType, ProfileStore] = dc.field() | dc.field_options(repr_fn='short')
    callee_big_ints: ta.Mapping[types.CodeType, tuple[int, ...]] = dc.field() | dc.field_options(repr_fn='short')
    callee_despecialized: ta.Mapping[types.CodeType, tuple[int, ...]] = dc.field() | dc.field_options(repr_fn='short')
    callee_managed_dict: ta.Mapping[types.CodeType, tuple[int, ...]] = dc.field() | dc.field_options(repr_fn='short')
    callee_splice_rev: ta.Mapping[types.CodeType, int] = dc.field() | dc.field_options(repr_fn='short')
    waited_for: tuple[types.CodeType, ...] = dc.field() | dc.field_options(repr_fn='short')
    elapsed: float
    saved_ok: bool
    save_dt: float


class RelocPersister:
    """Owns single-pass relocatable compilation, dual-pass metadata persistence, and profile serialization."""

    def __init__(
            self,
            *,
            config: CacheConfig,
            router: VaultRouter,
            helpers_cache: LiveHelpersCache,
            unboxed_shapes: UnboxedShapeRegistry,
            stats: CacheStats,
            stats_lock: threading.Lock,
            cache_errors: list[tuple[str, str]],
            worker_pool: ta.Any,
    ) -> None:
        super().__init__()

        self._config = config
        self._router = router
        self._helpers_cache = helpers_cache
        self._unboxed_shapes = unboxed_shapes
        self._stats = stats
        self._stats_lock = stats_lock
        self._cache_errors = cache_errors
        self._worker_pool = worker_pool

    def _record_uncacheable(self, reason: str) -> None:
        with self._stats_lock:
            self._stats.uncacheable += 1
            self._stats.uncacheable_reasons[reason] = self._stats.uncacheable_reasons.get(reason, 0) + 1

    def _record_load_failure(self, reason: str) -> None:
        with self._stats_lock:
            self._stats.load_failures += 1
            self._stats.load_failure_reasons[reason] = self._stats.load_failure_reasons.get(reason, 0) + 1

    def _run_reloc_scratch_compile(
            self,
            runtime: JitRuntime,
            job: CompileJob,
            plan: Plan,
            store: ProfileStore,
            spliced: ta.Any,
            options: RelocCompileOptions,
            burst: ScopedStore,
    ) -> tuple[str, ta.Any]:
        from ..profiling.reading import RecordedProfile  # noqa: PLC0415
        from ..runtime.compiling import Inputs  # noqa: PLC0415
        from ..runtime.compiling import plan_sites  # noqa: PLC0415
        from .reloc import compile_relocatable  # noqa: PLC0415
        from .reloccommon import UncacheableError  # noqa: PLC0415

        code = job.code
        dicts = job.dicts
        is_self = job.is_self
        s_profile = RecordedProfile(store, resolve_code=runtime.resolve_code)
        callee_state = ScratchCalleeState()

        if self._worker_pool is None:
            from ...mir.backend import InsMemoCache  # noqa: PLC0415

            ins_memos: InsMemoCache | None = burst[InsMemoCache]
        else:
            ins_memos = None

        enable_self = runtime.self_accel and is_scratch_thread()
        try:
            if enable_self:
                _rt.set_thread_self_accel(True, enqueue=options.self_enqueue and not is_self)
                _rt.set_thread_disabled(False)
            try:
                s_site_plans = plan_sites(
                    code,
                    s_profile,
                    global_dicts=(id(dicts[0]), id(dicts[1])) if dicts is not None else None,
                    despecialize=plan.despecialize,
                )
                made = Inputs(
                    tier=plan.tier,
                    profile=s_profile,
                    profiles=callee_state.make_lookup(runtime, code, skip_unexecuted_first_tier=False),
                    recording=None,
                    dicts=dicts,
                    site_plans=s_site_plans,
                    observed=plan.observed,
                    despecialize=plan.despecialize,
                    big_ints=plan.big_ints,
                    managed_dict=plan.managed_dict,
                    spliced=spliced,
                    use_deps=plan.use_deps,
                    unboxed_shapes=self._unboxed_shapes,
                    inlining_config=options.inlining_config,
                    profitability=options.profitability,
                )
                artifact = compile_relocatable(
                    code,
                    made,
                    target=options.target if self._config.target_cpu_caps is not None else None,
                    direct_entries=options.direct_entries,
                    memory_model=options.memory_model,
                    settled=plan.settled,
                    use_deps=plan.use_deps,
                    reloc_worker=self._worker_pool,
                    cache_store=self._router,
                    read_only=self._config.read_only,
                    ins_memos=ins_memos,
                )
                if self._config.epoch is not None:
                    artifact = dc.replace(artifact, epoch=self._config.epoch)

                return 'ok', _ScratchRelocData(
                    artifact=artifact,
                    site_plans=s_site_plans,
                    callees=callee_state.callees,
                    callee_big_ints=callee_state.callee_big,
                    callee_despecialized=callee_state.callee_despec,
                    callee_managed_dict=callee_state.callee_md,
                    callee_splice_rev=callee_state.callee_rev,
                    waited_for=callee_state.waited,
                )
            finally:
                if enable_self:
                    _rt.set_thread_disabled(True)
                    _rt.set_thread_self_accel(False)

        except UncacheableError as e:
            return 'uncacheable', e.reason
        except Exception as e:  # noqa: BLE001
            from ...hir.lifting.errors import HirUnsupportedError  # noqa: PLC0415

            if isinstance(e, HirUnsupportedError):
                return 'unsupported', None
            return 'internal', (type(e).__name__, format_exc_clean(e))

    def _commit_reloc_result(
            self,
            raw: tuple[str, ta.Any],
            code: types.CodeType,
            dicts: tuple[dict, dict] | None,
            store: ProfileStore,
            t0: float,
            options: RelocCompileOptions,
            *,
            runtime: JitRuntime | None = None,
            is_self: bool = False,
    ) -> tuple[str, ta.Any]:
        status, payload = raw
        if status != 'ok':
            if status == 'internal':
                en, tb = payload
                return status, (en, tb)
            return status, payload

        data: _ScratchRelocData = payload
        enable_self_mat = runtime is not None and runtime.self_accel and _rt.is_thread_disabled()
        if enable_self_mat:
            _rt.set_thread_self_accel(True, enqueue=options.self_enqueue and not is_self)
            _rt.set_thread_disabled(False)
        try:
            loaded = materialize_artifact(
                data.artifact,
                code,
                own_globals=dicts[0] if dicts is not None else None,
                own_builtins=dicts[1] if dicts is not None else None,
                direct_entries=options.direct_entries,
                memory_model=options.memory_model,
                target=options.target,
                profile_store=store,
                verify_epoch=(self._config.epoch is None),
                cache_store=self._router,
                read_only=self._config.read_only,
                helpers_cache=self._helpers_cache,
                worker=self._worker_pool,
            )
        except LoadError as e:
            return 'load_error', str(e).split(':', 1)[0]
        finally:
            if enable_self_mat:
                _rt.set_thread_disabled(True)
                _rt.set_thread_self_accel(False)

        elapsed_local = time.perf_counter() - t0
        saved_ok = False
        save_dt = 0.0
        target_store, prov = self._router.store_for_code(code, dicts, for_write=True)
        should_save = (
            target_store is not None and
            not target_store.read_only and
            elapsed_local >= self._config.min_compile_seconds
        )
        if should_save and target_store is not None and data.artifact.hir_meta.held_back:
            existing = target_store.load_variants(data.artifact.code_digest.hex())
            if any(v.variant == data.artifact.variant and not v.hir_meta.held_back for v in existing):
                should_save = False
        if should_save and target_store is not None:
            ts = time.perf_counter()
            target_store.save_artifact(
                data.artifact,
                source_relpath=prov.relpath,
                source_mtime_ns=prov.mtime_ns,
                source_size=prov.size,
            )
            save_dt = time.perf_counter() - ts
            saved_ok = True

        return 'ok', CleanRelocData(
            mem=loaded.mem,
            md=clone_clean_metadata(loaded.metadata),
            site_plans=clone_clean(data.site_plans),
            callees=dict(data.callees) if data.callees else EMPTY_DICT,
            callee_big_ints=(
                {k: clone_clean(v) for k, v in data.callee_big_ints.items()}
                if data.callee_big_ints else EMPTY_DICT
            ),
            callee_despecialized=(
                {k: clone_clean(v) for k, v in data.callee_despecialized.items()}
                if data.callee_despecialized else EMPTY_DICT
            ),
            callee_managed_dict=(
                {k: clone_clean(v) for k, v in data.callee_managed_dict.items()}
                if data.callee_managed_dict else EMPTY_DICT
            ),
            callee_splice_rev=(
                {k: clone_clean(v) for k, v in data.callee_splice_rev.items()}
                if data.callee_splice_rev else EMPTY_DICT
            ),
            waited_for=tuple(data.waited_for) if data.waited_for else (),
            elapsed=elapsed_local,
            saved_ok=saved_ok,
            save_dt=save_dt,
        )

    def compile_and_cache_single_pass(
            self,
            runtime: JitRuntime,
            worker: CompileWorker,
            job: CompileJob,
            prev: ta.Mapping[str, ta.Any] | None,
            plan: Plan,
            options: RelocCompileOptions,
            *,
            ensure_compiler: ta.Callable[[], None],
            on_finish_clean: ta.Callable[[CleanRelocData], tuple[bool, list[types.CodeType]]],
    ) -> bool:
        """
        Single-pass relocatable compile: runs QBE ONCE, persists the `CachedArtifact` to disk, materializes it
        directly into `_rt.CodeMemory`, and attaches it to `code`. Returns `False` on any `UncacheableError` or
        `LoadError` so the caller can fall back cleanly to standard `HirEngine._compile`.
        """

        code = job.code
        dicts = job.dicts
        is_self = job.is_self
        store_raw = prev.get('profile') if prev is not None else None
        need_store = not isinstance(store_raw, ProfileStore)

        from ...bytecode.codeattrs import warm_code_attrs  # noqa: PLC0415
        from ..lifting.tracking import SplicedSites  # noqa: PLC0415

        t0 = time.perf_counter()
        ensure_compiler()

        need_warm_readers = self._router.needs_warm_readers()

        def _prep_clean() -> ProfileStore:
            warm_code_attrs(code)
            if need_warm_readers:
                self._router.warm_readers()
            return ProfileStore() if need_store else ta.cast(ProfileStore, store_raw)

        store: ProfileStore = worker.run_clean(_prep_clean)
        if options.direct_entries:
            ensure_cached_entry_stubs(
                self._router,
                target=options.target,
                read_only=self._config.read_only,
                run_scratch=worker.run_scratch,
                run_clean=worker.run_clean,
                worker=self._worker_pool,
            )

        spliced = SplicedSites(plan.quiet)
        if self._worker_pool is not None:
            self._worker_pool.set_run_clean(runtime.run_on_clean_runner)

        def _commit_and_finish_reloc(raw: tuple[str, ta.Any]) -> tuple[str, ta.Any]:
            st, pl = self._commit_reloc_result(
                raw, code, dicts, store, t0, options, runtime=runtime, is_self=is_self,
            )
            if st == 'internal':
                exc_name, tb_str = pl
                self._record_uncacheable(f'internal:{exc_name}')
                if len(self._cache_errors) < 16:
                    self._cache_errors.append((code.co_qualname, str(tb_str)))
                return st, None
            if st != 'ok':
                return st, pl
            clean: CleanRelocData = pl
            if clean.saved_ok:
                with self._stats_lock:
                    self._stats.saved += 1
                    self._stats.save_seconds += clean.save_dt
                if self._config.use_profiles:
                    self.save_profile_on_clean(code, store, dicts, runtime)
            wake_self, to_wake = on_finish_clean(clean)
            return 'ok', (wake_self, to_wake)

        status, payload = worker.run_scratch_scoped(
            lambda burst: self._run_reloc_scratch_compile(runtime, job, plan, store, spliced, options, burst),
            commit=_commit_and_finish_reloc,
        )
        if status == 'uncacheable':
            self._record_uncacheable(payload)
            return False
        if status == 'load_error':
            self._record_load_failure(f'self_load:{payload}')
            return False
        if status in ('unsupported', 'internal'):
            return False

        wake_self, to_wake = payload
        if wake_self:
            _rt.request_tier_up(code)

        for caller in to_wake:
            if caller is not code:
                _rt.request_tier_up(caller)

        return True

    def persist_from_metadata(
            self,
            runtime: JitRuntime,
            worker: CompileWorker,
            job: CompileJob,
            md: ta.Mapping[str, ta.Any],
            options: RelocCompileOptions,
            *,
            ensure_compiler: ta.Callable[[], None],
    ) -> None:
        if md.get('counted_sites') or md.get('reprofile_sites'):
            return
        code = job.code
        dicts = job.dicts
        is_self = job.is_self
        ensure_compiler()
        worker.run_clean(self._router.warm_readers)
        target_store, prov = worker.run_clean(lambda: self._router.store_for_code(code, dicts, for_write=True))
        if target_store is None or target_store.read_only:
            return
        t0 = time.perf_counter()
        epoch_override = self._config.epoch
        if self._worker_pool is not None:
            self._worker_pool.set_run_clean(runtime.run_on_clean_runner)

        def _persist_on_scratch(burst: ScopedStore) -> tuple[str, ta.Any]:
            from ..runtime.compiling import made_from  # noqa: PLC0415
            from .reloc import compile_relocatable  # noqa: PLC0415
            from .reloccommon import UncacheableError  # noqa: PLC0415

            if self._worker_pool is None:
                from ...mir.backend import InsMemoCache  # noqa: PLC0415

                ins_memos: InsMemoCache | None = burst[InsMemoCache]
            else:
                ins_memos = None

            enable_self = runtime.self_accel and is_scratch_thread()
            try:
                if enable_self:
                    _rt.set_thread_self_accel(True, enqueue=options.self_enqueue and not is_self)
                    _rt.set_thread_disabled(False)
                try:
                    made = made_from(
                        md,
                        dicts=dicts,
                        resolve_code=runtime.resolve_code,
                        unboxed_shapes=self._unboxed_shapes,
                    )
                    if options.inlining_config is not None:
                        made = dc.replace(made, inlining_config=options.inlining_config)
                    if made.recording is not None:
                        return 'skip', ''
                    artifact = compile_relocatable(
                        code,
                        made,
                        target=options.target if self._config.target_cpu_caps is not None else None,
                        direct_entries=options.direct_entries,
                        memory_model=options.memory_model,
                        settled=bool(md.get('settled', True)),
                        use_deps=bool(md.get('use_deps', True)),
                        reloc_worker=self._worker_pool,
                        cache_store=self._router,
                        read_only=self._config.read_only,
                        ins_memos=ins_memos,
                    )
                    if epoch_override is not None:
                        artifact = dc.replace(artifact, epoch=epoch_override)
                    return 'ok', artifact
                finally:
                    if enable_self:
                        _rt.set_thread_disabled(True)
                        _rt.set_thread_self_accel(False)
            except UncacheableError as e:
                return 'uncacheable', e.reason
            except Exception:  # noqa: BLE001
                return 'error', 'persist_error'

        def _commit_persist(raw: tuple[str, ta.Any]) -> tuple[str, str]:
            st, payload = raw
            if st != 'ok':
                return st, str(payload)
            artifact = payload
            if artifact.hir_meta.held_back:
                existing = target_store.load_variants(artifact.code_digest.hex())
                if any(v.variant == artifact.variant and not v.hir_meta.held_back for v in existing):
                    return 'skip', ''
            target_store.save_artifact(
                artifact,
                source_relpath=prov.relpath,
                source_mtime_ns=prov.mtime_ns,
                source_size=prov.size,
            )
            return 'saved', ''

        st, msg = worker.run_scratch_scoped(_persist_on_scratch, commit=_commit_persist)
        if st == 'saved':
            with self._stats_lock:
                self._stats.saved += 1
                self._stats.save_seconds += time.perf_counter() - t0

            if self._config.use_profiles and isinstance(md.get('profile'), ProfileStore):
                self.save_profile(code, md['profile'], dicts, runtime, run_clean=worker.run_clean)
        elif st in ('uncacheable', 'error'):
            self._record_uncacheable(msg)

    def save_profile_on_clean(
            self,
            code: types.CodeType,
            store: ProfileStore,
            dicts: tuple[dict, dict] | None,
            runtime: JitRuntime,
    ) -> None:
        from .profiles import serialize_profile  # noqa: PLC0415

        target_store, prov = self._router.store_for_code(code, dicts, for_write=True)
        if target_store is None or target_store.read_only:
            return
        own_g = dicts[0] if dicts is not None else None
        own_b = dicts[1] if dicts is not None else None
        raw = serialize_profile(
            store,
            code,
            own_globals=own_g,
            own_builtins=own_b,
            resolve_code=runtime.resolve_code,
        )
        if raw is not None:
            target_store.save_profile_bytes(
                code_key_hex(code),
                raw,
                source_relpath=prov.relpath,
                source_mtime_ns=prov.mtime_ns,
                source_size=prov.size,
                qualname=code.co_qualname,
            )
            with self._stats_lock:
                self._stats.profile_saved += 1

    def save_profile(
            self,
            code: types.CodeType,
            store: ProfileStore,
            dicts: tuple[dict, dict] | None,
            runtime: JitRuntime,
            *,
            run_clean: ta.Callable[[ta.Callable[[], ta.Any]], ta.Any] | None = None,
    ) -> None:
        from .profiles import serialize_profile  # noqa: PLC0415

        target_store, prov = (
            run_clean(lambda: self._router.store_for_code(code, dicts, for_write=True))
            if run_clean is not None else
            self._router.store_for_code(code, dicts, for_write=True)
        )
        if target_store is None or target_store.read_only:
            return
        own_g = dicts[0] if dicts is not None else None
        own_b = dicts[1] if dicts is not None else None
        raw = serialize_profile(
            store,
            code,
            own_globals=own_g,
            own_builtins=own_b,
            resolve_code=runtime.resolve_code,
        )
        if raw is not None:
            key = code_key_hex(code)
            qual = code.co_qualname

            def _commit_profile() -> None:
                target_store.save_profile_bytes(
                    key,
                    raw,
                    source_relpath=prov.relpath,
                    source_mtime_ns=prov.mtime_ns,
                    source_size=prov.size,
                    qualname=qual,
                )

            if run_clean is not None:
                run_clean(_commit_profile)
            else:
                _commit_profile()
            with self._stats_lock:
                self._stats.profile_saved += 1
