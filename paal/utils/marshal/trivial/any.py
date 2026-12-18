import typing as ta

from ..api.contexts import MarshalContext
from ..api.contexts import MarshalFactoryContext
from ..api.contexts import UnmarshalContext
from ..api.types import DuplexHandler
from ..api.values import Value
from ..factories.typemap import TypeMapDuplexFactory


##


@ta.final
class AnyMarshalerUnmarshaler(DuplexHandler):
    def marshal(self, ctx: MarshalContext, o: ta.Any) -> Value:
        rt = ctx.runtime
        mfc = MarshalFactoryContext(runtime=rt)
        return rt.make_marshaler(mfc, type(o)).marshal(ctx, o)

    def unmarshal(self, ctx: UnmarshalContext, v: Value) -> ta.Any:
        return v


ANY_MARSHALER_UNMARSHALER: ta.Final = AnyMarshalerUnmarshaler()

ANY_MARSHALER_FACTORY: ta.Final = TypeMapDuplexFactory({
    ta.Any: ANY_MARSHALER_UNMARSHALER,
})
ANY_UNMARSHALER_FACTORY: ta.Final = ANY_MARSHALER_FACTORY
