import typing as ta

from .. import check
from .. import dataclasses as dc
from .. import reflect as rfl
from ..abstract import Abstract
from .inspect import KwargsTarget
from .keys import Key


##


class Provider(Abstract):
    pass


@ta.final
@dc.dataclass(frozen=True, slots=True)
@dc.class_options(cache_hash=True)
class FnProvider(Provider):
    fn: ta.Any

    def __post_init__(self) -> None:
        check.arg(callable(self.fn) or isinstance(self.fn, KwargsTarget))


@ta.final
@dc.dataclass(frozen=True, slots=True)
@dc.class_options(cache_hash=True)
class CtorProvider(Provider):
    """Functionally identical to `FnProvider`, limited to classes/generic aliases to communicate intent."""

    ty: ta.Any

    def __post_init__(self) -> None:
        check.arg(isinstance(self.ty, type) or rfl.is_simple_generic_alias_type(type(self.ty)))


@ta.final
@dc.dataclass(frozen=True, slots=True)
class ConstProvider(Provider):
    v: ta.Any


@ta.final
@dc.dataclass(frozen=True, slots=True)
@dc.class_options(cache_hash=True)
class LinkProvider(Provider):
    k: Key

    def __post_init__(self) -> None:
        check.isinstance(self.k, Key)
