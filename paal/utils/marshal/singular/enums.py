import enum
import typing as ta

from ... import check
from ... import dataclasses as dc
from ... import reflect as rfl
from ..api.contexts import MarshalContext
from ..api.contexts import MarshalFactoryContext
from ..api.contexts import UnmarshalContext
from ..api.contexts import UnmarshalFactoryContext
from ..api.specs import Spec
from ..api.types import Marshaler
from ..api.types import MarshalerFactory
from ..api.types import Unmarshaler
from ..api.types import UnmarshalerFactory
from ..api.values import Value


##


@ta.final
@dc.dataclass(frozen=True, slots=True)
class EnumNameMarshaler(Marshaler):
    ty: type[enum.Enum]

    def marshal(self, ctx: MarshalContext, o: ta.Any) -> Value:
        return check.isinstance(o, self.ty).name


@ta.final
@dc.dataclass(frozen=True, slots=True)
class EnumNameUnmarshaler(Unmarshaler):
    ty: type[enum.Enum]

    def unmarshal(self, ctx: UnmarshalContext, v: Value) -> ta.Any:
        return self.ty[check.isinstance(v, str)]


@ta.final
@dc.dataclass(frozen=True, slots=True)
class EnumValueMarshaler(Marshaler):
    ty: type[enum.Enum]

    def marshal(self, ctx: MarshalContext, o: ta.Any) -> Value:
        return check.isinstance(o, self.ty).value


@ta.final
@dc.dataclass(frozen=True, slots=True)
class EnumValueUnmarshaler(Unmarshaler):
    ty: type[enum.Enum]

    def unmarshal(self, ctx: UnmarshalContext, v: Value) -> ta.Any:
        return self.ty(v)


##


class EnumMode(enum.Enum):
    NAME = 'name'
    VALUE = 'value'


@ta.final
@dc.dataclass(frozen=True, slots=True)
class EnumMarshalerFactory(MarshalerFactory):
    mode: EnumMode = EnumMode.NAME

    def make_marshaler(self, ctx: MarshalFactoryContext, spec: Spec) -> ta.Callable[[], Marshaler] | None:
        if not isinstance(spec, rfl.Type):
            return None
        if (ety := rfl.get_runtime_type_or_none(spec)) is None or not issubclass(ety, enum.Enum):
            return None
        cls: type[Marshaler] = EnumNameMarshaler if self.mode is EnumMode.NAME else EnumValueMarshaler
        return lambda: cls(ety)  # type: ignore[call-arg]


@ta.final
@dc.dataclass(frozen=True, slots=True)
class EnumUnmarshalerFactory(UnmarshalerFactory):
    mode: EnumMode = EnumMode.NAME

    def make_unmarshaler(self, ctx: UnmarshalFactoryContext, spec: Spec) -> ta.Callable[[], Unmarshaler] | None:
        if not isinstance(spec, rfl.Type):
            return None
        if (ety := rfl.get_runtime_type_or_none(spec)) is None or not issubclass(ety, enum.Enum):
            return None
        cls: type[Unmarshaler] = EnumNameUnmarshaler if self.mode is EnumMode.NAME else EnumValueUnmarshaler
        return lambda: cls(ety)  # type: ignore[call-arg]
