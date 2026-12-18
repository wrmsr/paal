import typing as ta

from ... import check
from ... import dataclasses as dc
from ..elements import Element
from ..errors import DuplicateMapKeyError
from ..injector import Injector
from ..multis import MapBinding
from ..multis import MapProvider
from ..multis import SetBinding
from ..multis import SetProvider
from ..providers import LinkProvider
from ..providers import Provider
from .providers import LinkProviderImpl
from .providers import ProviderImpl


##


@ta.final
@dc.dataclass(frozen=True, eq=False, slots=True)
class SetProviderImpl(ProviderImpl):
    ps: tuple[ProviderImpl, ...]

    def provide(self, injector: Injector) -> ta.Any:
        return {ep.provide(injector) for ep in self.ps}


@ta.final
@dc.dataclass(frozen=True, eq=False, slots=True)
class MapProviderImpl(ProviderImpl):
    class Entry(ta.NamedTuple):
        k: ta.Any
        v: ProviderImpl

    es: tuple[Entry, ...]

    def provide(self, injector: Injector) -> ta.Any:
        return {e.k: e.v.provide(injector) for e in self.es}


def make_multi_provider_impl(p: Provider, es_by_ty: ta.MutableMapping[type, list[Element]]) -> ProviderImpl:
    if isinstance(p, SetProvider):
        sbs: ta.Sequence[SetBinding] = es_by_ty.pop(SetBinding, ())  # type: ignore[assignment]
        check.empty(es_by_ty)
        return SetProviderImpl(tuple(
            LinkProviderImpl(LinkProvider(sb.dst))
            for sb in sbs
        ))

    if isinstance(p, MapProvider):
        mbs: ta.Sequence[MapBinding] = es_by_ty.pop(MapBinding, ())  # type: ignore[assignment]
        check.empty(es_by_ty)
        seen: dict[ta.Any, MapBinding] = {}
        es: list[MapProviderImpl.Entry] = []
        for mb in mbs:
            try:
                ex = seen[mb.map_key]
            except KeyError:
                pass
            else:
                if mb == ex:
                    continue
                raise DuplicateMapKeyError(mb.multi_key, map_key=mb.map_key)
            seen[mb.map_key] = mb
            es.append(MapProviderImpl.Entry(
                mb.map_key,
                LinkProviderImpl(LinkProvider(mb.dst)),
            ))
        return MapProviderImpl(tuple(es))

    raise TypeError(p)
