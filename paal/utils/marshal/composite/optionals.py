import typing as ta

from ... import dataclasses as dc
from ... import reflect as rfl
from ..api.contexts import MarshalContext
from ..api.contexts import MarshalFactoryContext
from ..api.contexts import UnmarshalContext
from ..api.contexts import UnmarshalFactoryContext
from ..api.specs import Spec
from ..api.types import Marshaler
from ..api.types import MarshalerFactory
from ..api.types import Unmarshaler
from ..api.types import UnmarshalerFactory
from ..api.values import Value


##


@ta.final
@dc.dataclass(frozen=True, slots=True)
class OptionalMarshaler(Marshaler):
    e: Marshaler

    def marshal(self, ctx: MarshalContext, o: ta.Any) -> Value:
        if o is None:
            return None
        return self.e.marshal(ctx, o)


@ta.final
class OptionalMarshalerFactory(MarshalerFactory):
    def make_marshaler(self, ctx: MarshalFactoryContext, spec: Spec) -> ta.Callable[[], Marshaler] | None:
        if not isinstance(spec, rfl.UnionType) or not spec.is_optional:
            return None
        inner = spec.strip_optional()
        return lambda: OptionalMarshaler(ctx.make_marshaler(inner))


@ta.final
@dc.dataclass(frozen=True, slots=True)
class OptionalUnmarshaler(Unmarshaler):
    e: Unmarshaler

    def unmarshal(self, ctx: UnmarshalContext, v: Value) -> ta.Any:
        if v is None:
            return None
        return self.e.unmarshal(ctx, v)


@ta.final
class OptionalUnmarshalerFactory(UnmarshalerFactory):
    def make_unmarshaler(self, ctx: UnmarshalFactoryContext, spec: Spec) -> ta.Callable[[], Unmarshaler] | None:
        if not isinstance(spec, rfl.UnionType) or not spec.is_optional:
            return None
        inner = spec.strip_optional()
        return lambda: OptionalUnmarshaler(ctx.make_unmarshaler(inner))
