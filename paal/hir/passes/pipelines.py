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


##


def first_tier_passes() -> ta.Sequence[Pass]:
    """Lean pass pipeline for non-speculating Tier-1 (`hir_first`) profiling compiles."""

    return (
        FoldConstants(),
        SimplifyCfg(),
        OptimizeRefcounts(),
        EliminateGuards(),
    )


def default_passes() -> ta.Sequence[Pass]:
    """The passes a compile runs, in order."""

    return (
        FoldConstants(),
        SimplifyCfg(),
        OptimizeRefcounts(),
        EliminateGuards(),
        ForwardLoads(),
        EscapeAnalysis(),
        FoldConstants(),
        SimplifyCfg(),
        ForwardLoads(),
        OptimizeRefcounts(borrow_tuples=True),
        EliminateGuards(),
        HoistInvariants(),
        AnalyzeIntRanges(),
        FoldConstants(),
        SimplifyCfg(),
    )
