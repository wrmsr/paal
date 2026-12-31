"""
Per-function backward-growing instruction scratch buffer (`InsBuf`).

Backward emission decrements `curi` from zero (a negative index into `insb`). Growing at the front keeps saved
negative indices valid across nested calls that emit more instructions, matching C QBE's `insb`/`curi` layout with
zero inner-loop overhead.
"""
import typing as ta

from .check import die
from .types import NINS
from .types import Ins
from .types import Ref


##


class InsBuf:
    """Per-function backward instruction emission buffer."""

    __slots__ = (
        'curi',
        'insb',
    )

    def __init__(self, initial_size: int = 0) -> None:
        super().__init__()

        self.insb: list[Ins] = ta.cast('list[Ins]', [None] * initial_size) if initial_size else []
        self.curi: int = 0

    def ensure_init(self, nblk: int) -> None:
        if not self.insb:
            self.insb = ta.cast('list[Ins]', [None] * (8192 if nblk >= 64 else 1024))

    def reset(self) -> None:
        self.curi = 0

    def clear(self) -> None:
        self.insb.clear()
        self.curi = 0

    def grow(self, needed: int) -> None:
        if needed > NINS:
            die('emit, too many instructions')
        size = max(64, 1 << (needed - 1).bit_length())
        self.insb[:0] = ta.cast('list[Ins]', [None] * (size - len(self.insb)))

    def get_ins(self) -> list[Ins]:
        return self.insb[self.curi:] if self.curi else []


def emit(buf: InsBuf, op: int, k: int, to: Ref, arg0: Ref, arg1: Ref) -> None:
    curi = buf.curi - 1
    if -curi > len(buf.insb):
        buf.grow(-curi)
    buf.curi = curi
    buf.insb[curi] = Ins(op, k, to, arg0, arg1)


def emiti(buf: InsBuf, i: Ins, *, copy: bool = True) -> None:
    """Emit a struct copy, or take ownership when the caller is finished with this instruction."""

    curi = buf.curi - 1
    if -curi > len(buf.insb):
        buf.grow(-curi)
    buf.curi = curi
    if copy:
        buf.insb[curi] = Ins(i.op, i.cls, i.to, i.arg0, i.arg1)
    else:
        i.iid = 0  # the same positional marker as emiti's freshly constructed copy
        buf.insb[curi] = i
