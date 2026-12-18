import typing as ta

from ... import dataclasses as dc
from ..api.configs import UniqueConfig
from ..api.types import MarshalerFactory
from ..api.types import UnmarshalerFactory


##


@ta.final
@dc.dataclass(frozen=True, slots=True)
class StandardMarshalerFactories(UniqueConfig):
    lst: tuple[MarshalerFactory, ...]

    def __post_init__(self) -> None:
        lst: ta.Any = self.lst
        if not isinstance(lst, tuple):
            object.__setattr__(self, 'lst', tuple(lst))


@ta.final
@dc.dataclass(frozen=True, slots=True)
class StandardUnmarshalerFactories(UniqueConfig):
    lst: tuple[UnmarshalerFactory, ...]

    def __post_init__(self) -> None:
        lst: ta.Any = self.lst
        if not isinstance(lst, tuple):
            object.__setattr__(self, 'lst', tuple(lst))
