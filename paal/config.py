import dataclasses as dc
import typing as ta


##


CONFIG_ENV_VAR = 'PAAL_CONFIG'

MemoryModel: ta.TypeAlias = ta.Literal['strict', 'relaxed']
MEMORY_MODELS: tuple[MemoryModel, ...] = ('strict', 'relaxed')
DEFAULT_MEMORY_MODEL: MemoryModel = 'strict'

SelfAccelMode: ta.TypeAlias = ta.Literal['off', 'prepack', 'dynamic']
SELF_ACCEL_MODES: tuple[SelfAccelMode, ...] = ('off', 'prepack', 'dynamic')
DEFAULT_DEV_SELF_ACCEL: SelfAccelMode = 'off'
DEFAULT_RELEASE_SELF_ACCEL: SelfAccelMode = 'prepack'


def is_installed_release() -> bool:
    """Return True when running from a stamped distribution (`__about__.__revision__` set), False in dev checkouts."""

    from . import __about__  # noqa: PLC0415

    return bool(__about__.__revision__)


def normalize_self_accel(value: SelfAccelMode | bool) -> SelfAccelMode:
    """Normalize `self_accel` (`'off' | 'prepack' | 'dynamic'` or legacy `bool`) to `SelfAccelMode`."""

    if type(value) is bool:
        return 'dynamic' if value else 'off'
    if value in SELF_ACCEL_MODES:
        return value
    raise ValueError(f'self_accel must be one of {SELF_ACCEL_MODES!r} or bool, got {value!r}')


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


DEFAULT_RELEASE_VAULT_CONFIG = VaultConfig(
    enabled=True,
    use_bundled=True,
    read_only=True,
    use_reloc_worker=True,
    worker_preload_cache=True,
    preload_self=True,
    lazy_compiler=True,
    adaptive_self=False,
)


@dc.dataclass(frozen=True, kw_only=True)
class InstallConfig:
    engine: str | None = None
    hookless: bool | None = None
    direct_entries: bool | None = None
    memory_model: MemoryModel | None = None
    threshold: int | None = None
    call_stats: bool | None = None
    compile_workers: int | None = None
    self_accel: SelfAccelMode | bool | None = None
    self_threshold: int | None = None
    self_interleave: int | None = None
    self_max_bytecode: int | None = None
    self_packages: tuple[str, ...] | None = None
    max_bytecode: int | None = None
    reclaim: CodeReclaimConfig | None = None
    debug: DebugConfig | None = None
    vault: VaultConfig | None = None


Config = InstallConfig
