import typing as ta

from ..api.contexts import MarshalFactoryContext
from ..api.contexts import UnmarshalFactoryContext
from ..api.specs import Spec
from ..api.types import Marshaler
from ..api.types import MarshalerFactory
from ..api.types import Unmarshaler
from ..api.types import UnmarshalerFactory
from .api import StandardMarshalerFactories
from .api import StandardUnmarshalerFactories
from .defaults import DEFAULT_STANDARD_FACTORIES


##


@ta.final
class StandardMarshalerFactory(MarshalerFactory):
    def __init__(
            self,
            *,
            first: ta.Iterable[MarshalerFactory] | None = None,
            last: ta.Iterable[MarshalerFactory] | None = None,
    ) -> None:
        super().__init__()

        self._first = tuple(first or ())
        self._last = tuple(last or ())

    def make_marshaler(self, ctx: MarshalFactoryContext, spec: Spec) -> ta.Callable[[], Marshaler] | None:
        cfg = ctx.get_configs().get(StandardMarshalerFactories)
        facs = cfg.lst if cfg is not None else DEFAULT_STANDARD_FACTORIES.marshaler_factories
        for f in (*self._first, *facs, *self._last):
            if (m := f.make_marshaler(ctx, spec)) is not None:
                return m
        return None


@ta.final
class StandardUnmarshalerFactory(UnmarshalerFactory):
    def __init__(
            self,
            *,
            first: ta.Iterable[UnmarshalerFactory] | None = None,
            last: ta.Iterable[UnmarshalerFactory] | None = None,
    ) -> None:
        super().__init__()

        self._first = tuple(first or ())
        self._last = tuple(last or ())

    def make_unmarshaler(self, ctx: UnmarshalFactoryContext, spec: Spec) -> ta.Callable[[], Unmarshaler] | None:
        cfg = ctx.get_configs().get(StandardUnmarshalerFactories)
        facs = cfg.lst if cfg is not None else DEFAULT_STANDARD_FACTORIES.unmarshaler_factories
        for f in (*self._first, *facs, *self._last):
            if (u := f.make_unmarshaler(ctx, spec)) is not None:
                return u
        return None


def new_standard_marshaler_factory(
        *,
        first: ta.Iterable[MarshalerFactory] | None = None,
        last: ta.Iterable[MarshalerFactory] | None = None,
) -> MarshalerFactory:
    return StandardMarshalerFactory(first=first, last=last)


def new_standard_unmarshaler_factory(
        *,
        first: ta.Iterable[UnmarshalerFactory] | None = None,
        last: ta.Iterable[UnmarshalerFactory] | None = None,
) -> UnmarshalerFactory:
    return StandardUnmarshalerFactory(first=first, last=last)
