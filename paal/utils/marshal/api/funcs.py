import typing as ta

from ... import dataclasses as dc
from .contexts import MarshalContext
from .contexts import MarshalFactoryContext
from .contexts import UnmarshalContext
from .contexts import UnmarshalFactoryContext
from .specs import Spec
from .types import Marshaler
from .types import MarshalerFactory
from .types import Unmarshaler
from .types import UnmarshalerFactory
from .values import Value


##


@ta.final
@dc.dataclass(frozen=True, slots=True)
class FuncMarshaler(Marshaler):
    fn: ta.Callable[[MarshalContext, ta.Any], Value]

    def marshal(self, ctx: MarshalContext, o: ta.Any) -> Value:
        return self.fn(ctx, o)


@ta.final
@dc.dataclass(frozen=True, slots=True)
class FuncUnmarshaler(Unmarshaler):
    fn: ta.Callable[[UnmarshalContext, Value], ta.Any]

    def unmarshal(self, ctx: UnmarshalContext, v: Value) -> ta.Any:
        return self.fn(ctx, v)


@ta.final
@dc.dataclass(frozen=True, slots=True)
class FuncMarshalerFactory(MarshalerFactory):
    fn: ta.Callable[[MarshalFactoryContext, Spec], ta.Callable[[], Marshaler] | None]

    def make_marshaler(self, ctx: MarshalFactoryContext, spec: Spec) -> ta.Callable[[], Marshaler] | None:
        return self.fn(ctx, spec)


@ta.final
@dc.dataclass(frozen=True, slots=True)
class FuncUnmarshalerFactory(UnmarshalerFactory):
    fn: ta.Callable[[UnmarshalFactoryContext, Spec], ta.Callable[[], Unmarshaler] | None]

    def make_unmarshaler(self, ctx: UnmarshalFactoryContext, spec: Spec) -> ta.Callable[[], Unmarshaler] | None:
        return self.fn(ctx, spec)
