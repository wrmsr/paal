"""
The graph to MIR.

A typed instruction is lowered here, on its values where they are. An instruction left as it is works on the frame
(lowering.generic): the frame is first made what the instruction's frame state says - each stack entry stored to
its slot unless the slot is known to hold it already, the stack pointer set - and what the instruction leaves in
the frame is what the `LoadStack`s after it read. What raises goes to the frame's exit, or through a landing pad
into a handler - a block of the graph, or, one the graph does not have, the interpreter taking the frame over at
the handler's first instruction.

Everything in the function is this engine's (docs/83): the builder and the frame it works on, the constants it
pins, the pads, the ends of a block (lowering.ends), the way out to the interpreter.

An instruction that leaves (a guard that fails) goes to a block of its own, laid out cold, that puts the frame's
operand stack back - a machine number boxed on the way - and returns the runtime's deopt sentinel: the interpreter
goes on at the frame state's instruction (docs/22).

What is in the frame between two such points is whatever the last one left. Nothing looks: a typed instruction calls
nothing that can collect or run Python (allocating an int or a float is neither), and every instruction that can is
one of those that bring the frame up to date first.
"""
import ctypes
import dataclasses as dc
import sys
import types
import typing as ta

from ... import _rt
from ...bytecode.decoding import DecodedInstr
from ...bytecode.decoding import HandlerInfo
from ...cpy.builder import FrameFunctionBuilder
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
from ..ir.ops import Call
from ..ir.ops import CallGetter
from ..ir.ops import Close
from ..ir.ops import Const
from ..ir.ops import ConstBool
from ..ir.ops import ConstFloat
from ..ir.ops import ConstInt
from ..ir.ops import Dup
from ..ir.ops import FloatBinary
from ..ir.ops import FloatCompare
from ..ir.ops import Generic
from ..ir.ops import GetIter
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
from ..ir.ops import IterItem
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
from ..ir.ops import VirtualEmptyDict
from ..ir.ops import VirtualTuple
from ..ir.reps import Rep
from ..ir.states import CalleeFrame
from ..ir.states import FrameState
from ..ir.states import StackEntry
from ..ir.values import Phi
from ..ir.values import Value
from ..lifting.errors import HirUnsupportedError
from ..lifting.plans import SitePlans
from . import attributes as _attributes  # noqa: F401  (its rules)
from . import builtins as _builtins  # noqa: F401  (its rules)
from . import calls as _calls  # noqa: F401  (its rules)
from . import generic
from . import leaves as _leaves  # noqa: F401  (its rules)
from .ends import raise_varargs
from .ends import reraise
from .ends import send
from .ends import yield_value
from .entries import FOR_ITER_STUB
from .entries import layout as entry_layout
from .loops import Step
from .loops import for_iter
from .rules import RULES
from .rules import Emitter
from .sitewords import SiteWords


# paal_hir_finish_callee's `shape`: the bit that says the way out is not counted (CalleeFrame.quiet)
_QUIET = 1 << 62
# paal_hir_finish_pushed's `result` sentinel (push nothing) and `next_offsets` bit (push extra NULL after result)
_NO_RESULT = 1
_PUSH_NULL = 1 << 30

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

# the two bools, by address: a flag is made the one or the other by arithmetic
_PY_TRUE_ADDR = id(True)
_PY_FALSE_ADDR = id(False)

# sys._is_immortal (3.14): is the object immortal now - and so for good
_is_immortal: ta.Callable[[ta.Any], bool] = getattr(sys, '_is_immortal', lambda obj: False)

# the runtime's refill of a global cell's watched word, as a compile calls it (the thread stays attached)
_WATCH_REFILL = ctypes.PYFUNCTYPE(None, ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p)
_WATCHED_WORD = 3 * 8  # where in a global cell the watched word is (PaalGlobalCell.ref)

# the typed instructions that can leave to the interpreter through their frame state
_CAN_LEAVE = (
    UnboxInt, UnboxFloat, IntBinary, FloatBinary, GuardNoFrameObject, Release,
    GuardType, GuardUnshadowed, LoadField, GuardFunction, BoolOf, GuardIs, GuardGlobal,
)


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
    traceback: bool = True  # the frame enters the exception's traceback here (not where it is raised again as it came)
    # the faulting instruction a handler is given is where the frame's instruction pointer is - a RERAISE has just
    # put it back to where the exception was first raised - and not this instruction (docs/70)
    restored: bool = False


class _Leaving(ta.NamedTuple):
    label: str
    state: FrameState
    held: ta.Mapping[int, StackEntry]
    refill: _Refill | None = None


@dc.dataclass()
class _ActiveCallee:
    """A lazily materialized spliced callee frame chain active across a single call-out instruction."""

    state: FrameState
    chain: list[CalleeFrame]  # outermost (depth 1) to innermost
    ck_frame: MirValue
    ck_lp: MirValue
    ck_nlp: int
    made: list[MirValue]      # boxed machine numbers placed in caller's stack below base
    pops: int = 0             # lent inputs left on ck_frame to close & pop on cold finish
    raised_label: str | None = None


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
            site_plans: SitePlans | None = None,
            force_leave: int | None = None,
            force_side: int | None = None,
            direct_entries: bool = False,
    ) -> None:
        super().__init__()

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
        self._names: tuple[str, ...] = code.co_names
        # the function being made, and the frame it runs as: the two things its code is called with
        self._b = FrameFunctionBuilder(name)
        if notes is not None:
            self._b.fn.meta['comments'] = True  # (docs/47: bytecode notes and the graph's headings, in the asm)
        self._notes = notes
        self._header = header
        self._frame = self._b.param('frame')
        self._tstate = self._b.param('tstate')
        self._lp: Temp = Temp('lp')  # the frame's localsplus (lower())
        self._k = 0  # labels made
        # the breaker word's version at entry, for the checks after calls and on back-edges (lower())
        self._entry_ivers: Temp | None = None
        # a word where the runtime leaves what a SEND came back with (lower(), where the graph has one)
        self._send_home: Temp | None = None
        # the pair of globals and builtins dicts the code is compiled for, by address, where there is one
        # (docs/55): checked against the frame's at entry
        self._watch_dicts = site_plans.watch_dicts if site_plans is not None else None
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
        self._iter_home: Temp | None = None
        self._pads: dict[tuple[int, int, int, int, bool, bool], str] = {}
        self._pad_specs: list[_Pad] = []
        self._homes: dict[Phi, Temp] = {}
        self._held: _Held = {}
        self._active_callee: _ActiveCallee | None = None
        self._leaving: list[_Leaving] = []
        self._leave_labels: dict[tuple[int, tuple[tuple[int, int, bool], ...], _Refill | None], str] = {}

        # the cells the bodies spliced in read their globals through (GuardGlobal): one each, the runtime's own
        # memory - its dict watcher writes them - held with the compiled code; each filled now, so that the first
        # time through finds what the compile found
        guards = [
            op for block in graph.reachable() for op in block.ops if isinstance(op, (GuardGlobal, ReadGlobal))]
        self._body_cell: dict[GuardGlobal | ReadGlobal, int] = {}
        self.body_cells: GlobalCacheCells | None = None
        # the words its sites' caches are (Emitter.site_words): the compile's, kept with its code
        self.words = SiteWords()
        checked = self._watch_dicts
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
        return self._b.copy(self._h[name])

    def has_helper(self, name: str) -> bool:
        return name in self._h

    def fn(self, addr: int) -> Temp:
        return self._b.copy(addr)

    def address(self, name: str) -> int:
        return self._h[name]

    def set_sp(self, depth: int) -> None:
        if (ac := self._active_callee) is not None:
            self._b.store(
                self._b.add(ac.ck_lp, (ac.ck_nlp + depth) * 8),
                self._b.add(ac.ck_frame, _OBJ.frame_stackpointer_offset),
                ty=Ty.L,
            )
            return
        self._set_sp(depth)

    def const(self, obj: object) -> MirValue:
        return self._pinned(obj)

    def bool_ref(self, flag: MirValue) -> MirValue:
        return self._bool_ref(flag)

    @property
    def tstate(self) -> MirValue:
        return self._tstate

    @property
    def frame(self) -> MirValue:
        return self._active_callee.ck_frame if self._active_callee is not None else self._frame

    @property
    def entry_breaker(self) -> MirValue:
        return check.not_none(self._entry_ivers)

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
        if (ac := self._active_callee) is not None:
            return self._b.add(ac.ck_lp, (ac.ck_nlp + depth) * 8)
        return self._slot(self._nlp + depth)

    def local_slot(self, index: int) -> Temp:
        if (ac := self._active_callee) is not None:
            return self._b.add(ac.ck_lp, index * 8)
        return self._slot(index)

    @property
    def names(self) -> tuple[str, ...]:
        if (ac := self._active_callee) is not None:
            return ac.chain[-1].func.__code__.co_names
        return self._names

    @property
    def send_home(self) -> Temp:
        return check.not_none(self._send_home)

    @property
    def scratch(self) -> Temp:
        return check.not_none(self._scratch)

    def call_out(self, instr: DecodedInstr, state: FrameState, *, take: int = 0) -> None:
        if state.callee is None:
            self._sync(state)
            self._b.set_instr_ptr(instr.offset)
            return
        self._begin_callee_call_out(state, take=take)

    def call_out_aside(self, instr: DecodedInstr, state: FrameState) -> list[MirValue]:
        made = self._order_frame(state)
        self._b.set_instr_ptr(instr.offset)
        return made

    @property
    def meet(self) -> Temp:
        return check.not_none(self._default_home)

    def consumed(self, state: FrameState, inputs: int, *, popped: bool = False) -> None:
        if (ac := self._active_callee) is not None:
            if popped:
                ac.pops = inputs
            return
        depth = len(state.stack) - inputs
        self._forget_from(depth)
        if popped:
            self._set_sp(depth)

    def left(self, depth: int, value: Value, ref: MirValue) -> None:
        self._b.store(ref, self._slot(self._nlp + depth), ty=Ty.L)
        self._held[self._nlp + depth] = StackEntry(value, True)
        self._set_sp(depth + 1)

    def raised(
            self,
            instr: DecodedInstr,
            state: FrameState,
            *,
            taken: int = 0,
            traceback: bool = True,
            restored: bool = False,
    ) -> str:
        if (ac := self._active_callee) is not None:
            if ac.raised_label is None:
                ac.raised_label = self._cont(cold=True)
            return ac.raised_label
        # No handler around the instruction: the frame's exit (NULL returned; the runtime unwinds). Else a landing
        # pad that unwinds to the handler and goes into it - one for each handler, depth and faulting instruction,
        # emitted after every block (`lower`). The instruction matters only to a handler that is given it (`lasti`),
        # and not where it is read back from the frame (`restored`).
        h = instr.handler
        if h is None:
            return ERROR_LABEL if traceback else ERROR_RAW_LABEL
        depth = len(state.stack) - taken
        restored = restored and h.lasti
        key = (h.target, h.level, depth, instr.offset if h.lasti and not restored else -1, traceback, restored)
        label = self._pads.get(key)
        if label is None:
            label = self._pads[key] = self._cont(cold=True)
            self._pad_specs.append(_Pad(label, h, depth, instr.offset, traceback, restored))
        return label

    def land(self, landing: Landing, state: FrameState) -> None:
        self._land(landing, state)

    def oom(self) -> str:
        return self._out_of_memory()

    def emit_pure_callee_raised(self, instr: DecodedInstr, state: FrameState) -> None:
        b = self._b
        exc = check.not_none(b.call(self.helper('PyErr_GetRaisedException'), [], ty=Ty.L))
        self._begin_callee_call_out(state, aside=True, saved_exc=exc)
        ac = check.not_none(self._active_callee)
        self._active_callee = None
        outermost = ac.chain[0]
        b.call(self.helper('PyErr_SetRaisedException'), [(Ty.L, exc)], ty=None)
        offsets = self._write_next_offsets(ac.chain)
        self._prepare_pushed_finish(state, ac.ck_frame)
        res_exc = check.not_none(b.call(
            self.helper('paal_hir_finish_pushed'),
            [
                (Ty.L, self._tstate),
                (Ty.L, self._frame),
                (Ty.L, ac.ck_frame),
                (Ty.L, MirConst(0)),
                (Ty.W, MirConst(0)),
                (Ty.L, offsets),
                (Ty.W, MirConst(0)),
            ],
            ty=Ty.L,
        ))
        self._emit_resumed_exit(state, outermost, res_exc, ac.made, dropped=True)

    def callee_periodic(self, instr: DecodedInstr, state: FrameState, cont: str) -> None:
        b = self._b
        self._begin_callee_call_out(state, aside=True)
        ac = check.not_none(self._active_callee)
        self._active_callee = None
        outermost = ac.chain[0]
        went = check.not_none(b.call(
            self.helper('paal_check_periodic'), [(Ty.L, self._tstate), (Ty.L, ac.ck_frame)], ty=Ty.L))
        checked, raised_lbl, hand_over, go_on = (
            self._cont(cold=True), self._cont(cold=True), self._cont(cold=True), self._cont(cold=True))
        b.jnz_nonnull(went, checked, raised_lbl)
        b.block(raised_lbl, cold=True)
        offsets_r = self._write_next_offsets(ac.chain)
        self._prepare_pushed_finish(state, ac.ck_frame)
        res_exc = check.not_none(b.call(
            self.helper('paal_hir_finish_pushed'),
            [
                (Ty.L, self._tstate),
                (Ty.L, self._frame),
                (Ty.L, ac.ck_frame),
                (Ty.L, MirConst(0)),
                (Ty.W, MirConst(0)),
                (Ty.L, offsets_r),
                (Ty.W, MirConst(0)),
            ],
            ty=Ty.L,
        ))
        self._emit_resumed_exit(state, outermost, res_exc, ac.made, dropped=True)
        b.block(checked, cold=True)
        b.jnz(b.cmp('ceql', went, 2, ty=Ty.W), hand_over, go_on)
        b.block(go_on, cold=True)
        back_lbl = self._cont(cold=True)
        if self.sides == self._force_side:
            b.jmp(hand_over)
        else:
            left = check.not_none(b.call(
                self.helper('paal_hir_leave_callee'),
                [
                    (Ty.L, self._tstate),
                    (Ty.L, self._frame),
                    (Ty.L, ac.ck_frame),
                    (Ty.L, self.entry_breaker),
                    (Ty.W, MirConst(0 if self._graph.observed else 2)),
                ],
                ty=Ty.W,
            ))
            b.jnz(left, hand_over, back_lbl)
        self.sides += 1
        b.block(back_lbl, cold=True)
        for form in ac.made:
            b.sr_close(form)
        b.jmp(cont)
        b.block(hand_over, cold=True)
        offsets = self._write_next_offsets(ac.chain, leaf_offset=instr.resume_offset)
        self._prepare_pushed_finish(state, ac.ck_frame)
        res_cold = check.not_none(b.call(
            self.helper('paal_hir_finish_pushed'),
            [
                (Ty.L, self._tstate),
                (Ty.L, self._frame),
                (Ty.L, ac.ck_frame),
                (Ty.L, MirConst(_NO_RESULT)),
                (Ty.W, MirConst(0)),
                (Ty.L, offsets),
                (Ty.W, MirConst(0)),
            ],
            ty=Ty.L,
        ))
        self._emit_resumed_exit(state, outermost, res_cold, ac.made, dropped=True)

    def _emit_pad(self, pad: _Pad) -> None:
        # A landing pad: what the interpreter's unwinder does for an instruction that raised under a handler. The
        # frame enters the traceback (ceval's `error:` - not for an exception raised again as it came); the
        # exception is taken first, so that nothing the unwinding gives up can lose it; the stack is unwound to the
        # handler's level, each slot emptied and given up (one may be empty already); the faulting instruction is
        # pushed where the handler is given it, then the exception; and the handler - a block of the graph,
        # entered from the frame - is gone to.
        b = self._b
        h = pad.handler
        b.heading('hir (handler)', here=False)
        b.block(pad.label, cold=True)
        if pad.traceback:
            self._traceback_here()
        exc = check.not_none(b.call(
            self.helper('PyErr_GetRaisedException'), [(Ty.L, self._tstate)], ty=Ty.L))
        above = pad.depth - h.level
        if above > 0:
            b.call(
                self.helper('paal_close_slots'),
                [(Ty.L, self._slot(self._nlp + h.level)), (Ty.L, MirConst(above))], ty=None)
        slot = h.level
        if h.lasti and pad.restored:
            # The unwinder pushes where the frame's instruction pointer is. For an error that is the faulting
            # instruction (below). For a RERAISE with an oparg it is the `lasti` that instruction has just put
            # back - the original fault, carried from each cleanup handler to the one around it - and not the
            # RERAISE's own place (docs/70): a constant here left the frame, after the outer handler's RERAISE,
            # pointing into the inner cleanup, and `tb_frame.f_lineno` said so.
            ip = b.load(b.add(self._frame, _OBJ.frame_instr_ptr_offset), ty=Ty.L)
            index = b.div(b.sub(ip, b.bytecode), _OBJ.codeunit_size)
            b.store(
                b.add(b.mul(index, _OBJ.stackref_int_scale), _OBJ.stackref_int_tag),
                self._slot(self._nlp + slot), ty=Ty.L)
            slot += 1
        elif h.lasti:
            # (as the unwinder pushes it - the tagged int of the instruction's index - so that a frame the
            # interpreter takes over inside the handler has the stack it expects, docs/41)
            b.store(MirConst(_OBJ.tag_int(pad.offset // _OBJ.codeunit_size)), self._slot(self._nlp + slot), ty=Ty.L)
            slot += 1
        b.store(b.sr_steal(exc), self._slot(self._nlp + slot), ty=Ty.L)
        self._set_sp(slot + 1)
        b.jmp(f'bb{h.target}')

    # small things

    def _label(self, block: Block) -> str:
        return f'h{block.number}'

    def _cont(self, *, cold: bool = False) -> str:
        # a label for where an instruction's code goes on; `cold` lays its block out after the hot ones (docs/54) -
        # as is any made while a cold block is being emitted (the branches of a path already out of line)
        self._k += 1
        label = f'k{self._k}'
        if cold or self._b.cur_cold:
            self._b.mark_cold(label)
        return label

    def _slot(self, index: int) -> Temp:
        """The address of the frame's slot `index` - a local's, or one of the operand stack's above them."""

        return self._b.add(self._lp, index * 8)

    def _set_sp(self, depth: int) -> None:
        """The frame's stack pointer: its operand stack is `depth` entries, as far as anything looking can tell."""

        self._b.set_stacktop(self._nlp + depth)

    def _pinned(self, obj: ta.Any) -> MirValue:
        # an object the code names by address - a constant of the code's, a singleton - as a tagged stack reference,
        # declared immortal when it is: this build interns and immortalizes every constant but a nested code
        # object, and what is immortal needs no reference taken where it is returned or stored (docs/56)
        return self._b.sr_pinned(id(obj), immortal=_is_immortal(obj))

    def _note(self, instr: DecodedInstr) -> None:
        # a bytecode instruction's comment, when comments are on (docs/47)
        if self._notes is not None:
            self._b.comment(self._notes.get(instr.offset, f'{instr.offset} {instr.opinfo.name}'))

    def _hand_over(self, instr: DecodedInstr) -> None:
        """
        The whole frame given to the interpreter at `instr`'s boundary, where it is in order as it stands - its
        locals and operand stack in their slots: the stack pointer at the instruction's depth, the instruction
        pointer at it (past nothing: an EXTENDED_ARG before it is read again, docs/43), and the sentinel returned
        that whoever entered this code takes the frame over on.
        """

        self._set_sp(instr.stack_depth)
        self._b.set_instr_ptr(instr.resume_offset)
        self._b.ret(DEOPT_SENTINEL)

    def _traceback_here(self) -> None:
        self._b.call(self.helper('paal_traceback_here'), [(Ty.L, self._tstate), (Ty.L, self._frame)], ty=None)

    def _float_binary(self, op: str, left: MirValue, right: MirValue, miss: str) -> MirValue:
        # One float operation on two doubles, exactly as float's own slot computes it (docs/48). Division misses on
        # a zero divisor (+0.0 or -0.0, as float_div tests it) so that the interpreter raises; power is float_pow's
        # plain case (paal_float_pow), NaN meaning another case or an overflow. A miss goes to `miss`, nothing taken.
        b = self._b
        if op in ('add', 'sub', 'mul'):
            return {'add': b.add, 'sub': b.sub, 'mul': b.mul}[op](left, right, ty=Ty.D)
        ok = self._cont()
        if op == 'div':
            # nonzero: any bit but the sign set (a 0.0 constant would be a relocation into a data section)
            magnitude = b.and_(b.bits(right), 0x7FFF_FFFF_FFFF_FFFF)
            b.jnz(b.cmp('cnel', magnitude, 0, ty=Ty.W), ok, miss)
            b.block(ok)
            return b.div(left, right, ty=Ty.D)
        check.state(op == 'pow', op)
        res = check.not_none(b.call(self.helper('paal_float_pow'), [(Ty.D, left), (Ty.D, right)], ty=Ty.D))
        b.jnz(b.cmp('cod', res, res, ty=Ty.W), ok, miss)  # (ordered: not NaN)
        b.block(ok)
        return res

    def _fn(self, name: str) -> Temp:
        return self._b.copy(self._h[name])

    def _val(self, v: Value) -> MirValue:
        return self._t[v]

    def _obj(self, v: Value) -> MirValue:
        """The object a stack reference refers to (its tag masked off)."""

        return self._b.sr_as_obj_borrow(self._val(v))

    def site_words(self, count: int = 1, initial: int = 0) -> int:
        return self.words.words(count, initial)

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
        # True or False for a flag, as an immortal tagged stack reference: the flag made a clean 0 or 1, and the
        # singleton's address picked by arithmetic (false + flag * (true - false)) - no branch, no call
        b = self._b
        norm = b.cmp('cnew', flag, 0, ty=Ty.L)
        addr = b.add(_PY_FALSE_ADDR, b.mul(norm, _PY_TRUE_ADDR - _PY_FALSE_ADDR))
        return b.or_(addr, _OBJ.stackref_tag_deferred)

    def _materialize_virtual(self, v: VirtualTuple | VirtualEmptyDict) -> MirValue:
        b = self._b
        if isinstance(v, VirtualEmptyDict):
            made = check.not_none(b.call(self.helper('PyDict_New'), [], ty=Ty.L))
            ok = self._cont()
            b.jnz_nonnull(made, ok, self._out_of_memory())
            b.block(ok)
            return b.sr_steal(made)
        n = len(v.args)
        if n == 0:
            return self._pinned(())
        scratch = self.scratch
        for i, a in enumerate(v.args):
            sr: MirValue
            if a.rep in (Rep.INT, Rep.FLOAT):
                sr = b.sr_steal(self._box(self._val(a), a.rep))
            elif a.rep is Rep.BOOL:
                sr = self._bool_ref(self._val(a))
            elif isinstance(a, (Const, Null, BoxBool)):
                sr = self._val(a)
            else:
                sr = b.sr_borrow(self._val(a))
            b.store(sr, b.add(scratch, 8 * i), ty=Ty.L)
        made = check.not_none(b.call(
            self.helper('paal_make_tuple_steal'), [(Ty.L, scratch), (Ty.L, MirConst(n))], ty=Ty.L))
        ok = self._cont()
        b.jnz_nonnull(made, ok, self._out_of_memory())
        b.block(ok)
        return b.sr_steal(made)

    def _frame_form(self, entry: StackEntry, objects: ta.Mapping[int, MirValue] | None = None) -> MirValue:
        """
        A stack entry as its frame slot holds it: an owned reference as it is, a borrowed one tagged. `objects`: the
        references pending locals have just been given, for an entry that is a borrow of one.
        """

        v = entry.value
        if entry.local is not None:
            return self._b.sr_borrow(check.not_none(objects)[entry.local])
        if isinstance(v, (VirtualTuple, VirtualEmptyDict)):
            return self._materialize_virtual(v)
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
        self._set_sp(len(state.stack))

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
        self._set_sp(len(state.stack))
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
            self.helper('paal_exc_info_value'), [(Ty.L, self._tstate)], ty=Ty.L))
        b.store(b.sr_steal(handled), self._slot(self._nlp + slot), ty=Ty.L)
        b.store(self._pinned(None), self._slot(self._nlp + slot + 1), ty=Ty.L)
        self._set_sp(slot + 2)
        b.jmp(self._label(landing.entry))

    def _materialize(self, index: int, raw: MirValue, rep: Rep, live: MirValue | None = None) -> MirValue:
        """
        Pending local `index` gets its object (see MaterializeLocal): the reference its slot ends up holding.
        `live`: the flag that says whether the number is the local's value at all - nothing is done where it is not.
        """

        # The runtime's (helpers.cc: the slot's own object where it is this number already, else a new one in its
        # place): one call here, at every way out of the code for every local so held.
        b = self._b
        addr = self._slot(index)
        done = self._cont()
        if live is not None:
            is_live = self._cont()
            b.jnz(live, is_live, done)
            b.block(is_live)
        if rep is Rep.INT:
            b.call(self.helper('paal_local_int'), [(Ty.L, addr), (Ty.L, raw)], ty=None)
        else:
            b.call(self.helper('paal_local_float'), [(Ty.L, addr), (Ty.D, raw)], ty=None)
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

        if isinstance(v, (VirtualTuple, VirtualEmptyDict)):
            return self._materialize_virtual(v)
        if v.rep is Rep.INT or v.rep is Rep.FLOAT:
            return self._b.sr_steal(self._box(self._val(v), v.rep))
        if v.rep is Rep.BOOL:
            return self._bool_ref(self._val(v))
        if isinstance(v, Null):
            return self._b.sr_null()
        return self._b.sr_new(self._obj(v))

    def _push_form(self, v: Value) -> tuple[MirValue, MirValue | None]:
        """A stackref to pass in `values[]` to `paal_hir_push_callee`, plus a temporary boxed ref to close after."""

        if isinstance(v, (VirtualTuple, VirtualEmptyDict)):
            ref = self._materialize_virtual(v)
            return ref, ref
        if v.rep is Rep.INT or v.rep is Rep.FLOAT:
            ref = self._b.sr_steal(self._box(self._val(v), v.rep))
            return ref, ref
        if v.rep is Rep.BOOL:
            return self._bool_ref(self._val(v)), None
        if isinstance(v, Null):
            return self._b.sr_null(), None
        return self._val(v), None

    def _push_callee_frame(self, prev: MirValue, cf: CalleeFrame, offset: int, *, take: int = 0) -> MirValue:
        b = self._b
        home = check.not_none(self._callee_home)
        temps: list[MirValue] = []
        at = 0
        for v in cf.locals:
            if v is None:
                b.store(b.sr_null(), b.add(home, 8 * at), ty=Ty.L)
            else:
                ref, tmp = self._push_form(v)
                b.store(ref, b.add(home, 8 * at), ty=Ty.L)
                if tmp is not None:
                    temps.append(tmp)
            at += 1
        for entry in cf.stack:
            ref, tmp = self._push_form(entry.value)
            b.store(ref, b.add(home, 8 * at), ty=Ty.L)
            if tmp is not None:
                temps.append(tmp)
            at += 1
        shape = len(cf.locals) | (len(cf.stack) << 16) | (offset << 32) | (take << 56)
        pushed = check.not_none(b.call(
            self.helper('paal_hir_push_callee'),
            [
                (Ty.L, self._tstate),
                (Ty.L, prev),
                (Ty.L, b.copy(id(cf.func))),
                (Ty.L, home),
                (Ty.L, MirConst(shape)),
            ],
            ty=Ty.L,
        ))
        for tmp in temps:
            b.sr_close(tmp)
        return pushed

    def _write_next_offsets(
            self,
            chain: ta.Sequence[CalleeFrame],
            *,
            leaf_start: bool = False,
            leaf_offset: int | None = None,
    ) -> MirValue:
        b = self._b
        home = check.not_none(self._callee_home)
        for level, cf in enumerate(reversed(chain)):
            if level == 0 and leaf_start:
                raw = -1
            elif level == 0 and leaf_offset is not None:
                raw = leaf_offset
            elif cf.next_offset >= 0:
                raw = cf.next_offset | (_PUSH_NULL if cf.push_null else 0)
            else:
                raw = -1
            b.store(MirConst(raw), b.add(home, 8 * level), ty=Ty.L)
        return home

    def _prepare_pushed_finish(self, state: FrameState, ck_frame: MirValue) -> None:
        b = self._b
        outermost = check.not_none(state.callee).chain()[0]
        ctor_inst = outermost.ctor_inst
        b.call(self.helper('paal_hir_own_pushed'), [(Ty.L, self._frame), (Ty.L, ck_frame)], ty=None)
        for v in state.drops:
            if v is not ctor_inst:
                b.sr_xclose(self._val(v))

    def _emit_resumed_exit(
            self,
            state: FrameState,
            outermost: CalleeFrame,
            result: MirValue,
            made: ta.Sequence[MirValue],
            *,
            dropped: bool = False,
    ) -> None:
        b = self._b
        call = state.instr
        window = outermost.window
        base = len(state.stack) - window
        ctor_inst = outermost.ctor_inst
        if not dropped:
            for v in state.drops:
                b.sr_xclose(self._val(v))
        returned, raised = self._cont(cold=True), self._cont(cold=True)
        b.jnz_nonnull(result, returned, raised)
        b.block(raised, cold=True)
        if dropped and ctor_inst is not None:
            b.sr_xclose(self._val(ctor_inst))
        for entry in state.stack[base:]:
            v = entry.value
            if entry.owned and v.rep is Rep.REF and not isinstance(
                    v, (Const, Null, BoxBool, VirtualTuple, VirtualEmptyDict)):
                b.sr_xclose(self._val(v))
        b.jmp(self.raised(call, state, taken=window))
        b.block(returned, cold=True)
        for form in made:
            b.sr_close(form)  # (the stack's machine numbers stay machine numbers, where the code goes on)
        if dropped and ctor_inst is not None:
            # `__init__` finished in the interpreter and returned None: drop None and hand back the allocated instance.
            b.sr_close(b.sr_steal(result))
            result = b.sr_as_obj_steal(self._val(ctor_inst))
        b.store(result, check.not_none(self._resumed_home), ty=Ty.L)
        b.jmp(self._label(outermost.resumed))

    def _begin_callee_call_out(
            self,
            state: FrameState,
            *,
            take: int = 0,
            aside: bool = False,
            saved_exc: MirValue | None = None,
    ) -> None:
        b = self._b
        chain = check.not_none(state.callee).chain()
        outermost = chain[0]
        base = len(state.stack) - outermost.window
        objects = self._flush(state)
        made: list[MirValue] = []
        for depth, entry in enumerate(state.stack[:base]):
            if self._held.get(self._nlp + depth) != entry:
                form = self._frame_form(entry, objects)
                b.store(form, self._slot(self._nlp + depth), ty=Ty.L)
                if entry.local is None and (
                        entry.value.rep in (Rep.INT, Rep.FLOAT) or
                        isinstance(entry.value, (VirtualTuple, VirtualEmptyDict))
                ):
                    made.append(form)
        if not aside:
            self._forget_from(base)
        self._set_sp(base)
        b.set_instr_ptr(state.instr.offset)
        prev: MirValue = self._frame
        for idx, cf in enumerate(chain):
            cf_take = take if idx == len(chain) - 1 else 0
            pushed = self._push_callee_frame(prev, cf, cf.instr.offset, take=cf_take)
            ok, fail = self._cont(), self._cont(cold=True)
            b.jnz_nonnull(pushed, ok, fail)
            b.block(fail, cold=True)
            if saved_exc is not None:
                b.sr_xclose(b.sr_steal(saved_exc))
            if idx == 0:
                self._emit_resumed_exit(state, outermost, MirConst(0), made)
            else:
                offsets = self._write_next_offsets(chain[:idx])
                self._prepare_pushed_finish(state, prev)
                unwound = check.not_none(b.call(
                    self.helper('paal_hir_finish_pushed'),
                    [
                        (Ty.L, self._tstate),
                        (Ty.L, self._frame),
                        (Ty.L, prev),
                        (Ty.L, MirConst(0)),
                        (Ty.W, MirConst(0)),
                        (Ty.L, offsets),
                        (Ty.W, MirConst(0)),
                    ],
                    ty=Ty.L,
                ))
                self._emit_resumed_exit(state, outermost, unwound, made, dropped=True)
            b.block(ok)
            prev = pushed
        ck_lp = b.add(prev, _OBJ.frame_localsplus_offset)
        ck_nlp = ta.cast(int, _rt.get_code_info(chain[-1].func.__code__)['nlocalsplus'])
        self._active_callee = _ActiveCallee(
            state=state,
            chain=chain,
            ck_frame=prev,
            ck_lp=ck_lp,
            ck_nlp=ck_nlp,
            made=made,
        )

    def _end_callee_call_out(self, op: Op, out: MirValue | None) -> None:
        ac = check.not_none(self._active_callee)
        self._active_callee = None
        b = self._b
        state = ac.state
        chain = ac.chain
        outermost = chain[0]
        check_breaker = 1 if isinstance(op, (Call, CallGetter)) else 0
        flags = check_breaker | (0 if self._graph.observed else 2)
        cont = self._cont()
        cold = self._cont(cold=True)
        if self.sides == self._force_side:
            b.jmp(cold)
        else:
            left = check.not_none(b.call(
                self.helper('paal_hir_leave_callee'),
                [
                    (Ty.L, self._tstate),
                    (Ty.L, self._frame),
                    (Ty.L, ac.ck_frame),
                    (Ty.L, self.entry_breaker),
                    (Ty.W, MirConst(flags)),
                ],
                ty=Ty.W,
            ))
            b.jnz(left, cold, cont)
        self.sides += 1

        finished = self._cont(cold=True)
        b.block(cold, cold=True)
        offsets = self._write_next_offsets(chain)
        res_arg: MirValue
        if op.rep is None:
            res_arg = MirConst(_NO_RESULT)
        elif op.rep is Rep.BOOL:
            res_arg = b.sr_as_obj_steal(self._bool_ref(check.not_none(out)))
        else:
            res_arg = b.sr_as_obj_steal(check.not_none(out))
        self._prepare_pushed_finish(state, ac.ck_frame)
        res_cold = check.not_none(b.call(
            self.helper('paal_hir_finish_pushed'),
            [
                (Ty.L, self._tstate),
                (Ty.L, self._frame),
                (Ty.L, ac.ck_frame),
                (Ty.L, res_arg),
                (Ty.W, MirConst(ac.pops)),
                (Ty.L, offsets),
                (Ty.W, MirConst(check_breaker)),
            ],
            ty=Ty.L,
        ))
        b.store(res_cold, check.not_none(self._resumed_home), ty=Ty.L)
        b.jmp(finished)

        if ac.raised_label is not None:
            b.block(ac.raised_label, cold=True)
            offsets_r = self._write_next_offsets(chain)
            self._prepare_pushed_finish(state, ac.ck_frame)
            res_exc = check.not_none(b.call(
                self.helper('paal_hir_finish_pushed'),
                [
                    (Ty.L, self._tstate),
                    (Ty.L, self._frame),
                    (Ty.L, ac.ck_frame),
                    (Ty.L, MirConst(0)),
                    (Ty.W, MirConst(0)),
                    (Ty.L, offsets_r),
                    (Ty.W, MirConst(0)),
                ],
                ty=Ty.L,
            ))
            b.store(res_exc, check.not_none(self._resumed_home), ty=Ty.L)
            b.jmp(finished)

        b.block(finished, cold=True)
        final_res = b.load(check.not_none(self._resumed_home), ty=Ty.L)
        self._emit_resumed_exit(state, outermost, final_res, ac.made, dropped=True)

        b.block(cont)
        for form in ac.made:
            b.sr_close(form)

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
        chain = callee.chain()
        outermost = chain[0]
        call = state.instr
        window = outermost.window
        base = len(state.stack) - window
        b.heading('hir (way out)', here=False)
        b.block(leaving.label, cold=True)
        objects = self._flush(state)
        made: list[MirValue] = []  # the objects made of the stack's machine numbers, for as long as the callee runs
        for depth, entry in enumerate(state.stack[:base]):
            if leaving.held.get(self._nlp + depth) != entry:
                form = self._frame_form(entry, objects)
                b.store(form, self._slot(self._nlp + depth), ty=Ty.L)
                if entry.local is None and (
                        entry.value.rep in (Rep.INT, Rep.FLOAT) or
                        isinstance(entry.value, (VirtualTuple, VirtualEmptyDict))
                ):
                    made.append(form)
        b.set_instr_ptr(call.offset)
        if (refill := leaving.refill) is not None:
            self._set_sp(base)
            b.call(
                b.copy(self._h['paal_global_watch_refill_in']),
                [(Ty.L, b.copy(refill.globals_addr)), (Ty.L, b.copy(refill.builtins_addr)),
                 (Ty.L, MirConst(refill.name_addr)), (Ty.L, MirConst(refill.cell))],
                ty=None)
        tstate, frame = self._tstate, self._frame
        if not callee.done:
            # Nothing the body did can be seen: the call is made after all, by the runtime's own call - the callee's
            # code runs it from its start. The window it takes is one made for it (the caller's own references to
            # the callable and the arguments are given up where every way out of the body gives them up).
            made_window = [self._own(entry.value) for entry in state.stack[base:]]
            for at, ref in enumerate(made_window):
                b.store(ref, self._slot(self._nlp + base + at), ty=Ty.L)
            self._set_sp(len(state.stack))
            if not outermost.quiet:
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
            elif call.opinfo.name == 'CALL_KW':
                result = check.not_none(b.call(
                    self.helper('paal_call_kw_py'),
                    [(Ty.L, tstate), (Ty.L, frame), (Ty.L, self._slot(self._nlp + base)),
                     (Ty.W, MirConst(call.oparg))],
                    ty=Ty.L,
                ))
            elif call.opinfo.name == 'CALL_FUNCTION_EX':
                result = check.not_none(b.call(
                    self.helper('paal_call_function_ex'),
                    [(Ty.L, tstate), (Ty.L, frame), (Ty.L, self._slot(self._nlp + base))],
                    ty=Ty.L,
                ))
                b.call(
                    self.helper('paal_close_slots'),
                    [(Ty.L, self._slot(self._nlp + base)), (Ty.L, MirConst(window))],
                    ty=None,
                )
                self._set_sp(base)
            else:
                # ... or, the body being a property's getter, the getter called after all: its frame pushed with
                # the owner moved in, through its code's runtime state (CPython's LOAD_ATTR_PROPERTY, as the
                # built-in tier calls a getter it does not splice: docs/55) - the guards this code has made are
                # the read's. Where that code has no state to be entered through, the interpreter's own attribute
                # read of the owner, lent to it: the reference made for it given up after, its slot emptied first.
                check.state(call.opinfo.name == 'LOAD_ATTR' and window == 1)
                entered_through = _rt.code_state_addr(outermost.func.__code__)
                if entered_through:
                    result = check.not_none(b.call(
                        self.helper('paal_call_getter'),
                        [(Ty.L, tstate), (Ty.L, frame), (Ty.L, self._slot(self._nlp + base)),
                         (Ty.L, b.copy(id(outermost.func))), (Ty.L, b.copy(entered_through))],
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
                    self._set_sp(base)
                    b.sr_close(made_window[0])
            self._emit_resumed_exit(state, outermost, result, made)
        else:
            self._set_sp(base)
            if not outermost.quiet:
                b.call(self.helper('paal_hir_note_resume'), [(Ty.L, tstate), (Ty.L, frame)], ty=None)
            prev: MirValue = frame
            for idx, cf in enumerate(chain):
                off = cf.instr.resume_offset if idx == len(chain) - 1 else cf.instr.offset
                pushed = self._push_callee_frame(prev, cf, off)
                ok, fail = self._cont(cold=True), self._cont(cold=True)
                b.jnz_nonnull(pushed, ok, fail)
                b.block(fail, cold=True)
                if idx == 0:
                    self._emit_resumed_exit(state, outermost, MirConst(0), made)
                else:
                    offsets = self._write_next_offsets(chain[:idx])
                    unwound = check.not_none(b.call(
                        self.helper('paal_hir_finish_pushed'),
                        [
                            (Ty.L, tstate),
                            (Ty.L, frame),
                            (Ty.L, prev),
                            (Ty.L, MirConst(0)),
                            (Ty.W, MirConst(0)),
                            (Ty.L, offsets),
                            (Ty.W, MirConst(0)),
                        ],
                        ty=Ty.L,
                    ))
                    self._emit_resumed_exit(state, outermost, unwound, made)
                b.block(ok, cold=True)
                prev = pushed
            offsets = self._write_next_offsets(chain, leaf_start=True)
            self._prepare_pushed_finish(state, prev)
            result = check.not_none(b.call(
                self.helper('paal_hir_finish_pushed'),
                [
                    (Ty.L, tstate),
                    (Ty.L, frame),
                    (Ty.L, prev),
                    (Ty.L, MirConst(_NO_RESULT)),
                    (Ty.W, MirConst(0)),
                    (Ty.L, offsets),
                    (Ty.W, MirConst(0)),
                ],
                ty=Ty.L,
            ))
            self._emit_resumed_exit(state, outermost, result, made, dropped=True)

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
        self._set_sp(len(state.stack))
        self._b.set_instr_ptr(state.instr.resume_offset)
        if (refill := leaving.refill) is not None:
            # (with the frame in order: the refill takes the dicts' locks, and may wait for them. It runs no Python,
            # and it is throttled: a name that cannot be watched costs a countdown, not a lookup, each time)
            self._b.call(
                self._b.copy(self._h['paal_global_watch_refill_in']),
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
            out = self._pinned(op.obj)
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
            out = self._float_binary(op.op, self._val(op.args[0]), self._val(op.args[1]), miss)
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
                self._must(b.cmp(
                    'ceql', b.load(b.copy(func_at + _OBJ.function_kwdefaults_offset), ty=Ty.L),
                    id(op.kwdefaults) if op.kwdefaults is not None else 0, ty=Ty.W), state)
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
        elif isinstance(op, Resumed):
            out = b.sr_steal(b.load(check.not_none(self._resumed_home), ty=Ty.L))
            if op.observed:
                self.left(op.depth, op, out)
        elif isinstance(op, GetIter):
            it = check.not_none(b.call(self.helper('PyObject_GetIter'), [(Ty.L, self._obj(op.args[0]))], ty=Ty.L))
            ok = self._cont()
            b.jnz_nonnull(it, ok, self._out_of_memory())
            b.block(ok)
            out = b.sr_steal(it)
        elif isinstance(op, IterItem):
            out = b.load(check.not_none(self._iter_home), ty=Ty.L)
        elif isinstance(op, GuardNoFrameObject):
            frame_obj = b.load(b.add(b.frame, _OBJ.frame_frame_obj_offset), ty=Ty.L)
            none = self._cont()
            b.jnz_nonnull(frame_obj, self._leave(check.not_none(op.state)), none)
            b.block(none)
        elif isinstance(op, (VirtualTuple, VirtualEmptyDict)):
            return
        elif isinstance(op, Generic):
            out = self._generic(op)
        elif (rule := RULES.get(type(op))) is not None:
            out = rule(self, op)
        else:
            raise TypeError(op)
        if self._active_callee is not None:
            self._end_callee_call_out(op, out)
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
        self._set_sp(len(state.stack))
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
        state = check.not_none(op.state)
        miss = self._leave(
            state, _Refill(id(op.globals), id(op.builtins), id(op.global_name), cell))
        read, filled, deferred, other, still, immortal, counted, taken, done = (self._cont() for _ in range(9))
        empty = self._cont(cold=True) if state.callee is None else miss
        b.jmp(read)
        b.block(read)
        word = b.load(b.copy(cell + _WATCHED_WORD), ty=Ty.L)
        b.jnz(b.cmp('cnel', word, 0, ty=Ty.W), filled, empty)
        if state.callee is None:
            # The word empty: the name was rebound since it filled (a global the program keeps assigning empties it each
            # time). Filled again here - a call that runs no Python, but may wait for a dict's lock: the frame's stack
            # in its slots first - and read again; a name the watcher will not take stays empty, and that is a leave.
            b.block(empty, cold=True)
            made = self._order_frame(state)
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
        if state.callee is not None:
            self._release_in_body(op, leave=leave)
            return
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
        self._set_sp(len(state.stack))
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

    def _release_in_body(self, op: Release, *, leave: bool) -> None:
        b = self._b
        state = check.not_none(op.state)
        ref = self._val(op.args[0])
        slow = self._cont(cold=True)
        cont = self._cont()
        if leave or self.sides == self._force_side:
            b.jmp(slow)
        else:
            b.jnz(b.sr_close_fast(ref), slow, cont)
        self.sides += 1

        b.block(slow, cold=True)
        self._begin_callee_call_out(state, aside=True)
        ac = check.not_none(self._active_callee)
        self._active_callee = None
        outermost = ac.chain[0]
        b.sr_xclose(ref)
        left_lbl, back_lbl = self._cont(cold=True), self._cont(cold=True)
        if leave:
            b.jmp(left_lbl)
        else:
            went = check.not_none(b.call(
                self.helper('paal_hir_leave_callee'),
                [
                    (Ty.L, self._tstate),
                    (Ty.L, self._frame),
                    (Ty.L, ac.ck_frame),
                    (Ty.L, self.entry_breaker),
                    (Ty.W, MirConst(0 if self._graph.observed else 2)),
                ],
                ty=Ty.W,
            ))
            b.jnz(went, left_lbl, back_lbl)
        b.block(left_lbl, cold=True)
        for other in op.args[1:]:
            b.sr_xclose(self._val(other))
        offsets = self._write_next_offsets(ac.chain)
        self._prepare_pushed_finish(state, ac.ck_frame)
        res_cold = check.not_none(b.call(
            self.helper('paal_hir_finish_pushed'),
            [
                (Ty.L, self._tstate),
                (Ty.L, self._frame),
                (Ty.L, ac.ck_frame),
                (Ty.L, MirConst(_NO_RESULT)),
                (Ty.W, MirConst(0)),
                (Ty.L, offsets),
                (Ty.W, MirConst(0)),
            ],
            ty=Ty.L,
        ))
        self._emit_resumed_exit(state, outermost, res_cold, ac.made, dropped=True)
        b.block(back_lbl, cold=True)
        for form in ac.made:
            b.sr_close(form)
        b.jmp(cont)
        b.block(cont)

    def _for_iter_callee(self, term: ForIter) -> None:
        b = self._b
        state = term.state
        callee = check.not_none(state.callee)
        iter_val = self._val(callee.stack[-1].value)
        iter_home = check.not_none(self._iter_home)
        exhausted, body = self._label(term.exhausted), self._label(term.body)

        def callee_generic(iter_ref: MirValue) -> None:
            self._begin_callee_call_out(state, aside=True)
            ac = check.not_none(self._active_callee)
            self._active_callee = None
            outermost = ac.chain[0]
            helper = FOR_ITER_STUB if term.kind == 'generator' and self.has_helper(FOR_ITER_STUB) else 'paal_for_iter'
            next_o = check.not_none(b.call(self.helper(helper), [(Ty.L, self._tstate), (Ty.L, iter_ref)], ty=Ty.L))
            got, no_next = self._cont(), self._cont()
            b.jnz_nonnull(next_o, got, no_next)

            b.block(got)
            b.store(b.sr_steal(next_o), iter_home, ty=Ty.L)
            got_cold, got_back = self._cont(cold=True), self._cont()
            if self.sides == self._force_side:
                b.jmp(got_cold)
            else:
                went = check.not_none(b.call(
                    self.helper('paal_hir_leave_callee'),
                    [
                        (Ty.L, self._tstate),
                        (Ty.L, self._frame),
                        (Ty.L, ac.ck_frame),
                        (Ty.L, self.entry_breaker),
                        (Ty.W, MirConst(0 if self._graph.observed else 2)),
                    ],
                    ty=Ty.W,
                ))
                b.jnz(went, got_cold, got_back)
            self.sides += 1
            b.block(got_cold, cold=True)
            offsets_b = self._write_next_offsets(ac.chain, leaf_offset=term.body_at.resume_offset)
            self._prepare_pushed_finish(state, ac.ck_frame)
            res_b = check.not_none(b.call(
                self.helper('paal_hir_finish_pushed'),
                [
                    (Ty.L, self._tstate),
                    (Ty.L, self._frame),
                    (Ty.L, ac.ck_frame),
                    (Ty.L, next_o),
                    (Ty.W, MirConst(0)),
                    (Ty.L, offsets_b),
                    (Ty.W, MirConst(0)),
                ],
                ty=Ty.L,
            ))
            self._emit_resumed_exit(state, outermost, res_b, ac.made, dropped=True)
            b.block(got_back)
            for form in ac.made:
                b.sr_close(form)
            b.jmp(body)

            b.block(no_next)
            err = check.not_none(b.call(self.helper('paal_err_occurred'), [(Ty.L, self._tstate)], ty=Ty.L))
            raised_lbl, gone = self._cont(cold=True), self._cont()
            b.jnz_nonnull(err, raised_lbl, gone)
            b.block(raised_lbl, cold=True)
            offsets_r = self._write_next_offsets(ac.chain)
            self._prepare_pushed_finish(state, ac.ck_frame)
            res_exc = check.not_none(b.call(
                self.helper('paal_hir_finish_pushed'),
                [
                    (Ty.L, self._tstate),
                    (Ty.L, self._frame),
                    (Ty.L, ac.ck_frame),
                    (Ty.L, MirConst(0)),
                    (Ty.W, MirConst(0)),
                    (Ty.L, offsets_r),
                    (Ty.W, MirConst(0)),
                ],
                ty=Ty.L,
            ))
            self._emit_resumed_exit(state, outermost, res_exc, ac.made, dropped=True)

            b.block(gone)
            gone_cold, gone_back = self._cont(cold=True), self._cont()
            if self.sides == self._force_side:
                b.jmp(gone_cold)
            else:
                went2 = check.not_none(b.call(
                    self.helper('paal_hir_leave_callee'),
                    [
                        (Ty.L, self._tstate),
                        (Ty.L, self._frame),
                        (Ty.L, ac.ck_frame),
                        (Ty.L, self.entry_breaker),
                        (Ty.W, MirConst(0 if self._graph.observed else 2)),
                    ],
                    ty=Ty.W,
                ))
                b.jnz(went2, gone_cold, gone_back)
            self.sides += 1
            b.block(gone_cold, cold=True)
            offsets_e = self._write_next_offsets(ac.chain, leaf_offset=term.exhausted_at.resume_offset)
            self._prepare_pushed_finish(state, ac.ck_frame)
            res_e = check.not_none(b.call(
                self.helper('paal_hir_finish_pushed'),
                [
                    (Ty.L, self._tstate),
                    (Ty.L, self._frame),
                    (Ty.L, ac.ck_frame),
                    (Ty.L, MirConst(_NO_RESULT)),
                    (Ty.W, MirConst(0)),
                    (Ty.L, offsets_e),
                    (Ty.W, MirConst(0)),
                ],
                ty=Ty.L,
            ))
            self._emit_resumed_exit(state, outermost, res_e, ac.made, dropped=True)
            b.block(gone_back)
            for form in ac.made:
                b.sr_close(form)
            b.jmp(exhausted)

        for_iter(self, Step(
            instr=term.instr,
            depth=term.instr.stack_depth,
            exhausted=exhausted,
            body=body,
            exhausted_at=term.exhausted_at,
            body_at=term.body_at,
            kind=term.kind,
            raised=self._out_of_memory(),
            flush=None,
            iter_ref=iter_val,
            next_slot=iter_home,
            callee_generic=callee_generic,
        ))

    def _generic(self, op: Generic) -> MirValue | None:
        instr = op.instr
        oi = instr.opinfo
        state = check.not_none(op.state)
        self._sync(state)
        self._note(instr)
        flag = generic.lower_generic(self, op)  # (the instruction by its recipe: lowering.generic, docs/82)
        self._forget_from(len(state.stack) - oi.pops(instr.oparg))
        return flag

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
        self._set_sp(0)  # (the frame is torn down as deep as it says it is)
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
            # (docs/61: a generator's code is entered once for each resumption)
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
            self._note(term.instr)
            if term.instr.opinfo.control == 'reraise':
                reraise(self, term.instr, term.state)
            else:
                raise_varargs(self, term.instr, term.state)
        elif isinstance(term, Yield):
            self._sync(term.state)
            self._note(term.instr)
            yield_value(self, term.instr, term.state)
        elif isinstance(term, Send):
            self._sync(term.state)
            self._note(term.instr)
            send(self, term.instr, term.state, self._label(term.finished), self._label(term.yielded))
        elif isinstance(term, ForIter):
            if term.state.callee is not None:
                self._for_iter_callee(term)
            else:
                self._sync(term.state)
                self._note(term.instr)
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
            self._hand_over(first)

    def lower(self) -> Function:
        b = self._b
        order = self._graph.reachable()
        b.block('start')
        if self._header is not None:
            b.comment(self._header)
        self._lp = b.localsplus()
        b.fn.meta['localsplus'] = self._lp
        b.fn.meta['nlocalsplus'] = self._nlp
        # the breaker word's version as the code is entered: what the checks after calls and on back-edges compare
        # the word with (one compare for "something is pending, or the code is watched now")
        self._entry_ivers = b.and_(
            b.load(b.add(self._tstate, _OBJ.tstate_eval_breaker_offset), ty=Ty.L), ~_OBJ.eval_events_mask)
        # the count of trips round a loop to the next full periodic check (ops.BackEdge)
        self._trips: Temp | None = None
        if any(isinstance(op, BackEdge) for blk in order for op in blk.ops):
            self._trips = b.alloc8(8)
            # (1: the first back-edge of an invocation makes the full check - but not where an invocation is a
            # generator's resumption, which comes through the runtime's own: docs/69)
            root = self._graph.entry.term
            resumed = isinstance(root, Dispatch) and bool(root.resumes)
            b.store(PERIODIC_EVERY if resumed else 1, self._trips, ty=Ty.L)
        if any(isinstance(blk.term, Send) for blk in order):
            self._send_home = b.alloc8(8)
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
            for state in (
                *(op.state for op in block.ops),
                block.term.state if isinstance(block.term, (Leave, ForIter)) else None,
            )
            if state is not None and state.callee is not None
        ]
        if any(isinstance(block.term, ForIter) and block.term.state.callee is not None for block in order):
            self._iter_home = b.alloc8(8)
        if callees:
            chains = [c.chain() for c in callees]
            max_slots = max(
                *(len(cf.locals) + len(cf.stack) for chain in chains for cf in chain),
                *(len(chain) for chain in chains),
            )
            self._callee_home = b.alloc8(8 * max_slots)
            self._resumed_home = b.alloc8(8)
        if (watched := self._watch_dicts) is not None:
            # The watched globals' premise (docs/55, as the optimizing tier's prologue has it): this frame runs with
            # the very globals and builtins dicts the cells are registered under. A code object can back functions
            # of other modules; such a frame is the interpreter's from its first instruction - nothing has run, the
            # frame is as it was made - and a code that keeps arriving so storms, and is the built-in tier's.
            same_globals, same_builtins, other = self._cont(), self._cont(), self._cont(cold=True)
            g = b.load(b.add(self._frame, _OBJ.frame_globals_offset), ty=Ty.L)
            b.jnz(b.cmp('ceql', g, watched[0], ty=Ty.W), same_globals, other)
            b.block(same_globals)
            bi = b.load(b.add(self._frame, _OBJ.frame_builtins_offset), ty=Ty.L)
            b.jnz(b.cmp('ceql', bi, watched[1], ty=Ty.W), same_builtins, other)
            b.block(other, cold=True)
            root = self._graph.entry.term
            if isinstance(root, Dispatch) and root.resumes:
                # A generator's code is entered here at every resumption, wherever its frame was left: the check
                # is made each time, and a frame of other dicts is the interpreter's as it stands - untouched,
                # to go on from where it was (as for a place this code does not know: Dispatch).
                b.ret(DEOPT_SENTINEL)
            else:
                self._hand_over(self._graph.decoded.instrs[0])
            b.block(same_builtins)
        b.jmp(self._label(self._graph.entry))

        for block in order:
            self._block(block)
        b.in_loop = False

        done: set[int] = set()
        emitted = 0

        # (a landing pad's handler block, and what leaving does, can each ask for more of the other)
        def targets() -> set[int]:
            return {p.handler.target for p in self._pad_specs}

        while emitted < len(self._leaving) or len(done) < len(targets()):
            for leaving in self._leaving[emitted:]:
                self._emit_leaving(leaving)
                emitted += 1
            for target in sorted(targets() - done):
                done.add(target)
                self._handler(target)
        for pad in self._pad_specs:
            self._emit_pad(pad)

        if self._oom is not None:
            b.block(self._oom, cold=True)
            b.call(self._fn('Py_FatalError'), [(Ty.L, MirConst(ctypes.addressof(_OOM_MESSAGE)))], ty=None)
            b.ret(0)

        b.heading('hir (error exit)', here=False)
        b.block(ERROR_LABEL, cold=True)
        self._traceback_here()
        b.jmp(ERROR_RAW_LABEL)
        b.block(ERROR_RAW_LABEL, cold=True)
        b.ret(0)
        return b.fn
