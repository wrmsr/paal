import typing as ta

from .base import Pass
from .folding import FoldConstants
from .guards import EliminateGuards
from .hoisting import HoistUnboxes


##


def default_passes() -> ta.Sequence[Pass]:
    """The passes a compile runs, in order."""

    return (
        FoldConstants(),
        EliminateGuards(),
        HoistUnboxes(),
    )
