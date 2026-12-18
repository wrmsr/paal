import collections.abc as cabc
import typing as ta

from ... import check
from ... import dataclasses as dc
from ... import reflect as rfl
from ..api.contexts import BaseContext
from ..api.contexts import MarshalContext
from ..api.contexts import MarshalFactoryContext
from ..api.contexts import UnmarshalContext
from ..api.contexts import UnmarshalFactoryContext
from ..api.options import MarshalOptions
from ..api.specs import Spec
from ..api.types import Marshaler
from ..api.types import MarshalerFactory
from ..api.types import Unmarshaler
from ..api.types import UnmarshalerFactory
from ..api.values import Value


##


def get_iterable_constructor(
        cls: type,
        options: MarshalOptions,
) -> ta.Callable[[cabc.Iterable[ta.Any]], ta.Any]:
    if cls is cabc.Iterable:
        return options.iterable_ctor
    if cls is cabc.Sequence:
        return options.sequence_ctor
    if cls is cabc.MutableSequence:
        return options.mutable_sequence_ctor
    if cls is cabc.Set:
        return options.set_ctor
    if cls is cabc.MutableSet:
        return options.mutable_set_ctor
    return cls


def _get_iterable_info(ctx: BaseContext, rty: rfl.Type) -> tuple[type, rfl.Type] | None:
    if not isinstance(rty, rfl.Instance):
        return None
    if (cls := rty.runtime_type) is None or not issubclass(cls, cabc.Iterable):
        return None
    iter_info = ctx.get_mirror().get_type_info(cabc.Iterable)
    args = rfl.get_base_args_or_none(rty, iter_info)
    if args is not None and len(args) == 1:
        return (cls, args[0])
    return (cls, rfl.any_type())


##


@ta.final
@dc.dataclass(frozen=True, slots=True)
class IterableMarshaler(Marshaler):
    e: Marshaler

    def marshal(self, ctx: MarshalContext, o: ta.Any) -> Value:
        if isinstance(o, (str, bytes, bytearray)):
            raise TypeError(o)
        return [self.e.marshal(ctx, item) for item in check.isinstance(o, cabc.Iterable)]


@ta.final
class IterableMarshalerFactory(MarshalerFactory):
    def make_marshaler(self, ctx: MarshalFactoryContext, spec: Spec) -> ta.Callable[[], Marshaler] | None:
        if not isinstance(spec, rfl.Type):
            return None
        if (info := _get_iterable_info(ctx, spec)) is None:
            return None
        _, et = info
        return lambda: IterableMarshaler(ctx.make_marshaler(et))


@ta.final
@dc.dataclass(frozen=True, slots=True)
class IterableUnmarshaler(Unmarshaler):
    cls: type
    e: Unmarshaler
    ctor: ta.Callable[[cabc.Iterable[ta.Any]], ta.Any] | None = None

    def unmarshal(self, ctx: UnmarshalContext, v: Value) -> ta.Any:
        if isinstance(v, (str, bytes, bytearray)):
            raise TypeError(v)
        ctor = self.ctor if self.ctor is not None else get_iterable_constructor(self.cls, ctx.options)
        return ctor(self.e.unmarshal(ctx, item) for item in check.isinstance(v, cabc.Iterable))


@ta.final
class IterableUnmarshalerFactory(UnmarshalerFactory):
    def make_unmarshaler(self, ctx: UnmarshalFactoryContext, spec: Spec) -> ta.Callable[[], Unmarshaler] | None:
        if not isinstance(spec, rfl.Type):
            return None
        if (info := _get_iterable_info(ctx, spec)) is None:
            return None
        cls, et = info
        return lambda: IterableUnmarshaler(cls, ctx.make_unmarshaler(et))
