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
import functools
import sys
import threading
import time
import types
import typing as ta

from ... import _rt
from ... import engines as _paal_engines
from ...clean import EMPTY_DICT
from ...clean import clone_clean
from ...clean import clone_clean_metadata
from ...clean import format_exc_clean
from ...config import VaultConfig
from ...engines import CompileJob
from ...engines import CompileWorker
from ...runtime import JitRuntime
from ...symbols import SymbolTable
from ...targets import Target
from ...targets import caps_compatible
from ...targets import get_native_target
from ...utils import dataclasses as dc
from ...workers.store import ScopedStore
from ...workers.threads import drain_deferred
from ...workers.threads import enter_scratch_thread
from ...workers.threads import exit_scratch_thread
from ...workers.threads import is_scratch_thread
from ...workers.threads import take_scratch_deferred
from ..lowering.entrymeta import has_direct_entry
from ..profiling.store import ProfileStore
from ..runtime.engine import HirEngine
from ..runtime.engine import Plan
from ..runtime.engine import _CleanCompileData
from ..runtime.engine import _native_keepalive
from ..runtime.engine import ensure_compiling_imported
from ..runtime.tiers import BY_KIND
from ..runtime.tiers import TIERS
from .epoch import EpochMode
from .keys import code_digest
from .keys import code_key_hex
from .loader import LiveHelpersCache
from .loader import LoadError
from .loader import materialize_artifact
from .routing import VaultRouter
from .routing import VaultRouterConfig
from .store import PackBatchConfig
from .store import PackCompactionConfig
from .store import PackStoreConfig
from .store import PackStoreIdentity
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
_VAULT_MOD_PREFIX = f'{_ROOT_PKG}.hir.vault'
_PRELOAD_SELF_EXTRA_PREFIXES: tuple[str, ...] = (
    f'{_ROOT_PKG}.hir',
    f'{_ROOT_PKG}.llpy',
    f'{_ROOT_PKG}.bytecode',
    f'{_ROOT_PKG}.opinfo',
    f'{_ROOT_PKG}.sites',
    f'{_ROOT_PKG}.utils.collections.ints',
    f'{_ROOT_PKG}.utils.dataclasses',
)


@dc.dataclass(frozen=True, slots=True)
class CacheConfig:
    """Explicit configuration for `CachingHirEngine` (no environment variables)."""

    cache_dir: str | None = None
    fallback_dir: str | None = None
    shared_cache_dir: str | None = None
    shared_cache_read_only: bool = False
    use_bundled: bool = True
    bundled_dir: str | None = None
    target_cpu_caps: int | None = None
    read_only: bool = False
    write_only: bool = False
    compress: bool = True
    # When True (default), optimizing compiles that are cacheable build ONE relocatable artifact and load it
    # directly into CodeMemory instead of running QBE twice (once stock, once relocatable).
    single_pass: bool = True
    # Persist symbolic profiles alongside artifacts (and hydrate on miss).
    use_profiles: bool = True
    # If set, only persist functions whose module starts with one of these prefixes (None = cache everything).
    include_modules: tuple[str, ...] | None = None
    # Skip persisting functions whose module starts with one of these prefixes.
    exclude_modules: tuple[str, ...] = ()
    # Minimum compile_seconds threshold before persisting (0.0 = persist all settled optimizing compiles).
    min_compile_seconds: float = 0.0
    # LSM batching & compaction controls.
    flush_entries: int = 32
    flush_bytes: int = 262_144
    compact_threshold: int = 6
    auto_compact: bool = True
    max_package_bytes: int = 0
    max_variants: int = 4
    # Optional custom epoch override (for tests) and epoch mode ('fast' or 'content').
    epoch: str | None = None
    epoch_mode: EpochMode = 'fast'
    # Offload relocatable QBE+ASM compilation to per-thread subprocess workers (`paal.hir.vault.worker`).
    use_reloc_worker: bool = False
    # If `use_reloc_worker=True`, preload cached `paal.{qbe,asm}` inside worker subprocesses at worker boot!
    worker_preload_cache: bool = False
    # Eagerly bootstrap vault itself and preload compiler packages right after `install()`.
    preload_self: bool = False
    # Additional module prefixes to eagerly preload right after `install()`.
    preload_modules: tuple[str, ...] = ()
    # Free-threaded worker count for eager boot-time preloading (`1..8`).
    preload_workers: int = 1
    # Defer importing/warming/preloading compiler packages until the first Vault cache miss.
    # When `None`, defaults to `bool(use_reloc_worker)`.
    lazy_compiler: bool | None = None

    @property
    def effective_lazy_compiler(self) -> bool:
        return bool(self.use_reloc_worker) if self.lazy_compiler is None else bool(self.lazy_compiler)

    @classmethod
    def from_vault_config(cls, cfg: VaultConfig) -> CacheConfig:
        return cls(
            cache_dir=cfg.cache_dir,
            fallback_dir=cfg.fallback_dir,
            shared_cache_dir=cfg.shared_cache_dir,
            shared_cache_read_only=cfg.shared_cache_read_only,
            use_bundled=cfg.use_bundled,
            bundled_dir=cfg.bundled_dir,
            target_cpu_caps=cfg.target_cpu_caps,
            read_only=cfg.read_only,
            write_only=cfg.write_only,
            compress=cfg.compress,
            single_pass=cfg.single_pass,
            use_profiles=cfg.use_profiles,
            include_modules=cfg.include_modules,
            exclude_modules=cfg.exclude_modules,
            min_compile_seconds=cfg.min_compile_seconds,
            flush_entries=cfg.flush_entries,
            flush_bytes=cfg.flush_bytes,
            compact_threshold=cfg.compact_threshold,
            auto_compact=cfg.auto_compact,
            max_package_bytes=cfg.max_package_bytes,
            max_variants=cfg.max_variants,
            epoch=cfg.epoch,
            epoch_mode=cfg.epoch_mode,
            use_reloc_worker=cfg.use_reloc_worker,
            worker_preload_cache=cfg.worker_preload_cache,
            preload_self=cfg.preload_self,
            preload_modules=cfg.preload_modules,
            preload_workers=cfg.preload_workers,
            lazy_compiler=cfg.lazy_compiler,
        )

    def to_router_config(self) -> VaultRouterConfig:
        return VaultRouterConfig(
            cache_dir=self.cache_dir,
            fallback_dir=self.fallback_dir,
            shared_cache_dir=self.shared_cache_dir,
            shared_cache_read_only=self.shared_cache_read_only,
            use_bundled=self.use_bundled,
            bundled_dir=self.bundled_dir,
            store=PackStoreConfig(
                identity=PackStoreIdentity(
                    cpu_caps=self.target_cpu_caps,
                    epoch=self.epoch,
                    epoch_mode=self.epoch_mode,
                ),
                batch=PackBatchConfig(
                    flush_entries=self.flush_entries,
                    flush_bytes=self.flush_bytes,
                ),
                compaction=PackCompactionConfig(
                    compact_threshold=self.compact_threshold,
                    auto_compact=self.auto_compact,
                    max_bytes=self.max_package_bytes,
                    max_variants=self.max_variants,
                ),
                read_only=self.read_only,
                compress=self.compress,
            ),
        )


@dc.dataclass(slots=True)
class CacheStats:
    """Observable counters for cache hits, misses, saves, refusals, and timings."""

    hits: int = 0
    misses: int = 0
    load_failures: int = 0
    saved: int = 0
    uncacheable: int = 0
    profile_hits: int = 0
    profile_saved: int = 0
    preloaded: int = 0
    preload_skipped: int = 0
    load_seconds: float = 0.0
    save_seconds: float = 0.0
    uncacheable_reasons: dict[str, int] = dc.field(default_factory=dict)
    load_failure_reasons: dict[str, int] = dc.field(default_factory=dict)

    def snapshot(self) -> dict[str, ta.Any]:
        return {
            'hits': self.hits,
            'misses': self.misses,
            'load_failures': self.load_failures,
            'saved': self.saved,
            'uncacheable': self.uncacheable,
            'profile_hits': self.profile_hits,
            'profile_saved': self.profile_saved,
            'preloaded': self.preloaded,
            'preload_skipped': self.preload_skipped,
            'load_seconds': self.load_seconds,
            'save_seconds': self.save_seconds,
            'uncacheable_reasons': dict(self.uncacheable_reasons),
            'load_failure_reasons': dict(self.load_failure_reasons),
        }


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
class _CleanRelocData:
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
        from ..runtime.compiling import warm_compiler  # noqa: PLC0415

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
                from ..runtime.compiling import warm_compiler  # noqa: PLC0415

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
                        with self._waiting_lock:
                            fl_woken = [
                                c for r in self._fl_waiting.pop(_rt.code_state_addr(code), ())
                                if (c := r()) is not None
                            ]
                    if (ub_off := md.get('unboxed_offset')) is not None and (ub_sig := md.get('unboxed_sig')):
                        _rt.set_unboxed_entry(code, loaded.mem.addr + ub_off, ub_sig)
                        with self._waiting_lock:
                            for r in self._ub_waiting.pop(_rt.code_state_addr(code), ()):
                                if (c := r()) is not None and c not in fl_woken:
                                    fl_woken.append(c)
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
            if self._compile_and_cache_single_pass(runtime, worker, job, prev, plan):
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
                    self._persist_from_metadata(runtime, worker, job, md)

    def _run_reloc_scratch_compile(
            self,
            runtime: JitRuntime,
            job: CompileJob,
            plan: Plan,
            store: ProfileStore,
            spliced: ta.Any,
            burst: ScopedStore,
    ) -> tuple[str, ta.Any]:
        from ..profiling.reading import RecordedProfile  # noqa: PLC0415

        code = job.code
        dicts = job.dicts
        is_self = job.is_self
        s_profile = RecordedProfile(store, resolve_code=runtime.resolve_code)
        s_callees: dict[types.CodeType, ProfileStore] = {}
        s_callee_big: dict[types.CodeType, tuple[int, ...]] = {}
        s_callee_despec: dict[types.CodeType, tuple[int, ...]] = {}
        s_callee_md: dict[types.CodeType, tuple[int, ...]] = {}
        s_callee_rev: dict[types.CodeType, int] = {}
        s_waited: set[types.CodeType] = set()

        def spliced_profile(callee: types.CodeType) -> ta.Any:
            cmd = runtime.get_compiled_metadata(callee)
            theirs = cmd.get('profile') if cmd is not None else None
            if not isinstance(theirs, ProfileStore):
                if callee is not code:
                    s_waited.add(callee)
                return None

            if cmd is not None and cmd.get('reprofile_sites'):
                if callee is not code:
                    s_waited.add(callee)
                return None

            s_callees[callee] = theirs
            c_big = frozenset(cmd.get('big_int_sites', ())) if cmd is not None else frozenset()
            if c_big:
                s_callee_big[callee] = tuple(sorted(c_big))

            c_reprof = (
                frozenset(off for off, _ in cmd.get('reprofile_sites', ()))
                if cmd is not None else
                frozenset()
            )
            c_despec = (frozenset(cmd.get('despecialized', ())) - c_reprof) if cmd is not None else frozenset()
            if c_despec:
                s_callee_despec[callee] = tuple(sorted(c_despec))

            c_md = frozenset(cmd.get('managed_dict_sites', ())) if cmd is not None else frozenset()
            if c_md:
                s_callee_md[callee] = tuple(sorted(c_md))

            c_rev = int(cmd.get('splice_rev', 0)) if cmd is not None else 0
            if c_rev:
                s_callee_rev[callee] = c_rev

            return RecordedProfile(
                theirs,
                resolve_code=runtime.resolve_code,
                big_ints=c_big,
                despecialized=c_despec,
                managed_dict=c_md,
            )

        from ..runtime.compiling import Inputs  # noqa: PLC0415
        from ..runtime.compiling import plan_sites  # noqa: PLC0415
        from .reloc import UncacheableError  # noqa: PLC0415
        from .reloc import compile_relocatable  # noqa: PLC0415

        if self._worker_pool is None:
            from ...mir.backend import InsMemoCache  # noqa: PLC0415

            ins_memos: InsMemoCache | None = burst[InsMemoCache]
        else:
            ins_memos = None

        enable_self = runtime.self_accel and is_scratch_thread()
        try:
            if enable_self:
                _rt.set_thread_self_accel(True, enqueue=self.self_enqueue and not is_self)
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
                    profiles=spliced_profile,
                    recording=None,
                    dicts=dicts,
                    site_plans=s_site_plans,
                    observed=plan.observed,
                    despecialize=plan.despecialize,
                    big_ints=plan.big_ints,
                    managed_dict=plan.managed_dict,
                    spliced=spliced,
                    use_deps=plan.use_deps,
                )
                artifact = compile_relocatable(
                    code,
                    made,
                    target=self._target() if self.config.target_cpu_caps is not None else None,
                    direct_entries=self.direct_entries,
                    memory_model=self.memory_model,
                    settled=plan.settled,
                    use_deps=plan.use_deps,
                    reloc_worker=self._worker_pool,
                    cache_store=self.router,
                    read_only=self.config.read_only,
                    ins_memos=ins_memos,
                )
                if self.config.epoch is not None:
                    artifact = dc.replace(artifact, epoch=self.config.epoch)

                return 'ok', _ScratchRelocData(
                    artifact=artifact,
                    site_plans=s_site_plans,
                    callees=s_callees,
                    callee_big_ints=s_callee_big,
                    callee_despecialized=s_callee_despec,
                    callee_managed_dict=s_callee_md,
                    callee_splice_rev=s_callee_rev,
                    waited_for=s_waited,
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
            _rt.set_thread_self_accel(True, enqueue=self.self_enqueue and not is_self)
            _rt.set_thread_disabled(False)
        try:
            loaded = materialize_artifact(
                data.artifact,
                code,
                own_globals=dicts[0] if dicts is not None else None,
                own_builtins=dicts[1] if dicts is not None else None,
                direct_entries=self.direct_entries,
                memory_model=self.memory_model,
                target=self._target(),
                profile_store=store,
                verify_epoch=(self.config.epoch is None),
                cache_store=self.router,
                read_only=self.config.read_only,
                helpers_cache=self.helpers_cache,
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
        target_store, prov = self.router.store_for_code(code, dicts, for_write=True)
        should_save = (
            target_store is not None and
            not target_store.read_only and
            elapsed_local >= self.config.min_compile_seconds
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

        return 'ok', _CleanRelocData(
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

    def _finish_reloc_on_clean(
            self,
            runtime: JitRuntime,
            code: types.CodeType,
            prev: ta.Mapping[str, ta.Any] | None,
            plan: Plan,
            clean: _CleanRelocData,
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

    def _compile_and_cache_single_pass(
            self,
            runtime: JitRuntime,
            worker: CompileWorker,
            job: CompileJob,
            prev: ta.Mapping[str, ta.Any] | None,
            plan: Plan,
    ) -> bool:
        """
        Single-pass relocatable compile: runs QBE ONCE, persists the `CachedArtifact` to disk, materializes it
        directly into `_rt.CodeMemory`, and attaches it to `code`. Falls back cleanly to `super()._compile` on any
        `UncacheableError` or `LoadError`.
        """

        code = job.code
        dicts = job.dicts
        is_self = job.is_self
        store_raw = prev.get('profile') if prev is not None else None
        need_store = not isinstance(store_raw, ProfileStore)

        from ...bytecode.codeattrs import warm_code_attrs  # noqa: PLC0415
        from ..lifting.tracking import SplicedSites  # noqa: PLC0415

        t0 = time.perf_counter()
        self._ensure_compiler_loaded(runtime, run_clean=worker.run_clean, include_backend=self._worker_pool is None)

        need_warm_readers = self.router.needs_warm_readers()

        def _prep_clean() -> ProfileStore:
            warm_code_attrs(code)
            if need_warm_readers:
                self.router.warm_readers()
            return ProfileStore() if need_store else ta.cast(ProfileStore, store_raw)

        store: ProfileStore = worker.run_clean(_prep_clean)
        if self.direct_entries:
            ensure_cached_entry_stubs(
                self.router,
                target=self._target(),
                read_only=self.config.read_only,
                run_scratch=worker.run_scratch,
                run_clean=worker.run_clean,
                worker=self._worker_pool,
            )

        spliced = SplicedSites(plan.quiet)
        if self._worker_pool is not None:
            self._worker_pool.set_run_clean(runtime.run_on_clean_runner)

        def _commit_and_finish_reloc(raw: tuple[str, ta.Any]) -> tuple[str, ta.Any]:
            st, pl = self._commit_reloc_result(
                raw, code, dicts, store, t0, runtime=runtime, is_self=is_self,
            )
            if st == 'internal':
                exc_name, tb_str = pl
                self._record_uncacheable(f'internal:{exc_name}')
                if len(self._cache_errors) < 16:
                    self._cache_errors.append((code.co_qualname, str(tb_str)))
                return st, None
            if st != 'ok':
                return st, pl
            clean: _CleanRelocData = pl
            if clean.saved_ok:
                with self._stats_lock:
                    self.stats.saved += 1
                    self.stats.save_seconds += clean.save_dt
                if self.config.use_profiles:
                    self._save_profile_on_clean(code, store, dicts, runtime)
            wake_self, to_wake = self._finish_reloc_on_clean(runtime, code, prev, plan, clean, is_self=is_self)
            return 'ok', (wake_self, to_wake)

        status, payload = worker.run_scratch_scoped(
            lambda burst: self._run_reloc_scratch_compile(runtime, job, plan, store, spliced, burst),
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

    def _persist_from_metadata(
            self,
            runtime: JitRuntime,
            worker: CompileWorker,
            job: CompileJob,
            md: ta.Mapping[str, ta.Any],
    ) -> None:
        if md.get('counted_sites') or md.get('reprofile_sites'):
            return
        code = job.code
        dicts = job.dicts
        is_self = job.is_self
        self._ensure_compiler_loaded(runtime, run_clean=worker.run_clean, include_backend=self._worker_pool is None)
        worker.run_clean(self.router.warm_readers)
        target_store, prov = worker.run_clean(lambda: self.router.store_for_code(code, dicts, for_write=True))
        if target_store is None or target_store.read_only:
            return
        t0 = time.perf_counter()
        epoch_override = self.config.epoch
        if self._worker_pool is not None:
            self._worker_pool.set_run_clean(runtime.run_on_clean_runner)

        def _persist_on_scratch(burst: ScopedStore) -> tuple[str, ta.Any]:
            from ..runtime.compiling import made_from  # noqa: PLC0415
            from .reloc import UncacheableError  # noqa: PLC0415
            from .reloc import compile_relocatable  # noqa: PLC0415

            if self._worker_pool is None:
                from ...mir.backend import InsMemoCache  # noqa: PLC0415

                ins_memos: InsMemoCache | None = burst[InsMemoCache]
            else:
                ins_memos = None

            enable_self = runtime.self_accel and is_scratch_thread()
            try:
                if enable_self:
                    _rt.set_thread_self_accel(True, enqueue=self.self_enqueue and not is_self)
                    _rt.set_thread_disabled(False)
                try:
                    made = made_from(md, dicts=dicts, resolve_code=runtime.resolve_code)
                    if made.recording is not None:
                        return 'skip', ''
                    artifact = compile_relocatable(
                        code,
                        made,
                        target=self._target() if self.config.target_cpu_caps is not None else None,
                        direct_entries=self.direct_entries,
                        memory_model=self.memory_model,
                        settled=bool(md.get('settled', True)),
                        use_deps=bool(md.get('use_deps', True)),
                        reloc_worker=self._worker_pool,
                        cache_store=self.router,
                        read_only=self.config.read_only,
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
                self.stats.saved += 1
                self.stats.save_seconds += time.perf_counter() - t0

            if self.config.use_profiles and isinstance(md.get('profile'), ProfileStore):
                self._save_profile(code, md['profile'], dicts, runtime, run_clean=worker.run_clean)
        elif st in ('uncacheable', 'error'):
            self._record_uncacheable(msg)

    def _save_profile_on_clean(
            self,
            code: types.CodeType,
            store: ProfileStore,
            dicts: tuple[dict, dict] | None,
            runtime: JitRuntime,
    ) -> None:
        from .profiles import serialize_profile  # noqa: PLC0415

        target_store, prov = self.router.store_for_code(code, dicts, for_write=True)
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
                self.stats.profile_saved += 1

    def _save_profile(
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
            run_clean(lambda: self.router.store_for_code(code, dicts, for_write=True))
            if run_clean is not None else
            self.router.store_for_code(code, dicts, for_write=True)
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
                self.stats.profile_saved += 1


##
# Registration & Eager Boot-Time Preloader


def register_engine(config: CacheConfig | VaultConfig | None = None, *, name: str = 'hir-cached') -> CachingHirEngine:
    """
    Create and register a `CachingHirEngine` inside `paal.engines` so `paal.install(engine=name, ...)` works
    directly without modifying any file under `paal/`.
    """

    eng = CachingHirEngine(config)
    _paal_engines.register_engine(name, eng, spec=f'{__name__}:CachingHirEngine')
    return eng


_HEAPTYPE_FLAG = 1 << 9


_MISSING_ATTR: object = object()


def _try_preseed_dataclass_keys(cls: type) -> bool:
    """
    Safely pre-seed CPython 3.15's split-table `_ht_cached_keys` for a pure Python `@dataclass` at boot time
    WITHOUT executing ANY Python code (`__new__`, `__init__`, `__setattr__`, or `__del__`).

    Python's `@dataclass` attaches its generated `__init__` via `exec()` AFTER `type_new`, so CPython leaves
    `_ht_cached_keys = NULL` until the first instance is constructed. By allocating one shell instance via pure-C
    `object.__new__(cls)` and populating declared fields via pure-C `object.__setattr__(inst, name, None)` (strictly
    for pure heap types inheriting `object` with zero `__del__`, `__slots__`, or data descriptors), boot-time
    `preload_modules` can immediately validate & attach `@dataclass` methods before the first instance exists!
    """

    td = type.__dict__['__dict__'].__get__(cls)
    fields = td.get('__dataclass_fields__')
    if type(fields) is not dict or not fields:
        return False
    mro = type.__dict__['__mro__'].__get__(cls)
    if mro[-1] is not object:
        return False

    for base in mro[:-1]:
        if not (base.__flags__ & _HEAPTYPE_FLAG):
            return False
        btd = type.__dict__['__dict__'].__get__(base)
        if '__del__' in btd or '__slots__' in btd:
            return False

    field_type_marker = getattr(dc, '_FIELD', None)
    names: list[str] = []
    for fname, fobj in fields.items():
        if type(fname) is not str:
            continue
        if field_type_marker is not None and getattr(fobj, '_field_type', None) is not field_type_marker:
            continue
        is_descr = False
        for base in mro[:-1]:
            btd = type.__dict__['__dict__'].__get__(base)
            bval = btd.get(fname, _MISSING_ATTR)
            if bval is not _MISSING_ATTR and hasattr(type(bval), '__set__'):
                is_descr = True
                break

        if not is_descr:
            names.append(fname)

    if not names:
        return False
    # Skip if `_ht_cached_keys` is already populated for this class!
    if _rt.plan_instance_attr(cls, sys.intern(names[0])) is not None:
        return False

    try:
        inst: object = object.__new__(cls)
        for fname in names:
            object.__setattr__(inst, fname, None)
        del inst
    except Exception:  # noqa: BLE001
        return False

    return True


def collect_module_codes(
        module_prefixes: ta.Sequence[str],
        *,
        warm_dataclasses: bool = False,
) -> list[tuple[types.CodeType, tuple[dict[str, ta.Any], dict[str, ta.Any]]]]:
    """
    Walk already-imported modules matching `module_prefixes` via raw `__dict__` access ONLY (zero imports,
    zero `getattr`, zero heap scans!) and return `(code, (globals_dict, builtins_dict))` pairs.
    """

    import builtins  # noqa: PLC0415

    bdict = builtins.__dict__
    seen: set[int] = set()
    out: list[tuple[types.CodeType, tuple[dict[str, ta.Any], dict[str, ta.Any]]]] = []

    def visit_func(fn: types.FunctionType) -> None:
        c = fn.__code__
        if id(c) in seen:
            return
        seen.add(id(c))
        g = fn.__globals__
        if type(g) is dict:
            out.append((c, (g, bdict)))

    def visit_class(root_cls: type, mod_name: str) -> None:
        stack: list[tuple[type, int]] = [(root_cls, 0)]
        while stack:
            cls, depth = stack.pop()
            if depth > 4:
                continue
            # Only walk classes defined in this module to avoid revisiting imported stdlib classes repeatedly.
            if type.__dict__['__module__'].__get__(cls) != mod_name:
                continue
            if warm_dataclasses:
                _try_preseed_dataclass_keys(cls)
            td = type.__dict__['__dict__'].__get__(cls)
            for val in td.copy().values():
                vtp = type(val)
                if vtp is types.FunctionType:
                    visit_func(val)

                elif vtp is classmethod:
                    inner = classmethod.__dict__['__func__'].__get__(val)
                    if type(inner) is types.FunctionType:
                        visit_func(inner)

                elif vtp is staticmethod:
                    inner = staticmethod.__dict__['__func__'].__get__(val)
                    if type(inner) is types.FunctionType:
                        visit_func(inner)

                elif vtp is property or issubclass(vtp, property):
                    fget = property.fget.__get__(val)  # type: ignore[union-attr]
                    fset = property.fset.__get__(val)  # type: ignore[union-attr]
                    if type(fget) is types.FunctionType:
                        visit_func(fget)
                    if type(fset) is types.FunctionType:
                        visit_func(fset)

                elif vtp is functools.cached_property or issubclass(vtp, functools.cached_property):
                    od = object.__getattribute__(val, '__dict__')
                    if type(od) is dict and type(od.get('func')) is types.FunctionType:
                        visit_func(od['func'])

                elif issubclass(vtp, type):
                    stack.append((val, depth + 1))

    for mname, mod in list(sys.modules.items()):
        if type(mod) is not types.ModuleType:
            continue
        if not any(mname == p or mname.startswith(p + '.') for p in module_prefixes):
            continue
        md = mod.__dict__
        if type(md) is not dict:
            continue

        for val in list(md.values()):
            vtp = type(val)
            if vtp is types.FunctionType:
                if val.__module__ == mname:
                    visit_func(val)

            elif issubclass(vtp, type):
                visit_class(val, mname)

    return out


def preload_modules(
        engine: CachingHirEngine,
        module_prefixes: ta.Sequence[str],
        *,
        runtime: JitRuntime | None = None,
        workers: int = 1,
        warm_dataclasses: bool = True,
        self_accel: bool = False,
        bootstrap_vault: bool = False,
        compiler_prefixes: ta.Sequence[str] = (),
) -> dict[str, int]:
    """
    Eagerly load, validate, materialize, and attach all cached artifacts for already-imported modules matching
    `module_prefixes`. Ideal for boot-time pre-warming of `paal`'s own compiler (`('paal.qbe', 'paal.asm',
    'paal.mir', 'paal.hir', 'paal.cpy', 'paal.bytecode', 'paal.sites')`) right after `paal.install()`.

    When `bootstrap_vault=True`, first loads `<root>.hir.vault` interpreted so Vault's own decode/validate/materialize
    functions attach as `CODE_READY`, then runs the remaining `module_prefixes` with `self_accel=True`
    (`set_thread_self_accel(True, enqueue=False)`) so Vault uses its own compiled code to load the rest.

    On free-threaded CPython 3.15t, passing `workers=4` parallelizes SHA-256 hashing, decompression, validation,
    and `CodeMemory` materialization across threads with no GIL contention!
    """

    if runtime is None:
        from ... import runtime as _paal_runtime  # noqa: PLC0415

        runtime = _paal_runtime._RUNTIME  # noqa: SLF001

    # Disable JIT hook on the calling thread while setting up preload (preserving any outer disabled state so
    # callers like `paal.install()` keep their own disabled boundary intact).
    prev_disabled = _rt.is_thread_disabled()
    if not prev_disabled:
        _rt.set_thread_disabled(True)
    try:
        vault_bootstrapped = 0
        boot_stubs_from_cache = 0
        boot_loaded_ids: set[int] = set()
        if bootstrap_vault:
            vault_pairs = collect_module_codes((_VAULT_MOD_PREFIX,), warm_dataclasses=warm_dataclasses)
            pre_ready = {id(c) for c, _ in vault_pairs if _rt.get_code_state(c)['state'] == 'READY'}
            boot_res = preload_modules(
                engine,
                (_VAULT_MOD_PREFIX,),
                runtime=runtime,
                workers=1,
                warm_dataclasses=warm_dataclasses,
                self_accel=False,
                bootstrap_vault=False,
            )
            vault_bootstrapped = boot_res['loaded']
            boot_stubs_from_cache = boot_res['stubs_from_cache']
            if vault_bootstrapped > 0:
                boot_loaded_ids = {
                    id(c) for c, _ in vault_pairs
                    if id(c) not in pre_ready and _rt.get_code_state(c)['state'] == 'READY'
                }
            if vault_bootstrapped > 0 or pre_ready:
                self_accel = True

        tgt = engine._target()  # noqa: SLF001
        stubs_from_cache = bool(boot_stubs_from_cache)
        if engine.direct_entries:
            _, hit_stubs = ensure_cached_entry_stubs(
                engine.router,
                target=tgt,
                read_only=engine.config.read_only,
                worker=engine._worker_pool,  # noqa: SLF001
            )
            stubs_from_cache = stubs_from_cache or hit_stubs
            engine.helpers_cache.get(
                tgt,
                direct_entries=True,
                store=engine.router,
                read_only=engine.config.read_only,
                worker=engine._worker_pool,  # noqa: SLF001
            )
        else:
            engine.helpers_cache.get(
                tgt,
                direct_entries=False,
                store=engine.router,
                read_only=engine.config.read_only,
                worker=engine._worker_pool,  # noqa: SLF001
            )

        pairs = collect_module_codes(module_prefixes, warm_dataclasses=warm_dataclasses)
        info_by_pack_dir: dict[str, tuple[set[str], set[str] | None]] = {}
        union_by_dirs: dict[tuple[str, ...], tuple[set[str], set[str] | None]] = {}
        stores_by_root_pkg: dict[str, tuple[ta.Any, ...]] = {}
        pair_stores: list[
            tuple[types.CodeType, tuple[dict[str, ta.Any], dict[str, ta.Any]], set[str] | None, set[str] | None]
        ] = []
        boot_overlap = 0
        for code, dicts in pairs:
            if _rt.get_code_state(code)['state'] == 'READY':
                if id(code) in boot_loaded_ids:
                    boot_overlap += 1
                continue
            mname = dicts[0].get('__name__') if type(dicts[0]) is dict else None
            if type(mname) is str and mname and mname != '__main__':
                rpkg = mname.partition('.')[0]
                sts = stores_by_root_pkg.get(rpkg)
                if sts is None:
                    sts = engine.router.read_stores_for_code(code, dicts)
                    stores_by_root_pkg[rpkg] = sts
            else:
                sts = engine.router.read_stores_for_code(code, dicts)
            if not sts:
                pair_stores.append((code, dicts, None, None))
                continue
            dir_key = tuple(s.pack_dir for s in sts)
            uinfo = union_by_dirs.get(dir_key)
            if uinfo is None:
                ukeys: set[str] = set()
                uqnames: set[str] | None = set()
                for s in sts:
                    sinfo = info_by_pack_dir.get(s.pack_dir)
                    if sinfo is None:
                        sinfo = s.list_code_keys_and_qualnames(cpu_caps=tgt.effective_cpu_caps)
                        info_by_pack_dir[s.pack_dir] = sinfo
                    ukeys.update(sinfo[0])
                    if uqnames is not None:
                        if sinfo[1] is None:
                            uqnames = None
                        else:
                            uqnames.update(sinfo[1])
                uinfo = (ukeys, uqnames)
                union_by_dirs[dir_key] = uinfo
            pair_stores.append((code, dicts, uinfo[0], uinfo[1]))

        use_self_accel = bool(self_accel) and _rt.is_installed()

        def compiler_hit(globs: dict[str, ta.Any]) -> bool:
            mod = globs.get('__name__') if type(globs) is dict else None
            if type(mod) is not str or mod == _VAULT_MOD_PREFIX or mod.startswith(_VAULT_MOD_PREFIX + '.'):
                return False
            return any(mod == p or mod.startswith(p + '.') for p in compiler_prefixes)

        prime_loaded = prime_skipped = prime_missing = prime_compiler = 0
        if use_self_accel and runtime.hookless_session.is_active() and pair_stores:
            # In hookless mode, bootstrapped vault functions need one `PY_START` encounter + `swap_vectorcalls()`
            # before they dispatch natively via `vectorcall_entry`. Prime on the first cache hit and swap once so
            # every remaining artifact (and every preload worker thread) executes Vault's native code immediately.
            split_idx = 0
            _rt.set_thread_self_accel(True, enqueue=False)
            _rt.set_thread_disabled(False)
            try:
                for i, (code, dicts, kset, qset) in enumerate(pair_stores):
                    split_idx = i + 1
                    if not kset or (qset is not None and code.co_qualname not in qset):
                        prime_missing += 1
                        continue
                    digest = code_digest(code)
                    key = digest.hex()
                    if key not in kset:
                        prime_missing += 1
                        continue
                    if engine.try_load_code(code, dicts, runtime=runtime, is_preload=True, digest=digest, key=key):
                        prime_loaded += 1
                        prime_compiler += compiler_hit(dicts[0])
                        break
                    prime_skipped += 1
            finally:
                _rt.set_thread_disabled(True)
                _rt.set_thread_self_accel(False)
            if prime_loaded > 0 and _rt.pending_swaps() > 0:
                runtime.flush_swaps()
            pair_stores = pair_stores[split_idx:]

        def load_chunk(
                chunk: list[
                    tuple[
                        types.CodeType,
                        tuple[dict[str, ta.Any], dict[str, ta.Any]],
                        set[str] | None,
                        set[str] | None,
                    ]
                ],
                *,
                accel: bool,
                commit_clean: ta.Callable[[ta.Callable[[], ta.Any]], ta.Any] | None = None,
        ) -> tuple[int, int, int, int]:
            if accel:
                _rt.set_thread_self_accel(True, enqueue=False)
                _rt.set_thread_disabled(False)

            try:
                loc_loaded = loc_skipped = loc_missing = loc_compiler = 0
                for code, dicts, kset, qset in chunk:
                    if not kset or (qset is not None and code.co_qualname not in qset):
                        loc_missing += 1
                        continue
                    digest = code_digest(code)
                    key = digest.hex()
                    if key not in kset:
                        loc_missing += 1
                        continue

                    if engine.try_load_code(
                            code,
                            dicts,
                            runtime=runtime,
                            is_preload=True,
                            digest=digest,
                            key=key,
                            commit_clean=commit_clean,
                    ):
                        loc_loaded += 1
                        loc_compiler += compiler_hit(dicts[0])
                    else:
                        loc_skipped += 1

                return loc_loaded, loc_skipped, loc_missing, loc_compiler
            finally:
                if accel:
                    _rt.set_thread_disabled(True)
                    _rt.set_thread_self_accel(False)

        n_workers = max(1, min(workers, 8))
        if not pair_stores:
            loaded = skipped = missing = compiler = 0
        else:
            # Always isolate artifact decompression, unmarshaling, and validation onto ephemeral scratch `_thread`
            # workers that clone only surviving metadata onto `paal-clean` (or the calling main thread when
            # `compile_workers <= 1`) and call `exit_scratch_thread()` before exit, so peak unmarshal mimalloc GC
            # segments are returned to the OS rather than pinned across preload worker heaps forever.
            import _thread  # noqa: PLC0415

            n_spawn = 1 if (n_workers <= 1 or len(pair_stores) < 64) else n_workers
            step = (len(pair_stores) + n_spawn - 1) // n_spawn
            chunks = [pair_stores[i:i + step] for i in range(0, len(pair_stores), step)]
            results: list[tuple[int, int, int, int] | None] = [None] * len(chunks)
            errors: list[BaseException] = []
            clean_runner = runtime.clean_runner
            if clean_runner is not None:
                dones = [_thread.allocate_lock() for _ in chunks]
                for lk in dones:
                    lk.acquire()

                def _worker_entry(
                        idx: int,
                        ch: list[
                            tuple[
                                types.CodeType,
                                tuple[dict[str, ta.Any], dict[str, ta.Any]],
                                set[str] | None,
                                set[str] | None,
                            ]
                        ],
                        done_lk: ta.Any,
                ) -> None:
                    _rt.set_thread_disabled(True)
                    enter_scratch_thread()
                    try:
                        results[idx] = load_chunk(ch, accel=use_self_accel, commit_clean=clean_runner.run)
                    except BaseException as exc:  # noqa: BLE001
                        errors.append(exc)
                    finally:
                        ch = []  # noqa: F841
                        exit_scratch_thread()
                        done_lk.release()

                _rt.disable_code(_worker_entry.__code__)
                for i, ch in enumerate(chunks):
                    _thread.start_new_thread(_worker_entry, (i, ch, dones[i]))
                for lk in dones:
                    lk.acquire()
                    lk.release()
            else:
                # No dedicated `paal-clean` thread (`compile_workers <= 1`): service clean-heap metadata clones on
                # the calling main thread while ephemeral scratch workers decompress/unmarshal/materialize.
                req_mu = _thread.allocate_lock()
                wake = _thread.allocate_lock()
                wake.acquire()
                pending: list[tuple[ta.Callable[[], ta.Any], list[ta.Any], ta.Any]] = []
                remaining = len(chunks)

                def _main_commit(fn: ta.Callable[[], ta.Any]) -> ta.Any:
                    reply_lk = _thread.allocate_lock()
                    reply_lk.acquire()
                    box: list[ta.Any] = [None, None]
                    req_mu.acquire()
                    pending.append((fn, box, reply_lk))
                    if wake.locked():
                        wake.release()
                    req_mu.release()
                    reply_lk.acquire()
                    reply_lk.release()
                    res_val, err_val = box[0], box[1]
                    box[0] = None
                    box[1] = None
                    if err_val is not None:
                        raise err_val
                    return res_val

                def _worker_entry_local(
                        idx: int,
                        ch: list[
                            tuple[
                                types.CodeType,
                                tuple[dict[str, ta.Any], dict[str, ta.Any]],
                                set[str] | None,
                                set[str] | None,
                            ]
                        ],
                ) -> None:
                    nonlocal remaining
                    _rt.set_thread_disabled(True)
                    enter_scratch_thread()
                    try:
                        results[idx] = load_chunk(ch, accel=use_self_accel, commit_clean=_main_commit)
                    except BaseException as exc:  # noqa: BLE001
                        errors.append(exc)
                    finally:
                        ch = []  # noqa: F841
                        exit_scratch_thread()
                        req_mu.acquire()
                        remaining -= 1
                        if wake.locked():
                            wake.release()
                        req_mu.release()

                _rt.disable_code(_main_commit.__code__)
                _rt.disable_code(_worker_entry_local.__code__)
                for i, ch in enumerate(chunks):
                    _thread.start_new_thread(_worker_entry_local, (i, ch))

                while True:
                    req_mu.acquire()
                    batch = pending[:]
                    pending.clear()
                    done_all = remaining == 0 and not batch
                    req_mu.release()
                    for cfn, cbox, rlk in batch:
                        try:
                            cbox[0] = cfn()
                        except BaseException as exc:  # noqa: BLE001
                            cbox[1] = exc
                        finally:
                            rlk.release()
                    if done_all:
                        break
                    if not batch:
                        wake.acquire()

            if errors:
                raise errors[0]
            loaded = sum(r[0] for r in results if r is not None)
            skipped = sum(r[1] for r in results if r is not None)
            missing = sum(r[2] for r in results if r is not None)
            compiler = sum(r[3] for r in results if r is not None)

        if use_self_accel and runtime.hookless_session.is_active() and _rt.pending_swaps() > 0:
            runtime.flush_swaps()

        return {
            'total_codes': len(pairs),
            'loaded': boot_overlap + prime_loaded + loaded,
            'skipped': prime_skipped + skipped,
            'missing': prime_missing + missing,
            'stubs_from_cache': int(stubs_from_cache),
            'vault_bootstrapped': vault_bootstrapped,
            'compiler_loaded': prime_compiler + compiler,
        }
    finally:
        if not prev_disabled:
            _rt.set_thread_disabled(False)
