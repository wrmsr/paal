import typing as ta

from .. import check
from .. import dataclasses as dc
from .elements import Element
from .keys import Key


##


@ta.final
@dc.dataclass(frozen=True, slots=True)
@dc.class_options(cache_hash=True)
class Eager(Element):
    key: Key

    _: dc.KW_ONLY

    priority: int = 0

    def __post_init__(self) -> None:
        check.isinstance(self.key, Key)
        check.isinstance(self.priority, int)
