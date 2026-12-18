import typing as ta

from .. import check
from .. import dataclasses as dc
from .elements import Element
from .elements import Elemental
from .elements import Elements
from .elements import as_elements
from .keys import Key
from .keys import as_key


##


@ta.final
@dc.dataclass(frozen=True, slots=True)
@dc.class_options(cache_hash=True)
class Expose(Element):
    key: Key

    def __post_init__(self) -> None:
        object.__setattr__(self, 'key', as_key(self.key))


def expose(key: ta.Any) -> Expose:
    return Expose(as_key(key))


#


@ta.final
@dc.dataclass(frozen=True, slots=True)
class Private(Element):
    elements: Elements

    def __post_init__(self) -> None:
        check.isinstance(self.elements, Elements)


def private(*args: Elemental) -> Private:
    return Private(as_elements(*args))
