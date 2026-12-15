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
