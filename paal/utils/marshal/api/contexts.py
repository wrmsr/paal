import typing as ta

from ... import dataclasses as dc
from ... import reflect as rfl
from ...abstract import Abstract
from .configs import ConfigValues
from .options import DEFAULT_MARSHAL_OPTIONS
from .options import MarshalOptions
from .types import Marshaler
from .types import Unmarshaler


if ta.TYPE_CHECKING:
    from .runtime import Runtime


##


@dc.dataclass(frozen=True, kw_only=True, slots=True)
class BaseContext(Abstract):
    runtime: Runtime

    def get_mirror(self) -> rfl.Mirror:
        return self.runtime.get_mirror()


@dc.dataclass(frozen=True, kw_only=True, slots=True)
class BaseFactoryContext(BaseContext, Abstract):
    def get_configs(
            self,
            key: ta.Any = None,
            *,
            identity: bool | None = None,
    ) -> ConfigValues:
        return self.runtime.get_factory_configs(key, identity=identity)


@ta.final
@dc.dataclass(frozen=True, kw_only=True, slots=True)
class MarshalFactoryContext(BaseFactoryContext):
    def make_marshaler(self, o: ta.Any) -> Marshaler:
        return self.runtime.make_marshaler(self, o)


@ta.final
@dc.dataclass(frozen=True, kw_only=True, slots=True)
class UnmarshalFactoryContext(BaseFactoryContext):
    def make_unmarshaler(self, o: ta.Any) -> Unmarshaler:
        return self.runtime.make_unmarshaler(self, o)


##


@dc.dataclass(frozen=True, kw_only=True, slots=True)
class BaseOpContext(BaseContext, Abstract):
    options: MarshalOptions = DEFAULT_MARSHAL_OPTIONS


@ta.final
@dc.dataclass(frozen=True, kw_only=True, slots=True)
class MarshalContext(BaseOpContext):
    pass


@ta.final
@dc.dataclass(frozen=True, kw_only=True, slots=True)
class UnmarshalContext(BaseOpContext):
    pass
