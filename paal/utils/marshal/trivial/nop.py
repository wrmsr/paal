import typing as ta

from ..api.contexts import MarshalContext
from ..api.contexts import UnmarshalContext
from ..api.types import DuplexHandler
from ..api.values import Value


##


@ta.final
class NopMarshalerUnmarshaler(DuplexHandler):
    def marshal(self, ctx: MarshalContext, o: ta.Any) -> Value:
        return o

    def unmarshal(self, ctx: UnmarshalContext, v: Value) -> ta.Any:
        return v


NOP_MARSHALER_UNMARSHALER: ta.Final = NopMarshalerUnmarshaler()
