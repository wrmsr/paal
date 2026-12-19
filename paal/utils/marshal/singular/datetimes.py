import typing as ta
lazy import datetime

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
class DatetimeMarshalerUnmarshaler(DuplexHandler):
    def marshal(self, ctx: MarshalContext, o: ta.Any) -> Value:
        return check.isinstance(o, datetime.datetime).isoformat()

    def unmarshal(self, ctx: UnmarshalContext, v: Value) -> ta.Any:
        return datetime.datetime.fromisoformat(check.isinstance(v, str))


@ta.final
class DateMarshalerUnmarshaler(DuplexHandler):
    def marshal(self, ctx: MarshalContext, o: ta.Any) -> Value:
        d = check.isinstance(o, datetime.date)
        if isinstance(d, datetime.datetime):
            raise TypeError(d)
        return d.isoformat()

    def unmarshal(self, ctx: UnmarshalContext, v: Value) -> ta.Any:
        return datetime.date.fromisoformat(check.isinstance(v, str))


@ta.final
class TimeMarshalerUnmarshaler(DuplexHandler):
    def marshal(self, ctx: MarshalContext, o: ta.Any) -> Value:
        return check.isinstance(o, datetime.time).isoformat()

    def unmarshal(self, ctx: UnmarshalContext, v: Value) -> ta.Any:
        return datetime.time.fromisoformat(check.isinstance(v, str))


_DATETIME_HANDLERS: ta.Final[ta.Mapping[str, DuplexHandler]] = frozendict({
    'datetime': DatetimeMarshalerUnmarshaler(),
    'date': DateMarshalerUnmarshaler(),
    'time': TimeMarshalerUnmarshaler(),
})


@ta.final
class DatetimeFactory(DuplexFactory):
    def _match(self, spec: Spec) -> DuplexHandler | None:
        if not isinstance(spec, rfl.Type):
            return None
        cls = rfl.get_runtime_type_or_none(spec)
        if cls is None or cls.__module__ != 'datetime':
            return None
        if (h := _DATETIME_HANDLERS.get(cls.__qualname__)) is None:
            return None
        if cls is getattr(datetime, cls.__qualname__, None):
            return h
        return None

    def make_marshaler(self, ctx: MarshalFactoryContext, spec: Spec) -> ta.Callable[[], Marshaler] | None:
        if (h := self._match(spec)) is None:
            return None
        return lambda: h

    def make_unmarshaler(self, ctx: UnmarshalFactoryContext, spec: Spec) -> ta.Callable[[], Unmarshaler] | None:
        if (h := self._match(spec)) is None:
            return None
        return lambda: h


DATETIME_MARSHALER_FACTORY: ta.Final = DatetimeFactory()
DATETIME_UNMARSHALER_FACTORY: ta.Final = DATETIME_MARSHALER_FACTORY
