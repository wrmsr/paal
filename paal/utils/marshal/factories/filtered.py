import typing as ta

from ... import dataclasses as dc
from ..api.contexts import MarshalFactoryContext
from ..api.contexts import UnmarshalFactoryContext
from ..api.specs import Spec
from ..api.types import Marshaler
from ..api.types import MarshalerFactory
from ..api.types import Unmarshaler
from ..api.types import UnmarshalerFactory


##


@ta.final
@dc.dataclass(frozen=True, slots=True)
class FilteredMarshalerFactory(MarshalerFactory):
    pred: ta.Callable[[MarshalFactoryContext, Spec], bool]
    factory: MarshalerFactory

    def make_marshaler(self, ctx: MarshalFactoryContext, spec: Spec) -> ta.Callable[[], Marshaler] | None:
        if not self.pred(ctx, spec):
            return None
        return self.factory.make_marshaler(ctx, spec)


@ta.final
@dc.dataclass(frozen=True, slots=True)
class FilteredUnmarshalerFactory(UnmarshalerFactory):
    pred: ta.Callable[[UnmarshalFactoryContext, Spec], bool]
    factory: UnmarshalerFactory

    def make_unmarshaler(self, ctx: UnmarshalFactoryContext, spec: Spec) -> ta.Callable[[], Unmarshaler] | None:
        if not self.pred(ctx, spec):
            return None
        return self.factory.make_unmarshaler(ctx, spec)
