import typing as ta

from ... import reflect as rfl
from ..api.contexts import MarshalFactoryContext
from ..api.contexts import UnmarshalFactoryContext
from ..api.metadata import get_single_class_metadata
from ..api.reflect import get_rty_config_key
from ..api.specs import Spec
from ..api.types import Marshaler
from ..api.types import MarshalerFactory
from ..api.types import Unmarshaler
from ..api.types import UnmarshalerFactory
from ..api.vias import MarshalVia
from ..api.vias import MarshalViaMetadata
from ..api.vias import UnmarshalVia
from ..api.vias import UnmarshalViaMetadata
from ..api.vias import make_marshaler_via
from ..api.vias import make_unmarshaler_via


##


class ViaConfigMarshalerFactory(MarshalerFactory):
    def make_marshaler(self, ctx: MarshalFactoryContext, spec: Spec) -> ta.Callable[[], Marshaler] | None:
        if not isinstance(spec, rfl.Type):
            return None
        if (key := get_rty_config_key(spec)) is None:
            return None
        if (via := ctx.get_configs(key).get(MarshalVia)) is None:
            return None
        return lambda: make_marshaler_via(ctx, spec, via)


class ViaConfigUnmarshalerFactory(UnmarshalerFactory):
    def make_unmarshaler(self, ctx: UnmarshalFactoryContext, spec: Spec) -> ta.Callable[[], Unmarshaler] | None:
        if not isinstance(spec, rfl.Type):
            return None
        if (key := get_rty_config_key(spec)) is None:
            return None
        if (via := ctx.get_configs(key).get(UnmarshalVia)) is None:
            return None
        return lambda: make_unmarshaler_via(ctx, spec, via)


##


class ViaMetadataMarshalerFactory(MarshalerFactory):
    def make_marshaler(self, ctx: MarshalFactoryContext, spec: Spec) -> ta.Callable[[], Marshaler] | None:
        if not isinstance(spec, rfl.Type):
            return None
        if (ty := rfl.get_runtime_type_or_none(spec)) is None:
            return None
        if (md := get_single_class_metadata(ty, MarshalViaMetadata)) is None:
            return None
        return lambda: make_marshaler_via(ctx, spec, md.via)


class ViaMetadataUnmarshalerFactory(UnmarshalerFactory):
    def make_unmarshaler(self, ctx: UnmarshalFactoryContext, spec: Spec) -> ta.Callable[[], Unmarshaler] | None:
        if not isinstance(spec, rfl.Type):
            return None
        if (ty := rfl.get_runtime_type_or_none(spec)) is None:
            return None
        if (md := get_single_class_metadata(ty, UnmarshalViaMetadata)) is None:
            return None
        return lambda: make_unmarshaler_via(ctx, spec, md.via)
