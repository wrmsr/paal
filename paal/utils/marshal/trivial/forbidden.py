import typing as ta

from ..api.contexts import MarshalContext
from ..api.contexts import UnmarshalContext
from ..api.errors import ForbiddenTypeError
from ..api.types import DuplexHandler
from ..api.values import Value


##


@ta.final
class ForbiddenMarshalerUnmarshaler(DuplexHandler):
    def marshal(self, ctx: MarshalContext, o: ta.Any) -> Value:
        raise ForbiddenTypeError(o)

    def unmarshal(self, ctx: UnmarshalContext, v: Value) -> ta.Any:
        raise ForbiddenTypeError(v)


FORBIDDEN_MARSHALER_UNMARSHALER: ta.Final = ForbiddenMarshalerUnmarshaler()
