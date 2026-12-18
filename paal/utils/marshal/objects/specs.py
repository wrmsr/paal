import typing as ta

from ... import dataclasses as dc
from ..api.specs import InternalSpec
from .api import DEFAULT_OBJECT_SPECIALS
from .api import ObjectSpecials
from .infos import FieldInfos


##


@ta.final
@dc.dataclass(frozen=True, kw_only=True, slots=True)
@dc.class_options(cache_hash=True)
class ObjectSpec(InternalSpec):
    """Direction-agnostic specification of an object's marshaling layout."""

    ty: type
    fields: FieldInfos

    specials: ObjectSpecials = DEFAULT_OBJECT_SPECIALS
    ignore_unknown: bool = False
    unwrap_if_single_field: ta.Literal['marshal', 'unmarshal', True, None] = None

    embeds: ta.Mapping[str, ObjectSpec] = dc.field(default_factory=frozendict)

    def __post_init__(self) -> None:
        if not isinstance(self.embeds, frozendict):
            object.__setattr__(self, 'embeds', frozendict(self.embeds))
