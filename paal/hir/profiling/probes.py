"""
A probe: one kind of profiling, in one place.

A probe says which instructions it watches and which of their operands (`watches`), how many words of the code
object's profile it keeps for each (`words`), the machine code that records what it sees (`record`), and what its
words say when they are read back (`read`). The rest follows from those four: the lifter puts a `Record` before
each watched instruction, the lowering asks the probe for its code, the store hands out the words, and a profile
answers `read(probe, offset)`.

What is recorded is addresses and counts, written by running code with no reference taken and no lock held. A
readout never dereferences one: an address is resolved through a `Lookup` - against the types running code has
noted with the runtime, the code objects the session holds - and reads as nothing where it no longer resolves.
"""
import abc
import types
import typing as ta

from ...bytecode.decoding import DecodedInstr
from ...opinfo import eval_size
from ...opinfo import slot_size_expr
from ...utils.abstract import Abstract
from ..ir.values import Value
from ..lowering.assets import RuntimeAssets
from ..lowering.mirstate import MirEmitter


T = ta.TypeVar('T')
ProbeT = ta.TypeVar('ProbeT', bound='Probe')


##


class Lookup(ta.NamedTuple):
    """What recorded addresses are resolved with."""

    type: ta.Callable[[int], type | None]  # the live type running code noted at an address
    code: ta.Callable[[int], types.CodeType | None]  # a code object the session vouches is alive
    func: ta.Callable[[int], types.FunctionType | None] = lambda _addr: None  # the live function noted at an address


class Probe(Abstract, ta.Generic[T]):
    # what the probe's words are filed under in a store, and what a tier's policy names it by
    name: ta.ClassVar[str]
    # recorded by a tier that records every kind there is - or (False) only where a compile asks for it by name
    always: ta.ClassVar[bool] = True

    @abc.abstractmethod
    def watches(self, instr: DecodedInstr) -> ta.Sequence[int] | None:
        """
        The operands of `instr` this records - each by its place among the instruction's inputs, 0 the deepest -
        or None where it records nothing of the instruction. (An empty sequence: it records at the instruction,
        and of no operand - a count.)
        """

        raise NotImplementedError

    def words(self, instr: DecodedInstr) -> int:
        """How many words it keeps for `instr` (one for each operand it watches, unless it says otherwise)."""

        return len(self.watches(instr) or ())

    @abc.abstractmethod
    def record(
            self,
            mir: MirEmitter,
            assets: RuntimeAssets,
            seen: ta.Sequence[Value],
            words: int,
    ) -> None:
        """
        Emit the code that records: `seen` are the watched operands, as the graph has them where the instruction
        is about to run; `words` is the address of its words. The code runs no Python, takes no reference and
        writes nothing but its words.
        """

        raise NotImplementedError

    @abc.abstractmethod
    def read(self, words: ta.Sequence[int], look: Lookup) -> T:
        """What the words of one instruction say."""

        raise NotImplementedError


##


# every kind there is, by name: filled as the modules of `kinds` are imported
_KINDS: dict[str, Probe] = {}


def kind(cls: type[ProbeT]) -> type[ProbeT]:
    """Register a probe class: one instance of it serves every compile."""

    if cls.name in _KINDS:
        raise KeyError(cls.name)
    _KINDS[cls.name] = cls()
    return cls


def kinds() -> ta.Mapping[str, Probe]:
    from . import kinds as _  # noqa: F401, PLC0415  (the modules that register)

    return _KINDS


def the(cls: type[ProbeT]) -> ProbeT:
    """The registered instance of a probe class."""

    return ta.cast(ProbeT, kinds()[cls.name])


##


def single_operands(instr: DecodedInstr) -> list[int]:
    """The places, among an instruction's inputs, of those that are one stack entry each (a window is skipped)."""

    out: list[int] = []
    at = 0
    for slot in instr.opinfo.inputs:
        size = eval_size(slot_size_expr(slot), instr.oparg)
        if size == 1:
            out.append(at)
        at += size

    return out
