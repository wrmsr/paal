from .utils import dataclasses as dc


##


CONFIG_ENV_VAR = 'PAAL_CONFIG'


@dc.dataclass(frozen=True, kw_only=True)
class Config:
    engine: str | None = None
    hookless: bool | None = None
    direct_entries: bool | None = None
    threshold: int | None = None
    compile_workers: int | None = None
    self_accel: bool | None = None
    reclaim_code: bool | None = None
    max_code_bytes: int | None = None
