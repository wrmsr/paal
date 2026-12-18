import collections.abc
import functools
import typing as ta

from .. import check
from .. import dataclasses as dc
from .. import reflect as rfl
from .bindings import Binding
from .elements import Element
from .elements import ElementGenerator
from .keys import Key
from .keys import as_key
from .providers import Provider


T = ta.TypeVar('T')
K = ta.TypeVar('K')
V = ta.TypeVar('V')


##


def is_set_multi_key(mk: Key) -> bool:
    pty = rfl.get_proper_type(mk.rty)
    return isinstance(pty, rfl.Instance) and pty.type.runtime_object is collections.abc.Set


@ta.final
@dc.dataclass(frozen=True, slots=True)
@dc.class_options(cache_hash=True)
class SetBinding(Element):
    multi_key: Key
    dst: Key

    def __post_init__(self) -> None:
        check.isinstance(self.multi_key, Key)
        check.arg(is_set_multi_key(self.multi_key))
        check.isinstance(self.dst, Key)


@ta.final
@dc.dataclass(frozen=True, slots=True)
@dc.class_options(cache_hash=True)
class SetProvider(Provider):
    multi_key: Key

    def __post_init__(self) -> None:
        check.isinstance(self.multi_key, Key)
        check.arg(is_set_multi_key(self.multi_key))


#


def is_map_multi_key(mk: Key) -> bool:
    pty = rfl.get_proper_type(mk.rty)
    return isinstance(pty, rfl.Instance) and pty.type.runtime_object is collections.abc.Mapping


@ta.final
@dc.dataclass(frozen=True, slots=True)
@dc.class_options(cache_hash=True)
class MapBinding(Element):
    multi_key: Key
    map_key: ta.Any
    dst: Key

    def __post_init__(self) -> None:
        check.isinstance(self.multi_key, Key)
        check.arg(is_map_multi_key(self.multi_key))
        check.isinstance(self.dst, Key)


@ta.final
@dc.dataclass(frozen=True, slots=True)
@dc.class_options(cache_hash=True)
class MapProvider(Provider):
    multi_key: Key

    def __post_init__(self) -> None:
        check.isinstance(self.multi_key, Key)
        check.arg(is_map_multi_key(self.multi_key))


##


class SetBinder(ElementGenerator, ta.Generic[T]):
    def __init__(self, *, tag: ta.Any = None) -> None:
        super().__init__()

        self._tag: ta.Any = tag
        self._sbs: list[SetBinding] = []

    @functools.cached_property
    def _multi_key(self) -> Key:
        oty = rfl.reflect_type(rfl.get_orig_class(self))
        ety = check.single(check.isinstance(oty, rfl.Instance).args)
        ea = rfl.to_runtime_annotation(ety)
        return as_key(ta.AbstractSet[ea], tag=self._tag)  # type: ignore[valid-type]

    @functools.cached_property
    def _set_provider_binding(self) -> Element:
        return Binding(self._multi_key, SetProvider(self._multi_key))

    def bind(self, *keys: ta.Any) -> ta.Self:
        if not isinstance(self, SetBinder):
            raise TypeError
        self._sbs.extend(SetBinding(self._multi_key, as_key(k)) for k in keys)
        return self

    def __iter__(self) -> ta.Iterator[Element]:
        yield self._set_provider_binding
        yield from self._sbs


set_binder = SetBinder


#


class MapBinder(ElementGenerator, ta.Generic[K, V]):
    def __init__(self, *, tag: ta.Any = None) -> None:
        super().__init__()

        self._tag: ta.Any = tag
        self._mbs: list[MapBinding] = []

    @functools.cached_property
    def _multi_key(self) -> Key:
        oty = rfl.reflect_type(rfl.get_orig_class(self))
        kty, vty = check.isinstance(oty, rfl.Instance).args
        ka = rfl.to_runtime_annotation(kty)
        va = rfl.to_runtime_annotation(vty)
        return as_key(ta.Mapping[ka, va], tag=self._tag)  # type: ignore[valid-type]

    @functools.cached_property
    def _map_provider_binding(self) -> Element:
        return Binding(self._multi_key, MapProvider(self._multi_key))

    def bind(self, map_key: K, map_value_key: ta.Any) -> ta.Self:
        if not isinstance(self, MapBinder):
            raise TypeError
        self._mbs.append(MapBinding(self._multi_key, map_key, as_key(map_value_key)))
        return self

    def __iter__(self) -> ta.Iterator[Element]:
        yield self._map_provider_binding
        yield from self._mbs


map_binder = MapBinder
