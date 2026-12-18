import typing as ta

from ... import reflect as rfl
from ..api.contexts import MarshalFactoryContext
from ..api.contexts import UnmarshalFactoryContext
from ..api.specs import Spec
from ..api.types import Marshaler
from ..api.types import MarshalerFactory
from ..api.types import Unmarshaler
from ..api.types import UnmarshalerFactory


##


def _unwrap_alias_or_annotated(spec: Spec) -> rfl.Type | None:
    if isinstance(spec, rfl.TypeAliasType):
        return rfl.get_type_alias_target(spec)
    if isinstance(spec, rfl.AnnotatedType):
        return spec.item
    return None


@ta.final
class TypeAliasMarshalerFactory(MarshalerFactory):
    def make_marshaler(self, ctx: MarshalFactoryContext, spec: Spec) -> ta.Callable[[], Marshaler] | None:
        if (target := _unwrap_alias_or_annotated(spec)) is None:
            return None
        return lambda: ctx.make_marshaler(target)


@ta.final
class TypeAliasUnmarshalerFactory(UnmarshalerFactory):
    def make_unmarshaler(self, ctx: UnmarshalFactoryContext, spec: Spec) -> ta.Callable[[], Unmarshaler] | None:
        if (target := _unwrap_alias_or_annotated(spec)) is None:
            return None
        return lambda: ctx.make_unmarshaler(target)
