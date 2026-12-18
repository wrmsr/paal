import typing as ta

from .. import check
from .. import dataclasses as dc
from .elements import Element
from .keys import Key
from .providers import Provider


##


@ta.final
@dc.dataclass(frozen=True, slots=True)
class Binding(Element):
    key: Key
    provider: Provider
    singleton: bool = False

    def __post_init__(self) -> None:
        check.isinstance(self.key, Key)
        check.isinstance(self.provider, Provider)
        check.isinstance(self.singleton, bool)
