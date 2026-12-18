import abc
import typing as ta

from ... import check
from ... import dataclasses as dc
from ...abstract import Abstract
from ..injector import Injector
from ..inspect import KwargsTarget
from ..providers import ConstProvider
from ..providers import CtorProvider
from ..providers import FnProvider
from ..providers import LinkProvider
from ..providers import Provider
from .inspect import build_kwargs_target


##


class ProviderImpl(Abstract):
    @abc.abstractmethod
    def provide(self, injector: Injector) -> ta.Any:
        raise NotImplementedError


@ta.final
@dc.dataclass(frozen=True, eq=False, slots=True)
class InternalProvider(Provider):
    impl: ProviderImpl


##


@ta.final
@dc.dataclass(frozen=True, eq=False, slots=True)
class FnProviderImpl(ProviderImpl):
    p: FnProvider
    _kt: KwargsTarget | None = dc.field(default=None, init=False, repr=False, compare=False)

    def _get_kt(self) -> KwargsTarget:
        if (kt := self._kt) is None:
            kt = build_kwargs_target(self.p.fn)
            object.__setattr__(self, '_kt', kt)
        return kt

    def provide(self, injector: Injector) -> ta.Any:
        return injector.inject(self._get_kt())


@ta.final
@dc.dataclass(frozen=True, eq=False, slots=True)
class CtorProviderImpl(ProviderImpl):
    p: CtorProvider
    _kt: KwargsTarget | None = dc.field(default=None, init=False, repr=False, compare=False)

    def _get_kt(self) -> KwargsTarget:
        if (kt := self._kt) is None:
            kt = build_kwargs_target(self.p.ty)
            object.__setattr__(self, '_kt', kt)
        return kt

    def provide(self, injector: Injector) -> ta.Any:
        return injector.inject(self._get_kt())


@ta.final
@dc.dataclass(frozen=True, eq=False, slots=True)
class ConstProviderImpl(ProviderImpl):
    p: ConstProvider

    def provide(self, injector: Injector) -> ta.Any:
        return self.p.v


@ta.final
@dc.dataclass(frozen=True, eq=False, slots=True)
class LinkProviderImpl(ProviderImpl):
    p: LinkProvider

    def provide(self, injector: Injector) -> ta.Any:
        return injector.provide(self.p.k)


##


def make_provider_impl(p: Provider) -> ProviderImpl:
    if isinstance(p, InternalProvider):
        return p.impl
    if isinstance(p, FnProvider):
        return FnProviderImpl(p)
    if isinstance(p, CtorProvider):
        return CtorProviderImpl(p)
    if isinstance(p, ConstProvider):
        return ConstProviderImpl(p)
    if isinstance(p, LinkProvider):
        return LinkProviderImpl(p)
    raise TypeError(check.isinstance(p, Provider))
