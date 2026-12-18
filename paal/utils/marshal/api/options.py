import collections.abc as cabc
import typing as ta

from ... import dataclasses as dc
from .configs import ConfigsGetter
from .configs import UniqueConfig


##


@ta.final
@dc.dataclass(frozen=True, kw_only=True, slots=True)
class MarshalOptions(UniqueConfig):
    """Per-call (or registry-default) runtime marshaling options."""

    # When False (default), bytes/bytearray are base64-encoded strings. When True, raw bytes/bytearray pass through.
    raw_bytes: bool = False

    # Concrete constructors used when unmarshaling abstract collection types.
    iterable_ctor: ta.Callable[[cabc.Iterable[ta.Any]], ta.Any] = list
    sequence_ctor: ta.Callable[[cabc.Iterable[ta.Any]], ta.Any] = list
    mutable_sequence_ctor: ta.Callable[[cabc.Iterable[ta.Any]], ta.Any] = list
    set_ctor: ta.Callable[[cabc.Iterable[ta.Any]], ta.Any] = set
    mutable_set_ctor: ta.Callable[[cabc.Iterable[ta.Any]], ta.Any] = set
    mapping_ctor: ta.Callable[[cabc.Mapping[ta.Any, ta.Any]], ta.Any] = dict
    mutable_mapping_ctor: ta.Callable[[cabc.Mapping[ta.Any, ta.Any]], ta.Any] = dict


DEFAULT_MARSHAL_OPTIONS: ta.Final = MarshalOptions()


def get_effective_options(
        configs: ConfigsGetter | None = None,
        options: MarshalOptions | None = None,
) -> MarshalOptions:
    if options is not None:
        return options
    if configs is not None and (cfg := configs().get(MarshalOptions)) is not None:
        return cfg
    return DEFAULT_MARSHAL_OPTIONS
