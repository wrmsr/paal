"""
The recording itself: one instruction of the graph (`Record`), the rule that lowers it, and the hook the lifter
calls at every instruction (`Recorder`).

A `Record` stands before the bytecode instruction it is about and holds what the probe watches of it - the
operands, as values of the graph: on the operand stack, wherever they are held. It leaves nothing, never leaves
to the interpreter and runs no Python; its code is the probe's (`Probe.record`).
"""
import dataclasses as dc
import typing as ta

from ...bytecode.decoding import DecodedInstr
from ...mir.nodes import Value as MirValue
from ..ir.ops import Null
from ..ir.ops import Op
from ..lifting.rules import Lifting
from ..lowering.rules import Emitter
from ..lowering.rules import lowers
from .probes import Probe
from .store import ProfileStore


##


@dc.dataclass(eq=False, kw_only=True)
class Record(Op):
    """`probe`'s record of `instr`, about to run: args are the operands it watches; `words`, where it is kept."""

    probe: Probe
    instr: DecodedInstr
    words: int

    def attrs(self) -> str:
        return f'{self.probe.name} @{self.instr.offset}'


@lowers(Record)
def _record(e: Emitter, op: Record) -> MirValue | None:
    op.probe.record(e, op.args, op.words)
    return None


class Recording(ta.NamedTuple):
    """
    What a compile records: these kinds of profiling, into this store (the code object's own). `only`: a kind
    named there is recorded at those instructions (by offset) and no others.
    """

    probes: tuple[Probe, ...]
    store: ProfileStore
    only: ta.Mapping[str, ta.AbstractSet[int]] = {}


class Recorder:
    """A compile's recording, woven in: the lifter calls `before` at every instruction."""

    def __init__(self, lifting: Lifting, recording: Recording) -> None:
        super().__init__()

        self._l = lifting
        self._probes = recording.probes
        self._store = recording.store
        self._only = recording.only

    def before(self, instr: DecodedInstr) -> None:
        lf = self._l
        if lf.inline is not None:
            return  # (a body spliced in: its instructions are its own code object's, whose store is another)
        stack = lf.state.stack
        base = len(stack) - instr.opinfo.pops(instr.oparg)
        for probe in self._probes:
            if (only := self._only.get(probe.name)) is not None and instr.offset not in only:
                continue
            places = probe.watches(instr)
            if places is None or (places and base < 0):
                continue
            seen = [stack[base + place].value for place in places]
            if any(isinstance(v, Null) for v in seen):
                continue
            words = self._store.words(probe.name, instr.offset, probe.words(instr))
            lf.emit(Record(probe=probe, instr=instr, args=seen, words=words))
