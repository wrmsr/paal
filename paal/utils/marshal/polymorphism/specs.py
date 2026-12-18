import typing as ta

from ... import check
from ... import dataclasses as dc
from ..api.naming import Naming
from ..api.specs import InternalSpec
from .api import DEFAULT_POLYMORPHIC_TYPE_TAGGING
from .api import PolymorphismSubtypeError
from .api import PolymorphismTaggingError
from .api import SubtypeSource
from .api import SuffixStripping
from .api import TypeTagging


##


@ta.final
@dc.dataclass(frozen=True, kw_only=True, slots=True)
@dc.class_options(cache_hash=True)
class PolymorphismSpec(InternalSpec):
    root: type
    sources: tuple[SubtypeSource, ...]
    tagging: TypeTagging = DEFAULT_POLYMORPHIC_TYPE_TAGGING
    naming: Naming | None = None
    suffix_stripping: SuffixStripping | None = None
    only: tuple[type, ...] | None = None

    def __post_init__(self) -> None:
        sources: ta.Any = self.sources
        if not isinstance(sources, tuple):
            object.__setattr__(self, 'sources', tuple(sources))
        check.not_empty(self.sources)
        only: ta.Any = self.only
        if only is not None and not isinstance(only, tuple):
            object.__setattr__(self, 'only', tuple(only))


@ta.final
@dc.dataclass(frozen=True, slots=True)
@dc.class_options(cache_hash=True)
class DisjointPolymorphismSpec(InternalSpec):
    specs: tuple[PolymorphismSpec, ...]

    def __post_init__(self) -> None:
        specs = tuple(self.specs)
        object.__setattr__(self, 'specs', specs)
        check.arg(len(specs) > 1)
        for s in specs:
            check.isinstance(s, PolymorphismSpec)

        if len({id(s.root) for s in specs}) != len(specs):
            raise PolymorphismSubtypeError(f'Duplicate roots: {[s.root for s in specs]!r}')

        if len({s.tagging for s in specs}) != 1:
            raise PolymorphismTaggingError(
                f'Constituent specs must agree on tagging: {[s.tagging for s in specs]!r}',
            )

    @property
    def tagging(self) -> TypeTagging:
        return self.specs[0].tagging
