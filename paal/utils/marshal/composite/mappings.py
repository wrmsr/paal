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


def get_mapping_constructor(
        cls: type,
        options: MarshalOptions,
) -> ta.Callable[[cabc.Mapping[ta.Any, ta.Any]], ta.Any]:
    if cls is cabc.Mapping:
        return options.mapping_ctor
    if cls is cabc.MutableMapping:
        return options.mutable_mapping_ctor
    return cls


def _get_mapping_info(ctx: BaseContext, rty: rfl.Type) -> tuple[type, rfl.Type, rfl.Type] | None:
    if not isinstance(rty, rfl.Instance):
        return None
    if (cls := rty.runtime_type) is None or not issubclass(cls, cabc.Mapping):
        return None
    mapping_info = ctx.get_mirror().get_type_info(cabc.Mapping)
    args = rfl.get_base_args_or_none(rty, mapping_info)
    if args is not None and len(args) == 2:
        return (cls, args[0], args[1])
    return (cls, rfl.any_type(), rfl.any_type())


##


@ta.final
@dc.dataclass(frozen=True, slots=True)
class MappingMarshaler(Marshaler):
    ke: Marshaler
    ve: Marshaler

    def marshal(self, ctx: MarshalContext, o: ta.Any) -> Value:
        return {
            self.ke.marshal(ctx, uk): self.ve.marshal(ctx, uv)
            for uk, uv in check.isinstance(o, cabc.Mapping).items()
        }


@ta.final
class MappingMarshalerFactory(MarshalerFactory):
    def make_marshaler(self, ctx: MarshalFactoryContext, spec: Spec) -> ta.Callable[[], Marshaler] | None:
        if not isinstance(spec, rfl.Type):
            return None
        if (info := _get_mapping_info(ctx, spec)) is None:
            return None
        _, kt, vt = info
        return lambda: MappingMarshaler(ctx.make_marshaler(kt), ctx.make_marshaler(vt))


@ta.final
@dc.dataclass(frozen=True, slots=True)
class MappingUnmarshaler(Unmarshaler):
    cls: type
    ke: Unmarshaler
    ve: Unmarshaler
    ctor: ta.Callable[[cabc.Mapping[ta.Any, ta.Any]], ta.Any] | None = None

    def unmarshal(self, ctx: UnmarshalContext, v: Value) -> ta.Any:
        dct: dict[ta.Any, ta.Any] = {
            self.ke.unmarshal(ctx, mk): self.ve.unmarshal(ctx, mv)
            for mk, mv in check.isinstance(v, cabc.Mapping).items()
        }
        ctor = self.ctor if self.ctor is not None else get_mapping_constructor(self.cls, ctx.options)
        if ctor is dict:
            return dct
        return ctor(dct)


@ta.final
class MappingUnmarshalerFactory(UnmarshalerFactory):
    def make_unmarshaler(self, ctx: UnmarshalFactoryContext, spec: Spec) -> ta.Callable[[], Unmarshaler] | None:
        if not isinstance(spec, rfl.Type):
            return None
        if (info := _get_mapping_info(ctx, spec)) is None:
            return None
        cls, kt, vt = info
        return lambda: MappingUnmarshaler(cls, ctx.make_unmarshaler(kt), ctx.make_unmarshaler(vt))
