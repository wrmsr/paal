import typing as ta

from ... import check
from ... import dataclasses as dc
from .configs import UniqueConfig
from .contexts import MarshalFactoryContext
from .contexts import UnmarshalFactoryContext
from .errors import UnhandledTypeError
from .metadata import add_class_metadata
from .types import Marshaler
from .types import MarshalerFactory
from .types import Unmarshaler
from .types import UnmarshalerFactory


T = ta.TypeVar('T')


##


@ta.final
@dc.dataclass(frozen=True, slots=True)
class MarshalVia(UniqueConfig):
    o: MarshalerFactory | Marshaler | ta.Any

    def __post_init__(self) -> None:
        check.not_none(self.o)


@ta.final
@dc.dataclass(frozen=True, slots=True)
class UnmarshalVia(UniqueConfig):
    o: UnmarshalerFactory | Unmarshaler | ta.Any

    def __post_init__(self) -> None:
        check.not_none(self.o)


def kw_marshal_via(o: MarshalerFactory | Marshaler | ta.Any) -> dict[str, ta.Any]:
    return {'marshal_via': MarshalVia(o)}


def kw_unmarshal_via(o: UnmarshalerFactory | Unmarshaler | ta.Any) -> dict[str, ta.Any]:
    return {'unmarshal_via': UnmarshalVia(o)}


def kw_marshal_unmarshal_via(o: ta.Any) -> dict[str, ta.Any]:
    return {
        'marshal_via': MarshalVia(o),
        'unmarshal_via': UnmarshalVia(o),
    }


##


def make_marshaler_via(ctx: MarshalFactoryContext, ty: ta.Any, via: MarshalVia) -> Marshaler:
    o = via.o

    if isinstance(o, Marshaler):
        return o

    if isinstance(o, MarshalerFactory):
        rty = ctx.get_mirror().reflect_type(ty)
        if (m := o.make_marshaler(ctx, rty)) is None:
            raise UnhandledTypeError(rty)
        return m()

    return ctx.make_marshaler(o)


def make_unmarshaler_via(ctx: UnmarshalFactoryContext, ty: ta.Any, via: UnmarshalVia) -> Unmarshaler:
    o = via.o

    if isinstance(o, Unmarshaler):
        return o

    if isinstance(o, UnmarshalerFactory):
        rty = ctx.get_mirror().reflect_type(ty)
        if (m := o.make_unmarshaler(ctx, rty)) is None:
            raise UnhandledTypeError(rty)
        return m()

    return ctx.make_unmarshaler(o)


##


@ta.final
@dc.dataclass(frozen=True, slots=True)
class MarshalViaMetadata:
    via: MarshalVia


@ta.final
@dc.dataclass(frozen=True, slots=True)
class UnmarshalViaMetadata:
    via: UnmarshalVia


def set_marshal_via(o: MarshalerFactory | Marshaler | ta.Any) -> ta.Callable[[type[T]], type[T]]:
    md = MarshalViaMetadata(MarshalVia(o))

    def inner(cls: type[T]) -> type[T]:
        return add_class_metadata(cls, md)

    return inner


def set_unmarshal_via(o: UnmarshalerFactory | Unmarshaler | ta.Any) -> ta.Callable[[type[T]], type[T]]:
    md = UnmarshalViaMetadata(UnmarshalVia(o))

    def inner(cls: type[T]) -> type[T]:
        return add_class_metadata(cls, md)

    return inner
