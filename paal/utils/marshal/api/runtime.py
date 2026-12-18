import abc
import typing as ta

from ... import reflect as rfl
from ...abstract import Abstract
from .configs import ConfigRegistry
from .configs import ConfigValues
from .contexts import MarshalFactoryContext
from .contexts import UnmarshalFactoryContext
from .types import Marshaler
from .types import MarshalerFactory
from .types import Unmarshaler
from .types import UnmarshalerFactory


##


class Runtime(Abstract):
    @property
    @abc.abstractmethod
    def config_registry(self) -> ConfigRegistry:
        raise NotImplementedError

    @property
    @abc.abstractmethod
    def marshaler_factory(self) -> MarshalerFactory | None:
        raise NotImplementedError

    @property
    @abc.abstractmethod
    def unmarshaler_factory(self) -> UnmarshalerFactory | None:
        raise NotImplementedError

    @abc.abstractmethod
    def get_factory_configs(
            self,
            key: ta.Any = None,
            *,
            identity: bool | None = None,
    ) -> ConfigValues:
        raise NotImplementedError

    @abc.abstractmethod
    def get_mirror(self) -> rfl.Mirror:
        raise NotImplementedError

    @abc.abstractmethod
    def ensure_warm(self) -> None:
        raise NotImplementedError

    @abc.abstractmethod
    def flush(self) -> None:
        raise NotImplementedError

    @abc.abstractmethod
    def make_marshaler(self, ctx: MarshalFactoryContext, o: ta.Any) -> Marshaler:
        raise NotImplementedError

    @abc.abstractmethod
    def make_unmarshaler(self, ctx: UnmarshalFactoryContext, o: ta.Any) -> Unmarshaler:
        raise NotImplementedError
