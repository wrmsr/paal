import collections.abc as cabc
import typing as ta

from ... import check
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
class FixedTupleMarshaler(Marshaler):
    es: tuple[Marshaler, ...]

    def marshal(self, ctx: MarshalContext, o: ta.Any) -> Value:
        tup = check.isinstance(o, tuple)
        if len(tup) != len(self.es):
            raise ValueError(f'Expected tuple of length {len(self.es)}, got {len(tup)}')
        return [e.marshal(ctx, item) for e, item in zip(self.es, tup)]


@ta.final
@dc.dataclass(frozen=True, slots=True)
class VariadicTupleMarshaler(Marshaler):
    e: Marshaler

    def marshal(self, ctx: MarshalContext, o: ta.Any) -> Value:
        return [self.e.marshal(ctx, item) for item in check.isinstance(o, tuple)]


@ta.final
class TupleMarshalerFactory(MarshalerFactory):
    def make_marshaler(self, ctx: MarshalFactoryContext, spec: Spec) -> ta.Callable[[], Marshaler] | None:
        if isinstance(spec, rfl.TupleType):
            return lambda: FixedTupleMarshaler(tuple(ctx.make_marshaler(item) for item in spec.items))
        if isinstance(spec, rfl.Instance) and spec.runtime_type is tuple:
            elem_ty = spec.args[0] if len(spec.args) == 1 else ta.Any
            return lambda: VariadicTupleMarshaler(ctx.make_marshaler(elem_ty))
        return None


##


@ta.final
@dc.dataclass(frozen=True, slots=True)
class FixedTupleUnmarshaler(Unmarshaler):
    es: tuple[Unmarshaler, ...]

    def unmarshal(self, ctx: UnmarshalContext, v: Value) -> tuple[ta.Any, ...]:
        if isinstance(v, (str, bytes, bytearray)):
            raise TypeError(v)
        items = check.isinstance(v, cabc.Sequence)
        if len(items) != len(self.es):
            raise ValueError(f'Expected tuple of length {len(self.es)}, got {len(items)}')
        return tuple(e.unmarshal(ctx, item) for e, item in zip(self.es, items))


@ta.final
@dc.dataclass(frozen=True, slots=True)
class VariadicTupleUnmarshaler(Unmarshaler):
    e: Unmarshaler

    def unmarshal(self, ctx: UnmarshalContext, v: Value) -> tuple[ta.Any, ...]:
        if isinstance(v, (str, bytes, bytearray)):
            raise TypeError(v)
        return tuple(self.e.unmarshal(ctx, item) for item in check.isinstance(v, cabc.Sequence))


@ta.final
class TupleUnmarshalerFactory(UnmarshalerFactory):
    def make_unmarshaler(self, ctx: UnmarshalFactoryContext, spec: Spec) -> ta.Callable[[], Unmarshaler] | None:
        if isinstance(spec, rfl.TupleType):
            return lambda: FixedTupleUnmarshaler(tuple(ctx.make_unmarshaler(item) for item in spec.items))
        if isinstance(spec, rfl.Instance) and spec.runtime_type is tuple:
            elem_ty = spec.args[0] if len(spec.args) == 1 else ta.Any
            return lambda: VariadicTupleUnmarshaler(ctx.make_unmarshaler(elem_ty))
        return None
