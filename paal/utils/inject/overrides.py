import typing as ta

from .. import check
from .. import dataclasses as dc
from .elements import Element
from .elements import Elemental
from .elements import Elements
from .elements import as_elements


##


@ta.final
@dc.dataclass(frozen=True, slots=True)
class Overrides(Element):
    src: Elements
    ovr: Elements

    def __post_init__(self) -> None:
        check.isinstance(self.src, Elements)
        check.isinstance(self.ovr, Elements)


def override(src: Elemental, *ovr: Elemental) -> Elemental:
    """
    Overrides operate on keys: the override's elements for a key replace the source's wholesale, all element kinds
    alike - including multi entries and Eagers. Additive intent is instead expressed by composing outside the override.
    """

    sce = as_elements(src)
    ove = as_elements(*ovr)
    if not any(True for _ in ove):
        return sce
    return Overrides(sce, ove)


def override_(src: Elemental, *ovr: Elemental) -> Elements:
    return as_elements(override(src, *ovr))


##


@ta.final
@dc.dataclass(frozen=True, slots=True)
@dc.class_options(terse_repr=True)
class Overrider:
    ovr: Elements

    def __call__(self, src: Elements) -> Elements:
        return override_(src, self.ovr)


def overrider(*ovr: Elemental) -> Overrider:
    return Overrider(as_elements(*ovr))
