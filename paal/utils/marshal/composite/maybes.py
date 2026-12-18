import collections.abc as cabc
import typing as ta

from ... import check
from ... import dataclasses as dc
from ... import reflect as rfl
from ...maybes import Maybe
from ...maybes import just
from ...maybes import nothing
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


def _get_maybe_element(rty: rfl.Type) -> rfl.Type | None:
    if not isinstance(rty, rfl.Instance):
        return None
    if rty.type.runtime_object is Maybe and len(rty.args) == 1:
        return rty.args[0]
    if (cls := rfl.get_runtime_type_or_none(rty)) is not None and issubclass(cls, Maybe):
        return rfl.any_type()
    return None


@ta.final
@dc.dataclass(frozen=True, slots=True)
class MaybeMarshaler(Marshaler):
    e: Marshaler

    def marshal(self, ctx: MarshalContext, o: ta.Any) -> Value:
        m = check.isinstance(o, Maybe)
        if m.present:
            return [self.e.marshal(ctx, m.must())]
        return []


@ta.final
class MaybeMarshalerFactory(MarshalerFactory):
    def make_marshaler(self, ctx: MarshalFactoryContext, spec: Spec) -> ta.Callable[[], Marshaler] | None:
        if not isinstance(spec, rfl.Type):
            return None
        if (ety := _get_maybe_element(spec)) is None:
            return None
        return lambda: MaybeMarshaler(ctx.make_marshaler(ety))


@ta.final
@dc.dataclass(frozen=True, slots=True)
class MaybeUnmarshaler(Unmarshaler):
    e: Unmarshaler

    def unmarshal(self, ctx: UnmarshalContext, v: Value) -> ta.Any:
        if isinstance(v, (str, bytes, bytearray)):
            raise TypeError(v)
        seq = check.isinstance(v, cabc.Sequence)
        if seq:
            return just(self.e.unmarshal(ctx, check.single(seq)))
        return nothing()


@ta.final
class MaybeUnmarshalerFactory(UnmarshalerFactory):
    def make_unmarshaler(self, ctx: UnmarshalFactoryContext, spec: Spec) -> ta.Callable[[], Unmarshaler] | None:
        if not isinstance(spec, rfl.Type):
            return None
        if (ety := _get_maybe_element(spec)) is None:
            return None
        return lambda: MaybeUnmarshaler(ctx.make_unmarshaler(ety))
