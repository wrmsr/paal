import typing as ta

from ... import dataclasses as dc
from ..api.contexts import MarshalFactoryContext
from ..api.contexts import UnmarshalFactoryContext
from ..api.specs import Spec
from ..api.types import Marshaler
from ..api.types import MarshalerFactory
from ..api.types import Unmarshaler
from ..api.types import UnmarshalerFactory


##


@ta.final
@dc.dataclass(frozen=True, slots=True)
class MultiMarshalerFactory(MarshalerFactory):
    fs: tuple[MarshalerFactory, ...]

    def __post_init__(self) -> None:
        fs: ta.Any = self.fs
        if not isinstance(fs, tuple):
            object.__setattr__(self, 'fs', tuple(fs))

    def make_marshaler(self, ctx: MarshalFactoryContext, spec: Spec) -> ta.Callable[[], Marshaler] | None:
        for f in self.fs:
            if (m := f.make_marshaler(ctx, spec)) is not None:
                return m
        return None


@ta.final
@dc.dataclass(frozen=True, slots=True)
class MultiUnmarshalerFactory(UnmarshalerFactory):
    fs: tuple[UnmarshalerFactory, ...]

    def __post_init__(self) -> None:
        fs: ta.Any = self.fs
        if not isinstance(fs, tuple):
            object.__setattr__(self, 'fs', tuple(fs))

    def make_unmarshaler(self, ctx: UnmarshalFactoryContext, spec: Spec) -> ta.Callable[[], Unmarshaler] | None:
        for f in self.fs:
            if (u := f.make_unmarshaler(ctx, spec)) is not None:
                return u
        return None
