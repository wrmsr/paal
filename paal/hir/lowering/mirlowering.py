"""
The graph to MIR.

A typed instruction is lowered here, on its values where they are. A generic instruction is the baseline tier's
lowering of the bytecode instruction (paal.baseline.lowering), which works on the frame: the frame is first made what
the instruction's frame state says - each stack entry stored to its slot unless the slot is known to hold it already,
the stack pointer set - and what the instruction leaves in the frame is what the `LoadStack`s after it read. Its
errors go where the baseline's go: to the frame's exit, or through a landing pad into a handler - and a handler's
block is, here, the interpreter taking the frame over at the handler's first instruction.

An instruction that leaves (a guard that fails) goes to a block of its own, laid out cold, that puts the frame's
operand stack back - a machine number boxed on the way - and returns the runtime's deopt sentinel: the interpreter
goes on at the frame state's instruction (docs/22).

What is in the frame between two such points is whatever the last one left. Nothing looks: a typed instruction calls
nothing that can collect or run Python (allocating an int or a float is neither), and every instruction that can is
one of those that bring the frame up to date first.
"""
import ctypes
import types
import typing as ta

from ... import _rt
from ...baseline.codegen import SitePlans
from ...baseline.lowering import _Lowering
from ...bytecode.decoding import DecodedInstr
from ...bytecode.decoding import HandlerInfo
from ...cpy.builder import FrameFunctionBuilder
from ...cpy.conventions import C_CALL_MAX_ARGS
from ...cpy.conventions import DEOPT_SENTINEL
from ...cpy.conventions import ERROR_LABEL
from ...cpy.conventions import ERROR_RAW_LABEL
from ...cpy.conventions import PERIODIC_EVERY
from ...cpy.layout import object_layout
from ...mir import Ty
from ...mir.nodes import Const as MirConst
from ...mir.nodes import Function
from ...mir.nodes import Temp
from ...mir.nodes import Value as MirValue
from ...sites.caches import GlobalCacheCells
from ...utils import check
from ..ir.graphs import Block
from ..ir.graphs import Branch
from ..ir.graphs import Dispatch
from ..ir.graphs import ForIter
from ..ir.graphs import Graph
from ..ir.graphs import Jump
from ..ir.graphs import Leave
from ..ir.graphs import Raise
from ..ir.graphs import Return
from ..ir.graphs import Send
from ..ir.graphs import Yield
from ..ir.ops import BackEdge
from ..ir.ops import BoolNot
from ..ir.ops import BoolOf
from ..ir.ops import BoxBool
from ..ir.ops import BoxFloat
from ..ir.ops import BoxInt
from ..ir.ops import Close
from ..ir.ops import Const
from ..ir.ops import ConstBool
from ..ir.ops import ConstFloat
from ..ir.ops import ConstInt
from ..ir.ops import CountSite
from ..ir.ops import Dup
from ..ir.ops import FloatBinary
from ..ir.ops import FloatCompare
from ..ir.ops import Generic
from ..ir.ops import GuardFunction
from ..ir.ops import GuardGlobal
from ..ir.ops import GuardIs
from ..ir.ops import GuardNoFrameObject
from ..ir.ops import GuardType
from ..ir.ops import GuardUnshadowed
from ..ir.ops import IntBinary
from ..ir.ops import IntCompare
from ..ir.ops import IntToFloat
from ..ir.ops import IsNone
from ..ir.ops import IsSame
from ..ir.ops import IsTrue
from ..ir.ops import Landing
from ..ir.ops import LoadField
from ..ir.ops import LoadLocal
from ..ir.ops import LoadStack
from ..ir.ops import MaterializeLocal
from ..ir.ops import Null
from ..ir.ops import Op
from ..ir.ops import ReadGlobal
from ..ir.ops import Release
from ..ir.ops import Resumed
from ..ir.ops import StoreLocal
from ..ir.ops import SwapLocal
from ..ir.ops import UnboxFloat
from ..ir.ops import UnboxInt
from ..ir.reps import Rep
from ..ir.states import FrameState
from ..ir.states import StackEntry
from ..ir.values import Phi
from ..ir.values import Value
from ..lifting.errors import HirUnsupportedError
from . import attributes as _attributes  # noqa: F401  (its rules)
from . import calls as _calls  # noqa: F401  (its rules)
from . import leaves as _leaves  # noqa: F401  (its rules)
from .entries import layout as entry_layout
from .loops import Step
from .loops import for_iter
from .rules import RULES
from .rules import Emitter


# paal_hir_finish_callee's `shape`: the bit that says the way out is not counted (CalleeFrame.quiet)
_QUIET = 1 << 62

_OBJ = object_layout()
_LONG = _rt.get_long_layout()
_FLOAT = _rt.get_float_layout()
_TYPE = _rt.get_type_layout()

_TY: ta.Mapping[Rep, Ty] = {Rep.REF: Ty.L, Rep.INT: Ty.L, Rep.FLOAT: Ty.D, Rep.BOOL: Ty.W}

_INT_COMPARES: ta.Mapping[str, str] = {
    'lt': 'csltl', 'le': 'cslel', 'eq': 'ceql', 'ne': 'cnel', 'gt': 'csgtl', 'ge': 'csgel'}
_FLOAT_COMPARES: ta.Mapping[str, str] = {
    'lt': 'cltd', 'le': 'cled', 'eq': 'ceqd', 'ne': 'cned', 'gt': 'cgtd', 'ge': 'cged'}

# what Py_FatalError is told when an allocation fails where the code cannot go back (docs/74): a buffer that lives as
# long as the process, since compiled code holds its address
_OOM_MESSAGE = ctypes.create_string_buffer(b'paal: out of memory in compiled code')

_Held: ta.TypeAlias = dict[int, StackEntry]  # frame slot -> the stack entry it is known to hold

# the runtime's refill of a global cell's watched word, as a compile calls it (the thread stays attached)
_WATCH_REFILL = ctypes.PYFUNCTYPE(None, ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p)
_WATCHED_WORD = 3 * 8  # where in a global cell the watched word is (PaalGlobalCell.ref)

# the typed instructions that can leave to the interpreter through their frame state
_CAN_LEAVE = (
    UnboxInt, UnboxFloat, IntBinary, FloatBinary, GuardNoFrameObject, Release,
    GuardType, GuardUnshadowed, LoadField, GuardFunction, BoolOf, GuardIs, GuardGlobal,
)


class _Host(_Lowering):
    """
    The baseline lowering, kept to lower one generic instruction at a time into this compile's function.

    Its two instructions that run Python only on a side path of their own - FOR_ITER, and a back-edge's periodic
    check - are this engine's since docs/81 (lowering.loops), and with them went the baseline's hooks for such
    paths: nothing it lowers here has locals pending across it (its deferred-locals machinery is off).
    """

    def _fl_active(self) -> bool:
        return False


class _Refill(ta.NamedTuple):
    """A global cell's watched word to be filled again on the way out (a GuardGlobal that missed)."""

    globals_addr: int
    builtins_addr: int
    name_addr: int
    cell: int


class _Pad(ta.NamedTuple):
    """A landing pad of this engine's own: where an instruction of its own lowering goes when it has raised."""

    label: str
    handler: HandlerInfo
    depth: int   # the frame's stack depth at the raise
    offset: int  # the instruction's bytecode offset (pushed where the handler wants the faulting offset)


class _Leaving(ta.NamedTuple):
    label: str
    state: FrameState
    held: ta.Mapping[int, StackEntry]
    refill: _Refill | None = None


class Lowerer(Emitter):
    def __init__(
            self,
            graph: Graph,
            code: types.CodeType,
            *,
            helpers: dict[str, int],
            name: str,
            notes: dict[int, str] | None = None,
            header: str | None = None,
            global_cells: GlobalCacheCells | None = None,
            site_plans: SitePlans | None = None,
            force_leave: int | None = None,
            force_side: int | None = None,
            direct_entries: bool = False,
            site_counts: int | None = None,
    ) -> None:
        super().__init__()

        # where the compile's counts of its spliced sites' executions are, in code made to count them (docs/81)
        self._site_counts = site_counts

        # For tests (docs/74): the `force_leave`-th instruction that can leave to the interpreter always does. The
        # code after it is what a compile with no such thing has; nothing reaches it. And the `force_side`-th
        # instruction with a path of its own for what may run Python (a `Release`) always takes that path, and comes
        # back from it as it otherwise would.
        self._force_leave = force_leave
        self._force_side = force_side
        # calls of known functions try the callee's direct entry first (docs/80)
        self._direct_entries = direct_entries
        self.leaves = 0  # the instructions that can leave, counted as they are lowered
        self.sides = 0   # ... those with such a path

        self._graph = graph
        self._h = helpers
        self._lo = _Host(
            graph.decoded,
            nlocalsplus=graph.nlocalsplus,
            helpers=helpers,
            name=name,
            consts=code.co_consts,
            names=code.co_names,
            direct_calls=True,
            notes=notes,
            header=header,
            # the LOAD_GLOBALs that stay bytecode instructions read through the baseline's self-filling cells
            # (docs/42): the versions of the dicts' keys compared, one load - or, where the planner found the one
            # pair of dicts the code runs with, through the cells' watched word (docs/55): one load and no
            # comparison, behind the check `lower` makes at entry
            global_cells=global_cells,
            global_forms=site_plans.global_forms if site_plans is not None else None,
            watch_dicts=self._watch_dicts_of(site_plans),
            # ... and the other instructions that stay themselves are lowered with the optimizing tier's plans for
            # them, where it has one (docs/74): its attribute and method caches, its known calls
            **self._host_plans(graph, site_plans),
        )
        self._b = self._lo._b  # noqa: SLF001
        self._nlp = graph.nlocalsplus
        self._first_at = {b.offset: b.instrs[0] for b in graph.decoded.blocks}

        root = graph.entry.term
        self._handler_entries: dict[int, Block] = (
            {r.offset: r.block for r in root.handlers} if isinstance(root, Dispatch) else {})

        self._t: dict[Value, MirValue] = {}
        # where a read's several ways meet (LoadField with a default, ReadGlobal): written and read within the one
        # instruction's code
        self._default_home: Temp | None = None
        self._scratch: Temp | None = None  # words for the instructions that ask (Op.SCRATCH)
        self._callee_home: Temp | None = None
        self._resumed_home: Temp | None = None
        self._pads: dict[tuple[int, int, int, int], str] = {}
        self._pad_specs: list[_Pad] = []
        self._homes: dict[Phi, Temp] = {}
        self._held: _Held = {}
        self._leaving: list[_Leaving] = []
        self._leave_labels: dict[tuple[int, tuple[tuple[int, int, bool], ...], _Refill | None], str] = {}

        # the cells the bodies spliced in read their globals through (GuardGlobal): one each, the runtime's own
        # memory - its dict watcher writes them - held with the compiled code; each filled now, so that the first
        # time through finds what the compile found
        guards = [
            op for block in graph.reachable() for op in block.ops if isinstance(op, (GuardGlobal, ReadGlobal))]
        self._body_cell: dict[GuardGlobal | ReadGlobal, int] = {}
        self.body_cells: GlobalCacheCells | None = None
        checked = self._lo._watch_dicts  # noqa: SLF001
        if any(guard.own and (id(guard.globals), id(guard.builtins)) != checked for guard in guards):
            # (the lifter and this must agree on which dicts the entry checks: never code without that check)
            raise HirUnsupportedError('global', "a guard on the function's own globals, and no check of them at entry")
        if guards:
            self.body_cells = GlobalCacheCells(
                range(len(guards)), alloc=_rt.global_cells_alloc, release=_rt.global_cells_release)
            refill = _WATCH_REFILL(helpers['paal_global_watch_refill_in'])
            for index, guard in enumerate(guards):
                cell = self._body_cell[guard] = self.body_cells.addr(index)
                refill(id(guard.globals), id(guard.builtins), id(guard.global_name), cell)
                # A word that did not fill - dicts the watcher does not take, a name it cannot key on - or that
                # holds something else already (the program rebound the name since the graph was made) would be a
                # guard that never passes: every call a way out to the interpreter. Such code is not made.
                word = ctypes.c_uint64.from_address(cell + _WATCHED_WORD).value
                if (word & ~3 != id(guard.obj)) if isinstance(guard, GuardGlobal) else not word:
                    raise HirUnsupportedError(
                        'global', f'{guard.global_name}, read through a watched cell, cannot be watched',
                        # (a read of the function's own, in its own code - a global's value, a module's
                        # attribute: that one instruction can stay itself. A body's is its call's, and refused.)
                        site=(
                            check.not_none(guard.state).instr.offset
                            if isinstance(guard, ReadGlobal) or
                            check.not_none(guard.state).instr.opinfo.name == 'LOAD_ATTR'
                            else None
                        ))
        self._k = 0
        self._oom: str | None = None

    @staticmethod
    def _watch_dicts_of(plans: SitePlans | None) -> tuple[int, int] | None:
        if plans is None or plans.watch_dicts is None:
            return None
        # (a generator's code too: its frame comes back in at this code's entry at every resumption, and the check
        # is made each time - see `lower`)
        return plans.watch_dicts

    @staticmethod
    def _host_plans(graph: Graph, plans: SitePlans | None) -> dict[str, ta.Any]:
        if plans is None:
            return {}
        # (only at instructions the graph left as they are; and of those planned two instructions at a time - a
        # method read with the PUSH_NULL after it - only the ones the graph lifted that way: `Graph.fused`)
        generic = {
            op.instr.offset
            for block in graph.reachable() for op in block.ops
            if isinstance(op, Generic)
        } - (plans.fused - graph.fused)

        def at(planned: ta.Mapping[int, ta.Any]) -> dict[int, ta.Any] | None:
            return {off: p for off, p in planned.items() if off in generic} or None

        return dict(
            method_cache=at(plans.method_cache),
            poly_method_cache=at(plans.poly_method_cache),
            attr_cache=at(plans.attr_cache),
            class_values=at(plans.class_values),
            class_attrs=at(plans.class_attrs),
            store_cache=at(plans.store_cache),
            specialize=at(plans.specialized),
            known_calls=at(plans.known_calls) if isinstance(plans.known_calls, dict) else None,
            # (the call plans, each keyed by its instruction's offset: a dict's entries kept where the graph left
            # the instruction as it is; the two that are sets of offsets likewise)
            **{
                name: (at(planned) if isinstance(planned, dict) else planned)
                for name, planned in plans.calls.items()
                if planned
            },
        )

    # what a rule emits through (Emitter)

    @property
    def b(self) -> FrameFunctionBuilder:
        return self._b

    def val(self, v: Value) -> MirValue:
        return self._val(v)

    def obj(self, v: Value) -> MirValue:
        return self._obj(v)

    def cont(self, *, cold: bool = False) -> str:
        return self._cont(cold=cold)

    def leave(self, state: FrameState) -> str:
        return self._leave(state)

    def must(self, flag: MirValue, state: FrameState) -> None:
        self._must(flag, state)

    def helper(self, name: str) -> Temp:
        return self._lo._fnptr(self._h[name])  # noqa: SLF001

    def has_helper(self, name: str) -> bool:
        return name in self._h

    def fn(self, addr: int) -> Temp:
        return self._lo._fnptr(addr)  # noqa: SLF001

    def address(self, name: str) -> int:
        return self._h[name]

    def set_sp(self, depth: int) -> None:
        self._lo._sync_sp(depth)  # noqa: SLF001

    def const(self, obj: object) -> MirValue:
        return self._lo._pinned_const(obj)  # noqa: SLF001

    def bool_ref(self, flag: MirValue) -> MirValue:
        return self._bool_ref(flag)

    @property
    def tstate(self) -> MirValue:
        return self._lo._tstate  # noqa: SLF001

    @property
    def frame(self) -> MirValue:
        return self._lo._frame  # noqa: SLF001

    @property
    def entry_breaker(self) -> MirValue:
        return check.not_none(self._lo._entry_ivers)  # noqa: SLF001

    @property
    def trips(self) -> Temp:
        return check.not_none(self._trips)

    @property
    def tid(self) -> MirValue:
        return self._b.tid

    @property
    def direct_entries(self) -> bool:
        return self._direct_entries

    def stack_slot(self, depth: int) -> Temp:
        return self._slot(self._nlp + depth)

    @property
    def scratch(self) -> Temp:
        return check.not_none(self._scratch)

    def call_out(self, instr: DecodedInstr, state: FrameState) -> None:
        self._sync(state)
        self._b.set_instr_ptr(instr.offset)

    def call_out_aside(self, instr: DecodedInstr, state: FrameState) -> list[MirValue]:
        made = self._order_frame(state)
        self._b.set_instr_ptr(instr.offset)
        return made

    @property
    def meet(self) -> Temp:
        return check.not_none(self._default_home)

    def consumed(self, state: FrameState, inputs: int, *, popped: bool = False) -> None:
        depth = len(state.stack) - inputs
        self._forget_from(depth)
        if popped:
            self._lo._sync_sp(depth)  # noqa: SLF001

    def left(self, depth: int, value: Value, ref: MirValue) -> None:
        self._b.store(ref, self._slot(self._nlp + depth), ty=Ty.L)
        self._held[self._nlp + depth] = StackEntry(value, True)
        self._lo._sync_sp(depth + 1)  # noqa: SLF001

    def raised(self, instr: DecodedInstr, state: FrameState, *, taken: int = 0) -> str:
        h = instr.handler
        if h is None:
            return ERROR_LABEL
        depth = len(state.stack) - taken
        key = (h.target, h.level, depth, instr.offset if h.lasti else -1)
        label = self._pads.get(key)
        if label is None:
            label = self._pads[key] = self._cont(cold=True)
            self._pad_specs.append(_Pad(label, h, depth, instr.offset))
        return label

    def land(self, landing: Landing, state: FrameState) -> None:
        self._land(landing, state)

    def _emit_pad(self, pad: _Pad) -> None:
        # A landing pad (this engine's own; the baseline's instructions have theirs): what the interpreter's unwinder
        # does for an instruction that raised under a handler. The frame enters the traceback; the exception is
        # taken first, so that nothing the unwinding gives up can lose it; the stack is unwound to the handler's
        # level; the faulting offset is pushed where the handler wants it, then the exception; and the handler -
        # a block of the graph, entered from the frame - is gone to.
        b = self._b
        h = pad.handler
        b.heading('hir (handler)', here=False)
        b.block(pad.label, cold=True)
        b.call(
            self.helper('paal_traceback_here'),
            [(Ty.L, self._lo._tstate), (Ty.L, self._lo._frame)], ty=None)  # noqa: SLF001
        exc = check.not_none(b.call(
            self.helper('PyErr_GetRaisedException'), [(Ty.L, self._lo._tstate)], ty=Ty.L))  # noqa: SLF001
        above = pad.depth - h.level
        if above > 0:
            b.call(
                self.helper('paal_close_slots'),
                [(Ty.L, self._slot(self._nlp + h.level)), (Ty.L, MirConst(above))], ty=None)
        slot = h.level
        if h.lasti:
            b.store(MirConst(_OBJ.tag_int(pad.offset // _OBJ.codeunit_size)), self._slot(self._nlp + slot), ty=Ty.L)
            slot += 1
        b.store(b.sr_steal(exc), self._slot(self._nlp + slot), ty=Ty.L)
        self._lo._sync_sp(slot + 1)  # noqa: SLF001
        b.jmp(f'bb{h.target}')

    # small things

    def _label(self, block: Block) -> str:
        return f'h{block.number}'

    def _cont(self, *, cold: bool = False) -> str:
        return self._lo._new_cont(cold=cold)  # noqa: SLF001

    def _slot(self, index: int) -> Temp:
        return self._lo._slot_addr(index)  # noqa: SLF001

    def _fn(self, name: str) -> Temp:
        return self._b.copy(self._h[name])

    def _val(self, v: Value) -> MirValue:
        return self._t[v]

    def _obj(self, v: Value) -> MirValue:
        """The object a stack reference refers to (its tag masked off)."""

        return self._b.sr_as_obj_borrow(self._val(v))

    def _out_of_memory(self) -> str:
        # an allocation that failed where there is no way back (the frame's operand stack is not what the
        # interpreter would have): the process ends - docs/74
        if self._oom is None:
            self._oom = self._cont(cold=True)
        return self._oom

    def _box(self, raw: MirValue, rep: Rep) -> MirValue:
        """A new object for a machine number: an owned `PyObject *`."""

        if rep is Rep.INT:
            obj = self._b.call(self._fn('PyLong_FromSsize_t'), [(Ty.L, raw)], ty=Ty.L)
        else:
            obj = self._b.call(self._fn('PyFloat_FromDouble'), [(Ty.D, raw)], ty=Ty.L)
        obj = check.not_none(obj)
        ok = self._cont()
        self._b.jnz_nonnull(obj, ok, self._out_of_memory())
        self._b.block(ok)
        return obj

    def _bool_ref(self, flag: MirValue) -> MirValue:
        return self._lo._materialize_bool(flag, invert_bit=0)  # noqa: SLF001

    def _frame_form(self, entry: StackEntry, objects: ta.Mapping[int, MirValue] | None = None) -> MirValue:
        """
        A stack entry as its frame slot holds it: an owned reference as it is, a borrowed one tagged. `objects`: the
        references pending locals have just been given, for an entry that is a borrow of one.
        """

        v = entry.value
        if entry.local is not None:
            return self._b.sr_borrow(check.not_none(objects)[entry.local])
        if v.rep is Rep.INT or v.rep is Rep.FLOAT:
            return self._b.sr_steal(self._box(self._val(v), v.rep))
        if v.rep is Rep.BOOL:
            return self._bool_ref(self._val(v))
        if entry.owned or isinstance(v, (Const, Null, BoxBool)):
            return self._val(v)
        return self._b.sr_borrow(self._val(v))

    # the frame

    def _sync(self, state: FrameState) -> None:
        """Bring the frame's operand stack up to `state`, and the stack pointer."""

        for depth, entry in enumerate(state.stack):
            slot = self._nlp + depth
            if self._held.get(slot) == entry:
                continue
            self._b.store(self._frame_form(entry), self._slot(slot), ty=Ty.L)
            self._held[slot] = entry
        self._lo._sync_sp(len(state.stack))  # noqa: SLF001

    def _forget_from(self, depth: int) -> None:
        for slot in [s for s in self._held if s >= self._nlp + depth]:
            del self._held[slot]

    def _leave(self, state: FrameState, refill: _Refill | None = None) -> str:
        """The label of the block that hands the frame to the interpreter at `state`."""

        held = {
            slot: entry for slot, entry in self._held.items()
            if slot - self._nlp < len(state.stack) and state.stack[slot - self._nlp] == entry
        }
        key = (id(state), tuple(sorted((slot, e.value.number, e.owned) for slot, e in held.items())), refill)
        label = self._leave_labels.get(key)
        if label is None:
            label = self._leave_labels[key] = self._cont(cold=True)
            self._leaving.append(_Leaving(label, state, held, refill))
        return label

    def _land(self, landing: Landing, state: FrameState) -> None:
        """
        Go on past a handler's match as if the instruction at `state` had raised into it and matched (ops.Landing):
        the frame put in order, its stack unwound to the handler's level, then what the match leaves there - the
        faulting offset where the handler wants one, the exception being handled before, and None in the place of
        the one never made.
        """

        b = self._b
        objects = self._flush(state)
        for depth, entry in enumerate(state.stack):
            if self._held.get(self._nlp + depth) != entry:
                b.store(self._frame_form(entry, objects), self._slot(self._nlp + depth), ty=Ty.L)
        self._lo._sync_sp(len(state.stack))  # noqa: SLF001
        b.set_instr_ptr(state.instr.offset)
        above = len(state.stack) - landing.level
        if above > 0:
            # (each slot emptied, then what it held given up: that may run a finalizer, with the frame in order)
            b.call(
                self.helper('paal_close_slots'),
                [(Ty.L, self._slot(self._nlp + landing.level)), (Ty.L, MirConst(above))], ty=None)
        slot = landing.level
        if landing.lasti is not None:
            # (as the interpreter's unwinder pushes it: the instruction's index, a tagged int)
            b.store(MirConst(_OBJ.tag_int(landing.lasti // _OBJ.codeunit_size)), self._slot(self._nlp + slot), ty=Ty.L)
            slot += 1
        handled = check.not_none(b.call(
            self.helper('paal_exc_info_value'), [(Ty.L, self._lo._tstate)], ty=Ty.L))  # noqa: SLF001
        b.store(b.sr_steal(handled), self._slot(self._nlp + slot), ty=Ty.L)
        b.store(self._lo._pinned_const(None), self._slot(self._nlp + slot + 1), ty=Ty.L)  # noqa: SLF001
        self._lo._sync_sp(slot + 2)  # noqa: SLF001
        b.jmp(self._label(landing.entry))

    def _materialize(self, index: int, raw: MirValue, rep: Rep, live: MirValue | None = None) -> MirValue:
        """
        Pending local `index` gets its object (see MaterializeLocal): the reference its slot ends up holding.
        `live`: the flag that says whether the number is the local's value at all - nothing is done where it is not.
        """

        b = self._b
        addr = self._slot(index)
        done = self._cont()
        if live is not None:
            is_live = self._cont()
            b.jnz(live, is_live, done)
            b.block(is_live)
        cur = b.load(addr, ty=Ty.L)
        make = self._cont()
        there = self._cont()
        b.jnz(b.sr_is_null(cur), make, there)
        b.block(there)
        obj = b.sr_as_obj_borrow(cur)
        tp = b.load(b.add(obj, _TYPE['ob_type_offset']), ty=Ty.L)
        typed = self._cont()
        if rep is Rep.INT:
            b.jnz(b.cmp('ceql', tp, _LONG['int_type_addr'], ty=Ty.W), typed, make)
            b.block(typed)
            tag = b.load(b.add(obj, _LONG['tag_offset']), ty=Ty.L)
            compact = self._cont()
            b.jnz(b.cmp('cultl', tag, _LONG['both_compact_limit'], ty=Ty.W), compact, make)
            b.block(compact)
            digit = b.load_u32(b.add(obj, _LONG['digit_offset']))
            value = b.mul(b.sub(1, b.and_(tag, _LONG['sign_mask'])), digit)
            b.jnz(b.cmp('ceql', value, raw, ty=Ty.W), done, make)
        else:
            b.jnz(b.cmp('ceql', tp, _FLOAT['float_type_addr'], ty=Ty.W), typed, make)
            b.block(typed)
            # (the bits, not the value: a zero of the other sign is another float, and a NaN is itself)
            bits = b.load(b.add(obj, _FLOAT['fval_offset']), ty=Ty.L)
            b.jnz(b.cmp('ceql', bits, b.bits(raw), ty=Ty.W), done, make)
        b.block(make)
        box = b.sr_steal(self._box(raw, rep))
        old = b.load(addr, ty=Ty.L)
        b.store(box, addr, ty=Ty.L)
        b.sr_xclose(old)  # (a number, or nothing: runs nothing)
        b.jmp(done)
        b.block(done)
        return b.load(addr, ty=Ty.L)

    def _flush(self, state: FrameState) -> dict[int, MirValue]:
        """Every local pending in `state` gets its object: local index -> the reference its slot now holds."""

        live = dict(state.live)
        return {
            index: self._materialize(
                index, self._val(v), check.not_none(v.rep), self._val(live[index]) if index in live else None)
            for index, v in state.pending
        }

    def _own(self, v: Value) -> MirValue:
        """A reference to what `v` is, for a frame to own: a new one to an object, a machine number's own object."""

        if v.rep is Rep.INT or v.rep is Rep.FLOAT:
            return self._b.sr_steal(self._box(self._val(v), v.rep))
        if v.rep is Rep.BOOL:
            return self._bool_ref(self._val(v))
        if isinstance(v, Null):
            return self._b.sr_null()
        return self._b.sr_new(self._obj(v))

    def _emit_resuming(self, leaving: _Leaving) -> None:
        """
        A way out of the body of a call spliced in, which says where the body has got to (states.CalleeFrame,
        docs/79). This frame is put in order as it stands while the call is being made - its stack below the
        call's window, the call the instruction being run. Then the call's result is had another way: the call
        made after all, where nothing the body did can be seen; otherwise the callee's frame described - its
        locals and its stack, each a reference made for it - and made by the runtime, the interpreter finishing
        the callee from it. Then the body's own references are given up, and this code goes on where the graph
        says, with the result; or, the callee having raised, where the call's errors go - the window, which a call
        would have taken, given up first.
        """

        b = self._b
        state = leaving.state
        callee = check.not_none(state.callee)
        call = state.instr
        window = callee.window
        base = len(state.stack) - window
        b.heading('hir (way out)', here=False)
        b.block(leaving.label, cold=True)
        objects = self._flush(state)
        made: list[MirValue] = []  # the objects made of the stack's machine numbers, for as long as the callee runs
        for depth, entry in enumerate(state.stack[:base]):
            if leaving.held.get(self._nlp + depth) != entry:
                form = self._frame_form(entry, objects)
                b.store(form, self._slot(self._nlp + depth), ty=Ty.L)
                if entry.local is None and entry.value.rep in (Rep.INT, Rep.FLOAT):
                    made.append(form)
        b.set_instr_ptr(call.offset)
        tstate, frame = self._lo._tstate, self._lo._frame  # noqa: SLF001
        if not callee.done:
            # Nothing the body did can be seen: the call is made after all, by the runtime's own call - the callee's
            # code runs it from its start. The window it takes is one made for it (the caller's own references to
            # the callable and the arguments are given up where every way out of the body gives them up).
            made_window = [self._own(entry.value) for entry in state.stack[base:]]
            for at, ref in enumerate(made_window):
                b.store(ref, self._slot(self._nlp + base + at), ty=Ty.L)
            self._lo._sync_sp(len(state.stack))  # noqa: SLF001
            if not callee.quiet:
                # (counted as a leave of this code is, at the call - until the engine has held the count against
                # the site's executions and kept the splice: docs/81)
                b.call(self.helper('paal_hir_note_resume'), [(Ty.L, tstate), (Ty.L, frame)], ty=None)
            if call.opinfo.name == 'CALL':
                result = check.not_none(b.call(
                    self.helper('paal_call_py'),
                    [(Ty.L, tstate), (Ty.L, frame), (Ty.L, self._slot(self._nlp + base)),
                     (Ty.W, MirConst(call.oparg))],
                    ty=Ty.L,
                ))
            else:
                # ... or, the body being a property's getter, the getter called after all: its frame pushed with
                # the owner moved in, through its code's runtime state (CPython's LOAD_ATTR_PROPERTY, as the
                # built-in tier calls a getter it does not splice: docs/55) - the guards this code has made are
                # the read's. Where that code has no state to be entered through, the interpreter's own attribute
                # read of the owner, lent to it: the reference made for it given up after, its slot emptied first.
                check.state(call.opinfo.name == 'LOAD_ATTR' and window == 1)
                entered_through = _rt.code_state_addr(callee.func.__code__)
                if entered_through:
                    result = check.not_none(b.call(
                        self.helper('paal_call_getter'),
                        [(Ty.L, tstate), (Ty.L, frame), (Ty.L, self._slot(self._nlp + base)),
                         (Ty.L, b.copy(id(callee.func))), (Ty.L, b.copy(entered_through))],
                        ty=Ty.L,
                    ))
                else:
                    result = check.not_none(b.call(
                        self.helper('paal_getattr'),
                        [(Ty.L, tstate), (Ty.L, frame), (Ty.L, self._obj(state.stack[base].value)),
                         (Ty.W, MirConst(call.oparg))],
                        ty=Ty.L,
                    ))
                    b.store(b.sr_null(), self._slot(self._nlp + base), ty=Ty.L)
                    self._lo._sync_sp(base)  # noqa: SLF001
                    b.sr_close(made_window[0])
        else:
            self._lo._sync_sp(base)  # noqa: SLF001
            home = check.not_none(self._callee_home)
            refs = [
                *(self._own(v) if v is not None else b.sr_null() for v in callee.locals),
                *(self._own(e.value) for e in callee.stack),
            ]
            for at, ref in enumerate(refs):
                b.store(ref, b.add(home, 8 * at), ty=Ty.L)
            shape = len(callee.locals) | (len(callee.stack) << 16) | (callee.instr.resume_offset << 32)
            if callee.quiet:
                shape |= _QUIET  # (not counted: as above)
            result = check.not_none(b.call(
                self.helper('paal_hir_finish_callee'),
                [
                    (Ty.L, tstate),
                    (Ty.L, frame),
                    (Ty.L, b.copy(id(callee.func))),
                    (Ty.L, home),
                    (Ty.L, MirConst(shape)),
                ],
                ty=Ty.L,
            ))
        for v in state.drops:
            b.sr_xclose(self._val(v))
        returned, raised = self._cont(cold=True), self._cont(cold=True)
        b.jnz_nonnull(result, returned, raised)
        b.block(raised, cold=True)
        for entry in state.stack[base:]:
            v = entry.value
            if entry.owned and v.rep is Rep.REF and not isinstance(v, (Const, Null, BoxBool)):
                b.sr_xclose(self._val(v))
        b.jmp(self.raised(call, state, taken=window))
        b.block(returned, cold=True)
        for form in made:
            b.sr_close(form)  # (the stack's machine numbers stay machine numbers, where the code goes on)
        b.store(result, check.not_none(self._resumed_home), ty=Ty.L)
        b.jmp(self._label(callee.resumed))

    def _emit_leaving(self, leaving: _Leaving) -> None:
        state = leaving.state
        if state.callee is not None:
            self._emit_resuming(leaving)
            return
        self._b.heading('hir (leave)', here=False)
        self._b.block(leaving.label, cold=True)
        # the objects first: each may be a call, made while the frame still shows what it showed
        objects = self._flush(state)
        forms: dict[int, MirValue] = {}
        for depth, entry in enumerate(state.stack):
            if leaving.held.get(self._nlp + depth) != entry:
                forms[depth] = self._frame_form(entry, objects)
        for depth, form in forms.items():
            self._b.store(form, self._slot(self._nlp + depth), ty=Ty.L)
        self._lo._sync_sp(len(state.stack))  # noqa: SLF001
        self._b.set_instr_ptr(state.instr.resume_offset)
        if (refill := leaving.refill) is not None:
            # (with the frame in order: the refill takes the dicts' locks, and may wait for them. It runs no Python,
            # and it is throttled: a name that cannot be watched costs a countdown, not a lookup, each time)
            self._b.call(
                self._lo._fnptr(self._h['paal_global_watch_refill_in']),  # noqa: SLF001
                [(Ty.L, self._b.copy(refill.globals_addr)), (Ty.L, self._b.copy(refill.builtins_addr)),
                 (Ty.L, MirConst(refill.name_addr)), (Ty.L, MirConst(refill.cell))],
                ty=None)
        for v in state.drops:
            # what a body spliced in still held: given up with the frame in order (it may run a finalizer)
            self._b.sr_xclose(self._val(v))
        self._b.ret(DEOPT_SENTINEL)

    # instructions

    def _must(self, flag: MirValue, state: FrameState) -> None:
        """Go on where `flag` is set; leave to the interpreter through `state` where it is not."""

        ok = self._cont()
        self._b.jnz(flag, ok, self._leave(state))
        self._b.block(ok)

    def _guard_type(self, obj: MirValue, type_addr: int, miss: str) -> None:
        ok = self._cont()
        tp = self._b.load(self._b.add(obj, _TYPE['ob_type_offset']), ty=Ty.L)
        self._b.jnz(self._b.cmp('ceql', tp, type_addr, ty=Ty.W), ok, miss)
        self._b.block(ok)

    def _present(self, op: UnboxInt | UnboxFloat, miss: str) -> None:
        if op.maybe_null:
            there = self._cont()
            self._b.jnz(self._b.sr_is_null(self._val(op.args[0])), miss, there)
            self._b.block(there)

    def _unbox_int(self, op: UnboxInt) -> MirValue:
        miss = self._leave(check.not_none(op.state))
        self._present(op, miss)
        obj = self._obj(op.args[0])
        self._guard_type(obj, _LONG['int_type_addr'], miss)
        tag = self._b.load(self._b.add(obj, _LONG['tag_offset']), ty=Ty.L)
        compact = self._cont()
        self._b.jnz(self._b.cmp('cultl', tag, _LONG['both_compact_limit'], ty=Ty.W), compact, miss)
        self._b.block(compact)
        # (1 - (lv_tag & sign mask)) * ob_digit[0]: the digit a 30-bit value loaded zero-extended
        digit = self._b.load_u32(self._b.add(obj, _LONG['digit_offset']))
        sign = self._b.sub(1, self._b.and_(tag, _LONG['sign_mask']))
        return self._b.mul(sign, digit)

    def _int_binary(self, op: IntBinary) -> MirValue:
        miss = self._leave(check.not_none(op.state))
        left, right = self._val(op.args[0]), self._val(op.args[1])
        make = {'add': self._b.add, 'sub': self._b.sub, 'mul': self._b.mul}[op.op]
        result = make(left, right, ty=Ty.L)
        # both operands are under 2**30 in magnitude, so nothing has overflowed the machine word; a result out of
        # the compact range is the interpreter's (it is run again there, on operands not yet released)
        limit = _LONG['compact_value_limit']
        below = self._cont()
        within = self._cont()
        self._b.jnz(self._b.cmp('csltl', result, limit, ty=Ty.W), below, miss)
        self._b.block(below)
        self._b.jnz(self._b.cmp('csgtl', result, -limit, ty=Ty.W), within, miss)
        self._b.block(within)
        return result

    def _op(self, op: Op) -> None:
        b = self._b
        out: MirValue | None = None
        forced = False
        # (diagnostics: nothing unless comments are on - docs/47. What x/hirlines.py reads the asm by.)
        b.heading(f'hir Generic {op.instr.opinfo.name}' if isinstance(op, Generic) else f'hir {op.mnemonic}')
        can_leave = isinstance(op, _CAN_LEAVE) or op.LEAVES
        if op.state is not None and can_leave and not (isinstance(op, FloatBinary) and op.op != 'div'):
            forced = self.leaves == self._force_leave
            if forced and not isinstance(op, Release):
                b.jmp(self._leave(op.state))
                b.block(self._cont())
            self.leaves += 1
        if isinstance(op, LoadLocal):
            out = b.load(self._slot(op.index), ty=Ty.L)
        elif isinstance(op, LoadStack):
            out = b.load(self._slot(self._nlp + op.depth), ty=Ty.L)
            self._held[self._nlp + op.depth] = StackEntry(op, True)
        elif isinstance(op, Const):
            out = self._lo._pinned_const(op.obj)  # noqa: SLF001
        elif isinstance(op, ConstInt):
            out = MirConst(op.value)
        elif isinstance(op, ConstBool):
            out = MirConst(1 if op.value else 0)
        elif isinstance(op, ConstFloat):
            out = b.load(id(op.obj) + _FLOAT['fval_offset'], ty=Ty.D)
        elif isinstance(op, Null):
            out = b.sr_null()
        elif isinstance(op, Dup):
            out = b.sr_dup(self._val(op.args[0]))
        elif isinstance(op, Close):
            b.sr_xclose(self._val(op.args[0]))
        elif isinstance(op, StoreLocal):
            self._store_local(op)
        elif isinstance(op, SwapLocal):
            addr = self._slot(op.index)
            out = b.load(addr, ty=Ty.L)
            b.store(self._val(op.args[0]), addr, ty=Ty.L)
        elif isinstance(op, Release):
            self._release(op, leave=forced)
        elif isinstance(op, UnboxInt):
            out = self._unbox_int(op)
        elif isinstance(op, MaterializeLocal):
            out = self._materialize(
                op.index, self._val(op.args[0]), check.not_none(op.args[0].rep),
                self._val(op.args[1]) if len(op.args) > 1 else None)
        elif isinstance(op, UnboxFloat):
            miss = self._leave(check.not_none(op.state))
            self._present(op, miss)
            obj = self._obj(op.args[0])
            self._guard_type(obj, _FLOAT['float_type_addr'], miss)
            out = b.load(b.add(obj, _FLOAT['fval_offset']), ty=Ty.D)
        elif isinstance(op, IntToFloat):
            out = b.sltof(self._val(op.args[0]))
        elif isinstance(op, BoxInt):
            out = b.sr_steal(self._box(self._val(op.args[0]), Rep.INT))
        elif isinstance(op, BoxFloat):
            out = b.sr_steal(self._box(self._val(op.args[0]), Rep.FLOAT))
        elif isinstance(op, BoxBool):
            out = self._bool_ref(self._val(op.args[0]))
        elif isinstance(op, IntBinary):
            out = self._int_binary(op)
        elif isinstance(op, FloatBinary):
            miss = self._leave(check.not_none(op.state)) if op.op == 'div' else ''
            out = self._lo._float_binop(  # noqa: SLF001
                op.op, self._val(op.args[0]), self._val(op.args[1]), miss)
        elif isinstance(op, IntCompare):
            out = b.cmp(_INT_COMPARES[op.cond], self._val(op.args[0]), self._val(op.args[1]), ty=Ty.W)
        elif isinstance(op, FloatCompare):
            out = b.cmp(_FLOAT_COMPARES[op.cond], self._val(op.args[0]), self._val(op.args[1]), ty=Ty.W)
        elif isinstance(op, IsTrue):
            out = b.sr_is_true(self._val(op.args[0]))
        elif isinstance(op, IsNone):
            out = b.sr_is_none(self._val(op.args[0]))
        elif isinstance(op, IsSame):
            out = b.cmp('ceql', self._obj(op.args[0]), self._obj(op.args[1]), ty=Ty.W)
        elif isinstance(op, BoolOf):
            out = b.sr_is_true(self._val(op.args[0]))
            # (one of the two it must be: or-ed, so the test is one branch)
            either = b.or_(out, b.sr_is_false(self._val(op.args[0])), ty=Ty.W)
            self._must(either, check.not_none(op.state))
        elif isinstance(op, BoolNot):
            out = b.cmp('ceqw', self._val(op.args[0]), 0, ty=Ty.W)
        elif isinstance(op, GuardType):
            # the type's version tag: unique to the type as it is, so it says which type too (docs/39)
            tp = b.load(b.add(self._obj(op.args[0]), _TYPE['ob_type_offset']), ty=Ty.L)
            version = b.load_u32(b.add(tp, _TYPE['version_offset']))
            self._must(b.cmp('ceqw', version, op.version, ty=Ty.W), check.not_none(op.state))
        elif isinstance(op, GuardUnshadowed):
            # CPython's LOAD_ATTR_METHOD_WITH_VALUES: the instance's values inline still, the class's shared keys
            # at the version they were planned at
            state = check.not_none(op.state)
            valid = b.load(b.add(self._obj(op.args[0]), op.valid_offset), ty=Ty.W, op='loadub')
            self._must(valid, state)
            keys = b.load(b.copy(id(op.cls) + _OBJ.heaptype_cached_keys_offset), ty=Ty.L)
            keys_version = b.load_u32(b.add(keys, _OBJ.dictkeys_version_offset))
            self._must(b.cmp('ceqw', keys_version, op.keys_version, ty=Ty.W), state)
        elif isinstance(op, LoadField):
            # CPython's LOAD_ATTR_INSTANCE_VALUE / LOAD_ATTR_SLOT past the type's guard: the values inline still,
            # the value there, and a reference to it taken unless another thread replaced it meanwhile
            state = check.not_none(op.state)
            obj = self._obj(op.args[0])
            if op.valid_offset:
                self._must(b.load(b.add(obj, op.valid_offset), ty=Ty.W, op='loadub'), state)
            slot = b.add(obj, op.offset)
            value = b.load(slot, ty=Ty.L)
            if op.landing is not None:
                # the slot empty, under a handler whose body is all an absent attribute comes to: gone on with there
                there, absent = self._cont(), self._cont(cold=True)
                b.jnz(b.cmp('cnel', value, 0, ty=Ty.W), there, absent)
                b.block(absent, cold=True)
                self._land(op.landing, state)
                b.block(there)
            if op.has_default:
                # the slot empty: this instance never set the attribute, and the class's plain value of the name -
                # its place on the type held by the type's guard - is the read's answer (docs/52)
                home = check.not_none(self._default_home)
                there, empty, done = self._cont(), self._cont(cold=True), self._cont()
                b.jnz(b.cmp('cnel', value, 0, ty=Ty.W), there, empty)
                b.block(empty, cold=True)
                b.store(b.sr_new(b.copy(id(op.default))), home, ty=Ty.L)
                b.jmp(done)
                b.block(there)
                found = b.sr_try_new_compare(slot, value, strong=True)
                self._must(b.cmp('cnel', found, 0, ty=Ty.W), state)
                b.store(found, home, ty=Ty.L)
                b.jmp(done)
                b.block(done)
                out = b.load(home, ty=Ty.L)
            else:
                self._must(b.cmp('cnel', value, 0, ty=Ty.W), state)
                # (a counted reference always: the value is held where no collector looks)
                out = b.sr_try_new_compare(slot, value, strong=True)
                self._must(b.cmp('cnel', out, 0, ty=Ty.W), state)
        elif isinstance(op, GuardIs):
            self._must(
                b.cmp('ceql', self._obj(op.args[0]), id(op.obj), ty=Ty.W), check.not_none(op.state))
        elif isinstance(op, GuardGlobal):
            # the cell's watched word is the name's value with its kind in the two low bits (docs/55), or nothing
            cell = self._body_cell[op]
            word = b.load(b.copy(cell + _WATCHED_WORD), ty=Ty.L)
            same = self._cont()
            miss = self._leave(
                check.not_none(op.state), _Refill(id(op.globals), id(op.builtins), id(op.global_name), cell))
            b.jnz(b.cmp('ceql', b.and_(word, -4), id(op.obj), ty=Ty.W), same, miss)
            b.block(same)
        elif isinstance(op, ReadGlobal):
            out = self._read_global(op)
        elif isinstance(op, GuardFunction):
            state = check.not_none(op.state)
            func_at = id(op.func)
            if not op.own:
                # its version, as it was (ops.GuardFunction)
                version = b.load_u32(b.copy(func_at + _OBJ.function_version_offset))
                self._must(b.cmp('ceqw', version, op.version, ty=Ty.W), state)
            else:
                # a session with no hook, where a compiled function has no version: what the version stood for -
                # its code, its defaults, and a vectorcall that is this runtime's or the one it was made with
                lay = entry_layout()
                self._must(b.cmp(
                    'ceql', b.load(b.copy(func_at + _OBJ.function_code_offset), ty=Ty.L), id(op.code), ty=Ty.W),
                    state)
                self._must(b.cmp(
                    'ceql', b.load(b.copy(func_at + _OBJ.function_defaults_offset), ty=Ty.L),
                    id(op.defaults) if op.defaults is not None else 0, ty=Ty.W), state)
                vectorcall = b.load(b.copy(func_at + lay.function_vectorcall_offset), ty=Ty.L)
                ours, made_with = self._cont(), self._cont()
                b.jnz(b.cmp('ceql', vectorcall, lay.function_paal_vectorcall_addr, ty=Ty.W), ours, made_with)
                b.block(made_with)
                self._must(b.cmp('ceql', vectorcall, lay.function_default_vectorcall_addr, ty=Ty.W), state)
                b.jmp(ours)
                b.block(ours)
            # ... and nothing is monitoring the function's code itself (sys.monitoring.set_local_events): a body
            # spliced in has no frame for its events to come from, so the call is the interpreter's. (The code
            # is the function's: just asked. Eleven bytes of tools by event, read as two words.)
            monitoring = b.load(b.copy(id(op.code) + _OBJ.code_monitoring_offset), ty=Ty.L)
            watched = self._cont(cold=True)
            quiet = self._cont()
            b.jnz_nonnull(monitoring, watched, quiet)
            b.block(watched, cold=True)
            tools = b.add(monitoring, _OBJ.monitoring_local_tools_offset)
            any_tool = b.or_(b.load(tools, ty=Ty.L), b.load(b.add(tools, 3), ty=Ty.L))
            self._must(b.cmp('ceql', any_tool, 0, ty=Ty.W), state)
            b.jmp(quiet)
            b.block(quiet)
        elif isinstance(op, CountSite):
            # one more execution of a site being counted (docs/81): a word of the compile's own, this thread's add
            word = b.copy(check.not_none(self._site_counts) + 8 * op.index)
            b.store(b.add(b.load(word, ty=Ty.L), 1), word, ty=Ty.L)
        elif isinstance(op, Resumed):
            out = b.sr_steal(b.load(check.not_none(self._resumed_home), ty=Ty.L))
            if op.observed:
                self.left(op.depth, op, out)
        elif isinstance(op, GuardNoFrameObject):
            frame_obj = b.load(b.add(b.frame, _OBJ.frame_frame_obj_offset), ty=Ty.L)
            none = self._cont()
            b.jnz_nonnull(frame_obj, self._leave(check.not_none(op.state)), none)
            b.block(none)
        elif isinstance(op, Generic):
            out = self._generic(op)
        elif (rule := RULES.get(type(op))) is not None:
            out = rule(self, op)
        else:
            raise TypeError(op)
        if op.rep is not None:
            self._t[op] = check.not_none(out)

    def _order_frame(self, state: FrameState) -> list[MirValue]:
        """
        On a side path, for something that needs the frame as the interpreter would have it and then comes back:
        pending locals given their objects, the operand stack in its slots, the stack pointer. What the main path
        knows of the slots is not changed (the stores are this path's). The result is the objects made for the
        stack's machine numbers: the caller's to give up when it comes back - on the main path they are numbers
        still.
        """

        b = self._b
        objects = self._flush(state)
        made: list[MirValue] = []
        for depth, entry in enumerate(state.stack):
            slot = self._nlp + depth
            if self._held.get(slot) == entry:
                continue
            form = self._frame_form(entry, objects)
            b.store(form, self._slot(slot), ty=Ty.L)
            if entry.local is None and entry.value.rep in (Rep.INT, Rep.FLOAT):
                made.append(form)
        self._lo._sync_sp(len(state.stack))  # noqa: SLF001
        return made

    def _read_global(self, op: ReadGlobal) -> MirValue:
        # The cell's watched word (docs/55): the name's value, with its kind in the two low bits from when the cell
        # filled. A reference that is this code's own is taken whichever kind - the value is held where no collector
        # looks. Deferred (3: a function, a class, a module): counted, once its deferred bit is seen to stand (the
        # interpreter's shutdown clears it). Immortal (1): nothing to count. Any other object (0): try-incref-compare
        # against the word itself, which fails if the name was rebound under the increment. Anything else - the word
        # empty, most of all - is the interpreter's read, with the word refilled on the way out.
        b = self._b
        cell = self._body_cell[op]
        home = check.not_none(self._default_home)
        miss = self._leave(
            check.not_none(op.state), _Refill(id(op.globals), id(op.builtins), id(op.global_name), cell))
        read, filled, deferred, other, still, immortal, counted, taken, done = (self._cont() for _ in range(9))
        empty = self._cont(cold=True)
        b.jmp(read)
        b.block(read)
        word = b.load(b.copy(cell + _WATCHED_WORD), ty=Ty.L)
        b.jnz(b.cmp('cnel', word, 0, ty=Ty.W), filled, empty)
        # The word empty: the name was rebound since it filled (a global the program keeps assigning empties it each
        # time). Filled again here - a call that runs no Python, but may wait for a dict's lock: the frame's stack
        # in its slots first - and read again; a name the watcher will not take stays empty, and that is a leave.
        b.block(empty, cold=True)
        made = self._order_frame(check.not_none(op.state))
        b.call(
            self.helper('paal_global_watch_refill_in'),
            [(Ty.L, b.copy(id(op.globals))), (Ty.L, b.copy(id(op.builtins))),
             (Ty.L, MirConst(id(op.global_name))), (Ty.L, MirConst(cell))],
            ty=None)
        for form in made:
            b.sr_close(form)  # (the stack's machine numbers stay machine numbers)
        b.jnz(b.cmp('cnel', b.load(b.copy(cell + _WATCHED_WORD), ty=Ty.L), 0, ty=Ty.W), read, miss)
        b.block(filled)
        kind = b.and_(word, 3)
        b.jnz(b.cmp('cnel', kind, 3, ty=Ty.W), other, deferred)
        b.block(deferred)
        obj = b.sub(word, 3)
        bits = b.load(b.add(obj, _OBJ.ob_gc_bits_offset), ty=Ty.W, op='loadub')
        b.jnz(b.and_(bits, _OBJ.gc_bits_deferred, ty=Ty.W), still, miss)
        b.block(still)
        b.incref(obj)
        b.store(obj, home, ty=Ty.L)
        b.jmp(done)
        b.block(other)
        b.jnz(b.cmp('ceql', kind, 1, ty=Ty.W), immortal, counted)
        b.block(immortal)
        b.store(b.sub(word, 1), home, ty=Ty.L)
        b.jmp(done)
        b.block(counted)
        ref = b.sr_try_new_compare(b.copy(cell + _WATCHED_WORD), word, strong=True)
        b.jnz_nonnull(ref, taken, miss)
        b.block(taken)
        b.store(ref, home, ty=Ty.L)
        b.jmp(done)
        b.block(done)
        return b.load(home, ty=Ty.L)

    def _store_local(self, op: StoreLocal) -> None:
        b = self._b
        addr = self._slot(op.index)
        old = b.load(addr, ty=Ty.L)
        b.store(self._val(op.args[0]), addr, ty=Ty.L)
        b.sr_xclose(old)  # (a number, or nothing: runs nothing)

    def _release(self, op: Release, *, leave: bool) -> None:
        # `leave`: for tests - the path that may run Python is always taken, and always ends in the interpreter
        b = self._b
        state = check.not_none(op.state)
        ref = self._val(op.args[0])
        if op.observed:
            # the frame in order first, whatever the reference is to; then it is given up, and the code goes on
            self._sync(state)
            b.set_instr_ptr(op.at.offset)
            b.sr_xclose(ref)
            if leave:
                for other in op.args[1:]:
                    b.sr_xclose(self._val(other))
                b.set_instr_ptr(state.instr.resume_offset)
                b.ret(DEOPT_SENTINEL)
                b.block(self._cont())
            return
        slow = self._cont(cold=True)
        cont = self._cont()
        if leave or self.sides == self._force_side:
            b.jmp(slow)
        else:
            b.jnz(b.sr_close_fast(ref), slow, cont)
        self.sides += 1

        # The reference may be the object's last: its deallocation can run Python, which finds the frame as the
        # interpreter would have it - pending locals given their objects, the operand stack in its slots (a machine
        # number as an object made for the occasion), the instruction the one being run.
        b.block(slow, cold=True)
        objects = self._flush(state)
        made: list[MirValue] = []
        for depth, entry in enumerate(state.stack):
            slot = self._nlp + depth
            if self._held.get(slot) == entry:
                continue
            form = self._frame_form(entry, objects)
            b.store(form, self._slot(slot), ty=Ty.L)
            if entry.local is None and entry.value.rep in (Rep.INT, Rep.FLOAT):
                made.append(form)
        self._lo._sync_sp(len(state.stack))  # noqa: SLF001
        b.set_instr_ptr(op.at.offset)
        b.sr_xclose(ref)
        left = self._cont(cold=True)
        back = self._cont(cold=True)
        if leave:
            b.jmp(left)
        else:
            # Python that ran can have written this frame's locals only through a frame object (docs/74)
            frame_obj = b.load(b.add(b.frame, _OBJ.frame_frame_obj_offset), ty=Ty.L)
            b.jnz_nonnull(frame_obj, left, back)
        b.block(left, cold=True)
        for other in op.args[1:]:
            b.sr_xclose(self._val(other))
        b.set_instr_ptr(state.instr.resume_offset)
        b.ret(DEOPT_SENTINEL)
        b.block(back, cold=True)
        for form in made:
            b.sr_close(form)  # (the stack's machine numbers stay machine numbers)
        b.jmp(cont)
        b.block(cont)

    def _generic(self, op: Generic) -> MirValue | None:
        instr = op.instr
        oi = instr.opinfo
        state = check.not_none(op.state)
        self._sync(state)
        self._lo._note(instr)  # noqa: SLF001
        env = self._lo._instr(instr)  # noqa: SLF001
        self._forget_from(len(state.stack) - oi.pops(instr.oparg))
        if oi.control == 'branch':
            return env[oi.branch_flag]
        return None

    # blocks

    def _jump(self, block: Block, target: Block) -> None:
        if target.phis:
            at = next(i for i, p in enumerate(target.preds) if p is block)
            for phi in target.phis:
                self._b.store(self._val(phi.incoming[at]), self._homes[phi], ty=_TY[check.not_none(phi.rep)])
        self._b.jmp(self._label(target))

    def _return(self, term: Return) -> None:
        b = self._b
        v = term.value
        self._lo._sync_sp(0)  # noqa: SLF001  (the frame is torn down as deep as it says it is)
        if v.rep is Rep.INT or v.rep is Rep.FLOAT:
            b.ret(self._box(self._val(v), v.rep))
        else:
            b.ret(b.sr_as_obj_steal(self._frame_form(StackEntry(v, term.owned))))

    def _block(self, block: Block) -> None:
        b = self._b
        b.in_loop = block.loop
        b.heading('hir (block)', here=False)
        b.block(self._label(block))
        self._held = {}
        for phi in block.phis:
            self._t[phi] = b.load(self._homes[phi], ty=_TY[check.not_none(phi.rep)])
        for op in block.ops:
            self._op(op)
        term = block.term
        b.heading(f'hir {type(term).__name__}')
        if isinstance(term, Jump):
            self._jump(block, term.target)
        elif isinstance(term, Branch):
            b.jnz(self._val(term.cond), self._label(term.then), self._label(term.orelse))
        elif isinstance(term, Return):
            self._return(term)
        elif isinstance(term, Leave):
            b.jmp(self._leave(term.state))
        elif isinstance(term, Dispatch):
            # (as the baseline's _enter, docs/61)
            if not term.resumes:
                b.jmp(self._label(term.start))  # (no generator's: the handlers are entered from their pads)
            else:
                ip = b.load(b.add(b.frame, _OBJ.frame_instr_ptr_offset), ty=Ty.L)
                at = b.sub(ip, b.bytecode)
                ways = [*((r.offset, r.block) for r in term.resumes), (term.start_offset, term.start)]
                for offset, target in ways:
                    other = self._cont()
                    b.jnz(b.cmp('ceql', at, offset, ty=Ty.W), self._label(target), other)
                    b.block(other)
                b.ret(DEOPT_SENTINEL)  # not a place this code knows: the frame is the interpreter's, untouched
        elif isinstance(term, Raise):
            self._sync(term.state)
            self._lo._note(term.instr)  # noqa: SLF001
            if term.instr.opinfo.control == 'reraise':
                self._lo._lower_reraise(term.instr)  # noqa: SLF001
            else:
                self._lo._lower_raise(term.instr)  # noqa: SLF001
        elif isinstance(term, Yield):
            self._sync(term.state)
            self._lo._note(term.instr)  # noqa: SLF001
            self._lo._lower_yield(term.instr)  # noqa: SLF001
        elif isinstance(term, Send):
            self._sync(term.state)
            self._lo._note(term.instr)  # noqa: SLF001
            self._lo._lower_send(  # noqa: SLF001
                term.instr, (self._label(term.finished), self._label(term.yielded)))
        elif isinstance(term, ForIter):
            self._sync(term.state)
            self._lo._note(term.instr)  # noqa: SLF001
            exhausted, body = self._label(term.exhausted), self._label(term.body)
            state = term.state

            def flush() -> None:
                self._flush(state)

            for_iter(self, Step(
                instr=term.instr,
                depth=term.instr.stack_depth,
                exhausted=exhausted,
                body=body,
                exhausted_at=term.exhausted_at,
                body_at=term.body_at,
                kind=term.kind,
                raised=self.raised(term.instr, state),
                # (locals pending are written back on the path that may run Python, and the frame asked after
                # when it returns; an observed graph has none pending and reads the frame again each way out)
                flush=None if self._graph.observed else flush,
            ))
        else:
            raise TypeError(term)

    def _handler(self, target: int) -> None:
        # A handler's block (docs/74): a landing pad has unwound the frame's stack to the handler's level and pushed
        # the exception, exactly as the interpreter's unwinder does. The handler is a block of the graph, entered
        # here; one the graph does not have is the interpreter's to run.
        self._b.heading('hir (handler)', here=False)
        self._b.block(f'bb{target}', cold=True)
        entry = self._handler_entries.get(target)
        if entry is not None:
            self._b.jmp(self._label(entry))  # (the graph's own block for the handler)
        else:
            first: DecodedInstr = self._first_at[target]
            self._lo._emit_deopt_to_ceval(first)  # noqa: SLF001

    def lower(self) -> Function:
        lo = self._lo
        b = self._b
        order = self._graph.reachable()
        b.block('start')
        if lo._header is not None:  # noqa: SLF001
            b.comment(lo._header)  # noqa: SLF001
        lo._lp = b.localsplus()  # noqa: SLF001
        b.fn.meta['localsplus'] = lo._lp  # noqa: SLF001
        b.fn.meta['nlocalsplus'] = self._nlp
        # what the baseline lowering's instructions expect of its prologue (its run()): the instrumentation version
        # at entry, for the checks after calls and on back-edges, and the back-edge check's countdown
        lo._entry_ivers = b.and_(  # noqa: SLF001
            b.load(b.add(lo._tstate, _OBJ.tstate_eval_breaker_offset), ty=Ty.L),  # noqa: SLF001
            ~_OBJ.eval_events_mask)
        lo._periodic_countdown = None  # noqa: SLF001
        # the count of trips round a loop to the next full periodic check (ops.BackEdge)
        self._trips: Temp | None = None
        if any(isinstance(op, BackEdge) for blk in order for op in blk.ops):
            self._trips = b.alloc8(8)
            # (1: the first back-edge of an invocation makes the full check - but not where an invocation is a
            # generator's resumption, which comes through the runtime's own: docs/69)
            root = self._graph.entry.term
            resumed = isinstance(root, Dispatch) and bool(root.resumes)
            b.store(PERIODIC_EVERY if resumed else 1, self._trips, ty=Ty.L)
        # what the optimizing tier's call plans run in (its prologue's, docs/45-54): a word the builtin paths meet
        # in, the direct C calls' argument vector, and a scratch frame for each body spliced in
        spliced = [
            *lo._inline_plans.values(), *lo._property_plans.values(), *lo._ctor_splices.values()]  # noqa: SLF001
        if lo._builtin_calls or any(sub.builtin_calls for plan in spliced for sub in plan.tree()):  # noqa: SLF001
            lo._builtin_scratch = b.alloc8(8)  # noqa: SLF001
        if lo._c_calls:  # noqa: SLF001
            lo._ccall_scratch = b.alloc8(8 * (3 + C_CALL_MAX_ARGS))  # noqa: SLF001
        for plan in spliced:
            for sub in plan.tree():
                lo._plan_scratch[id(sub)] = b.alloc8(sub.callee_framesize * 8 + 8)  # noqa: SLF001
                b.fn.meta.setdefault('private_bases', []).append(lo._plan_scratch[id(sub)])  # noqa: SLF001
        lo._send_scratch = None  # noqa: SLF001
        if any(isinstance(blk.term, Send) for blk in order):
            lo._send_scratch = b.alloc8(8)  # noqa: SLF001  (where paal_send leaves the value)
        for block in order:
            for phi in block.phis:
                self._homes[phi] = b.alloc8(8)
        if any(
                (isinstance(op, LoadField) and op.has_default) or isinstance(op, ReadGlobal) or op.MEETS
                for block in order for op in block.ops
        ):
            self._default_home = b.alloc8(8)
        words = max((op.SCRATCH for block in order for op in block.ops), default=0)
        if words:
            self._scratch = b.alloc8(8 * words)
        # where the frames of spliced bodies are described, for the interpreter to finish them from (docs/79): the
        # most values any of them has; and the word such a callee's result comes back in
        callees = [
            state.callee
            for block in order
            for state in (*(op.state for op in block.ops), block.term.state if isinstance(block.term, Leave) else None)
            if state is not None and state.callee is not None
        ]
        if callees:
            self._callee_home = b.alloc8(8 * max(len(c.locals) + len(c.stack) for c in callees))
            self._resumed_home = b.alloc8(8)
        if (watched := lo._watch_dicts) is not None:  # noqa: SLF001
            # The watched globals' premise (docs/55, as the optimizing tier's prologue has it): this frame runs with
            # the very globals and builtins dicts the cells are registered under. A code object can back functions
            # of other modules; such a frame is the interpreter's from its first instruction - nothing has run, the
            # frame is as it was made - and a code that keeps arriving so storms, and is the built-in tier's.
            same_globals, same_builtins, other = self._cont(), self._cont(), self._cont(cold=True)
            g = b.load(b.add(lo._frame, _OBJ.frame_globals_offset), ty=Ty.L)  # noqa: SLF001
            b.jnz(b.cmp('ceql', g, watched[0], ty=Ty.W), same_globals, other)
            b.block(same_globals)
            bi = b.load(b.add(lo._frame, _OBJ.frame_builtins_offset), ty=Ty.L)  # noqa: SLF001
            b.jnz(b.cmp('ceql', bi, watched[1], ty=Ty.W), same_builtins, other)
            b.block(other, cold=True)
            root = self._graph.entry.term
            if isinstance(root, Dispatch) and root.resumes:
                # A generator's code is entered here at every resumption, wherever its frame was left: the check
                # is made each time, and a frame of other dicts is the interpreter's as it stands - untouched,
                # to go on from where it was (as for a place this code does not know: Dispatch).
                b.ret(DEOPT_SENTINEL)
            else:
                lo._emit_deopt_to_ceval(self._graph.decoded.instrs[0])  # noqa: SLF001
            b.block(same_builtins)
        b.jmp(self._label(self._graph.entry))

        for block in order:
            self._block(block)
        b.in_loop = False

        done: set[int] = set()
        emitted = 0
        # (a landing pad's handler block, and what leaving does, can each ask for more of the other)
        pads = lo._pad_specs  # noqa: SLF001

        def targets() -> set[int]:
            return {s.handler.target for s in pads} | {p.handler.target for p in self._pad_specs}

        while emitted < len(self._leaving) or len(done) < len(targets()):
            for leaving in self._leaving[emitted:]:
                self._emit_leaving(leaving)
                emitted += 1
            for target in sorted(targets() - done):
                done.add(target)
                self._handler(target)
        b.heading('hir (handler)', here=False)
        for spec in lo._pad_specs:  # noqa: SLF001
            lo._emit_pad(spec)  # noqa: SLF001
        for pad in self._pad_specs:
            self._emit_pad(pad)

        if self._oom is not None:
            b.block(self._oom, cold=True)
            b.call(self._fn('Py_FatalError'), [(Ty.L, MirConst(ctypes.addressof(_OOM_MESSAGE)))], ty=None)
            b.ret(0)

        b.heading('hir (error exit)', here=False)
        b.block(ERROR_LABEL, cold=True)
        lo._emit_traceback_here()  # noqa: SLF001
        b.jmp(ERROR_RAW_LABEL)
        b.block(ERROR_RAW_LABEL, cold=True)
        b.ret(0)
        return b.fn
