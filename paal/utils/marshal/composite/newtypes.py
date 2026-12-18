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


def _newtype_supertype(spec: Spec) -> rfl.Type | None:
    if isinstance(spec, rfl.Instance) and (st := spec.type.new_type_supertype) is not None:
        return st
    return None


@ta.final
class NewtypeMarshalerFactory(MarshalerFactory):
    def make_marshaler(self, ctx: MarshalFactoryContext, spec: Spec) -> ta.Callable[[], Marshaler] | None:
        if (st := _newtype_supertype(spec)) is None:
            return None
        return lambda: ctx.make_marshaler(st)


@ta.final
class NewtypeUnmarshalerFactory(UnmarshalerFactory):
    def make_unmarshaler(self, ctx: UnmarshalFactoryContext, spec: Spec) -> ta.Callable[[], Unmarshaler] | None:
        if (st := _newtype_supertype(spec)) is None:
            return None
        return lambda: ctx.make_unmarshaler(st)
