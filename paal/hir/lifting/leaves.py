"""
The instructions with no typed form that are, in the interpreter, one call: `x in y`, `x[k] = v`, `iter(x)`, an
operator on objects. Each is lifted as itself all the same - a `Leaf` - from its recipe (paal.opinfo): the objects it
takes are values of the graph, lent to the helper the recipe names; what it leaves is a value of the graph; what the
recipe closes is given up after it, the way the graph gives anything up.

One translation for every such instruction: a recipe is data, and this reads it. What a recipe says that this does
not read - a variable number of operands, a local, a window built in place - stays the bytecode instruction it is.
"""
import typing as ta

from ...bytecode.decoding import DecodedInstr
from ...opinfo import OpInfo
from ...opinfo import eval_size
from ...opinfo import slot_name
from ...opinfo import slot_size_expr
from ...opinfo.intrinsics import AsObjectBorrow
from ...opinfo.intrinsics import BoolFromInt
from ...opinfo.intrinsics import Close
from ...opinfo.intrinsics import Identity
from ...opinfo.intrinsics import LeafCall
from ...opinfo.intrinsics import LeafCallInt
from ...opinfo.intrinsics import LeafCallTable
from ...opinfo.intrinsics import New
from ...opinfo.intrinsics import Steal
from ...opinfo.intrinsics import XClose
from ...workers.threads import defer_clean_warm
from ...workers.threads import is_scratch_thread
from ..ir.ops import Leaf
from ..ir.ops import Null
from ..ir.reps import Rep
from .capabilities.effects import FrameEffects
from .capabilities.framemodel import FrameStateModel
from .capabilities.graphemit import GraphEmitter
from .capabilities.policy import CompilePolicy
from .capabilities.scopes import LiftScopeStack
from .tracking import Entry


##


# what a recipe may be made of, to be read here
_READ = (
    AsObjectBorrow,
    LeafCall,
    LeafCallInt,
    LeafCallTable,
    Steal,
    New,
    Close,
    XClose,
    BoolFromInt,
    Identity,
)

# Instructions with a recipe of that kind which are not lifted from it: the ones the lifter has forms of its own
# for whenever it can (a constant, a pop), the reads that go through a cache of the code's (a global's cell, an
# attribute's), and the back-edge's check, which is a path of its own.
_NOT_LEAVES = frozenset({
    'LOAD_CONST',
    'LOAD_SMALL_INT',
    'LOAD_COMMON_CONSTANT',
    'POP_TOP',
    'END_FOR',
    'POP_ITER',
    'NOP',
    'RESUME',
    'LOAD_GLOBAL',
    'LOAD_ATTR',
    'LOAD_DEREF',
    'LOAD_NAME',
})

_UNUSED = 'unused'


class LeafShape(ta.NamedTuple):
    """What a recipe takes and leaves, for one oparg: read once per instruction kind."""

    pops: int
    # the recipe's named inputs: name -> the entry's place among those popped (0: the deepest)
    inputs: ta.Mapping[str, int]
    kept: int        # the entries, deepest first, that stay where they are: passed through
    result: str | None  # the name of the one new value left, if any
    rep: Rep | None     # ... and how it comes: a reference, or a flag (None: nothing new)


def _shape(oi: OpInfo, oparg: int) -> LeafShape | None:
    if oi.name in _NOT_LEAVES or oi.control != 'next' or not oi.recipe:
        return None
    if not all(isinstance(i, _READ) for i in oi.recipe):
        return None
    if any(isinstance(i, LeafCall) and i.sym == 'll_check_periodic' for i in oi.recipe):
        return None
    inputs: dict[str, int] = {}
    layout: list[tuple[str, int]] = []  # each input slot: its name and how many entries it is
    at = 0
    for slot in oi.inputs:
        size = eval_size(slot_size_expr(slot), oparg)
        name = slot_name(slot)
        layout.append((name, size))
        if size == 1 and name != _UNUSED:
            if name in inputs:
                return None
            inputs[name] = at

        at += size

    pops = at
    # the outputs: the inputs' own slots again, deepest first, as far as they go - then at most one new value
    kept = 0
    result: str | None = None
    for k, slot in enumerate(oi.outputs):
        size = eval_size(slot_size_expr(slot), oparg)
        name = slot_name(slot)
        if size == 0:
            continue

        if result is None and k < len(layout) and layout[k] == (name, size) and kept == sum(s for _, s in layout[:k]):
            kept += size
            continue

        if result is not None or size != 1:
            return None
        result = name

    # (what is popped is given up by name: an entry popped that the recipe has no name for is not read here)
    at = 0
    for name, size in layout:
        if at >= kept and (size != 1 or name == _UNUSED):
            return None
        at += size

    rep: Rep | None = None
    if result is not None:
        maker = next((i for i in oi.recipe if getattr(i, 'out', None) == result), None)
        if isinstance(maker, BoolFromInt):
            rep = Rep.BOOL

        elif isinstance(maker, (Steal, New)):
            rep = Rep.REF

        else:
            return None

    return LeafShape(pops, inputs, kept, result, rep)


_SHAPES: dict[str, LeafShape | None] = {}

# 3.15 GET_ITER 0 (non-yield-from): lifted via _GET_ITER_TRAD semantics (PyObject_GetIter + Null).
_GET_ITER_SHAPE = LeafShape(1, {'iterable': 0}, 0, 'iter', Rep.REF)


def _warm_shape(key: str, oi: OpInfo, oparg: int) -> None:
    if key in _SHAPES:
        return
    _SHAPES[key] = _shape(oi, oparg)


def shape_of(instr: DecodedInstr) -> LeafShape | None:
    """The shape of `instr` as a leaf, or None where it is not one."""

    oi = instr.opinfo
    if oi.name == 'GET_ITER':
        return _GET_ITER_SHAPE if instr.oparg == 0 else None
    # (the sizes depend on the oparg for the instructions that step over a window: `LIST_APPEND i`)
    arg = instr.oparg if any(slot_size_expr(s) for s in (*oi.inputs, *oi.outputs)) else 0
    key = f'{oi.name}:{arg}' if arg else oi.name
    try:
        return _SHAPES[key]
    except KeyError:
        raw = _shape(oi, instr.oparg)
        if is_scratch_thread():
            if raw is None:
                _SHAPES[key] = None
            else:
                defer_clean_warm(_warm_shape, key, oi, instr.oparg)
            return raw
        _SHAPES[key] = raw
        return raw


_LOCAL_WRITERS = frozenset({
    'LOAD_FAST_AND_CLEAR',
    'DELETE_FAST',
    'MAKE_CELL',
    'COPY_FREE_VARS',
    'DELETE_DEREF',
})


class LeafRules:
    def __init__(
            self,
            graph: GraphEmitter,
            scopes: LiftScopeStack,
            policy: CompilePolicy,
            frames: FrameStateModel,
            effects: FrameEffects,
    ) -> None:
        super().__init__()

        self._graph = graph
        self._scopes = scopes
        self._policy = policy
        self._frames = frames
        self._effects = effects

    def as_itself(self, instr: DecodedInstr) -> None:
        """`instr` with no typed form: by its recipe where that is one call (`leaf`), else `generic`."""

        if instr.opinfo.name in _LOCAL_WRITERS or not self.leaf(instr):
            self._effects.generic(instr)

    def leaf(self, instr: DecodedInstr) -> bool:
        policy = self._policy
        if not policy.can_call_out(instr):
            return False

        shape = shape_of(instr)
        st = self._frames.state
        if shape is None or len(st.stack) < shape.pops:
            return False

        base = len(st.stack) - shape.pops
        names = list(shape.inputs)

        # (a reference the stack owns, given up by the instruction: its release may run a finalizer)
        owned = any(e.owned and e.value.rep is Rep.REF for e in st.stack[base + shape.kept:])
        quiet = policy.runs_no_python(instr) and not owned
        self._effects.call_out(quiet=quiet)

        taken = st.stack[base:]
        rep = shape.rep
        if rep is Rep.BOOL and policy.observed:
            rep = Rep.REF  # (the frame is read again after it: what it leaves there is True or False itself)

        then = self._scopes.after(instr)
        in_body = self._scopes.inline is not None

        result = self._graph.emit(Leaf(
            args=[taken[shape.inputs[name]].value for name in names],
            instr=instr,
            names=tuple(names),
            pops=shape.pops - shape.kept,
            gives_up=() if in_body else tuple(
                (at, base + shape.inputs[name])
                for at, name in enumerate(names)
                if (
                    shape.inputs[name] >= shape.kept and
                    taken[shape.inputs[name]].owned and
                    taken[shape.inputs[name]].value.rep is Rep.REF
                )
            ),
            state=self._frames.frame_state(instr, next_instr=then),
            observed=policy.observed,
            rep=rep,
        ))

        del st.stack[base + shape.kept:]

        if shape.result is not None:
            # (a flag is nobody's to give up; nor is the True or False an observed compile makes of it)
            st.stack.append(Entry(result, owned=shape.rep is Rep.REF))
        if instr.opinfo.name == 'GET_ITER':
            st.stack.append(Entry(self._graph.emit(Null()), owned=False))

        if in_body:
            self._effects.release(instr, [
                taken[shape.inputs[name]].value
                for name in names
                if (
                    shape.inputs[name] >= shape.kept and
                    taken[shape.inputs[name]].owned and
                    taken[shape.inputs[name]].value.rep is Rep.REF
                )
            ])

        if not quiet:
            self._effects.ran_python(then)

        return True
