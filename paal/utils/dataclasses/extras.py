"""Extra options for dataclass machinery, *not* intended for use outside the paal codebase."""
import dataclasses as dc


##


@dc.dataclass(frozen=True, kw_only=True)
class ClassExtraOptions:
    cache_hash: bool | None = None


@dc.dataclass(frozen=True, kw_only=True)
class FieldExtraOptions:
    pass


##


_EXTRA_OPTIONS_ATTR = '__paal_dataclass_extra__'
