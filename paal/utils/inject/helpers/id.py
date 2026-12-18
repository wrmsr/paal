import typing as ta

from ... import check
from ... import dataclasses as dc
from ..types import Tag


##


@ta.final
@dc.dataclass(frozen=True, slots=True)
@dc.class_options(cache_hash=True, terse_repr=True)
class Id:
    """A utility dataclass intended to be used as a key tag for disambiguation."""

    v: int

    _: dc.KW_ONLY

    tag: ta.Any = None

    def __post_init__(self) -> None:
        check.arg(not isinstance(self.tag, Tag))
