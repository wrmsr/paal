import typing as ta
lazy import base64

from ... import check
from ... import dataclasses as dc
from ..api.contexts import MarshalContext
from ..api.contexts import UnmarshalContext
from ..api.types import DuplexHandler
from ..api.values import Value
from ..factories.typemap import TypeMapDuplexFactory


T = ta.TypeVar('T', bytes, bytearray)


##


@ta.final
@dc.dataclass(frozen=True, slots=True)
class BytesMarshalerUnmarshaler(DuplexHandler, ta.Generic[T]):
    ty: type[T]

    def marshal(self, ctx: MarshalContext, o: ta.Any) -> Value:
        raw = check.isinstance(o, (bytes, bytearray))
        if ctx.options.raw_bytes:
            return self.ty(raw)
        return base64.b64encode(raw).decode('ascii')

    def unmarshal(self, ctx: UnmarshalContext, v: Value) -> T:
        if ctx.options.raw_bytes:
            return self.ty(check.isinstance(v, (bytes, bytearray)))
        return self.ty(base64.b64decode(check.isinstance(v, str).encode('ascii')))


@ta.final
@dc.dataclass(frozen=True, slots=True)
class Base64MarshalerUnmarshaler(DuplexHandler, ta.Generic[T]):
    ty: type[T]

    def marshal(self, ctx: MarshalContext, o: ta.Any) -> str:
        return base64.b64encode(check.isinstance(o, (bytes, bytearray))).decode('ascii')

    def unmarshal(self, ctx: UnmarshalContext, v: Value) -> T:
        return self.ty(base64.b64decode(check.isinstance(v, str).encode('ascii')))


BYTES_TYPES: ta.Final[tuple[type, ...]] = (
    bytes,
    bytearray,
)

BYTES_MARSHALER_FACTORY: ta.Final = TypeMapDuplexFactory({
    ty: BytesMarshalerUnmarshaler(ty) for ty in BYTES_TYPES
})
BYTES_UNMARSHALER_FACTORY: ta.Final = BYTES_MARSHALER_FACTORY
