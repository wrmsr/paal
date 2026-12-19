import abc
import collections.abc as cabc
import typing as ta

from ... import check
from ... import dataclasses as dc
from ... import reflect as rfl
from ...abstract import Abstract
from ..api.contexts import UnmarshalContext
from ..api.contexts import UnmarshalFactoryContext
from ..api.specs import Spec
from ..api.types import Unmarshaler
from ..api.types import UnmarshalerFactory
from ..api.values import Value
from .api import DEFAULT_POLYMORPHIC_TYPE_TAGGING
from .api import DisjointPolymorphism
from .api import FieldTypeTagging
from .api import LazySubtype
from .api import Polymorphism
from .api import PolymorphismTagError
from .api import SubtypeInfos
from .api import TypeTagging
from .api import WrapperTypeTagging
from .matching import get_disjoint_polymorphism_subtypes
from .matching import get_polymorphism_subtypes
from .resolving import resolve_polymorphism
from .specs import DisjointPolymorphismSpec
from .specs import PolymorphismSpec


##


class PolymorphismUnmarshaler(Unmarshaler, Abstract):
    @abc.abstractmethod
    def get_unmarshaler_map(self) -> ta.Mapping[str, Unmarshaler]:
        raise NotImplementedError


class _BasePolymorphismUnmarshaler(PolymorphismUnmarshaler, Abstract):
    def __init__(self, m: ta.Mapping[str, Unmarshaler]) -> None:
        super().__init__()

        self._m = m

    def get_unmarshaler_map(self) -> ta.Mapping[str, Unmarshaler]:
        return self._m

    def _do_unmarshal(self, ctx: UnmarshalContext, tag: str, iv: Value) -> ta.Any:
        try:
            u = self._m[tag]
        except KeyError:
            raise PolymorphismTagError(tag) from None
        return u.unmarshal(ctx, iv)


@ta.final
class WrapperPolymorphismUnmarshaler(_BasePolymorphismUnmarshaler):
    def unmarshal(self, ctx: UnmarshalContext, v: Value) -> ta.Any:
        ma = check.isinstance(v, cabc.Mapping)
        [(tag, iv)] = ma.items()
        return self._do_unmarshal(ctx, check.isinstance(tag, str), iv)


@ta.final
class FieldPolymorphismUnmarshaler(_BasePolymorphismUnmarshaler):
    def __init__(self, m: ta.Mapping[str, Unmarshaler], tf: str) -> None:
        super().__init__(m)

        self._tag_field = tf

    @property
    def tag_field(self) -> str:
        return self._tag_field

    def unmarshal(self, ctx: UnmarshalContext, v: Value) -> ta.Any:
        ma = dict(check.isinstance(v, cabc.Mapping))
        tag = check.isinstance(ma.pop(self._tag_field), str)
        return self._do_unmarshal(ctx, tag, ma)


@ta.final
@dc.dataclass(frozen=True, slots=True)
class _LazySubtypeUnmarshaler(Unmarshaler):
    """Stands in for a lazily-declared subtype: first wire-tag hit imports only that subtype's class."""

    lz: LazySubtype

    def unmarshal(self, ctx: UnmarshalContext, v: Value) -> ta.Any:
        ty = self.lz.resolve()
        u = ctx.runtime.make_unmarshaler(UnmarshalFactoryContext(runtime=ctx.runtime), ty)
        return u.unmarshal(ctx, v)


def make_polymorphism_unmarshaler(
        subtypes: SubtypeInfos,
        tt: TypeTagging,
        ctx: UnmarshalFactoryContext,
) -> Unmarshaler:
    check.not_empty(subtypes)
    m: dict[str, Unmarshaler] = {}
    for i in subtypes:
        u: Unmarshaler
        if (c := i.cls) is not None:
            u = ctx.make_unmarshaler(c)
        else:
            u = _LazySubtypeUnmarshaler(check.isinstance(i.ty, LazySubtype))
        for t in (i.tag, *i.alts):
            m[t] = u

    if isinstance(tt, WrapperTypeTagging):
        return WrapperPolymorphismUnmarshaler(m)
    if isinstance(tt, FieldTypeTagging):
        return FieldPolymorphismUnmarshaler(m, tt.field)
    raise TypeError(tt)


@ta.final
@dc.dataclass(frozen=True, slots=True)
class PolymorphismUnmarshalerFactory(UnmarshalerFactory):
    p: Polymorphism | DisjointPolymorphism
    tt: TypeTagging = DEFAULT_POLYMORPHIC_TYPE_TAGGING

    def make_unmarshaler(self, ctx: UnmarshalFactoryContext, spec: Spec) -> ta.Callable[[], Unmarshaler] | None:
        if not isinstance(spec, rfl.Type):
            return None
        if isinstance(self.p, DisjointPolymorphism):
            sts = get_disjoint_polymorphism_subtypes(spec, self.p)
        else:
            sts = get_polymorphism_subtypes(spec, self.p)
        if sts is None:
            return None
        return lambda: make_polymorphism_unmarshaler(sts, self.tt, ctx)


@ta.final
class PolymorphismSpecUnmarshalerFactory(UnmarshalerFactory):
    """Consumes PolymorphismSpecs and DisjointPolymorphismSpecs."""

    def make_unmarshaler(self, ctx: UnmarshalFactoryContext, spec: Spec) -> ta.Callable[[], Unmarshaler] | None:
        if isinstance(spec, DisjointPolymorphismSpec):
            dp = DisjointPolymorphism(tuple(resolve_polymorphism(ctx, s) for s in spec.specs))
            sts = dp.merge_subtypes()
            return lambda: make_polymorphism_unmarshaler(sts, spec.tagging, ctx)

        if not isinstance(spec, PolymorphismSpec):
            return None

        poly = resolve_polymorphism(ctx, spec)
        return lambda: make_polymorphism_unmarshaler(poly.subtypes, spec.tagging, ctx)
