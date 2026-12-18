import itertools
import threading
import typing as ta

from ... import dataclasses as dc
from ..bindings import Binding
from ..eagers import Eager
from ..elements import Element
from ..injector import Injector
from ..keys import Key
from ..keys import as_key
from ..privates import Expose
from ..privates import Private
from .elements import ElementCollection
from .injector import InjectorImpl
from .injector import create_injector_impl
from .providers import InternalProvider
from .providers import ProviderImpl


##


_PRIVATE_COUNT = itertools.count()
_PRIVATE_COUNT_LOCK = threading.Lock()


def _next_private_id() -> int:
    with _PRIVATE_COUNT_LOCK:
        return next(_PRIVATE_COUNT)


@ta.final
@dc.dataclass(frozen=True, slots=True)
class PrivateInjectorId:
    id: int


##


@ta.final
@dc.dataclass(frozen=True, eq=False, slots=True)
class PrivateInjectorProviderImpl(ProviderImpl):
    id: PrivateInjectorId
    ec: ElementCollection

    def provide(self, injector: Injector) -> ta.Any:
        # weak_parent: the private child lives in the owner's singleton store and is only reached through it.
        return create_injector_impl(self.ec, injector, weak_parent=True)


@ta.final
@dc.dataclass(frozen=True, eq=False, slots=True)
class ExposedPrivateProviderImpl(ProviderImpl):
    pik: Key
    k: Key

    def provide(self, injector: Injector) -> ta.Any:
        pi: Injector = injector.provide(self.pik)
        return pi.provide(self.k)


##


@ta.final
class PrivateInfo:
    def __init__(self, p: Private) -> None:
        super().__init__()

        self._p = p
        self._id = PrivateInjectorId(_next_private_id())
        self._pik = as_key(InjectorImpl, tag=self._id)
        self._ec = ElementCollection(p.elements)

    @property
    def id(self) -> PrivateInjectorId:
        return self._id

    @property
    def pik(self) -> Key:
        return self._pik

    def owner_elements(self) -> tuple[Element, ...]:
        exs = self._ec.elements_of_type(Expose)
        exposed_impls = [ExposedPrivateProviderImpl(self._pik, ex.key) for ex in exs]
        return (
            Binding(self._pik, InternalProvider(PrivateInjectorProviderImpl(self._id, self._ec)), singleton=True),
            Eager(self._pik),
            *(Binding(ep.k, InternalProvider(ep)) for ep in exposed_impls),
        )
