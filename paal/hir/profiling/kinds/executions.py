"""
How many times an instruction has run: a count, of no operand. One word.

Recorded only where a compile asks for it (`always` is False, and a `Recording` names the instructions): the engine
makes a function's code count the sites whose spliced bodies' ways out came to a storm, to hold the ways out
against the executions (docs/81, runtime.engine).
"""
import typing as ta

from ....bytecode.decoding import DecodedInstr
from ....mir.nodes import Ty
from ...ir.values import Value
from ...lowering.assets import RuntimeAssets
from ...lowering.mirstate import MirEmitter
from ..probes import Lookup
from ..probes import Probe
from ..probes import kind


##


@kind
class Executions(Probe[int]):
    name = 'executions'
    always = False

    def watches(self, instr: DecodedInstr) -> ta.Sequence[int] | None:
        return ()

    def words(self, instr: DecodedInstr) -> int:
        return 1

    def record(
            self,
            mir: MirEmitter,
            assets: RuntimeAssets,
            seen: ta.Sequence[Value],
            words: int,
    ) -> None:
        # (this thread's add: a count that loses one now and then to another thread's is still the count it is for)
        b = mir.b
        w = b.copy(words)
        b.store(b.add(b.load(w, ty=Ty.L, atomic='relaxed'), 1), w, ty=Ty.L, atomic='relaxed')

    def read(self, words: ta.Sequence[int], look: Lookup) -> int:
        return words[0]
