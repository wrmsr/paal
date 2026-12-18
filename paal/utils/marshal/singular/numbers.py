import typing as ta
lazy import decimal
lazy import fractions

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
class DecimalMarshalerUnmarshaler(DuplexHandler):
    def marshal(self, ctx: MarshalContext, o: ta.Any) -> Value:
        return str(check.isinstance(o, decimal.Decimal))

    def unmarshal(self, ctx: UnmarshalContext, v: Value) -> ta.Any:
        if isinstance(v, (str, int, float)) and not isinstance(v, bool):
            return decimal.Decimal(str(v))
        raise TypeError(v)


@ta.final
class FractionMarshalerUnmarshaler(DuplexHandler):
    def marshal(self, ctx: MarshalContext, o: ta.Any) -> Value:
        return str(check.isinstance(o, fractions.Fraction))

    def unmarshal(self, ctx: UnmarshalContext, v: Value) -> ta.Any:
        if isinstance(v, (str, int)) and not isinstance(v, bool):
            return fractions.Fraction(v)
        raise TypeError(v)


_DECIMAL_HANDLER: ta.Final = DecimalMarshalerUnmarshaler()
_FRACTION_HANDLER: ta.Final = FractionMarshalerUnmarshaler()


@ta.final
class NumbersFactory(DuplexFactory):
    def _match(self, spec: Spec) -> DuplexHandler | None:
        if not isinstance(spec, rfl.Type):
            return None
        cls = rfl.get_runtime_type_or_none(spec)
        if cls is None:
            return None
        if cls.__module__ == 'decimal' and cls.__qualname__ == 'Decimal' and cls is decimal.Decimal:
            return _DECIMAL_HANDLER
        if cls.__module__ == 'fractions' and cls.__qualname__ == 'Fraction' and cls is fractions.Fraction:
            return _FRACTION_HANDLER
        return None

    def make_marshaler(self, ctx: MarshalFactoryContext, spec: Spec) -> ta.Callable[[], Marshaler] | None:
        if (h := self._match(spec)) is None:
            return None
        return lambda: h

    def make_unmarshaler(self, ctx: UnmarshalFactoryContext, spec: Spec) -> ta.Callable[[], Unmarshaler] | None:
        if (h := self._match(spec)) is None:
            return None
        return lambda: h


NUMBERS_MARSHALER_FACTORY: ta.Final = NumbersFactory()
NUMBERS_UNMARSHALER_FACTORY: ta.Final = NUMBERS_MARSHALER_FACTORY
