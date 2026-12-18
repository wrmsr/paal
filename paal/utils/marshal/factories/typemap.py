import typing as ta

from ... import dataclasses as dc
from ... import reflect as rfl
from ..api.contexts import MarshalFactoryContext
from ..api.contexts import UnmarshalFactoryContext
from ..api.specs import Spec
from ..api.types import DuplexFactory
from ..api.types import DuplexHandler
from ..api.types import Marshaler
from ..api.types import MarshalerFactory
from ..api.types import Unmarshaler
from ..api.types import UnmarshalerFactory


##


def _spec_runtime_key(spec: Spec) -> object | None:
    if not isinstance(spec, rfl.Type):
        return None
    if isinstance(spec, rfl.Instance) and spec.args:
        return None
    return rfl.get_runtime_object_or_none(spec)


@ta.final
@dc.dataclass(frozen=True, slots=True)
class TypeMapMarshalerFactory(MarshalerFactory):
    m: ta.Mapping[ta.Any, Marshaler]

    def make_marshaler(self, ctx: MarshalFactoryContext, spec: Spec) -> ta.Callable[[], Marshaler] | None:
        if (key := _spec_runtime_key(spec)) is None:
            return None
        try:
            h = self.m[key]
        except KeyError:
            return None
        return lambda: h


@ta.final
@dc.dataclass(frozen=True, slots=True)
class TypeMapUnmarshalerFactory(UnmarshalerFactory):
    m: ta.Mapping[ta.Any, Unmarshaler]

    def make_unmarshaler(self, ctx: UnmarshalFactoryContext, spec: Spec) -> ta.Callable[[], Unmarshaler] | None:
        if (key := _spec_runtime_key(spec)) is None:
            return None
        try:
            h = self.m[key]
        except KeyError:
            return None
        return lambda: h


@ta.final
@dc.dataclass(frozen=True, slots=True)
class TypeMapDuplexFactory(DuplexFactory):
    m: ta.Mapping[ta.Any, DuplexHandler]

    def make_marshaler(self, ctx: MarshalFactoryContext, spec: Spec) -> ta.Callable[[], Marshaler] | None:
        if (key := _spec_runtime_key(spec)) is None:
            return None
        try:
            h = self.m[key]
        except KeyError:
            return None
        return lambda: h

    def make_unmarshaler(self, ctx: UnmarshalFactoryContext, spec: Spec) -> ta.Callable[[], Unmarshaler] | None:
        if (key := _spec_runtime_key(spec)) is None:
            return None
        try:
            h = self.m[key]
        except KeyError:
            return None
        return lambda: h
