import abc
import collections.abc as cabc
import typing as ta

from ... import check
from ... import dataclasses as dc
from ... import reflect as rfl
from ...abstract import Abstract
from ..api.contexts import MarshalContext
from ..api.contexts import MarshalFactoryContext
from ..api.specs import Spec
from ..api.types import Marshaler
from ..api.types import MarshalerFactory
from ..api.values import Value
from .api import DEFAULT_POLYMORPHIC_TYPE_TAGGING
from .api import DisjointPolymorphism
from .api import FieldTypeTagging
from .api import Polymorphism
from .api import PolymorphismSubtypeError
from .api import SubtypeInfos
from .api import TypeTagging
from .api import WrapperTypeTagging
from .matching import get_disjoint_polymorphism_subtypes
from .matching import get_polymorphism_subtypes
from .resolving import resolve_polymorphism
from .specs import DisjointPolymorphismSpec
from .specs import PolymorphismSpec


##


class PolymorphismMarshaler(Marshaler, Abstract):
    @abc.abstractmethod
    def get_marshaler_map(self) -> ta.Mapping[type, tuple[str, Marshaler]]:
        raise NotImplementedError


class _BasePolymorphismMarshaler(PolymorphismMarshaler, Abstract):
    def __init__(self, m: ta.Mapping[type, tuple[str, Marshaler]]) -> None:
        super().__init__()

        self._m = m

    def get_marshaler_map(self) -> ta.Mapping[type, tuple[str, Marshaler]]:
        return self._m

    def _do_marshal(self, ctx: MarshalContext, o: ta.Any) -> tuple[str, Value]:
        ot = type(o)
        try:
            tag, m = self._m[ot]
        except KeyError:
            raise PolymorphismSubtypeError(ot) from None
        return (tag, m.marshal(ctx, o))


@ta.final
class WrapperPolymorphismMarshaler(_BasePolymorphismMarshaler):
    def marshal(self, ctx: MarshalContext, o: ta.Any) -> Value:
        tag, mv = self._do_marshal(ctx, o)
        return {tag: mv}


@ta.final
class FieldPolymorphismMarshaler(_BasePolymorphismMarshaler):
    def __init__(self, m: ta.Mapping[type, tuple[str, Marshaler]], tf: str) -> None:
        super().__init__(m)

        self._tag_field = tf

    @property
    def tag_field(self) -> str:
        return self._tag_field

    def marshal(self, ctx: MarshalContext, o: ta.Any) -> Value:
        tag, mv = self._do_marshal(ctx, o)
        return {self._tag_field: tag, **check.isinstance(mv, cabc.Mapping)}


def make_polymorphism_marshaler(
        subtypes: SubtypeInfos,
        tt: TypeTagging,
        ctx: MarshalFactoryContext,
) -> Marshaler:
    check.not_empty(subtypes)
    m: dict[type, tuple[str, Marshaler]] = {
        i.ty: (i.tag, ctx.make_marshaler(i.ty))
        for i in subtypes
    }
    if isinstance(tt, WrapperTypeTagging):
        return WrapperPolymorphismMarshaler(m)
    if isinstance(tt, FieldTypeTagging):
        return FieldPolymorphismMarshaler(m, tt.field)
    raise TypeError(tt)


@ta.final
@dc.dataclass(frozen=True, slots=True)
class PolymorphismMarshalerFactory(MarshalerFactory):
    p: Polymorphism | DisjointPolymorphism
    tt: TypeTagging = DEFAULT_POLYMORPHIC_TYPE_TAGGING

    def make_marshaler(self, ctx: MarshalFactoryContext, spec: Spec) -> ta.Callable[[], Marshaler] | None:
        if not isinstance(spec, rfl.Type):
            return None
        if isinstance(self.p, DisjointPolymorphism):
            sts = get_disjoint_polymorphism_subtypes(spec, self.p)
        else:
            sts = get_polymorphism_subtypes(spec, self.p)
        if sts is None:
            return None
        return lambda: make_polymorphism_marshaler(sts, self.tt, ctx)


@ta.final
class PolymorphismSpecMarshalerFactory(MarshalerFactory):
    """Consumes PolymorphismSpecs and DisjointPolymorphismSpecs."""

    def make_marshaler(self, ctx: MarshalFactoryContext, spec: Spec) -> ta.Callable[[], Marshaler] | None:
        if isinstance(spec, DisjointPolymorphismSpec):
            dp = DisjointPolymorphism(tuple(resolve_polymorphism(ctx, s) for s in spec.specs))
            sts = dp.merge_subtypes()
            return lambda: make_polymorphism_marshaler(sts, spec.tagging, ctx)

        if not isinstance(spec, PolymorphismSpec):
            return None

        poly = resolve_polymorphism(ctx, spec)
        return lambda: make_polymorphism_marshaler(poly.subtypes, spec.tagging, ctx)
