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
import ctypes as ct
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
from ...llpy import emit_inline
from ...llpy.compiler import pop_inline_ast_cache
from ...llpy.compiler import push_inline_ast_cache
from ...llpy.lib.containers import box_float_freelist_inline as _ll_box_float_freelist_inline
from ...llpy.lib.containers import box_int_freelist_inline as _ll_box_int_freelist_inline
from ...llpy.types import MTYPES as _LL_MTYPES
from ...mir import Ty
from ...mir.nodes import Const as MirConst
from ...mir.nodes import Function
from ...mir.nodes import Phi as MirPhi
from ...mir.nodes import Temp
from ...mir.nodes import Value as MirValue
from ...sites.caches import GlobalCacheCells
from ...targets import get_native_target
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
from ..ir.ops import ArrayBuf
from ..ir.ops import ArrayCacheLoad
from ..ir.ops import ArrayUnlock
from ..ir.ops import BackEdge
from ..ir.ops import BoolNot
from ..ir.ops import BoolOf
from ..ir.ops import BoxBool
from ..ir.ops import BoxFloat
from ..ir.ops import BoxInt
from ..ir.ops import BytesConcat
from ..ir.ops import CallKnown
from ..ir.ops import Close
from ..ir.ops import Const
from ..ir.ops import ConstBool
from ..ir.ops import ConstFloat
from ..ir.ops import ConstInt
from ..ir.ops import DeleteField
from ..ir.ops import DictItem
from ..ir.ops import DictIterVal
from ..ir.ops import Dup
from ..ir.ops import EnumIdx
from ..ir.ops import FloatBinary
from ..ir.ops import FloatCompare
from ..ir.ops import FloatSqrt
from ..ir.ops import FloatToInt
from ..ir.ops import FloatTrig
from ..ir.ops import Generic
from ..ir.ops import GetIter
from ..ir.ops import GuardClassVersion
from ..ir.ops import GuardFunction
from ..ir.ops import GuardGlobal
from ..ir.ops import GuardIs
from ..ir.ops import GuardNoFrameObject
from ..ir.ops import GuardType
from ..ir.ops import GuardUnshadowed
from ..ir.ops import GuardVersionSet
from ..ir.ops import IntAbs
from ..ir.ops import IntBinary
from ..ir.ops import IntCompare
from ..ir.ops import IntToFloat
from ..ir.ops import IsNone
from ..ir.ops import IsSame
from ..ir.ops import IsTrue
from ..ir.ops import IterItem
from ..ir.ops import Landing
from ..ir.ops import Leaf
from ..ir.ops import LoadField
from ..ir.ops import LoadLocal
from ..ir.ops import LoadMember
from ..ir.ops import LoadStack
from ..ir.ops import MaterializeLocal
from ..ir.ops import Null
from ..ir.ops import Op
from ..ir.ops import RangeIdx
from ..ir.ops import ReadGlobal
from ..ir.ops import Release
from ..ir.ops import Resumed
from ..ir.ops import StoreField
from ..ir.ops import StoreLocal
from ..ir.ops import StoreMember
from ..ir.ops import StrConcat
from ..ir.ops import StructUnpackBytes
from ..ir.ops import SwapLocal
from ..ir.ops import UnboxFloat
from ..ir.ops import UnboxInt
from ..ir.ops import UnboxNumber
from ..ir.ops import VirtualBoundMethod
from ..ir.ops import VirtualDict
from ..ir.ops import VirtualDictIter
from ..ir.ops import VirtualEmptyDict
from ..ir.ops import VirtualEnumIter
from ..ir.ops import VirtualList
from ..ir.ops import VirtualRangeIter
from ..ir.ops import VirtualRecord
from ..ir.ops import VirtualSeqIter
from ..ir.ops import VirtualSetIter
from ..ir.ops import VirtualTuple
from ..ir.ops import VirtualTupleIter
from ..ir.reps import Rep
from ..ir.states import FrameState
from ..ir.states import StackEntry
from ..ir.values import Phi
from ..ir.values import Value
from ..lifting.errors import HirUnsupportedError
from ..lifting.plans import SitePlans
from ..lifting.subtypes import populate_version_table
from ..lifting.tracking import IMMUTABLE_TYPES
from ..passes.guards import is_non_clobbering
from . import attributes as _attributes  # noqa: F401  (its rules)
from . import builtins as _builtins  # noqa: F401  (its rules)
from . import calls as _calls  # noqa: F401  (its rules)
from . import generic
from . import leaves as _leaves  # noqa: F401  (its rules)
from .deps import DepSet
from .deps import new_depset
from .ends import raise_varargs
from .ends import reraise
from .ends import send
from .ends import yield_value
from .entries import layout as entry_layout
from .frameless import FRAMELESS_THROW_LEAF
from .frameless import FramelessHelper
from .frameless import frameless_params
from .frameless import is_reachable_const_none
from .frameless import reachable_from
from .loops import Step
from .loops import for_iter
from .loops import for_iter_virtual
from .loops import for_iter_virtual_dict
from .loops import for_iter_virtual_range
from .loops import for_iter_virtual_set
from .loops import for_iter_virtual_tuple
from .resuming import ActiveCallee
from .resuming import CalleeResumer
from .rules import RULES
from .rules import Emitter
from .sitewords import SiteWords


_EMPTY_DEPS: DepSet = DepSet()

_OBJ = object_layout()
_LL = _rt.get_ll_layout()
_OB_MUTEX_OFF = _LL['ob_mutex_offset']
_LONG = _rt.get_long_layout()
_FLOAT = _rt.get_float_layout()
_TYPE = _rt.get_type_layout()

_TY: ta.Mapping[Rep, Ty] = {
    Rep.REF: Ty.L,
    Rep.INT: Ty.L,
    Rep.FLOAT: Ty.D,
    Rep.BOOL: Ty.W,
}

_INT_COMPARES: ta.Mapping[str, str] = {
    'lt': 'csltl',
    'le': 'cslel',
    'eq': 'ceql',
    'ne': 'cnel',
    'gt': 'csgtl',
    'ge': 'csgel',
}
_FLOAT_COMPARES: ta.Mapping[str, str] = {
    'lt': 'cltd',
    'le': 'cled',
    'eq': 'ceqd',
    'ne': 'cned',
    'gt': 'cgtd',
    'ge': 'cged',
}

# what Py_FatalError is told when an allocation fails where the code cannot go back (docs/74): a buffer that lives as
# long as the process, since compiled code holds its address
_OOM_MESSAGE = ct.create_string_buffer(b'paal: out of memory in compiled code')

_Held: ta.TypeAlias = dict[int, StackEntry]  # frame slot -> the stack entry it is known to hold

_IMMUTABLETYPE = 1 << 8

# the two bools, by address: a flag is made the one or the other by arithmetic
_PY_TRUE_ADDR = id(True)
_PY_FALSE_ADDR = id(False)
_ONE_FLOAT = 1.0
_ZERO_FLOAT = 0.0

# sys._is_immortal (3.15): is the object immortal now - and so for good
_is_immortal: ta.Callable[[ta.Any], bool] = getattr(sys, '_is_immortal', lambda obj: False)

# CPython 3.15 static small ints [-neg_count, pos_count): contiguous immortal PyLongObject array.
_SMALL_INT_LO = -_OBJ.small_int_neg_count
_SMALL_INT_HI = _OBJ.small_int_pos_count
_SMALL_INT_COUNT = _SMALL_INT_HI - _SMALL_INT_LO
_SMALL_INT_ZERO = _OBJ.small_int_addr(0)
_SMALL_INT_STRIDE = _OBJ.small_int_stride

# the runtime's refill of a global cell's watched word, as a compile calls it (the thread stays attached)
_WATCH_REFILL = ct.PYFUNCTYPE(None, ct.c_void_p, ct.c_void_p, ct.c_void_p, ct.c_void_p)
_WATCHED_WORD = 3 * 8  # where in a global cell the watched word is (PaalGlobalCell.ref)

if ta.TYPE_CHECKING:
    from ..profiling.store import ProfileStore


_RECEIVER_MISS_OPS = frozenset({
    'LOAD_ATTR',
    'STORE_ATTR',
    'LOAD_SPECIAL',
    'TO_BOOL',
})
_OPERAND_MISS_ARITY: ta.Mapping[str, int] = {
    'BINARY_OP': 2,
    'COMPARE_OP': 2,
    'CONTAINS_OP': 2,
    'UNARY_NEGATIVE': 1,
    'UNARY_INVERT': 1,
    'GET_ITER': 1,
    'UNPACK_SEQUENCE': 1,
    'DELETE_ATTR': 1,
    'STORE_SUBSCR': 3,
}


# the typed instructions that can leave to the interpreter through their frame state
_CAN_LEAVE = (
    UnboxInt,
    UnboxFloat,
    IntBinary,
    FloatBinary,
    GuardNoFrameObject,
    Release,
    GuardType,
    GuardUnshadowed,
    GuardVersionSet,
    LoadField,
    LoadMember,
    StoreMember,
    StructUnpackBytes,
    GuardFunction,
    BoolOf,
    GuardIs,
    GuardGlobal,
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
            use_deps: bool = True,
            arch: str | None = None,
            frameless: bool = False,
            coro_start: Block | None = None,
            unboxed_sig: int = 0,
            fast: bool = False,
            miss_store: ProfileStore | None = None,
            callee_stores: ta.Mapping[types.CodeType, ProfileStore] | None = None,
            check_abort: ta.Callable[[], None] | None = None,
            unboxed_sig_cache: dict[int, int] | None = None,
    ) -> None:
        super().__init__()

        self._arch = arch if arch is not None else get_native_target().arch
        self._fast = fast
        self._miss_store = miss_store
        self._callee_stores = callee_stores
        self._pinned_callee_stores: set[int] = set()
        self._check_abort = check_abort
        self._unboxed_sig_cache = unboxed_sig_cache
        self._is_small = False
        self._is_compact = False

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
        self._code = code
        self._h = helpers
        self._names: tuple[str, ...] = code.co_names
        # the function being made, and the frame it runs as: the two things its code is called with
        self._b = FrameFunctionBuilder(
            name,
            params=frameless_params(code.co_argcount + code.co_kwonlyargcount) if frameless else None,
        )
        if notes is not None:
            self._b.fn.meta['comments'] = True  # (docs/47: bytecode notes and the graph's headings, in the asm)
        self._notes = notes
        self._header = header
        self._frame = self._b.frame
        self._tstate = self._b.tstate
        self._fl: FramelessHelper | None = (
            FramelessHelper(self, coro_start=coro_start, unboxed_sig=unboxed_sig) if frameless else None
        )
        self._next_off: dict[int, int] | None = None
        coro_order = reachable_from(coro_start) if coro_start is not None else None
        self._coro_rset: set[Block] | None = set(coro_order) if coro_order is not None else None
        self._coro_phi_owner: dict[Phi, Block] = (
            {phi: blk for blk in coro_order for phi in blk.phis} if coro_order is not None else {}
        )
        self._lp: Temp = Temp('lp')  # the frame's localsplus (lower())
        self._k = 0  # labels made
        # the breaker word's version at entry, for the checks after calls and on back-edges (lower())
        self._entry_ivers: Temp | None = None
        # a word where the runtime leaves what a SEND came back with (lower(), where the graph has one)
        self._send_home: Temp | None = None
        self._array_lock_buf: Temp | None = None
        self._array_lock_count: int = 0
        self._array_cache_buf: Temp | None = None
        self._array_cache_count: int = 0

        # the pair of globals and builtins dicts the code is compiled for, by address, where there is one
        # (docs/55): checked against the frame's at entry
        self._watch_dicts = site_plans.watch_dicts if site_plans is not None else None
        self._nlp = graph.nlocalsplus
        self._first_at = {b.offset: b.instrs[0] for b in graph.decoded.blocks}

        root = graph.entry.term
        self._handler_entries: dict[int, Block] = \
            {r.offset: r.block for r in root.handlers} if isinstance(root, Dispatch) else {}

        self._t: dict[Value, MirValue] = {}

        # where a read's several ways meet (LoadField with a default, ReadGlobal): written and read within the one
        # instruction's code (separate 64-bit and 32-bit homes, never address-taken, so QBE promotes both to registers)
        self._default_home: Temp | None = None
        self._default_home_w: Temp | None = None
        self._scratch: Temp | None = None  # words for the instructions that ask (Op.SCRATCH)
        self._callee_home: Temp | None = None
        self._resumed_home: Temp | None = None
        self._iter_home: Temp | None = None
        self._iter_idx_home: Temp | None = None
        self._pads: dict[tuple[int, int, int, int, bool, bool], str] = {}
        self._pad_specs: list[_Pad] = []
        self._vti_err_tramps: list[
            tuple[str, tuple[VirtualTupleIter, ...], tuple[VirtualRecord, ...], tuple[Value, ...], str]
        ] = []
        self._fl_err_tramps: list[tuple[str, DecodedInstr, FrameState]] = []
        self._miss_tramps: list[tuple[str, tuple[tuple[str, int, MirValue, int | None], ...], str]] = []
        self._homes: dict[Phi, Temp] = {}
        self._viter_idx: dict[VirtualSeqIter | VirtualTupleIter | VirtualEnumIter, Temp] = {}
        self._viter_end: dict[VirtualSeqIter, Temp] = {}
        self._vrange_cur: dict[VirtualRangeIter, Temp] = {}
        self._vrange_rem: dict[VirtualRangeIter, Temp] = {}
        self._vrange_step: dict[VirtualRangeIter, Temp] = {}
        self._vdict_pos: dict[VirtualDictIter, Temp] = {}
        self._vdict_used: dict[VirtualDictIter, Temp] = {}
        self._vdict_rem: dict[VirtualDictIter, Temp] = {}
        self._vset_pos: dict[VirtualSetIter, Temp] = {}
        self._vset_used: dict[VirtualSetIter, Temp] = {}
        self._vset_rem: dict[VirtualSetIter, Temp] = {}
        self._enum_idx_home: Temp | None = None
        self._dict_val_home: Temp | None = None
        self._range_idx_home: Temp | None = None
        self._held: _Held = {}
        self.active_callee: ActiveCallee | None = None
        self._resuming = CalleeResumer(self)
        self._leaving: list[_Leaving] = []
        self._leave_labels: dict[ta.Any, str] = {}
        self._leave_off_home: Temp | None = None
        self._shared_leave_bodies: dict[ta.Any, str] = {}
        self._virt_cache: dict[VirtualRecord | VirtualTuple | VirtualList | VirtualDict, MirValue] | None = None

        # the cells the bodies spliced in read their globals through (GuardGlobal): one each, the runtime's own
        # memory - its dict watcher writes them - held with the compiled code; each filled now, so that the first
        # time through finds what the compile found
        order = reachable_from(coro_start) if coro_start is not None else graph.reachable()
        guards = [
            op for block in order for op in block.ops if isinstance(op, (GuardGlobal, ReadGlobal))]
        self._body_cell: dict[GuardGlobal | ReadGlobal, int] = {}
        self.body_cells: GlobalCacheCells | None = None
        # the words its sites' caches are (Emitter.site_words): the compile's, kept with its code
        self.words = SiteWords()
        self._subtype_tables: dict[tuple[ta.Any, ...], int] = {}
        # Compile-synthesized tuples (`classes_asked_about` on `paal-scratch`) lowered through 8-byte cells populated
        # with clean-heap tuples on commit so scratch-allocated tuples never pin scratch mimalloc GC pages.
        self._synth_tuples: frozenset[int] = frozenset(graph.synth_tuples)
        self.deferred_tuples: list[tuple[_rt.RawWords, tuple[ta.Any, ...]]] = []
        self._deferred_tuple_cells: dict[int, int] = {}
        # watcher-driven compile dependencies (dict keys, types, functions) sharing one validity word
        self.deps: DepSet = _EMPTY_DEPS
        self._watched_ops: set[Op] = set()
        self._check_deps_before: set[Op] = set()
        self._cold_deps_ops: set[Op] = set()
        self._cold_deps_for_iter: set[Block] = set()
        self._skip_mon_ops: set[Op] = set()
        self._cur_cold_deps: bool = False
        checked = self._watch_dicts
        if any(guard.own and (id(guard.globals), id(guard.builtins)) != checked for guard in guards):
            # (the lifter and this must agree on which dicts the entry checks: never code without that check)
            raise HirUnsupportedError('global', "a guard on the function's own globals, and no check of them at entry")

        if use_deps and force_leave is None and force_side is None:
            self._plan_deps(order)
        cell_guards = [g for g in guards if g not in self._watched_ops]
        if cell_guards:
            self.body_cells = GlobalCacheCells.pooled(
                range(len(cell_guards)), alloc=_rt.global_cells_alloc, release=_rt.global_cells_release)
            refill = _WATCH_REFILL(helpers['paal_global_watch_refill_in'])
            for index, guard in enumerate(cell_guards):
                cell = self._body_cell[guard] = self.body_cells.addr(index)
                refill(id(guard.globals), id(guard.builtins), id(guard.global_name), cell)

                # A word that did not fill - dicts the watcher does not take, a name it cannot key on - or that
                # holds something else already (the program rebound the name since the graph was made) would be a
                # guard that never passes: every call a way out to the interpreter. Such code is not made.
                word = _rt.atomic_read_u64(cell + _WATCHED_WORD)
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

    def _plan_deps(self, order: list[Block]) -> None:
        """
        Register watchable GuardGlobal / GuardFunction / GuardClassVersion assumptions with CPython's dict, type, and
        function watchers, and place minimal `CheckDeps` barriers after clobbering paths ONLY where watched ops follow.
        """

        # 1. Collect candidate 100%-elidable invariant guards (GuardType keeps its compact 32-bit tp_version_tag check
        # so it never triggers post-callout CheckDeps barriers).
        cands: set[Op] = set()
        n_global = n_func = n_class = n_call_known = 0
        for b in order:
            for op in b.ops:
                if isinstance(op, GuardGlobal):
                    cands.add(op)
                    n_global += 1

                elif isinstance(op, GuardFunction):
                    cands.add(op)
                    n_func += 1

                elif isinstance(op, GuardClassVersion):
                    arg0 = op.args[0]
                    if isinstance(arg0, Const) and isinstance(arg0.obj, type):
                        cands.add(op)
                        n_class += 1

                elif isinstance(op, CallKnown) and op.is_function and isinstance(op.args[0], Const):
                    fn_obj = op.args[0].obj
                    if type(fn_obj) is types.FunctionType and id(fn_obj.__code__) == op.code_addr:
                        cands.add(op)
                        n_call_known += 1

        if not cands:
            return
        self.deps = new_depset()

        # 2. Backward reachability: which blocks have a watched op reachable at or after them? Only blocks where a
        # watched op can still execute need cold-path dep checks in Release/BackEdge/ForIter.
        in_graph = set(order)
        has_cand_in_block = {b: any(op in cands for op in b.ops) for b in order}
        reach_after: dict[Block, bool] = {b: False for b in order}
        reach_in: dict[Block, bool] = {b: has_cand_in_block[b] for b in order}
        for _ in range(len(order) + 2):
            changed = False
            for b in reversed(order):
                succs = [s for s in b.successors() if s in in_graph]
                after = any(reach_in[s] for s in succs)
                enter = has_cand_in_block[b] or after
                if after != reach_after[b] or enter != reach_in[b]:
                    reach_after[b] = after
                    reach_in[b] = enter
                    changed = True

            if not changed:
                break

        # 3. Forward validity fixed-point to count exact CheckDeps barriers before registering watchers.
        handler_blocks: set[Block] = set(self._handler_entries.values())
        for b in order:
            for op in b.ops:
                if isinstance(op, (LoadField, DeleteField, DictItem)) and op.landing is not None:
                    handler_blocks.add(op.landing.entry)

        def clobbers_deps(op: Op) -> bool:
            if isinstance(op, Release):
                return op.observed
            if isinstance(op, BackEdge):
                return False
            return not is_non_clobbering(op)

        def term_clobbers(b: Block) -> bool:
            t = b.term
            if isinstance(t, (Yield, Send)):
                return True

            if isinstance(t, ForIter):
                if len(t.state.stack) >= 2 and isinstance(
                        t.state.stack[-2].value,
                        (
                            VirtualSeqIter,
                            VirtualTupleIter,
                            VirtualEnumIter,
                            VirtualDictIter,
                            VirtualSetIter,
                            VirtualRangeIter,
                        ),
                ):
                    return False

                if t.kind not in ('list', 'tuple', 'range'):
                    return True

            return False

        out_valid: dict[Block, bool] = {b: True for b in order}
        check_before: set[Op] = set()
        for _ in range(len(order) + 2):
            changed = False
            new_check: set[Op] = set()
            for b in order:
                if b is self._graph.entry:
                    valid = True

                elif b in handler_blocks:
                    valid = False

                else:
                    preds = [p for p in b.preds if p in in_graph]
                    valid = bool(preds) and all(out_valid[p] for p in preds)

                for op in b.ops:
                    if op in cands and not valid and op.state is not None:
                        new_check.add(op)
                        valid = True

                    if clobbers_deps(op):
                        valid = False

                if term_clobbers(b):
                    valid = False

                if out_valid[b] != valid:
                    out_valid[b] = valid
                    changed = True

            check_before = new_check
            if not changed:
                break

        # 4. Exact profitability gate: only activate watchers when elided guard bytes beat entry + CheckDeps cost.
        # GuardFunction still emits a compact deduplicated co_monitoring check (~18B on first sight per non-clobbering
        # span), saving ~34B on the first sight and ~52B on every repeat sight; watched CallKnown elides the code check
        # and cold general fallback (~95B).
        bytes_saved = 41 * n_global + 34 * n_func + 24 * n_class + 95 * n_call_known
        bytes_added = 18 * (1 + len(check_before))
        if bytes_saved <= bytes_added:
            return

        # 5. Register live watchers; any op that fails registration falls back cleanly to its inline guard.
        watched: set[Op] = set()
        for b in order:
            for op in b.ops:
                if op not in cands:
                    continue

                if isinstance(op, GuardGlobal):
                    if self.deps.watch_global(op.globals, op.builtins, op.global_name, op.obj):
                        watched.add(op)

                elif isinstance(op, GuardFunction):
                    if self.deps.watch_func(
                            op.func, op.code, op.defaults, op.kwdefaults, 0 if op.own else op.version):
                        watched.add(op)

                elif isinstance(op, GuardClassVersion):
                    arg0 = op.args[0]
                    if isinstance(arg0, Const) and isinstance(arg0.obj, type) and \
                            self.deps.watch_type(arg0.obj, op.version):
                        watched.add(op)

                elif isinstance(op, CallKnown) and isinstance(op.args[0], Const):
                    fn_obj = op.args[0].obj
                    if type(fn_obj) is types.FunctionType and self.deps.watch_func(
                            fn_obj, fn_obj.__code__, fn_obj.__defaults__, fn_obj.__kwdefaults__, 0):
                        watched.add(op)

        if not watched:
            self.deps.release()
            return

        # Compute exact per-op/terminator need for cold-path checks (only if a watched op can still run after).
        cold_need: set[Op] = set()
        cold_for_iter: set[Block] = set()
        for b in order:
            after = reach_after[b]
            if (
                after and
                isinstance(b.term, ForIter) and
                not (
                    len(b.term.state.stack) >= 2 and
                    isinstance(
                        b.term.state.stack[-2].value,
                        (
                            VirtualSeqIter,
                            VirtualTupleIter,
                            VirtualEnumIter,
                            VirtualDictIter,
                            VirtualSetIter,
                            VirtualRangeIter,
                        ),
                    )
                )
            ):
                cold_for_iter.add(b)

            seen_after = after
            for op in reversed(b.ops):
                if (
                    seen_after and
                    (
                        isinstance(op, (Release, BackEdge)) or
                        (isinstance(op, LoadField) and op.cold_attr)
                    )
                ):
                    cold_need.add(op)
                if op in watched:
                    seen_after = True

        self._watched_ops = watched
        self._check_deps_before = check_before & watched
        self._cold_deps_ops = cold_need
        self._cold_deps_for_iter = cold_for_iter
        # Deduplicate GuardFunction vectorcall + co_monitoring checks per distinct function across non-clobbering spans.
        self._skip_mon_ops = set()
        if any(isinstance(op, GuardFunction) for op in watched):
            out_mon: dict[Block, set[int]] = {}
            for b in order:
                if b is self._graph.entry or b in handler_blocks:
                    mon_ok: set[int] = set()
                else:
                    preds = [p for p in b.preds if p in in_graph]
                    if not preds or any(p not in out_mon for p in preds):
                        mon_ok = set()
                    else:
                        mon_ok = set(out_mon[preds[0]])
                        for p in preds[1:]:
                            mon_ok.intersection_update(out_mon[p])

                for op in b.ops:
                    if isinstance(op, GuardFunction) and op in watched:
                        fid = id(op.func)
                        if fid in mon_ok:
                            self._skip_mon_ops.add(op)
                        else:
                            mon_ok.add(fid)

                    if not is_non_clobbering(op):
                        mon_ok.clear()

                if term_clobbers(b):
                    mon_ok.clear()
                out_mon[b] = mon_ok

    # what a rule emits through (Emitter)

    @property
    def b(self) -> FrameFunctionBuilder:
        return self._b

    @property
    def code(self) -> types.CodeType:
        return self._code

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

    def can_resolve_helper(self, name: str) -> bool:
        if name in self._h:
            return True
        if type(self._h) is dict:
            return False
        try:
            _ = self._h[name]
            return True
        except (KeyError, AttributeError):
            return False

    def fn(self, addr: int) -> Temp:
        return self._b.copy(addr)

    def address(self, name: str) -> int:
        return self._h[name]

    def state_unboxed_sig(self, state_addr: int) -> int:
        if self._unboxed_sig_cache is not None:
            cached = self._unboxed_sig_cache.get(state_addr)
            if cached is not None:
                return cached
            res = _rt.state_unboxed_sig(state_addr)
            self._unboxed_sig_cache[state_addr] = res
            return res
        return _rt.state_unboxed_sig(state_addr)

    def set_sp(self, depth: int) -> None:
        if (ac := self.active_callee) is not None:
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
        return self.active_callee.ck_frame if self.active_callee is not None else self._frame

    @property
    def caller_frame(self) -> MirValue:
        return self._frame

    @property
    def graph(self) -> Graph:
        return self._graph

    @property
    def nlp(self) -> int:
        return self._nlp

    @property
    def held(self) -> _Held:
        return self._held

    @property
    def force_side(self) -> int | None:
        return self._force_side

    @property
    def is_forced(self) -> bool:
        return self._force_leave is not None or self._force_side is not None

    @property
    def callee_home(self) -> Temp | None:
        return self._callee_home

    @property
    def resumed_home(self) -> Temp | None:
        return self._resumed_home

    @property
    def iter_home(self) -> Temp | None:
        return self._iter_home

    @property
    def iter_idx_home(self) -> Temp | None:
        return self._iter_idx_home

    def label(self, block: Block) -> str:
        return self._label(block)

    def slot(self, index: int) -> Temp:
        return self._slot(index)

    def flush(self, state: FrameState) -> dict[int, MirValue]:
        return self._flush(state)

    def frame_form(self, entry: StackEntry, objects: ta.Mapping[int, MirValue] | None = None) -> MirValue:
        return self._frame_form(entry, objects)

    def forget_from(self, depth: int) -> None:
        self._forget_from(depth)

    def box(self, raw: MirValue, rep: Rep) -> MirValue:
        return self._box(raw, rep)

    def box_int_sr(self, raw: MirValue) -> MirValue:
        return self._box_int_sr(raw)

    def materialize_virtual(
            self,
            v: VirtualTuple | VirtualList | VirtualDict | VirtualEmptyDict | VirtualBoundMethod | VirtualRecord,
    ) -> MirValue:
        return self._materialize_virtual(v)

    def begin_virt_cache(self) -> None:
        self._virt_cache = {}

    def end_virt_cache(self) -> None:
        self._virt_cache = None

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
    def arch(self) -> str:
        return self._arch

    @property
    def inline_fast(self) -> bool:
        return (self._is_compact or self._b.in_loop) and not self._b.cur_cold

    @property
    def frameless(self) -> FramelessHelper | None:
        return self._fl

    def emit_frameless_throw(self, instr: DecodedInstr, state: FrameState) -> None:
        check.not_none(self._fl).emit_resume_exit(
            state,
            offset=instr.offset,
            next_offset=FRAMELESS_THROW_LEAF,
        )

    def finish_active_callee(self, op: Op, out: MirValue | None) -> None:
        if self.active_callee is not None:
            self._resuming.end_call_out(op, out)

    def has_held_from(self, depth: int) -> bool:
        return any(s >= self._nlp + depth for s in self._held)

    def emit_leave_after_op(
            self,
            instr: DecodedInstr,
            state: FrameState,
            n_in: int,
            res_forms: ta.Sequence[MirValue],
            *,
            taken: bool = False,
            generic_done: bool = False,
            drops_closed: bool = False,
    ) -> None:
        b = self._b
        base = len(state.stack) - n_in
        if self._next_off is None:
            ins = self._graph.decoded.instrs
            self._next_off = {ins[i].offset: ins[i + 1].offset for i in range(len(ins) - 1)}
        next_off = self._next_off[instr.offset]
        self.emit_unlock_all_array_locks()
        self.materialize_viter_slots(state, limit=base)
        seen: set[int] = set()
        for _, v in state.pending:
            if isinstance(v, VirtualRecord) and v.owned_mask and id(v) not in seen:
                seen.add(id(v))
                for k, a in enumerate(v.args[1:]):
                    if v.owned_mask & (1 << k):
                        b.sr_xclose(self._val(a))
        for entry in state.stack[:base]:
            v = entry.value
            if entry.owned and not entry.dup and isinstance(v, VirtualRecord) and v.owned_mask and id(v) not in seen:
                seen.add(id(v))
                for k, a in enumerate(v.args[1:]):
                    if v.owned_mask & (1 << k):
                        b.sr_xclose(self._val(a))
        if not taken:
            for entry in state.stack[base:]:
                v = entry.value
                if isinstance(v, VirtualBoundMethod):
                    b.sr_xclose(self._val(v.args[0]))
                    if v.obj_owned:
                        b.sr_xclose(self._val(v.args[1]))
                elif isinstance(v, VirtualRecord) and entry.owned and not entry.dup and v.owned_mask:
                    for k, a in enumerate(v.args[1:]):
                        if v.owned_mask & (1 << k):
                            b.sr_xclose(self._val(a))
                elif entry.owned and not entry.dup and v.rep is Rep.REF and not isinstance(
                        v, (Const, Null, BoxBool, VirtualTuple, VirtualEmptyDict, VirtualRecord),
                ):
                    b.sr_xclose(self._val(v))
        if not drops_closed:
            for v in state.drops:
                b.sr_xclose(self._val(v))
        if not generic_done:
            for j, form in enumerate(res_forms):
                b.store(form, self.stack_slot(base + j), ty=Ty.L)
            self._set_sp(base + len(res_forms))
        b.set_instr_ptr(next_off)
        b.ret(DEOPT_SENTINEL)

    def emit_leave_after_call(
            self,
            instr: DecodedInstr,
            state: FrameState,
            n_in: int,
            res_obj: MirValue,
            *,
            taken: bool = False,
    ) -> None:
        self.emit_leave_after_op(instr, state, n_in, (self._b.sr_steal(res_obj),), taken=taken)

    @property
    def direct_entries(self) -> bool:
        return self._direct_entries

    def stack_slot(self, depth: int) -> Temp:
        if (ac := self.active_callee) is not None:
            return self._b.add(ac.ck_lp, (ac.ck_nlp + depth) * 8)
        return self._slot(self._nlp + depth)

    def local_slot(self, index: int) -> Temp:
        if (ac := self.active_callee) is not None:
            return self._b.add(ac.ck_lp, index * 8)
        return self._slot(index)

    @property
    def names(self) -> tuple[str, ...]:
        if (ac := self.active_callee) is not None:
            return ac.chain[-1].func.__code__.co_names
        return self._names

    @property
    def send_home(self) -> Temp:
        return check.not_none(self._send_home)

    @property
    def scratch(self) -> Temp:
        return check.not_none(self._scratch)

    @property
    def array_lock_count(self) -> int:
        return self._array_lock_count

    def array_lock_slot(self, slot: int) -> MirValue:
        buf = check.not_none(self._array_lock_buf)
        return buf if slot == 0 else self._b.add(buf, 8 * slot)

    @property
    def array_cache_count(self) -> int:
        return self._array_cache_count

    @property
    def array_cache_buf(self) -> Temp:
        return check.not_none(self._array_cache_buf)

    def array_cache_slot(self, slot: int) -> MirValue:
        return self._b.add(check.not_none(self._array_cache_buf), 8 + 24 * slot)

    def emit_clear_array_cache(self, lo: int, count: int) -> None:
        if self._array_cache_count <= 0 or count <= 0 or not self.can_resolve_helper('ll_array_cache_clear'):
            return
        b = self._b
        cbuf = check.not_none(self._array_cache_buf)
        do_c, done_c = self._cont(cold=True), self._cont()
        b.jnz_nonnull(b.load(cbuf, ty=Ty.L), do_c, done_c)
        b.block(do_c, cold=True)
        b.call(
            self.helper('ll_array_cache_clear'),
            [(Ty.L, cbuf), (Ty.L, MirConst(lo)), (Ty.L, MirConst(count)), (Ty.L, self.tid)],
            ty=None,
        )
        b.jmp(done_c)
        b.block(done_c)

    def emit_unlock_array_slot(self, slot: int) -> None:
        if slot < 0 or slot >= self._array_lock_count:
            return
        b = self._b
        ls = self.array_lock_slot(slot)
        p = b.load(ls, ty=Ty.L)
        do_u, done_u = self._cont(cold=True), self._cont()
        b.jnz_nonnull(p, do_u, done_u)
        b.block(do_u, cold=True)
        b.store(0, ls, ty=Ty.L)
        maddr = b.add(p, _OB_MUTEX_OFF)
        slow_u = self._cont(cold=True)
        b.jnz(b.casb(maddr, 1, 0), done_u, slow_u)
        b.block(slow_u, cold=True)
        b.call(self.helper('PyMutex_Unlock'), [(Ty.L, maddr)], ty=None)
        b.jmp(done_u)
        b.block(done_u)

    def emit_unlock_all_array_locks(self, *, hot: bool = False) -> None:
        n = self._array_lock_count
        if n > 0:
            b = self._b
            if self.can_resolve_helper('ll_unlock_array_slots'):
                buf = check.not_none(self._array_lock_buf)
                if hot:
                    do_u, done_u = self._cont(cold=True), self._cont()
                    b.jnz_nonnull(self.emit_has_any_array_lock(), do_u, done_u)
                    b.block(do_u, cold=True)
                    b.call(self.helper('ll_unlock_array_slots'), [(Ty.L, buf), (Ty.L, MirConst(n))], ty=None)
                    b.jmp(done_u)
                    b.block(done_u)
                else:
                    b.call(self.helper('ll_unlock_array_slots'), [(Ty.L, buf), (Ty.L, MirConst(n))], ty=None)
            else:
                for slot in range(n - 1, -1, -1):
                    self.emit_unlock_array_slot(slot)

        if self._array_cache_count > 0:
            self.emit_clear_array_cache(0, self._array_cache_count)

    def emit_has_any_array_lock(self) -> MirValue:
        b = self._b
        if self._array_lock_count <= 0:
            return MirConst(0)
        acc: MirValue = b.load(self.array_lock_slot(0), ty=Ty.L)
        for slot in range(1, self._array_lock_count):
            acc = b.or_(acc, b.load(self.array_lock_slot(slot), ty=Ty.L))
        return acc

    def emit_leave_or_resume(self, state: FrameState) -> None:
        if self._fl is not None:
            self._fl.emit_resume_exit(state)
        else:
            self._b.jmp(self._leave(state))

    def call_out(self, instr: DecodedInstr, state: FrameState, *, take: int = 0, pop: int = 0) -> None:
        if state.callee is None:
            if pop:
                objects = self._flush(state)
                base = len(state.stack) - pop
                for depth, entry in enumerate(state.stack[:base]):
                    slot = self._nlp + depth
                    if self._held.get(slot) != entry:
                        self._b.store(self._frame_form(entry, objects), self._slot(slot), ty=Ty.L)
                        self._held[slot] = entry

                self._forget_from(base)
                self._set_sp(base)
            else:
                objects_sync = self._flush(state) if state.pending else None
                self._sync(state, objects_sync)

            self._b.set_instr_ptr(instr.offset)
            return

        self._resuming.begin_call_out(state, take=take, pop=pop)

    def call_out_side(
            self,
            instr: DecodedInstr,
            state: FrameState,
            *,
            take: int = 0,
            pop: int = 0,
    ) -> list[MirValue]:
        if state.callee is not None:
            self._resuming.begin_call_out(state, take=take, pop=pop, aside=True)
            return []

        b = self._b
        self._virt_cache = {}
        try:
            objects = self._flush(state)
            made: list[MirValue] = []
            base = len(state.stack) - (take or pop)
            for depth, entry in enumerate(state.stack[:base]):
                slot = self._nlp + depth
                if self._held.get(slot) == entry:
                    continue
                form = self._frame_form(entry, objects)
                b.store(form, self._slot(slot), ty=Ty.L)
                if (
                    entry.dup or
                    isinstance(entry.value, (VirtualTuple, VirtualEmptyDict, VirtualBoundMethod, VirtualRecord)) or
                    (entry.local is None and entry.value.rep in (Rep.INT, Rep.FLOAT))
                ):
                    made.append(form)

            if take:
                for depth in range(base, len(state.stack)):
                    entry = state.stack[depth]
                    slot = self._nlp + depth
                    if self._held.get(slot) != entry:
                        b.store(self._frame_form(entry, objects), self._slot(slot), ty=Ty.L)

                self._set_sp(len(state.stack))
            else:
                self._set_sp(base)
        finally:
            self._virt_cache = None

        b.set_instr_ptr(instr.offset)
        return made

    def end_call_out_side(self, op: Op, out: MirValue | None, made: ta.Sequence[MirValue]) -> None:
        if self.active_callee is not None:
            self._resuming.end_call_out(op, out)
            return

        for form in made:
            self._b.sr_close(form)
        restore_sp = (max(self._held) - self._nlp + 1) if self._held else 0
        self._set_sp(restore_sp)

    def call_out_aside(self, instr: DecodedInstr, state: FrameState) -> list[MirValue]:
        made = self._order_frame(state)
        self._b.set_instr_ptr(instr.offset)
        return made

    @property
    def meet(self) -> Temp:
        return check.not_none(self._default_home)

    @property
    def meet_w(self) -> Temp:
        return check.not_none(self._default_home_w)

    def consumed(self, state: FrameState, inputs: int, *, popped: bool = False) -> None:
        if (ac := self.active_callee) is not None:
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
            vrs_closed: bool = False,
            drops_closed: bool = False,
    ) -> str:
        if self._fl is not None:
            tramp = self._cont(cold=True)
            self._fl_err_tramps.append((tramp, instr, state))
            return tramp

        if (ac := self.active_callee) is not None:
            if ac.raised_label is None:
                ac.raised_label = self._cont(cold=True)
            return ac.raised_label

        # No handler around the instruction: the frame's exit (NULL returned; the runtime unwinds). Else a landing
        # pad that unwinds to the handler and goes into it - one for each handler, depth and faulting instruction,
        # emitted after every block (`lower`). The instruction matters only to a handler that is given it (`lasti`),
        # and not where it is read back from the frame (`restored`).
        h = instr.handler
        if h is None:
            base_lbl = ERROR_LABEL if traceback else ERROR_RAW_LABEL
            lo = 0
        else:
            depth = len(state.stack) - taken
            restored = restored and h.lasti
            key = (h.target, h.level, depth, instr.offset if h.lasti and not restored else -1, traceback, restored)
            pad_lbl = self._pads.get(key)
            if pad_lbl is None:
                pad_lbl = self._pads[key] = self._cont(cold=True)
                self._pad_specs.append(_Pad(pad_lbl, h, depth, instr.offset, traceback, restored))

            base_lbl = pad_lbl
            lo = h.level

        base = len(state.stack) - taken
        hi = max(lo, base)
        vtis = tuple(
            e.value for e in state.stack[lo:hi] if isinstance(e.value, VirtualTupleIter)
        )
        owned_vrs: list[VirtualRecord] = []
        if not vrs_closed:
            seen_vr: set[int] = set()
            for _, v in state.pending:
                if isinstance(v, VirtualRecord) and v.owned_mask and id(v) not in seen_vr:
                    seen_vr.add(id(v))
                    owned_vrs.append(v)
            for e in state.stack[:base]:
                v = e.value
                if e.owned and not e.dup and isinstance(v, VirtualRecord) and v.owned_mask and id(v) not in seen_vr:
                    seen_vr.add(id(v))
                    owned_vrs.append(v)
        drops = () if drops_closed else state.drops
        if vtis or owned_vrs or drops:
            tramp = self._cont(cold=True)
            self._vti_err_tramps.append((tramp, vtis, tuple(owned_vrs), drops, base_lbl))
            return tramp

        return base_lbl

    def land(self, landing: Landing, state: FrameState) -> None:
        self._land(landing, state)

    def oom(self) -> str:
        return self._out_of_memory()

    def emit_pure_callee_raised(self, instr: DecodedInstr, state: FrameState) -> None:
        self._resuming.emit_pure_callee_raised(instr, state)

    def callee_periodic(
            self,
            instr: DecodedInstr,
            state: FrameState,
            cont: str,
            *,
            deopt_on_pending: bool = False,
    ) -> None:
        self._resuming.callee_periodic(instr, state, cont, deopt_on_pending=deopt_on_pending)

    @property
    def has_deps(self) -> bool:
        return self._cur_cold_deps

    def is_watched(self, op: Op) -> bool:
        return op in self._watched_ops

    def _deps_ok(self) -> MirValue:
        b = self._b
        return b.cmp('cnel', b.load(b.copy(self.deps.addr), ty=Ty.L, op='ldarl'), 0, ty=Ty.W)

    def emit_deps_cold_check(self, hand_over: str) -> None:
        if not self._cur_cold_deps:
            return
        b = self._b
        still_ok = self._cont(cold=True)
        b.jnz(self._deps_ok(), still_ok, hand_over)
        b.block(still_ok, cold=True)

    def _store_viter_slot(self, slot: int, entry: StackEntry, form: MirValue) -> None:
        if isinstance(entry.value, VirtualSeqIter) and entry.value.sliced:
            b = self._b
            cold = bool(b.cur_block and b.cur_block.cold)
            do_st, done_st = self._cont(cold=cold), self._cont(cold=cold)
            idx = b.load(self._viter_idx[entry.value], ty=Ty.L)
            b.jnz(b.cmp('cnel', idx, -2, ty=Ty.W), do_st, done_st)
            b.block(do_st, cold=cold)
            b.store(form, self._slot(slot), ty=Ty.L)
            b.jmp(done_st)
            b.block(done_st, cold=cold)
        else:
            self._b.store(form, self._slot(slot), ty=Ty.L)

    def materialize_viter_slots(
            self,
            state: FrameState,
            *,
            limit: int | None = None,
            sliced_only: bool = False,
    ) -> None:
        b = self._b
        stack = state.stack if limit is None else state.stack[:limit]
        for depth, entry in enumerate(stack):
            if sliced_only and not (isinstance(entry.value, VirtualSeqIter) and entry.value.sliced):
                continue

            if isinstance(entry.value, (VirtualSeqIter, VirtualEnumIter)):
                vsi = entry.value
                idx = b.load(self._viter_idx[vsi], ty=Ty.L)
                if isinstance(vsi, VirtualSeqIter) and vsi.sliced:
                    need_mat, skip_mat = self._cont(cold=True), self._cont(cold=True)
                    b.jnz(b.cmp('cnel', idx, -2, ty=Ty.W), need_mat, skip_mat)
                    b.block(need_mat, cold=True)
                    end_v = b.load(self._viter_end[vsi], ty=Ty.L)
                    sl_helper = (
                        'paal_make_bytes_slice_iter_steal' if vsi.kind is bytes else
                        'paal_make_tuple_slice_iter_steal' if vsi.kind is tuple else
                        'paal_make_list_slice_iter_steal'
                    )
                    it = check.not_none(b.call(
                        self.helper(sl_helper),
                        [(Ty.L, self._val(vsi.args[0])), (Ty.L, idx), (Ty.L, end_v)],
                        ty=Ty.L,
                    ))
                    b.store(MirConst(-2), self._viter_idx[vsi], ty=Ty.L)
                    ok = self._cont(cold=True)
                    b.jnz_nonnull(it, ok, self._out_of_memory())
                    b.block(ok, cold=True)
                    b.store(b.sr_steal(it), self._slot(self._nlp + depth), ty=Ty.L)
                    b.jmp(skip_mat)
                    b.block(skip_mat, cold=True)
                    continue

                # Always materialize a real iterator object (not 3.15's `(seq, TagInt(idx))` virtual-iterator pair):
                # `VirtualSeqIter` accepts `list`/`tuple` subclasses whose `_tp_iteritem` is NULL (e.g. Django
                # `NodeList`), and exhausted iterators carry `idx < 0`, either of which crashes
                # `_PyForIter_VirtualIteratorNext` on resume.
                if isinstance(vsi, VirtualEnumIter):
                    helper_name = 'paal_make_enum_iter_steal'

                elif vsi.reverse:
                    helper_name = 'paal_make_rev_iter_steal'

                else:
                    helper_name = 'paal_make_seq_iter_steal'

                it = check.not_none(b.call(
                    self.helper(helper_name),
                    [(Ty.L, self._val(vsi.args[0])), (Ty.L, idx)],
                    ty=Ty.L,
                ))
                ok = self._cont(cold=True)
                b.jnz_nonnull(it, ok, self._out_of_memory())
                b.block(ok, cold=True)
                b.store(b.sr_steal(it), self._slot(self._nlp + depth), ty=Ty.L)

            elif isinstance(entry.value, VirtualDictIter):
                vdi = entry.value
                pos = b.load(self._vdict_pos[vdi], ty=Ty.L)
                used = b.load(self._vdict_used[vdi], ty=Ty.L)
                rem = b.load(self._vdict_rem[vdi], ty=Ty.L)
                it = check.not_none(b.call(
                    self.helper('paal_make_dict_iter_steal'),
                    [(Ty.L, self._val(vdi.args[0])), (Ty.W, MirConst(vdi.mode | (4 if vdi.frozen else 0))),
                     (Ty.L, pos), (Ty.L, used), (Ty.L, rem)],
                    ty=Ty.L,
                ))
                ok = self._cont(cold=True)
                b.jnz_nonnull(it, ok, self._out_of_memory())
                b.block(ok, cold=True)
                b.store(b.sr_steal(it), self._slot(self._nlp + depth), ty=Ty.L)

            elif isinstance(entry.value, VirtualSetIter):
                vsi_s = entry.value
                pos = b.load(self._vset_pos[vsi_s], ty=Ty.L)
                used = b.load(self._vset_used[vsi_s], ty=Ty.L)
                rem = b.load(self._vset_rem[vsi_s], ty=Ty.L)
                it = check.not_none(b.call(
                    self.helper('paal_make_set_iter_steal'),
                    [(Ty.L, self._val(vsi_s.args[0])), (Ty.L, pos), (Ty.L, used), (Ty.L, rem)],
                    ty=Ty.L,
                ))
                ok = self._cont(cold=True)
                b.jnz_nonnull(it, ok, self._out_of_memory())
                b.block(ok, cold=True)
                b.store(b.sr_steal(it), self._slot(self._nlp + depth), ty=Ty.L)

            elif isinstance(entry.value, VirtualTupleIter):
                vti = entry.value
                idx = b.load(self._viter_idx[vti], ty=Ty.L)
                scratch = self.scratch
                for i, a in enumerate(vti.args):
                    b.store(self._val(a), b.add(scratch, 8 * i), ty=Ty.L)
                tup = check.not_none(b.call(
                    self.helper('ll_make_tuple_steal'),
                    [(Ty.L, scratch), (Ty.L, MirConst(len(vti.args))), (Ty.L, b.tid)],
                    ty=Ty.L,
                ))
                tup_ok = self._cont(cold=True)
                b.jnz_nonnull(tup, tup_ok, self._out_of_memory())
                b.block(tup_ok, cold=True)
                helper_name = 'paal_make_rev_iter_steal' if vti.reverse else 'paal_make_seq_iter_steal'
                it = check.not_none(b.call(
                    self.helper(helper_name),
                    [(Ty.L, b.sr_steal(tup)), (Ty.L, idx)],
                    ty=Ty.L,
                ))
                ok = self._cont(cold=True)
                b.jnz_nonnull(it, ok, self._out_of_memory())
                b.block(ok, cold=True)
                b.store(b.sr_steal(it), self._slot(self._nlp + depth), ty=Ty.L)

            elif isinstance(entry.value, VirtualRangeIter):
                vri = entry.value
                cur = b.load(self._vrange_cur[vri], ty=Ty.L)
                rem = b.load(self._vrange_rem[vri], ty=Ty.L)
                step_v: MirValue = (
                    MirConst(vri.args[2].value)
                    if isinstance(vri.args[2], ConstInt)
                    else b.load(self._vrange_step[vri], ty=Ty.L)
                )
                it = check.not_none(b.call(
                    self.helper('paal_make_range_iter'),
                    [(Ty.L, cur), (Ty.L, rem), (Ty.L, step_v)],
                    ty=Ty.L,
                ))
                ok = self._cont(cold=True)
                b.jnz_nonnull(it, ok, self._out_of_memory())
                b.block(ok, cold=True)
                b.store(b.sr_steal(it), self._slot(self._nlp + depth), ty=Ty.L)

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
        self.emit_unlock_all_array_locks()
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

        if self._fl is not None:
            return self._fl.slot(index)
        return self._b.add(self._lp, index * 8)

    def _set_sp(self, depth: int) -> None:
        """The frame's stack pointer: its operand stack is `depth` entries, as far as anything looking can tell."""

        if self._fl is not None:
            return
        self._b.set_stacktop(self._nlp + depth)

    def _deferred_tuple_cell(self, tup: tuple[ta.Any, ...]) -> int:
        key = id(tup)
        addr = self._deferred_tuple_cells.get(key)
        if addr is None:
            cell = _rt.RawWords(1)
            addr = cell.addr
            self._deferred_tuple_cells[key] = addr
            self.deferred_tuples.append((cell, tup))
        return addr

    def _pinned(self, obj: ta.Any) -> MirValue:
        # an object the code names by address - a constant of the code's, a singleton - as a tagged stack reference,
        # declared immortal when it is: this build interns and immortalizes every constant but a nested code
        # object, and what is immortal needs no reference taken where it is returned or stored (docs/56)
        if self._synth_tuples and id(obj) in self._synth_tuples and not self.relocating:
            cell_addr = self._deferred_tuple_cell(obj)
            return self._b.sr_borrow(self._b.load(self._b.copy(cell_addr), ty=Ty.L))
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

    def _float_binary(
            self,
            op: str,
            left: MirValue,
            right: MirValue,
            miss: str,
            *,
            const_right: float | None = None,
    ) -> MirValue:
        # One float operation on two doubles, exactly as float's own slot computes it (docs/48). Division misses on
        # a zero divisor (+0.0 or -0.0, as float_div tests it) so that the interpreter raises; power fast-paths
        # common constant exponents (0.5, -0.5, -1.5, 2.0, -1.0, 3.0) with inline hardware sqrtd/mul/div and
        # falls back to paal_float_pow otherwise. A miss goes to `miss`, nothing taken.
        b = self._b
        if op in ('add', 'sub', 'mul'):
            return {'add': b.add, 'sub': b.sub, 'mul': b.mul}[op](left, right, ty=Ty.D)

        if op in ('min', 'max'):
            take_r, take_l, done = self._cont(), self._cont(), self._cont()
            b.jnz(b.cmp('cltd' if op == 'min' else 'cgtd', right, left, ty=Ty.W), take_r, take_l)
            b.block(take_r)
            b.jmp(done)
            b.block(take_l)
            b.jmp(done)
            b.block(done)
            out_fmm = b.tmp()
            b.emit(MirPhi(out_fmm, Ty.D, ((take_r, right), (take_l, left))))
            return out_fmm

        ok = self._cont()
        if op == 'div':
            # nonzero: any bit but the sign set (a 0.0 constant would be a relocation into a data section)
            magnitude = b.and_(b.bits(right), 0x7FFF_FFFF_FFFF_FFFF)
            b.jnz(b.cmp('cnel', magnitude, 0, ty=Ty.W), ok, miss)
            b.block(ok)
            return b.div(left, right, ty=Ty.D)

        check.state(op == 'pow', op)
        if const_right in (0.5, -0.5, -1.5):
            # Strictly positive finite double: bit pattern in [1, 0x7fef_ffff_ffff_ffff].
            bits = b.bits(left)
            b.jnz(b.cmp('cultl', b.sub(bits, 1), 0x7FEF_FFFF_FFFF_FFFF, ty=Ty.W), ok, miss)
            b.block(ok)
            sq = b.sqrtd(left)
            if const_right == 0.5:
                return sq
            one = b.load(id(_ONE_FLOAT) + _FLOAT['fval_offset'], ty=Ty.D)
            if const_right == -0.5:
                return b.div(one, sq, ty=Ty.D)
            res = b.div(one, b.mul(left, sq, ty=Ty.D), ty=Ty.D)
            fin = self._cont()
            b.jnz(b.cmp('cultl', b.bits(res), 0x7FF0_0000_0000_0000, ty=Ty.W), fin, miss)
            b.block(fin)
            return res

        if const_right in (2.0, 3.0):
            res = b.mul(left, left, ty=Ty.D)
            if const_right == 3.0:
                res = b.mul(res, left, ty=Ty.D)
            abs_bits = b.and_(b.bits(res), 0x7FFF_FFFF_FFFF_FFFF)
            b.jnz(b.cmp('cultl', abs_bits, 0x7FF0_0000_0000_0000, ty=Ty.W), ok, miss)
            b.block(ok)
            return res

        if const_right == -1.0:
            mag = b.and_(b.bits(left), 0x7FFF_FFFF_FFFF_FFFF)
            b.jnz(b.cmp('cnel', mag, 0, ty=Ty.W), ok, miss)
            b.block(ok)
            one = b.load(id(_ONE_FLOAT) + _FLOAT['fval_offset'], ty=Ty.D)
            res = b.div(one, left, ty=Ty.D)
            fin = self._cont()
            abs_bits = b.and_(b.bits(res), 0x7FFF_FFFF_FFFF_FFFF)
            b.jnz(b.cmp('cultl', abs_bits, 0x7FF0_0000_0000_0000, ty=Ty.W), fin, miss)
            b.block(fin)
            return res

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

    def subtype_table(self, op: GuardVersionSet) -> int:
        key = (
            id(op.base), op.attr, op.kind, op.offset, op.member_kind, id(op.method_func), op.mask, op.extra_checks,
        )
        addr = self._subtype_tables.get(key)
        if addr is None:
            addr = self.words.words((op.mask + 1) // 2, 0)
            populate_version_table(addr, op.versions, op.mask)
            self._subtype_tables[key] = addr
        return addr

    def _out_of_memory(self) -> str:
        # an allocation that failed where there is no way back (the frame's operand stack is not what the
        # interpreter would have): the process ends - docs/74
        if self._oom is None:
            self._oom = self._cont(cold=True)
        return self._oom

    def _box(self, raw: MirValue, rep: Rep) -> MirValue:
        """A new object for a machine number: an owned `PyObject *`."""

        b = self._b
        cold = bool(b.cur_block and b.cur_block.cold)
        if rep is Rep.INT:
            if isinstance(raw, MirConst) and _SMALL_INT_LO <= raw.value < _SMALL_INT_HI:
                return MirConst(_OBJ.small_int_addr(raw.value))
            obj = b.call(self._fn('PyLong_FromSsize_t'), [(Ty.L, raw)], ty=Ty.L)

        elif not cold:
            if not self.inline_fast and self.can_resolve_helper('ll_box_float'):
                return check.not_none(b.call(
                    self.helper('ll_box_float'),
                    [(Ty.D, raw), (Ty.L, self._tstate), (Ty.L, b.tid)],
                    ty=Ty.L,
                ))
            fast = check.not_none(emit_inline(
                _ll_box_float_freelist_inline,
                b,
                {},
                [
                    (raw, _LL_MTYPES['f64']),
                    (self._tstate, _LL_MTYPES['ptr']),
                    (b.tid, _LL_MTYPES['u64']),
                ],
                arch=self._arch,
                label_prefix=self._cont(),
            ))
            fast_blk = check.not_none(b.cur_block).label
            done, slow = self._cont(), self._cont(cold=True)
            b.jnz_nonnull(fast, done, slow)
            b.block(slow, cold=True)
            slow_obj = check.not_none(b.call(self._fn('PyFloat_FromDouble'), [(Ty.D, raw)], ty=Ty.L))
            ok = self._cont(cold=True)
            b.jnz_nonnull(slow_obj, ok, self._out_of_memory())
            b.block(ok, cold=True)
            b.jmp(done)
            b.block(done)
            out = b.tmp()
            b.emit(MirPhi(out, Ty.L, ((fast_blk, fast), (ok, slow_obj))))
            return out

        else:
            obj = b.call(self._fn('PyFloat_FromDouble'), [(Ty.D, raw)], ty=Ty.L)

        obj = check.not_none(obj)
        ok = self._cont(cold=cold)
        b.jnz_nonnull(obj, ok, self._out_of_memory())
        b.block(ok, cold=cold)
        return obj

    def _box_int_sr(self, raw: MirValue) -> MirValue:
        """Box a machine int into an owned `PyStackRef`, fast-pathing CPython's immortal small ints & ints freelist."""

        b = self._b
        if isinstance(raw, MirConst) and _SMALL_INT_LO <= raw.value < _SMALL_INT_HI:
            return b.sr_pinned(_OBJ.small_int_addr(raw.value), immortal=True)
        cold = bool(b.cur_block and b.cur_block.cold)
        fast, non_small, done = self._cont(cold=cold), self._cont(cold=True), self._cont(cold=cold)
        b.jnz(b.cmp('cultl', b.sub(raw, _SMALL_INT_LO), _SMALL_INT_COUNT, ty=Ty.W), fast, non_small)
        b.block(fast, cold=cold)
        addr = b.add(_SMALL_INT_ZERO, b.mul(raw, _SMALL_INT_STRIDE))
        r_fast = b.or_(addr, _OBJ.stackref_tag_refcnt)
        b.jmp(done)
        b.block(non_small, cold=True)
        if self.can_resolve_helper('ll_box_int_nonsmall'):
            r_slow = check.not_none(b.call(
                self.helper('ll_box_int_nonsmall'),
                [(Ty.L, raw), (Ty.L, self._tstate), (Ty.L, b.tid)],
                ty=Ty.L,
            ))
            b.jmp(done)
            b.block(done, cold=cold)
            out = b.tmp()
            b.emit(MirPhi(out, Ty.L, ((fast, r_fast), (non_small, r_slow))))
            return out

        if not cold:
            fl_obj = check.not_none(emit_inline(
                _ll_box_int_freelist_inline,
                b,
                {},
                [
                    (raw, _LL_MTYPES['i64']),
                    (self._tstate, _LL_MTYPES['ptr']),
                    (b.tid, _LL_MTYPES['u64']),
                ],
                arch=self._arch,
                label_prefix=self._cont(cold=True),
            ))
            fl_sr = b.sr_steal(fl_obj)
            fl_blk = check.not_none(b.cur_block).label
            slow_c = self._cont(cold=True)
            b.jnz_nonnull(fl_obj, done, slow_c)
            b.block(slow_c, cold=True)
            obj = check.not_none(b.call(self._fn('PyLong_FromSsize_t'), [(Ty.L, raw)], ty=Ty.L))
            ok = self._cont(cold=True)
            b.jnz_nonnull(obj, ok, self._out_of_memory())
            b.block(ok, cold=True)
            r_slow = b.sr_steal(obj)
            b.jmp(done)
            b.block(done, cold=cold)
            out = b.tmp()
            b.emit(MirPhi(out, Ty.L, ((fast, r_fast), (fl_blk, fl_sr), (ok, r_slow))))
            return out

        obj = check.not_none(b.call(self._fn('PyLong_FromSsize_t'), [(Ty.L, raw)], ty=Ty.L))
        ok = self._cont(cold=True)
        b.jnz_nonnull(obj, ok, self._out_of_memory())
        b.block(ok, cold=True)
        r_slow = b.sr_steal(obj)
        b.jmp(done)
        b.block(done, cold=cold)
        out = b.tmp()
        b.emit(MirPhi(out, Ty.L, ((fast, r_fast), (ok, r_slow))))
        return out

    def _bool_ref(self, flag: MirValue) -> MirValue:
        # True or False for a flag, as an immortal tagged stack reference: the flag made a clean 0 or 1, and the
        # singleton's address picked by arithmetic (false + flag * (true - false)) - no branch, no call
        b = self._b
        norm = b.cmp('cnew', flag, 0, ty=Ty.L)
        addr = b.add(_PY_FALSE_ADDR, b.mul(norm, _PY_TRUE_ADDR - _PY_FALSE_ADDR))
        return b.or_(addr, _OBJ.stackref_tag_refcnt)

    def _materialize_virtual(
            self,
            v: VirtualTuple | VirtualList | VirtualDict | VirtualEmptyDict | VirtualBoundMethod | VirtualRecord,
    ) -> MirValue:
        b = self._b
        cold = bool(b.cur_block and b.cur_block.cold)
        if isinstance(v, VirtualRecord):
            if self._virt_cache is not None and v in self._virt_cache:
                return b.sr_dup(self._virt_cache[v])

            def _materialize_vr_body(fargs: ta.Sequence[Value]) -> MirValue:
                ctor = v.ctor
                if ctor is None:
                    cls_t = check.not_none(v.type)
                    cls_ptr = MirConst(id(cls_t))
                    tp_alloc = b.load(MirConst(id(cls_t) + _LL['type_alloc_offset']), ty=Ty.L)
                    made = check.not_none(b.call(tp_alloc, [(Ty.L, cls_ptr), (Ty.L, MirConst(0))], ty=Ty.L))
                    ok = self._cont(cold=cold)
                    b.jnz_nonnull(made, ok, self._out_of_memory())
                    b.block(ok, cold=cold)
                    for (off, kind, _), a in zip(v.alloc_stores, fargs, strict=True):
                        addr = b.add(made, off)
                        if kind == 'obj':
                            ptr: MirValue
                            if a.rep in (Rep.INT, Rep.FLOAT):
                                ptr = self._box(self._val(a), a.rep)
                            elif a.rep is Rep.BOOL:
                                ptr = b.sr_as_obj_steal(self._bool_ref(self._val(a)))
                            elif isinstance(a, (VirtualRecord, VirtualTuple, VirtualList, VirtualDict)):
                                ptr = b.sr_as_obj_steal(self._materialize_virtual(a))
                            elif isinstance(a, (Const, BoxBool)):
                                ptr = b.sr_as_obj_steal(self._val(a))
                            else:
                                ptr = self._obj(a)
                                b.incref(ptr)
                            b.store(ptr, addr, ty=Ty.L)
                        elif kind == 'bool':
                            b.store(self._val(a), addr, ty=Ty.W, op='storeb')
                        elif kind == 'f64':
                            b.store(self._val(a), addr, ty=Ty.D)
                        elif kind == 'f32':
                            b.store(b.truncd(self._val(a)), addr, ty=Ty.S)
                        elif kind in ('i64', 'u64'):
                            b.store(self._val(a), addr, ty=Ty.L)
                        elif kind in ('i8', 'u8'):
                            b.store(self._val(a), addr, ty=Ty.W, op='storeb')
                        elif kind in ('i16', 'u16'):
                            b.store(self._val(a), addr, ty=Ty.W, op='storeh')
                        elif kind in ('i32', 'u32'):
                            b.store(self._val(a), addr, ty=Ty.W)
                        else:
                            raise ValueError(f'unknown alloc_store kind: {kind!r}')
                    return b.sr_steal(made)

                callee = self._obj(v.args[0])
                scratch = self.scratch
                boxed_temps: list[MirValue] = []
                vr_srs: list[MirValue] = []
                for a in fargs:
                    vr_sr: MirValue
                    if a.rep in (Rep.INT, Rep.FLOAT):
                        vr_sr = b.sr_steal(self._box(self._val(a), a.rep))
                        boxed_temps.append(vr_sr)

                    elif a.rep is Rep.BOOL:
                        vr_sr = self._bool_ref(self._val(a))

                    elif isinstance(a, (VirtualRecord, VirtualTuple, VirtualList, VirtualDict)):
                        vr_sr = self._materialize_virtual(a)
                        boxed_temps.append(vr_sr)

                    elif isinstance(a, (Const, Null, BoxBool)):
                        vr_sr = self._val(a)

                    else:
                        vr_sr = b.sr_borrow(self._val(a))

                    vr_srs.append(vr_sr)

                for k, vr_sr in enumerate(vr_srs):
                    b.store(vr_sr, b.add(scratch, 8 * k), ty=Ty.L)
                made = check.not_none(b.call(
                    self.helper('ll_alloc_dataclass_unchecked'),
                    [(Ty.L, self._tstate), (Ty.L, callee), (Ty.L, scratch),
                     (Ty.L, MirConst(ctor.nfields)), (Ty.L, MirConst(ctor.stores_addr))],
                    ty=Ty.L,
                ))
                for t in boxed_temps:
                    b.sr_close(t)
                ok = self._cont(cold=cold)
                b.jnz_nonnull(made, ok, self._out_of_memory())
                b.block(ok, cold=cold)
                return b.sr_steal(made)

            res: MirValue
            if v.nullable:
                is_none_val = self._val(v.args[1])
                b_none_lbl = self._cont(cold=cold)
                b_mat_lbl = self._cont(cold=cold)
                b_join_lbl = self._cont(cold=cold)
                b.jnz(is_none_val, b_none_lbl, b_mat_lbl)
                b.block(b_none_lbl, cold=cold)
                none_sr = self._pinned(None)
                b.jmp(b_join_lbl)
                b.block(b_mat_lbl, cold=cold)
                saved_vc = self._virt_cache
                self._virt_cache = None
                try:
                    made_sr = _materialize_vr_body(v.args[2:])
                finally:
                    self._virt_cache = saved_vc
                mat_end_lbl = check.not_none(b.cur_block).label
                b.jmp(b_join_lbl)
                b.block(b_join_lbl, cold=cold)
                res_t = b.tmp()
                b.emit(MirPhi(res_t, Ty.L, ((b_none_lbl, none_sr), (mat_end_lbl, made_sr))))
                res = res_t
            else:
                res = _materialize_vr_body(v.args[1:])
            if self._virt_cache is not None:
                self._virt_cache[v] = res
            return res

        if isinstance(v, VirtualList):
            if self._virt_cache is not None and v in self._virt_cache:
                return b.sr_dup(self._virt_cache[v])

            def _materialize_vl_body(elems: ta.Sequence[Value]) -> MirValue:
                n_el = len(elems)
                if n_el == 0:
                    made_l = check.not_none(b.call(self.helper('PyList_New'), [(Ty.L, MirConst(0))], ty=Ty.L))
                    ok_l = self._cont(cold=cold)
                    b.jnz_nonnull(made_l, ok_l, self._out_of_memory())
                    b.block(ok_l, cold=cold)
                    return b.sr_steal(made_l)

                vl_srs: list[MirValue] = []
                for a in elems:
                    el_sr: MirValue
                    if a.rep in (Rep.INT, Rep.FLOAT):
                        el_sr = b.sr_steal(self._box(self._val(a), a.rep))
                    elif a.rep is Rep.BOOL:
                        el_sr = self._bool_ref(self._val(a))
                    elif isinstance(a, (VirtualRecord, VirtualTuple, VirtualList, VirtualDict)):
                        el_sr = self._materialize_virtual(a)
                    elif isinstance(a, (Const, Null, BoxBool)):
                        el_sr = self._val(a)
                    else:
                        el_sr = b.sr_borrow(self._val(a))
                    vl_srs.append(el_sr)
                scratch = self.scratch
                for i_el, sr_el in enumerate(vl_srs):
                    b.store(sr_el, b.add(scratch, 8 * i_el), ty=Ty.L)
                made_l = check.not_none(b.call(
                    self.helper('ll_make_list_steal'),
                    [(Ty.L, scratch), (Ty.L, MirConst(n_el)), (Ty.L, b.tid)],
                    ty=Ty.L,
                ))
                ok_l = self._cont(cold=cold)
                b.jnz_nonnull(made_l, ok_l, self._out_of_memory())
                b.block(ok_l, cold=cold)
                return b.sr_steal(made_l)

            res_vl: MirValue
            if v.nullable:
                is_none_vl = self._val(v.args[0])
                b_none_l = self._cont(cold=cold)
                b_mat_l = self._cont(cold=cold)
                b_join_l = self._cont(cold=cold)
                b.jnz(is_none_vl, b_none_l, b_mat_l)
                b.block(b_none_l, cold=cold)
                none_sr_l = self._pinned(None)
                b.jmp(b_join_l)
                b.block(b_mat_l, cold=cold)
                saved_vc = self._virt_cache
                self._virt_cache = None
                try:
                    made_sr_l = _materialize_vl_body(v.args[1:])
                finally:
                    self._virt_cache = saved_vc
                mat_end_l = check.not_none(b.cur_block).label
                b.jmp(b_join_l)
                b.block(b_join_l, cold=cold)
                res_tl = b.tmp()
                b.emit(MirPhi(res_tl, Ty.L, ((b_none_l, none_sr_l), (mat_end_l, made_sr_l))))
                res_vl = res_tl
            else:
                res_vl = _materialize_vl_body(v.args)
            if self._virt_cache is not None:
                self._virt_cache[v] = res_vl
            return res_vl

        if isinstance(v, VirtualDict):
            if self._virt_cache is not None and v in self._virt_cache:
                return b.sr_dup(self._virt_cache[v])

            def _materialize_vd_body(kv_args: ta.Sequence[Value]) -> MirValue:
                n_pairs = len(kv_args) // 2
                if n_pairs == 0:
                    made_d = check.not_none(b.call(self.helper('PyDict_New'), [], ty=Ty.L))
                    ok_d = self._cont(cold=cold)
                    b.jnz_nonnull(made_d, ok_d, self._out_of_memory())
                    b.block(ok_d, cold=cold)
                    return b.sr_steal(made_d)

                vd_temps: list[MirValue] = []
                vd_srs: list[MirValue] = []
                for a in kv_args:
                    d_sr: MirValue
                    if a.rep in (Rep.INT, Rep.FLOAT):
                        d_sr = b.sr_steal(self._box(self._val(a), a.rep))
                        vd_temps.append(d_sr)
                    elif a.rep is Rep.BOOL:
                        d_sr = self._bool_ref(self._val(a))
                    elif isinstance(a, (VirtualRecord, VirtualTuple, VirtualList, VirtualDict)):
                        d_sr = self._materialize_virtual(a)
                        vd_temps.append(d_sr)
                    elif isinstance(a, (Const, Null, BoxBool)):
                        d_sr = self._val(a)
                    else:
                        d_sr = b.sr_borrow(self._val(a))
                    vd_srs.append(d_sr)
                scratch = self.scratch
                for i_kv, sr_kv in enumerate(vd_srs):
                    b.store(sr_kv, b.add(scratch, 8 * i_kv), ty=Ty.L)
                made_d = check.not_none(b.call(
                    self.helper('paal_build_map'),
                    [(Ty.L, scratch), (Ty.W, MirConst(n_pairs))],
                    ty=Ty.L,
                ))
                for t in vd_temps:
                    b.sr_close(t)
                ok_d = self._cont(cold=cold)
                b.jnz_nonnull(made_d, ok_d, self._out_of_memory())
                b.block(ok_d, cold=cold)
                return b.sr_steal(made_d)

            res_vd: MirValue
            if v.nullable:
                is_none_vd = self._val(v.args[0])
                b_none_d = self._cont(cold=cold)
                b_mat_d = self._cont(cold=cold)
                b_join_d = self._cont(cold=cold)
                b.jnz(is_none_vd, b_none_d, b_mat_d)
                b.block(b_none_d, cold=cold)
                none_sr_d = self._pinned(None)
                b.jmp(b_join_d)
                b.block(b_mat_d, cold=cold)
                saved_vc = self._virt_cache
                self._virt_cache = None
                try:
                    made_sr_d = _materialize_vd_body(v.args[1:])
                finally:
                    self._virt_cache = saved_vc
                mat_end_d = check.not_none(b.cur_block).label
                b.jmp(b_join_d)
                b.block(b_join_d, cold=cold)
                res_td = b.tmp()
                b.emit(MirPhi(res_td, Ty.L, ((b_none_d, none_sr_d), (mat_end_d, made_sr_d))))
                res_vd = res_td
            else:
                res_vd = _materialize_vd_body(v.args)
            if self._virt_cache is not None:
                self._virt_cache[v] = res_vd
            return res_vd

        if isinstance(v, VirtualEmptyDict):
            made = check.not_none(b.call(self.helper('PyDict_New'), [], ty=Ty.L))
            ok = self._cont(cold=cold)
            b.jnz_nonnull(made, ok, self._out_of_memory())
            b.block(ok, cold=cold)
            return b.sr_steal(made)

        if isinstance(v, VirtualBoundMethod):
            made = check.not_none(b.call(
                self.helper('PyMethod_New'),
                [(Ty.L, self._obj(v.args[0])), (Ty.L, self._obj(v.args[1]))],
                ty=Ty.L,
            ))
            ok = self._cont(cold=cold)
            b.jnz_nonnull(made, ok, self._out_of_memory())
            b.block(ok, cold=cold)
            return b.sr_steal(made)

        if self._virt_cache is not None and v in self._virt_cache:
            return b.sr_dup(self._virt_cache[v])
        n = len(v.args)
        if n == 0:
            return self._pinned(())
        scratch = self.scratch
        vt_srs: list[MirValue] = []
        for a in v.args:
            sr: MirValue
            if a.rep in (Rep.INT, Rep.FLOAT):
                sr = b.sr_steal(self._box(self._val(a), a.rep))

            elif a.rep is Rep.BOOL:
                sr = self._bool_ref(self._val(a))

            elif isinstance(a, (VirtualRecord, VirtualTuple, VirtualList, VirtualDict)):
                sr = self._materialize_virtual(a)

            elif isinstance(a, (Const, Null, BoxBool)):
                sr = self._val(a)

            else:
                sr = b.sr_borrow(self._val(a))

            vt_srs.append(sr)

        for i, sr in enumerate(vt_srs):
            b.store(sr, b.add(scratch, 8 * i), ty=Ty.L)
        made = check.not_none(b.call(
            self.helper('ll_make_tuple_steal'),
            [(Ty.L, scratch), (Ty.L, MirConst(n)), (Ty.L, b.tid)],
            ty=Ty.L,
        ))
        ok = self._cont(cold=cold)
        b.jnz_nonnull(made, ok, self._out_of_memory())
        b.block(ok, cold=cold)
        res_vt = b.sr_steal(made)
        if self._virt_cache is not None:
            self._virt_cache[v] = res_vt
        return res_vt

    def _frame_form(self, entry: StackEntry, objects: ta.Mapping[int, MirValue] | None = None) -> MirValue:
        """
        A stack entry as its frame slot holds it: an owned reference as it is, a borrowed one tagged. `objects`: the
        references pending locals have just been given, for an entry that is a borrow of one.
        """

        v = entry.value
        if entry.local is not None:
            return self._b.sr_borrow(check.not_none(objects)[entry.local])
        if isinstance(v, (VirtualTuple, VirtualList, VirtualDict, VirtualEmptyDict, VirtualBoundMethod, VirtualRecord)):
            return self._materialize_virtual(v)
        if isinstance(v, (VirtualSeqIter, VirtualEnumIter, VirtualDictIter, VirtualSetIter)):
            return self._val(v.args[0])
        if isinstance(v, (VirtualRangeIter, VirtualTupleIter)):
            return self._pinned(None)
        if v.rep is Rep.INT or v.rep is Rep.FLOAT:
            return self._b.sr_steal(self._box(self._val(v), v.rep))
        if v.rep is Rep.BOOL:
            return self._bool_ref(self._val(v))
        if entry.dup:
            return self._b.sr_dup(self._val(v))
        if entry.owned or isinstance(v, (Const, Null, BoxBool)):
            return self._val(v)
        return self._b.sr_borrow(self._val(v))

    # the frame

    def _sync(self, state: FrameState, objects: ta.Mapping[int, MirValue] | None = None) -> None:
        """Bring the frame's operand stack up to `state`, and the stack pointer."""

        for depth, entry in enumerate(state.stack):
            slot = self._nlp + depth
            if self._held.get(slot) == entry:
                continue
            self._store_viter_slot(slot, entry, self._frame_form(entry, objects))
            self._held[slot] = entry

        self._set_sp(len(state.stack))

    def _forget_from(self, depth: int) -> None:
        for slot in [s for s in self._held if s >= self._nlp + depth]:
            del self._held[slot]

    @staticmethod
    def _top_leave_body_key(state: FrameState, held: ta.Mapping[int, StackEntry], refill: _Refill | None) -> ta.Any:
        return (
            tuple((e.value.number, e.owned, e.local, e.dup) for e in state.stack),
            tuple((idx, v.number) for idx, v in state.pending),
            tuple((idx, v.number) for idx, v in state.live),
            tuple(v.number for v in state.drops),
            tuple(sorted((slot, e.value.number, e.owned, e.local, e.dup) for slot, e in held.items())),
            refill,
        )

    def _leave(self, state: FrameState, refill: _Refill | None = None) -> str:
        """The label of the block that hands the frame to the interpreter at `state`."""

        if (callee := state.callee) is not None:
            chain = callee.chain()
            outermost = chain[0]
            base = len(state.stack) - outermost.window
            held = {
                slot: entry
                for slot, entry in self._held.items()
                if slot - self._nlp < base
                and state.stack[slot - self._nlp] == entry
            }
            held_sig = tuple(sorted((slot, e.value.number, e.owned, e.local, e.dup) for slot, e in held.items()))
            if not callee.done:
                key: ta.Any = (
                    'ru',
                    outermost.resumed.number,
                    outermost.window,
                    outermost.quiet,
                    id(outermost.func),
                    state.instr.offset,
                    tuple((e.value.number, e.owned, e.local, e.dup) for e in state.stack),
                    tuple((idx, v.number) for idx, v in state.pending),
                    tuple((idx, v.number) for idx, v in state.live),
                    tuple(v.number for v in state.drops),
                    held_sig,
                    refill,
                )
            else:
                chain_sig = tuple(
                    (
                        id(cf.func),
                        cf.instr.offset,
                        cf.instr.resume_offset,
                        tuple(v.number if v is not None else -1 for v in cf.locals),
                        tuple((e.value.number, e.owned, e.local, e.dup) for e in cf.stack),
                        cf.next_offset,
                        cf.push_null,
                        cf.discard_result,
                        cf.ctor_inst.number if cf.ctor_inst is not None else -1,
                    )
                    for cf in chain
                )
                key = (
                    'rd',
                    outermost.resumed.number,
                    outermost.window,
                    outermost.quiet,
                    state.instr.offset,
                    tuple((e.value.number, e.owned, e.local, e.dup) for e in state.stack),
                    tuple((idx, v.number) for idx, v in state.pending),
                    tuple((idx, v.number) for idx, v in state.live),
                    tuple(v.number for v in state.drops),
                    held_sig,
                    refill,
                    chain_sig,
                )
        else:
            held = {
                slot: entry for slot, entry in self._held.items()
                if slot - self._nlp < len(state.stack) and state.stack[slot - self._nlp] == entry
            }
            key = ('top', state.instr.resume_offset, self._top_leave_body_key(state, held, refill))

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
        if self._fl is not None:
            self._fl.emit_resume_exit(state)
            return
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
                [(Ty.L, self._slot(self._nlp + landing.level)), (Ty.L, MirConst(above))],
                ty=None,
            )

        for entry in state.stack[landing.level:]:
            if isinstance(entry.value, VirtualTupleIter):
                for a in entry.value.args:
                    b.sr_xclose(self._val(a))

        if state.drops:
            self._set_sp(landing.level)
            for v in state.drops:
                b.sr_xclose(self._val(v))

        slot = landing.level
        if landing.lasti is not None:
            # (as the interpreter's unwinder pushes it: the instruction's index, a tagged int)
            b.store(MirConst(_OBJ.tag_int(landing.lasti // _OBJ.codeunit_size)), self._slot(self._nlp + slot), ty=Ty.L)
            slot += 1

        handled = check.not_none(b.call(
            self.helper('paal_exc_info_value'),
            [(Ty.L, self._tstate)],
            ty=Ty.L,
        ))
        b.store(b.sr_steal(handled), self._slot(self._nlp + slot), ty=Ty.L)
        b.store(self._pinned(None), self._slot(self._nlp + slot + 1), ty=Ty.L)
        self._set_sp(slot + 2)
        b.jmp(self._label(landing.entry))

    def _materialize(
            self,
            index: int,
            raw: MirValue,
            rep: Rep,
            live: MirValue | None = None,
            *,
            load_result: bool = True,
    ) -> MirValue | None:
        """
        Pending local `index` gets its object (see MaterializeLocal): the reference its slot ends up holding.
        `live`: the flag that says whether the number is the local's value at all - nothing is done where it is not.
        """

        # The runtime's (`paal/llpy/containers.py`: the slot's own object where it is this number already, else a new
        # one in its place): one call here, at every way out of the code for every local so held.
        b = self._b
        addr = self._slot(index)
        if live is not None:
            cold = bool(b.cur_block and b.cur_block.cold)
            is_live, done = self._cont(cold=cold), self._cont(cold=cold)
            b.jnz(live, is_live, done)
            b.block(is_live, cold=cold)
            if rep is Rep.INT:
                b.call(
                    self.helper('ll_local_int'),
                    [(Ty.L, addr), (Ty.L, raw), (Ty.L, self._tstate), (Ty.L, b.tid)],
                    ty=None,
                )
            else:
                b.call(
                    self.helper('ll_local_float'),
                    [(Ty.L, addr), (Ty.D, raw), (Ty.L, self._tstate), (Ty.L, b.tid)],
                    ty=None,
                )

            b.jmp(done)
            b.block(done, cold=cold)

        elif rep is Rep.INT:
            b.call(
                self.helper('ll_local_int'),
                [(Ty.L, addr), (Ty.L, raw), (Ty.L, self._tstate), (Ty.L, b.tid)],
                ty=None,
            )

        else:
            b.call(
                self.helper('ll_local_float'),
                [(Ty.L, addr), (Ty.D, raw), (Ty.L, self._tstate), (Ty.L, b.tid)],
                ty=None,
            )

        return b.load(addr, ty=Ty.L) if load_result else None

    def _materialize_vr(
            self,
            index: int,
            vr: VirtualRecord | VirtualTuple | VirtualList | VirtualDict,
            live: MirValue | None = None,
    ) -> MirValue:
        b = self._b
        addr = self._slot(index)
        if live is not None:
            cold = bool(b.cur_block and b.cur_block.cold)
            is_live, done = self._cont(cold=cold), self._cont(cold=cold)
            b.jnz(live, is_live, done)
            b.block(is_live, cold=cold)
            saved_vc = self._virt_cache
            self._virt_cache = None
            try:
                ref = self._materialize_virtual(vr)
            finally:
                self._virt_cache = saved_vc
            old = b.load(addr, ty=Ty.L)
            b.store(ref, addr, ty=Ty.L)
            b.sr_xclose(old)
            b.jmp(done)
            b.block(done, cold=cold)
            return b.load(addr, ty=Ty.L)
        ref = self._materialize_virtual(vr)
        old = b.load(addr, ty=Ty.L)
        b.store(ref, addr, ty=Ty.L)
        b.sr_xclose(old)
        return ref

    def _flush(self, state: FrameState) -> dict[int, MirValue]:
        """Every local pending in `state` gets its object: local index -> the reference its slot now holds."""

        live = dict(state.live)
        borrowed = {e.local for e in state.stack if e.local is not None}
        out: dict[int, MirValue] = {}
        for index, v in state.pending:
            need = index in borrowed
            if isinstance(v, (VirtualRecord, VirtualTuple, VirtualList, VirtualDict)):
                ref = self._materialize_vr(
                    index,
                    v,
                    self._val(live[index]) if index in live else None,
                )
                if need:
                    out[index] = ref
                continue

            res = self._materialize(
                index,
                self._val(v),
                check.not_none(v.rep),
                self._val(live[index]) if index in live else None,
                load_result=need,
            )
            if need:
                out[index] = check.not_none(res)

        return out

    def _emit_leaving(self, leaving: _Leaving, top_counts: ta.Mapping[ta.Any, int] | None = None) -> None:
        state = leaving.state
        if self._fl is not None:
            self._b.heading('hir (frameless leave)', here=False)
            self._b.block(leaving.label, cold=True)
            self._fl.emit_resume_exit(state)
            return

        if state.callee is not None:
            refill = (
                (
                    leaving.refill.globals_addr,
                    leaving.refill.builtins_addr,
                    leaving.refill.name_addr,
                    leaving.refill.cell,
                )
                if leaving.refill is not None else None
            )
            self._resuming.emit_resuming(leaving.label, state, leaving.held, refill)
            return

        dynamic_off = False
        body_label = leaving.label
        if leaving.refill is None and self._leave_off_home is not None and top_counts is not None:
            bk = self._top_leave_body_key(state, leaving.held, None)
            if top_counts.get(bk, 0) >= 2:
                shared = self._shared_leave_bodies.get(bk)
                first = shared is None
                if shared is None:
                    shared = self._shared_leave_bodies[bk] = self._cont(cold=True)
                self._b.block(leaving.label, cold=True)
                self._b.store(MirConst(state.instr.resume_offset), self._leave_off_home, ty=Ty.L)
                self._b.jmp(shared)
                if not first:
                    return
                body_label = shared
                dynamic_off = True

        self._b.heading('hir (leave)', here=False)
        self._b.block(body_label, cold=True)
        self.emit_unlock_all_array_locks()
        # the objects first: each may be a call, made while the frame still shows what it showed
        self._virt_cache = {}
        try:
            objects = self._flush(state)
            forms: dict[int, MirValue] = {}
            for depth, entry in enumerate(state.stack):
                if leaving.held.get(self._nlp + depth) != entry:
                    forms[depth] = self._frame_form(entry, objects)
        finally:
            self._virt_cache = None

        for depth, form in forms.items():
            self._store_viter_slot(self._nlp + depth, state.stack[depth], form)
        self._set_sp(len(state.stack))
        if dynamic_off:
            b = self._b
            off = b.load(check.not_none(self._leave_off_home), ty=Ty.L)
            b.store(b.add(b.bytecode, off), b.add(self._frame, _OBJ.frame_instr_ptr_offset), ty=Ty.L)
        else:
            self._b.set_instr_ptr(state.instr.resume_offset)

        if (refill := leaving.refill) is not None:
            # (with the frame in order: the refill takes the dicts' locks, and may wait for them. It runs no Python,
            # and it is throttled: a name that cannot be watched costs a countdown, not a lookup, each time)
            self._b.call(
                self._b.copy(self._h['paal_global_watch_refill_in']),
                [(Ty.L, self._b.copy(refill.globals_addr)), (Ty.L, self._b.copy(refill.builtins_addr)),
                 (Ty.L, MirConst(refill.name_addr)), (Ty.L, MirConst(refill.cell))],
                ty=None,
            )

        self.materialize_viter_slots(state)
        self._close_owned_vrs(state)
        for v in state.drops:
            # what a body spliced in still held: given up with the frame in order (it may run a finalizer)
            self._b.sr_xclose(self._val(v))

        self._b.ret(DEOPT_SENTINEL)

    def _close_owned_vrs(self, state: FrameState) -> None:
        seen: set[int] = set()
        for _, v in state.pending:
            if isinstance(v, VirtualRecord) and v.owned_mask and id(v) not in seen:
                seen.add(id(v))
                for k, a in enumerate(v.args[1:]):
                    if v.owned_mask & (1 << k):
                        self._b.sr_xclose(self._val(a))

        for e in state.stack:
            v = e.value
            if e.owned and not e.dup and isinstance(v, VirtualRecord) and v.owned_mask and id(v) not in seen:
                seen.add(id(v))
                for k, a in enumerate(v.args[1:]):
                    if v.owned_mask & (1 << k):
                        self._b.sr_xclose(self._val(a))

    # instructions

    def _must(self, flag: MirValue, state: FrameState) -> None:
        """Go on where `flag` is set; leave to the interpreter through `state` where it is not."""

        ok = self._cont()
        self._b.jnz(flag, ok, self._leave(state))
        self._b.block(ok)

    def _miss_targets(
            self,
            state: FrameState,
            arg: Value,
            obj: MirValue,
    ) -> tuple[tuple[str, int, MirValue, int | None], ...]:
        if self._force_leave is not None:
            return ()
        pin_store: ProfileStore | None = None
        if state.callee is not None:
            cf = state.callee
            target_code = cf.func.__code__
            store = self._callee_stores.get(target_code) if self._callee_stores is not None else None
            if store is None:
                return ()
            pin_store = store
            instr = cf.instr
            stack = cf.stack
        else:
            store = self._miss_store
            if store is None:
                return ()
            target_code = self._code
            instr = state.instr
            stack = state.stack

        def _slot_addr(pname: str, off: int, count: int) -> int:
            if pin_store is not None:
                # Read-only lookup on a spliced callee's existing `miss_store` slot: never mutates another
                # function's `ProfileStore` dict (thread-safe across compile workers and scratch-heap-safe) and
                # never writes single outliers directly into the callee's live `ProfileStore`.
                addr, cur_count = store.address_and_count(pname, off)
                return addr if addr != 0 and cur_count >= count else 0
            return store.words(pname, off, count)

        opname = instr.opinfo.name
        out: tuple[tuple[str, int, MirValue, int | None], ...] = ()
        if opname in _RECEIVER_MISS_OPS:
            if stack and stack[-1].value is arg:
                addr = _slot_addr('receivers', instr.offset, 6)
                if addr != 0:
                    out = (('paal_profile_owner', addr, obj, None),)

        elif opname in ('CALL', 'CALL_KW'):
            window = instr.oparg + (3 if opname == 'CALL_KW' else 2)
            if len(stack) >= window:
                callee_val = stack[len(stack) - window].value
                rec_obj: MirValue | None = None
                if callee_val is arg:
                    rec_obj = obj
                elif isinstance(arg, LoadField) and arg.args and arg.args[0] is callee_val and callee_val in self._t:
                    rec_obj = self._obj(callee_val)
                if rec_obj is not None:
                    addr = _slot_addr('callees', instr.offset, 7)
                    if addr != 0:
                        has_nested = any(isinstance(nc, types.CodeType) for nc in target_code.co_consts)
                        caller_code_addr = id(target_code) if has_nested else 0
                        out = (('paal_profile_callee_ex', addr, rec_obj, caller_code_addr),)

        else:
            arity = _OPERAND_MISS_ARITY.get(opname)
            if arity is not None and len(stack) >= arity:
                base = len(stack) - arity
                slots = [slot for slot in range(arity) if stack[base + slot].value is arg]
                if slots:
                    addr = _slot_addr('operand_types', instr.offset, arity)
                    if addr != 0:
                        out = tuple(('paal_profile_seen_operand', addr + slot * 8, obj, None) for slot in slots)

        if out and pin_store is not None and id(pin_store) not in self._pinned_callee_stores:
            self._pinned_callee_stores.add(id(pin_store))
            self._graph.pins.append(pin_store)
        return out

    def _miss_leave(self, state: FrameState, arg: Value, obj: MirValue, miss: str) -> str:
        """
        Return `miss`, or a `.cold` trampoline that records the miss-causing object into the live `ProfileStore`
        before jumping to `miss` (zero hot-path instructions added).
        """

        targets = self._miss_targets(state, arg, obj)
        if not targets:
            return miss
        label = self._cont(cold=True)
        self._miss_tramps.append((label, targets, miss))
        return label

    def _must_recording(self, flag: MirValue, arg: Value, obj: MirValue, state: FrameState) -> None:
        ok = self._cont()
        miss = self._miss_leave(state, arg, obj, self._leave(state))
        self._b.jnz(flag, ok, miss)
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

    def _check_s59(self, val: MirValue, miss: str) -> None:
        """Guard that signed 64-bit `val` stays in `[-2**59, 2**59 - 1]` (fits in <= 2 PyLong digits)."""

        within = self._cont()
        check_v = self._b.sar(self._b.shl(val, 4, ty=Ty.L), 4, ty=Ty.L)
        self._b.jnz(self._b.cmp('ceql', check_v, val, ty=Ty.W), within, miss)
        self._b.block(within)

    def _unbox_int(self, op: UnboxInt) -> MirValue:
        state = check.not_none(op.state)
        miss = self._leave(state)
        self._present(op, miss)
        obj = self._obj(op.args[0])
        rec_miss = self._miss_leave(state, op.args[0], obj, miss)
        self._guard_type(obj, _LONG['int_type_addr'], rec_miss)
        tag = self._b.load(self._b.add(obj, _LONG['tag_offset']), ty=Ty.L)
        compact, wide, two_digit, done = self._cont(), self._cont(cold=True), self._cont(cold=True), self._cont()
        self._b.jnz(self._b.cmp('cultl', tag, _LONG['both_compact_limit'], ty=Ty.W), compact, wide)
        self._b.block(compact)
        # (1 - (lv_tag & sign mask)) * ob_digit[0]: the digit a 30-bit value loaded zero-extended
        digit = self._b.load_u32(self._b.add(obj, _LONG['digit_offset']))
        sign = self._b.sub(1, self._b.and_(tag, _LONG['sign_mask']))
        val1 = self._b.mul(sign, digit)
        self._b.jmp(done)
        self._b.block(wide, cold=True)
        # Inline 2-digit PyLong unbox (`|x| < 2**59`, e.g. 32-bit bitwise/crypto words) without helper call.
        three_digit_limit = (_LONG['both_compact_limit'] >> 1) * 3
        self._b.jnz(self._b.cmp('cultl', tag, three_digit_limit, ty=Ty.W), two_digit, rec_miss)
        self._b.block(two_digit, cold=True)
        d0 = self._b.load_u32(self._b.add(obj, _LONG['digit_offset']))
        d1 = self._b.load_u32(self._b.add(obj, _LONG['digit_offset'] + 4))
        mag = self._b.or_(self._b.shl(d1, 30, ty=Ty.L), d0)
        sign2 = self._b.sub(1, self._b.and_(tag, _LONG['sign_mask']))
        val2 = self._b.mul(sign2, mag)
        self._b.jnz(
            self._b.cmp('ceql', self._b.sar(self._b.shl(val2, 4, ty=Ty.L), 4, ty=Ty.L), val2, ty=Ty.W),
            done, rec_miss,
        )
        self._b.block(done)
        out = self._b.tmp()
        self._b.emit(MirPhi(out, Ty.L, ((compact, val1), (two_digit, val2))))
        return out

    def _int_binary(self, op: IntBinary) -> MirValue:
        left, right = self._val(op.args[0]), self._val(op.args[1])
        kind = op.op
        if kind in ('min', 'max'):
            take_r, take_l, done = self._cont(), self._cont(), self._cont()
            self._b.jnz(self._b.cmp('csltl' if kind == 'min' else 'csgtl', right, left, ty=Ty.W), take_r, take_l)
            self._b.block(take_r)
            self._b.jmp(done)
            self._b.block(take_l)
            self._b.jmp(done)
            self._b.block(done)
            out_mm = self._b.tmp()
            self._b.emit(MirPhi(out_mm, Ty.L, ((take_r, right), (take_l, left))))
            return out_mm

        if kind in ('and', 'or', 'xor'):
            # Both operands are in [-2**59, 2**59 - 1] (bits 63..59 all equal sign bit), so bitwise ops stay in range.
            make = {'and': self._b.and_, 'or': self._b.or_, 'xor': self._b.xor}[kind]
            return make(left, right, ty=Ty.L)

        if not op.checked:
            if kind == 'add':
                return self._b.add(left, right, ty=Ty.L)
            if kind == 'sub':
                return self._b.sub(left, right, ty=Ty.L)
            if kind == 'mul':
                return self._b.mul(left, right, ty=Ty.L)
            if kind == 'lshift':
                return self._b.shl(left, right, ty=Ty.L)
            if kind == 'rshift':
                return self._b.sar(left, right, ty=Ty.L)
            if kind == 'floordiv':
                right_arg = op.args[1]
                if (
                        isinstance(right_arg, ConstInt) and
                        right_arg.value > 0 and
                        (right_arg.value & (right_arg.value - 1)) == 0
                ):
                    shift = right_arg.value.bit_length() - 1
                    return self._b.sar(left, shift, ty=Ty.L) if shift else left
                return self._b.div(left, right, ty=Ty.L)
            if kind == 'mod':
                right_arg = op.args[1]
                if (
                        isinstance(right_arg, ConstInt) and
                        right_arg.value > 0 and
                        (right_arg.value & (right_arg.value - 1)) == 0
                ):
                    return self._b.and_(left, right_arg.value - 1, ty=Ty.L)
                return self._b.rem(left, right, ty=Ty.L)

        miss = self._leave(check.not_none(op.state))

        if kind == 'rshift':
            right_arg = op.args[1]
            if not (isinstance(right_arg, ConstInt) and 0 <= right_arg.value < 64):
                ok = self._cont()
                self._b.jnz(self._b.cmp('cultl', right, 64, ty=Ty.W), ok, miss)
                self._b.block(ok)

            return self._b.sar(left, right, ty=Ty.L)

        if kind in ('floordiv', 'mod'):
            right_arg = op.args[1]
            if (
                    isinstance(right_arg, ConstInt) and
                    right_arg.value > 0 and
                    (right_arg.value & (right_arg.value - 1)) == 0
            ):
                if kind == 'floordiv':
                    shift = right_arg.value.bit_length() - 1
                    return self._b.sar(left, shift, ty=Ty.L) if shift else left

                return self._b.and_(left, right_arg.value - 1, ty=Ty.L)

            ok_r = self._cont()
            self._b.jnz(self._b.cmp('csgtl', right, 0, ty=Ty.W), ok_r, miss)
            self._b.block(ok_r)
            nonneg, neg, done = self._cont(), self._cont(cold=True), self._cont()
            self._b.jnz(self._b.cmp('csgel', left, 0, ty=Ty.W), nonneg, neg)
            self._b.block(nonneg)
            res_p = self._b.div(left, right, ty=Ty.L) if kind == 'floordiv' else self._b.rem(left, right, ty=Ty.L)
            self._b.jmp(done)
            self._b.block(neg, cold=True)
            q_neg = self._b.sub(self._b.div(self._b.add(left, 1, ty=Ty.L), right, ty=Ty.L), 1, ty=Ty.L)
            res_n = q_neg if kind == 'floordiv' else self._b.sub(left, self._b.mul(q_neg, right, ty=Ty.L), ty=Ty.L)
            self._b.jmp(done)
            self._b.block(done)
            out_dm = self._b.tmp()
            self._b.emit(MirPhi(out_dm, Ty.L, ((nonneg, res_p), (neg, res_n))))
            return out_dm

        if kind == 'lshift':
            left_arg, right_arg = op.args[0], op.args[1]
            const_r = isinstance(right_arg, ConstInt) and 0 <= right_arg.value < 59
            if not const_r:
                ok = self._cont()
                self._b.jnz(self._b.cmp('cultl', right, 59, ty=Ty.W), ok, miss)
                self._b.block(ok)

            if isinstance(left_arg, ConstInt) and left_arg.value == 1:
                # 0 <= right < 59 guarantees 1 <= (1 << right) <= 2**58 < 2**59 with zero overflow check.
                return self._b.shl(left, right, ty=Ty.L)

            result = self._b.shl(left, right, ty=Ty.L)
            no_ovf = self._cont()
            self._b.jnz(self._b.cmp('ceql', self._b.sar(result, right, ty=Ty.L), left, ty=Ty.W), no_ovf, miss)
            self._b.block(no_ovf)
            self._check_s59(result, miss)
            return result

        if kind == 'mul':
            l_arg, r_arg = op.args[0], op.args[1]
            if isinstance(r_arg, ConstInt) and -8 <= r_arg.value <= 8:
                if r_arg.value == 0:
                    return MirConst(0)
                if r_arg.value == 1:
                    return left
                result = self._b.mul(left, right, ty=Ty.L)
                self._check_s59(result, miss)
                return result

            if isinstance(l_arg, ConstInt) and -8 <= l_arg.value <= 8:
                if l_arg.value == 0:
                    return MirConst(0)
                if l_arg.value == 1:
                    return right
                result = self._b.mul(left, right, ty=Ty.L)
                self._check_s59(result, miss)
                return result

            if isinstance(left, MirConst):
                al: MirValue = MirConst(left.value ^ (-1 if left.value < 0 else 0))
            else:
                al = self._b.xor(left, self._b.sar(left, 63, ty=Ty.L), ty=Ty.L)

            if isinstance(right, MirConst):
                ar: MirValue = MirConst(right.value ^ (-1 if right.value < 0 else 0))
            else:
                ar = self._b.xor(right, self._b.sar(right, 63, ty=Ty.L), ty=Ty.L)

            if isinstance(al, MirConst) and isinstance(ar, MirConst):
                mag: MirValue = MirConst(al.value | ar.value)

            elif isinstance(al, MirConst) and al.value == 0:
                mag = ar

            elif isinstance(ar, MirConst) and ar.value == 0:
                mag = al

            else:
                mag = self._b.or_(al, ar, ty=Ty.L)

            fast, wide, done = self._cont(), self._cont(cold=True), self._cont()
            self._b.jnz(self._b.cmp('cultl', mag, 1 << 29, ty=Ty.W), fast, wide)
            self._b.block(fast)
            res_f = self._b.mul(left, right, ty=Ty.L)
            self._b.jmp(done)
            self._b.block(wide, cold=True)
            res_w = check.not_none(self._b.call(
                self.helper('ll_mul_s59_checked'), [(Ty.L, left), (Ty.L, right)], ty=Ty.L))
            self._b.jnz(
                self._b.cmp('ceql', self._b.sar(self._b.shl(res_w, 4, ty=Ty.L), 4, ty=Ty.L), res_w, ty=Ty.W),
                done, miss,
            )
            self._b.block(done)
            out_m = self._b.tmp()
            self._b.emit(MirPhi(out_m, Ty.L, ((fast, res_f), (wide, res_w))))
            return out_m

        make = {'add': self._b.add, 'sub': self._b.sub}[kind]
        result = make(left, right, ty=Ty.L)
        # Both operands are in [-2**59, 2**59 - 1], so add/sub cannot overflow i64; check result stays in range.
        self._check_s59(result, miss)
        return result

    def _op(self, op: Op) -> None:
        b = self._b
        out: MirValue | None = None
        forced = False
        if op in self._check_deps_before:
            b.heading('hir CheckDeps')
            self._must(self._deps_ok(), check.not_none(op.state))

        # (diagnostics: nothing unless comments are on - docs/47. What x/hirlines.py reads the asm by.)
        b.heading(f'hir Generic {op.instr.opinfo.name}' if isinstance(op, Generic) else f'hir {op.mnemonic}')
        can_leave = (
            isinstance(op, _CAN_LEAVE) or
            op.LEAVES or
            isinstance(op, VirtualRangeIter) or
            (isinstance(op, IntAbs) and op.checked)
        )
        if (
                op.state is not None and
                can_leave and
                not (isinstance(op, FloatBinary) and op.op not in ('div', 'pow')) and
                not (isinstance(op, IntBinary) and (op.op in ('min', 'max', 'and', 'or', 'xor') or not op.checked)) and
                not (isinstance(op, IntAbs) and not op.checked) and
                not (isinstance(op, StoreField) and op.fresh) and
                not (isinstance(op, StoreMember) and not op.checked)
        ):
            forced = self.leaves == self._force_leave
            if forced and not isinstance(op, Release):
                b.jmp(self._leave(op.state))
                b.block(self._cont())

            self.leaves += 1

        if self._fl is not None and op in self._fl.skip_return_mats:
            return

        if (rule := RULES.get(type(op))) is not None:
            out = rule(self, op)

        elif isinstance(op, LoadLocal):
            if self._fl is not None:
                if self._fl.is_unboxed_load(op):
                    out = self._fl.arg_params[op.index]
                else:
                    out = self._fl.load_local(op.index)
            else:
                out = b.load(self._slot(op.index), ty=Ty.L)

        elif isinstance(op, LoadStack):
            out = b.load(self._slot(self._nlp + op.depth), ty=Ty.L)
            if self._fl is None:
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
            if self._fl is not None and self._fl.is_unboxed_load(op.args[0]):
                out = self._fl.arg_params[op.args[0].index]
            else:
                out = self._unbox_int(op)

        elif isinstance(op, MaterializeLocal):
            if isinstance(op.args[0], (VirtualRecord, VirtualTuple, VirtualList, VirtualDict)):
                out = self._materialize_vr(
                    op.index,
                    op.args[0],
                    self._val(op.args[1]) if len(op.args) > 1 else None,
                )
            else:
                out = self._materialize(
                    op.index,
                    self._val(op.args[0]),
                    check.not_none(op.args[0].rep),
                    self._val(op.args[1]) if len(op.args) > 1 else None,
                )

        elif isinstance(op, UnboxFloat):
            state = check.not_none(op.state)
            miss = self._leave(state)
            self._present(op, miss)
            obj = self._obj(op.args[0])
            rec_miss = self._miss_leave(state, op.args[0], obj, miss)
            self._guard_type(obj, _FLOAT['float_type_addr'], rec_miss)
            out = b.load(b.add(obj, _FLOAT['fval_offset']), ty=Ty.D)

        elif isinstance(op, UnboxNumber):
            miss = self._leave(check.not_none(op.state))
            obj = self._obj(op.args[0])
            tp = b.load(b.add(obj, _TYPE['ob_type_offset']), ty=Ty.L)
            is_float, check_int, compact, done = self._cont(), self._cont(), self._cont(), self._cont()
            b.jnz(b.cmp('ceql', tp, _FLOAT['float_type_addr'], ty=Ty.W), is_float, check_int)
            b.block(is_float)
            f0 = b.load(b.add(obj, _FLOAT['fval_offset']), ty=Ty.D)
            b.jmp(done)
            b.block(check_int)
            b.jnz(b.cmp('cnel', tp, _LONG['int_type_addr'], ty=Ty.W), miss, compact)
            b.block(compact)
            tag = b.load(b.add(obj, _LONG['tag_offset']), ty=Ty.L)
            small, wide = self._cont(), self._cont(cold=True)
            b.jnz(b.cmp('cultl', tag, _LONG['both_compact_limit'], ty=Ty.W), small, wide)
            b.block(small)
            digit = b.load_u32(b.add(obj, _LONG['digit_offset']))
            sign = b.sub(1, b.and_(tag, _LONG['sign_mask']))
            f1 = b.sltof(b.mul(sign, digit))
            b.jmp(done)
            b.block(wide, cold=True)
            fv = check.not_none(b.call(self.helper('ll_unbox_number_wide'), [(Ty.L, obj)], ty=Ty.D))
            b.jnz(b.cmp('ceqd', fv, fv, ty=Ty.W), done, miss)
            b.block(done)
            out_n = b.tmp()
            b.emit(MirPhi(out_n, Ty.D, ((is_float, f0), (small, f1), (wide, fv))))
            out = out_n

        elif isinstance(op, IntToFloat):
            arg = op.args[0]
            if isinstance(arg, ConstInt):
                if op.exact and abs(arg.value) > (1 << 53):
                    b.jmp(self._leave(check.not_none(op.state)))
                    b.block(self._cont())
                fobj = float(arg.value)
                self._graph.pins.append(fobj)
                out = b.load(id(fobj) + _FLOAT['fval_offset'], ty=Ty.D)
            else:
                val = self._val(arg)
                if op.exact:
                    ok = self._cont()
                    miss = self._leave(check.not_none(op.state))
                    b.jnz(b.cmp('cultl', b.add(val, 1 << 53), (1 << 54) + 1, ty=Ty.W), ok, miss)
                    b.block(ok)
                out = b.sltof(val)

        elif isinstance(op, FloatToInt):
            miss = self._leave(check.not_none(op.state))
            arg_d = self._val(op.args[0])
            abs_bits = b.and_(b.bits(arg_d), 0x7FFF_FFFF_FFFF_FFFF)
            ok = self._cont()
            b.jnz(b.cmp('cultl', abs_bits, 0x43A0_0000_0000_0000, ty=Ty.W), ok, miss)
            b.block(ok)
            out = b.dtosi(arg_d)

        elif isinstance(op, BoxInt):
            out = self._box_int_sr(self._val(op.args[0]))

        elif isinstance(op, BoxFloat):
            out = b.sr_steal(self._box(self._val(op.args[0]), Rep.FLOAT))

        elif isinstance(op, BoxBool):
            out = self._bool_ref(self._val(op.args[0]))

        elif isinstance(op, IntBinary):
            out = self._int_binary(op)

        elif isinstance(op, FloatBinary):
            miss = self._leave(check.not_none(op.state)) if op.op in ('div', 'pow') else ''
            const_r = op.args[1].obj if isinstance(op.args[1], ConstFloat) else None
            out = self._float_binary(op.op, self._val(op.args[0]), self._val(op.args[1]), miss, const_right=const_r)

        elif isinstance(op, FloatSqrt):
            miss = self._leave(check.not_none(op.state))
            arg_d = self._val(op.args[0])
            zero_d = b.load(id(_ZERO_FLOAT) + _FLOAT['fval_offset'], ty=Ty.D)
            ok = self._cont()
            b.jnz(b.cmp('cged', arg_d, zero_d, ty=Ty.W), ok, miss)
            b.block(ok)
            out = b.sqrtd(arg_d)

        elif isinstance(op, FloatTrig):
            miss = self._leave(check.not_none(op.state))
            arg_d = self._val(op.args[0])
            abs_bits = b.and_(b.bits(arg_d), 0x7FFF_FFFF_FFFF_FFFF)
            ok = self._cont()
            b.jnz(b.cmp('cultl', abs_bits, 0x7FF0_0000_0000_0000, ty=Ty.W), ok, miss)
            b.block(ok)
            out = check.not_none(b.call(self.helper(op.op), [(Ty.D, arg_d)], ty=Ty.D))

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
            if self._fl is not None and op.cls is int and self._fl.is_unboxed_load(op.args[0]):
                return

            if (
                    isinstance(op.args[0], Const) and
                    type(op.args[0].obj) is op.cls and
                    (op.cls.__flags__ & _IMMUTABLETYPE)
            ):
                return

            obj = self._obj(op.args[0])
            tp = b.load(b.add(obj, _TYPE['ob_type_offset']), ty=Ty.L)
            state = check.not_none(op.state)
            if op.cls in IMMUTABLE_TYPES or (op.cls.__flags__ & _IMMUTABLETYPE) or op in self._watched_ops:
                # Immutable or watcher-guarded type: its attributes and version cannot change silently, so pointer
                # identity suffices (1 load instead of 2).
                self._must_recording(b.cmp('ceql', tp, id(op.cls), ty=Ty.W), op.args[0], obj, state)
            else:
                # the type's version tag: unique to the type as it is, so it says which type too (docs/39)
                version = b.load_u32(b.add(tp, _TYPE['version_offset']), atomic='relaxed')
                self._must_recording(b.cmp('ceqw', version, op.version, ty=Ty.W), op.args[0], obj, state)

        elif isinstance(op, GuardUnshadowed):
            # CPython's LOAD_ATTR_METHOD_WITH_VALUES: the instance's values inline still, the class's shared keys
            # at the version they were planned at; when inline values overflowed (`valid == 0`), fall back cold to
            # probing the materialized managed dict for `op.attr` instead of deopting.
            state = check.not_none(op.state)
            obj = self._obj(op.args[0])
            valid = b.load(b.add(obj, op.valid_offset), ty=Ty.W, op='loadub', atomic='relaxed')
            if op.managed_dict and op.attr:
                inline_ok, slow_dict, done = self._cont(), self._cont(cold=True), self._cont()
                b.jnz(valid, inline_ok, slow_dict)
                b.block(slow_dict, cold=True)
                lacks = check.not_none(b.call(
                    self.helper('ll_managed_dict_lacks'),
                    [(Ty.L, obj), (Ty.L, b.copy(id(op.attr))), (Ty.L, b.tid)],
                    ty=Ty.W,
                ))
                self._must(lacks, state)
                b.jmp(done)
                b.block(inline_ok)
                keys = b.load(b.copy(id(op.cls) + _OBJ.heaptype_cached_keys_offset), ty=Ty.L)
                keys_version = b.load_u32(b.add(keys, _OBJ.dictkeys_version_offset), atomic='relaxed')
                self._must(b.cmp('ceqw', keys_version, op.keys_version, ty=Ty.W), state)
                b.jmp(done)
                b.block(done)
            else:
                self._must(valid, state)
                keys = b.load(b.copy(id(op.cls) + _OBJ.heaptype_cached_keys_offset), ty=Ty.L)
                keys_version = b.load_u32(b.add(keys, _OBJ.dictkeys_version_offset), atomic='relaxed')
                self._must(b.cmp('ceqw', keys_version, op.keys_version, ty=Ty.W), state)

        elif isinstance(op, LoadField):
            out = self._load_field(op)

        elif isinstance(op, GuardIs):
            obj = self._obj(op.args[0])
            self._must_recording(
                b.cmp('ceql', obj, id(op.obj), ty=Ty.W), op.args[0], obj, check.not_none(op.state))

        elif isinstance(op, GuardGlobal):
            if op in self._watched_ops:
                return
            # the cell's watched word is the name's value with its kind in the two low bits (docs/55), or nothing
            cell = self._body_cell[op]
            word = b.load(b.copy(cell + _WATCHED_WORD), ty=Ty.L, op='ldarl')
            same = self._cont()
            miss = self._leave(
                check.not_none(op.state),
                _Refill(id(op.globals), id(op.builtins), id(op.global_name), cell),
            )
            b.jnz(b.cmp('ceql', b.and_(word, -4), id(op.obj), ty=Ty.W), same, miss)
            b.block(same)

        elif isinstance(op, ReadGlobal):
            out = self._read_global(op)

        elif isinstance(op, GuardFunction):
            state = check.not_none(op.state)
            if op in self._watched_ops:
                if op in self._skip_mon_ops:
                    return

                # Watched by PyFunction_AddWatcher (code/defaults/kwdefaults invariant); check vectorcall
                # (PyFunction_SetVectorcall does not fire PyFunction_AddWatcher) and local monitoring on op.code
                # (both deduplicated per distinct function across non-clobbering spans).
                lay = entry_layout()
                vectorcall = b.load(b.copy(id(op.func) + lay.function_vectorcall_offset), ty=Ty.L, atomic='relaxed')
                if op.own:
                    vc_ok, vc_ours = self._cont(), self._cont(cold=True)
                    b.jnz(b.cmp('ceql', vectorcall, lay.function_default_vectorcall_addr, ty=Ty.W), vc_ok, vc_ours)
                    b.block(vc_ours, cold=True)
                    self._must(b.cmp('ceql', vectorcall, lay.function_paal_vectorcall_addr, ty=Ty.W), state)
                    b.jmp(vc_ok)
                    b.block(vc_ok)
                else:
                    self._must(b.cmp('ceql', vectorcall, lay.function_default_vectorcall_addr, ty=Ty.W), state)

                monitoring = b.load(b.copy(id(op.code) + _OBJ.code_monitoring_offset), ty=Ty.L, op='ldarl')
                watched_lbl = self._cont(cold=True)
                quiet = self._cont()
                b.jnz_nonnull(monitoring, watched_lbl, quiet)
                b.block(watched_lbl, cold=True)
                tools = b.add(monitoring, _OBJ.monitoring_local_tools_offset)
                any_tool = b.or_(b.load(tools, ty=Ty.L), b.load(b.add(tools, 8), ty=Ty.L))
                self._must(b.cmp('ceql', any_tool, 0, ty=Ty.W), state)
                b.jmp(quiet)
                b.block(quiet)
                return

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
                vectorcall = b.load(b.copy(func_at + lay.function_vectorcall_offset), ty=Ty.L, atomic='relaxed')
                ours, made_with = self._cont(), self._cont()
                b.jnz(b.cmp('ceql', vectorcall, lay.function_paal_vectorcall_addr, ty=Ty.W), ours, made_with)
                b.block(made_with)
                self._must(b.cmp('ceql', vectorcall, lay.function_default_vectorcall_addr, ty=Ty.W), state)
                b.jmp(ours)
                b.block(ours)

            # ... and nothing is monitoring the function's code itself (sys.monitoring.set_local_events): a body
            # spliced in has no frame for its events to come from, so the call is the interpreter's. (The code
            # is the function's: just asked. Eleven bytes of tools by event, read as two words.)
            monitoring = b.load(b.copy(id(op.code) + _OBJ.code_monitoring_offset), ty=Ty.L, op='ldarl')
            watched = self._cont(cold=True)
            quiet = self._cont()
            b.jnz_nonnull(monitoring, watched, quiet)
            b.block(watched, cold=True)
            tools = b.add(monitoring, _OBJ.monitoring_local_tools_offset)
            any_tool = b.or_(b.load(tools, ty=Ty.L), b.load(b.add(tools, 8), ty=Ty.L))
            self._must(b.cmp('ceql', any_tool, 0, ty=Ty.W), state)
            b.jmp(quiet)
            b.block(quiet)

        elif isinstance(op, Resumed):
            if self._fl is not None:
                out = b.sr_null()
            else:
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
            if self._fl is None:
                frame_obj = b.load(b.add(b.frame, _OBJ.frame_frame_obj_offset), ty=Ty.L)
                none = self._cont()
                b.jnz_nonnull(frame_obj, self._leave(check.not_none(op.state)), none)
                b.block(none)

        elif isinstance(op, (
            VirtualTuple, VirtualList, VirtualDict, VirtualEmptyDict, VirtualBoundMethod, VirtualRecord,
        )):
            return

        elif isinstance(op, (VirtualSeqIter, VirtualEnumIter)):
            if isinstance(op, VirtualSeqIter) and op.sliced:
                sz = b.load(b.add(self._obj(op.args[0]), _OBJ.var_size_offset), ty=Ty.L, atomic='relaxed')

                # Clamp start/stop using exact Python slice semantics into [0, sz], storing lo/hi in promotable allocas.
                if op.none_mask & 1:
                    b.store(MirConst(0), self._viter_idx[op], ty=Ty.L)
                else:
                    sl_start = self._val(op.args[1])
                    b.store(sl_start, self._viter_idx[op], ty=Ty.L)
                    neg_s, pos_s, s_done = self._cont(), self._cont(), self._cont()
                    b.jnz(b.cmp('csltl', sl_start, 0, ty=Ty.W), neg_s, pos_s)
                    b.block(neg_s)
                    adj_s = b.add(sl_start, sz)
                    b.store(adj_s, self._viter_idx[op], ty=Ty.L)
                    s_zero = self._cont()
                    b.jnz(b.cmp('csltl', adj_s, 0, ty=Ty.W), s_zero, s_done)
                    b.block(s_zero)
                    b.store(MirConst(0), self._viter_idx[op], ty=Ty.L)
                    b.jmp(s_done)
                    b.block(pos_s)
                    s_cap = self._cont()
                    b.jnz(b.cmp('csgtl', sl_start, sz, ty=Ty.W), s_cap, s_done)
                    b.block(s_cap)
                    b.store(sz, self._viter_idx[op], ty=Ty.L)
                    b.jmp(s_done)
                    b.block(s_done)

                if op.none_mask & 2:
                    b.store(sz, self._viter_end[op], ty=Ty.L)
                else:
                    sl_stop = self._val(op.args[2])
                    b.store(sl_stop, self._viter_end[op], ty=Ty.L)
                    neg_e, pos_e, e_done = self._cont(), self._cont(), self._cont()
                    b.jnz(b.cmp('csltl', sl_stop, 0, ty=Ty.W), neg_e, pos_e)
                    b.block(neg_e)
                    adj_e = b.add(sl_stop, sz)
                    b.store(adj_e, self._viter_end[op], ty=Ty.L)
                    e_zero = self._cont()
                    b.jnz(b.cmp('csltl', adj_e, 0, ty=Ty.W), e_zero, e_done)
                    b.block(e_zero)
                    b.store(MirConst(0), self._viter_end[op], ty=Ty.L)
                    b.jmp(e_done)
                    b.block(pos_e)
                    e_cap = self._cont()
                    b.jnz(b.cmp('csgtl', sl_stop, sz, ty=Ty.W), e_cap, e_done)
                    b.block(e_cap)
                    b.store(sz, self._viter_end[op], ty=Ty.L)
                    b.jmp(e_done)
                    b.block(e_done)

            elif isinstance(op, VirtualSeqIter) and op.reverse:
                sz = b.load(b.add(self._obj(op.args[0]), _OBJ.var_size_offset), ty=Ty.L, atomic='relaxed')
                b.store(b.sub(sz, 1), self._viter_idx[op], ty=Ty.L)

            else:
                b.store(MirConst(0), self._viter_idx[op], ty=Ty.L)

            out = self._val(op.args[0])

        elif isinstance(op, VirtualTupleIter):
            init_idx = len(op.args) - 1 if op.reverse else 0
            b.store(MirConst(init_idx), self._viter_idx[op], ty=Ty.L)
            out = self._pinned(None)

        elif isinstance(op, VirtualRangeIter):
            out = self._virtual_range_iter(op)

        elif isinstance(op, EnumIdx):
            out = b.load(check.not_none(self._enum_idx_home), ty=Ty.L)

        elif isinstance(op, VirtualDictIter):
            d_obj = self._obj(op.args[0])
            used = b.load(b.add(d_obj, _OBJ.dict_used_offset), ty=Ty.L)
            b.store(MirConst(0), self._vdict_pos[op], ty=Ty.L)
            b.store(used, self._vdict_used[op], ty=Ty.L)
            b.store(used, self._vdict_rem[op], ty=Ty.L)
            return

        elif isinstance(op, VirtualSetIter):
            s_obj = self._obj(op.args[0])
            used = b.load(b.add(s_obj, _OBJ.set_used_offset), ty=Ty.L)
            b.store(MirConst(0), self._vset_pos[op], ty=Ty.L)
            b.store(used, self._vset_used[op], ty=Ty.L)
            b.store(used, self._vset_rem[op], ty=Ty.L)
            return

        elif isinstance(op, DictIterVal):
            out = b.load(check.not_none(self._dict_val_home), ty=Ty.L)

        elif isinstance(op, RangeIdx):
            out = b.load(check.not_none(self._range_idx_home), ty=Ty.L)

        elif isinstance(op, Generic):
            out = self._generic(op)

        else:
            raise TypeError(op)

        if self.active_callee is not None:
            self._resuming.end_call_out(op, out)
        if op.rep is not None:
            self._t[op] = check.not_none(out)

    def _load_field(self, op: LoadField) -> MirValue:
        # CPython's LOAD_ATTR_INSTANCE_VALUE / LOAD_ATTR_SLOT past the type's guard: the values inline still,
        # the value there, and a reference to it taken unless another thread replaced it meanwhile. When inline
        # values overflowed to a materialized managed dict (`valid == 0`), probe it cold via pure C without deopt.
        b = self._b
        state = check.not_none(op.state)
        obj = self._obj(op.args[0])
        use_managed_fb = op.managed_dict and op.valid_offset > 0 and bool(op.attr)
        if use_managed_fb:
            home = check.not_none(self._default_home)
            done = self._cont()
            inline_ok = self._cont()
            slow_dict = self._cont(cold=True)
            absent_lbl = self._cont(cold=True) if op.landing is not None else ''
            empty_lbl = self._cont(cold=True) if op.cold_attr else ''
            valid = b.load(b.add(obj, op.valid_offset), ty=Ty.W, op='loadub', atomic='relaxed')
            b.jnz(valid, inline_ok, slow_dict)
            b.block(slow_dict, cold=True)
            fb_arg: MirValue = b.copy(id(op.default)) if op.has_default else MirConst(0)
            dres = check.not_none(b.call(
                self.helper('ll_load_managed_dict'),
                [(Ty.L, obj), (Ty.L, b.copy(id(op.attr))), (Ty.L, fb_arg), (Ty.L, b.tid)],
                ty=Ty.L,
            ))
            miss_lbl = self._leave(state)
            dres_ok = self._cont(cold=True)
            b.jnz_nonnull(dres, dres_ok, miss_lbl)
            b.block(dres_ok, cold=True)
            if op.has_default:
                b.store(b.sr_steal(dres), home, ty=Ty.L)
                b.jmp(done)
            else:
                dict_hit = self._cont(cold=True)
                absent_tgt = (
                    absent_lbl if op.landing is not None else
                    (empty_lbl if (op.cold_attr and self._fl is None) else miss_lbl)
                )
                b.jnz(b.cmp('ceql', dres, 1, ty=Ty.W), absent_tgt, dict_hit)
                b.block(dict_hit, cold=True)
                b.store(b.sr_steal(dres), home, ty=Ty.L)
                b.jmp(done)

            b.block(inline_ok)
            if op.keys_version and op.cls is not None:
                keys = b.load(b.copy(id(op.cls) + _OBJ.heaptype_cached_keys_offset), ty=Ty.L)
                keys_version = b.load_u32(b.add(keys, _OBJ.dictkeys_version_offset), atomic='relaxed')
                self._must(b.cmp('ceqw', keys_version, op.keys_version, ty=Ty.W), state)
                b.store(b.sr_new(b.copy(id(op.default))), home, ty=Ty.L)
                b.jmp(done)
                b.block(done)
                return b.load(home, ty=Ty.L)

        elif op.valid_offset:
            self._must(b.load(b.add(obj, op.valid_offset), ty=Ty.W, op='loadub', atomic='relaxed'), state)
            absent_lbl = self._cont(cold=True) if op.landing is not None else ''
            empty_lbl = self._cont(cold=True) if op.cold_attr else ''

        else:
            absent_lbl = self._cont(cold=True) if op.landing is not None else ''
            empty_lbl = self._cont(cold=True) if op.cold_attr else ''

        slot = b.add(obj, op.offset)
        value = b.load(slot, ty=Ty.L, op='ldarl')
        if op.landing is not None:
            # the slot empty, under a handler whose body is all an absent attribute comes to: gone on with there
            there = self._cont()
            b.jnz(b.cmp('cnel', value, 0, ty=Ty.W), there, absent_lbl)
            b.block(absent_lbl, cold=True)
            self._land(op.landing, state)
            b.block(there)

        if op.has_default:
            # the slot empty: this instance never set the attribute, and the class's plain value of the name -
            # its place on the type held by the type's guard - is the read's answer (docs/52)
            home = check.not_none(self._default_home)
            if not use_managed_fb:
                done = self._cont()
            there, empty = self._cont(), self._cont(cold=True)
            b.jnz(b.cmp('cnel', value, 0, ty=Ty.W), there, empty)
            b.block(empty, cold=True)
            b.store(b.sr_new(b.copy(id(op.default))), home, ty=Ty.L)
            b.jmp(done)
            b.block(there)
            found = b.sr_try_new_compare(slot, value, strong=True, owner=obj)
            self._must(b.cmp('cnel', found, 0, ty=Ty.W), state)
            b.store(found, home, ty=Ty.L)
            b.jmp(done)
            b.block(done)
            return b.load(home, ty=Ty.L)

        if op.cold_attr and self._fl is None:
            # Non-data descriptor caching into this inline slot (e.g. @cached_property, @dispatch.method):
            # fast path hits populated slot; cold empty-slot miss runs PyObject_GetAttr without deopting.
            home = check.not_none(self._default_home)
            cold_instr = check.not_none(op.cold_instr)
            if not use_managed_fb:
                done = self._cont()
            there = self._cont()
            b.jnz(b.cmp('cnel', value, 0, ty=Ty.W), there, empty_lbl)
            b.block(empty_lbl, cold=True)
            made = self._order_frame(state)
            b.set_instr_ptr(cold_instr.offset)
            got = check.not_none(b.call(
                self.helper('PyObject_GetAttr'),
                [(Ty.L, obj), (Ty.L, b.copy(id(op.cold_attr)))],
                ty=Ty.L,
            ))
            got_ok = self._cont(cold=True)
            b.jnz_nonnull(got, got_ok, self.raised(cold_instr, state))
            b.block(got_ok, cold=True)
            left, chk_brk, back = self._cont(cold=True), self._cont(cold=True), self._cont(cold=True)
            frame_obj = b.load(b.add(b.frame, _OBJ.frame_frame_obj_offset), ty=Ty.L)
            b.jnz_nonnull(frame_obj, left, chk_brk)
            b.block(chk_brk, cold=True)
            breaker = b.load(b.add(self._tstate, _OBJ.tstate_eval_breaker_offset), ty=Ty.L, atomic='relaxed')
            b.jnz(b.cmp('cnel', breaker, check.not_none(self._entry_ivers), ty=Ty.W), left, back)
            b.block(left, cold=True)
            self.emit_unlock_all_array_locks()
            self.materialize_viter_slots(state)
            self._close_owned_vrs(state)
            for v in state.drops:
                b.sr_xclose(self._val(v))
            top_depth = len(state.stack) - 1
            top_slot = self._slot(self._nlp + top_depth)
            b.sr_xclose(b.load(top_slot, ty=Ty.L))
            b.store(b.sr_steal(got), top_slot, ty=Ty.L)
            if op.cold_method_form:
                b.store(b.sr_null(), self._slot(self._nlp + top_depth + 1), ty=Ty.L)
                self._set_sp(top_depth + 2)
            else:
                self._set_sp(top_depth + 1)

            b.set_instr_ptr(op.cold_next_offset)
            b.ret(DEOPT_SENTINEL)
            b.block(back, cold=True)
            self.emit_deps_cold_check(left)
            for form in made:
                b.sr_close(form)
            b.store(b.sr_steal(got), home, ty=Ty.L)
            b.jmp(done)
            b.block(there)
            found = b.sr_try_new_compare(slot, value, strong=True, owner=obj)
            self._must(b.cmp('cnel', found, 0, ty=Ty.W), state)
            b.store(found, home, ty=Ty.L)
            b.jmp(done)
            b.block(done)
            return b.load(home, ty=Ty.L)

        if op.landing is None:
            self._must(b.cmp('cnel', value, 0, ty=Ty.W), state)
        # (a counted reference always: the value is held where no collector looks)
        found = b.sr_try_new_compare(slot, value, strong=True, owner=obj)
        self._must(b.cmp('cnel', found, 0, ty=Ty.W), state)
        if use_managed_fb:
            b.store(found, home, ty=Ty.L)
            b.jmp(done)
            b.block(done)
            return b.load(home, ty=Ty.L)
        return found

    def _virtual_range_iter(self, op: VirtualRangeIter) -> MirValue:
        b = self._b
        start_v = self._val(op.args[0])
        stop_v = self._val(op.args[1])
        step_arg = op.args[2]
        b.store(start_v, self._vrange_cur[op], ty=Ty.L)
        rem_home = self._vrange_rem[op]
        if isinstance(step_arg, ConstInt):
            sv = step_arg.value
            if sv == 1:
                b.store(b.sub(stop_v, start_v), rem_home, ty=Ty.L)

            elif sv == -1:
                b.store(b.sub(start_v, stop_v), rem_home, ty=Ty.L)

            elif sv > 0:
                diff = b.sub(stop_v, start_v)
                pos, done = self._cont(), self._cont()
                b.store(MirConst(0), rem_home, ty=Ty.L)
                b.jnz(b.cmp('csgtl', diff, 0, ty=Ty.W), pos, done)
                b.block(pos)
                b.store(b.div(b.add(diff, sv - 1), sv), rem_home, ty=Ty.L)
                b.jmp(done)
                b.block(done)

            elif sv < 0:
                nsv = -sv
                diff = b.sub(start_v, stop_v)
                pos, done = self._cont(), self._cont()
                b.store(MirConst(0), rem_home, ty=Ty.L)
                b.jnz(b.cmp('csgtl', diff, 0, ty=Ty.W), pos, done)
                b.block(pos)
                b.store(b.div(b.add(diff, nsv - 1), nsv), rem_home, ty=Ty.L)
                b.jmp(done)
                b.block(done)

            else:
                self._must(MirConst(0), check.not_none(op.state))
        else:
            step_v = self._val(step_arg)
            self._must(b.cmp('cnel', step_v, 0, ty=Ty.W), check.not_none(op.state))
            b.store(step_v, self._vrange_step[op], ty=Ty.L)
            b.store(MirConst(0), rem_home, ty=Ty.L)
            pos_s, neg_s, pos_ok, neg_ok, done = (self._cont() for _ in range(5))
            b.jnz(b.cmp('csgtl', step_v, 0, ty=Ty.W), pos_s, neg_s)
            b.block(pos_s)
            diff_p = b.sub(stop_v, start_v)
            b.jnz(b.cmp('csgtl', diff_p, 0, ty=Ty.W), pos_ok, done)
            b.block(pos_ok)
            b.store(b.div(b.add(diff_p, b.sub(step_v, 1)), step_v), rem_home, ty=Ty.L)
            b.jmp(done)
            b.block(neg_s)
            neg_step = b.sub(0, step_v)
            diff_n = b.sub(start_v, stop_v)
            b.jnz(b.cmp('csgtl', diff_n, 0, ty=Ty.W), neg_ok, done)
            b.block(neg_ok)
            b.store(b.div(b.add(diff_n, b.sub(neg_step, 1)), neg_step), rem_home, ty=Ty.L)
            b.jmp(done)
            b.block(done)

        return self._pinned(None)

    def _order_frame(self, state: FrameState) -> list[MirValue]:
        """
        On a side path, for something that needs the frame as the interpreter would have it and then comes back:
        pending locals given their objects, the operand stack in its slots, the stack pointer. What the main path
        knows of the slots is not changed (the stores are this path's). The result is the objects made for the
        stack's machine numbers: the caller's to give up when it comes back - on the main path they are numbers
        still.
        """

        b = self._b
        self._virt_cache = {}
        try:
            objects = self._flush(state)
            made: list[MirValue] = []
            for depth, entry in enumerate(state.stack):
                slot = self._nlp + depth
                if self._held.get(slot) == entry:
                    continue
                form = self._frame_form(entry, objects)
                b.store(form, self._slot(slot), ty=Ty.L)
                if (
                        entry.dup or
                        isinstance(
                            entry.value,
                            (
                                VirtualTuple, VirtualList, VirtualDict, VirtualEmptyDict,
                                VirtualBoundMethod, VirtualRecord,
                            ),
                        ) or
                        (entry.local is None and entry.value.rep in (Rep.INT, Rep.FLOAT))
                ):
                    made.append(form)
        finally:
            self._virt_cache = None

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
        state = check.not_none(op.state)
        miss = self._leave(
            state, _Refill(id(op.globals), id(op.builtins), id(op.global_name), cell))

        if self.can_resolve_helper('ll_read_global_cell'):
            # Fast-path immortal globals (small ints, None, True, False, interned strings) inline in 2 instructions
            # with zero stack home; delegate deferred/counted reads to compact `ll_read_global_cell`.
            inline_refill = state.callee is None and self._fl is None and self._is_compact
            read = self._cont() if inline_refill else ''
            fast_imm, slow_cell, chk_nz, taken, done = (
                self._cont(), self._cont(cold=True), self._cont(cold=True), self._cont(cold=True), self._cont(),
            )
            if inline_refill:
                b.jmp(read)
                b.block(read)
            word_addr = b.copy(cell + _WATCHED_WORD)
            word = b.load(word_addr, ty=Ty.L, op='ldarl')
            b.jnz(b.cmp('ceql', b.and_(word, 3), 1, ty=Ty.W), fast_imm, slow_cell)
            b.block(fast_imm)
            imm_ref = b.sub(word, 1)
            b.jmp(done)
            b.block(slow_cell, cold=True)
            if inline_refill:
                empty = self._cont(cold=True)
                b.jnz(b.cmp('cnel', word, 0, ty=Ty.W), chk_nz, empty)
                b.block(empty, cold=True)
                made = self._order_frame(state)
                b.call(
                    self.helper('paal_global_watch_refill_in'),
                    [(Ty.L, b.copy(id(op.globals))), (Ty.L, b.copy(id(op.builtins))),
                     (Ty.L, MirConst(id(op.global_name))), (Ty.L, MirConst(cell))],
                    ty=None)
                for form in made:
                    b.sr_close(form)  # (the stack's machine numbers stay machine numbers)
                b.jnz(b.cmp('cnel', b.load(b.copy(cell + _WATCHED_WORD), ty=Ty.L, op='ldarl'), 0, ty=Ty.W), read, miss)
            else:
                b.jnz(b.cmp('cnel', word, 0, ty=Ty.W), chk_nz, miss)
            b.block(chk_nz, cold=True)
            slow_ref = check.not_none(b.call(
                self.helper('ll_read_global_cell'),
                [(Ty.L, word_addr), (Ty.L, word), (Ty.L, b.tid)],
                ty=Ty.L,
            ))
            b.jnz_nonnull(slow_ref, taken, miss)
            b.block(taken, cold=True)
            b.jmp(done)
            b.block(done)
            out = b.tmp()
            b.emit(MirPhi(out, Ty.L, ((fast_imm, imm_ref), (taken, slow_ref))))
            return out

        home = check.not_none(self._default_home)
        read, filled, deferred, other, still, immortal, counted, taken, done = (self._cont() for _ in range(9))
        empty = self._cont(cold=True) if (state.callee is None and self._fl is None) else miss
        b.jmp(read)
        b.block(read)
        word = b.load(b.copy(cell + _WATCHED_WORD), ty=Ty.L, op='ldarl')
        b.jnz(b.cmp('cnel', word, 0, ty=Ty.W), filled, empty)
        if state.callee is None and self._fl is None:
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
            b.jnz(b.cmp('cnel', b.load(b.copy(cell + _WATCHED_WORD), ty=Ty.L, op='ldarl'), 0, ty=Ty.W), read, miss)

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

    def _emit_close_if_nofin(self, ref: MirValue, slow: str, cont: str) -> None:
        """
        Fast-path `Release` decref without flushing the frame: inline `sr_close_fast`, then (in compact
        functions) inline `PyFloatObject` freelist recycle, then `ll_close_sr_if_nofin` for all other
        finalizer-free built-ins, falling through to `slow` only if a destructor might run Python.
        """

        b = self._b
        check_nofin = self._cont(cold=True)
        b.jnz(b.sr_close_fast(ref), check_nofin, cont)
        b.block(check_nofin, cold=True)
        if self._is_compact and not self._fast:
            # Direct MIR for `try_close_float_freelist_inline`: avoids `emit_inline`/`ast.parse` on every Release.
            call_nofin = self._cont(cold=True)
            (
                chk_tid,
                chk_loc,
                chk_sh,
                chk_tr,
                chk_fl,
                push_fl,
            ) = (
                self._cont(cold=True),
                self._cont(cold=True),
                self._cont(cold=True),
                self._cont(cold=True),
                self._cont(cold=True),
                self._cont(cold=True),
            )
            obj = b.sr_as_obj_borrow(ref)
            tp = b.load(b.add(obj, _OBJ.ob_type_offset), ty=Ty.L)
            b.jnz(b.cmp('ceql', tp, _LL['float_type_addr'], ty=Ty.W), chk_tid, call_nofin)
            b.block(chk_tid, cold=True)
            otid = b.load(b.add(obj, _OBJ.ob_tid_offset), ty=Ty.L, atomic='relaxed')
            b.jnz(b.cmp('ceql', otid, b.tid, ty=Ty.W), chk_loc, call_nofin)
            b.block(chk_loc, cold=True)
            loc = b.load_u32(b.add(obj, _OBJ.ob_ref_local_offset), atomic='relaxed')
            b.jnz(b.cmp('ceqw', loc, 1, ty=Ty.W), chk_sh, call_nofin)
            b.block(chk_sh, cold=True)
            sh = b.load(b.add(obj, _OBJ.ob_ref_shared_offset), ty=Ty.L, op='ldarl')
            b.jnz(b.cmp('ceql', sh, 0, ty=Ty.W), chk_tr, call_nofin)
            b.block(chk_tr, cold=True)
            tr = b.load(MirConst(_LL['ref_tracer_func_addr']), ty=Ty.L)
            b.jnz(b.cmp('ceql', tr, 0, ty=Ty.W), chk_fl, call_nofin)
            b.block(chk_fl, cold=True)
            fl = b.add(self._tstate, _LL['tstate_freelists_floats_offset'])
            sz = b.load(b.add(fl, _LL['freelist_size_offset']), ty=Ty.L)
            b.jnz(b.cmp('cultl', sz, _LL['floats_maxfreelist'], ty=Ty.W), push_fl, call_nofin)
            b.block(push_fl, cold=True)
            b.store(MirConst(0), b.add(obj, _OBJ.ob_ref_local_offset), ty=Ty.W, atomic='relaxed')
            b.store(b.load(fl, ty=Ty.L), obj, ty=Ty.L, atomic='relaxed')
            b.store(obj, fl, ty=Ty.L)
            b.store(b.add(sz, 1), b.add(fl, _LL['freelist_size_offset']), ty=Ty.L)
            b.jmp(cont)
            b.block(call_nofin, cold=True)
        need_leave = check.not_none(b.call(
            self.helper('ll_close_sr_if_nofin'),
            [(Ty.L, ref), (Ty.L, self._tstate), (Ty.L, b.tid)],
            ty=Ty.W,
        ))
        b.jnz(need_leave, slow, cont)

    def _release(self, op: Release, *, leave: bool) -> None:
        # `leave`: for tests - the path that may run Python is always taken, and always ends in the interpreter
        b = self._b
        state = check.not_none(op.state)
        if self._fl is not None:
            ref = self._val(op.args[0])
            slow = self._cont(cold=True)
            cont = self._cont()
            if leave or self.sides == self._force_side:
                b.jmp(slow)
            else:
                self._emit_close_if_nofin(ref, slow, cont)

            self.sides += 1
            b.block(slow, cold=True)
            self._fl.emit_resume_exit(
                state,
                offset=op.at.offset,
                next_offset=state.instr.resume_offset,
                pending_drop=ref,
                extra_drops=[self._val(o) for o in op.args[1:]],
            )
            b.block(cont)
            return

        if state.callee is not None:
            self._resuming.release_in_body(op, leave=leave)
            return

        ref = self._val(op.args[0])
        if op.observed:
            # the frame in order first, whatever the reference is to; then it is given up, and the code goes on
            self._sync(state)
            b.set_instr_ptr(op.at.offset)
            b.sr_xclose(ref)
            if leave:
                self.emit_unlock_all_array_locks()
                self._close_owned_vrs(state)
                for v in state.drops:
                    b.sr_xclose(self._val(v))
                for other in op.args[1:]:
                    b.sr_xclose(self._val(other))
                b.set_instr_ptr(state.instr.resume_offset)
                b.ret(DEOPT_SENTINEL)
                b.block(self._cont())

            return

        if (
                self._fast and
                not leave and
                self._force_side is None and
                not self.deps.has_deps and
                not state.pending and
                not any(
                    e.dup or
                    isinstance(
                        e.value,
                        (VirtualTuple, VirtualList, VirtualDict, VirtualEmptyDict, VirtualBoundMethod, VirtualRecord),
                    ) or
                    (e.local is None and e.value.rep in (Rep.INT, Rep.FLOAT))
                    for e in state.stack
                )
        ):
            # First-tier compact release (3 MIR blocks instead of 7): sync frame, delegate no-finalizer
            # decrefs (immortals, refcount > 1, ints/floats/strings/etc.) to `ll_close_sr_if_nofin`, and
            # only close + check `frame->frame_obj` when a destructor might actually run Python (avoiding
            # false deopts when `frame->frame_obj` was already materialized earlier, e.g. StopAsyncIteration).
            self._sync(state)
            b.set_instr_ptr(op.at.offset)
            need = check.not_none(b.call(
                self.helper('ll_close_sr_if_nofin'),
                [(Ty.L, ref), (Ty.L, self._tstate), (Ty.L, b.tid)],
                ty=Ty.W,
            ))
            slow = self._cont(cold=True)
            left = self._cont(cold=True)
            cont = self._cont()
            b.jnz(need, slow, cont)
            b.block(slow, cold=True)
            b.sr_xclose(ref)
            frame_obj = b.load(b.add(b.frame, _OBJ.frame_frame_obj_offset), ty=Ty.L)
            b.jnz_nonnull(frame_obj, left, cont)
            b.block(left, cold=True)
            self.emit_unlock_all_array_locks()
            self.materialize_viter_slots(state)
            for v in state.drops:
                b.sr_xclose(self._val(v))
            for other in op.args[1:]:
                b.sr_xclose(self._val(other))
            b.set_instr_ptr(state.instr.resume_offset)
            b.ret(DEOPT_SENTINEL)
            b.block(cont)
            return

        slow = self._cont(cold=True)
        cont = self._cont()
        if op.quiet:
            if leave or self.sides == self._force_side:
                b.jmp(slow)
            else:
                self._emit_close_if_nofin(ref, slow, cont)

            self.sides += 1
            b.block(slow, cold=True)
            self.emit_unlock_all_array_locks()
            self._virt_cache = {}
            try:
                objects = self._flush(state)
                for depth, entry in enumerate(state.stack):
                    slot = self._nlp + depth
                    if self._held.get(slot) == entry:
                        continue
                    self._store_viter_slot(slot, entry, self._frame_form(entry, objects))
            finally:
                self._virt_cache = None

            self._set_sp(len(state.stack))
            b.set_instr_ptr(op.at.offset)
            self.materialize_viter_slots(state, sliced_only=True)
            b.sr_xclose(ref)
            self.materialize_viter_slots(state)
            self._close_owned_vrs(state)
            for v in state.drops:
                b.sr_xclose(self._val(v))
            for other in op.args[1:]:
                b.sr_xclose(self._val(other))
            b.set_instr_ptr(state.instr.resume_offset)
            b.ret(DEOPT_SENTINEL)
            b.block(cont)
            return

        if leave or self.sides == self._force_side:
            b.jmp(slow)
        else:
            self._emit_close_if_nofin(ref, slow, cont)

        self.sides += 1

        # The reference may be the object's last: its deallocation can run Python, which finds the frame as the
        # interpreter would have it - pending locals given their objects, the operand stack in its slots (a machine
        # number as an object made for the occasion), the instruction the one being run.
        b.block(slow, cold=True)
        self._virt_cache = {}
        try:
            objects = self._flush(state)
            made: list[MirValue] = []
            for depth, entry in enumerate(state.stack):
                slot = self._nlp + depth
                if self._held.get(slot) == entry:
                    continue
                form = self._frame_form(entry, objects)
                b.store(form, self._slot(slot), ty=Ty.L)
                if (
                        entry.dup or
                        isinstance(
                            entry.value,
                            (
                                VirtualTuple, VirtualList, VirtualDict, VirtualEmptyDict,
                                VirtualBoundMethod, VirtualRecord,
                            ),
                        ) or
                        (entry.local is None and entry.value.rep in (Rep.INT, Rep.FLOAT))
                ):
                    made.append(form)
        finally:
            self._virt_cache = None

        self._set_sp(len(state.stack))
        b.set_instr_ptr(op.at.offset)
        left = self._cont(cold=True)
        back = self._cont(cold=True)
        b.sr_xclose(ref)
        if leave:
            b.jmp(left)
        else:
            # Python that ran can have written this frame's locals only through a frame object (docs/74)
            frame_obj = b.load(b.add(b.frame, _OBJ.frame_frame_obj_offset), ty=Ty.L)
            b.jnz_nonnull(frame_obj, left, back)

        b.block(left, cold=True)
        self.emit_unlock_all_array_locks()
        self.materialize_viter_slots(state)
        self._close_owned_vrs(state)
        for v in state.drops:
            b.sr_xclose(self._val(v))
        for other in op.args[1:]:
            b.sr_xclose(self._val(other))
        b.set_instr_ptr(state.instr.resume_offset)
        b.ret(DEOPT_SENTINEL)
        b.block(back, cold=True)
        self.emit_deps_cold_check(left)
        for form in made:
            b.sr_close(form)  # (the stack's machine numbers stay machine numbers)
        b.jmp(cont)
        b.block(cont)

    def _generic(self, op: Generic) -> MirValue | None:
        instr = op.instr
        oi = instr.opinfo
        state = check.not_none(op.state)
        if state.callee is None and state.pending:
            self._virt_cache = {}
            try:
                objects = self._flush(state)
                self._sync(state, objects)
            finally:
                self._virt_cache = None
        else:
            self._sync(state)
        self._note(instr)
        flag = generic.lower_generic(self, op)  # (the instruction by its recipe: lowering.generic, docs/82)
        self._forget_from(len(state.stack) - oi.pops(instr.oparg))
        if oi.control == 'next' and self._fl is None and state.callee is None and state.pending:
            b = self._b
            fo_ok, fo_leave = self._cont(), self._cont(cold=True)
            frame_obj = b.load(b.add(self._frame, _OBJ.frame_frame_obj_offset), ty=Ty.L)
            b.jnz_nonnull(frame_obj, fo_leave, fo_ok)
            b.block(fo_leave, cold=True)
            self.emit_leave_after_op(instr, state, oi.pops(instr.oparg), (), taken=True, generic_done=True)
            b.block(fo_ok)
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
        self.emit_unlock_all_array_locks(hot=True)
        self._set_sp(0)  # (the frame is torn down as deep as it says it is)
        if self._fl is not None and self._fl.unboxed_ret_int:
            if v.rep is Rep.INT:
                ub_ret: MirValue = self._val(v)
            elif isinstance(v, Const) and type(v.obj) is int:
                ub_ret = MirConst(v.obj)
            elif isinstance(v, BoxInt):
                ub_ret = self._val(v.args[0])
                if v not in self._fl.skip_return_mats and term.owned:
                    b.sr_xclose(self._val(v))
            elif isinstance(v, MaterializeLocal):
                ub_ret = self._val(v.args[0])
            else:
                raise TypeError(f'unexpected unboxed_ret_int return value: {v!r}')
            self._fl.emit_epilogue_cleanup()
            b.ret(ub_ret)
            return

        if v.rep is Rep.INT:
            raw = self._val(v)
            if isinstance(raw, MirConst) and _SMALL_INT_LO <= raw.value < _SMALL_INT_HI:
                ret_v: MirValue = MirConst(_OBJ.small_int_addr(raw.value))
            else:
                fast, slow = self._cont(), self._cont(cold=True)
                b.jnz(b.cmp('cultl', b.sub(raw, _SMALL_INT_LO), _SMALL_INT_COUNT, ty=Ty.W), fast, slow)
                b.block(fast)
                r_f = b.add(_SMALL_INT_ZERO, b.mul(raw, _SMALL_INT_STRIDE))
                if self._fl is not None:
                    self._fl.emit_epilogue_cleanup()
                b.ret(r_f)
                b.block(slow, cold=True)
                r_s = self._box(raw, Rep.INT)
                if self._fl is not None:
                    self._fl.emit_epilogue_cleanup()
                b.ret(r_s)
                return

        elif v.rep is Rep.FLOAT:
            ret_v = self._box(self._val(v), Rep.FLOAT)

        else:
            ret_v = b.sr_as_obj_steal(self._frame_form(StackEntry(v, term.owned)))

        if self._fl is not None:
            self._fl.emit_epilogue_cleanup()
        b.ret(ret_v)

    def _block(self, block: Block) -> None:
        b = self._b
        b.in_loop = block.loop
        b.heading('hir (block)', here=False)
        b.block(self._label(block))
        self._held = {}
        for phi in block.phis:
            self._t[phi] = b.load(self._homes[phi], ty=_TY[check.not_none(phi.rep)])
        ops = block.ops[2:] if (self._fl is not None and block is self._fl.coro_start) else block.ops
        bail_op = self._fl.bailed_at.get(block) if self._fl is not None else None
        i = 0
        n_ops = len(ops)
        while i < n_ops:
            op = ops[i]
            if (
                    self._fl is not None and
                    self._fl.coro_sync and
                    isinstance(op, Release) and
                    not op.quiet and
                    self._coro_rset is not None and
                    all(is_reachable_const_none(a, self._coro_rset, self._coro_phi_owner) for a in op.args)
            ):
                i += 1
                continue

            if self._fl is not None and op is bail_op:
                self._fl.emit_resume_exit(check.not_none(op.state))
                return

            if (
                    isinstance(op, ArrayUnlock) and
                    self.can_resolve_helper('ll_unlock_array_slots') and
                    i + 1 < n_ops and
                    isinstance(ops[i + 1], ArrayUnlock)
            ):
                j = i + 1
                while j < n_ops and isinstance(ops[j], ArrayUnlock) and ops[j] is not bail_op:
                    j += 1
                if j - i >= 2:
                    run_slots = [ta.cast(ArrayUnlock, ops[k]).slot for k in range(i, j)]
                    if all(0 <= s < self._array_lock_count for s in run_slots):
                        lo_s = min(run_slots)
                        hi_s = max(run_slots)
                        if hi_s - lo_s + 1 == len(run_slots) and len(set(run_slots)) == len(run_slots):
                            b.call(
                                self.helper('ll_unlock_array_slots'),
                                [(Ty.L, self.array_lock_slot(lo_s)), (Ty.L, MirConst(hi_s - lo_s + 1))],
                                ty=None,
                            )
                            i = j
                            continue

            self._cur_cold_deps = op in self._cold_deps_ops
            self._op(op)
            i += 1

        self._cur_cold_deps = block in self._cold_deps_for_iter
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
                if term.start_offset > 0:
                    ways.append((0, term.start))
                for offset, target in ways:
                    other = self._cont()
                    b.jnz(b.cmp('ceql', at, offset, ty=Ty.W), self._label(target), other)
                    b.block(other)

                b.ret(DEOPT_SENTINEL)  # not a place this code knows: the frame is the interpreter's, untouched

        elif isinstance(term, Raise):
            if self._fl is not None:
                self._fl.emit_resume_exit(term.state, offset=term.instr.offset)
            else:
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
                self._resuming.for_iter_callee(term)

            elif (
                    len(term.state.stack) >= 2 and
                    isinstance(term.state.stack[-2].value, (VirtualSeqIter, VirtualEnumIter))
            ):
                vsi = term.state.stack[-2].value
                self._note(term.instr)
                is_arr_int = isinstance(vsi, VirtualSeqIter) and vsi.unboxed_int
                for_iter_virtual(
                    self,
                    vsi.kind,
                    self._obj(vsi.args[0]),
                    self._viter_idx[vsi],
                    self.stack_slot(term.instr.stack_depth),
                    self._label(term.body),
                    self._label(term.exhausted),
                    enum_idx_home=self._enum_idx_home if isinstance(vsi, VirtualEnumIter) else None,
                    reverse=isinstance(vsi, VirtualSeqIter) and vsi.reverse,
                    end_home=self._viter_end.get(vsi) if isinstance(vsi, VirtualSeqIter) else None,
                    range_idx_home=self._range_idx_home if is_arr_int else None,
                    leave_lbl=self._leave(term.state) if is_arr_int else None,
                )

            elif len(term.state.stack) >= 2 and isinstance(term.state.stack[-2].value, VirtualTupleIter):
                vti = term.state.stack[-2].value
                self._note(term.instr)
                for_iter_virtual_tuple(
                    self,
                    [self._val(a) for a in vti.args],
                    self._viter_idx[vti],
                    self.stack_slot(term.instr.stack_depth),
                    self._label(term.body),
                    self._label(term.exhausted),
                    reverse=vti.reverse,
                )

            elif len(term.state.stack) >= 2 and isinstance(term.state.stack[-2].value, VirtualRangeIter):
                vri = term.state.stack[-2].value
                self._note(term.instr)
                step_val: MirValue = (
                    MirConst(vri.args[2].value)
                    if isinstance(vri.args[2], ConstInt)
                    else b.load(self._vrange_step[vri], ty=Ty.L)
                )
                for_iter_virtual_range(
                    self,
                    self._vrange_cur[vri],
                    self._vrange_rem[vri],
                    step_val,
                    check.not_none(self._range_idx_home),
                    self._label(term.body),
                    self._label(term.exhausted),
                )

            elif len(term.state.stack) >= 2 and isinstance(term.state.stack[-2].value, VirtualDictIter):
                vdi = term.state.stack[-2].value
                self._note(term.instr)
                for_iter_virtual_dict(
                    self,
                    vdi.mode,
                    self._obj(vdi.args[0]),
                    self._vdict_pos[vdi],
                    self._vdict_used[vdi],
                    self._vdict_rem[vdi],
                    self.stack_slot(term.instr.stack_depth),
                    self._dict_val_home if vdi.mode == 2 else None,
                    self._label(term.body),
                    self._label(term.exhausted),
                    self._leave(term.state),
                    frozen=vdi.frozen,
                )

            elif len(term.state.stack) >= 2 and isinstance(term.state.stack[-2].value, VirtualSetIter):
                vsi_s = term.state.stack[-2].value
                self._note(term.instr)
                for_iter_virtual_set(
                    self,
                    self._obj(vsi_s.args[0]),
                    self._vset_pos[vsi_s],
                    self._vset_used[vsi_s],
                    self._vset_rem[vsi_s],
                    self.stack_slot(term.instr.stack_depth),
                    self._label(term.body),
                    self._label(term.exhausted),
                    self._leave(term.state),
                    frozen=vsi_s.frozen,
                )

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
                    state=state,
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
        prev_ast_cache = push_inline_ast_cache()
        try:
            return self._lower_body()
        finally:
            pop_inline_ast_cache(prev_ast_cache)

    def _lower_body(self) -> Function:
        b = self._b
        order = (
            self._fl.active_order
            if self._fl is not None else
            self._graph.reachable()
        )
        total_ops = sum(len(blk.ops) for blk in order)
        self._is_small = len(order) <= 24 and total_ops <= 250
        self._is_compact = len(order) <= 220 and total_ops <= 900
        b.block('start')
        if self._header is not None:
            b.comment(self._header)

        if self._fl is not None:
            self._fl.init_slots(order)
        else:
            self._lp = b.localsplus()
            b.fn.meta['localsplus'] = self._lp
            b.fn.meta['nlocalsplus'] = self._nlp

        # the breaker word's version as the code is entered: what the checks after calls and on back-edges compare
        # the word with (one compare for "something is pending, or the code is watched now")
        self._entry_ivers = b.and_(
            b.load(b.add(self._tstate, _OBJ.tstate_eval_breaker_offset), ty=Ty.L, atomic='relaxed'),
            ~_OBJ.eval_events_mask)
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

        max_alock = max(
            (op.lock_slot for blk in order for op in blk.ops if isinstance(op, ArrayBuf) and op.lock_slot >= 0),
            default=-1,
        )
        if max_alock >= 0 and self.can_resolve_helper('PyMutex_Unlock'):
            self._array_lock_count = max_alock + 1
            self._array_lock_buf = b.alloc8(8 * self._array_lock_count)

        max_acache = max(
            (s for blk in order for op in blk.ops if isinstance(op, ArrayCacheLoad) for s, _, _, _ in op.specs),
            default=-1,
        )
        if max_acache >= 0 and self.can_resolve_helper('ll_array_cache_load_batch'):
            self._array_cache_count = max_acache + 1
            self._array_cache_buf = b.alloc8(8 + 24 * self._array_cache_count)

        for block in order:
            for phi in block.phis:
                self._homes[phi] = b.alloc8(8)

            for op in block.ops:
                if isinstance(op, (VirtualSeqIter, VirtualTupleIter, VirtualEnumIter)):
                    self._viter_idx[op] = b.alloc8(8)
                    if isinstance(op, VirtualSeqIter) and op.sliced:
                        self._viter_end[op] = b.alloc8(8)
                    if isinstance(op, VirtualSeqIter) and op.unboxed_int and self._range_idx_home is None:
                        self._range_idx_home = b.alloc8(8)
                    if isinstance(op, VirtualEnumIter) and self._enum_idx_home is None:
                        self._enum_idx_home = b.alloc8(8)

                elif isinstance(op, VirtualRangeIter):
                    self._vrange_cur[op] = b.alloc8(8)
                    self._vrange_rem[op] = b.alloc8(8)
                    if not isinstance(op.args[2], ConstInt):
                        self._vrange_step[op] = b.alloc8(8)
                    if self._range_idx_home is None:
                        self._range_idx_home = b.alloc8(8)

                elif isinstance(op, VirtualDictIter):
                    self._vdict_pos[op] = b.alloc8(8)
                    self._vdict_used[op] = b.alloc8(8)
                    self._vdict_rem[op] = b.alloc8(8)
                    if op.mode == 2 and self._dict_val_home is None:
                        self._dict_val_home = b.alloc8(8)

                elif isinstance(op, VirtualSetIter):
                    self._vset_pos[op] = b.alloc8(8)
                    self._vset_used[op] = b.alloc8(8)
                    self._vset_rem[op] = b.alloc8(8)

        if any(
            (
                isinstance(op, LoadField) and
                (
                    op.has_default or
                    bool(op.cold_attr) or
                    (op.managed_dict and op.valid_offset > 0 and bool(op.attr))
                )
            ) or
            (isinstance(op, Leaf) and op.instr.opinfo.name == 'GET_AWAITABLE') or
            isinstance(op, ReadGlobal) or op.MEETS
            for block in order
            for op in block.ops
        ):
            self._default_home = b.alloc8(8)

        if any(op.MEETS_W for block in order for op in block.ops):
            self._default_home_w = b.alloc8(4)
        words = max((op.SCRATCH for block in order for op in block.ops), default=0)
        vti_words = max(
            (
                len(op.specs) * 3 if isinstance(op, ArrayCacheLoad) else
                1 if isinstance(op, VirtualSeqIter) else
                len(op.args)
                for block in order
                for op in block.ops
                if isinstance(op, (VirtualTupleIter, ArrayCacheLoad))
                or (isinstance(op, VirtualSeqIter) and op.unboxed_int)
                or (isinstance(op, (StrConcat, BytesConcat)) and len(op.args) > 3)
            ),
            default=0,
        )
        words = max(words, vti_words)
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
            self._iter_idx_home = b.alloc8(8)

        if (
            self._fl is None and
            any(
                (op.state is not None and op.state.callee is None)
                for block in order
                for op in block.ops
            )
        ):
            self._leave_off_home = b.alloc8(8)

        if callees and self._fl is None:
            chains = [c.chain() for c in callees]

            def _virt_extra(vs: ta.Iterable[Value | None]) -> int:
                return sum(
                    len(v.args) for v in vs
                    if isinstance(v, VirtualTuple) and 1 <= len(v.args) <= 2
                )

            max_slots = max(
                *(
                    len(cf.locals) + len(cf.stack) +
                    _virt_extra(cf.locals) + _virt_extra(e.value for e in cf.stack)
                    for chain in chains
                    for cf in chain
                ),
                *(2 * len(chain) for chain in chains),
            )
            self._callee_home = b.alloc8(8 * max_slots)
            self._resumed_home = b.alloc8(8)
            b.store(MirConst(0), self._resumed_home, ty=Ty.L)

        if self._fl is not None:
            self._fl.emit_prologue()
        else:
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

            if self.deps.has_deps:
                deps_ok, deps_bad = self._cont(), self._cont(cold=True)
                b.jnz(self._deps_ok(), deps_ok, deps_bad)
                b.block(deps_bad, cold=True)
                root = self._graph.entry.term
                if isinstance(root, Dispatch) and root.resumes:
                    b.ret(DEOPT_SENTINEL)
                else:
                    self._hand_over(self._graph.decoded.instrs[0])

                b.block(deps_ok)

        for slot in range(self._array_lock_count):
            b.store(0, self.array_lock_slot(slot), ty=Ty.L)

        if self._array_cache_count > 0:
            cbuf = check.not_none(self._array_cache_buf)
            b.store(0, cbuf, ty=Ty.L)
            for slot in range(self._array_cache_count):
                sp = self.array_cache_slot(slot)
                b.store(0, sp, ty=Ty.L)
                b.store(0, b.add(sp, 8), ty=Ty.L)
                b.store(0, b.add(sp, 16), ty=Ty.L)

        entry_blk = (
            self._fl.coro_start if self._fl is not None and self._fl.coro_start is not None else
            order[0] if self._fl is not None else
            self._graph.entry
        )
        b.jmp(self._label(entry_blk))

        for block in order:
            if self._check_abort is not None:
                self._check_abort()
            self._block(block)
        b.in_loop = False

        done: set[int] = set()
        emitted = 0

        # (a landing pad's handler block, and what leaving does, can each ask for more of the other)
        def targets() -> set[int]:
            return {p.handler.target for p in self._pad_specs}

        top_counts: dict[ta.Any, int] = {}
        counted = 0
        while emitted < len(self._leaving) or len(done) < len(targets()):
            if self._leave_off_home is not None and counted < len(self._leaving):
                for lv in self._leaving[counted:]:
                    if lv.state.callee is None and lv.refill is None:
                        bk = self._top_leave_body_key(lv.state, lv.held, None)
                        top_counts[bk] = top_counts.get(bk, 0) + 1

                counted = len(self._leaving)

            for leaving in self._leaving[emitted:]:
                self._emit_leaving(leaving, top_counts)
                emitted += 1

            self._resuming.emit_shared_exits()
            for target in sorted(targets() - done):
                done.add(target)
                self._handler(target)

        for pad in self._pad_specs:
            self._emit_pad(pad)

        for tramp, vtis, owned_vrs, drops, base_lbl in self._vti_err_tramps:
            b.block(tramp, cold=True)
            need_exc = bool(owned_vrs or drops)
            exc = (
                check.not_none(b.call(self.helper('PyErr_GetRaisedException'), [], ty=Ty.L))
                if need_exc else None
            )
            for vti in vtis:
                for a in vti.args:
                    b.sr_xclose(self._val(a))
            for vr in owned_vrs:
                for k, a in enumerate(vr.args[1:]):
                    if vr.owned_mask & (1 << k):
                        b.sr_xclose(self._val(a))
            for dv in drops:
                b.sr_xclose(self._val(dv))
            if exc is not None:
                b.call(self.helper('PyErr_SetRaisedException'), [(Ty.L, exc)], ty=None)
            b.jmp(base_lbl)

        for tramp, fl_instr, fl_state in self._fl_err_tramps:
            b.block(tramp, cold=True)
            self.emit_frameless_throw(fl_instr, fl_state)

        for tramp, targets_list, base_miss in self._miss_tramps:
            b.block(tramp, cold=True)
            for helper_name, word_addr, obj_val, extra_word in targets_list:
                cargs: list[tuple[Ty, MirValue]] = [(Ty.L, b.copy(word_addr)), (Ty.L, obj_val)]
                if extra_word is not None:
                    cargs.append((Ty.L, b.copy(extra_word) if extra_word else MirConst(0)))
                b.call(self.helper(helper_name), cargs, ty=None)
            b.jmp(base_miss)

        if self._oom is not None:
            b.block(self._oom, cold=True)
            b.call(self._fn('Py_FatalError'), [(Ty.L, MirConst(ct.addressof(_OOM_MESSAGE)))], ty=None)
            b.ret(0)

        if self._fl is not None:
            self._fl.emit_prologue_deopt_block()
        else:
            b.heading('hir (error exit)', here=False)
            b.block(ERROR_LABEL, cold=True)
            self.emit_unlock_all_array_locks()
            self._traceback_here()
            b.jmp(ERROR_RAW_LABEL)
            b.block(ERROR_RAW_LABEL, cold=True)
            self.emit_unlock_all_array_locks()
            b.ret(0)

        return b.fn

    def dispose(self) -> None:
        """Break Lowerer <-> CalleeResumer cycle so temporary MIR/lowering objects free immediately by refcounting."""

        self._fl = None
        if self.deps.has_deps:
            self.deps.finalize()

        self._resuming = None  # type: ignore[assignment]
        self._b = None  # type: ignore[assignment]
        self._t.clear()
        self._leaving.clear()
        self._leave_labels.clear()
        self._shared_leave_bodies.clear()
        self._pad_specs.clear()
        self._pads.clear()
        self._vti_err_tramps.clear()
        self._fl_err_tramps.clear()
        self._miss_tramps.clear()
        self._homes.clear()
        self._viter_idx.clear()
        self._viter_end.clear()
        self._vrange_cur.clear()
        self._vrange_rem.clear()
        self._vrange_step.clear()
        self._subtype_tables.clear()
        self._array_lock_buf = None
        self._array_lock_count = 0
        self._array_cache_buf = None
        self._array_cache_count = 0
