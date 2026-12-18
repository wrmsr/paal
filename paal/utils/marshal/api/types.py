import abc
import typing as ta

from ...abstract import Abstract
from .specs import Spec
from .values import Value


if ta.TYPE_CHECKING:
    from .contexts import MarshalContext
    from .contexts import MarshalFactoryContext
    from .contexts import UnmarshalContext
    from .contexts import UnmarshalFactoryContext


##


class Handler(Abstract):
    pass


class Marshaler(Handler, Abstract):
    @abc.abstractmethod
    def marshal(self, ctx: MarshalContext, o: ta.Any) -> Value:
        raise NotImplementedError


class Unmarshaler(Handler, Abstract):
    @abc.abstractmethod
    def unmarshal(self, ctx: UnmarshalContext, v: Value) -> ta.Any:
        raise NotImplementedError


class DuplexHandler(Marshaler, Unmarshaler, Abstract):
    pass


##


class Factory(Abstract):
    pass


class MarshalerFactory(Factory, Abstract):
    @abc.abstractmethod
    def make_marshaler(self, ctx: MarshalFactoryContext, spec: Spec) -> ta.Callable[[], Marshaler] | None:
        raise NotImplementedError


class UnmarshalerFactory(Factory, Abstract):
    @abc.abstractmethod
    def make_unmarshaler(self, ctx: UnmarshalFactoryContext, spec: Spec) -> ta.Callable[[], Unmarshaler] | None:
        raise NotImplementedError


class DuplexFactory(MarshalerFactory, UnmarshalerFactory, Abstract):
    pass
