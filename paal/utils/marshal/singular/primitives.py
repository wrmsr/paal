import typing as ta

from ... import dataclasses as dc
from ..api.contexts import MarshalContext
from ..api.contexts import UnmarshalContext
from ..api.types import DuplexHandler
from ..api.values import Value
from ..factories.typemap import TypeMapDuplexFactory


##


PRIMITIVE_TYPES: ta.Final[tuple[type, ...]] = (
    int,
    float,
    bool,
    str,
    type(None),
)


@ta.final
@dc.dataclass(frozen=True, slots=True)
class PrimitiveMarshalerUnmarshaler(DuplexHandler):
    ty: type

    def _convert(self, v: ta.Any) -> ta.Any:
        ty = self.ty
        if ty is type(None):
            if v is None:
                return None
            raise TypeError(v)
        if ty is bool:
            if type(v) is bool:
                return v
            raise TypeError(v)
        if ty is int:
            if type(v) is int:
                return v
            if isinstance(v, int) and not isinstance(v, bool):
                return int(v)
            raise TypeError(v)
        if ty is float:
            if type(v) is float:
                return v
            if isinstance(v, (int, float)) and not isinstance(v, bool):
                return float(v)
            raise TypeError(v)
        if ty is str:
            if type(v) is str:
                return v
            if isinstance(v, str):
                return str(v)
            raise TypeError(v)
        raise TypeError(ty)

    def marshal(self, ctx: MarshalContext, o: ta.Any) -> Value:
        return self._convert(o)

    def unmarshal(self, ctx: UnmarshalContext, v: Value) -> ta.Any:
        return self._convert(v)


PRIMITIVE_MARSHALER_FACTORY: ta.Final = TypeMapDuplexFactory({
    t: PrimitiveMarshalerUnmarshaler(t) for t in PRIMITIVE_TYPES
})
PRIMITIVE_UNMARSHALER_FACTORY: ta.Final = PRIMITIVE_MARSHALER_FACTORY
