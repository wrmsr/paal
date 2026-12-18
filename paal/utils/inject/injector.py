import abc
import typing as ta

from .. import check
from ..abstract import Abstract
from ..maybes import Maybe
from .elements import CollectedElements
from .elements import Elemental
from .elements import as_elements
from .elements import collect_elements
from .inspect import KwargsTarget
from .keys import Key
lazy from .impl import injector as _injector


T = ta.TypeVar('T')


##


class Injector(Abstract):
    @abc.abstractmethod
    def try_provide(self, key: ta.Any) -> Maybe[ta.Any]:
        raise NotImplementedError

    @abc.abstractmethod
    def provide(self, key: ta.Any) -> ta.Any:
        raise NotImplementedError

    @abc.abstractmethod
    def provide_kwargs(self, kt: KwargsTarget) -> ta.Mapping[str, ta.Any]:
        raise NotImplementedError

    @abc.abstractmethod
    def inject(self, obj: ta.Any) -> ta.Any:
        raise NotImplementedError

    def __getitem__(
            self,
            target: Key[T] | type[T],
    ) -> T:
        return self.provide(target)


##


@ta.overload
def create_injector(
        es: CollectedElements,
        /,
        *,
        parent: Injector | None = None,
) -> Injector:
    ...


@ta.overload
def create_injector(
        *es: Elemental,
        parent: Injector | None = None,
) -> Injector:
    ...


def create_injector(*args: ta.Any, parent: Injector | None = None) -> Injector:
    ce: CollectedElements
    if len(args) == 1 and isinstance(args[0], CollectedElements):
        ce = args[0]
    elif any(isinstance(a, CollectedElements) for a in args):
        check.arg(len(args) == 1)
        ce = args[0]
    else:
        ce = collect_elements(as_elements(*args))
    return _injector.create_injector_impl(ce, parent)
