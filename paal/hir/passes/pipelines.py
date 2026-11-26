import typing as ta

from .base import Pass
from .cfg import SimplifyCfg
from .folding import FoldConstants
from .guards import EliminateGuards
from .hoisting import HoistInvariants
from .loads import ForwardLoads


##


def default_passes() -> ta.Sequence[Pass]:
    """The passes a compile runs, in order."""

    return (
        FoldConstants(),
        EliminateGuards(),
        ForwardLoads(),
        HoistInvariants(),
        FoldConstants(),
        SimplifyCfg(),
    )
