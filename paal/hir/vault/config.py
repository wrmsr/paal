"""
Configuration (`CacheConfig`) and observable statistics (`CacheStats`) for `CachingHirEngine`.

Kept free of heavy compiler imports so warm Vault restarts (`lazy_compiler=True`) stay thin.
"""
import typing as ta

from ...config import VaultConfig
from ...utils import dataclasses as dc
from .epoch import EpochMode
from .routing import VaultRouterConfig
from .store import PackBatchConfig
from .store import PackCompactionConfig
from .store import PackStoreConfig
from .store import PackStoreIdentity


##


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
