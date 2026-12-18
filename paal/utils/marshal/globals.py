import typing as ta

from ..cached import locked_cached_nullary
from .api._runtime import make_runtime
from .api.configs import ConfigRegistry
from .api.marshaling import Marshaling
from .api.marshaling import RuntimeMarshaling
from .api.marshaling import SimpleMarshaling
from .api.options import MarshalOptions
from .api.runtime import Runtime
from .api.types import MarshalerFactory
from .api.types import UnmarshalerFactory
from .api.values import Value
from .standard.factories import new_standard_marshaler_factory
from .standard.factories import new_standard_unmarshaler_factory


T = ta.TypeVar('T')


##


@locked_cached_nullary
def global_config_registry() -> ConfigRegistry:
    return ConfigRegistry()


@locked_cached_nullary
def global_runtime() -> Runtime:
    return make_runtime(
        config_registry=global_config_registry(),
        marshaler_factory=new_standard_marshaler_factory(),
        unmarshaler_factory=new_standard_unmarshaler_factory(),
    )


@locked_cached_nullary
def global_marshaling() -> Marshaling:
    return RuntimeMarshaling(global_runtime())


##


def new_marshaling(
        *,
        config_registry: ConfigRegistry | None = None,
        marshaler_factory: MarshalerFactory | None = None,
        unmarshaler_factory: UnmarshalerFactory | None = None,
        first_marshaler_factories: ta.Iterable[MarshalerFactory] | None = None,
        last_marshaler_factories: ta.Iterable[MarshalerFactory] | None = None,
        first_unmarshaler_factories: ta.Iterable[UnmarshalerFactory] | None = None,
        last_unmarshaler_factories: ta.Iterable[UnmarshalerFactory] | None = None,
) -> SimpleMarshaling:
    if marshaler_factory is None:
        marshaler_factory = new_standard_marshaler_factory(
            first=first_marshaler_factories,
            last=last_marshaler_factories,
        )
    if unmarshaler_factory is None:
        unmarshaler_factory = new_standard_unmarshaler_factory(
            first=first_unmarshaler_factories,
            last=last_unmarshaler_factories,
        )
    return SimpleMarshaling(
        config_registry=config_registry,
        marshaler_factory=marshaler_factory,
        unmarshaler_factory=unmarshaler_factory,
    )


##


def marshal(
        obj: ta.Any,
        ty: ta.Any | None = None,
        *,
        options: MarshalOptions | None = None,
) -> Value:
    return global_marshaling().marshal(obj, ty, options=options)


@ta.overload
def unmarshal(
        v: Value,
        ty: type[T],
        *,
        options: MarshalOptions | None = None,
) -> T:
    ...


@ta.overload
def unmarshal(
        v: Value,
        ty: ta.Any,
        *,
        options: MarshalOptions | None = None,
) -> ta.Any:
    ...


def unmarshal(
        v: Value,
        ty: ta.Any,
        *,
        options: MarshalOptions | None = None,
) -> ta.Any:
    return global_marshaling().unmarshal(v, ty, options=options)
