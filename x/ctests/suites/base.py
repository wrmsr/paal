"""Base interface and filtering helpers for C compiler test suites."""
import abc
import dataclasses as dc
import pathlib
import typing as ta

from ..types import Case
from ..types import DiscoverContext
from ..types import SkipCategory
from ..types import SkipReason


##


@dc.dataclass(frozen=True, slots=True)
class SkipRule:
    category: SkipCategory
    detail: str
    applies_to_cc_only: bool = False


def resolve_skip(
        rule: SkipRule | None,
        ctx: DiscoverContext,
) -> SkipReason | None:
    if rule is None:
        return None

    if ctx.cc_only and not rule.applies_to_cc_only:
        return None

    if rule.category is SkipCategory.KNOWN_GAP and ctx.include_known_gaps:
        return None

    if rule.category is SkipCategory.INVALID_TEST and ctx.include_invalid:
        return None

    return SkipReason(category=rule.category, detail=rule.detail)


class CTestSuite(abc.ABC):
    name: str
    description: str
    default_rel_root: str

    def validate_root(self, root: pathlib.Path) -> None:
        if not root.is_dir():
            raise ValueError(
                f'Suite {self.name!r} checkout missing at {root}. '
                f'Initialize submodules with: git submodule update --init {self.default_rel_root}',
            )

    @abc.abstractmethod
    def discover(
            self,
            root: pathlib.Path,
            ctx: DiscoverContext,
    ) -> ta.Iterator[Case]:
        raise NotImplementedError
