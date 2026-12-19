"""
Static manifest declaration for polymorphic marshal subtypes.

Usage (inline comment directly above the subtype class definition):

    # @paal-manifest $.utils.marshal.SubtypeManifest(base='..types.Event')
    @ta.final
    @dc.dataclass(frozen=True, slots=True)
    class MessageSentEvent(Event):
        ...

Tags are derived at runtime from `attr` (the subtype class name) per the polymorphic base's naming and suffix-stripping
configuration unless `tag`/`alts` are explicitly overridden on the manifest.
"""
import typing as ta

from ... import check
from ... import dataclasses as dc
from ...manifests.base import AttrManifest
from ...manifests.paths import resolve_manifest_path


##


@ta.final
@dc.dataclass(frozen=True, slots=True)
class SubtypeManifest(AttrManifest):
    """Declares a concrete subtype of a polymorphic marshal root without eagerly importing it."""

    base: str

    tag: str | None = None
    alts: tuple[str, ...] | None = None

    def __post_init__(self) -> None:
        check.non_empty_str(self.base)
        if self.tag is not None:
            check.non_empty_str(self.tag)
        alts: ta.Any = self.alts
        if alts is not None and not isinstance(alts, tuple):
            object.__setattr__(self, 'alts', tuple(check.not_isinstance(alts, str)))

    def prepare_for_manifest_gen(self, *, package: str, root_package: str) -> SubtypeManifest:
        full = resolve_manifest_path(self.base, package=package, root_package=root_package)
        if full.startswith(f'{root_package}.'):
            norm = f'${full[len(root_package):]}'
        else:
            norm = full
        if norm == self.base:
            return self
        return SubtypeManifest(
            base=norm,
            tag=self.tag,
            alts=self.alts,
            module=self.module,
            attr=self.attr,
        )

    def resolve_base_path(self) -> str:
        """Return the base class's absolute dotted path."""

        return self.resolve_path(self.base)
