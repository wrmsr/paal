import dataclasses as dc
import typing as ta


##


CONFIG_ENV_VAR = 'PAAL_CONFIG'

MemoryModel: ta.TypeAlias = ta.Literal['strict', 'relaxed']
MEMORY_MODELS: tuple[MemoryModel, ...] = ('strict', 'relaxed')
DEFAULT_MEMORY_MODEL: MemoryModel = 'strict'


@dc.dataclass(frozen=True, kw_only=True)
class CodeReclaimConfig:
    enabled: bool | None = None
    max_code_bytes: int | None = None
    high_watermark_bytes: int | None = None
    low_watermark_bytes: int | None = None
    evict_idle_s: float | None = None


@dc.dataclass(frozen=True, kw_only=True)
class DebugConfig:
    sync: bool = False
    raise_on_error: bool = False
    compile_under_monitoring: bool = False
    run_under_monitoring: bool = False


@dc.dataclass(frozen=True, kw_only=True)
class VaultConfig:
    enabled: bool = True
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
    single_pass: bool = True
    use_profiles: bool = True
    include_modules: tuple[str, ...] | None = None
    exclude_modules: tuple[str, ...] = ()
    min_compile_seconds: float = 0.0
    flush_entries: int = 32
    flush_bytes: int = 262_144
    compact_threshold: int = 6
    auto_compact: bool = True
    max_package_bytes: int = 0
    max_variants: int = 4
    epoch: str | None = None
    epoch_mode: ta.Literal['fast', 'content'] = 'fast'
    use_reloc_worker: bool = False
    worker_preload_cache: bool = False
    preload_self: bool = False
    preload_modules: tuple[str, ...] = ()
    preload_workers: int = 1
    # Keep compiling compiler code after a successful self preload. An empty preload always trains live.
    adaptive_self: bool = False
    # Defer importing/warming/preloading compiler packages until the first Vault cache miss.
    # When `None`, defaults to `bool(use_reloc_worker)`.
    lazy_compiler: bool | None = None

    @property
    def effective_lazy_compiler(self) -> bool:
        if self.lazy_compiler is not None:
            return bool(self.lazy_compiler)
        return bool(self.use_reloc_worker)


@dc.dataclass(frozen=True, kw_only=True)
class InstallConfig:
    engine: str | None = None
    hookless: bool | None = None
    direct_entries: bool | None = None
    memory_model: MemoryModel | None = None
    threshold: int | None = None
    call_stats: bool | None = None
    compile_workers: int | None = None
    self_accel: bool | None = None
    self_threshold: int | None = None
    self_interleave: int | None = None
    self_max_bytecode: int | None = None
    self_packages: tuple[str, ...] | None = None
    max_bytecode: int | None = None
    reclaim: CodeReclaimConfig | None = None
    debug: DebugConfig | None = None
    vault: VaultConfig | None = None


Config = InstallConfig
