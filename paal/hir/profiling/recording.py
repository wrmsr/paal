"""
The recording itself: one instruction of the graph (`Record`), the rule that lowers it, and the hook the lifter
calls at every instruction (`Recorder`).

A `Record` stands before the bytecode instruction it is about and holds what the probe watches of it - the
operands, as values of the graph: on the operand stack, wherever they are held. It leaves nothing, never leaves
to the interpreter and runs no Python; its code is the probe's (`Probe.record`).
"""
import builtins
import math
import typing as ta

from ...bytecode.decoding import DecodedInstr
from ...mir.nodes import Value as MirValue
from ...utils import dataclasses as dc
from ..ir.ops import Const
from ..ir.ops import Generic
from ..ir.ops import Null
from ..ir.ops import Op
from ..ir.ops import ReadGlobal
from ..ir.traits import OpTraits
from ..lowering.rules import lowers
from .probes import Probe
from .store import ProfileStore


if ta.TYPE_CHECKING:
    from ..lifting.capabilities.framemodel import FrameStateModel
    from ..lifting.capabilities.graphemit import GraphEmitter
    from ..lifting.capabilities.scopes import LiftScopeStack
    from ..lowering.context import LowerRuleCtx


##


@dc.dataclass(eq=False, kw_only=True, slots=True)
@dc.class_options(no_gc=True)
class Record(Op):
    """`probe`'s record of `instr`, about to run: args are the operands it watches; `words`, where it is kept."""

    probe: Probe
    instr: DecodedInstr = dc.field() | dc.field_options(repr_fn='short')
    words: int

    TRAITS = OpTraits.NON_CLOBBERING

    def attrs(self) -> str:
        return f'{self.probe.name} @{self.instr.offset}'


@lowers(Record)
def _record(lo: LowerRuleCtx, op: Record) -> MirValue | None:
    op.probe.record(lo.mir, lo.assets, op.args, op.words)
    return None


class Recording(ta.NamedTuple):
    """
    What a compile records: these kinds of profiling, into this store (the code object's own). `only`: a kind
    named there is recorded at those instructions (by offset) and no others.
    """

    probes: tuple[Probe, ...]
    store: ProfileStore
    only: ta.Mapping[str, ta.AbstractSet[int]] = frozendict()


_TYPED_CALL_NAMES: frozenset[str] = frozenset({
    'abs',
    'min',
    'max',
    'divmod',
    'zip',
    'sqrt',
    'sin',
    'cos',
    'ord',
    'chr',
})

_TYPED_CALL_OBJ_IDS: frozenset[int] = frozenset(id(obj) for obj in (
    builtins.abs,
    builtins.min,
    builtins.max,
    builtins.divmod,
    builtins.zip,
    math.sqrt,
    math.sin,
    math.cos,
    builtins.ord,
    builtins.chr,
))


def _is_typed_call(scopes: LiftScopeStack, callee: object) -> bool:
    if isinstance(callee, Const):
        return id(callee.obj) in _TYPED_CALL_OBJ_IDS
    if isinstance(callee, ReadGlobal):
        return callee.name in _TYPED_CALL_NAMES

    if isinstance(callee, Generic) and callee.instr.opinfo.name in ('LOAD_GLOBAL', 'LOAD_ATTR'):
        idx = callee.instr.oparg >> 1
        names = scopes.code.co_names
        return 0 <= idx < len(names) and names[idx] in _TYPED_CALL_NAMES

    return False


class Recorder:
    """A compile's recording, woven in: the lifter calls `before` at every instruction."""

    def __init__(
            self,
            graph: GraphEmitter,
            scopes: LiftScopeStack,
            frames: FrameStateModel,
            recording: Recording,
    ) -> None:
        super().__init__()

        self._graph = graph
        self._scopes = scopes
        self._frames = frames
        self._probes = recording.probes
        self._store = recording.store
        self._only = recording.only
        self._call_depth_names: dict[tuple[int, int], str] = {}

    def only_for(self, probe_name: str) -> ta.AbstractSet[int]:
        return self._only.get(probe_name, frozenset())

    def before(self, instr: DecodedInstr) -> None:
        scopes = self._scopes
        if scopes.inline is not None:
            return  # (a body spliced in: its instructions are its own code object's, whose store is another)
        st = self._frames.state
        stack = st.stack
        opname = instr.opinfo.name
        base = len(stack) - instr.opinfo.pops(instr.oparg)
        blk = id(st)
        is_typed = False

        if opname in ('LOAD_GLOBAL', 'LOAD_ATTR'):
            idx = instr.oparg >> 1
            names = scopes.code.co_names
            if 0 <= idx < len(names) and names[idx] in _TYPED_CALL_NAMES:
                self._call_depth_names[(blk, base)] = names[idx]
            else:
                self._call_depth_names.pop((blk, base), None)

        elif (opname == 'CALL' and instr.oparg in (1, 2)) or (opname == 'CALL_KW' and instr.oparg == 3):
            is_typed = (
                self._call_depth_names.pop((blk, base), None) is not None or
                (base >= 0 and _is_typed_call(scopes, stack[base].value))
            )

        elif base >= 0:
            self._call_depth_names.pop((blk, base), None)

        for probe in self._probes:
            if (only := self._only.get(probe.name)) is not None and instr.offset not in only:
                continue
            places = probe.watches(instr)
            if places is None or (places and base < 0):
                continue
            if probe.name == 'operand_types' and opname in ('CALL', 'CALL_KW') and not is_typed:
                continue
            seen = [stack[base + place].value for place in places]
            if any(isinstance(v, Null) for v in seen):
                continue
            words = self._store.words(probe.name, instr.offset, probe.words(instr))
            self._graph.emit(Record(probe=probe, instr=instr, args=seen, words=words))
