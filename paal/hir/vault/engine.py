"""
`CachingHirEngine`: drop-in `HirEngine` subclass integrating persistent disk caching with ZERO edits to `paal/`.

Modes & lifecycle:
1. On `compile_one(runtime, code, dicts)`:
   - When `code` has no attached compiled code yet (`prev is None`):
     a. Look up `code_key_hex(code)` in `DiskCacheStore`.
     b. Try matching variants (same `arch`, `entry_mode`, `direct_entries`, `watched_dicts`); validate + materialize
        into `_rt.CodeMemory` via `materialize_artifact` and attach immediately via `_rt.attach_code` (+
        `_rt.set_direct_entry` when eligible)! Skips `ENTRY` tier and `qbe+asm` completely (<1ms reload!).
     c. On cache miss: if a persisted symbolic profile exists for `code` (and `use_profiles=True`), hydrate it so the
        function can optimize directly without waiting through tier-1 warm-up!
     d. Otherwise fall through cleanly to `HirEngine.compile_one` (normal tier-1 -> tier-2).
   - When `HirEngine._compile` produces a settled optimizing compile (and `read_only=False`):
     Compile & persist the relocatable `CachedArtifact` (plus optional symbolic profile) to `DiskCacheStore`!
     Notice we can either (a) compile directly via `compile_relocatable` + `materialize_artifact` (single QBE pass!
     Zero wasted double-compile!) OR (b) persist alongside stock `HirEngine` compile (`dual_compile=True`).
     Defaulting to `single_pass=True` means even on a cold cache miss, there is ONLY ONE QBE compilation!

2. Eager boot-time preloading (`preload_modules` / `preload_paal`):
   Walk already-imported modules (e.g. `paal.hir`, `paal.qbe`, `paal.asm`, `paal.mir`, or user/stdlib modules),
   collect their live `types.CodeType` objects (functions, methods, properties - zero imports, zero heap scans!),
   and immediately validate + materialize + attach every cached artifact BEFORE the first compilation request!
"""
import threading
import time
import types
import typing as ta

from ... import _rt
from ... import engines as _paal_engines
from ...clean import EMPTY_DICT
from ...clean import clone_clean_metadata
from ...config import VaultConfig
from ...engines import CompileJob
from ...engines import CompileWorker
from ...runtime import JitRuntime
from ...symbols import SymbolTable
from ...targets import Target
from ...targets import caps_compatible
from ...targets import get_native_target
from ...workers.threads import drain_deferred
from ...workers.threads import is_scratch_thread
from ...workers.threads import take_scratch_deferred
from ..lowering.entrymeta import has_direct_entry
from ..runtime.engine import HirEngine
from ..runtime.engine import _CleanCompileData
from ..runtime.engine import _native_keepalive
from ..runtime.storms import Plan
from ..runtime.tiers import BY_KIND
from ..runtime.tiers import TIERS
from ..runtime.warmup import ensure_compiling_imported
from .config import CacheConfig
from .config import CacheStats
from .keys import code_digest
from .keys import code_key_hex
from .loader import LiveHelpersCache
from .loader import LoadError
from .loader import materialize_artifact
from .persisting import CleanRelocData
from .persisting import RelocCompileOptions
from .persisting import RelocPersister
from .preloading import preload_modules
from .routing import VaultRouter
from .stubs_cache import CachingSymbolTable
from .stubs_cache import ensure_cached_entry_stubs
from .stubs_cache import try_load_cached_entry_stubs
from .warmup import warm_vault
from .warmup import warm_vault_compiler
from .warmup import warm_vault_loader


if ta.TYPE_CHECKING:
    from ...mir.stage import Stage
    from .compact import CompactResult


##


_ROOT_PKG = __name__.partition('.')[0]
_PRELOAD_SELF_EXTRA_PREFIXES: tuple[str, ...] = (
    f'{_ROOT_PKG}.hir',
    f'{_ROOT_PKG}.llpy',
    f'{_ROOT_PKG}.bytecode',
    f'{_ROOT_PKG}.opinfo',
    f'{_ROOT_PKG}.sites',
    f'{_ROOT_PKG}.utils.collections.ints',
    f'{_ROOT_PKG}.utils.dataclasses',
)


def _runtime_clean_cb(
        runtime: JitRuntime | None,
) -> ta.Callable[[ta.Callable[[], ta.Any]], ta.Any] | None:
    if runtime is None:
        return None
    return runtime.run_on_clean_runner


class CachingHirEngine(HirEngine):
    """`HirEngine` with transparent local disk caching of settled optimizing compiles."""

    def __init__(self, config: CacheConfig | VaultConfig | None = None) -> None:
        super().__init__()

        if config is None:
            cfg = CacheConfig()
        elif isinstance(config, VaultConfig):
            cfg = CacheConfig.from_vault_config(config)
        else:
            cfg = config

        self.config = cfg
        self.router = VaultRouter(cfg.to_router_config())
        self.store: ta.Any = self.router.fixed_store if self.router.fixed_store is not None else self.router
        self.helpers_cache = LiveHelpersCache()
        self.stats = CacheStats()
        self._stats_lock = threading.Lock()
        self._attempted_keys: set[tuple[int, str]] = set()
        self._cache_errors: list[tuple[str, str]] = []
        self.last_preload: dict[str, int] | None = None
        self._compiler_lock = threading.Lock()
        self._compiler_loaded = False
        self._backend_loaded = False
        self._pending_compiler_preload: tuple[tuple[str, ...], bool] | None = None
        self._worker_pool: ta.Any = None
        if cfg.use_reloc_worker:
            from .worker import create_worker_pool  # noqa: PLC0415

            self._worker_pool = create_worker_pool(
                preload_cache_dir=cfg.cache_dir if cfg.worker_preload_cache else None,
                use_bundled=bool(cfg.worker_preload_cache and cfg.use_bundled),
                bundled_dir=cfg.bundled_dir if cfg.worker_preload_cache else None,
            )
        self._persister = RelocPersister(
            config=self.config,
            router=self.router,
            helpers_cache=self.helpers_cache,
            unboxed_shapes=self._unboxed_shapes,
            stats=self.stats,
            stats_lock=self._stats_lock,
            cache_errors=self._cache_errors,
            worker_pool=self._worker_pool,
        )

    def flush(self, *, compact: bool | None = None) -> int:
        """Flush buffered memtable entries to immutable `.pvpack` files across all touched stores."""

        return self.router.flush_all(compact=compact)

    def compact(
            self,
            *,
            force: bool = False,
            blocking: bool = False,
            check_sources: bool = True,
            max_bytes: int | None = None,
    ) -> dict[str, CompactResult]:
        """Run pack compaction and live `.py`/`.pyc` GC across all active package stores."""

        return self.router.compact_all(
            force=force,
            blocking=blocking,
            check_sources=check_sources,
            max_bytes=max_bytes,
        )

    def _load_and_warm_compiler(
            self,
            *,
            run_clean: ta.Callable[[ta.Callable[[], ta.Any]], ta.Any] | None = None,
            include_backend: bool,
    ) -> None:
        ensure_compiling_imported(run_clean=run_clean)
        from ..runtime.warmup import warm_compiler  # noqa: PLC0415

        warm_compiler(
            direct_entries=False,
            run_clean=run_clean,
            include_backend=include_backend,
        )
        warm_vault_compiler(run_clean=run_clean, include_backend=include_backend)
        if include_backend:
            self._backend_loaded = True

    def _ensure_compiler_loaded(
            self,
            runtime: JitRuntime,
            *,
            run_clean: ta.Callable[[ta.Callable[[], ta.Any]], ta.Any] | None = None,
            include_backend: bool = False,
    ) -> None:
        if self._compiler_loaded and (not include_backend or self._backend_loaded):
            return
        with self._compiler_lock:
            need_backend = include_backend or (self._worker_pool is None)
            if not self._compiler_loaded:
                self._load_and_warm_compiler(run_clean=run_clean, include_backend=need_backend)
                pending = self._pending_compiler_preload
                self._pending_compiler_preload = None
                if pending is not None:
                    self_prefixes, adaptive_self = pending
                    skip_backend = (
                        (f'{_ROOT_PKG}.qbe', f'{_ROOT_PKG}.asm')
                        if (self._worker_pool is not None and not include_backend) else
                        ()
                    )
                    prefixes: list[str] = []
                    seen: set[str] = set()
                    for pref in (*self_prefixes, *_PRELOAD_SELF_EXTRA_PREFIXES):
                        if skip_backend and any(pref == s or pref.startswith(s + '.') for s in skip_backend):
                            continue
                        if pref not in seen:
                            seen.add(pref)
                            prefixes.append(pref)
                    res = preload_modules(
                        self,
                        prefixes,
                        runtime=runtime,
                        workers=self.config.preload_workers,
                        self_accel=runtime.self_accel,
                        bootstrap_vault=False,
                        compiler_prefixes=self_prefixes,
                    )
                    allow_dynamic = bool(getattr(runtime, 'self_accel_dynamic', False))
                    self.self_enqueue = allow_dynamic and (adaptive_self or not res['compiler_loaded'])
                    if self.last_preload is not None:
                        self.last_preload = {
                            **self.last_preload,
                            'compiler_loaded': self.last_preload.get('compiler_loaded', 0) + res['compiler_loaded'],
                            'loaded': self.last_preload.get('loaded', 0) + res['loaded'],
                            'compiler_deferred': 0,
                        }
                self._compiler_loaded = True
            elif need_backend and not self._backend_loaded:
                self._load_and_warm_compiler(run_clean=run_clean, include_backend=True)

    def preload_on_install(
            self,
            *,
            runtime: JitRuntime,
            self_module_prefixes: ta.Sequence[str] = (),
            adaptive_self: bool = False,
    ) -> dict[str, int]:
        """
        Execute boot-time vault preloading configured on `VaultConfig` (`preload_self` / `preload_modules`).
        When `preload_self=True`:
        - If `effective_lazy_compiler` is `True` (default when `use_reloc_worker=True`), warms ONLY Vault's
          load-path matchers, bootstraps `hir.vault` (plus any explicit user `preload_modules`), and defers
          importing/warming/preloading compiler packages until the first Vault cache miss.
        - Otherwise warms vault and compiler packages on the clean thread, bootstraps `hir.vault` first, and
          preloads compiler packages and any user `preload_modules` immediately.
        """

        clean_cb = _runtime_clean_cb(runtime)
        warm_vault_loader(run_clean=clean_cb)
        if self._worker_pool is not None:
            self._worker_pool.set_run_clean(clean_cb)
        if self.config.preload_self:
            if self.config.effective_lazy_compiler:
                res = preload_modules(
                    self,
                    self.config.preload_modules,
                    runtime=runtime,
                    workers=self.config.preload_workers,
                    self_accel=runtime.self_accel,
                    bootstrap_vault=True,
                    compiler_prefixes=(),
                )
                res['compiler_deferred'] = 1
                self._pending_compiler_preload = (tuple(self_module_prefixes), adaptive_self)
                allow_dynamic = bool(getattr(runtime, 'self_accel_dynamic', False))
                self.self_enqueue = allow_dynamic and (adaptive_self or not res['vault_bootstrapped'])
                self.last_preload = res
                return res

            if self._worker_pool is None:
                ensure_compiling_imported(run_clean=clean_cb)
                from ..runtime.warmup import warm_compiler  # noqa: PLC0415

                warm_compiler(direct_entries=False, run_clean=clean_cb, include_backend=True)
                warm_vault(run_clean=clean_cb)
                self._backend_loaded = True
            else:
                self._load_and_warm_compiler(run_clean=clean_cb, include_backend=False)
            prefixes: list[str] = []
            seen: set[str] = set()
            for pref in (*self_module_prefixes, *_PRELOAD_SELF_EXTRA_PREFIXES, *self.config.preload_modules):
                if pref not in seen:
                    seen.add(pref)
                    prefixes.append(pref)
            res = preload_modules(
                self,
                prefixes,
                runtime=runtime,
                workers=self.config.preload_workers,
                self_accel=runtime.self_accel,
                bootstrap_vault=True,
                compiler_prefixes=self_module_prefixes,
            )
            self._compiler_loaded = True
            allow_dynamic = bool(getattr(runtime, 'self_accel_dynamic', False))
            self.self_enqueue = allow_dynamic and (adaptive_self or not res['compiler_loaded'])
            self.last_preload = res
            return res

        if self.config.preload_modules:
            res = preload_modules(
                self,
                self.config.preload_modules,
                runtime=runtime,
                workers=self.config.preload_workers,
                self_accel=runtime.self_accel,
                bootstrap_vault=False,
            )
            self.last_preload = res
            return res

        res = {
            'total_codes': 0,
            'loaded': 0,
            'skipped': 0,
            'missing': 0,
            'stubs_from_cache': 0,
            'vault_bootstrapped': 0,
            'compiler_loaded': 0,
        }
        self.last_preload = res
        return res

    def on_idle(self) -> None:
        """Runtime hook invoked when the compile queue drains: flush batched packs and auto-compact if due."""

        if not self.config.read_only:
            self.flush()

    def on_shutdown(self) -> None:
        """Runtime hook invoked on `uninstall()`/`shutdown()`: flush pending entries cleanly."""

        if not self.config.read_only:
            self.flush(compact=False)
        if self._worker_pool is not None:
            self._worker_pool.close_all()

    def close(self) -> None:
        self.router.close()
        self.helpers_cache.clear()
        if self._worker_pool is not None:
            self._worker_pool.close_all()

    @property
    def name(self) -> str:
        return 'hir-cached'

    def _target(self) -> Target:
        native = get_native_target()
        if self.config.target_cpu_caps is not None:
            return Target(arch=native.arch, platform=native.platform, cpu_caps=self.config.target_cpu_caps)
        return native

    def _want_inproc_backend(self) -> bool:
        return self._worker_pool is None

    def _scratch_stage(self, runtime: JitRuntime, worker: CompileWorker) -> Stage | None:
        if self._worker_pool is None:
            return None
        from .worker import RelocPoolStage  # noqa: PLC0415

        return RelocPoolStage(
            self._worker_pool,
            on_fallback=lambda: self._ensure_compiler_loaded(
                runtime,
                run_clean=worker.run_clean,
                include_backend=True,
            ),
        )

    def _make_helpers(self, target: Target) -> SymbolTable:
        eff_tgt = self._target() if self.config.target_cpu_caps is not None else target
        return CachingSymbolTable(
            _rt.get_helper_addrs(),
            store=self.router,
            target=eff_tgt,
            read_only=self.config.read_only,
            worker=self._worker_pool,
        )

    def _module_allowed(self, dicts: tuple[dict, dict] | None) -> bool:
        inc = self.config.include_modules
        exc = self.config.exclude_modules
        if inc is None and not exc:
            return True
        mname = ''
        if dicts is not None and type(dicts[0]) is dict:
            raw = dicts[0].get('__name__')
            if type(raw) is str:
                mname = raw

        if exc and any(mname == p or mname.startswith(p + '.') for p in exc):
            return False
        if inc is not None:
            return any(mname == p or mname.startswith(p + '.') for p in inc)
        return True

    def _record_uncacheable(self, reason: str) -> None:
        with self._stats_lock:
            self.stats.uncacheable += 1
            self.stats.uncacheable_reasons[reason] = self.stats.uncacheable_reasons.get(reason, 0) + 1

    def _record_load_failure(self, reason: str) -> None:
        with self._stats_lock:
            self.stats.load_failures += 1
            self.stats.load_failure_reasons[reason] = self.stats.load_failure_reasons.get(reason, 0) + 1

    def try_load_code(
            self,
            code: types.CodeType,
            dicts: tuple[dict, dict] | None,
            *,
            runtime: JitRuntime | None = None,
            is_preload: bool = False,
            is_self: bool = False,
            digest: bytes | None = None,
            key: str | None = None,
            run_scratch: ta.Callable[..., ta.Any] | None = None,
            commit_clean: ta.Callable[[ta.Callable[[], ta.Any]], ta.Any] | None = None,
    ) -> bool:
        """
        Attempt to load, validate, materialize, and attach a cached artifact for `code`.
        Returns `True` on cache hit and successful attach, `False` otherwise.
        """

        if self.config.write_only:
            return False

        t0 = time.perf_counter()
        clean_cb = commit_clean
        if runtime is not None:
            warm_vault_loader(run_clean=clean_cb)
            read_stores = self.router.read_stores_for_code_fast(code, dicts)
            if read_stores is None:
                read_stores = (
                    clean_cb(lambda: self.router.warm_read_stores_for_code(code, dicts))
                    if clean_cb is not None else
                    self.router.warm_read_stores_for_code(code, dicts)
                )
        else:
            read_stores = self.router.read_stores_for_code(code, dicts)
        if not read_stores:
            if not is_preload:
                with self._stats_lock:
                    self.stats.misses += 1
            return False

        tgt = self._target()
        host_caps = tgt.effective_cpu_caps
        enable_self_load = (
            not is_preload and
            runtime is not None and
            runtime.self_accel and
            _rt.is_thread_disabled()
        )

        if enable_self_load:
            _rt.set_thread_self_accel(True, enqueue=self.self_enqueue and not is_self)
            _rt.set_thread_disabled(False)
        try:
            if digest is None:
                digest = code_digest(code)
            if key is None:
                key = digest.hex()
            variants = self.router.load_variants_from_stores(read_stores, key, cpu_caps=host_caps)
        finally:
            if enable_self_load:
                _rt.set_thread_disabled(True)
                _rt.set_thread_self_accel(False)
        if not variants:
            if not is_preload:
                with self._stats_lock:
                    self.stats.misses += 1

            return False

        live_mode = _rt.entry_mode() or 'eval_frame'
        own_g = dicts[0] if dicts is not None else None
        own_b = dicts[1] if dicts is not None else None

        # Prefer variants matching direct_entries, memory_model, & highest compatible cpu_caps.
        want_de = self.direct_entries
        want_mm = self.memory_model
        if want_de:
            st_obj, _ = ensure_cached_entry_stubs(
                self.router,
                target=tgt,
                read_only=self.config.read_only,
                run_scratch=run_scratch,
                run_clean=clean_cb,
                worker=self._worker_pool,
            )
            known_stub = st_obj.known
        else:
            known_stub = 0

        ordered = sorted(
            variants,
            key=lambda v: (
                v.variant.arch != tgt.arch,
                not caps_compatible(v.variant.cpu_caps, host_caps),
                v.variant.entry_mode != live_mode,
                v.variant.memory_model != want_mm,
                v.variant.direct_entries != want_de,
                -v.variant.cpu_caps.bit_count(),
                -v.variant.cpu_caps,
                v.hir_meta.held_back,
                v.variant.observed,
            ),
        )

        warm_vault_loader(run_clean=clean_cb)
        last_err = ''
        for art in ordered:
            if art.variant.arch != tgt.arch or art.variant.entry_mode != live_mode:
                continue
            if not caps_compatible(art.variant.cpu_caps, host_caps):
                continue
            if art.variant.memory_model != want_mm:
                continue
            if art.variant.direct_entries and not want_de:
                continue

            if enable_self_load:
                _rt.set_thread_self_accel(True, enqueue=self.self_enqueue and not is_self)
                _rt.set_thread_disabled(False)
            try:
                loaded = materialize_artifact(
                    art,
                    code,
                    own_globals=own_g,
                    own_builtins=own_b,
                    direct_entries=want_de,
                    memory_model=want_mm,
                    target=tgt,
                    verify_epoch=(self.config.epoch is None),
                    expected_digest=digest,
                    cache_store=self.router,
                    read_only=self.config.read_only,
                    helpers_cache=self.helpers_cache,
                    worker=self._worker_pool,
                )
            except LoadError as e:
                last_err = str(e)
                continue
            finally:
                if enable_self_load:
                    _rt.set_thread_disabled(True)
                    _rt.set_thread_self_accel(False)

            from_scratch = is_scratch_thread()
            deferred = take_scratch_deferred() if from_scratch else None

            def _finish_load() -> list[types.CodeType]:
                if deferred:
                    drain_deferred(deferred)
                md = clone_clean_metadata(loaded.metadata) if from_scratch else loaded.metadata
                if self.config.use_profiles:
                    raw_prof = self.router.load_profile_from_stores(read_stores, key)
                    if raw_prof is not None:
                        from .profiles import deserialize_profile  # noqa: PLC0415

                        hydrated = deserialize_profile(
                            raw_prof,
                            code,
                            own_globals=own_g,
                            own_builtins=own_b,
                            verify_epoch=(self.config.epoch is None),
                        )
                        if hydrated is not None:
                            md['profile'] = hydrated
                md['counts_at_compile'] = EMPTY_DICT
                md['compile_seconds'] = time.perf_counter() - t0

                watched = runtime.runs_under_monitoring(code) if runtime is not None else False
                deps_obj = md.get('deps')
                dep_addr = deps_obj.addr if deps_obj is not None and deps_obj.has_deps else 0
                deopt_bytes = int(md.get('deopt_table_bytes', 0))
                _rt.attach_code(code, loaded.mem, 0, _native_keepalive(md), 0, watched, dep_addr, deopt_bytes)
                landed = _rt.get_code_state(code)
                md['deopts_at_compile'] = landed['deopts']
                landed_ds = landed['deopt_sites']
                md['deopt_sites_at_compile'] = dict(landed_ds) if landed_ds else EMPTY_DICT
                md['native_calls_at_compile'] = landed['native_calls']
                fl_woken: list[types.CodeType] = []
                if want_de and not watched:
                    if has_direct_entry(code):
                        _rt.set_direct_entry(code, known_stub)
                    if (fl_off := md.get('frameless_offset')) is not None:
                        _rt.set_frameless_entry(code, loaded.mem.addr + fl_off)
                        fl_woken = self._wait_queues.pop_frameless_waiters(_rt.code_state_addr(code))
                    if (ub_off := md.get('unboxed_offset')) is not None and (ub_sig := md.get('unboxed_sig')):
                        self._unboxed_shapes.register(
                            code,
                            _rt.code_state_addr(code),
                            ub_sig,
                            md.get('unboxed_ret_shape'),
                        )
                        _rt.set_unboxed_entry(code, loaded.mem.addr + ub_off, ub_sig)
                        for c in self._wait_queues.pop_unboxed_waiters(_rt.code_state_addr(code)):
                            if c not in fl_woken:
                                fl_woken.append(c)
                    else:
                        self._unboxed_shapes.register(code, _rt.code_state_addr(code), 0, None)
                else:
                    self._unboxed_shapes.register(code, _rt.code_state_addr(code), 0, None)
                if runtime is not None:
                    runtime.engine_compiled(code, md, optimizing=True, is_self=is_self)
                return fl_woken

            fl_woken = (
                clean_cb(_finish_load)
                if (clean_cb is not None and from_scratch) else
                _finish_load()
            )
            for c in fl_woken:
                if c is not code:
                    _rt.request_tier_up(c)
            dt = time.perf_counter() - t0
            with self._stats_lock:
                self.compiled += 1
                self.by_tier[art.hir_meta.tier] = self.by_tier.get(art.hir_meta.tier, 0) + 1
                if is_preload:
                    self.stats.preloaded += 1
                else:
                    self.stats.hits += 1

                self.stats.load_seconds += dt

            return True

        if last_err:
            self._record_load_failure(last_err.split(':', 1)[0])

        if not is_preload:
            with self._stats_lock:
                self.stats.misses += 1
        else:
            with self._stats_lock:
                self.stats.preload_skipped += 1

        return False

    def try_load_clean(
            self,
            runtime: JitRuntime,
            worker: CompileWorker,
            job: CompileJob,
    ) -> bool:
        """
        Fast clean-heap Vault load invoked directly on `paal-clean` in multi-worker mode (never runs QBE/ASM on
        `paal-clean`). Returns `True` on Vault cache hit and successful attach, `False` on miss or when a full
        scratch compile (including uncached entry stub compilation) is required.
        """

        if self.config.write_only:
            return False
        code = job.code
        prev = runtime.get_compiled_metadata(code)
        if prev is not None and not _rt.get_code_state(code)['has_code']:
            prev = None
        if prev is not None and BY_KIND.get(str(prev.get('kind'))) is not None:
            return False
        warm_vault_loader()
        if self.direct_entries:
            if try_load_cached_entry_stubs(
                self.router,
                target=self._target(),
                read_only=self.config.read_only,
            ) is None:
                return False
        return self.try_load_code(
            code,
            job.dicts,
            runtime=runtime,
            is_self=job.is_self,
            run_scratch=worker.run_scratch,
            commit_clean=worker.run_clean,
        )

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

        # Fast path: cold code object -> try loading settled optimized machine code straight from disk!
        if prev is None or tier is None:
            if not job.vault_checked and self.try_load_code(
                code,
                job.dicts,
                runtime=runtime,
                is_self=job.is_self,
                run_scratch=worker.run_scratch,
                commit_clean=worker.run_clean,
            ):
                return

            # Optional profile warm-start on cache miss: hydrate ProfileStore so we jump straight to optimizing tier!
            if self.config.use_profiles and not self.config.write_only:
                if self._try_compile_from_cached_profile(runtime, worker, job):
                    return

        if self._worker_pool is not None:
            self._worker_pool.set_run_clean(runtime.run_on_clean_runner)
        self._ensure_compiler_loaded(runtime, run_clean=worker.run_clean, include_backend=self._worker_pool is None)
        super().compile_one(runtime, worker, job)

    def _try_compile_from_cached_profile(
            self,
            runtime: JitRuntime,
            worker: CompileWorker,
            job: CompileJob,
    ) -> bool:
        code = job.code
        dicts = job.dicts
        warm_vault_loader(run_clean=worker.run_clean)
        from .profiles import deserialize_profile  # noqa: PLC0415

        read_stores = self.router.read_stores_for_code_fast(code, dicts)
        if read_stores is None:
            read_stores = worker.run_clean(lambda: self.router.warm_read_stores_for_code(code, dicts))
        if not read_stores:
            return False
        key = code_key_hex(code)
        raw = self.router.load_profile_from_stores(read_stores, key)
        if raw is None:
            return False
        own_g = dicts[0] if dicts is not None else None
        own_b = dicts[1] if dicts is not None else None
        store = worker.run_clean(
            lambda: deserialize_profile(
                raw,
                code,
                own_globals=own_g,
                own_builtins=own_b,
                verify_epoch=(self.config.epoch is None),
            ),
        )
        if store is None:
            return False
        # Promote directly to optimizing tier with the hydrated profile!
        opt_tier = next(t for t in TIERS.values() if t.speculates)
        with self._stats_lock:
            self.stats.profile_hits += 1
        self._compile(runtime, worker, job, {'profile': store}, Plan(opt_tier))
        return True

    def _compile(
            self,
            runtime: JitRuntime,
            worker: CompileWorker,
            job: CompileJob,
            prev: ta.Mapping[str, ta.Any] | None,
            plan: Plan,
    ) -> None:
        code = job.code
        dicts = job.dicts
        # Try single-pass relocatable compilation on settled optimizing tiers when caching is writable!
        can_cache_plan = (
            not self.config.read_only and
            plan.tier.speculates and
            not plan.counted and
            not plan.reprofile and
            self._module_allowed(dicts)
        )

        if self._worker_pool is not None:
            self._worker_pool.set_run_clean(runtime.run_on_clean_runner)
        if can_cache_plan and self.config.single_pass:
            self._ensure_compiler_loaded(runtime, run_clean=worker.run_clean, include_backend=self._worker_pool is None)
            if self._persister.compile_and_cache_single_pass(
                runtime,
                worker,
                job,
                prev,
                plan,
                self._reloc_options(),
                ensure_compiler=lambda: self._ensure_compiler_loaded(
                    runtime,
                    run_clean=worker.run_clean,
                    include_backend=self._worker_pool is None,
                ),
                on_finish_clean=lambda clean: self._finish_reloc_on_clean(
                    runtime,
                    code,
                    prev,
                    plan,
                    clean,
                    is_self=job.is_self,
                ),
            ):
                return

        # Ensure compiler (and in-process backend when no worker pool) are warmed cleanly before HirEngine compilation.
        self._ensure_compiler_loaded(runtime, run_clean=worker.run_clean, include_backend=self._worker_pool is None)
        if self.router.needs_warm_readers():
            worker.run_clean(self.router.warm_readers)

        if self.direct_entries and plan.tier.speculates:
            ensure_cached_entry_stubs(
                self.router,
                target=self._target(),
                read_only=self.config.read_only,
                run_scratch=worker.run_scratch,
                run_clean=worker.run_clean,
                worker=self._worker_pool,
            )

        # Standard HirEngine compilation (tier-1, recording, or fallback when single-pass refused/uncacheable).
        super()._compile(runtime, worker, job, prev, plan)

        # Dual-pass persistence mode (when single_pass=False): persist after stock compile succeeded.
        if can_cache_plan and not self.config.single_pass:
            md = runtime.get_compiled_metadata(code)
            if md is not None and md.get('kind') == plan.tier.kind and not md.get('from_disk_cache'):
                if float(md.get('compile_seconds', 0.0)) >= self.config.min_compile_seconds:
                    self._persister.persist_from_metadata(
                        runtime,
                        worker,
                        job,
                        md,
                        self._reloc_options(),
                        ensure_compiler=lambda: self._ensure_compiler_loaded(
                            runtime,
                            run_clean=worker.run_clean,
                            include_backend=self._worker_pool is None,
                        ),
                    )

    def _reloc_options(self) -> RelocCompileOptions:
        return RelocCompileOptions(
            target=self._target(),
            direct_entries=self.direct_entries,
            memory_model=self.memory_model,
            self_enqueue=self.self_enqueue,
            inlining_config=self.inlining_config,
            profitability=self.profitability_config,
        )

    def _finish_reloc_on_clean(
            self,
            runtime: JitRuntime,
            code: types.CodeType,
            prev: ta.Mapping[str, ta.Any] | None,
            plan: Plan,
            clean: CleanRelocData,
            *,
            is_self: bool = False,
    ) -> tuple[bool, list[types.CodeType]]:
        tier = plan.tier
        md = clean.md
        md['from_disk_cache'] = False
        md['relocatable_compile'] = True
        md['compile_seconds'] = clean.elapsed
        md['callee_profiles'] = clean.callees or EMPTY_DICT
        md['callee_big_ints'] = clean.callee_big_ints or EMPTY_DICT
        md['callee_despecialized'] = clean.callee_despecialized or EMPTY_DICT
        md['callee_managed_dict'] = clean.callee_managed_dict or EMPTY_DICT
        md['callee_splice_rev'] = clean.callee_splice_rev or EMPTY_DICT
        md['site_plans'] = clean.site_plans
        md['retiers'] = plan.retiers
        md['storms'] = plan.storms
        md['dep_invalidations'] = plan.dep_invalidations
        prev_opt = int(prev.get('opt_compiles', 0)) if prev is not None else 0
        md['opt_compiles'] = prev_opt + 1
        md['counts_at_compile'] = EMPTY_DICT

        self.by_tier[tier.name] = self.by_tier.get(tier.name, 0) + 1
        self.compiled += 1
        runtime.engine_compiled(code, md, optimizing=True, is_self=is_self)

        again = (
            self._policy.retier_after
            if (md.get('held_back') and plan.retiers < self._policy.max_retiers and not clean.waited_for) else
            0
        )
        self._attach_compiled_code(code, clean.mem, md, prev, plan, tier, again, runtime)

        clean_view = _CleanCompileData(
            mem=clean.mem,
            md=md,
            callees=clean.callees,
            callee_big_ints=clean.callee_big_ints,
            callee_despecialized=clean.callee_despecialized,
            callee_managed_dict=clean.callee_managed_dict,
            callee_splice_rev=clean.callee_splice_rev,
            waited_for=clean.waited_for,
            report=None,
        )
        return self._update_wait_queues(code, md, prev, plan, tier, clean_view, runtime)


##
# Registration


def register_engine(config: CacheConfig | VaultConfig | None = None, *, name: str = 'hir-cached') -> CachingHirEngine:
    """
    Create and register a `CachingHirEngine` inside `paal.engines` so `paal.install(engine=name, ...)` works
    directly without modifying any file under `paal/`.
    """

    eng = CachingHirEngine(config)
    _paal_engines.register_engine(name, eng, spec=f'{__name__}:CachingHirEngine')
    return eng
