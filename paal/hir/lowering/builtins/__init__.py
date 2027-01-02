"""
Instructions on objects of the builtin types: strs compared, a dict known to be empty, a truth read off the object,
an item of a sequence by a machine int, a cell that holds what it held.
"""
from ..arraylocks import (
    ArrayLocks,
)

from ..assets import (
    RuntimeAssets,
)

from ..callouts import (
    CallOutCoordinator,
)

from ..excpads import (
    ExceptionPads,
)

from ..frameaddr import (
    FrameAddressing,
)

from ..guardsink import (
    GuardDeoptSink,
)

from ..mirstate import (
    MirEmitter,
)

from .arrays import (
    ArrayLowering,
)

from .bytes import (
    BytesLowering,
)

from .contains import (
    ContainsLowering,
)

from .dicts import (
    DictLowering,
)

from .guards import (
    GuardLowering,
)

from .ints import (
    IntLowering,
)

from .seqs import (
    SeqLowering,
)

from .sets import (
    SetLowering,
)

from .strings import (
    StringLowering,
)

from .structops import (
    StructLowering,
)


##


class BuiltinLowering:
    """Composes the ten narrow builtin-type lowering collaborators over Layer 1-6 capabilities."""

    def __init__(
            self,
            mir: MirEmitter,
            assets: RuntimeAssets,
            addr: FrameAddressing,
            locks: ArrayLocks,
            guards: GuardDeoptSink,
            exc: ExceptionPads,
            callouts: CallOutCoordinator,
    ) -> None:
        super().__init__()

        self.arrays = ArrayLowering(mir, assets, locks, guards, callouts)
        self.bytes = BytesLowering(mir, assets, locks, guards, callouts)
        self.contains = ContainsLowering(mir, assets, guards)
        self.dicts = DictLowering(mir, assets, guards, callouts)
        self.guards = GuardLowering(mir, assets, guards)
        self.ints = IntLowering(mir, assets, addr, guards, exc, callouts)
        self.seqs = SeqLowering(mir, assets, locks, guards, callouts)
        self.sets = SetLowering(mir, assets, guards)
        self.strings = StringLowering(mir, assets, guards)
        self.structs = StructLowering(mir, assets, locks, guards, callouts)
