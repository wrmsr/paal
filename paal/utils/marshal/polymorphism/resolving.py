import typing as ta

from ...abstract import is_abstract
from ..api.contexts import BaseFactoryContext
from ..api.naming import translate_name
from .api import ConfigsSubtypeSource
from .api import ExplicitSubtypeSource
from .api import Polymorphism
from .api import PolymorphismSubtypeError
from .api import SubclassesSubtypeSource
from .api import SubtypeConfig
from .api import SubtypeInfo
from .api import SubtypeInfos
from .api import SubtypeSource
from .api import concrete_deep_subclasses
from .api import make_suffix_stripper
from .specs import PolymorphismSpec


##


class _RawSubtype(ta.NamedTuple):
    ty: type
    name: str
    tag: str | None
    alts: tuple[str, ...]


class _PolymorphismResolver:
    def __init__(self, ctx: BaseFactoryContext, spec: PolymorphismSpec) -> None:
        super().__init__()

        self._ctx = ctx
        self._spec = spec

    def _collect_source(self, source: SubtypeSource) -> list[_RawSubtype]:
        raws: list[_RawSubtype] = []

        if isinstance(source, ExplicitSubtypeSource):
            for i in source.subtypes:
                raws.append(_RawSubtype(
                    ty=i.ty,
                    name=i.ty.__name__,
                    tag=i.tag,
                    alts=tuple(i.alts),
                ))

        elif isinstance(source, SubclassesSubtypeSource):
            for sub_ty in concrete_deep_subclasses(self._spec.root):
                raws.append(_RawSubtype(
                    ty=sub_ty,
                    name=sub_ty.__name__,
                    tag=None,
                    alts=(),
                ))

        elif isinstance(source, ConfigsSubtypeSource):
            for sc in self._ctx.get_configs(self._spec.root).get_all(SubtypeConfig):
                raws.append(_RawSubtype(
                    ty=sc.ty,
                    name=sc.ty.__name__,
                    tag=sc.tag,
                    alts=tuple(sc.alts or ()),
                ))

        else:
            raise TypeError(source)

        return raws

    def _merge_raws(self, raws: ta.Iterable[_RawSubtype]) -> list[_RawSubtype]:
        merged: dict[type, _RawSubtype] = {}

        for r in raws:
            if (x := merged.get(r.ty)) is None:
                merged[r.ty] = r
                continue

            if x.tag is not None and r.tag is not None and x.tag != r.tag:
                raise PolymorphismSubtypeError(
                    f'Conflicting explicit tags for subtype {r.ty!r} of {self._spec.root!r}: {x.tag!r}, {r.tag!r}',
                )

            merged[r.ty] = x._replace(
                tag=x.tag if x.tag is not None else r.tag,
                alts=(*x.alts, *(a for a in r.alts if a not in x.alts)),
            )

        return list(merged.values())

    def _derive_tags(self, raws: ta.Sequence[_RawSubtype]) -> list[SubtypeInfo]:
        spec = self._spec
        derived = [r for r in raws if r.tag is None]
        strip_suffix = make_suffix_stripper(
            spec.suffix_stripping,
            spec.root.__name__,
            {r.name for r in derived},
        )

        out: list[SubtypeInfo] = []
        for r in raws:
            if (tag := r.tag) is None:
                tag = strip_suffix(r.name)
                if spec.naming is not None:
                    tag = translate_name(tag, spec.naming)
            out.append(SubtypeInfo(r.ty, tag, frozenset(r.alts)))
        return out

    def _restrict(self, poly: Polymorphism) -> Polymorphism:
        if (only := self._spec.only) is None:
            return poly
        if any(m is self._spec.root for m in only):
            return poly

        out: dict[type, SubtypeInfo] = {}
        for m in only:
            if (i := poly.subtypes.by_ty.get(m)) is not None:
                out[i.ty] = i
            elif (
                    is_abstract(m) and
                    issubclass(m, self._spec.root) and
                    (covered := [c for c in poly.subtypes if issubclass(c.ty, m)])
            ):
                for c in covered:
                    out[c.ty] = c
            else:
                raise PolymorphismSubtypeError(
                    f'Union member {m!r} is not a resolved subtype (or covering base) of {self._spec.root!r}',
                )

        return Polymorphism(self._spec.root, SubtypeInfos(tuple(out.values())))

    def resolve(self) -> Polymorphism:
        raws: list[_RawSubtype] = []
        for source in self._spec.sources:
            raws.extend(self._collect_source(source))

        merged = self._merge_raws(raws)
        if not merged:
            raise PolymorphismSubtypeError(
                f'No subtypes resolved for {self._spec.root!r} from {self._spec.sources!r}',
            )

        subtypes = self._derive_tags(merged)
        poly = Polymorphism(self._spec.root, SubtypeInfos(tuple(subtypes)))
        return self._restrict(poly)


def resolve_polymorphism(ctx: BaseFactoryContext, spec: PolymorphismSpec) -> Polymorphism:
    return _PolymorphismResolver(ctx, spec).resolve()
