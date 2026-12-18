import typing as ta

from ... import dataclasses as dc
from ..api.contexts import MarshalContext
from ..api.contexts import UnmarshalContext
from ..api.types import DuplexHandler
from ..api.values import Value


##


@ta.final
@dc.dataclass(frozen=True, slots=True)
class ConstMarshalerUnmarshaler(DuplexHandler):
    v: ta.Any

    def marshal(self, ctx: MarshalContext, o: ta.Any) -> Value:
        return self.v

    def unmarshal(self, ctx: UnmarshalContext, v: Value) -> ta.Any:
        return self.v
