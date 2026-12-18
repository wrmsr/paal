import typing as ta

from ... import check
from ... import reflect as rfl
from ..api.contexts import MarshalFactoryContext
from ..api.contexts import UnmarshalFactoryContext
from ..api.metadata import get_single_class_metadata
from ..api.specs import Spec
from ..api.types import DuplexFactory
from ..api.types import Marshaler
from ..api.types import Unmarshaler
from .api import PolymorphismMetadata
from .specs import DisjointPolymorphismSpec
from .specs import PolymorphismSpec


##


def _get_polymorphism_metadata(cls: type) -> PolymorphismMetadata | None:
    return get_single_class_metadata(cls, PolymorphismMetadata)


def _make_metadata_spec(
        cls: type,
        pmd: PolymorphismMetadata,
        *,
        only: tuple[type, ...] | None = None,
) -> PolymorphismSpec:
    return PolymorphismSpec(
        root=cls,
        sources=pmd.sources,
        tagging=pmd.type_tagging,
        naming=pmd.naming,
        suffix_stripping=pmd.suffix_stripping,
        only=only,
    )


@ta.final
class PolymorphismMetadataFactory(DuplexFactory):
    """Derives PolymorphismSpecs from classes explicitly decorated with `@set_polymorphic`."""

    def _derive_spec(self, spec: Spec) -> PolymorphismSpec | None:
        if not isinstance(spec, rfl.Type):
            return None
        if (cls := rfl.get_runtime_type_or_none(spec)) is None:
            return None
        if (pmd := _get_polymorphism_metadata(cls)) is None:
            return None
        return _make_metadata_spec(cls, pmd)

    def make_marshaler(self, ctx: MarshalFactoryContext, spec: Spec) -> ta.Callable[[], Marshaler] | None:
        if (psp := self._derive_spec(spec)) is None:
            return None
        return lambda: ctx.make_marshaler(psp)

    def make_unmarshaler(self, ctx: UnmarshalFactoryContext, spec: Spec) -> ta.Callable[[], Unmarshaler] | None:
        if (psp := self._derive_spec(spec)) is None:
            return None
        return lambda: ctx.make_unmarshaler(psp)


@ta.final
class PolymorphismMetadataUnionFactory(DuplexFactory):
    """Derives specs from unions whose members all share `@set_polymorphic` ancestor(s)."""

    def _find_metadata_root(self, cls: type) -> type | None:
        for mro_cls in cls.__mro__[:-1]:
            if _get_polymorphism_metadata(mro_cls) is not None:
                return mro_cls
        return None

    def _derive_spec(self, spec: Spec) -> PolymorphismSpec | DisjointPolymorphismSpec | None:
        if not isinstance(spec, rfl.UnionType):
            return None

        tys = [rfl.get_runtime_type_or_none(it) for it in spec.items]
        if any(t is None for t in tys):
            return None
        members = ta.cast('list[type]', tys)

        by_root: dict[type, list[type]] = {}
        for m in members:
            if (root := self._find_metadata_root(m)) is None:
                return None
            by_root.setdefault(root, []).append(m)

        specs = tuple(
            _make_metadata_spec(
                root,
                check.not_none(_get_polymorphism_metadata(root)),
                only=None if root in ms else tuple(sorted(set(ms), key=lambda c: (c.__module__, c.__qualname__))),
            )
            for root, ms in sorted(by_root.items(), key=lambda kv: (kv[0].__module__, kv[0].__qualname__))
        )

        if len(specs) == 1:
            return specs[0]
        return DisjointPolymorphismSpec(specs)

    def make_marshaler(self, ctx: MarshalFactoryContext, spec: Spec) -> ta.Callable[[], Marshaler] | None:
        if (psp := self._derive_spec(spec)) is None:
            return None
        return lambda: ctx.make_marshaler(psp)

    def make_unmarshaler(self, ctx: UnmarshalFactoryContext, spec: Spec) -> ta.Callable[[], Unmarshaler] | None:
        if (psp := self._derive_spec(spec)) is None:
            return None
        return lambda: ctx.make_unmarshaler(psp)
