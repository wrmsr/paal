import dataclasses as dc


##


CONFIG_ENV_VAR = 'PAAL_CONFIG'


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
class InstallConfig:
    engine: str | None = None
    hookless: bool | None = None
    direct_entries: bool | None = None
    threshold: int | None = None
    call_stats: bool | None = None
    compile_workers: int | None = None
    self_accel: bool | None = None
    self_threshold: int | None = None
    self_interleave: int | None = None
    self_max_bytecode: int | None = None
    max_bytecode: int | None = None
    reclaim: CodeReclaimConfig | None = None
    debug: DebugConfig | None = None


Config = InstallConfig
