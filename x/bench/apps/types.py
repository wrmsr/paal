"""Core immutable configuration and workload data types for `x.bench.apps`."""
import dataclasses as dc
import typing as ta


WarmupMode: ta.TypeAlias = ta.Literal['cold', 'restart', 'bare', 'ceval', 'ro']
MemoryModel: ta.TypeAlias = ta.Literal['strict', 'relaxed']


##


@dc.dataclass(frozen=True, slots=True)
class WorkloadUnit:
    """One runnable unit of application work inside a benchmark cycle."""

    label: str
    fn: ta.Callable[[ta.Any], ta.Any]
    arg: ta.Any
    units: int = 1
    inner_duration_attr: str | None = None
    close: ta.Callable[[], None] | None = None
    check: ta.Callable[[ta.Any], None] | None = None


@dc.dataclass(frozen=True, slots=True)
class AppSpec:
    """Registry descriptor for an isolated application benchmark."""

    name: str
    group: str
    module: str
    description: str
    aliases: tuple[str, ...] = ()
    requirements_package: str | None = None
    uses_server_vcpu: bool = False
    supports_single_thread_profile: bool = True
    default_pair_window_s: float = 0.7
    default_limit_s: float = 220.0
    default_workers: int = 3
    default_no_proxy: bool = False


@dc.dataclass(frozen=True, kw_only=True, slots=True)
class EngineOptions:
    """PAAL JIT engine installation parameters shared by warmup and paired runners."""

    engine: str = 'hir'
    threshold: int = 10
    compile_workers: int = 3
    direct_entries: bool = True
    hookless: bool = False
    memory_model: MemoryModel = 'strict'
    self_accel: bool = True
    use_vault: bool = True
    use_bundled: bool = True
    preload_self: bool = True
    require_preload: bool = False
    read_only_vault: bool = False
    adaptive_self: bool = False
    use_reloc_worker: bool = False
    worker_preload_cache: bool = True
    preload_workers: int | None = None
    lazy_compiler: bool | None = None


@dc.dataclass(frozen=True, kw_only=True, slots=True)
class WarmupConfig:
    """Parameters for an uninterrupted foreground warmup/CPU trajectory run."""

    app: str
    mode: WarmupMode
    cache_dir: str | None = None
    limit_s: float = 220.0
    idle_streak: int = 12
    base_seconds: float = 7.0
    window_seconds: float = 1.0
    cpu_mask: tuple[int, ...] | None = None
    engine: EngineOptions = dc.field(default_factory=EngineOptions)


@dc.dataclass(frozen=True, kw_only=True, slots=True)
class PairedConfig:
    """Parameters for an alternating two-process settled paired timing run."""

    app: str
    cache_dir: str | None = None
    reps: int = 10
    window_s: float | None = None
    settle_window_s: float = 0.65
    settle_streak: int = 4
    settle_timeout_s: float = 210.0
    sample_seconds: float = 4.0
    sample_period_us: int = 701
    no_sampler: bool = False
    cpu_mask: tuple[int, ...] | None = None
    engine: EngineOptions = dc.field(default_factory=EngineOptions)
