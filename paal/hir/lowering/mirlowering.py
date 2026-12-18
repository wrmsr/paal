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
from ...mir.nodes import ColdCall
from ...mir.nodes import ColdExit
from ...mir.nodes import Const as MirConst
from ...mir.nodes import Function
from ...mir.nodes import Phi as MirPhi
from ...mir.nodes import Temp
from ...mir.nodes import Value as MirValue
from ...sites.caches import GlobalCacheCells
from ...targets import get_native_target
from ...utils import check
from ...utils import dataclasses as dc
from ..ir.graphs import Block
from ..ir.graphs import Dispatch
from ..ir.graphs import ForIter
from ..ir.graphs import Graph
from ..ir.graphs import Leave
from ..ir.graphs import Return
from ..ir.graphs import Send
from ..ir.ops import ArrayBuf
from ..ir.ops import ArrayCacheLoad
from ..ir.ops import ArrayUnlock
from ..ir.ops import BackEdge
from ..ir.ops import BoxBool
from ..ir.ops import BoxInt
from ..ir.ops import BytesConcat
from ..ir.ops import CallBound
from ..ir.ops import CallKnown
from ..ir.ops import Const
from ..ir.ops import ConstInt
from ..ir.ops import FloatBinary
from ..ir.ops import Generic
from ..ir.ops import GuardGlobal
from ..ir.ops import GuardVersionSet
from ..ir.ops import IntAbs
from ..ir.ops import IntBinary
from ..ir.ops import Landing
from ..ir.ops import Leaf
from ..ir.ops import LoadField
from ..ir.ops import MaterializeLocal
from ..ir.ops import Null
from ..ir.ops import Op
from ..ir.ops import ReadGlobal
from ..ir.ops import Release
from ..ir.ops import StoreField
from ..ir.ops import StoreLocal
from ..ir.ops import StoreMember
from ..ir.ops import StrConcat
from ..ir.ops import UnboxFloat
from ..ir.ops import UnboxInt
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
from ..ir.optraits import CAN_LEAVE_OPS
from ..ir.optraits import NO_RELEASE_STATIC_OPS
from ..ir.optraits import VIRTUAL_STATIC_VALUE_OPS
from ..ir.optraits import VIRTUAL_VALUE_OPS
from ..ir.optraits import is_virtual_composite
from ..ir.optraits import is_virtual_ref_iter
from ..ir.optraits import is_virtual_value
from ..ir.reps import Rep
from ..ir.states import FrameState
from ..ir.states import StackEntry
from ..ir.values import Phi
from ..ir.values import Value
from ..lifting.errors import HirUnsupportedError
from ..lifting.plans import SitePlans
from ..lifting.subtypes import populate_version_table
from ..matching import CompiledMatcher
from ..matching import RuleSet
from ..matching import compile_matcher
from . import arith
from . import attributes as _attributes  # noqa: F401  (its rules)
from . import builtins as _builtins  # noqa: F401  (its rules)
from . import calls as _calls  # noqa: F401  (its rules)
from . import depsplan
from . import fields
from . import generic
from . import leaves as _leaves  # noqa: F401  (its rules)
from . import releases
from . import virtuals
from .deoptemit import DeoptEmitter
from .deoptvm import DEOPT_TABLE_PLACEHOLDER
from .deoptvm import DeoptTableBuilder
from .deps import DepSet
from .frameless import FRAMELESS_THROW_LEAF
from .frameless import FramelessHelper
from .frameless import frameless_params
from .frameless import is_reachable_const_none
from .frameless import reachable_from
from .resuming import ActiveCallee
from .resuming import CalleeResumer
from .rules import SKIP_OUT
from .rules import Emitter
from .rules import LowerResult
from .sitewords import SiteWords
from .termrules import TermLowerCtx
from .termrules import default_term_matcher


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


_DEFAULT_LOWER_TABLE_FN: ta.Callable[
    [],
    ta.Mapping[type, ta.Callable[[ta.Any, ta.Any], LowerResult | None]],
] | None = None


def _get_default_lower_table() -> ta.Mapping[type, ta.Callable[[ta.Any, ta.Any], LowerResult | None]]:
    global _DEFAULT_LOWER_TABLE_FN
    fn = _DEFAULT_LOWER_TABLE_FN
    if fn is None:
        from .corerules import default_lower_table  # noqa: PLC0415

        _DEFAULT_LOWER_TABLE_FN = fn = default_lower_table
    return fn()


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
    miss_targets: tuple[tuple[str, int, MirValue, int | None, bool], ...] = ()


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
            rules: RuleSet[Lowerer, LowerResult] | None = None,
            matcher: CompiledMatcher[Lowerer, LowerResult] | None = None,
            term_matcher: CompiledMatcher[TermLowerCtx, None] | None = None,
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
        self._forced_leave: bool = False
        self._init_matchers(rules=rules, matcher=matcher, term_matcher=term_matcher)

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
        self._tcs_home: Temp | None = None
        self._tcs_val: Temp | None = None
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
        self._handler_entries: dict[int, Block] = (
            {r.offset: r.block for r in root.handlers} if isinstance(root, Dispatch) else {}
        )

        self._init_lower_tables()
        order = reachable_from(coro_start) if coro_start is not None else graph.reachable()
        self._init_global_cells(order, helpers, use_deps=use_deps)
        self._k = 0
        self._oom: str | None = None

    def _init_matchers(
            self,
            *,
            rules: RuleSet[Lowerer, LowerResult] | None,
            matcher: CompiledMatcher[Lowerer, LowerResult] | None,
            term_matcher: CompiledMatcher[TermLowerCtx, None] | None,
    ) -> None:
        if matcher is not None:
            self._lower_table: ta.Mapping[type, ta.Callable[..., LowerResult | None]] = matcher.table
            self._lower_fallback: ta.Callable[..., LowerResult | None] | None = matcher.fallback
        elif rules is not None:
            cm = compile_matcher(rules)
            self._lower_table = cm.table
            self._lower_fallback = cm.fallback
        else:
            self._lower_table = _get_default_lower_table()
            self._lower_fallback = None
        self._term_matcher: CompiledMatcher[TermLowerCtx, None] = (
            term_matcher if term_matcher is not None else default_term_matcher()
        )
        self._term_table = self._term_matcher.table
        self._term_fallback = self._term_matcher.fallback

    def _init_lower_tables(self) -> None:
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
        self.deopt_table = DeoptTableBuilder()
        self._deopt_emit = DeoptEmitter(self)
        self._use_deopt_vm: bool = self.can_resolve_helper('paal_hir_deopt_vm')
        self._ret_deopt_lbl: str | None = None
        self._leaving: list[_Leaving] = []
        self._leave_labels: dict[ta.Any, str] = {}
        self._leave_off_home: Temp | None = None
        self._shared_leave_bodies: dict[ta.Any, str] = {}
        self._virt_cache: dict[VirtualRecord | VirtualTuple | VirtualList | VirtualDict, MirValue] | None = None
        # the words its sites' caches are (Emitter.site_words): the compile's, kept with its code
        self.words = SiteWords()
        self._subtype_tables: dict[tuple[ta.Any, ...], int] = {}
        # Compile-synthesized tuples (`classes_asked_about` on `paal-scratch`) lowered through 8-byte cells populated
        # with clean-heap tuples on commit so scratch-allocated tuples never pin scratch mimalloc GC pages.
        self._synth_tuples: frozenset[int] = frozenset(self._graph.synth_tuples)
        self.deferred_tuples: list[tuple[_rt.RawWords, tuple[ta.Any, ...]]] = []
        self._deferred_tuple_cells: dict[int, int] = {}

    def _init_global_cells(self, order: list[Block], helpers: dict[str, int], *, use_deps: bool) -> None:
        # the cells the bodies spliced in read their globals through (GuardGlobal): one each, the runtime's own
        # memory - its dict watcher writes them - held with the compiled code; each filled now, so that the first
        # time through finds what the compile found
        guards = [op for block in order for op in block.ops if isinstance(op, (GuardGlobal, ReadGlobal))]
        self._body_cell: dict[GuardGlobal | ReadGlobal, int] = {}
        self.body_cells: GlobalCacheCells | None = None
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

        if use_deps and self._force_leave is None and self._force_side is None:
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
                        'global',
                        f'{guard.global_name}, read through a watched cell, cannot be watched',
                        # (a read of the function's own, in its own code - a global's value, a module's
                        # attribute: that one instruction can stay itself. A body's is its call's, and refused.)
                        site=(
                            check.not_none(guard.state).instr.offset
                            if isinstance(guard, ReadGlobal) or
                            check.not_none(guard.state).instr.opinfo.name == 'LOAD_ATTR'
                            else None
                        ),
                    )

    def _plan_deps(self, order: list[Block]) -> None:
        plan = depsplan.plan_deps(self._graph, order, self._handler_entries)
        if plan is not None:
            self.deps = plan.deps
            self._watched_ops = plan.watched_ops
            self._check_deps_before = plan.check_deps_before
            self._cold_deps_ops = plan.cold_deps_ops
            self._cold_deps_for_iter = plan.cold_deps_for_iter
            self._skip_mon_ops = plan.skip_mon_ops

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

    def leave_with_refill(
            self,
            state: FrameState,
            globals_addr: int,
            builtins_addr: int,
            name_addr: int,
            cell: int,
    ) -> str:
        return self._leave(state, _Refill(globals_addr, builtins_addr, name_addr, cell))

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
    def thread_code_state(self) -> MirValue:
        return check.not_none(self._tcs_val)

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

    def next_offset_of(self, offset: int) -> int:
        if self._next_off is None:
            ins = self._graph.decoded.instrs
            self._next_off = {ins[i].offset: ins[i + 1].offset for i in range(len(ins) - 1)}
        return self._next_off[offset]

    def ret_deopt_label(self) -> str:
        if self._ret_deopt_lbl is None:
            self._ret_deopt_lbl = self._cont(cold=True)
        return self._ret_deopt_lbl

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
        next_off = self.next_offset_of(instr.offset)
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
                elif (
                    entry.owned and
                    not entry.dup and
                    v.rep is Rep.REF and
                    type(v) not in NO_RELEASE_STATIC_OPS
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
                    type(entry.value) in VIRTUAL_STATIC_VALUE_OPS or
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
        virtuals.materialize_viter_slots(self, state, limit=limit, sliced_only=sliced_only)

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
        return arith.emit_float_binary(self, op, left, right, miss, const_right=const_right)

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
        return virtuals.materialize_virtual(self, v)

    def _frame_form(self, entry: StackEntry, objects: ta.Mapping[int, MirValue] | None = None) -> MirValue:
        """
        A stack entry as its frame slot holds it: an owned reference as it is, a borrowed one tagged. `objects`: the
        references pending locals have just been given, for an entry that is a borrow of one.
        """

        v = entry.value
        if entry.local is not None:
            return self._b.sr_borrow(check.not_none(objects)[entry.local])
        if is_virtual_value(v):
            return self._materialize_virtual(v)
        if is_virtual_ref_iter(v):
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

    def _leave(
            self,
            state: FrameState,
            refill: _Refill | None = None,
            miss_targets: tuple[tuple[str, int, MirValue, int | None, bool], ...] = (),
    ) -> str:
        """The label of the block that hands the frame to the interpreter at `state`."""

        miss_sig = (
            tuple(
                (h, w, o.name if isinstance(o, Temp) else check.isinstance(o, MirConst).value, ew, is_sr)
                for h, w, o, ew, is_sr in miss_targets
            )
            if miss_targets else ()
        )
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
                    miss_sig,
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
                    miss_sig,
                )
        else:
            held = {
                slot: entry for slot, entry in self._held.items()
                if slot - self._nlp < len(state.stack) and state.stack[slot - self._nlp] == entry
            }
            key = ('top', state.instr.resume_offset, self._top_leave_body_key(state, held, refill), miss_sig)

        label = self._leave_labels.get(key)
        if label is None:
            label = self._leave_labels[key] = self._cont(cold=True)
            self._leaving.append(_Leaving(label, state, held, refill, miss_targets))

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
            if is_virtual_composite(v):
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
            self._fl.emit_resume_exit(state, miss_targets=leaving.miss_targets)
            return

        refill_t = (
            (
                leaving.refill.globals_addr,
                leaving.refill.builtins_addr,
                leaving.refill.name_addr,
                leaving.refill.cell,
            )
            if leaving.refill is not None else None
        )

        if state.callee is not None:
            if self._use_deopt_vm:
                self._deopt_emit.emit_spliced_resuming(
                    leaving.label, state, leaving.held, refill_t, leaving.miss_targets,
                )
            else:
                self._resuming.emit_resuming(leaving.label, state, leaving.held, refill_t)
            return

        if self._use_deopt_vm:
            self._deopt_emit.emit_framed_leave(
                leaving.label, state, leaving.held, refill_t, leaving.miss_targets,
            )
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
    ) -> tuple[tuple[str, int, MirValue, int | None, bool], ...]:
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
        out: tuple[tuple[str, int, MirValue, int | None, bool], ...] = ()
        if opname in _RECEIVER_MISS_OPS:
            if stack and stack[-1].value is arg:
                addr = _slot_addr('receivers', instr.offset, 6)
                if addr != 0:
                    out = (('paal_profile_owner', addr, obj, None, False),)

        elif opname in ('CALL', 'CALL_KW'):
            window = instr.oparg + (3 if opname == 'CALL_KW' else 2)
            if len(stack) >= window:
                callee_val = stack[len(stack) - window].value
                rec_obj: MirValue | None = None
                rec_is_sr = False
                if callee_val is arg:
                    rec_obj = obj
                elif isinstance(arg, LoadField) and arg.args and arg.args[0] is callee_val and callee_val in self._t:
                    if self._use_deopt_vm:
                        rec_obj = self._val(callee_val)
                        rec_is_sr = True
                    else:
                        rec_obj = self._obj(callee_val)
                if rec_obj is not None:
                    addr = _slot_addr('callees', instr.offset, 7)
                    if addr != 0:
                        has_nested = any(isinstance(nc, types.CodeType) for nc in target_code.co_consts)
                        caller_code_addr = id(target_code) if has_nested else 0
                        out = (('paal_profile_callee_ex', addr, rec_obj, caller_code_addr, rec_is_sr),)

        else:
            arity = _OPERAND_MISS_ARITY.get(opname)
            if arity is not None and len(stack) >= arity:
                base = len(stack) - arity
                slots = [slot for slot in range(arity) if stack[base + slot].value is arg]
                if slots:
                    addr = _slot_addr('operand_types', instr.offset, arity)
                    if addr != 0:
                        out = tuple(('paal_profile_seen_operand', addr + slot * 8, obj, None, False) for slot in slots)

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
        if self._use_deopt_vm:
            return self._leave(state, miss_targets=targets)
        label = self._cont(cold=True)
        self._miss_tramps.append((label, tuple((h, w, o, ew) for h, w, o, ew, _ in targets), miss))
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
        arith.emit_check_s59(self, val, miss)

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
        return arith.emit_int_binary(self, op)

    def _op(self, op: Op) -> None:
        b = self._b
        forced = False
        if op in self._check_deps_before:
            b.heading('hir CheckDeps')
            self._must(self._deps_ok(), check.not_none(op.state))

        # (diagnostics: nothing unless comments are on - docs/47. What x/hirlines.py reads the asm by.)
        b.heading(f'hir Generic {op.instr.opinfo.name}' if isinstance(op, Generic) else f'hir {op.mnemonic}')
        can_leave = (
            type(op) in CAN_LEAVE_OPS or
            op.LEAVES or
            type(op) is VirtualRangeIter or
            (type(op) is IntAbs and op.checked)
        )
        if (
                op.state is not None and
                can_leave and
                not (type(op) is FloatBinary and op.op not in ('div', 'pow')) and
                not (type(op) is IntBinary and (op.op in ('min', 'max', 'and', 'or', 'xor') or not op.checked)) and
                not (type(op) is IntAbs and not op.checked) and
                not (type(op) is StoreField and op.fresh) and
                not (type(op) is StoreMember and not op.checked)
        ):
            forced = self.leaves == self._force_leave
            if forced and type(op) is not Release:
                b.jmp(self._leave(op.state))
                b.block(self._cont())

            self.leaves += 1

        if self._fl is not None and op in self._fl.skip_return_mats:
            return

        self._forced_leave = forced
        rule = self._lower_table.get(type(op))
        if rule is not None:
            res = rule(self, op)
        elif self._lower_fallback is not None:
            res = self._lower_fallback(self, op)
        else:
            raise TypeError(op)

        if res is SKIP_OUT:
            return

        if self.active_callee is not None:
            self._resuming.end_call_out(op, res)
        if op.rep is not None:
            self._t[op] = check.not_none(res)

    def _load_field(self, op: LoadField) -> MirValue:
        return fields.emit_load_field(self, op)

    def _virtual_range_iter(self, op: VirtualRangeIter) -> MirValue:
        return virtuals.emit_virtual_range_iter(self, op)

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
                    type(entry.value) in VIRTUAL_VALUE_OPS or
                    (entry.local is None and entry.value.rep in (Rep.INT, Rep.FLOAT))
                ):
                    made.append(form)
        finally:
            self._virt_cache = None

        self._set_sp(len(state.stack))
        return made

    def _read_global(self, op: ReadGlobal) -> MirValue:
        return fields.emit_read_global(self, op)

    def _store_local(self, op: StoreLocal) -> None:
        b = self._b
        addr = self._slot(op.index)
        old = b.load(addr, ty=Ty.L)
        b.store(self._val(op.args[0]), addr, ty=Ty.L)
        b.sr_xclose(old)  # (a number, or nothing: runs nothing)

    def _emit_close_if_nofin(
            self,
            ref: MirValue,
            slow: str,
            cont: str,
            *,
            val_type: type | None = None,
    ) -> None:
        releases.emit_close_if_nofin(self, ref, slow, cont, val_type=val_type)

    def _release(self, op: Release, *, leave: bool) -> None:
        releases.emit_release(self, op, leave=leave)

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

    def _try_batch_array_unlocks(self, ops: list[Op], i: int, bail_op: Op | None) -> int | None:
        n_ops = len(ops)
        if not (
                self.can_resolve_helper('ll_unlock_array_slots') and
                i + 1 < n_ops and
                isinstance(ops[i + 1], ArrayUnlock)
        ):
            return None
        j = i + 1
        while j < n_ops and isinstance(ops[j], ArrayUnlock) and ops[j] is not bail_op:
            j += 1
        if j - i < 2:
            return None
        run_slots = [ta.cast(ArrayUnlock, ops[k]).slot for k in range(i, j)]
        if not all(0 <= s < self._array_lock_count for s in run_slots):
            return None
        lo_s = min(run_slots)
        hi_s = max(run_slots)
        if hi_s - lo_s + 1 != len(run_slots) or len(set(run_slots)) != len(run_slots):
            return None
        self._b.call(
            self.helper('ll_unlock_array_slots'),
            [(Ty.L, self.array_lock_slot(lo_s)), (Ty.L, MirConst(hi_s - lo_s + 1))],
            ty=None,
        )
        return j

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

            if isinstance(op, ArrayUnlock):
                nxt_i = self._try_batch_array_unlocks(ops, i, bail_op)
                if nxt_i is not None:
                    i = nxt_i
                    continue

            self._cur_cold_deps = op in self._cold_deps_ops
            self._op(op)
            i += 1

        self._cur_cold_deps = block in self._cold_deps_for_iter
        term = block.term
        b.heading(f'hir {type(term).__name__}')
        tctx = TermLowerCtx(self, block)
        tfn = self._term_table.get(type(term))
        if tfn is not None:
            tfn(tctx, term)
        elif (tfb := self._term_fallback) is not None:
            tfb(tctx, term)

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

    def _alloc_viter_and_phi_homes(self, order: list[Block]) -> None:
        b = self._b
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

    def _alloc_scratch_and_callee_homes(self, order: list[Block]) -> None:
        b = self._b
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
            isinstance(op, ReadGlobal) or
            op.MEETS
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
                if (
                    isinstance(op, (VirtualTupleIter, ArrayCacheLoad)) or
                    (isinstance(op, VirtualSeqIter) and op.unboxed_int) or
                    (isinstance(op, (StrConcat, BytesConcat)) and len(op.args) > 3)
                )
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
            not self._use_deopt_vm and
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

        if self._fl is None and any(
            (isinstance(op, CallKnown) and (op.await_coro or (op.unboxed_sig and op.rep is Rep.INT) or (
                self._direct_entries and op.exact and not op.is_generator and op.self_known and not op.observed
            ))) or
            (isinstance(op, CallBound) and ((op.unboxed_sig and op.rep is Rep.INT) or (
                self._direct_entries and not op.ctor and not op.observed
            )))
            for block in order
            for op in block.ops
        ):
            self._tcs_home = b.alloc8(8)

    def _emit_entry_guards_and_arrays(self) -> None:
        b = self._b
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

            if self._tcs_home is not None:
                # Resolve `ThreadCodeState *` ONCE in the framed entry block so framed->frameless call sites inside
                # hot loops stay branch-free and call-free (Design A frameless tracking).
                tcs_fast, tcs_chk, tcs_hit, tcs_slow, tcs_done = (
                    self._cont(), self._cont(), self._cont(), self._cont(cold=True), self._cont(),
                )
                tlbc_idx = b.load(b.add(self._tstate, _LL['tstate_tlbc_index_offset']), ty=Ty.L, op='loadsw')
                b.jnz(b.cmp('cultl', tlbc_idx, _LL['tcs_fast_slots'], ty=Ty.W), tcs_fast, tcs_slow)
                b.block(tcs_fast)
                tcs_cand = b.load(
                    b.add(b.copy(_LL['tcs_fast_table_addr']), b.mul(tlbc_idx, 8)),
                    ty=Ty.L,
                    op='ldarl',
                )
                b.jnz(b.cmp('cnel', tcs_cand, 0, ty=Ty.W), tcs_chk, tcs_slow)
                b.block(tcs_chk)
                b.jnz(
                    b.cmp(
                        'ceql',
                        b.load(b.add(tcs_cand, _LL['tcs_tstate_offset']), ty=Ty.L, atomic='relaxed'),
                        self._tstate,
                        ty=Ty.W,
                    ),
                    tcs_hit,
                    tcs_slow,
                )
                b.block(tcs_hit)
                b.store(tcs_cand, self._tcs_home, ty=Ty.L)
                b.jmp(tcs_done)
                b.block(tcs_slow, cold=True)
                tcs_s = check.not_none(b.call(b.copy(_LL['tcs_get_slow_addr']), [(Ty.L, self._tstate)], ty=Ty.L))
                b.store(tcs_s, self._tcs_home, ty=Ty.L)
                b.jmp(tcs_done)
                b.block(tcs_done)
                self._tcs_val = b.load(self._tcs_home, ty=Ty.L)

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

    def _emit_cold_sections(self) -> None:
        b = self._b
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

        if self._ret_deopt_lbl is not None:
            b.block(self._ret_deopt_lbl, cold=True)
            b.ret(DEOPT_SENTINEL)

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

        if self.deopt_table.has_sites and not self.relocating:
            rw = self.deopt_table.allocate_raw_words()
            tbl_addr = rw.addr
            for blk in b.fn.blocks:
                for idx_i, inst in enumerate(blk.insts):
                    if isinstance(inst, ColdCall) and inst.ctx == DEOPT_TABLE_PLACEHOLDER:
                        blk.insts[idx_i] = dc.replace(inst, ctx=tbl_addr)
                if isinstance(blk.term, ColdExit) and blk.term.ctx == DEOPT_TABLE_PLACEHOLDER:
                    blk.term = dc.replace(blk.term, ctx=tbl_addr)

    def _lower_body(self) -> Function:
        b = self._b
        order = self._fl.active_order if self._fl is not None else self._graph.reachable()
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

        self._alloc_viter_and_phi_homes(order)
        self._alloc_scratch_and_callee_homes(order)
        self._emit_entry_guards_and_arrays()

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

        self._emit_cold_sections()
        return b.fn

    def dispose(self) -> None:
        """Break Lowerer <-> CalleeResumer cycle so temporary MIR/lowering objects free immediately by refcounting."""

        self._fl = None
        if self.deps.has_deps:
            self.deps.finalize()

        self._resuming = None  # type: ignore[assignment]
        self._deopt_emit = None  # type: ignore[assignment]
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
