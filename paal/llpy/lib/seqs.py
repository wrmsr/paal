"""Unified registration for sequence MIR intrinsics (`bytes_`, `tuples`, `lists`, `arrays`)."""
import typing as ta

from . import arrays
from . import bytes_
from . import lists
from . import tuples


if ta.TYPE_CHECKING:
    from ..compiler import StubRegistry


##
# Registration


def register(reg: StubRegistry) -> None:
    bytes_.register(reg)
    tuples.register(reg)
    lists.register(reg)
    arrays.register(reg)
