import typing as ta

from .base import Pass
from .cfg import SimplifyCfg
from .escape import EscapeAnalysis
from .folding import FoldConstants
from .guards import EliminateGuards
from .hoisting import HoistInvariants
from .loads import ForwardLoads
from .ranges import AnalyzeIntRanges
from .refcounts import OptimizeRefcounts
from .wideints import FuseWideInts


##


def first_tier_passes() -> ta.Sequence[Pass]:
    """Lean pass pipeline for non-speculating Tier-1 (`hir_first`) profiling compiles."""

    return (
        FoldConstants(),
        SimplifyCfg(),
        OptimizeRefcounts(),
        EliminateGuards(),
    )


def default_passes(*, strict_heap: bool = True) -> ta.Sequence[Pass]:
    """The passes a compile runs, in order."""

    return (
        FoldConstants(),
        SimplifyCfg(),
        OptimizeRefcounts(),
        EliminateGuards(strict_heap=strict_heap),
        ForwardLoads(strict_heap=strict_heap),
        EscapeAnalysis(),
        FoldConstants(),
        SimplifyCfg(),
        ForwardLoads(strict_heap=strict_heap),
        OptimizeRefcounts(borrow_tuples=True),
        EliminateGuards(strict_heap=strict_heap),
        FuseWideInts(),
        HoistInvariants(strict_heap=strict_heap),
        FuseWideInts(),
        AnalyzeIntRanges(),
        FoldConstants(),
        SimplifyCfg(),
    )
