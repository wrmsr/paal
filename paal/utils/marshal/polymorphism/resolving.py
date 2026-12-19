import threading
import typing as ta
import weakref

from ...abstract import is_abstract
from ...objects import Identity
from ..api.contexts import BaseFactoryContext
from ..api.naming import translate_name
from .api import ConfigsSubtypeSource
from .api import ExplicitSubtypeSource
from .api import LazySubtype
from .api import ManifestsSubtypeSource
from .api import Polymorphism
from .api import PolymorphismSubtypeError
from .api import SubclassesSubtypeSource
from .api import SubtypeConfig
from .api import SubtypeInfo
from .api import SubtypeInfos
from .api import SubtypeSource
from .api import cls_fqcn
from .api import concrete_deep_subclasses
from .api import make_suffix_stripper
from .specs import PolymorphismSpec
lazy from ... import manifests as _manifests
lazy from . import manifests as _msh_manifests


if ta.TYPE_CHECKING:
    from ...manifests.loading import ManifestLoader
    from .manifests import SubtypeManifest


##


_MANIFEST_INDEX_LOCK = threading.Lock()
_MANIFEST_INDEX_BY_LOADER: weakref.WeakKeyDictionary[ta.Any, ta.Mapping[str, tuple[SubtypeManifest, ...]]] = (
    weakref.WeakKeyDictionary()
)


def _subtype_manifests_by_base_path(
        loader: ManifestLoader,
) -> ta.Mapping[str, tuple[SubtypeManifest, ...]]:
    if (cached := _MANIFEST_INDEX_BY_LOADER.get(loader)) is not None:
        return cached
    with _MANIFEST_INDEX_LOCK:
        if (cached := _MANIFEST_INDEX_BY_LOADER.get(loader)) is not None:
            return cached
        dct: dict[str, list[SubtypeManifest]] = {}
        for v in loader.load_values(_msh_manifests.SubtypeManifest):
            dct.setdefault(v.resolve_base_path(), []).append(v)
        frozen = {k: tuple(vs) for k, vs in dct.items()}
        _MANIFEST_INDEX_BY_LOADER[loader] = frozen
        return frozen


def _manifest_raw_subtype(v: SubtypeManifest) -> _RawSubtype:
    return _RawSubtype(
        ty=LazySubtype(v.fqcn, v.resolve),
        name=v.attr,
        tag=v.tag,
        alts=tuple(v.alts or ()),
    )


##


class _RawSubtype(ta.NamedTuple):
    ty: type | LazySubtype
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
                    name=i.ty.fqcn.rsplit('.', 1)[-1] if isinstance(i.ty, LazySubtype) else i.ty.__name__,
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

        elif isinstance(source, ManifestsSubtypeSource):
            loader = _manifests.or_global_manifest_loader(source.loader)
            root_path = cls_fqcn(self._spec.root)
            if root_path is not None:
                for v in _subtype_manifests_by_base_path(loader).get(root_path, ()):
                    raws.append(_manifest_raw_subtype(v))

        else:
            raise TypeError(source)

        return raws

    def _merge_raws(self, raws: ta.Iterable[_RawSubtype]) -> list[_RawSubtype]:
        # Dedupe by fqcn when available (unifying manifest LazySubtypes with concrete subclasses without resolving)
        # and by type identity otherwise.
        merged: dict[str | Identity[ta.Any], _RawSubtype] = {}

        for r in raws:
            if isinstance(r.ty, LazySubtype):
                k: str | Identity[ta.Any] = r.ty.fqcn
            else:
                fq = cls_fqcn(r.ty)
                k = fq if fq is not None else Identity(r.ty)

            if (x := merged.get(k)) is None:
                merged[k] = r
                continue

            if isinstance(x.ty, type) and isinstance(r.ty, type) and x.ty is not r.ty:
                raise PolymorphismSubtypeError(
                    f'Distinct subtype classes sharing fqcn {k!r} for {self._spec.root!r}: {x.ty!r}, {r.ty!r}',
                )

            if x.tag is not None and r.tag is not None and x.tag != r.tag:
                raise PolymorphismSubtypeError(
                    f'Conflicting explicit tags for subtype {k!r} of {self._spec.root!r}: {x.tag!r}, {r.tag!r}',
                )

            merged[k] = x._replace(
                ty=x.ty if isinstance(x.ty, type) else r.ty,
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

        out: dict[str | Identity[ta.Any], SubtypeInfo] = {}
        for m in only:
            if (i := poly.subtypes.by_ty.get(m)) is not None:
                out[i.fqcn if i.fqcn is not None else Identity(i.ty)] = i
            elif (
                    (mf := cls_fqcn(m)) is not None and
                    (i := poly.subtypes.lazy_by_fqcn.get(mf)) is not None
            ):
                out[mf] = i
            elif (
                    is_abstract(m) and
                    issubclass(m, self._spec.root) and
                    (covered := [c for c in poly.subtypes if c.cls is not None and issubclass(c.cls, m)])
            ):
                for c in covered:
                    out[c.fqcn if c.fqcn is not None else Identity(c.ty)] = c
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
