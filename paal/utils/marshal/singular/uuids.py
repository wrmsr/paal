import typing as ta
lazy import uuid

from ... import check
from ... import reflect as rfl
from ..api.contexts import MarshalContext
from ..api.contexts import MarshalFactoryContext
from ..api.contexts import UnmarshalContext
from ..api.contexts import UnmarshalFactoryContext
from ..api.specs import Spec
from ..api.types import DuplexFactory
from ..api.types import DuplexHandler
from ..api.types import Marshaler
from ..api.types import Unmarshaler
from ..api.values import Value


##


@ta.final
class UuidMarshalerUnmarshaler(DuplexHandler):
    def marshal(self, ctx: MarshalContext, o: ta.Any) -> Value:
        return str(check.isinstance(o, uuid.UUID))

    def unmarshal(self, ctx: UnmarshalContext, v: Value) -> ta.Any:
        return uuid.UUID(check.isinstance(v, str))


_UUID_HANDLER: ta.Final = UuidMarshalerUnmarshaler()


@ta.final
class UuidFactory(DuplexFactory):
    def _match(self, spec: Spec) -> DuplexHandler | None:
        if not isinstance(spec, rfl.Type):
            return None
        cls = rfl.get_runtime_type_or_none(spec)
        if cls is not None and cls.__module__ == 'uuid' and cls.__qualname__ == 'UUID' and cls is uuid.UUID:
            return _UUID_HANDLER
        return None

    def make_marshaler(self, ctx: MarshalFactoryContext, spec: Spec) -> ta.Callable[[], Marshaler] | None:
        if (h := self._match(spec)) is None:
            return None
        return lambda: h

    def make_unmarshaler(self, ctx: UnmarshalFactoryContext, spec: Spec) -> ta.Callable[[], Unmarshaler] | None:
        if (h := self._match(spec)) is None:
            return None
        return lambda: h


UUID_MARSHALER_FACTORY: ta.Final = UuidFactory()
UUID_UNMARSHALER_FACTORY: ta.Final = UUID_MARSHALER_FACTORY
