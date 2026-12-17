"""
Call dispatch, polymorphic splitting, constructor/bound-call lifting, and CFG-level function splicing (docs/79).

Extracted from `lifter.py` so `Lifter` stays focused on single-function bytecode lifting and SSA construction while
all inlining, polymorphic dispatch, and callee-body CFG splicing live in one cohesive collaborator.
"""
import itertools
import opcode
import sys
import types
import typing as ta

from ... import _rt
from ...bytecode.codeattrs import code_bytes
from ...bytecode.codeattrs import code_freevars
from ...bytecode.codeattrs import code_varnames
from ...bytecode.codeattrs import has_cellvars
from ...bytecode.decoding import Block as DecodedBlock
from ...bytecode.decoding import DecodedCode
from ...bytecode.decoding import DecodedInstr
from ...bytecode.decoding import UnsupportedError
from ...bytecode.decoding import decode
from ...cpy.layout import object_layout
from ...utils import check
from ...utils import dataclasses as dc
from ..ir import ops as _ops
from ..ir.graphs import Block
from ..ir.graphs import Branch
from ..ir.graphs import ForIter
from ..ir.graphs import Jump
from ..ir.graphs import Leave
from ..ir.graphs import Raise
from ..ir.ops import AllocInstance
from ..ir.ops import BackEdge
from ..ir.ops import BoolOf
from ..ir.ops import BoxBool
from ..ir.ops import BuildDict
from ..ir.ops import Call
from ..ir.ops import CallBound
from ..ir.ops import CallEx
from ..ir.ops import CallKnown
from ..ir.ops import CheckBreaker
from ..ir.ops import Close
from ..ir.ops import Compare
from ..ir.ops import Const
from ..ir.ops import ConstBool
from ..ir.ops import ConstFloat
from ..ir.ops import ConstInt
from ..ir.ops import FloatBinary
from ..ir.ops import FloatCompare
from ..ir.ops import Generic
from ..ir.ops import GuardClassVersion
from ..ir.ops import GuardFunction
from ..ir.ops import GuardGlobal
from ..ir.ops import GuardIs
from ..ir.ops import IntBinary
from ..ir.ops import IntCompare
from ..ir.ops import IsNone
from ..ir.ops import IsSame
from ..ir.ops import IsTrue
from ..ir.ops import Item
from ..ir.ops import IterItem
from ..ir.ops import Leaf
from ..ir.ops import Length
from ..ir.ops import ListToTuple
from ..ir.ops import LoadField
from ..ir.ops import LoadLocal
from ..ir.ops import Null
from ..ir.ops import PolyEq
from ..ir.ops import Resumed
from ..ir.ops import Truth
from ..ir.ops import UnboxFloat
from ..ir.ops import UnboxInt
from ..ir.ops import VirtualBoundMethod
from ..ir.ops import VirtualDict
from ..ir.ops import VirtualEmptyDict
from ..ir.ops import VirtualTuple
from ..ir.optraits import VIRTUAL_STATIC_VALUE_OPS
from ..ir.reps import Rep
from ..ir.states import FrameState
from ..ir.values import Phi
from ..ir.values import Value
from ..profiling.kinds.branches import Branches
from ..profiling.kinds.callees import Callees
from ..profiling.kinds.operand_types import OperandTypes
from ..profiling.kinds.receivers import Receivers
from ..profiling.profile import EmptyProfile
from ..profiling.profile import Profile
from .calls import CallRules
from .errors import HirUnsupportedError
from .plans import NO_CALL_PLANS
from .plans import CallPlans
from .tracking import IMMUTABLE_TYPES
from .tracking import NO_FINALIZER
from .tracking import NUMBERS
from .tracking import UNBOUND
from .tracking import Entry
from .tracking import Inline
from .tracking import Local
from .tracking import NotInlinedError
from .tracking import State
from .tracking import TypeFact
from .tracking import fixed_type
from .tracking import may_be_null


if ta.TYPE_CHECKING:
    from .lifter import Lifter


##


_ITER_LOOP_KINDS: ta.Mapping[type, str] = {
    type(iter([])): 'list',
    type(iter(())): 'tuple',
    type(iter(range(0))): 'range',
    types.GeneratorType: 'generator',
}


def _phi_preserves_type(val: Value, root: Phi, want_cls: type) -> bool:
    seen: set[Value] = set()
    work: list[Value] = [val]
    while work:
        cur = work.pop()
        while isinstance(cur, _ops.Dup):
            cur = cur.args[0]
        if cur is root or cur.type is want_cls or cur in seen:
            continue
        seen.add(cur)
        if isinstance(cur, Phi) and cur.incoming:
            work.extend(cur.incoming)
        else:
            return False
    return True


_ITER_ELEM_TYPES: ta.Mapping[type, type] = {
    type(iter(range(0))): int,
    type(iter(b'')): int,
    type(iter(bytearray())): int,
    type(iter('')): str,
}

_COMPACT_LIMIT = 1 << 59

_METHOD_FUNC = object_layout().method_func_offset
_METHOD_SELF = object_layout().method_self_offset
_CMETHOD_TYPE_ADDR = object_layout().cmethod_type_addr

NO_BOUND_SELF = object()
_NO_BOUND_SELF = NO_BOUND_SELF

_CO_OPTIMIZED = 0x01
_CO_VARARGS = 0x04
_CO_VARKEYWORDS = 0x08
_CO_GENERATOR_FLAGS = 0x2A0  # CO_GENERATOR | CO_COROUTINE | CO_ASYNC_GENERATOR
_CO_COROUTINE = 0x80
_CO_NOT_PLAIN = 0x20 | 0x80 | 0x100 | 0x200  # generators, coroutines of each kind
_RETURN_GENERATOR = opcode.opmap['RETURN_GENERATOR']
_POP_TOP = opcode.opmap['POP_TOP']

# Pure read/guard/arithmetic ops whose cold exit inside a tiny zero-side-effect leaf splice can safely abort directly
# to the caller's `CALL` / `LOAD_ATTR` / `BINARY_OP` (`callee=None`, preserving `state.drops`) rather than emitting a
# `Resumed` block, `CheckBreaker`, `ran_python_at` type-fact barrier, and join-block merge.
_PURE_LEAF_ABORT_OPS: tuple[type[_ops.Op], ...] = (
    # Guards
    _ops.GuardType,
    _ops.GuardClassVersion,
    _ops.GuardVersionSet,
    _ops.GuardFunction,
    _ops.GuardGlobal,
    _ops.GuardUnshadowed,
    _ops.GuardIs,
    _ops.GuardNonNull,
    _ops.GuardEmptyDict,
    _ops.GuardFieldIs,
    _ops.GuardNoDict,
    _ops.GuardListOrTuple,
    _ops.GuardTupleLen,
    _ops.GuardCFunction,
    _ops.GuardCell,
    _ops.GuardNoFrameObject,
    # Numbers, bitwise, bools, comparisons
    _ops.UnboxInt,
    _ops.UnboxFloat,
    _ops.UnboxNumber,
    _ops.UnboxIntIndex,
    _ops.BoolOf,
    _ops.BoolNot,
    _ops.BoolToInt,
    _ops.BoolBitop,
    _ops.IntBinary,
    _ops.IntUnary,
    _ops.IntAbs,
    _ops.IntCompare,
    _ops.IntCompareObj,
    _ops.IntBitop,
    _ops.IntBitCount,
    _ops.IntBitLength,
    _ops.IntArithObj,
    _ops.IntToFloat,
    _ops.FloatBinary,
    _ops.FloatCompare,
    _ops.FloatNeg,
    _ops.FloatAbs,
    _ops.FloatToInt,
    _ops.FloatSqrt,
    _ops.FloatTrig,
    _ops.BoxInt,
    _ops.BoxFloat,
    _ops.BoxBool,
    _ops.Truth,
    _ops.IsNone,
    _ops.IsSame,
    _ops.IsTrue,
    _ops.IsTypeVersion,
    _ops.IsInstance,
    _ops.IsInstanceKnown,
    _ops.IsSubclass,
    _ops.IsSubclassKnown,
    _ops.AbcToken,
    _ops.Compare,
    _ops.PolyEq,
    # Pure reads (zero mutation, no dynamic __dict__ AttributeError fields)
    _ops.LoadMember,
    _ops.DictGet,
    _ops.ReadGlobal,
    _ops.LoadClass,
    _ops.LoadTypeName,
    _ops.LoadTupleItem,
    _ops.TupleItem,
    _ops.UnpackItem,
    _ops.UnpackList,
    _ops.ArrayLen,
    _ops.ArrayBuf,
    _ops.ArrayIntItem,
    _ops.ArrayDoubleItem,
    _ops.BytesItem,
    _ops.ByteArrayItem,
    _ops.StructPack,
    _ops.StructCheckOffset,
    _ops.StructUnpackBytes,
    _ops.StructUnpackByteArray,
    _ops.StrOrdItem,
    _ops.TypeOf,
    _ops.WeakrefGet,
    _ops.Ord,
    _ops.Chr,
    _ops.TupleEqual,
    _ops.Tuple2Eq,
    _ops.TupleCompare,
    _ops.StrEqual,
    _ops.BytesEqual,
    # Zero-allocation virtual wrappers
    _ops.VirtualTuple,
    _ops.VirtualEmptyDict,
    # Constants / trivial
    _ops.Const,
    _ops.ConstInt,
    _ops.ConstFloat,
    _ops.ConstBool,
    _ops.Null,
    _ops.Dup,
    _ops.Close,
)
_MAX_BOUND_PARAMS = 16

# Zero-cost constants, ref bookkeeping, and guards that fold away or emit <=1 instruction after optimization;
# excluded when measuring effective lifted ops for caller splice budgets and tiny-inline classification.
_BOOKKEEPING_INLINE_OPS: tuple[type[_ops.Op], ...] = (
    _ops.Const,
    _ops.ConstInt,
    _ops.ConstFloat,
    _ops.ConstBool,
    _ops.Null,
    _ops.Dup,
    _ops.Close,
    _ops.GuardCell,
    _ops.GuardClassVersion,
    _ops.GuardFunction,
    _ops.GuardGlobal,
    _ops.GuardUnshadowed,
    _ops.GuardNoDict,
    _ops.GuardType,
    _ops.GuardVersionSet,
    _ops.GuardIs,
)

_MAX_INLINE_DEPTH = 4
_MAX_INLINE_DEPTH_VIRTUAL = _MAX_INLINE_DEPTH + 1
_VIRTUAL_ARG_EXTRA_DEPTH_INSTRS = 40
_MAX_INLINE_INSTRS = 84
_MAX_INLINE_INSTRS_VIRTUAL = 120
_MAX_INLINE_INSTRS_WRAPPER = 130
_MAX_INLINE_SOFT_INSTRS = 48
_MAX_INLINE_LIFTED_OPS = 85
_MAX_INLINE_LIFTED_OPS_VIRTUAL = 135
_TINY_INLINE_INSTRS = 18
_TINY_INLINE_LIFTED_OPS = 20
_TINY_INLINE_EFF_OPS = 14
_MAX_TOTAL_SPLICED_OPS_STRAIGHT = 400
_MAX_TOTAL_SPLICED_OPS_LOOP = 1600
_VIRTUAL_ARG_BUDGET_MAX_EFF_OPS = 55
_VIRTUAL_ARG_BUDGET_BONUS_STRAIGHT = 400
_VIRTUAL_ARG_BUDGET_BONUS_LOOP = 800
_VIRTUAL_ARG_CALLOUT_MAX_EFF_OPS = 40

# Fresh allocation ops in a caller that PEA can virtualize when kept from escaping into a call boundary.
_VIRTUAL_ARG_OPS: tuple[type[_ops.Op], ...] = (
    _ops.AllocInstance,
    _ops.CallRecord,
    _ops.BuildTuple,
    _ops.BuildList,
    _ops.BuildDict,
    _ops.BuildEmptyDict,
    _ops.VirtualTuple,
    _ops.VirtualList,
    _ops.VirtualDict,
    _ops.VirtualEmptyDict,
    _ops.VirtualRecord,
)

# Field/container ops on virtual arguments that PEA is expected to fold away after splicing.
_PEA_ELIDABLE_OPS: tuple[type[_ops.Op], ...] = (
    _ops.LoadField,
    _ops.StoreField,
    _ops.LoadMember,
    _ops.StoreMember,
    _ops.TupleItem,
    _ops.LoadTupleItem,
    _ops.Item,
    _ops.ListAppend,
    _ops.StoreListInt,
    _ops.StoreDictItem,
    _ops.DictItem,
    _ops.DictGet,
    _ops.DictPop,
    _ops.Contains,
    _ops.Length,
    _ops.Truth,
)

# Callout ops that would escape any virtual argument passed as one of their operands.
_ESCAPING_CALLOUT_OPS: tuple[type[_ops.Op], ...] = (
    _ops.Call,
    _ops.CallKnown,
    _ops.CallBound,
    _ops.CallC,
    _ops.CallEx,
    _ops.Generic,
    _ops.Leaf,
)

# Pure container allocations that never mutate external state when dropped on caller-side abort.
_PURE_LOCAL_CONTAINER_OPS: tuple[type[_ops.Op], ...] = (
    _ops.BuildTuple,
    _ops.BuildList,
    _ops.BuildEmptyDict,
    _ops.BuildDict,
)


def _is_virtual_arg(val: Value) -> bool:
    """Whether `val` originates from a fresh PEA-virtualizable allocation in the caller."""

    cur: Value = val
    while isinstance(cur, _ops.Dup):
        cur = cur.args[0]

    if isinstance(cur, _VIRTUAL_ARG_OPS):
        return True

    if isinstance(cur, Phi) and cur.incoming:
        for inc in cur.incoming:
            c = inc
            while isinstance(c, _ops.Dup):
                c = c.args[0]
            if isinstance(c, _VIRTUAL_ARG_OPS):
                return True

    return False


_is_immortal: ta.Callable[[ta.Any], bool] = getattr(sys, '_is_immortal', lambda obj: False)

_SLOT_WRITERS = frozenset({
    'LOAD_FAST_AND_CLEAR',
    'DELETE_FAST',
})

_LOCAL_WRITERS = _SLOT_WRITERS | frozenset({
    'MAKE_CELL',
    'COPY_FREE_VARS',
    'DELETE_DEREF',
})

_STORES: ta.Mapping[str, ta.Callable[[int], int]] = {
    'STORE_FAST': lambda arg: arg,
    'STORE_FAST_LOAD_FAST': lambda arg: arg >> 4,
    'STORE_FAST_STORE_FAST': lambda arg: arg >> 4,
}

_SPECULATED = frozenset({
    'LOAD_ATTR',
    'LOAD_SPECIAL',
    'LOAD_SUPER_ATTR',
    'STORE_ATTR',
    'DELETE_ATTR',
    'STORE_SUBSCR',
    'LOAD_GLOBAL',
    'CALL',
    'CALL_KW',
    'BINARY_OP',
    'COMPARE_OP',
    'CONTAINS_OP',
    'BUILD_MAP',
    'LIST_EXTEND',
    'TO_BOOL',
    'UNARY_INVERT',
    'UNARY_NEGATIVE',
    'UNPACK_SEQUENCE',
})


def _called_as_type(cls: type) -> bool:
    """Whether `cls`'s metaclass calls it as `type` does (no custom `__call__` above `type`)."""

    meta_mro = type(cls).__mro__
    return all('__call__' not in k.__dict__ for k in meta_mro if k is not type and k is not object)


_COMMON_CONSTANTS: tuple[object, ...] = tuple(opcode._common_constants)  # type: ignore[attr-defined]  # noqa: SLF001


def _returns_only_none(decoded: DecodedCode, code: types.CodeType) -> bool:
    """Whether every RETURN_VALUE in `decoded` is immediately preceded by loading `None`."""

    consts = code.co_consts
    for block in decoded.blocks:
        for i, ins in enumerate(block.instrs):
            if ins.opinfo.name != 'RETURN_VALUE':
                continue
            if i == 0:
                return False
            prev = block.instrs[i - 1]
            pname = prev.opinfo.name
            if pname == 'LOAD_COMMON_CONSTANT':
                if _COMMON_CONSTANTS[prev.oparg] is not None:
                    return False
            elif pname == 'LOAD_CONST':
                if consts[prev.oparg] is not None:
                    return False
            else:
                return False

    return True


class _Exit(ta.NamedTuple):
    """One way out of a spliced body: where it returns."""

    block: Block    # the block it has got to
    state: State    # the body's state there
    held: Inline    # what the body holds there
    result: Entry


@dc.dataclass(slots=True)
class _BodyArrival:
    block: Block
    state: State
    ctx: Inline


@dc.dataclass(slots=True)
class _BodyJoin:
    arrivals: list[_BodyArrival] = dc.field(default_factory=list)
    stack_phis: list[Phi | None] = dc.field(default_factory=list)
    local_phis: dict[int, Phi] = dc.field(default_factory=dict)
    deferred_phis: list[Phi | None] = dc.field(default_factory=list)
    entry_locals: list[Local] = dc.field(default_factory=list)
    opened: bool = False


class Inliner:
    """Call specialization, polymorphic dispatch, and CFG-level function splicing on top of a `Lifter`."""

    def __init__(self, lifter: Lifter) -> None:
        super().__init__()

        self._lf = lifter
        self._spliced_ops = 0

    @staticmethod
    def plain(code: types.CodeType) -> bool:
        """A function's code is of the kind whose call can be spliced at all (no generator/coroutine, no cellvars)."""

        # (a closure's is: its free variables are read from the cells of the function the body is of - which is
        # known as an object wherever a body is spliced. One that makes cells of its own is not.)
        return not (code.co_flags & _CO_NOT_PLAIN or has_cellvars(code))

    @staticmethod
    def _is_plain_coro(code: types.CodeType) -> bool:
        """Whether `code` is a plain `CO_COROUTINE` starting with `RETURN_GENERATOR; POP_TOP` (no cellvars)."""

        cb = code_bytes(code)
        return (
            (code.co_flags & _CO_NOT_PLAIN) == _CO_COROUTINE and
            not has_cellvars(code) and
            len(cb) >= 4 and
            cb[0] == _RETURN_GENERATOR and
            cb[2] == _POP_TOP
        )

    def _splice_profiled_call(
            self,
            instr: DecodedInstr,
            callee: Value,
            recv: Value,
            nargs: int,
            window: int,
            *,
            kwnames: tuple[object, ...] = (),
    ) -> bool:
        """
        Speculatively splice a dynamic callable (e.g. a callback or cached bound method loaded via `LoadField`)
        when `Callees` recorded a single `PyFunctionObject` (directly or as `im_func` of a `PyMethodObject`).
        Rolls back every emitted guard cleanly if the callee is not profitable to splice.
        """

        if isinstance(callee, (Const, Null, VirtualTuple, VirtualEmptyDict, VirtualBoundMethod)) or \
                callee.rep is not Rep.REF:
            return False

        cal = self._lf.profile.read(Callees, instr.offset)
        if cal is None:
            return False
        if cal.kind == 'poly' and self._lf.inline is None and not kwnames and not isinstance(callee, Phi):
            return self._call_poly_profiled(instr, callee, recv, nargs, window, cal.funcs)
        if cal.func is None:
            return False
        fn = ta.cast(types.FunctionType, cal.func)
        await_ok = (
            self._lf.inline is None and
            self._lf.await_end is not None and
            instr.opinfo.name in ('CALL', 'CALL_KW') and
            self._is_plain_coro(fn.__code__)
        )
        if any(c is fn.__code__ for c in self._lf.code.co_consts) or (not self.plain(fn.__code__) and not await_ok):
            return False
        st = self._lf.state
        start = self._lf.cur
        ops_mark = len(start.ops)
        pins_mark = len(self._lf.graph.pins)
        blocks_mark = len(self._lf.graph.blocks)
        saved_types = dict(st.types)
        if cal.kind == 'function':
            if not isinstance(recv, Null) and may_be_null(recv, st):
                return False
            nparams = nargs if isinstance(recv, Null) else nargs + 1
            self._lf.emit_at(self._lf.arena.alloc(GuardIs, args=[callee], obj=fn, state=self._lf.frame_state(instr)))
            self._lf.pin(fn)
            if self._lf.call_splice_function(instr, fn, nparams, window, kwnames=kwnames):
                return True

        elif cal.kind == 'bound' and isinstance(recv, Null):
            m_ver = _rt.type_version(types.MethodType)
            if m_ver:
                gstate = self._lf.frame_state(instr)
                self._lf.guard_type(callee, types.MethodType, m_ver, gstate)
                im_func = self._lf.emit_at(self._lf.arena.alloc(
                    LoadField, args=[callee], offset=_METHOD_FUNC, valid_offset=0, state=gstate,
                ))
                self._lf.emit_at(self._lf.arena.alloc(
                    GuardIs,
                    args=[im_func],
                    obj=fn,
                    state=dc.replace(gstate, drops=(*gstate.drops, im_func)),
                ))
                self._lf.pin(fn)
                self._lf.emit_at(self._lf.arena.alloc(Close, args=[im_func]))
                im_self = self._lf.emit_at(self._lf.arena.alloc(
                    LoadField, args=[callee], offset=_METHOD_SELF, valid_offset=0, state=gstate,
                ))
                if self._lf.call_splice_function(
                        instr,
                        fn,
                        nargs + 1,
                        window,
                        kwnames=kwnames,
                        bound_self_val=im_self,
                        extra_drop=im_self,
                ):
                    return True

        del start.ops[ops_mark:]
        del self._lf.graph.pins[pins_mark:]
        self._lf.graph.truncate_blocks(blocks_mark)
        st.types = saved_types
        return False

    def _call_poly_profiled(
            self,
            instr: DecodedInstr,
            callee: Value,
            recv: Value,
            nargs: int,
            window: int,
            entries: tuple[tuple[str, ta.Any], ...],
    ) -> bool:
        """
        2..4-way polymorphic inline cache for a dynamic `CALL` whose `Callees` profile recorded 2..4 distinct
        `PyFunctionObject` targets: checks identity (`IsSame(callee, Const(fn_i))`), splices or emits `CallKnown`
        (unlocking `fast_frameless_entry`) per arm, and keeps a non-deopting generic fallback arm for any other
        callable.
        """

        if not self._lf.speculates or instr.offset in self._lf.graph.despecialized:
            return False
        if not 2 <= len(entries) <= 4 or not all(tag == 'function' for tag, _ in entries):
            return False
        fns = [ta.cast(types.FunctionType, f) for _, f in entries]
        if any(any(c is fn.__code__ for c in self._lf.code.co_consts) for fn in fns):
            return False
        st = self._lf.state
        if not isinstance(recv, Null) and may_be_null(recv, st):
            return False

        if not any(
                self.plain(fn.__code__) or (
                    (fn.__code__.co_flags & 0x0D) == 0x01 and fn.__code__.co_kwonlyargcount == 0
                )
                for fn in fns
        ):
            return False

        nparams = nargs if isinstance(recv, Null) else nargs + 1

        arms: list[tuple[ta.Callable[[], Value] | None, ta.Callable[[], bool], str]] = []
        for i, fn in enumerate(fns):
            def make_cond(target: types.FunctionType = fn) -> Value:
                self._lf.pin(target)
                const = self._lf.emit_at(self._lf.arena.alloc(Const, obj=target, type=types.FunctionType))
                return self._lf.emit_at(self._lf.arena.alloc(IsSame, args=[callee, const]))

            def run_arm(target: types.FunctionType = fn) -> bool:
                self._lf.pin(target)
                if self.plain(target.__code__) and self._lf.call_splice_function(instr, target, nparams, window):
                    return True
                return self._lf.calls.call(instr, known_fn=target)

            arms.append((make_cond, run_arm, f'callee pic {i + 1}'))

        def run_fallback() -> bool:
            return self._lf.calls.call(instr)

        arms.append((None, run_fallback, 'callee pic fallback'))
        return self.split_polymorphic(arms, join_note='callee pic join')

    def call(self, instr: DecodedInstr) -> bool:
        """CALL of a known function, bound method, or heap class with positional arguments: splice or bind."""

        if not self._lf.can_call_out(instr):
            return False
        st = self._lf.state
        nargs = instr.oparg
        if len(st.stack) < nargs + 2:
            return False
        recv = self._lf.settle(nargs + 1)
        callee = self._lf.settle(nargs + 2)
        if isinstance(callee, VirtualBoundMethod) and isinstance(recv, Null):
            n_in = nargs + 2
            st.stack[-n_in] = Entry(callee.args[0], owned=True)
            st.stack[-n_in + 1] = Entry(callee.args[1], owned=callee.obj_owned)
            return False  # (falls through to CallRules.call -> CALL_FOUND with [func, self, args...])

        if not isinstance(callee, Const):
            if (
                    isinstance(recv, Null) and
                    (local_info := self._lf.local_func(callee)) is not None and
                    self._splice_local_code(instr, callee, local_info[0], local_info[1], nargs, nargs + 2)
            ):
                return True

            return self._splice_profiled_call(instr, callee, recv, nargs, nargs + 2)

        obj = callee.obj
        if type(obj) is types.FunctionType:
            # (callable, self or nothing, the arguments: with a self - a method read off its receiver - it is the first)
            if not isinstance(recv, Null) and may_be_null(recv, st):
                return False
            nparams = nargs if isinstance(recv, Null) else nargs + 1
            if self._lf.call_splice_function(instr, obj, nparams, nargs + 2):
                return True
            code = obj.__code__
            if nparams < code.co_argcount or code.co_kwonlyargcount > 0:
                return self._call_bound(instr, obj, nparams, nargs + 2)
            return False

        if type(obj) is types.MethodType and type(obj.__func__) is types.FunctionType and isinstance(recv, Null):
            fn = obj.__func__
            if self._lf.call_splice_function(instr, fn, nargs + 1, nargs + 2, bound_self=obj.__self__):
                return True
            code = fn.__code__
            if nargs + 1 < code.co_argcount or code.co_kwonlyargcount > 0:
                return self._call_bound(instr, fn, nargs + 1, nargs + 2, bound_self=obj.__self__)
            return False

        if isinstance(obj, type) and isinstance(recv, Null) and not self._lf.calls.has_record(instr.offset):
            return self._call_ctor(instr, callee, obj, nargs, nargs + 2)

        if obj is _rt.Arena.alloc and nargs >= 1 and not isinstance(recv, Null) and not may_be_null(recv, st):
            cls_v = self._lf.settle(nargs)
            if isinstance(cls_v, Const) and isinstance(cls_v.obj, type) and _rt.is_arena_struct_type(cls_v.obj):
                return self._call_ctor(instr, cls_v, cls_v.obj, nargs - 1, nargs + 2, arena=recv)

        return False

    def call_kw(self, instr: DecodedInstr) -> bool:
        """CALL_KW of a known function, bound method, or heap class with constant keyword names: splice or bind."""

        if not self._lf.can_call_out(instr):
            return False
        st = self._lf.state
        nargs = instr.oparg
        if len(st.stack) < nargs + 3:
            return False
        kwnames_v = self._lf.settle(1)
        if not isinstance(kwnames_v, Const) or type(kwnames_v.obj) is not tuple:
            return False
        recv = self._lf.settle(nargs + 2)
        callee = self._lf.settle(nargs + 3)
        if not isinstance(callee, Const):
            return self._splice_profiled_call(instr, callee, recv, nargs, nargs + 3, kwnames=kwnames_v.obj)
        obj = callee.obj
        if type(obj) is types.FunctionType:
            if not isinstance(recv, Null) and may_be_null(recv, st):
                return False
            nparams = nargs if isinstance(recv, Null) else nargs + 1
            return (
                self._lf.call_splice_function(instr, obj, nparams, nargs + 3, kwnames=kwnames_v.obj) or
                self._call_bound(instr, obj, nparams, nargs + 3, kwnames=kwnames_v.obj)
            )

        if type(obj) is types.MethodType and type(obj.__func__) is types.FunctionType and isinstance(recv, Null):
            fn = obj.__func__
            return (
                self._lf.call_splice_function(
                    instr, fn, nargs + 1, nargs + 3, kwnames=kwnames_v.obj, bound_self=obj.__self__,
                ) or
                self._call_bound(instr, fn, nargs + 1, nargs + 3, kwnames=kwnames_v.obj, bound_self=obj.__self__)
            )

        if isinstance(obj, type) and isinstance(recv, Null):
            return self._call_ctor(instr, callee, obj, nargs, nargs + 3, kwnames=kwnames_v.obj)

        if (
                obj is _rt.Arena.alloc and nargs - len(kwnames_v.obj) >= 1 and
                not isinstance(recv, Null) and not may_be_null(recv, st)
        ):
            cls_v = self._lf.settle(nargs + 1)
            if isinstance(cls_v, Const) and isinstance(cls_v.obj, type) and _rt.is_arena_struct_type(cls_v.obj):
                return self._call_ctor(
                    instr, cls_v, cls_v.obj, nargs - 1, nargs + 3, kwnames=kwnames_v.obj, arena=recv,
                )

        return False

    def call_ex(self, instr: DecodedInstr) -> bool:
        """
        CALL_FUNCTION_EX:
        - With VirtualTuple `*args` and empty `**kwargs` (Null or VirtualEmptyDict): splice, compile-time bind,
          or unpack directly into `CallEx(virtual=True)` (zero tuple/dict allocation via `paal_rt_call_vec`).
        - Otherwise: lower to `CallEx(virtual=False)` (`paal_rt_call_ex` fast direct-entry path).
        """

        if not self._lf.can_call_out(instr):
            return False
        st = self._lf.state
        if len(st.stack) < 4:
            return False
        kw_v = self._lf.settle(1)
        args_v = self._lf.settle(2)
        recv_v = self._lf.settle(3)
        func_v = self._lf.settle(4)
        # Extract compile-time known `(kwnames, kwvals)` when `kw_v` is `VirtualDict` or owned unique-str `BuildDict`.
        kw_known: tuple[tuple[str, ...], tuple[Value, ...]] | None = None
        if (
            (
                (isinstance(kw_v, VirtualDict) and not kw_v.nullable) or
                (isinstance(kw_v, BuildDict) and st.stack[-1].owned)
            ) and
            len(kw_v.args) % 2 == 0
        ):
            n_kd = len(kw_v.args) // 2
            k_list: list[str] = []
            for i in range(n_kd):
                ka = kw_v.args[2 * i]
                if isinstance(ka, Const) and type(ka.obj) is str:
                    k_list.append(ka.obj)
                else:
                    break
            if len(k_list) == n_kd and len(set(k_list)) == n_kd:
                kw_known = (tuple(k_list), tuple(kw_v.args[2 * i + 1] for i in range(n_kd)))

        args_empty_const = isinstance(args_v, Const) and type(args_v.obj) is tuple and not args_v.obj
        if (
                (isinstance(kw_v, (Null, VirtualEmptyDict)) or kw_known is not None) and
                (isinstance(args_v, VirtualTuple) or args_empty_const) and
                isinstance(recv_v, Null)
        ):
            explicit_pos = tuple(args_v.args) if isinstance(args_v, VirtualTuple) else ()
            kwnames_ex = kw_known[0] if kw_known is not None else ()
            explicit = (*explicit_pos, *(kw_known[1] if kw_known is not None else ()))
            if isinstance(func_v, Const):
                obj = func_v.obj
                if type(obj) is types.FunctionType:
                    if self._lf.call_splice_function(
                            instr,
                            obj,
                            len(explicit),
                            4,
                            kwnames=kwnames_ex,
                            explicit_args=explicit,
                    ):
                        return True

                    if (
                        not kwnames_ex and
                        all(a.rep not in NUMBERS for a in explicit) and
                        self._call_bound(instr, obj, len(explicit), 4, explicit_args=explicit)
                    ):
                        return True

                elif type(obj) is types.MethodType and type(obj.__func__) is types.FunctionType:
                    fn = obj.__func__
                    if self._lf.call_splice_function(
                            instr,
                            fn,
                            len(explicit) + 1,
                            4,
                            kwnames=kwnames_ex,
                            explicit_args=explicit,
                            bound_self=obj.__self__,
                    ):
                        return True

                    if (
                        not kwnames_ex and
                        all(a.rep not in NUMBERS for a in explicit) and
                        self._call_bound(
                            instr,
                            fn,
                            len(explicit) + 1,
                            4,
                            explicit_args=explicit,
                            bound_self=obj.__self__,
                        )
                    ):
                        return True

                elif isinstance(obj, type):
                    if self._call_ctor(
                            instr, func_v, obj, len(explicit), 4, kwnames=kwnames_ex, explicit_args=explicit,
                    ):
                        return True

            elif (
                func_v.rep is Rep.REF and
                not isinstance(func_v, (VirtualTuple, VirtualEmptyDict, VirtualDict, VirtualBoundMethod))
            ):
                cal_ex = self._lf.profile.read(Callees, instr.offset)
                if cal_ex is not None and cal_ex.kind == 'function' and type(cal_ex.func) is types.FunctionType:
                    fn_ex = cal_ex.func
                    if self._lf.call_splice_function(
                        instr,
                        fn_ex,
                        len(explicit),
                        4,
                        kwnames=kwnames_ex,
                        explicit_args=explicit,
                        guard_is=(func_v, fn_ex),
                    ):
                        return True

            if (
                not kwnames_ex and
                isinstance(func_v, VirtualBoundMethod) and
                len(explicit) <= 8 and
                all(a.rep not in NUMBERS for a in explicit)
            ):
                self._lf.call_out(skip_top=4)
                arg_refs = [
                    self._lf.emit_at(self._lf.arena.alloc(BoxBool, args=[a])) if a.rep is Rep.BOOL else a
                    for a in explicit
                ]
                window = st.stack[len(st.stack) - 4:]
                then = self._lf.after(instr)
                result = self._lf.emit_at(self._lf.arena.alloc(
                    CallEx,
                    args=[func_v.args[0], func_v.args[1], *arg_refs],
                    instr=instr,
                    state=self._lf.frame_state(instr, next_instr=then),
                    observed=self._lf.observed,
                    virtual=True,
                ))
                del st.stack[len(st.stack) - 4:]
                st.stack.append(Entry(result, owned=True))
                to_release: list[Value] = [func_v.args[0]]
                if func_v.obj_owned:
                    to_release.append(func_v.args[1])
                to_release.extend(
                    e.value for e in window[1:]
                    if e.owned and e.value.rep is Rep.REF and not isinstance(
                        e.value, (VirtualTuple, VirtualEmptyDict, VirtualDict, VirtualBoundMethod))
                )
                self._lf.release_at(instr, to_release)
                if self._lf.inline is None:
                    self._lf.emit_at(self._lf.arena.alloc(CheckBreaker, instr=instr, state=self._lf.frame_state(then)))
                self._lf.ran_python(then)
                return True

            if (
                not kwnames_ex and
                len(explicit) <= 8 and
                all(a.rep not in NUMBERS for a in explicit) and
                not isinstance(func_v, (VirtualTuple, VirtualEmptyDict, VirtualDict, VirtualBoundMethod)) and
                func_v.rep is Rep.REF and
                st.stack[-4].local is None
            ):
                self._lf.call_out(skip_top=4)
                arg_refs = [
                    self._lf.emit_at(self._lf.arena.alloc(BoxBool, args=[a])) if a.rep is Rep.BOOL else a
                    for a in explicit
                ]
                window = st.stack[len(st.stack) - 4:]
                then = self._lf.after(instr)
                result = self._lf.emit_at(self._lf.arena.alloc(
                    CallEx,
                    args=[window[0].value, *arg_refs],
                    instr=instr,
                    state=self._lf.frame_state(instr, next_instr=then),
                    observed=self._lf.observed,
                    virtual=True,
                ))
                del st.stack[len(st.stack) - 4:]
                st.stack.append(Entry(result, owned=True))
                self._lf.release_at(instr, [
                    e.value
                    for e in window
                    if e.owned
                    and e.value.rep is Rep.REF
                    and not isinstance(e.value, (VirtualTuple, VirtualEmptyDict, VirtualDict, VirtualBoundMethod))
                ])
                if self._lf.inline is None:
                    self._lf.emit_at(self._lf.arena.alloc(CheckBreaker, instr=instr, state=self._lf.frame_state(then)))
                self._lf.ran_python(then)
                return True

        # If `kw_v` was a `VirtualDict` and we couldn't splice, materialize an exact fresh copy before falling through!
        if isinstance(kw_v, VirtualDict):
            st.stack[-1] = self._lf.boxed(st.stack[-1])
            kw_v = st.stack[-1].value

        if self._lf.observed:
            return False

        # Runtime `*args` tuple/list forwarding into a `CO_VARARGS`-only `Const` function/method:
        # e.g. `_check_all_lowercase(*parts)` inside `_SepStringCasing.join(self, *parts)`.
        if (
            isinstance(kw_v, (Null, VirtualEmptyDict)) and
            not isinstance(args_v, (VirtualTuple, VirtualEmptyDict, VirtualBoundMethod)) and
            args_v.rep is Rep.REF and
            isinstance(recv_v, Null) and
            isinstance(func_v, Const)
        ):
            obj = func_v.obj
            va_fn: types.FunctionType | None = None
            va_self: object = _NO_BOUND_SELF
            if type(obj) is types.FunctionType:
                va_fn = obj
            elif type(obj) is types.MethodType and type(obj.__func__) is types.FunctionType:
                va_fn = obj.__func__
                va_self = obj.__self__

            if va_fn is not None:
                va_code = va_fn.__code__
                need_pos = 1 if va_self is not _NO_BOUND_SELF else 0
                caller_code = self._lf.code
                caller_va_idx = (
                    caller_code.co_argcount + caller_code.co_kwonlyargcount
                    if (caller_code.co_flags & _CO_VARARGS) else -1
                )
                arg_is_tuple_or_list = (
                    self._lf.known_type(args_v) in (tuple, list) or
                    (isinstance(args_v, LoadLocal) and args_v.index == caller_va_idx)
                )
                if (
                        arg_is_tuple_or_list and
                        (va_code.co_flags & (_CO_VARARGS | _CO_VARKEYWORDS | _CO_OPTIMIZED)) ==
                        (_CO_VARARGS | _CO_OPTIMIZED) and
                        va_code.co_kwonlyargcount == 0 and
                        va_code.co_argcount == need_pos and
                        self._lf.call_splice_function(
                            instr,
                            va_fn,
                            need_pos,
                            4,
                            explicit_args=(),
                            bound_self=va_self,
                            varargs_tuple=args_v,
                        )
                ):
                    return True

        if isinstance(func_v, VirtualBoundMethod):
            if (
                not isinstance(recv_v, Null) or
                isinstance(args_v, (VirtualTuple, VirtualEmptyDict, VirtualBoundMethod)) or
                isinstance(kw_v, (VirtualTuple, VirtualEmptyDict, VirtualBoundMethod))
            ):
                return False

            self._lf.call_out(skip_top=4)
            window = st.stack[len(st.stack) - 4:]
            then = self._lf.after(instr)
            result = self._lf.emit_at(self._lf.arena.alloc(
                CallEx,
                args=[func_v.args[0], func_v.args[1], window[2].value, window[3].value],
                instr=instr,
                state=self._lf.frame_state(instr, next_instr=then),
                observed=False,
                virtual=False,
                bound=True,
            ))
            del st.stack[len(st.stack) - 4:]
            st.stack.append(Entry(result, owned=True))
            to_release = [func_v.args[0]]
            if func_v.obj_owned:
                to_release.append(func_v.args[1])
            to_release.extend(e.value for e in window[2:] if e.owned and e.value.rep is Rep.REF)
            self._lf.release_at(instr, to_release)
            if self._lf.inline is None:
                self._lf.emit_at(self._lf.arena.alloc(CheckBreaker, instr=instr, state=self._lf.frame_state(then)))
            self._lf.ran_python(then)
            return True

        self._lf.call_out()
        window = st.stack[len(st.stack) - 4:]
        then = self._lf.after(instr)
        result = self._lf.emit_at(self._lf.arena.alloc(
            CallEx,
            args=[e.value for e in window],
            instr=instr,
            state=self._lf.frame_state(instr, next_instr=then),
            observed=False,
            virtual=False,
        ))
        del st.stack[len(st.stack) - 4:]
        st.stack.append(Entry(result, owned=True))
        self._lf.release_at(instr, [e.value for e in window if e.owned and e.value.rep is Rep.REF])
        if self._lf.inline is None:
            self._lf.emit_at(self._lf.arena.alloc(CheckBreaker, instr=instr, state=self._lf.frame_state(then)))
        self._lf.ran_python(then)
        return True

    def _call_bound(
            self,
            instr: DecodedInstr,
            func: types.FunctionType,
            nparams: int,
            window: int,
            *,
            kwnames: tuple[object, ...] = (),
            explicit_args: tuple[Value, ...] | None = None,
            bound_self: object = _NO_BOUND_SELF,
            ctor_cls: type | None = None,
            ctor_ver: int = 0,
            ctor_meta_ver: int = 0,
            ctor_callee: Value | None = None,
            ctor_arena: Value | None = None,
    ) -> bool:
        """
        Compile-time argument binding for an un-spliced plain function (or heap-class `__init__`): guard function
        version/defaults/kwdefaults (and class version if `ctor_cls`), allocate instance if constructor, then emit
        `CallBound` to enter `CALL_BOUND` direct entry with zero runtime keyword/default binding.
        """

        if not self._lf.can_call_out(instr):
            return False
        if ctor_cls is not None and self._lf.observed:
            return False
        code = func.__code__
        if (code.co_flags & (_CO_VARARGS | _CO_VARKEYWORDS | _CO_OPTIMIZED)) != _CO_OPTIMIZED:
            return False
        if code.co_flags & _CO_GENERATOR_FLAGS:
            return False
        argcount = code.co_argcount
        posonly = code.co_posonlyargcount
        kwonly = code.co_kwonlyargcount
        total_params = argcount + kwonly
        if total_params > _MAX_BOUND_PARAMS:
            return False
        version = _rt.code_version(code)
        state_addr = _rt.code_state_addr(code)
        if not version or not state_addr:
            return False
        nkw = len(kwnames)
        if nkw > nparams or any(type(k) is not str for k in kwnames) or len(set(kwnames)) != nkw:
            return False
        npos = nparams - nkw
        if npos > argcount:
            return False

        func_defaults = func.__defaults__
        defaults = func_defaults or ()
        func_kwdefaults = func.__kwdefaults__
        kw_slots: list[int] = []
        param_names = code_varnames(code)
        filled = [False] * total_params
        for i in range(npos):
            filled[i] = True

        for k_obj in kwnames:
            k_name = ta.cast(str, k_obj)
            idx = -1
            for cand in range(posonly, total_params):
                if param_names[cand] == k_name:
                    idx = cand
                    break

            if idx < 0 or filled[idx]:
                return False
            filled[idx] = True
            kw_slots.append(idx)

        first_default = argcount - len(defaults)
        pos_defaults: list[tuple[int, object]] = []
        for i in range(argcount):
            if not filled[i]:
                if i < first_default:
                    return False
                pos_defaults.append((i, defaults[i - first_default]))

        kw_defaults: list[tuple[int, str, object]] = []
        for i in range(argcount, total_params):
            if not filled[i]:
                pname = param_names[i]
                if (
                    type(func_kwdefaults) is not dict or
                    pname not in func_kwdefaults or
                    not _rt.global_watch_available() or
                    not _is_immortal(pname)
                ):
                    return False

                kw_val = func_kwdefaults[pname]
                if type(kw_val) is types.LazyImportType:
                    return False
                kw_defaults.append((i, pname, kw_val))

        # Emit all guards BEFORE call_out or AllocInstance so any miss leaves cleanly at `instr`.
        st = self._lf.state
        guard_state = self._lf.frame_state(instr)
        if ctor_cls is not None:
            callee_v = check.not_none(ctor_callee)
            if ctor_arena is not None and self._lf.known_type(ctor_arena) is not _rt.Arena:
                arena_ver = _rt.type_version(_rt.Arena)
                if not arena_ver:
                    return False
                self._lf.guard_type(ctor_arena, _rt.Arena, arena_ver, guard_state)
            self._lf.emit_at(self._lf.arena.alloc(
                GuardClassVersion, args=[callee_v], version=ctor_ver, state=guard_state,
            ))
            if ctor_meta_ver:
                self._lf.guard_type(callee_v, type(ctor_cls), ctor_meta_ver, guard_state)
            self._lf.pin(ctor_cls)

        self._lf.emit_at(self._lf.arena.alloc(
            GuardFunction,
            func=func,
            version=version,
            code=code,
            defaults=func_defaults,
            kwdefaults=func_kwdefaults,
            state=guard_state,
            own=_rt.entry_mode() == 'vectorcall',
        ))
        self._lf.pin(func)
        self._lf.pin(code)
        if func_defaults is not None:
            self._lf.pin(func_defaults)
        if func_kwdefaults is not None:
            self._lf.pin(func_kwdefaults)

        if kw_defaults:
            kw_dict = check.not_none(func_kwdefaults)
            for _, pname, kw_val in kw_defaults:
                self._lf.emit_at(self._lf.arena.alloc(
                    GuardGlobal,
                    global_name=pname,
                    obj=kw_val,
                    globals=kw_dict,
                    builtins=kw_dict,
                    own=False,
                    state=guard_state,
                ))

        then = self._lf.after(instr)
        fl_keep_locals = (
            ctor_cls is None and
            not self._lf.observed and
            self._lf.inline is None and
            self._lf.speculates and
            self._lf.direct_entries and
            then is not None and
            0 <= total_params <= 7 and
            _rt.state_frameless_status(state_addr) != -1
        )
        self._lf.call_out(skip_top=window if explicit_args is not None else 0, keep_locals=fl_keep_locals)
        inst: Value | None = None
        if ctor_cls is not None:
            inst = self._lf.emit_at(self._lf.arena.alloc(
                AllocInstance,
                cls=ctor_cls,
                version=ctor_ver,
                instr=instr,
                args=[ctor_arena] if ctor_arena is not None else [],
                state=self._lf.frame_state(instr),
            ))

        arg_vals: list[Value] = []
        has_prefix = inst is not None or bound_self is not _NO_BOUND_SELF
        if inst is not None:
            arg_vals.append(inst)

        elif bound_self is not _NO_BOUND_SELF:
            self._lf.pin(bound_self)
            arg_vals.append(self._lf.emit_at(self._lf.arena.alloc(Const, obj=bound_self, type=fixed_type(bound_self))))

        if explicit_args is not None:
            for a in explicit_args:
                arg_vals.append(self._lf.emit_at(self._lf.arena.alloc(BoxBool, args=[a])) if a.rep is Rep.BOOL else a)
        else:
            args_end = len(st.stack) - (1 if kwnames else 0)
            n_stack_args = nparams - (1 if has_prefix else 0)
            for at in range(args_end - n_stack_args, args_end):
                arg_vals.append(st.stack[at].value)

        bound_vals: list[Value | None] = [None] * total_params
        for i in range(npos):
            bound_vals[i] = arg_vals[i]
        for j, slot in enumerate(kw_slots):
            bound_vals[slot] = arg_vals[npos + j]

        for i, default in pos_defaults:
            self._lf.pin(default)
            bound_vals[i] = self._lf.emit_at(self._lf.arena.alloc(Const, obj=default, type=fixed_type(default)))

        for i, _, kw_val in kw_defaults:
            self._lf.pin(kw_val)
            bound_vals[i] = self._lf.emit_at(self._lf.arena.alloc(Const, obj=kw_val, type=fixed_type(kw_val)))

        func_const = self._lf.emit_at(self._lf.arena.alloc(Const, obj=func, type=fixed_type(func)))
        win_entries = st.stack[len(st.stack) - window:]
        call_state = self._lf.frame_state(instr, next_instr=then)
        bound_args: list[Value] = [check.not_none(v) for v in bound_vals]
        ub_sig = 0
        if (
            ctor_cls is None and
            self._lf.inline is None and
            self._lf.speculates and
            self._lf.direct_entries and
            not self._lf.observed and
            then is not None and
            0 <= total_params <= 7
        ):
            cand_ub = self._lf.state_unboxed_sig(state_addr)
            if cand_ub > 0:
                ub_mask, ub_ret, ub_nparams = _ops.unpack_unboxed_sig(cand_ub)
                if ub_ret == _ops.UNBOXED_RET_INT and ub_nparams == total_params:
                    ub_ok = True
                    for arg_i, a in enumerate(bound_args):
                        if (ub_mask >> arg_i) & 1:
                            if not (
                                a.rep is Rep.INT or
                                isinstance(a, _ops.BoxInt) or
                                (isinstance(a, Const) and _ops.is_s59_int(a.obj)) or
                                (
                                    isinstance(a, _ops.MaterializeLocal) and
                                    len(a.args) == 1 and
                                    a.args[0].rep is Rep.INT
                                ) or
                                (
                                    a.rep is Rep.REF and
                                    not isinstance(a, Null) and
                                    type(a) not in VIRTUAL_STATIC_VALUE_OPS
                                )
                            ):
                                ub_ok = False
                                break
                    if ub_ok:
                        new_bargs: list[Value] = []
                        for arg_i, a in enumerate(bound_args):
                            if (ub_mask >> arg_i) & 1:
                                if a.rep is Rep.INT or (isinstance(a, Const) and _ops.is_s59_int(a.obj)):
                                    new_bargs.append(a)
                                elif (
                                    isinstance(a, _ops.BoxInt) or
                                    (
                                        isinstance(a, _ops.MaterializeLocal) and
                                        len(a.args) == 1 and
                                        a.args[0].rep is Rep.INT
                                    )
                                ):
                                    new_bargs.append(a.args[0])
                                else:
                                    new_bargs.append(self._lf.emit_at(
                                        self._lf.arena.alloc(UnboxInt, args=[a], state=call_state),
                                    ))
                            else:
                                new_bargs.append(a)
                        bound_args = new_bargs
                        ub_sig = cand_ub

        result = self._lf.emit_at(self._lf.arena.alloc(
            CallBound,
            args=[func_const, *bound_args],
            instr=instr,
            state=call_state,
            observed=self._lf.observed,
            window_size=window,
            state_addr=state_addr,
            ctor=ctor_cls is not None,
            unboxed_sig=ub_sig,
            rep=Rep.INT if ub_sig else Rep.REF,
            type=int if ub_sig else None,
        ))
        del st.stack[len(st.stack) - window:]
        st.stack.append(Entry(result, owned=not ub_sig))
        self._lf.release_at(instr, [
            e.value
            for e in win_entries
            if e.owned
            and e.value.rep is Rep.REF
            and not isinstance(e.value, (VirtualTuple, VirtualEmptyDict))
        ])
        if self._lf.inline is None:
            self._lf.emit_at(self._lf.arena.alloc(CheckBreaker, instr=instr, state=self._lf.frame_state(then)))
        self._lf.ran_python(then, defer_frame_guard=fl_keep_locals)
        return True

    def _splice_local_code(
            self,
            instr: DecodedInstr,
            callee: Value,
            code: types.CodeType,
            cells: tuple[Value, ...] | None,
            nparams: int,
            window: int,
    ) -> bool:
        """
        Splice a pure, unescaped local `lambda` / `def` created by `MAKE_FUNCTION` (+ optional closure tuple)
        directly inline without a `GuardFunction` (which would miss on every enclosing-function invocation).
        """

        if not self._lf.is_local_func_unescaped(callee):
            return False
        depth = self._lf.inline.depth + 1 if self._lf.inline is not None else 1
        if depth > _MAX_INLINE_DEPTH or not self.plain(code):
            return False

        if (
            code.co_argcount != nparams or
            code.co_kwonlyargcount != 0 or
            (code.co_flags & (_CO_VARARGS | _CO_VARKEYWORDS)) != 0 or
            len(code_freevars(code)) != (len(cells) if cells is not None else 0)
        ):
            return False

        try:
            decoded = decode(code, refuse_instrumented=True)
        except UnsupportedError:
            return False

        order = self._body_of(decoded, handlers=False, max_instrs=_MAX_INLINE_INSTRS)
        if order is None:
            return False
        raw_instrs = sum(len(b.instrs) for b in order)
        st = self._lf.state
        outer = (
            self._lf.state,
            self._lf.code,
            self._lf.profile,
            self._lf.inline,
            self._lf.at,
            self._lf.ordered,
            self._lf.decoded,
            self._lf.calls,
        )
        outer_big_ints = self._lf.big_ints
        outer_callee_despec = self._lf.callee_despecialized
        outer_callee_md = self._lf.callee_managed_dict
        outer_inline = self._lf.inline
        start = self._lf.cur
        mark, pins, blocks_mark = len(start.ops), len(self._lf.graph.pins), len(self._lf.graph.blocks)
        taken_mark = set(self._lf.taken)
        caller = st.copy()
        self._lf.state = caller
        exits: list[_Exit] = []
        try:
            arg_vals: list[Value] = []
            for at in range(len(caller.stack) - nparams, len(caller.stack)):
                entry = caller.stack[at]
                if entry.local is not None and entry.value.rep not in NUMBERS:
                    caller.stack[at] = entry = self._lf.boxed(entry)
                arg_vals.append(entry.value)

            call_state = self._lf.frame_state(instr)
            ctx = Inline(
                call_state,
                nparams,
                depth,
                func=None,
                local_cells=cells,
                in_loop=outer_inline.in_loop if outer_inline is not None else start.loop,
                resumed=None,
                window=window,
            )
            inner = State(
                [],
                [*arg_vals, *([UNBOUND] * (code.co_nlocals - nparams))],
                dict(caller.ints),
                dict(caller.floats),
                dict(caller.types),
            )
            profile = self._lf.profiles(code) if self._lf.profiles is not None else None

            self._lf.state, self._lf.code, self._lf.inline = inner, code, ctx
            self._lf.profile = profile if profile is not None else EmptyProfile()
            self._lf.big_ints = profile.big_int_sites() if profile is not None else frozenset()
            self._lf.callee_despecialized = profile.despecialized_sites() if profile is not None else frozenset()
            self._lf.callee_managed_dict = profile.managed_dict_sites() if profile is not None else frozenset()
            self._lf.calls = CallRules(self._lf, NO_CALL_PLANS)
            self._lf.ordered = sorted(decoded.instrs, key=lambda i: i.offset)
            self._lf.at = {i.offset: n for n, i in enumerate(self._lf.ordered)}
            self._lf.decoded = decoded
            self._splice_cfg(order, exits, outer_in_loop=ctx.in_loop)

            if not exits or any(w.held.ran_python or w.held.done or w.held.callouts > 0 for w in exits):
                raise NotInlinedError('local closure body not pure')

            lifted_ops = sum(len(b.ops) for b in self._lf.graph.blocks[blocks_mark:])
            if raw_instrs > _MAX_INLINE_SOFT_INSTRS and lifted_ops > _MAX_INLINE_LIFTED_OPS:
                raise NotInlinedError('local closure body too large')

        except (NotInlinedError, HirUnsupportedError):
            self._lf.cur = start
            self._lf.null_done = None
            start.term = None
            del start.ops[mark:]
            del self._lf.graph.pins[pins:]
            self._lf.graph.truncate_blocks(blocks_mark)
            self._lf.taken = taken_mark
            (
                self._lf.state,
                self._lf.code,
                self._lf.profile,
                self._lf.inline,
                self._lf.at,
                self._lf.ordered,
                self._lf.decoded,
                self._lf.calls,
            ) = outer
            self._lf.big_ints = outer_big_ints
            self._lf.callee_despecialized = outer_callee_despec
            self._lf.callee_managed_dict = outer_callee_md
            return False

        if outer_inline is None:
            self._spliced_ops += lifted_ops

        (
            _, self._lf.code, self._lf.profile, self._lf.inline,
            self._lf.at, self._lf.ordered, self._lf.decoded, self._lf.calls,
        ) = outer
        self._lf.big_ints = outer_big_ints
        self._lf.callee_despecialized = outer_callee_despec
        self._lf.callee_managed_dict = outer_callee_md
        self._lf.graph.pins.append(code)

        ends: list[tuple[Block, State]] = []
        added_deferred: list[list[Value]] = []
        for way in exits:
            after = caller.copy()
            after.ints.update(way.state.ints)
            after.floats.update(way.state.floats)
            after.types.update(way.state.types)
            after.poly_types.update(way.state.poly_types)
            self._lf.cur, self._lf.state = way.block, after
            operands = after.stack[len(after.stack) - window:]
            del after.stack[len(after.stack) - window:]
            after.stack.append(way.result)

            leftovers = [
                *way.held.deferred,
                *(ta.cast(Value, way.state.locals[i]) for i in sorted(way.held.owned_locals)),
            ]
            owned_ops = [*(e.value for e in operands if e.owned and e.value.rep is Rep.REF), *leftovers]
            if outer_inline is not None:
                mark_def = len(outer_inline.deferred)
                self._lf.release_at(instr, owned_ops)
                added_deferred.append(outer_inline.deferred[mark_def:])
                del outer_inline.deferred[mark_def:]
            else:
                self._lf.release_at(instr, owned_ops)

            ends.append((self._lf.cur, self._lf.state))

        if len(ends) == 1:
            self._lf.cur, self._lf.state = ends[0]
            if outer_inline is not None:
                outer_inline.deferred.extend(added_deferred[0])

        else:
            self._lf.cur = self._lf.graph.new_block('after local call')
            self._lf.cur.loop = start.loop
            if outer_inline is not None:
                max_def = max((len(a) for a in added_deferred), default=0)
                for j in range(max_def):
                    incoming = [
                        added[j] if j < len(added) else self._lf.emit_at(self._lf.arena.alloc(Null), block=end_blk)
                        for (end_blk, _), added in zip(ends, added_deferred)
                    ]
                    if all(v is incoming[0] for v in incoming):
                        outer_inline.deferred.append(incoming[0])
                    else:
                        phi = ta.cast(Phi, self._lf.graph.add(self._lf.arena.alloc(Phi, rep=Rep.REF)))
                        phi.incoming.extend(incoming)
                        self._lf.cur.phis.append(phi)
                        outer_inline.deferred.append(phi)

            self._lf.state = self._lf.meet(self._lf.cur, ends)

        return True

    def try_fuse_any_all_genexpr(
            self,
            call0_ins: DecodedInstr,
            reducer: object,
            ex_lbl: str,
            short_lbl: str,
    ) -> bool:
        """
        Fuse CPython 3.15's bytecode-inlined `any(<genexpr>)` / `all(<genexpr>)` (`CALL 0 -> PUSH_NULL -> FOR_ITER ->
        TO_BOOL -> POP_JUMP_IF_{TRUE|FALSE}`) directly into an unboxed loop over `range`/`list`/`tuple`, branching to
        `short_lbl` on short-circuit or `ex_lbl` on exhaustion (each with `(Const(None), Null())` on top for
        `POP_ITER`).
        """

        st = self._lf.state
        if len(st.stack) < 2:
            return False
        fn_val = self._lf.settle(2)
        ginfo = self._lf.local_genexpr(fn_val)
        if ginfo is None or not self._lf.is_local_func_unescaped(fn_val):
            return False
        gen_code, cells = ginfo
        if len(code_freevars(gen_code)) != (len(cells) if cells is not None else 0):
            return False
        src_val = st.stack[-1].value
        if src_val.rep is not Rep.REF or isinstance(src_val, (VirtualTuple, VirtualEmptyDict, VirtualBoundMethod)):
            return False
        return self._fuse_genexpr_core(
            call0_ins,
            call0_ins,
            reducer,
            gen_code,
            cells,
            src_val,
            window=2,
            branch_targets=(ex_lbl, short_lbl),
        )

    def try_fuse_genexpr(self, call0_ins: DecodedInstr, call1_ins: DecodedInstr) -> bool:
        """
        Fuse `sum(expr for x in iterable)`, `any(...)`, and `all(...)` over a pure, single-loop generator
        expression (`MAKE_FUNCTION <genexpr> -> <iterable> -> CALL 0 -> CALL 1`) into a direct unboxed loop with
        zero `PyGenObject` allocation and zero generator resumptions.
        """

        if self._lf.inline is not None or self._lf.observed:
            return False
        st = self._lf.state
        if len(st.stack) < 4:
            return False
        reducer_v = st.stack[-4].value
        if not (isinstance(reducer_v, Const) and reducer_v.obj in (sum, any, all)):
            return False
        if not isinstance(st.stack[-3].value, Null):
            return False
        fn_val = self._lf.settle(2)
        ginfo = self._lf.local_genexpr(fn_val)
        if ginfo is None or not self._lf.is_local_func_unescaped(fn_val):
            return False
        gen_code, cells = ginfo
        if len(code_freevars(gen_code)) != (len(cells) if cells is not None else 0):
            return False
        src_val = st.stack[-1].value
        if src_val.rep is not Rep.REF or isinstance(src_val, (VirtualTuple, VirtualEmptyDict, VirtualBoundMethod)):
            return False
        return self._fuse_genexpr_core(
            call0_ins,
            call1_ins,
            reducer_v.obj,
            gen_code,
            cells,
            src_val,
            window=4,
            branch_targets=None,
        )

    def _fuse_genexpr_core(
            self,
            call0_ins: DecodedInstr,
            release_ins: DecodedInstr,
            reducer: object,
            gen_code: types.CodeType,
            cells: tuple[Value, ...] | None,
            src_val: Value,
            *,
            window: int,
            branch_targets: tuple[str, str] | None,
    ) -> bool:
        st = self._lf.state

        # Decode and validate 3.15 single-loop `<genexpr>` shape:
        #   entry: [COPY_FREE_VARS?, LOAD_FAST[_BORROW] 0, GET_ITER 0, RETURN_GENERATOR]
        #   prep:  [POP_TOP] -> for_lbl
        try:
            decoded = decode(gen_code, refuse_instrumented=True)
        except UnsupportedError:
            return False

        by_lbl = {b.label: b for b in decoded.blocks}
        ent = by_lbl[decoded.entry_label]
        ent_ins = ent.instrs
        if len(ent.successors) != 1:
            return False
        if len(ent_ins) == 4 and ent_ins[0].opinfo.name == 'COPY_FREE_VARS':
            ent_tail = ent_ins[1:]
        elif len(ent_ins) == 3:
            ent_tail = ent_ins
        else:
            return False
        if (
            ent_tail[0].opinfo.name not in ('LOAD_FAST', 'LOAD_FAST_BORROW') or
            ent_tail[0].oparg != 0 or
            ent_tail[1].opinfo.name != 'GET_ITER' or
            ent_tail[1].oparg != 0 or
            ent_tail[2].opinfo.name != 'RETURN_GENERATOR'
        ):
            return False
        get_iter_ins = ent_tail[1]

        prep = by_lbl[ent.successors[0]]
        if not prep.instrs or prep.instrs[0].opinfo.name != 'POP_TOP' or len(prep.successors) != 1:
            return False
        for mid in prep.instrs[1:]:
            if mid.opinfo.name not in ('COPY_FREE_VARS', 'RESUME'):
                return False

        # Identify iterable source kind: range(...) call OR exact list/tuple (known or profiled at genexpr GET_ITER).
        is_range = (
            isinstance(src_val, Call) and
            len(src_val.args) in (3, 4, 5) and
            isinstance(src_val.args[0], Const) and
            src_val.args[0].obj is range and
            isinstance(src_val.args[1], Null)
        )
        seq_cls: type | None = None
        need_guard_ver = 0
        if not is_range:
            kt = self._lf.known_type(src_val)
            if kt in (list, tuple):
                seq_cls = kt
            else:
                gen_prof = self._lf.profiles(gen_code) if self._lf.profiles is not None else None
                seen_it = gen_prof.operand_types(get_iter_ins.offset) if gen_prof is not None else None
                if seen_it and seen_it[0] in (list, tuple) and (ver := _rt.type_version(seen_it[0])):
                    seq_cls = seen_it[0]
                    need_guard_ver = ver
                else:
                    return False

        for_lbl = prep.successors[0]
        for_blk = by_lbl[for_lbl]
        if (
                len(for_blk.instrs) != 1 or
                for_blk.instrs[0].opinfo.name != 'FOR_ITER' or
                len(for_blk.successors) != 2
        ):
            return False

        ex_lbl, body_lbl = for_blk.successors
        ex_blk = by_lbl[ex_lbl]
        if not ex_blk.instrs or ex_blk.instrs[-1].opinfo.name != 'RETURN_VALUE':
            return False

        # Collect body blocks reachable from `body_lbl` without crossing `for_lbl` or `ex_lbl`.
        body_order: list[DecodedBlock] = []
        seen_b: set[str] = {for_lbl, ex_lbl}
        post_b: list[DecodedBlock] = []
        dfs_b: list[tuple[DecodedBlock, int]] = [(by_lbl[body_lbl], 0)]
        seen_b.add(body_lbl)
        yield_cont_lbls: set[str] = set()
        while dfs_b:
            blk_b, si = dfs_b.pop()
            last_b = blk_b.instrs[-1]
            ctrl_b = last_b.opinfo.control
            if ctrl_b == 'yield':
                if last_b.opinfo.name != 'YIELD_VALUE' or last_b.oparg != 0 or len(blk_b.successors) != 1:
                    return False
                cont_lbl = blk_b.successors[0]
                cont_blk = by_lbl[cont_lbl]
                # Continuation after YIELD_VALUE 0 must be [RESUME 5,] POP_TOP, JUMP_BACKWARD -> for_lbl.
                cnames = [i.opinfo.name for i in cont_blk.instrs if i.opinfo.name != 'RESUME']
                if cnames != ['POP_TOP', 'JUMP_BACKWARD'] or cont_blk.successors != (for_lbl,):
                    return False
                yield_cont_lbls.add(cont_lbl)
                post_b.append(blk_b)
                continue

            if ctrl_b not in ('next', 'jump', 'branch'):
                return False

            if si < len(blk_b.successors):
                dfs_b.append((blk_b, si + 1))
                nxt_lbl = blk_b.successors[si]
                if nxt_lbl not in seen_b:
                    seen_b.add(nxt_lbl)
                    dfs_b.append((by_lbl[nxt_lbl], 0))
            else:
                post_b.append(blk_b)

        post_b.reverse()
        body_order = post_b
        if sum(len(b.instrs) for b in body_order) > _MAX_INLINE_INSTRS:
            return False

        for b_chk in body_order:
            for i_chk in b_chk.instrs:
                if i_chk.handler is not None:
                    h_blk = by_lbl.get(f'bb{i_chk.handler.target}')
                    if h_blk is None or not h_blk.instrs or h_blk.instrs[0].opinfo.name != 'CALL_INTRINSIC_1':
                        return False

        class _RetryFloatError(Exception):
            pass

        def _try_emit(sum_rep: Rep) -> bool:
            outer = (
                self._lf.state,
                self._lf.code,
                self._lf.profile,
                self._lf.inline,
                self._lf.at,
                self._lf.ordered,
                self._lf.decoded,
                self._lf.calls,
            )
            outer_big_ints = self._lf.big_ints
            outer_callee_despec = self._lf.callee_despecialized
            outer_callee_md = self._lf.callee_managed_dict
            start_blk = self._lf.cur
            mark, pins, blocks_mark = len(start_blk.ops), len(self._lf.graph.pins), len(self._lf.graph.blocks)
            taken_mark = set(self._lf.taken)
            caller = st.copy()
            self._lf.state = caller
            try:
                call0_state = self._lf.frame_state(call0_ins)

                # Preheader bounds
                if is_range:
                    r_call = ta.cast(Call, src_val)
                    rargs = r_call.args[2:]
                    if len(rargs) == 1:
                        start_v: Value = self._lf.emit_at(self._lf.arena.alloc(ConstInt, value=0))
                        stop_v: Value = self._lf.int_of(Entry(rargs[0]), call0_state)
                        step_const = 1
                        step_v: Value = self._lf.emit_at(self._lf.arena.alloc(ConstInt, value=1))

                    elif len(rargs) == 2:
                        start_v = self._lf.int_of(Entry(rargs[0]), call0_state)
                        stop_v = self._lf.int_of(Entry(rargs[1]), call0_state)
                        step_const = 1
                        step_v = self._lf.emit_at(self._lf.arena.alloc(ConstInt, value=1))

                    else:
                        if not (isinstance(rargs[2], Const) and type(rargs[2].obj) is int and rargs[2].obj != 0):
                            raise NotInlinedError('non-constant range step')
                        step_const = rargs[2].obj
                        if not (-_COMPACT_LIMIT < step_const < _COMPACT_LIMIT):
                            raise NotInlinedError('big range step')
                        start_v = self._lf.int_of(Entry(rargs[0]), call0_state)
                        stop_v = self._lf.int_of(Entry(rargs[1]), call0_state)
                        step_v = self._lf.emit_at(self._lf.arena.alloc(ConstInt, value=step_const))
                else:
                    seq_k = check.not_none(seq_cls)
                    if need_guard_ver:
                        self._lf.guard_type(src_val, seq_k, need_guard_ver, call0_state)
                    start_v = self._lf.emit_at(self._lf.arena.alloc(ConstInt, value=0))
                    stop_v = self._lf.emit_at(self._lf.arena.alloc(
                        Length, kind=seq_k, args=[src_val], state=call0_state,
                    ))
                    step_const = 1
                    step_v = self._lf.emit_at(self._lf.arena.alloc(ConstInt, value=1))

                init_acc: Value | None = None
                if reducer is sum:
                    init_acc = (
                        self._lf.emit_at(self._lf.arena.alloc(ConstFloat, obj=0.0))
                        if sum_rep is Rep.FLOAT else
                        self._lf.emit_at(self._lf.arena.alloc(ConstInt, value=0))
                    )

                hdr = self._lf.graph.new_block('genexpr hdr')
                hdr.loop = True
                cmp_cond = 'lt' if step_const > 0 else 'gt'
                if reducer is sum and sum_rep is Rep.FLOAT:
                    # `sum(float_expr for x in empty)` must return `int(0)`, not `0.0`: bail cleanly on empty.
                    non_empty = self._lf.emit_at(self._lf.arena.alloc(
                        IntCompare, cond=cmp_cond, args=[start_v, stop_v],
                    ))
                    pre_hdr = self._lf.graph.new_block('genexpr pre')
                    pre_hdr.loop = start_blk.loop
                    pre_hdr.preds = [start_blk]
                    pre_hdr.term = self._lf.arena.alloc(Jump, target=hdr)
                    empty_bail = self._lf.graph.new_block('genexpr empty float')
                    empty_bail.loop = start_blk.loop
                    empty_bail.preds = [start_blk]
                    empty_bail.term = self._lf.arena.alloc(Leave, state=call0_state)
                    start_blk.term = self._lf.arena.alloc(Branch, cond=non_empty, then=pre_hdr, orelse=empty_bail)
                    hdr.preds = [pre_hdr]
                else:
                    start_blk.term = self._lf.arena.alloc(Jump, target=hdr)
                    hdr.preds = [start_blk]

                idx_phi = ta.cast(Phi, self._lf.graph.add(self._lf.arena.alloc(Phi, rep=Rep.INT)))
                idx_phi.incoming.append(start_v)
                hdr.phis.append(idx_phi)

                acc_phi: Phi | None = None
                if reducer is sum:
                    acc_phi = ta.cast(Phi, self._lf.graph.add(self._lf.arena.alloc(Phi, rep=sum_rep)))
                    acc_phi.incoming.append(check.not_none(init_acc))
                    hdr.phis.append(acc_phi)

                body_entry = self._lf.graph.new_block('genexpr body')
                body_entry.loop = True
                body_entry.preds = [hdr]
                exhausted_blk = self._lf.graph.new_block('genexpr done')
                exhausted_blk.loop = start_blk.loop
                exhausted_blk.preds = [hdr]

                cond_v = self._lf.emit_at(self._lf.arena.alloc(
                    IntCompare, cond=cmp_cond, args=[idx_phi, stop_v],
                ), block=hdr)
                hdr.term = self._lf.arena.alloc(Branch, cond=cond_v, then=body_entry, orelse=exhausted_blk)

                # Load current element on `body_entry`
                self._lf.cur = body_entry
                if is_range:
                    elem_entry = Entry(idx_phi)
                else:
                    seq_k = check.not_none(seq_cls)
                    item_v = self._lf.emit_at(self._lf.arena.alloc(
                        Item, kind=seq_k, args=[src_val, idx_phi], state=call0_state,
                    ))
                    elem_entry = Entry(item_v, owned=True)

                # Splice `<genexpr>` body CFG
                ctx = Inline(
                    call0_state,
                    0,
                    1,
                    func=None,
                    local_cells=cells,
                    in_loop=True,
                    resumed=None,
                    window=4,
                )
                inner_init = State(
                    [elem_entry],
                    [UNBOUND] * gen_code.co_nlocals,
                    dict(caller.ints),
                    dict(caller.floats),
                    dict(caller.types),
                )
                profile = self._lf.profiles(gen_code) if self._lf.profiles is not None else None
                self._lf.state, self._lf.code, self._lf.inline = inner_init, gen_code, ctx
                self._lf.profile = profile if profile is not None else EmptyProfile()
                self._lf.big_ints = profile.big_int_sites() if profile is not None else frozenset()
                self._lf.callee_despecialized = profile.despecialized_sites() if profile is not None else frozenset()
                self._lf.callee_managed_dict = profile.managed_dict_sites() if profile is not None else frozenset()
                self._lf.calls = CallRules(self._lf, NO_CALL_PLANS)
                self._lf.ordered = sorted(decoded.instrs, key=lambda i: i.offset)
                self._lf.at = {i.offset: n for n, i in enumerate(self._lf.ordered)}
                self._lf.decoded = decoded

                # Walk `body_order` (DAG inside one loop iteration)
                b_preds: dict[str, int] = {}
                for bb in body_order:
                    ctrl_bb = bb.instrs[-1].opinfo.control
                    if ctrl_bb == 'yield':
                        continue

                    for s_lbl in bb.successors:
                        if s_lbl != for_lbl:
                            b_preds[s_lbl] = b_preds.get(s_lbl, 0) + 1

                b_states: dict[str, State] = {body_lbl: inner_init}
                b_ctxs: dict[str, Inline] = {body_lbl: ctx}
                b_joins: dict[str, _BodyJoin] = {}
                b_hir: dict[str, Block] = {body_lbl: body_entry}
                for bb in body_order[1:]:
                    hb = self._lf.graph.new_block(f'gx_{bb.label}')
                    hb.loop = True
                    b_hir[bb.label] = hb

                latch_in: list[tuple[Block, Value | None]] = []
                short_in: list[tuple[Block, bool]] = []

                def _release_body_locals(blk_r: Block, st_r: State, ctx_r: Inline) -> None:
                    self._lf.cur, self._lf.state, self._lf.inline = blk_r, st_r, ctx_r
                    for v_d in ctx_r.deferred:
                        if not isinstance(v_d, (Const, Null, BoxBool)):
                            self._lf.emit_at(self._lf.arena.alloc(Close, args=[v_d]))

                    ctx_r.deferred.clear()
                    for li in sorted(ctx_r.owned_locals):
                        lv = st_r.locals[li]
                        if isinstance(lv, Value) and lv.rep is Rep.REF and not isinstance(lv, (Const, Null, BoxBool)):
                            self._lf.emit_at(self._lf.arena.alloc(Close, args=[lv]))

                    ctx_r.owned_locals.clear()

                def _bool_of_entry(en: Entry) -> Value:
                    v = en.value
                    if v.rep is Rep.BOOL:
                        return v

                    if v.rep is Rep.INT:
                        z = self._lf.emit_at(self._lf.arena.alloc(ConstInt, value=0))
                        return self._lf.emit_at(self._lf.arena.alloc(IntCompare, cond='ne', args=[v, z]))

                    if v.rep is Rep.FLOAT:
                        z_f = self._lf.emit_at(self._lf.arena.alloc(ConstFloat, obj=0.0))
                        return self._lf.emit_at(self._lf.arena.alloc(FloatCompare, cond='ne', args=[v, z_f]))

                    if isinstance(v, Const) and type(v.obj) in (bool, int, float, str, type(None)):
                        return self._lf.emit_at(self._lf.arena.alloc(ConstBool, value=bool(v.obj)))
                    kt_y = self._lf.known_type(v)
                    if kt_y is bool:
                        return self._lf.emit_at(self._lf.arena.alloc(IsTrue, args=[v]))
                    if kt_y in (int, float, str, list, tuple, dict, set, bytes):
                        return self._lf.emit_at(self._lf.arena.alloc(Truth, kind=kt_y, args=[v]))
                    raise NotInlinedError('genexpr non-trivial truth')

                def _send_edge(
                    src_b: Block,
                    dst_lbl: str,
                    st_e: State,
                    ctx_e: Inline,
                    *,
                    from_branch: bool = False,
                ) -> Block:
                    if dst_lbl == for_lbl:
                        # Filter skip: release owned locals and jump to latch with unchanged accumulator
                        skip_b = self._lf.graph.new_block('gx_skip')
                        skip_b.loop = True
                        skip_b.preds = [src_b]
                        _release_body_locals(skip_b, st_e, ctx_e)
                        latch_in.append((skip_b, acc_phi))
                        return skip_b

                    dst_h = b_hir[dst_lbl]
                    if b_preds.get(dst_lbl, 0) <= 1:
                        dst_h.preds.append(src_b)
                        b_states[dst_lbl] = st_e
                        b_ctxs[dst_lbl] = ctx_e
                        return dst_h

                    if from_branch:
                        edge_b = self._lf.graph.new_block('gx_edge')
                        edge_b.loop = True
                        edge_b.preds = [src_b]
                        edge_b.term = self._lf.arena.alloc(Jump, target=dst_h)
                        jn = b_joins.setdefault(dst_lbl, _BodyJoin())
                        jn.arrivals.append(_BodyArrival(edge_b, st_e, ctx_e))
                        dst_h.preds.append(edge_b)
                        return edge_b

                    jn = b_joins.setdefault(dst_lbl, _BodyJoin())
                    jn.arrivals.append(_BodyArrival(src_b, st_e, ctx_e))
                    dst_h.preds.append(src_b)
                    return dst_h

                for bb in body_order:
                    hb = b_hir[bb.label]
                    if bb.label in b_joins:
                        jn = b_joins[bb.label]
                        if not jn.arrivals:
                            continue

                        if len(jn.arrivals) == 1:
                            a0 = jn.arrivals[0]
                            st_cur, ctx_cur = a0.state, a0.ctx
                        else:
                            # Simple merge for intra-iteration diamonds (e.g. `a if c else b`)
                            a0 = jn.arrivals[0]
                            if any(len(a.state.stack) != len(a0.state.stack) for a in jn.arrivals):
                                raise NotInlinedError('genexpr mismatched stack diamond')
                            st_cur = a0.state.copy()
                            ctx_cur = Inline(
                                call0_state, 0, 1, func=None, local_cells=cells, in_loop=True, resumed=None, window=4)
                            ctx_cur.owned_locals = set().union(*(a.ctx.owned_locals for a in jn.arrivals))
                            ctx_cur.deferred = [v for a in jn.arrivals for v in a.ctx.deferred]
                            if ctx_cur.deferred:
                                raise NotInlinedError('genexpr deferred across diamond')

                            for si_k in range(len(st_cur.stack)):
                                reps_s = {a.state.stack[si_k].value.rep for a in jn.arrivals}
                                if len(reps_s) != 1 or any(a.state.stack[si_k].owned for a in jn.arrivals):
                                    raise NotInlinedError('genexpr diamond stack phi')
                                phi_s = ta.cast(Phi, self._lf.graph.add(self._lf.arena.alloc(
                                    Phi, rep=next(iter(reps_s)),
                                )))
                                phi_s.incoming.extend(a.state.stack[si_k].value for a in jn.arrivals)
                                hb.phis.append(phi_s)
                                st_cur.stack[si_k] = Entry(phi_s)

                            for li_k in range(len(st_cur.locals)):
                                vals_l = [a.state.locals[li_k] for a in jn.arrivals]
                                if all(v is vals_l[0] for v in vals_l):
                                    continue
                                if not all(isinstance(v, Value) for v in vals_l):
                                    raise NotInlinedError('genexpr diamond local unbound')
                                v_l = ta.cast(list[Value], vals_l)
                                reps_l = {v.rep for v in v_l}
                                if len(reps_l) != 1:
                                    raise NotInlinedError('genexpr diamond local rep')
                                phi_l = ta.cast(Phi, self._lf.graph.add(self._lf.arena.alloc(
                                    Phi, rep=next(iter(reps_l)),
                                )))
                                phi_l.incoming.extend(v_l)
                                hb.phis.append(phi_l)
                                st_cur.locals[li_k] = phi_l

                    elif bb.label in b_states:
                        st_cur, ctx_cur = b_states[bb.label], b_ctxs[bb.label]

                    else:
                        continue

                    self._lf.cur, self._lf.state, self._lf.inline = hb, st_cur, ctx_cur
                    for ins_b in bb.instrs[:-1]:
                        if not self._body_instr(ins_b):
                            raise NotInlinedError('genexpr body instr left')

                    last_b = bb.instrs[-1]
                    ctrl_b = last_b.opinfo.control
                    if ctrl_b == 'next':
                        if not self._body_instr(last_b):
                            raise NotInlinedError('genexpr body last left')
                        hb_now = self._lf.cur
                        hb_now.term = self._lf.arena.alloc(
                            Jump, target=_send_edge(hb_now, bb.successors[0], self._lf.state, ctx_cur),
                        )

                    elif ctrl_b == 'jump':
                        hb_now = self._lf.cur
                        hb_now.term = self._lf.arena.alloc(
                            Jump, target=_send_edge(hb_now, bb.successors[0], self._lf.state, ctx_cur),
                        )

                    elif ctrl_b == 'branch':
                        taken_l, fall_l = bb.successors
                        bname = last_b.opinfo.name
                        if bname not in (
                                'POP_JUMP_IF_TRUE',
                                'POP_JUMP_IF_FALSE',
                                'POP_JUMP_IF_NONE',
                                'POP_JUMP_IF_NOT_NONE',
                        ):
                            raise NotInlinedError('genexpr unsupported branch')

                        top_b = self._lf.state.stack.pop()
                        if bname in ('POP_JUMP_IF_TRUE', 'POP_JUMP_IF_FALSE'):
                            cond_b = (
                                top_b.value if top_b.value.rep is Rep.BOOL
                                else self._lf.emit_at(self._lf.arena.alloc(IsTrue, args=[top_b.value]))
                            )
                            t_lbl, f_lbl = (taken_l, fall_l) if bname == 'POP_JUMP_IF_TRUE' else (fall_l, taken_l)
                        else:
                            if top_b.value.rep is not Rep.REF:
                                raise NotInlinedError('genexpr non-ref none branch')
                            cond_b = self._lf.emit_at(self._lf.arena.alloc(IsNone, args=[top_b.value]))
                            if top_b.owned:
                                self._lf.emit_at(self._lf.arena.alloc(Close, args=[top_b.value]))
                            t_lbl, f_lbl = (taken_l, fall_l) if bname == 'POP_JUMP_IF_NONE' else (fall_l, taken_l)

                        hb_now = self._lf.cur
                        ctx_f = Inline(
                            call0_state,
                            0,
                            1,
                            func=None,
                            local_cells=cells,
                            in_loop=True,
                            resumed=None,
                            window=4,
                            owned_locals=set(ctx_cur.owned_locals),
                            deferred=list(ctx_cur.deferred),
                        )
                        t_blk = _send_edge(hb_now, t_lbl, self._lf.state.copy(), ctx_cur, from_branch=True)
                        f_blk = _send_edge(hb_now, f_lbl, self._lf.state.copy(), ctx_f, from_branch=True)
                        hb_now.term = self._lf.arena.alloc(Branch, cond=cond_b, then=t_blk, orelse=f_blk)

                    elif ctrl_b == 'yield':
                        if ctx_cur.ran_python or ctx_cur.done or ctx_cur.callouts > 0:
                            raise NotInlinedError('genexpr body not pure')
                        y_entry = self._lf.state.stack.pop()
                        hb_now = self._lf.cur
                        if reducer is sum:
                            if sum_rep is Rep.INT:
                                if y_entry.value.rep is Rep.FLOAT or self._lf.known_type(y_entry.value) is float:
                                    raise _RetryFloatError
                                yv = self._lf.int_of(y_entry, call0_state)
                                self._lf.release_number(y_entry)
                                acc_next: Value = self._lf.emit_at(
                                    self._lf.arena.alloc(
                                        IntBinary, op='add', args=[check.not_none(acc_phi), yv], state=call0_state,
                                    ))
                            else:
                                yv = self._lf.float_of(y_entry, float, call0_state)
                                self._lf.release_number(y_entry)
                                acc_next = self._lf.emit_at(
                                    self._lf.arena.alloc(FloatBinary, op='add', args=[check.not_none(acc_phi), yv]))

                            _release_body_locals(hb_now, self._lf.state, ctx_cur)
                            latch_in.append((hb_now, acc_next))
                        else:
                            bcond = _bool_of_entry(y_entry)
                            if (
                                    y_entry.owned and
                                    y_entry.value.rep is Rep.REF and
                                    not isinstance(y_entry.value, (Const, Null, BoxBool))
                            ):
                                self._lf.emit_at(self._lf.arena.alloc(Close, args=[y_entry.value]))

                            _release_body_locals(hb_now, self._lf.state, ctx_cur)
                            short_b = self._lf.graph.new_block('gx_short')
                            short_b.loop = start_blk.loop
                            short_b.preds = [hb_now]
                            cont_b = self._lf.graph.new_block('gx_cont')
                            cont_b.loop = True
                            cont_b.preds = [hb_now]
                            if reducer is any:
                                hb_now.term = self._lf.arena.alloc(Branch, cond=bcond, then=short_b, orelse=cont_b)
                                short_in.append((short_b, True))
                            else:
                                hb_now.term = self._lf.arena.alloc(Branch, cond=bcond, then=cont_b, orelse=short_b)
                                short_in.append((short_b, False))

                            latch_in.append((cont_b, None))

                if not latch_in:
                    raise NotInlinedError('genexpr has no loop back-edge')

                # Build loop latch
                latch = self._lf.graph.new_block('genexpr latch')
                latch.loop = True
                latch.preds = [b_l for b_l, _ in latch_in]
                for b_l, _ in latch_in:
                    b_l.term = self._lf.arena.alloc(Jump, target=latch)

                if reducer is sum:
                    acc_phi_s = check.not_none(acc_phi)
                    if len(latch_in) == 1:
                        acc_latch = check.not_none(latch_in[0][1])
                    else:
                        acc_lphi = ta.cast(Phi, self._lf.graph.add(self._lf.arena.alloc(Phi, rep=sum_rep)))
                        acc_lphi.incoming.extend(check.not_none(v_a) for _, v_a in latch_in)
                        latch.phis.append(acc_lphi)
                        acc_latch = acc_lphi

                    acc_phi_s.incoming.append(acc_latch)

                self._lf.cur, self._lf.inline = latch, None
                idx_next = self._lf.emit_at(self._lf.arena.alloc(
                    IntBinary, op='add', args=[idx_phi, step_v], state=call0_state,
                ))
                self._lf.emit_at(self._lf.arena.alloc(
                    BackEdge, instr=call0_ins, state=call0_state, deopt_on_pending=True,
                ))
                idx_phi.incoming.append(idx_next)
                hdr.preds.append(latch)
                latch.term = self._lf.arena.alloc(Jump, target=hdr)

                # Build final join block(s)
                if branch_targets is not None:
                    done_blk = exhausted_blk
                    res_val: Value = self._lf.emit_at(self._lf.arena.alloc(
                        ConstBool, value=(reducer is all),
                    ), block=done_blk)

                elif reducer is sum:
                    done_blk = exhausted_blk
                    res_val = check.not_none(acc_phi)

                elif not short_in:
                    done_blk = exhausted_blk
                    res_val = self._lf.emit_at(self._lf.arena.alloc(ConstBool, value=(reducer is all)), block=done_blk)

                else:
                    done_blk = self._lf.graph.new_block('genexpr join')
                    done_blk.loop = start_blk.loop
                    ex_val = self._lf.emit_at(self._lf.arena.alloc(
                        ConstBool, value=(reducer is all),
                    ), block=exhausted_blk)
                    exhausted_blk.term = self._lf.arena.alloc(Jump, target=done_blk)
                    done_blk.preds = [exhausted_blk]
                    res_phi = ta.cast(Phi, self._lf.graph.add(self._lf.arena.alloc(Phi, rep=Rep.BOOL)))
                    res_phi.incoming.append(ex_val)
                    for sb, sval in short_in:
                        sv = self._lf.emit_at(self._lf.arena.alloc(ConstBool, value=sval), block=sb)
                        sb.term = self._lf.arena.alloc(Jump, target=done_blk)
                        done_blk.preds.append(sb)
                        res_phi.incoming.append(sv)

                    done_blk.phis.append(res_phi)
                    res_val = res_phi

            except _RetryFloatError:
                self._lf.cur = start_blk
                self._lf.null_done = None
                start_blk.term = None
                del start_blk.ops[mark:]
                del self._lf.graph.pins[pins:]
                self._lf.graph.truncate_blocks(blocks_mark)
                self._lf.taken = taken_mark
                (
                    self._lf.state, self._lf.code, self._lf.profile, self._lf.inline,
                    self._lf.at, self._lf.ordered, self._lf.decoded, self._lf.calls,
                ) = outer
                self._lf.big_ints = outer_big_ints
                self._lf.callee_despecialized = outer_callee_despec
                self._lf.callee_managed_dict = outer_callee_md
                raise

            except (NotInlinedError, HirUnsupportedError):
                self._lf.cur = start_blk
                self._lf.null_done = None
                start_blk.term = None
                del start_blk.ops[mark:]
                del self._lf.graph.pins[pins:]
                self._lf.graph.truncate_blocks(blocks_mark)
                self._lf.taken = taken_mark
                (
                    self._lf.state, self._lf.code, self._lf.profile, self._lf.inline,
                    self._lf.at, self._lf.ordered, self._lf.decoded, self._lf.calls,
                ) = outer
                self._lf.big_ints = outer_big_ints
                self._lf.callee_despecialized = outer_callee_despec
                self._lf.callee_managed_dict = outer_callee_md
                return False

            (
                _,
                self._lf.code,
                self._lf.profile,
                self._lf.inline,
                self._lf.at,
                self._lf.ordered,
                self._lf.decoded,
                self._lf.calls,
            ) = outer
            self._lf.big_ints = outer_big_ints
            self._lf.callee_despecialized = outer_callee_despec
            self._lf.callee_managed_dict = outer_callee_md
            self._lf.graph.pins.append(gen_code)
            if branch_targets is not None:
                ex_lbl_t, short_lbl_t = branch_targets
                # Exhausted path: pop `[fn, src]`, push dummy `(Const(None), Null())` for `POP_ITER`, release, jump.
                after_ex = caller.copy()
                ops_ex = after_ex.stack[len(after_ex.stack) - window:]
                del after_ex.stack[len(after_ex.stack) - window:]
                self._lf.cur, self._lf.state = exhausted_blk, after_ex
                after_ex.stack.append(Entry(self._lf.emit_at(self._lf.arena.alloc(
                    Const, obj=None, type=type(None),
                )), owned=False))
                after_ex.stack.append(Entry(self._lf.emit_at(self._lf.arena.alloc(Null)), owned=False))
                self._lf.release_at(
                    release_ins,
                    [e.value for e in ops_ex if e.owned and e.value.rep is Rep.REF],
                    then=self._lf._by_label[ex_lbl_t].instrs[0],  # noqa: SLF001
                )
                ex_target = self._lf._edge(self._lf.cur, ex_lbl_t, after_ex, two_way=False)  # noqa: SLF001
                self._lf.cur.term = self._lf.arena.alloc(Jump, target=ex_target)

                # Short-circuit path(s): pop `[fn, src]`, push dummy `(Const(None), Null())` for `POP_ITER`, release.
                if short_in:
                    if len(short_in) == 1:
                        short_blk = short_in[0][0]
                    else:
                        short_blk = self._lf.graph.new_block('genexpr short')
                        short_blk.loop = start_blk.loop
                        short_blk.preds = [sb for sb, _ in short_in]
                        for sb, _ in short_in:
                            sb.term = self._lf.arena.alloc(Jump, target=short_blk)

                    after_sh = caller.copy()
                    ops_sh = after_sh.stack[len(after_sh.stack) - window:]
                    del after_sh.stack[len(after_sh.stack) - window:]
                    self._lf.cur, self._lf.state = short_blk, after_sh
                    after_sh.stack.append(Entry(self._lf.emit_at(self._lf.arena.alloc(
                        Const, obj=None, type=type(None),
                    )), owned=False))
                    after_sh.stack.append(Entry(self._lf.emit_at(self._lf.arena.alloc(Null)), owned=False))
                    self._lf.release_at(
                        release_ins,
                        [e.value for e in ops_sh if e.owned and e.value.rep is Rep.REF],
                        then=self._lf._by_label[short_lbl_t].instrs[0],  # noqa: SLF001
                    )
                    sh_target = self._lf._edge(self._lf.cur, short_lbl_t, after_sh, two_way=False)  # noqa: SLF001
                    self._lf.cur.term = self._lf.arena.alloc(Jump, target=sh_target)

                return True

            after = caller.copy()
            operands = after.stack[len(after.stack) - window:]
            del after.stack[len(after.stack) - window:]
            after.stack.append(Entry(res_val))
            self._lf.cur, self._lf.state = done_blk, after
            self._lf.release_at(
                release_ins, [e.value for e in operands if e.owned and e.value.rep is Rep.REF])
            return True

        try:
            return _try_emit(Rep.INT)
        except _RetryFloatError:
            return _try_emit(Rep.FLOAT)

    def _call_ctor(
            self,
            instr: DecodedInstr,
            callee: Value,
            cls: type,
            nargs: int,
            window: int,
            *,
            kwnames: tuple[object, ...] = (),
            explicit_args: tuple[Value, ...] | None = None,
            arena: Value | None = None,
    ) -> bool:
        """
        Heap-class constructor splicing (or direct `CallBound` fallback when `__init__` is too large to splice):
        guard class (+ metaclass) version, allocate with `AllocInstance` (from `arena` when provided), and either
        return directly (0-arg `object.__init__`), splice `cls.__init__`, or call `cls.__init__` through `CALL_BOUND`.
        """

        if self._lf.observed:
            return False
        if arena is not None:
            if not _rt.is_arena_struct_type(cls) or not _rt.plan_ctor_alloc(cls):
                return False
            list_sub = False
        else:
            list_sub = not _rt.plan_ctor_alloc(cls)
            if list_sub:
                if kwnames or nargs != 0 or not _rt.plan_list_subclass_alloc(cls):
                    return False

        ver = _rt.type_version(cls)
        if not ver:
            return False
        arena_ver = 0
        if arena is not None and self._lf.known_type(arena) is not _rt.Arena:
            arena_ver = _rt.type_version(_rt.Arena)
            if not arena_ver:
                return False
        meta_ver = 0
        if type(cls) is not type:
            if not _called_as_type(cls):
                return False
            meta_ver = _rt.type_version(type(cls))
            if not meta_ver:
                return False

        st = self._lf.state
        arena_args = [arena] if arena is not None else []
        if list_sub:
            state = self._lf.frame_state(instr)
            self._lf.emit_at(self._lf.arena.alloc(GuardClassVersion, args=[callee], version=ver, state=state))
            if meta_ver:
                self._lf.guard_type(callee, type(cls), meta_ver, state)
            self._lf.pin(cls)
            inst = self._lf.emit_at(self._lf.arena.alloc(AllocInstance, cls=cls, version=ver, instr=instr, state=state))
            del st.stack[len(st.stack) - window:]
            st.stack.append(Entry(inst, owned=True))
            st.types[inst] = TypeFact(cls, ver)
            return True

        init: object = None
        for k in cls.__mro__:
            if '__init__' in k.__dict__:
                init = k.__dict__['__init__']
                break

        if init is object.__init__ and not kwnames and nargs == 0:
            state = self._lf.frame_state(instr)
            if arena is not None and arena_ver:
                self._lf.guard_type(arena, _rt.Arena, arena_ver, state)
            self._lf.emit_at(self._lf.arena.alloc(GuardClassVersion, args=[callee], version=ver, state=state))
            if meta_ver:
                self._lf.guard_type(callee, type(cls), meta_ver, state)
            self._lf.pin(cls)
            inst = self._lf.emit_at(self._lf.arena.alloc(
                AllocInstance, cls=cls, version=ver, instr=instr, args=arena_args, state=state,
            ))
            operands = st.stack[len(st.stack) - window:]
            del st.stack[len(st.stack) - window:]
            st.stack.append(Entry(inst, owned=True))
            st.types[inst] = TypeFact(cls, ver)
            held = [e.value for e in operands if e.owned and e.value.rep is Rep.REF]
            if held:
                self._lf.release_at(instr, held)
            return True

        if (self._lf.inline is not None and self._lf.inline.resumed is None) or type(init) is not types.FunctionType:
            return False

        if self.plain(init.__code__):
            start = self._lf.cur
            ops_mark = len(start.ops)
            pins_mark = len(self._lf.graph.pins)
            blocks_mark = len(self._lf.graph.blocks)
            saved_types = dict(st.types)
            state = self._lf.frame_state(instr)
            if arena is not None and arena_ver:
                self._lf.guard_type(arena, _rt.Arena, arena_ver, state)
            self._lf.emit_at(self._lf.arena.alloc(GuardClassVersion, args=[callee], version=ver, state=state))
            if meta_ver:
                self._lf.guard_type(callee, type(cls), meta_ver, state)
            self._lf.pin(cls)
            inst = self._lf.emit_at(self._lf.arena.alloc(
                AllocInstance, cls=cls, version=ver, instr=instr, args=arena_args, state=state,
            ))
            st.types[inst] = TypeFact(cls, ver)
            if self._lf.call_splice_function(
                    instr,
                    init,
                    nargs + 1,
                    window,
                    kwnames=kwnames,
                    explicit_args=explicit_args,
                    bound_self_val=inst,
                    ctor_inst=inst,
            ):
                return True

            del start.ops[ops_mark:]
            del self._lf.graph.pins[pins_mark:]
            self._lf.graph.truncate_blocks(blocks_mark)
            st.types = saved_types

        if explicit_args is not None and any(a.rep in NUMBERS for a in explicit_args):
            return False
        return self._call_bound(
            instr,
            init,
            nargs + 1,
            window,
            kwnames=kwnames,
            explicit_args=explicit_args,
            ctor_cls=cls,
            ctor_ver=ver,
            ctor_meta_ver=meta_ver,
            ctor_callee=callee,
            ctor_arena=arena,
        )

    @staticmethod
    def _is_dispatchable_callable(fn: object, *, kw: bool = False) -> bool:
        tp = type(fn)
        if (
            isinstance(fn, type) or
            tp is types.FunctionType or (
                tp is types.MethodType and
                type(ta.cast(types.MethodType, fn).__func__) is types.FunctionType
            )
        ):
            return True

        if kw:
            return False
        return (
            tp is types.BuiltinFunctionType or
            tp is types.MethodDescriptorType or
            id(tp) == _CMETHOD_TYPE_ADDR
        )

    def call_polymorphic(self, instr: DecodedInstr, *, kw: bool = False) -> bool:
        """
        CALL / CALL_KW whose callable is a 2..4-way Phi of constant callables (e.g. from polymorphic method LOAD_ATTR):
        branch on identity across unique callables and dispatch/splice each arm with its constant callable and, where
        unambiguous, its restored receiver type fact.
        """

        if not self._lf.can_call_out(instr):
            return False
        st = self._lf.state
        nargs = instr.oparg
        n_in = nargs + (3 if kw else 2)
        if len(st.stack) < n_in:
            return False

        if kw:
            kwnames_v = self._lf.settle(1)
            if not isinstance(kwnames_v, Const) or type(kwnames_v.obj) is not tuple:
                return False

        self._lf.settle(n_in - 1)
        callee = self._lf.settle(n_in)
        if not isinstance(callee, Phi) or not 2 <= len(callee.incoming) <= 6:
            return False
        if not all(isinstance(c, Const) for c in callee.incoming):
            return False
        unique_fns: list[object] = []
        for c in callee.incoming:
            fn_obj = ta.cast(Const, c).obj
            if not any(fn_obj is u for u in unique_fns):
                unique_fns.append(fn_obj)

        if len(unique_fns) == 1:
            target = unique_fns[0]
            if st.stack[-n_in].owned or not self._is_dispatchable_callable(target, kw=kw):
                return False
            self._lf.pin(target)
            st.stack[-n_in] = Entry(self._lf.emit_at(self._lf.arena.alloc(Const, obj=target, type=fixed_type(target))))
            if kw:
                return self.call_kw(instr) or self._lf.calls.call_kw(instr)
            return self._lf.calls.builtin(instr) or self.call(instr) or self._lf.calls.call(instr)

        if len(unique_fns) < 2 or not any(self._is_dispatchable_callable(fn, kw=kw) for fn in unique_fns):
            return False
        poly_info = st.poly_types.get(callee)

        arms: list[tuple[ta.Callable[[], Value] | None, ta.Callable[[], bool], str]] = []
        last_i = len(unique_fns) - 1
        for i, fn_obj in enumerate(unique_fns):
            def make_cond(target: object = fn_obj) -> Value:
                self._lf.pin(target)
                const = self._lf.emit_at(self._lf.arena.alloc(Const, obj=target, type=fixed_type(target)))
                return self._lf.emit_at(self._lf.arena.alloc(IsSame, args=[callee, const]))

            def run_arm(target: object = fn_obj) -> bool:
                arm_st = self._lf.state
                self._lf.pin(target)
                arm_st.stack[-n_in] = Entry(self._lf.emit_at(self._lf.arena.alloc(
                    Const, obj=target, type=fixed_type(target),
                )))
                if poly_info is not None:
                    matches = [(owner_v, tf) for obj_m, owner_v, tf in poly_info if obj_m is target]
                    if len(matches) == 1:
                        arm_st.types[matches[0][0]] = matches[0][1]

                if kw:
                    return self.call_kw(instr) or self._lf.calls.call_kw(instr)
                return self._lf.calls.builtin(instr) or self.call(instr) or self._lf.calls.call(instr)

            arms.append((make_cond if i < last_i else None, run_arm, f'call poly {i + 1}'))

        return self.split_polymorphic(arms, join_note='call poly join')

    @staticmethod
    def _copy_inline(c: Inline) -> Inline:
        return dc.replace(
            c,
            owned_locals=set(c.owned_locals),
            maybe_unbound=set(c.maybe_unbound),
            deferred=list(c.deferred),
        )

    def split_polymorphic(
            self,
            arms: ta.Sequence[tuple[ta.Callable[[], Value] | None, ta.Callable[[], bool], str]],
            *,
            join_note: str = 'poly join',
    ) -> bool:
        if len(arms) < 2:
            return False

        start = self._lf.cur
        base_state = self._lf.state
        base_inline = self._lf.inline
        ops_mark = len(start.ops)
        pins_mark = len(self._lf.graph.pins)
        blocks_mark = len(self._lf.graph.blocks)
        saved_null_done = self._lf.null_done
        saved_taken = set(self._lf.taken)
        saved_spliced = set(self._lf.graph.spliced)
        saved_held_back = self._lf.graph.held_back

        def rollback() -> bool:
            self._lf.cur = start
            self._lf.state = base_state
            self._lf.inline = base_inline
            start.term = None
            del start.ops[ops_mark:]
            del self._lf.graph.pins[pins_mark:]
            self._lf.graph.truncate_blocks(blocks_mark)
            self._lf.null_done = saved_null_done
            self._lf.taken = saved_taken
            self._lf.graph.spliced = saved_spliced
            self._lf.graph.held_back = saved_held_back
            return False

        try:
            dispatch = start
            ends: list[tuple[Block, State, Inline | None]] = []
            last_i = len(arms) - 1

            for i, (make_cond, arm_fn, note) in enumerate(arms):
                if i < last_i:
                    if make_cond is None:
                        return rollback()

                    self._lf.cur = dispatch
                    self._lf.state = base_state
                    self._lf.inline = base_inline
                    cond = make_cond()
                    arm_blk = self._lf.graph.new_block(note)
                    arm_blk.preds = [dispatch]
                    arm_blk.loop = start.loop
                    next_blk = self._lf.graph.new_block(arms[last_i][2] if i + 1 == last_i else f'check {i + 1}')
                    next_blk.preds = [dispatch]
                    next_blk.loop = start.loop
                    dispatch.term = self._lf.arena.alloc(Branch, cond=cond, then=arm_blk, orelse=next_blk)
                    dispatch = next_blk

                else:
                    arm_blk = dispatch

                self._lf.cur = arm_blk
                self._lf.state = base_state.copy()
                self._lf.inline = self._copy_inline(base_inline) if base_inline is not None else None
                if not arm_fn() or self._lf.cur.term is not None:
                    return rollback()
                ends.append((self._lf.cur, self._lf.state, self._lf.inline))

            depth = len(ends[0][1].stack)
            if any(len(s.stack) != depth for _, s, _ in ends):
                return rollback()

            join_blk = self._lf.graph.new_block(join_note)
            join_blk.loop = start.loop
            self._lf.cur = join_blk
            if base_inline is None:
                self._lf.inline = None
                self._lf.state = self._lf.meet(join_blk, [(b, s) for b, s, _ in ends])
            else:
                self._lf.state, self._lf.inline = self._meet_inline(
                    join_blk,
                    [(b, s, check.not_none(c)) for b, s, c in ends],
                )

            return True
        except (NotInlinedError, HirUnsupportedError):
            return rollback()

    def split_conjunction(
            self,
            make_conds: ta.Sequence[ta.Callable[[], Value]],
            arm_all_true: ta.Callable[[], bool],
            arm_otherwise: ta.Callable[[], bool],
            *,
            then_note: str = 'and then',
            else_note: str = 'and else',
            join_note: str = 'and join',
    ) -> bool:
        """
        2-arm split where `arm_all_true` runs iff every condition in `make_conds` holds, else shared `arm_otherwise`.
        """

        if len(make_conds) < 2:
            return False
        start = self._lf.cur
        base_state = self._lf.state
        base_inline = self._lf.inline
        ops_mark = len(start.ops)
        pins_mark = len(self._lf.graph.pins)
        blocks_mark = len(self._lf.graph.blocks)
        saved_null_done = self._lf.null_done
        saved_taken = set(self._lf.taken)
        saved_spliced = set(self._lf.graph.spliced)
        saved_held_back = self._lf.graph.held_back

        def rollback() -> bool:
            self._lf.cur = start
            self._lf.state = base_state
            self._lf.inline = base_inline
            start.term = None
            del start.ops[ops_mark:]
            del self._lf.graph.pins[pins_mark:]
            self._lf.graph.truncate_blocks(blocks_mark)
            self._lf.null_done = saved_null_done
            self._lf.taken = saved_taken
            self._lf.graph.spliced = saved_spliced
            self._lf.graph.held_back = saved_held_back
            return False

        try:
            else_blk = self._lf.graph.new_block(else_note)
            else_blk.loop = start.loop
            then_blk = self._lf.graph.new_block(then_note)
            then_blk.loop = start.loop

            dispatch = start
            last_i = len(make_conds) - 1
            for i, make_cond in enumerate(make_conds):
                self._lf.cur = dispatch
                self._lf.state = base_state
                self._lf.inline = base_inline
                cond = make_cond()
                if i < last_i:
                    nxt = self._lf.graph.new_block(f'and chk {i + 1}')
                    nxt.preds = [dispatch]
                    nxt.loop = start.loop
                    dispatch.term = self._lf.arena.alloc(Branch, cond=cond, then=nxt, orelse=else_blk)
                    else_blk.preds.append(dispatch)
                    dispatch = nxt
                else:
                    dispatch.term = self._lf.arena.alloc(Branch, cond=cond, then=then_blk, orelse=else_blk)
                    then_blk.preds.append(dispatch)
                    else_blk.preds.append(dispatch)

            ends: list[tuple[Block, State, Inline | None]] = []
            for blk, arm_fn in ((else_blk, arm_otherwise), (then_blk, arm_all_true)):
                self._lf.cur = blk
                self._lf.state = base_state.copy()
                self._lf.inline = self._copy_inline(base_inline) if base_inline is not None else None
                if not arm_fn() or self._lf.cur.term is not None:
                    return rollback()
                ends.append((self._lf.cur, self._lf.state, self._lf.inline))

            if len(ends[0][1].stack) != len(ends[1][1].stack):
                return rollback()

            join_blk = self._lf.graph.new_block(join_note)
            join_blk.loop = start.loop
            self._lf.cur = join_blk
            if base_inline is None:
                self._lf.inline = None
                self._lf.state = self._lf.meet(join_blk, [(b, s) for b, s, _ in ends])
            else:
                self._lf.state, self._lf.inline = self._meet_inline(
                    join_blk,
                    [(b, s, check.not_none(c)) for b, s, c in ends],
                )
            return True
        except (NotInlinedError, HirUnsupportedError):
            return rollback()

    def _meet_inline(
            self,
            block: Block,
            ends: ta.Sequence[tuple[Block, State, Inline]],
    ) -> tuple[State, Inline]:
        _, first_s, first_c = ends[0]
        st = State(
            [],
            [],
            {k: v for k, v in first_s.ints.items() if all(s.ints.get(k) is v for _, s, _ in ends)},
            {k: v for k, v in first_s.floats.items() if all(s.floats.get(k) is v for _, s, _ in ends)},
            {k: v for k, v in first_s.types.items() if all(s.types.get(k) == v for _, s, _ in ends)},
            {},
            {k: v for k, v in first_s.poly_types.items() if all(s.poly_types.get(k) == v for _, s, _ in ends)},
        )
        ctx = self._copy_inline(first_c)
        ctx.owned_locals = set()
        ctx.maybe_unbound = set()
        ctx.deferred = []
        ctx.done = any(c.done for _, _, c in ends)
        ctx.ran_python = any(c.ran_python for _, _, c in ends)
        ctx.callouts = max(c.callouts for _, _, c in ends)
        ctx.loop_callouts = max(c.loop_callouts for _, _, c in ends)
        ctx.monomorphized = any(c.monomorphized for _, _, c in ends)

        max_def = max(len(c.deferred) for _, _, c in ends)
        for j in range(max_def):
            vals = [c.deferred[j] if j < len(c.deferred) else None for _, _, c in ends]
            if vals[0] is not None and all(v is vals[0] for v in vals):
                ctx.deferred.append(vals[0])
            else:
                phi = ta.cast(Phi, self._lf.graph.add(self._lf.arena.alloc(Phi, rep=Rep.REF)))
                phi.incoming = [
                    v if v is not None else self._lf.emit_at(self._lf.arena.alloc(Null), block=blk)
                    for (blk, _, _), v in zip(ends, vals)
                ]
                block.phis.append(phi)
                ctx.deferred.append(phi)

        for index in range(len(first_s.locals)):
            lvs = [s.locals[index] for _, s, _ in ends]
            owns = [index in c.owned_locals for _, _, c in ends]
            unbs = [lv is UNBOUND or index in c.maybe_unbound for (_, _, c), lv in zip(ends, lvs)]
            if all(lv is lvs[0] for lv in lvs) and all(o == owns[0] for o in owns) and all(u == unbs[0] for u in unbs):
                st.locals.append(lvs[0])
                if owns[0]:
                    ctx.owned_locals.add(index)
                if unbs[0] and lvs[0] is not UNBOUND:
                    ctx.maybe_unbound.add(index)
                continue

            if not any(unbs) and not any(owns) and all(isinstance(lv, Value) for lv in lvs):
                reps = {ta.cast(Value, lv).rep for lv in lvs}
                if len(reps) == 1 and next(iter(reps)) is not Rep.REF:
                    phi = ta.cast(Phi, self._lf.graph.add(self._lf.arena.alloc(Phi, rep=next(iter(reps)))))
                    phi.incoming = [ta.cast(Value, lv) for lv in lvs]
                    block.phis.append(phi)
                    st.locals.append(phi)
                    continue

            phi = ta.cast(Phi, self._lf.graph.add(self._lf.arena.alloc(Phi, rep=Rep.REF)))
            incoming: list[Value] = []
            for blk, s, c in ends:
                cur = s.locals[index]
                if cur is UNBOUND:
                    incoming.append(self._lf.emit_at(self._lf.arena.alloc(Null), block=blk))

                elif index in c.owned_locals:
                    incoming.append(ta.cast(Value, cur))

                else:
                    incoming.append(self._lf.owned(Entry(ta.cast(Value, cur), owned=False), block=blk, state=s))

            phi.incoming = incoming
            block.phis.append(phi)
            st.locals.append(phi)
            ctx.owned_locals.add(index)
            if any(unbs):
                ctx.maybe_unbound.add(index)

        for depth in range(len(first_s.stack)):
            entries = [s.stack[depth] for _, s, _ in ends]
            head = entries[0]
            if all(e.value is head.value and e.owned == head.owned and e.local == head.local for e in entries):
                st.stack.append(dc.replace(head))
                continue

            if (
                    isinstance(head.value, Const) and
                    all(
                        isinstance(e.value, Const) and
                        e.value.obj is head.value.obj and
                        e.local is None
                        for e in entries
                    )
            ):
                st.stack.append(Entry(self._lf.emit_at(self._lf.arena.alloc(
                    Const, obj=head.value.obj, type=head.value.type,
                ), block=block)))
                continue

            if isinstance(head.value, Null) and all(isinstance(e.value, Null) and e.local is None for e in entries):
                st.stack.append(Entry(self._lf.emit_at(self._lf.arena.alloc(Null), block=block)))
                continue

            reps = {e.value.rep for e in entries}
            phi = ta.cast(Phi, self._lf.graph.add(self._lf.arena.alloc(Phi, rep=Rep.REF)))
            if len(reps) == 1 and head.value.rep is not Rep.REF and all(e.local is None for e in entries):
                phi.rep = head.value.rep
                phi.incoming = [e.value for e in entries]
                st.stack.append(Entry(phi))
            else:
                phi.incoming = [self._lf.owned(e, block=blk, state=s) for (blk, s, _), e in zip(ends, entries)]
                st.stack.append(Entry(phi, owned=True))

            kinds = {v.type for v in phi.incoming}
            if len(kinds) == 1:
                phi.type = next(iter(kinds))
            block.phis.append(phi)

        for blk, _, _ in ends:
            blk.term = self._lf.arena.alloc(Jump, target=block)
            block.preds.append(blk)

        return st, ctx

    def splice(
            self,
            instr: DecodedInstr,
            func: types.FunctionType,
            nparams: int,
            window: int,
            *,
            swap_pair: bool = False,
            rotate_setitem: bool = False,
            discard_result: bool = False,
            guard_self: tuple[Value, type, int] | None = None,
            guard_other: tuple[type, int] | None = None,
            guard_prop: tuple[object, int, int, int, object] | None = None,
            guard_is: tuple[Value, object] | None = None,
            forbid_not_implemented: bool = False,
            require_nonneg_int: bool = False,
    ) -> bool:
        return self._lf.call_splice_function(
            instr,
            func,
            nparams,
            window,
            swap_pair=swap_pair,
            rotate_setitem=rotate_setitem,
            discard_result=discard_result,
            guard_self=guard_self,
            guard_other=guard_other,
            guard_prop=guard_prop,
            guard_is=guard_is,
            forbid_not_implemented=forbid_not_implemented,
            require_nonneg_int=require_nonneg_int,
        )

    def _get_callee_plans(
            self,
            code: types.CodeType,
            profile: Profile,
            decoded: DecodedCode,
    ) -> tuple[CallPlans, ta.Sequence[object]]:
        if self._lf.plan_callee is None:
            return NO_CALL_PLANS, ()
        cached = self._lf.callee_plans.get(code)
        if cached is None:
            cached = self._lf.callee_plans[code] = self._lf.plan_callee(code, profile, decoded)
        return cached

    def splice_function(
            self,
            instr: DecodedInstr,
            func: types.FunctionType,
            nparams: int,
            window: int,
            *,
            kwnames: tuple[object, ...] = (),
            explicit_args: tuple[Value, ...] | None = None,
            bound_self: object = _NO_BOUND_SELF,
            bound_self_val: Value | None = None,
            ctor_inst: Value | None = None,
            extra_drop: Value | None = None,
            swap_pair: bool = False,
            rotate_setitem: bool = False,
            discard_result: bool = False,
            guard_self: tuple[Value, type, int] | None = None,
            guard_other: tuple[type, int] | None = None,
            guard_prop: tuple[object, int, int, int, object] | None = None,
            guard_is: tuple[Value, object] | None = None,
            forbid_not_implemented: bool = False,
            require_nonneg_int: bool = False,
            varargs_tuple: Value | None = None,
    ) -> bool:
        """
        The body of `func` in place of `instr`, which takes the top `window` entries of the stack - the last
        `nparams` of them (before `kwnames` for `CALL_KW`, or `explicit_args` for `CALL_FUNCTION_EX`) the function's
        arguments - and leaves the function's result. Supports positional, keyword, default, kwonly, `*args`, and
        empty `**kwargs` binding with virtual `*args`/`**kwargs` elision.
        """

        st = self._lf.state
        code = func.__code__
        depth = self._lf.inline.depth + 1 if self._lf.inline is not None else 1
        version = _rt.code_version(code)
        await_end: DecodedInstr | None = (
            self._lf.await_end
            if self._lf.inline is None and instr.opinfo.name in ('CALL', 'CALL_KW') else
            None
        )
        is_await_coro = False
        if depth > _MAX_INLINE_DEPTH_VIRTUAL or not version:
            return False

        # Detect PEA-virtualizable arguments at this call site BEFORE sizing/depth gating so calls that would
        # otherwise force a fresh object/container to escape receive PEA-aware priority and depth allowance.
        virtual_arg_roots: set[Value] = set()
        if ctor_inst is not None:
            virtual_arg_roots.add(ctor_inst)

        if bound_self_val is not None and _is_virtual_arg(bound_self_val):
            virtual_arg_roots.add(bound_self_val)

        if varargs_tuple is not None and _is_virtual_arg(varargs_tuple):
            virtual_arg_roots.add(varargs_tuple)

        if explicit_args is not None:
            for ea in explicit_args:
                if _is_virtual_arg(ea):
                    virtual_arg_roots.add(ea)
        else:
            has_bound_pre = bound_self_val is not None or bound_self is not _NO_BOUND_SELF
            args_end_pre = len(st.stack) - (1 if kwnames else 0)
            n_stack_args_pre = nparams - (1 if has_bound_pre else 0)
            for at in range(max(0, args_end_pre - n_stack_args_pre), args_end_pre):
                sv = st.stack[at].value
                if _is_virtual_arg(sv):
                    virtual_arg_roots.add(sv)

        has_virtual_arg = bool(virtual_arg_roots)
        if depth > _MAX_INLINE_DEPTH and not has_virtual_arg:
            return False

        if not self.plain(code):
            if await_end is not None and self._is_plain_coro(code) and ctor_inst is None and not discard_result:
                is_await_coro = True
            else:
                return False

        argcount = code.co_argcount
        posonly = code.co_posonlyargcount
        kwonly = code.co_kwonlyargcount
        has_varargs = bool(code.co_flags & _CO_VARARGS)
        has_varkw = bool(code.co_flags & _CO_VARKEYWORDS)
        nkw = len(kwnames)
        if nkw > nparams or any(type(k) is not str for k in kwnames) or len(set(kwnames)) != nkw:
            return False
        npos = nparams - nkw
        if npos > argcount and not has_varargs:
            return False
        if has_varargs and npos - argcount > 8:
            return False
        if varargs_tuple is not None:
            if not has_varargs or has_varkw or nkw or npos != argcount:
                return False
            vt_known = self._lf.known_type(varargs_tuple)
            if vt_known not in (tuple, list, None):
                return False
            if vt_known is list and self._lf.inline is not None:
                return False
            if vt_known is None and not _rt.type_version(tuple):
                return False

        # Pre-validate positional, keyword, default, and kwdefault binding before touching the graph.
        func_defaults = func.__defaults__
        defaults = func_defaults or ()
        func_kwdefaults = func.__kwdefaults__
        kw_slots: list[tuple[int, int]] = []
        varkw_pairs: list[tuple[str, int]] = []
        param_names = code_varnames(code)
        filled = [False] * (argcount + kwonly)
        for i in range(min(npos, argcount)):
            filled[i] = True

        for j_kw, k_obj in enumerate(kwnames):
            k_name = ta.cast(str, k_obj)
            idx = -1
            for cand in range(posonly, argcount + kwonly):
                if param_names[cand] == k_name:
                    idx = cand
                    break

            if idx < 0:
                if has_varkw and len(varkw_pairs) < 8:
                    varkw_pairs.append((k_name, j_kw))
                    continue
                return False  # (unknown/posonly kwarg: runtime handles)
            if filled[idx]:
                return False  # (duplicate kwarg: runtime handles)
            filled[idx] = True
            kw_slots.append((idx, j_kw))

        if varkw_pairs and is_await_coro:
            return False

        first_default = argcount - len(defaults)
        pos_defaults: list[tuple[int, object]] = []
        for i in range(argcount):
            if not filled[i]:
                if i < first_default:
                    return False
                pos_defaults.append((i, defaults[i - first_default]))

        kw_defaults: list[tuple[int, str, object]] = []
        for i in range(argcount, argcount + kwonly):
            if not filled[i]:
                pname = param_names[i]
                if (
                        type(func_kwdefaults) is not dict or
                        pname not in func_kwdefaults or
                        not _rt.global_watch_available() or
                        not _is_immortal(pname)
                ):
                    return False

                kw_val = func_kwdefaults[pname]
                if type(kw_val) is types.LazyImportType:
                    return False
                kw_defaults.append((i, pname, kw_val))

        try:
            decoded = decode(code, refuse_instrumented=True)
        except UnsupportedError:
            return False

        if is_await_coro:
            if any(i.opinfo.name == 'YIELD_VALUE' for i in decoded.instrs):
                return False
            by_lbl_c = {b.label: b for b in decoded.blocks}
            entry_c = by_lbl_c[decoded.entry_label]
            if (
                    len(entry_c.instrs) != 1 or
                    entry_c.instrs[0].opinfo.name != 'RETURN_GENERATOR' or
                    len(entry_c.successors) != 1
            ):
                return False

            body_lbl = entry_c.successors[0]
            body_blk = by_lbl_c[body_lbl]
            if not body_blk.instrs or body_blk.instrs[0].opinfo.name != 'POP_TOP' or len(body_blk.instrs) < 2:
                return False
            # Skip `RETURN_GENERATOR` and the initial `POP_TOP` (which only pops `send(None)`'s None).
            trimmed = dc.replace(body_blk, instrs=body_blk.instrs[1:], entry_depth=0)
            decoded = dc.replace(
                decoded,
                entry_label=body_lbl,
                blocks=tuple(trimmed if b.label == body_lbl else b for b in decoded.blocks if b.label != entry_c.label),
            )

        if ctor_inst is not None and not _returns_only_none(decoded, code):
            return False

        if kwonly or has_varargs or has_varkw:
            max_instrs = _MAX_INLINE_INSTRS_WRAPPER
        elif has_virtual_arg:
            max_instrs = _MAX_INLINE_INSTRS_VIRTUAL
        else:
            max_instrs = _MAX_INLINE_INSTRS

        order = self._body_of(decoded, handlers=True, max_instrs=max_instrs)
        if order is None:
            return False

        if (
                self._lf.inline is None and
                not self._lf.cur.loop and
                any(b.instrs[-1].opinfo.control == 'for_iter' for b in order) and
                any(i.opinfo.name == 'BINARY_SLICE' for b in order for i in b.instrs)
        ):
            return False

        by_lbl_ord = {b.label: b for b in decoded.blocks}
        live_instrs = sum(len(b.instrs) for b in order if not self._only_raises(by_lbl_ord, b))
        if depth > _MAX_INLINE_DEPTH and live_instrs > _VIRTUAL_ARG_EXTRA_DEPTH_INSTRS:
            return False

        # everything below is undone if the body turns out not to be one to splice
        outer = (
            self._lf.state,
            self._lf.code,
            self._lf.profile,
            self._lf.inline,
            self._lf.at,
            self._lf.ordered,
            self._lf.decoded,
            self._lf.calls,
        )
        outer_big_ints = self._lf.big_ints
        outer_callee_despec = self._lf.callee_despecialized
        outer_callee_md = self._lf.callee_managed_dict
        outer_inline = self._lf.inline
        start = self._lf.cur
        mark, pins, blocks_mark = len(start.ops), len(self._lf.graph.pins), len(self._lf.graph.blocks)
        taken_mark = set(self._lf.taken)
        caller = st.copy()
        self._lf.state = caller
        exits: list[_Exit] = []
        callee_kept: ta.Sequence[object] = ()
        cfg_loop_callouts = 0
        cfg_mono = False
        unprofiled_callee = False
        try:
            # the arguments, as values: a borrow of a pending local as its object
            arg_vals: list[Value] = []
            has_bound = bound_self_val is not None or bound_self is not _NO_BOUND_SELF
            if bound_self_val is not None:
                arg_vals.append(bound_self_val)

            elif bound_self is not _NO_BOUND_SELF:
                self._lf.graph.pins.append(bound_self)
                arg_vals.append(self._lf.emit_at(self._lf.arena.alloc(
                    Const, obj=bound_self, type=fixed_type(bound_self),
                )))

            if explicit_args is not None:
                arg_vals.extend(explicit_args)
            else:
                args_end = len(caller.stack) - (1 if kwnames else 0)
                n_stack_args = nparams - (1 if has_bound else 0)
                for at in range(args_end - n_stack_args, args_end):
                    entry = caller.stack[at]
                    if entry.local is not None and entry.value.rep not in NUMBERS:
                        caller.stack[at] = entry = self._lf.boxed(entry)
                    arg_vals.append(entry.value)

                if swap_pair and len(arg_vals) == 2:
                    arg_vals[0], arg_vals[1] = arg_vals[1], arg_vals[0]

                elif rotate_setitem and len(arg_vals) == 3:
                    arg_vals[0], arg_vals[1], arg_vals[2] = arg_vals[1], arg_vals[2], arg_vals[0]

            call_state = self._lf.frame_state(instr)
            if ctor_inst is not None:
                call_state = dc.replace(call_state, drops=(*call_state.drops, ctor_inst))
            if extra_drop is not None:
                call_state = dc.replace(call_state, drops=(*call_state.drops, extra_drop))
            if guard_self is not None:
                self._lf.guard_type(guard_self[0], guard_self[1], guard_self[2], call_state)
            if guard_is is not None:
                self._lf.emit_at(self._lf.arena.alloc(GuardIs, args=[guard_is[0]], obj=guard_is[1], state=call_state))
                self._lf.graph.pins.append(guard_is[1])
            if guard_other is not None and len(arg_vals) >= 2 and arg_vals[1].rep is Rep.REF:
                self._lf.guard_type(arg_vals[1], guard_other[0], guard_other[1], call_state)
            if varargs_tuple is not None and self._lf.known_type(varargs_tuple) is None:
                self._lf.guard_type(varargs_tuple, tuple, _rt.type_version(tuple), call_state)

            if guard_prop is not None:
                p_obj, p_ver, fget_off, fget_valid, p_getter = guard_prop
                held = self._lf.emit_at(self._lf.arena.alloc(Const, obj=p_obj))
                self._lf.guard_type(held, type(p_obj), p_ver, call_state)
                fget_val = self._lf.emit_at(self._lf.arena.alloc(
                    LoadField,
                    args=[held],
                    offset=fget_off,
                    valid_offset=fget_valid,
                    state=call_state,
                ))
                self._lf.emit_at(self._lf.arena.alloc(
                    GuardIs,
                    args=[fget_val],
                    obj=p_getter,
                    state=dc.replace(call_state, drops=(*call_state.drops, fget_val)),
                ))
                self._lf.emit_at(self._lf.arena.alloc(Close, args=[fget_val]))
                self._lf.graph.pins.append(p_obj)

            self._lf.emit_at(self._lf.arena.alloc(
                GuardFunction,
                func=func,
                version=version,
                code=code,
                defaults=func_defaults,
                kwdefaults=func_kwdefaults,
                state=call_state,
                # (a session with no hook: compiled functions are given this runtime's vectorcall)
                own=_rt.entry_mode() == 'vectorcall'))
            if func_defaults is not None:
                self._lf.graph.pins.append(func_defaults)  # (compared by address: it must not be another's)
            if func_kwdefaults is not None:
                self._lf.graph.pins.append(func_kwdefaults)

            params: list[Local] = [UNBOUND] * (argcount + kwonly)
            for i in range(min(npos, argcount)):
                params[i] = arg_vals[i]
            for slot, j_kw in kw_slots:
                params[slot] = arg_vals[npos + j_kw]

            for i, default in pos_defaults:
                params[i] = self._lf.emit_at(self._lf.arena.alloc(Const, obj=default, type=fixed_type(default)))
                self._lf.graph.pins.append(default)

            if kw_defaults:
                kw_dict = check.not_none(func_kwdefaults)
                for i, pname, kw_val in kw_defaults:
                    self._lf.emit_at(self._lf.arena.alloc(
                        GuardGlobal,
                        global_name=pname,
                        obj=kw_val,
                        globals=kw_dict,
                        builtins=kw_dict,
                        own=False,
                        state=call_state,
                    ))
                    params[i] = self._lf.emit_at(self._lf.arena.alloc(Const, obj=kw_val, type=fixed_type(kw_val)))
                    self._lf.graph.pins.append(kw_val)

            va_from_list = varargs_tuple is not None and self._lf.known_type(varargs_tuple) is list
            va_slot = -1
            if has_varargs:
                if varargs_tuple is not None:
                    va_slot = len(params)
                    params.append(varargs_tuple)
                else:
                    extra = arg_vals[argcount:npos]
                    # Never nest a VirtualTuple/VirtualEmptyDict inside another VirtualTuple.
                    clean_extra = [
                        self._lf.boxed(Entry(v, owned=False)).value
                        if isinstance(v, (VirtualTuple, VirtualEmptyDict)) else v
                        for v in extra
                    ]
                    params.append(self._lf.emit_at(self._lf.arena.alloc(VirtualTuple, args=clean_extra)))

            varkw_slot = -1
            if has_varkw:
                varkw_slot = len(params)
                if not varkw_pairs:
                    params.append(self._lf.emit_at(self._lf.arena.alloc(VirtualEmptyDict)))
                else:
                    params.append(UNBOUND)  # populated inside spliced entry block with owned `BuildDict`

            total_params = len(params)
            if outer_inline is None:
                ctx = Inline(call_state, total_params, depth, func, window=window, ctor_inst=ctor_inst)
                # (the engine's say of this site - docs/81: its ways out are not counted any more)
                ctx.quiet = instr.offset in self._lf.spliced.quiet
                ctx.counting = self._lf.is_counted_splice(instr.offset)
                if is_await_coro:
                    # Direct-await coroutine splices never push a CPython CalleeFrame (a CO_COROUTINE frame cannot be
                    # resumed on the normal eval stack without returning an un-awaited coroutine object): any guard
                    # failure/exception must leave cleanly at `call_state` (before GET_AWAITABLE/SEND) with zero side
                    # effects so CPython creates and awaits the real coroutine object (preserving PEP 479 too).
                    ctx.resumed = None
                else:
                    # (the block the caller goes on at when the interpreter has finished the callee: reached, as the
                    # graph has it, by a branch never taken - the ways there are the body's ways out, which are no
                    # edges of the graph)
                    resumed = self._lf.graph.new_block('resumed')
                    first = self._lf.graph.new_block('spliced')
                    for made in (resumed, first):
                        made.preds = [start]
                        made.loop = start.loop

                    start.term = self._lf.arena.alloc(
                        Branch,
                        cond=self._lf.emit_at(self._lf.arena.alloc(ConstBool, value=True)),
                        then=first,
                        orelse=resumed,
                    )
                    self._lf.cur = first
                    ctx.resumed = resumed
                    if va_from_list and varargs_tuple is not None:
                        va_tup = self._lf.emit_at(self._lf.arena.alloc(
                            ListToTuple, args=[varargs_tuple], state=call_state,
                        ))
                        params[va_slot] = va_tup
                        ctx.owned_locals.add(va_slot)
            else:
                parent_cal = check.not_none(call_state.callee)
                parent_frame = dc.replace(
                    parent_cal,
                    stack=parent_cal.stack[:len(parent_cal.stack) - window],
                    next_offset=self._lf.after(instr).resume_offset,
                    push_null=instr.opinfo.name == 'LOAD_ATTR' and bool(instr.oparg & 1),
                    discard_result=discard_result,
                )
                ctx = Inline(
                    dc.replace(call_state, callee=None),
                    total_params,
                    depth,
                    func,
                    in_loop=outer_inline.in_loop,
                    resumed=outer_inline.resumed,
                    done=parent_frame.done,
                    window=window,
                    quiet=outer_inline.quiet,
                    counting=outer_inline.counting,
                    parent_frame=parent_frame,
                    ctor_inst=ctor_inst,
                )

            if varkw_pairs and varkw_slot >= 0:
                vk_args: list[Value] = []
                vk_owned: list[bool] = []
                for k_name, j_kw in varkw_pairs:
                    k_const = self._lf.emit_at(self._lf.arena.alloc(Const, obj=k_name, type=str))
                    v_entry = self._lf.boxed(Entry(arg_vals[npos + j_kw], owned=False))
                    vk_args.append(k_const)
                    vk_args.append(v_entry.value)
                    vk_owned.append(False)
                    vk_owned.append(v_entry.owned)
                bd_kw = self._lf.emit_at(self._lf.arena.alloc(
                    BuildDict, args=vk_args, owned=tuple(vk_owned),
                ))
                params[varkw_slot] = bd_kw
                ctx.owned_locals.add(varkw_slot)
                self._lf.fresh_varkw_dicts.add(bd_kw)

            inner = State(
                [],
                params + [UNBOUND] * (code.co_nlocals - total_params),
                dict(caller.ints),
                dict(caller.floats),
                dict(caller.types),
            )
            if (
                varkw_pairs and
                varkw_slot >= 0 and
                isinstance(vk_v := params[varkw_slot], Value) and
                (dver := _rt.type_version(dict))
            ):
                inner.types[vk_v] = TypeFact(dict, dver)
            if va_slot >= 0 and isinstance(va_v := params[va_slot], Value) and (tver := _rt.type_version(tuple)):
                inner.types[va_v] = TypeFact(tuple, tver)
            profile = self._lf.profiles(code) if self._lf.profiles is not None else None
            unprofiled_callee = profile is None and self._lf.profiles is not None
            if profile is None:
                callee_calls = NO_CALL_PLANS
            else:
                callee_calls, callee_kept = self._get_callee_plans(code, profile, decoded)

            self._lf.state, self._lf.code, self._lf.inline = inner, code, ctx
            self._lf.profile = profile if profile is not None else EmptyProfile()
            self._lf.big_ints = profile.big_int_sites() if profile is not None else frozenset()
            self._lf.callee_despecialized = profile.despecialized_sites() if profile is not None else frozenset()
            self._lf.callee_managed_dict = profile.managed_dict_sites() if profile is not None else frozenset()
            self._lf.calls = CallRules(self._lf, callee_calls)
            self._lf.ordered = sorted(decoded.instrs, key=lambda i: i.offset)
            self._lf.at = {i.offset: n for n, i in enumerate(self._lf.ordered)}
            self._lf.decoded = decoded
            body_cur = self._lf.cur
            body_ops_mark = len(body_cur.ops)
            body_blocks_mark = len(self._lf.graph.blocks)
            only_raises_blks: set[Block] = set()
            cfg_loop_callouts, cfg_mono = self._splice_cfg(
                order, exits, outer_in_loop=ctx.in_loop, only_raises_blks=only_raises_blks,
            )
            if not exits:
                raise NotInlinedError('no way through it returns')

            if forbid_not_implemented:
                if any(w.held.ran_python for w in exits) or any(
                        isinstance(b.term, Leave) and b.term.state is not None and
                        b.term.state.callee is not None and b.term.state.callee.done
                        for b in self._lf.graph.blocks[blocks_mark:]
                ):
                    raise NotInlinedError('dunder binop ran python / done leave')

                require_bool = instr.opinfo.name == 'COMPARE_OP' and bool(instr.oparg & 16)
                for way in exits:
                    val = way.result.value
                    if val.rep is Rep.BOOL:
                        continue
                    if require_bool:
                        if isinstance(val, Const) and type(val.obj) is bool:
                            continue
                        vtype_b = val.type
                        if vtype_b is None:
                            tf_b = way.state.types.get(val)
                            if tf_b is not None:
                                vtype_b = tf_b.cls
                        if vtype_b is not bool:
                            raise NotInlinedError('dunder compare may return non-bool')
                        continue
                    if val.rep in (Rep.INT, Rep.FLOAT):
                        continue
                    if isinstance(val, Const) and val.obj is not NotImplemented:
                        continue
                    vtype = val.type
                    if vtype is None:
                        tf = way.state.types.get(val)
                        if tf is not None:
                            vtype = tf.cls

                    if vtype is None or vtype is type(NotImplemented):
                        raise NotInlinedError('dunder binop may return NotImplemented')

            if require_nonneg_int:
                has_side_effect = (
                    any(w.held.ran_python or w.held.done for w in exits) or
                    any(
                        isinstance(b.term, Leave) and b.term.state is not None and
                        b.term.state.callee is not None and b.term.state.callee.done
                        for b in self._lf.graph.blocks[blocks_mark:]
                    )
                )
                saved_cur = self._lf.cur
                try:
                    for wi, way in enumerate(exits):
                        val = way.result.value
                        if isinstance(val, Length):
                            continue
                        if isinstance(val, ConstInt):
                            if val.value < 0:
                                raise NotInlinedError('dunder __len__ returns negative int')
                            continue
                        if isinstance(val, Const):
                            if type(val.obj) is int and 0 <= val.obj < (1 << 59) and not way.result.owned:
                                self._lf.cur = way.block
                                ci = self._lf.emit_at(self._lf.arena.alloc(ConstInt, value=val.obj))
                                exits[wi] = _Exit(way.block, way.state, way.held, Entry(ci))
                                continue
                            raise NotInlinedError('dunder __len__ returns invalid const')
                        if has_side_effect:
                            raise NotInlinedError('side-effecting __len__ needs nonneg check')
                        way_leftovers = tuple(
                            v
                            for v in (
                                *way.held.deferred,
                                *(way.state.locals[i] for i in sorted(way.held.owned_locals)),
                            )
                            if isinstance(v, Value) and v.rep is Rep.REF
                        )
                        self._lf.cur = way.block
                        if val.rep is Rep.REF:
                            pre_drops = (
                                *call_state.drops,
                                *way_leftovers,
                                *((val,) if way.result.owned else ()),
                            )
                            unboxed = self._lf.emit_at(self._lf.arena.alloc(
                                UnboxInt,
                                args=[val],
                                state=dc.replace(call_state, drops=pre_drops),
                            ))
                            if way.result.owned:
                                self._lf.emit_at(self._lf.arena.alloc(Close, args=[val]))
                            int_val: Value = unboxed
                        elif val.rep is Rep.INT:
                            int_val = val
                        else:
                            raise NotInlinedError('dunder __len__ returns non-int')

                        zero = self._lf.emit_at(self._lf.arena.alloc(ConstInt, value=0))
                        is_neg = self._lf.emit_at(self._lf.arena.alloc(IntCompare, cond='lt', args=[int_val, zero]))
                        bail_blk = self._lf.graph.new_block('len_neg')
                        ok_blk = self._lf.graph.new_block('len_ok')
                        bail_blk.preds = [way.block]
                        ok_blk.preds = [way.block]
                        bail_blk.loop = ok_blk.loop = way.block.loop
                        bail_blk.term = self._lf.arena.alloc(
                            Leave,
                            state=dc.replace(call_state, drops=(*call_state.drops, *way_leftovers)),
                        )
                        way.block.term = self._lf.arena.alloc(
                            Branch,
                            cond=is_neg,
                            then=bail_blk,
                            orelse=ok_blk,
                        )
                        exits[wi] = _Exit(ok_blk, way.state, way.held, Entry(int_val))
                finally:
                    self._lf.cur = saved_cur

            if unprofiled_callee:
                # Callee has not profiled yet: if lifting with `EmptyProfile` left any speculative Leave trap,
                # unspecialized loop, or generic op that a profile could specialize (`Leaf`/`Generic`/`Compare` of a
                # speculated opcode, or an unspecialized `Call`), abort the splice and hold back so the real call stays
                # alive to profile and optimize the callee (which then wakes this caller). Conversely, if the body is
                # already completely typed/folded, keep the splice without incrementing `held_back` — a caller must
                # never both inline a callee away and wait on `_waiting[callee]` for it to run.
                spliced_blocks = self._lf.graph.blocks[body_blocks_mark:]
                if any(
                    (
                        isinstance(term, Leave) and
                        term.state is not None and
                        term.state.callee is not None and
                        term.state.callee.instr.opinfo.name in _SPECULATED
                    ) or
                    (isinstance(term, ForIter) and not term.kind)
                    for term in (b.term for b in itertools.chain((body_cur,), spliced_blocks))
                ) or any(
                    (isinstance(op, (Leaf, Generic)) and op.instr.opinfo.name in _SPECULATED) or
                    isinstance(op, (Compare, PolyEq)) or
                    (type(op) is Call and not op.vectorcall)
                    for op in itertools.chain(
                        body_cur.ops[body_ops_mark:],
                        *(b.ops for b in spliced_blocks),
                    )
                ):
                    raise NotInlinedError('unprofiled callee needs profile')

            spliced_all_ops = [
                op
                for b in self._lf.graph.blocks[blocks_mark:]
                for op in b.ops
            ]
            lifted_ops = len(spliced_all_ops)
            eff_ops = sum(
                1
                for op in spliced_all_ops
                if not isinstance(op, _BOOKKEEPING_INLINE_OPS)
            )

            virt_aliases: set[Value] = set()
            pea_eff_ops = eff_ops
            if has_virtual_arg:
                virt_aliases = set(virtual_arg_roots)
                for op in spliced_all_ops:
                    if isinstance(op, _ops.Dup) and op.args[0] in virt_aliases:
                        virt_aliases.add(op)

                pea_eff_ops = sum(
                    1
                    for op in spliced_all_ops
                    if (
                        not isinstance(op, _BOOKKEEPING_INLINE_OPS) and
                        not (
                            isinstance(op, _PEA_ELIDABLE_OPS) and
                            (
                                (isinstance(op, _ops.Contains) and len(op.args) >= 2 and op.args[1] in virt_aliases) or
                                (not isinstance(op, _ops.Contains) and bool(op.args) and op.args[0] in virt_aliases)
                            )
                        )
                    )
                )

            soft_lifted_cap = _MAX_INLINE_LIFTED_OPS_VIRTUAL if has_virtual_arg else _MAX_INLINE_LIFTED_OPS
            soft_ops_val = pea_eff_ops if has_virtual_arg else lifted_ops
            if live_instrs > _MAX_INLINE_SOFT_INSTRS and soft_ops_val > soft_lifted_cap:
                raise NotInlinedError('body too large after folding')

            if outer_inline is None:
                budget = _MAX_TOTAL_SPLICED_OPS_LOOP if self._lf.cur.loop else _MAX_TOTAL_SPLICED_OPS_STRAIGHT
                if has_virtual_arg and pea_eff_ops <= _VIRTUAL_ARG_BUDGET_MAX_EFF_OPS:
                    budget += (
                        _VIRTUAL_ARG_BUDGET_BONUS_LOOP
                        if self._lf.cur.loop
                        else _VIRTUAL_ARG_BUDGET_BONUS_STRAIGHT
                    )

                if (
                        self._spliced_ops >= budget and
                        live_instrs > _TINY_INLINE_INSTRS and
                        lifted_ops > _TINY_INLINE_LIFTED_OPS and
                        eff_ops > _TINY_INLINE_EFF_OPS
                ):
                    raise NotInlinedError('caller splice budget exceeded')

                max_uncond, max_mono, max_cond, max_loop, max_varargs = self._lf.inlining_limits()
                if is_await_coro and any(w.held.ran_python or w.held.done or w.held.callouts > 0 for w in exits):
                    raise NotInlinedError('await coro not pure')
                if self._lf.observed and any(w.held.ran_python for w in exits):
                    raise NotInlinedError('observed')
                if cfg_loop_callouts > max_loop:
                    raise NotInlinedError('loop call-outs')
                max_co = max(w.held.callouts for w in exits)
                if max_co > 0:
                    any_mono = cfg_mono or any(w.held.monomorphized for w in exits)
                    varargs_wrapper = (has_varargs or has_varkw) and lifted_ops <= max_varargs
                    if all(w.held.callouts > 0 for w in exits):
                        # Don't pay paal_hir_push_callee for a 1-callout wrapper whose call-out stayed an
                        # unspecialized generic `Call` (e.g. `PartTransform.__call__` -> `self._transform(part)`).
                        has_unspec_call = any(
                            type(op) is Call and not op.vectorcall
                            for op in spliced_all_ops
                        )
                        mono_ok = any_mono and not has_unspec_call
                        fl_calls = [op for op in spliced_all_ops if isinstance(op, (CallKnown, CallBound))]
                        fl_wrapper = (
                            max_co == 1 and
                            lifted_ops <= 20 and
                            not has_unspec_call and
                            bool(fl_calls) and
                            all(self._lf.is_state_frameless(op.state_addr) for op in fl_calls)
                        )
                        callee_has_loop = any(isinstance(op, BackEdge) for op in spliced_all_ops)
                        pea_non_escaping_wrapper = (
                            has_virtual_arg and
                            not callee_has_loop and
                            max_co == 1 and
                            pea_eff_ops <= _VIRTUAL_ARG_CALLOUT_MAX_EFF_OPS and
                            not has_unspec_call and
                            not any(
                                isinstance(op, _ESCAPING_CALLOUT_OPS) and
                                any(a in virt_aliases for a in op.args)
                                for op in spliced_all_ops
                            )
                        )
                        limit = max(
                            max_uncond,
                            max_mono if mono_ok else 0,
                            1 if (varargs_wrapper or fl_wrapper or pea_non_escaping_wrapper) else 0,
                        )
                        if max_co > limit:
                            raise NotInlinedError('unconditional call-outs')

                    elif max_co > max_cond:
                        raise NotInlinedError('too many call-outs')

            else:
                _, _, max_cond, max_loop, _ = self._lf.inlining_limits()
                if cfg_loop_callouts > max_loop:
                    raise NotInlinedError('nested loop call-outs')
                if max(w.held.callouts for w in exits) > max_cond:
                    raise NotInlinedError('nested too many call-outs')

        except (NotInlinedError, HirUnsupportedError):
            if unprofiled_callee:
                self._lf.graph.held_back += 1  # (the callee has not run compiled yet: a later compile may splice it)
            self._lf.cur = start
            self._lf.null_done = None
            start.term = None
            del start.ops[mark:]
            del self._lf.graph.pins[pins:]
            self._lf.graph.truncate_blocks(blocks_mark)
            self._lf.taken = taken_mark
            (
                self._lf.state,
                self._lf.code,
                self._lf.profile,
                self._lf.inline,
                self._lf.at,
                self._lf.ordered,
                self._lf.decoded,
                self._lf.calls,
            ) = outer
            self._lf.big_ints = outer_big_ints
            self._lf.callee_despecialized = outer_callee_despec
            self._lf.callee_managed_dict = outer_callee_md
            return False

        if outer_inline is None:
            self._spliced_ops += lifted_ops

        (
            _,
            self._lf.code,
            self._lf.profile,
            self._lf.inline,
            self._lf.at,
            self._lf.ordered,
            self._lf.decoded,
            self._lf.calls,
        ) = outer
        self._lf.big_ints = outer_big_ints
        self._lf.callee_despecialized = outer_callee_despec
        self._lf.callee_managed_dict = outer_callee_md
        self._lf.graph.pins += [func, code, *callee_kept]
        resumed_at: Block | None = ctx.resumed if outer_inline is None else None
        if resumed_at is not None:
            self._try_drop_pure_leaf_resumed(
                resumed_at,
                live_instrs,
                eff_ops,
                decoded,
                exits,
                ctx,
                ctor_inst,
                only_raises_blks,
            )
        if resumed_at is not None and not self._resumes_at(resumed_at):
            # (nothing of the body can fail to go on: the block is not one, and the body simply follows)
            start.term = self._lf.arena.alloc(Jump, target=check.not_none(start.term).successors()[0])
            resumed_at = None

        if resumed_at is not None:
            self._lf.graph.spliced.add(instr.offset)  # (a leave counted at this instruction is a way out of the body)

        # each way out of the body, back in the caller: the call's operands gone, its result in their place
        ends: list[tuple[Block, State]] = []
        added_deferred: list[list[Value]] = []
        for way in exits:
            after = caller.copy()
            # (what the body learned of the caller's values holds after it; if Python ran, drop caller's type facts)
            after.ints.update(way.state.ints)
            after.floats.update(way.state.floats)
            if way.held.ran_python:
                after.clear_types()
                after.types.update(way.state.types)
            else:
                after.types.update(way.state.types)
                after.poly_types.update(way.state.poly_types)

            self._lf.cur, self._lf.state = way.block, after
            operands = after.stack[len(after.stack) - window:]
            del after.stack[len(after.stack) - window:]
            if discard_result:
                extra_ret = [way.result.value] if way.result.owned and way.result.value.rep is Rep.REF else []

            elif ctor_inst is not None:
                after.stack.append(Entry(ctor_inst, owned=True))
                extra_ret = [way.result.value] if way.result.owned and way.result.value.rep is Rep.REF else []

            elif is_await_coro:
                after.stack.append(Entry(self._lf.emit_at(self._lf.arena.alloc(
                    Const, obj=None, type=type(None),
                )), owned=False))
                after.stack.append(Entry(self._lf.emit_at(self._lf.arena.alloc(Null)), owned=False))
                after.stack.append(way.result)
                extra_ret = []

            else:
                after.stack.append(way.result)
                extra_ret = []

            leftovers = [
                *way.held.deferred,
                *(ta.cast(Value, way.state.locals[i]) for i in sorted(way.held.owned_locals)),
                *extra_ret,
                *([extra_drop] if extra_drop is not None else []),
            ]
            owned_ops = [*(e.value for e in operands if e.owned and e.value.rep is Rep.REF), *leftovers]
            if outer_inline is not None:
                mark_def = len(outer_inline.deferred)
                self._lf.release_at(instr, owned_ops)
                added_deferred.append(outer_inline.deferred[mark_def:])
                del outer_inline.deferred[mark_def:]
            else:
                self._lf.release_at(instr, owned_ops, then=await_end if is_await_coro else None)

            ends.append((self._lf.cur, self._lf.state))

        if resumed_at is not None:
            # ... and the way the interpreter finished the callee: its result, where the call's would be - Python
            # has run, as in any call
            after = caller.copy()
            self._lf.cur, self._lf.state = resumed_at, after
            operands = after.stack[len(after.stack) - window:]
            del after.stack[len(after.stack) - window:]
            after.clear_types()
            res_obs = self._lf.observed and not discard_result
            result = self._lf.emit_at(self._lf.arena.alloc(Resumed, depth=len(after.stack), observed=res_obs))
            if is_await_coro:
                after.stack.append(Entry(self._lf.emit_at(self._lf.arena.alloc(
                    Const, obj=None, type=type(None),
                )), owned=False))
                after.stack.append(Entry(self._lf.emit_at(self._lf.arena.alloc(Null)), owned=False))
                after.stack.append(Entry(result, owned=True))

            elif not discard_result:
                after.stack.append(Entry(result, owned=True))

            res_drops = [result] if discard_result else []
            then = check.not_none(await_end) if is_await_coro else self._lf.after(instr)
            self._lf.release_at(
                instr, [*res_drops, *(e.value for e in operands if e.owned and e.value.rep is Rep.REF)], then=then)
            if instr.opinfo.name in ('CALL', 'CALL_KW', 'CALL_FUNCTION_EX', 'BINARY_OP'):
                self._lf.emit_at(self._lf.arena.alloc(CheckBreaker, instr=instr, state=self._lf.frame_state(then)))
            self._lf.ran_python_at(then)

            # Where every other way out of the body leaves a machine number, this one's object is taken for one too
            # - a guard, with the interpreter going on past the call where it is not - so that the ways meet as
            # numbers: the body's own result is not made an object for the sake of the way seldom taken.
            if not discard_result:
                reps = {Rep.REF} if ctor_inst is not None else {way.result.value.rep for way in exits}
                rep = next(iter(reps)) if len(reps) == 1 else Rep.REF
                if rep is not Rep.REF:
                    st = self._lf.state
                    top = st.stack[-1]
                    state = self._lf.frame_state(then)
                    number: Value
                    if rep is Rep.INT:
                        number = self._lf.int_of(top, state)

                    elif rep is Rep.FLOAT:
                        number = self._lf.float_of(top, float, state)

                    else:
                        number = self._lf.emit_at(self._lf.arena.alloc(BoolOf, args=[top.value], state=state))

                    st.stack[-1] = Entry(number)
                    self._lf.release_number(top)

                elif ends and not is_await_coro and self._lf.speculates and not self._lf.observed:
                    exit_tfs: list[TypeFact | None] = []
                    for _, end_st in ends:
                        ev = end_st.stack[-1].value
                        tf = end_st.types.get(ev)
                        if tf is None and ev.type is not None and ev.type in IMMUTABLE_TYPES and \
                                ev.type is not type(None):
                            iv = _rt.type_version(ev.type)
                            if iv:
                                tf = TypeFact(ev.type, iv)
                        exit_tfs.append(tf)

                    head_tf = exit_tfs[0]
                    if (
                            head_tf is not None and
                            head_tf.version and
                            head_tf.cls is not type(None) and
                            all(t == head_tf for t in exit_tfs)
                    ):
                        self._lf.guard_type(result, head_tf.cls, head_tf.version, self._lf.frame_state(then))

            ends.append((self._lf.cur, self._lf.state))

        if len(ends) == 1:
            self._lf.cur, self._lf.state = ends[0]
            if outer_inline is not None:
                outer_inline.deferred.extend(added_deferred[0])
                outer_inline.done = outer_inline.done or exits[0].held.done
                outer_inline.ran_python = outer_inline.ran_python or exits[0].held.ran_python
                outer_inline.callouts += exits[0].held.callouts
                outer_inline.loop_callouts += max(
                    cfg_loop_callouts, exits[0].held.callouts if outer_inline.in_loop else 0)
                outer_inline.monomorphized = outer_inline.monomorphized or cfg_mono or exits[0].held.monomorphized
        else:
            self._lf.cur = self._lf.graph.new_block('after call')
            self._lf.cur.loop = start.loop
            if outer_inline is not None:
                max_def = max((len(a) for a in added_deferred), default=0)
                for j in range(max_def):
                    incoming = [
                        added[j] if j < len(added) else self._lf.emit_at(self._lf.arena.alloc(Null), block=end_blk)
                        for (end_blk, _), added in zip(ends, added_deferred)
                    ]
                    if all(v is incoming[0] for v in incoming):
                        outer_inline.deferred.append(incoming[0])
                    else:
                        phi = ta.cast(Phi, self._lf.graph.add(self._lf.arena.alloc(Phi, rep=Rep.REF)))
                        phi.incoming.extend(incoming)
                        self._lf.cur.phis.append(phi)
                        outer_inline.deferred.append(phi)

                outer_inline.done = outer_inline.done or any(w.held.done for w in exits)
                outer_inline.ran_python = outer_inline.ran_python or any(w.held.ran_python for w in exits)
                max_exit_co = max(w.held.callouts for w in exits)
                outer_inline.callouts += max_exit_co
                outer_inline.loop_callouts += max(
                    cfg_loop_callouts, max_exit_co if outer_inline.in_loop else 0)
                outer_inline.monomorphized = (
                    outer_inline.monomorphized or cfg_mono or any(w.held.monomorphized for w in exits))

            self._lf.state = self._lf.meet(self._lf.cur, ends)

        if is_await_coro:
            self._lf.await_done = True
        return True

    def _try_drop_pure_leaf_resumed(
            self,
            resumed_at: Block,
            live_instrs: int,
            eff_ops: int,
            decoded: DecodedCode,
            exits: ta.Sequence[_Exit],
            ctx: Inline,
            ctor_inst: Value | None,
            only_raises_blks: set[Block],
    ) -> None:
        """
        For tiny pure leaf/constructor splices (zero side effects, zero exception handlers, zero call-outs, zero
        loops/speculative cold branches), convert any pure guard/read/arith/fresh-alloc `op.state` and non-speculative
        `_only_raises` `Leave.state` from a `CalleeFrame` resume into a direct caller-side abort (`callee=None`,
        preserving `state.drops`). When all references to `resumed_at` are stripped, the caller omits the entire
        `Resumed` block, `CheckBreaker`, `ran_python_at` type-fact barrier, and join-block overhead.
        """

        if (
                (live_instrs > 96 and eff_ops > 64) or
                ctx.quiet or
                ctx.counting
        ):
            return

        if any(i.handler is not None for i in decoded.instrs):
            return

        if any(w.held.ran_python or w.held.callouts > 0 for w in exits):
            return

        local_allocs: set[Value] = set()
        if ctor_inst is not None:
            if not isinstance(ctor_inst, _ops.AllocInstance):
                return
            cls_c = ctor_inst.cls
            if cls_c.__weakrefoffset__ != 0 or any('__del__' in base.__dict__ for base in cls_c.__mro__):
                return
            local_allocs.add(ctor_inst)

        written_slots: set[tuple[Value, int]] = set()
        ext_mut_ops: set[_ops.Op] = set()
        to_strip_ops: list[_ops.Op] = []
        to_strip_leaves: list[Leave] = []
        blocks = self._lf.graph.blocks[resumed_at.number:]

        for b in blocks:
            for op in b.ops:
                if isinstance(op, BackEdge):
                    return

                if isinstance(op, _ops.AllocInstance):
                    cls_a = op.cls
                    if cls_a.__weakrefoffset__ != 0 or any('__del__' in base.__dict__ for base in cls_a.__mro__):
                        return
                    local_allocs.add(op)

                elif isinstance(op, _ops.CallRecord) and op.pure:
                    cls_r = op.type
                    if (
                            cls_r is None or
                            cls_r.__weakrefoffset__ != 0 or
                            any('__del__' in base.__dict__ for base in cls_r.__mro__)
                    ):
                        return
                    local_allocs.add(op)

                elif isinstance(op, _PURE_LOCAL_CONTAINER_OPS) and op.state is None:
                    local_allocs.add(op)

                elif isinstance(op, _ops.StoreField) and op.slot:
                    if op.args[0] in local_allocs:
                        if op.args[1] in local_allocs or (op.args[0], op.offset) in written_slots:
                            return
                        written_slots.add((op.args[0], op.offset))

                    elif op.keeps and op.args[1] not in local_allocs and ctor_inst is None:
                        ext_mut_ops.add(op)

                    else:
                        return

                elif isinstance(op, _ops.ListAppend) and op.args[0] in local_allocs and op.args[1] not in local_allocs:
                    pass

                elif isinstance(op, (_ops.StoreArrayInt, _ops.StoreArrayDouble, _ops.StructPackInto)):
                    if ctor_inst is not None:
                        return
                    ext_mut_ops.add(op)

                elif isinstance(op, _ops.StoreMember):
                    if op.args[0] not in local_allocs:
                        if ctor_inst is not None:
                            return
                        ext_mut_ops.add(op)

                elif not (
                    isinstance(op, _PURE_LEAF_ABORT_OPS) or
                    (
                        isinstance(op, _ops.LoadField) and
                        op.landing is None and
                        not op.cold_attr and
                        not op.keys_version
                    ) or
                    (isinstance(op, _ops.Length) and op.kind is not None)
                ):
                    return
                st = op.state
                if st is not None and st.callee is not None and st.callee.resumed is resumed_at:
                    if any(
                        cf.done or
                        (
                            cf.ctor_inst is not None and
                            (cf.ctor_inst not in local_allocs or cf.ctor_inst not in st.drops)
                        )
                        for cf in st.callee.chain()
                    ):
                        return
                    to_strip_ops.append(op)

            term = b.term

            if isinstance(term, Raise):
                return

            if isinstance(term, ForIter):
                tst = term.state
                if tst is not None and tst.callee is not None and tst.callee.resumed is resumed_at:
                    return

            elif isinstance(term, Leave):
                tst = term.state
                if tst is not None and tst.callee is not None and tst.callee.resumed is resumed_at:
                    if b not in only_raises_blks:
                        return
                    if any(
                        cf.done or
                        (
                            cf.ctor_inst is not None and
                            (cf.ctor_inst not in local_allocs or cf.ctor_inst not in tst.drops)
                        )
                        for cf in tst.callee.chain()
                    ):
                        return
                    to_strip_leaves.append(term)

        if ext_mut_ops:
            # Atomic-on-deopt primitive stores (`StoreArrayInt`/`StoreArrayDouble`/`StoreMember`) validate bounds and
            # range BEFORE writing memory, so aborting to the caller call is sound iff each path executes at most one
            # such store and zero deopting ops/leaves can follow it.
            blk_set = set(blocks)
            mutated_in: set[Block] = set()
            changed = True
            while changed:
                changed = False
                for b in blocks:
                    mutated = b in mutated_in
                    for op in b.ops:
                        if mutated:
                            if op in ext_mut_ops or op.state is not None:
                                return
                        elif op in ext_mut_ops:
                            mutated = True
                    term = b.term
                    if mutated:
                        if isinstance(term, (Leave, Raise, ForIter)):
                            return
                        if term is not None:
                            for succ in term.successors():
                                if succ in blk_set and succ not in mutated_in:
                                    mutated_in.add(succ)
                                    changed = True
        ar = self._lf.arena
        for op in to_strip_ops:
            st = check.not_none(op.state)
            op.state = ar.alloc(FrameState, st.instr, st.stack, st.pending, st.live, st.drops, None)
        for lv in to_strip_leaves:
            st = check.not_none(lv.state)
            lv.state = ar.alloc(FrameState, st.instr, st.stack, st.pending, st.live, st.drops, None)

    def _resumes_at(self, block: Block) -> bool:
        """Whether any frame state made so far says the interpreter may finish a callee and go on at `block`."""

        def there(state: FrameState | None) -> bool:
            return state is not None and state.callee is not None and state.callee.resumed is block

        for b in self._lf.graph.blocks[block.number:]:
            if (
                any(
                    there(op.state) and
                    not (
                        isinstance(op, IntBinary) and
                        (op.op in ('min', 'max', 'and', 'or', 'xor') or not op.checked)
                    )
                    for op in b.ops
                ) or
                (isinstance(b.term, (Leave, ForIter)) and there(b.term.state))
            ):
                return True

        return False

    def _callee_instr_observed(self, instr: DecodedInstr) -> bool:
        """
        Whether the callee's own Tier-1 profile already proved a non-call instruction `instr` executes at runtime.
        (Un-inlined CALLs on cold arms are intentionally left to docs/81 `counted_sites` / `quiet_sites` so rare
        cold-call arms like `if self.v is None: return make(default)` keep their splice.)
        """

        if instr.opinfo.name in ('CALL', 'CALL_KW'):
            return False
        off = instr.offset
        if off in self._lf.callee_despecialized:
            return True
        prof = self._lf.profile
        if isinstance(prof, EmptyProfile):
            return False
        seen = prof.read(OperandTypes, off)
        if seen is not None and len(seen) > 0 and all(s.types > 0 for s in seen):
            return True
        rec = prof.read(Receivers, off)
        if rec is not None and rec.things > 0:
            return True
        return False

    def _body_instr(self, instr: DecodedInstr, *, block_live: bool = False) -> bool:
        """
        Lift one instruction of a body being spliced in. False: this way through the body ends here - `instr` is
        one this code has no form for in a body, and the interpreter goes on: from `instr`, in the callee, where
        the body can say where it has got to (docs/79); else from the body's call, which it makes itself.
        """

        ctx = self._lf.inline
        if ctx is None:
            self._lf.lift_instr(instr)
            return True

        cur, mark = self._lf.cur, len(self._lf.cur.ops)
        before = self._lf.state.copy()
        held = (
            set(ctx.owned_locals),
            set(ctx.maybe_unbound),
            list(ctx.deferred),
            ctx.done,
            ctx.ran_python,
            ctx.callouts,
            ctx.loop_callouts,
            ctx.monomorphized,
        )
        try:
            self._lf.lift_instr(instr)
        except NotInlinedError:
            if self._lf.cur is not cur or self._lf.inline is not ctx:
                raise  # (not undone from here)
            is_call = instr.opinfo.name in ('CALL', 'CALL_KW')
            if (
                not ctx.quiet and
                not ctx.counting and
                not is_call and
                (block_live or self._callee_instr_observed(instr))
            ):
                # Do not silently turn a profile-proven live instruction inside a callee into a hot Leave trap:
                # abort the splice so the caller emits a direct fast call to the callee's own compiled code.
                raise
            del cur.ops[mark:]
            self._lf.state = before
            (
                ctx.owned_locals,
                ctx.maybe_unbound,
                ctx.deferred,
                ctx.done,
                ctx.ran_python,
                ctx.callouts,
                ctx.loop_callouts,
                ctx.monomorphized,
            ) = held
            cur.term = self._lf.arena.alloc(Leave, state=self._lf.frame_state(instr))
            return False

        return True

    def _body_of(
            self,
            decoded: DecodedCode,
            *,
            handlers: bool = False,
            max_instrs: int = _MAX_INLINE_INSTRS,
    ) -> list[DecodedBlock] | None:
        """
        The reachable blocks of a body that may be spliced, in reverse postorder: supports diamonds without
        duplicating shared tails and supports `while` and `for` loops. Rejects generators/coroutines and bodies
        whose non-raise instruction count exceeds `max_instrs`.
        """

        by_label = {b.label: b for b in decoded.blocks}
        entry = by_label[decoded.entry_label]
        seen = {entry.label}
        post: list[DecodedBlock] = []
        stack: list[tuple[DecodedBlock, int]] = [(entry, 0)]
        while stack:
            block, i = stack.pop()
            if i < len(block.successors):
                stack.append((block, i + 1))
                nxt = by_label[block.successors[i]]
                if nxt.label not in seen:
                    seen.add(nxt.label)
                    stack.append((nxt, 0))
            else:
                post.append(block)

        post.reverse()
        live_count = 0
        total_count = 0
        for block in post:
            n = len(block.instrs)
            total_count += n
            if total_count > max_instrs * 3:
                return None

            if not self._only_raises(by_label, block):
                live_count += n
                if live_count > max_instrs:
                    return None

            control = block.instrs[-1].opinfo.control
            if control not in (
                    'next',
                    'jump',
                    'branch',
                    'return',
                    'for_iter',
                    'raise',
                    'reraise',
            ):
                return None
            if not handlers and any(i.handler is not None for i in block.instrs):
                return None

        return post

    def _only_raises(
            self,
            body: ta.Mapping[str, DecodedBlock],
            block: DecodedBlock,
            seen: frozenset[str] = frozenset(),
    ) -> bool:
        if block.label in seen:
            return False
        control = block.instrs[-1].opinfo.control
        if control in ('raise', 'reraise'):
            return True
        if control not in ('next', 'jump', 'branch') or not block.successors:
            return False
        next_seen = seen | {block.label}
        return all(self._only_raises(body, body[s], next_seen) for s in block.successors)

    def _body_number_of(self, index: int, rep: Rep, arrival: _BodyArrival, first: DecodedInstr) -> Value:
        st, blk, ctx = arrival.state, arrival.block, arrival.ctx
        cur = st.locals[index]
        if isinstance(cur, Value) and cur.rep is rep:
            return cur
        if not isinstance(cur, Value):
            raise NotInlinedError('unbound numeric local in body')
        if cur.rep is not Rep.REF:
            raise NotInlinedError('mismatched numeric local rep in body')
        twins = st.ints if rep is Rep.INT else st.floats
        twin = twins.get(cur)
        if twin is None:
            if (
                rep is Rep.INT and
                isinstance(cur, Const) and
                type(cur.obj) is int and
                -_COMPACT_LIMIT < cur.obj < _COMPACT_LIMIT
            ):
                twin = self._lf.emit_at(self._lf.arena.alloc(ConstInt, value=cur.obj), block=blk)

            elif rep is Rep.FLOAT and isinstance(cur, Const) and type(cur.obj) is float:
                twin = self._lf.emit_at(self._lf.arena.alloc(ConstFloat, obj=cur.obj), block=blk)

            else:
                unbox = UnboxInt if rep is Rep.INT else UnboxFloat
                twin = self._lf.emit_at(unbox(args=[cur], state=self._lf.frame_state_at(first, st)), block=blk)

            twins[cur] = twin

        if index in ctx.owned_locals:
            if any(e.value is cur and not e.owned for e in st.stack):
                raise NotInlinedError('borrowed numeric local on stack')
            self._lf.emit_at(self._lf.arena.alloc(Close, args=[cur]), block=blk)
            ctx.owned_locals.discard(index)

        return twin

    def _scan_body_loops(
            self,
            order: list[DecodedBlock],
            by_label: ta.Mapping[str, DecodedBlock],
    ) -> tuple[dict[str, set[str]], set[str], dict[str, dict[int, Rep | None]]]:
        pos = {b.label: i for i, b in enumerate(order)}
        preds: dict[str, list[str]] = {}
        for b in order:
            for s in b.successors:
                preds.setdefault(s, []).append(b.label)

        members: dict[str, set[str]] = {}
        for b in order:
            for s in b.successors:
                if pos[s] > pos[b.label]:
                    continue
                loop_body = members.setdefault(s, {s})
                work = [b.label]
                while work:
                    lbl = work.pop()
                    if lbl in loop_body:
                        continue
                    loop_body.add(lbl)
                    work.extend(preds.get(lbl, ()))

        in_loop = {lbl for m in members.values() for lbl in m}
        stores: dict[str, dict[int, Rep | None]] = {}
        for header, loop_body in members.items():
            found: dict[int, Rep | None] = {}

            def note(index: int, rep: Rep | None) -> None:
                found[index] = rep if found.get(index, rep) is rep else None  # noqa: B023

            for lbl in loop_body:
                for instr in by_label[lbl].instrs:
                    name = instr.opinfo.name
                    if name in _STORES:
                        note(_STORES[name](instr.oparg), self._lf.number_fed(instr))
                        if name == 'STORE_FAST_STORE_FAST':
                            note(instr.oparg & 15, None)

                    elif name in _SLOT_WRITERS:
                        note(instr.oparg, None)

                    elif name in _LOCAL_WRITERS:
                        for index in range(self._lf.code.co_nlocals):
                            note(index, None)

            stores[header] = found

        return members, in_loop, stores

    def _splice_cfg(
            self,
            order: list[DecodedBlock],
            exits: list[_Exit],
            *,
            outer_in_loop: bool,
            only_raises_blks: set[Block] | None = None,
    ) -> tuple[int, bool]:
        """
        Lift a spliced body's CFG in reverse postorder into the caller's graph. Shared tails meet at SSA joins
        instead of duplicating paths, and `while`/`for` loops keep their loop headers with local/stack phis,
        in-place `Release`, `BackEdge`, and `ForIter`.
        """

        by_label = {b.label: b for b in order}
        loop_members, in_loop_blocks, loop_stores = self._scan_body_loops(order, by_label)
        entry_label = order[0].label
        start = self._lf.cur
        preds: dict[str, int] = {}
        for b in order:
            for s in b.successors:
                preds[s] = preds.get(s, 0) + 1

        entry_looped = entry_label in loop_members or preds.get(entry_label, 0) > 0
        if entry_looped:
            preds[entry_label] = preds.get(entry_label, 0) + 1

        body_blocks: dict[str, Block] = {}
        for b in order:
            if b.label == entry_label and not entry_looped:
                hb = start
                hb.loop = start.loop or (b.label in in_loop_blocks)
            else:
                hb = self._lf.graph.new_block(f'spliced {b.label}')
                hb.loop = start.loop or (b.label in in_loop_blocks)

            body_blocks[b.label] = hb

        entry_states: dict[str, tuple[State, Inline]] = {}
        joins: dict[str, _BodyJoin] = {}
        typed_body_phis: dict[Phi, type] = {}
        live_blocks: set[str] = set()
        max_loop_co = 0
        any_mono = False

        def copy_ctx(c: Inline) -> Inline:
            return dc.replace(
                c,
                owned_locals=set(c.owned_locals),
                maybe_unbound=set(c.maybe_unbound),
                deferred=list(c.deferred),
            )

        def body_feed(label: str, join: _BodyJoin, arrival: _BodyArrival) -> None:
            nonlocal max_loop_co, any_mono
            if arrival.ctx.loop_callouts > max_loop_co:
                max_loop_co = arrival.ctx.loop_callouts
            if arrival.ctx.monomorphized:
                any_mono = True
            saved = (self._lf.cur, self._lf.state, self._lf.inline)
            self._lf.cur, self._lf.state, self._lf.inline = arrival.block, arrival.state, arrival.ctx
            try:
                target = body_blocks[label]
                first_instr = by_label[label].instrs[0]
                target.preds.append(arrival.block)
                for at, phi in enumerate(join.stack_phis):
                    if phi is not None:
                        if phi.rep is Rep.REF:
                            owned_v = self._lf.owned(arrival.state.stack[at], block=arrival.block, state=arrival.state)
                            arrival.state.stack[at] = Entry(owned_v, owned=True)

                        phi.incoming.append(arrival.state.stack[at].value)

                for j, dphi in enumerate(join.deferred_phis):
                    if dphi is not None:
                        val = (
                            arrival.ctx.deferred[j]
                            if j < len(arrival.ctx.deferred) else
                            self._lf.emit_at(self._lf.arena.alloc(Null), block=arrival.block)
                        )
                        dphi.incoming.append(val)

                for index, local_phi in join.local_phis.items():
                    cur = arrival.state.locals[index]
                    if local_phi.rep is not Rep.REF:
                        rep = check.not_none(local_phi.rep)
                        local_phi.incoming.append(self._body_number_of(index, rep, arrival, first_instr))

                    elif cur is UNBOUND:
                        local_phi.incoming.append(self._lf.emit_at(self._lf.arena.alloc(Null), block=arrival.block))

                    elif index in arrival.ctx.owned_locals:
                        local_phi.incoming.append(ta.cast(Value, cur))

                    else:
                        owned_l = self._lf.owned(
                            Entry(ta.cast(Value, cur), owned=False),
                            block=arrival.block,
                            state=arrival.state,
                        )
                        local_phi.incoming.append(owned_l)

                for index, want in enumerate(join.entry_locals):
                    if index not in join.local_phis:
                        cur = arrival.state.locals[index]
                        if cur is not want:
                            raise NotInlinedError(f'body join invariant local {index}')
            finally:
                self._lf.cur, self._lf.state, self._lf.inline = saved

        def body_edge(source: Block, label: str, state: State, ctx: Inline, *, two_way: bool) -> Block:
            target = body_blocks[label]
            needs_join = preds.get(label, 0) > 1 or label in loop_members
            if not needs_join:
                if label in entry_states:
                    raise NotInlinedError('irreducible body cfg')
                entry_states[label] = (state.copy(), copy_ctx(ctx))
                target.preds = [source]
                return target

            join = joins.setdefault(label, _BodyJoin())
            if two_way:
                edge = self._lf.graph.new_block('edge')
                edge.preds = [source]
                edge.loop = source.loop
                edge.term = self._lf.arena.alloc(Jump, target=target)
            else:
                edge = source

            arrival = _BodyArrival(edge, state.copy(), copy_ctx(ctx))
            join.arrivals.append(arrival)
            if join.opened:
                body_feed(label, join, arrival)
            return edge if two_way else target

        def body_open(block: DecodedBlock) -> tuple[State, Inline]:
            join = joins[block.label]
            target = body_blocks[block.label]
            looping = block.label in loop_members
            stores = loop_stores.get(block.label, {}) if looping else {}
            if not looping and len(join.arrivals) == 1:
                a = join.arrivals[0]
                target.preds = [a.block]
                join.opened = True
                return a.state.copy(), copy_ctx(a.ctx)

            first_a = join.arrivals[0]
            st = State(
                [],
                [],
                {
                    k: v
                    for k, v in first_a.state.ints.items()
                    if all(a.state.ints.get(k) is v for a in join.arrivals)
                },
                {
                    k: v
                    for k, v in first_a.state.floats.items()
                    if all(a.state.floats.get(k) is v for a in join.arrivals)
                },
                {
                    k: v
                    for k, v in first_a.state.types.items()
                    if (v.cls in IMMUTABLE_TYPES if looping else True)
                    and all(a.state.types.get(k) == v for a in join.arrivals)
                },
            )
            ctx = copy_ctx(first_a.ctx)
            ctx.owned_locals = set()
            ctx.maybe_unbound = set()
            ctx.deferred = []
            ctx.done = looping or any(a.ctx.done for a in join.arrivals)
            ctx.ran_python = looping or any(a.ctx.ran_python for a in join.arrivals)
            ctx.callouts = max(a.ctx.callouts for a in join.arrivals)
            ctx.loop_callouts = max(a.ctx.loop_callouts for a in join.arrivals)
            ctx.monomorphized = any(a.ctx.monomorphized for a in join.arrivals)

            def phi_of(rep: Rep) -> Phi:
                phi = ta.cast(Phi, self._lf.graph.add(self._lf.arena.alloc(Phi, rep=rep)))
                target.phis.append(phi)
                return phi

            for depth in range(len(first_a.state.stack)):
                entries = [a.state.stack[depth] for a in join.arrivals]
                head = entries[0]
                if (
                    not looping and
                    all(
                        e.value is head.value and e.owned == head.owned and e.local == head.local
                        for e in entries
                    )
                ):
                    join.stack_phis.append(None)
                    st.stack.append(dc.replace(head))
                    continue

                reps = {e.value.rep for e in entries}
                plain = (
                    not looping and
                    len(reps) == 1 and
                    head.value.rep is not Rep.REF and
                    all(e.local is None for e in entries)
                )
                phi = phi_of(check.not_none(head.value.rep) if plain else Rep.REF)
                join.stack_phis.append(phi)
                st.stack.append(Entry(phi, owned=phi.rep is Rep.REF))

            max_def = max((len(a.ctx.deferred) for a in join.arrivals), default=0)
            for j in range(max_def):
                vals_d = [a.ctx.deferred[j] if j < len(a.ctx.deferred) else None for a in join.arrivals]
                if vals_d[0] is not None and all(v is vals_d[0] for v in vals_d):
                    join.deferred_phis.append(None)
                    ctx.deferred.append(vals_d[0])
                else:
                    dphi = phi_of(Rep.REF)
                    join.deferred_phis.append(dphi)
                    ctx.deferred.append(dphi)

            for index in range(len(first_a.state.locals)):
                vals = [a.state.locals[index] for a in join.arrivals]
                owned_flags = [index in a.ctx.owned_locals for a in join.arrivals]
                unbound_flags = [
                    a.state.locals[index] is UNBOUND or index in a.ctx.maybe_unbound
                    for a in join.arrivals
                ]
                stored = index in stores
                if (
                        not stored and
                        all(v is vals[0] for v in vals) and
                        all(o == owned_flags[0] for o in owned_flags) and
                        all(u == unbound_flags[0] for u in unbound_flags)
                ):
                    st.locals.append(vals[0])
                    if owned_flags[0]:
                        ctx.owned_locals.add(index)
                    if unbound_flags[0] and vals[0] is not UNBOUND:
                        ctx.maybe_unbound.add(index)
                    continue

                all_bound = not any(unbound_flags)
                reps = {v.rep for v in vals if isinstance(v, Value)}
                predicted = stores.get(index) if looping else None
                if (
                    predicted is not None and
                    any(a.state.number(a.state.locals[index]) not in (None, predicted) for a in join.arrivals)
                ):
                    predicted = None

                if predicted is not None and any(
                    isinstance(a.state.locals[index], Value) and
                    index in a.ctx.owned_locals and
                    any(e.value is a.state.locals[index] and not e.owned for e in a.state.stack)
                    for a in join.arrivals
                ):
                    predicted = None

                if (
                    not looping and
                    all_bound and
                    len(reps) == 1 and
                    next(iter(reps)) is not Rep.REF and
                    not any(owned_flags)
                ):
                    phi = join.local_phis[index] = phi_of(check.not_none(next(iter(reps))))
                    st.locals.append(phi)

                elif predicted is not None and all_bound:
                    phi = join.local_phis[index] = phi_of(predicted)
                    st.locals.append(phi)

                else:
                    unboxed_rep: Rep | None = None
                    if not looping and all_bound and not any(owned_flags):
                        for v_c in vals:
                            if isinstance(v_c, Value) and v_c.rep in NUMBERS:
                                cand_rep = v_c.rep
                                if all(
                                    isinstance(v_a, Value) and
                                    (
                                        v_a.rep is cand_rep or
                                        (
                                            cand_rep is Rep.INT and
                                            (
                                                v_a in a_a.state.ints or
                                                (
                                                    isinstance(v_a, Const) and
                                                    type(v_a.obj) is int and
                                                    -_COMPACT_LIMIT < v_a.obj < _COMPACT_LIMIT
                                                )
                                            )
                                        ) or
                                        (
                                            cand_rep is Rep.FLOAT and
                                            (
                                                v_a in a_a.state.floats or
                                                (
                                                    isinstance(v_a, Const) and
                                                    type(v_a.obj) is float
                                                )
                                            )
                                        )
                                    )
                                    for a_a, v_a in zip(join.arrivals, vals)
                                ):
                                    unboxed_rep = cand_rep
                                break

                    if unboxed_rep is not None:
                        phi = join.local_phis[index] = phi_of(unboxed_rep)
                        st.locals.append(phi)
                    else:
                        phi = join.local_phis[index] = phi_of(Rep.REF)
                        st.locals.append(phi)
                        ctx.owned_locals.add(index)
                        if any(unbound_flags):
                            ctx.maybe_unbound.add(index)

            join.entry_locals = list(st.locals)
            join.opened = True
            for arrival in join.arrivals:
                body_feed(block.label, join, arrival)

            if not looping:
                for phi in target.phis:
                    types_ = {v.type for v in phi.incoming}
                    if len(types_) == 1:
                        phi.type = next(iter(types_))

            return st, ctx

        init_ctx = check.not_none(self._lf.inline)
        if entry_looped:
            start.term = self._lf.arena.alloc(
                Jump, target=body_edge(start, entry_label, self._lf.state, init_ctx, two_way=False),
            )
        else:
            entry_states[entry_label] = (self._lf.state, init_ctx)

        for block in order:
            if block.label in joins:
                st, ctx = body_open(block)

            elif block.label in entry_states:
                st, ctx = entry_states.pop(block.label)

            else:
                continue  # (unreachable: every predecessor left via Leave or _only_raises)

            self._lf.cur = body_blocks[block.label]
            self._lf.state = st
            self._lf.inline = ctx
            ctx.in_loop = outer_in_loop or (block.label in in_loop_blocks)
            if len(st.stack) != block.entry_depth:
                raise NotInlinedError('body stack depth mismatch')

            if self._only_raises(by_label, block):
                self._lf.cur.term = self._lf.arena.alloc(Leave, state=self._lf.frame_state(block.instrs[0]))
                if only_raises_blks is not None:
                    only_raises_blks.add(self._lf.cur)
                continue

            block_live = block.label in live_blocks
            left_early = False
            for instr in block.instrs[:-1]:
                if not self._body_instr(instr, block_live=block_live):
                    left_early = True
                    break

            if left_early:
                continue

            st = self._lf.state
            ctx = check.not_none(self._lf.inline)
            if ctx.loop_callouts > max_loop_co:
                max_loop_co = ctx.loop_callouts
            if ctx.monomorphized:
                any_mono = True
            last = block.instrs[-1]
            control = last.opinfo.control
            resumable = ctx.resumed is not None

            if control == 'return':
                if len(st.stack) != 1:
                    raise NotInlinedError('stack')
                entry = st.stack.pop()
                if isinstance(entry.value, (VirtualTuple, VirtualEmptyDict)):
                    result = self._lf.boxed(entry)

                elif entry.value.rep is not Rep.REF or entry.local is not None:
                    result = Entry(entry.value)

                elif entry.owned:
                    result = entry

                else:
                    result = Entry(self._lf.owned(entry), owned=True)

                exits.append(_Exit(self._lf.cur, st, ctx, result))

            elif control == 'next':
                if not self._body_instr(last, block_live=block_live):
                    continue
                ctx = check.not_none(self._lf.inline)
                if ctx.loop_callouts > max_loop_co:
                    max_loop_co = ctx.loop_callouts
                if ctx.monomorphized:
                    any_mono = True
                if block_live:
                    live_blocks.add(block.successors[0])
                self._lf.cur.term = self._lf.arena.alloc(
                    Jump,
                    target=body_edge(self._lf.cur, block.successors[0], self._lf.state, ctx, two_way=False))

            elif control == 'jump':
                if last.opinfo.name == 'JUMP_BACKWARD':
                    self._lf.emit_at(self._lf.arena.alloc(
                        BackEdge, instr=last, state=self._lf.frame_state(last, next_instr=last),
                    ))
                    ctx.done = True
                    ctx.ran_python = True

                if block_live:
                    live_blocks.add(block.successors[0])
                self._lf.cur.term = self._lf.arena.alloc(
                    Jump, target=body_edge(self._lf.cur, block.successors[0], st, ctx, two_way=False),
                )

            elif control == 'for_iter':
                if not resumable or len(st.stack) < 2 or not self._lf.is_static_null(st.stack[-1].value):
                    raise NotInlinedError('FOR_ITER')
                st.clear_types()
                ctx.done = True
                ctx.ran_python = True
                source = self._lf.cur
                state = self._lf.frame_state(last)
                kind = self._lf.loop_kind(last)
                if kind is None:
                    it_v = st.stack[-2].value
                    if it_v.type is not None and it_v.type in _ITER_LOOP_KINDS:
                        kind = _ITER_LOOP_KINDS[it_v.type]

                    elif isinstance(it_v, Phi) and it_v.incoming and (in_t := it_v.incoming[0].type) is not None:
                        kind = _ITER_LOOP_KINDS.get(in_t)

                elem_cls: type | None = None
                it_v_f = st.stack[-2].value
                it_cls_f = it_v_f.type
                if (
                    it_cls_f is None and isinstance(it_v_f, Phi) and
                    it_v_f in source.phis and
                    block.label in loop_members and
                    it_v_f.incoming and
                    (cand_f := it_v_f.incoming[0].type) is not None and
                    cand_f in _ITER_ELEM_TYPES and
                    all(inc.type is cand_f for inc in it_v_f.incoming)
                ):
                    it_cls_f = cand_f
                    typed_body_phis[it_v_f] = cand_f
                if it_cls_f is not None:
                    elem_cls = _ITER_ELEM_TYPES.get(it_cls_f)

                exhausted_label, body_label = block.successors
                body_state = st.copy()
                body_edge_blk = self._lf.graph.new_block('for body')
                body_edge_blk.preds = [source]
                body_edge_blk.loop = source.loop
                item_v_f = self._lf.emit_at(
                    self._lf.arena.alloc(IterItem, type=elem_cls),
                    block=body_edge_blk,
                )
                body_state.stack.append(Entry(item_v_f, owned=True))
                if elem_cls is not None and (ever_f := _rt.type_version(elem_cls)):
                    body_state.types[item_v_f] = TypeFact(elem_cls, ever_f)
                body_edge_blk.term = self._lf.arena.alloc(
                    Jump,
                    target=body_edge(body_edge_blk, body_label, body_state, ctx, two_way=False))
                exh_edge_blk = self._lf.graph.new_block('for exhausted')
                exh_edge_blk.preds = [source]
                exh_edge_blk.loop = start.loop or (exhausted_label in in_loop_blocks)
                exh_edge_blk.term = self._lf.arena.alloc(
                    Jump,
                    target=body_edge(exh_edge_blk, exhausted_label, st.copy(), ctx, two_way=False))
                source.term = self._lf.arena.alloc(
                    ForIter,
                    instr=last,
                    state=state,
                    exhausted=exh_edge_blk,
                    body=body_edge_blk,
                    exhausted_at=by_label[exhausted_label].instrs[0],
                    body_at=by_label[body_label].instrs[0],
                    kind=kind,
                )

            elif control == 'branch':
                taken, fall = block.successors
                name = last.opinfo.name
                top = st.stack[-1]
                cond: Value
                ways = (taken, fall)
                given_up: Value | None = None
                close_on_hot: Value | None = None
                cold_way: int | None = None
                pre_state: FrameState | None = None
                if name in ('POP_JUMP_IF_TRUE', 'POP_JUMP_IF_FALSE') and top.value.rep in (Rep.BOOL, Rep.REF):
                    if name == 'POP_JUMP_IF_FALSE':
                        ways = (fall, taken)
                    if resumable and not isinstance(top.value, (Const, ConstBool)):
                        cold_way = self._lf.cold_branch_way(last, ways[0], ways[1], by_label, in_inline=True)
                        if cold_way is not None and self._only_raises(by_label, by_label[ways[cold_way]]):
                            cold_way = None
                        if cold_way is not None:
                            pre_state = self._lf.frame_state(last)
                    st.stack.pop()
                    if top.value.rep is Rep.BOOL:
                        cond = top.value

                    elif isinstance(top.value, Const) and type(top.value.obj) is bool:
                        cond = self._lf.emit_at(self._lf.arena.alloc(ConstBool, value=top.value.obj))

                    else:
                        cond = self._lf.emit_at(self._lf.arena.alloc(IsTrue, args=[top.value]))

                elif name in ('POP_JUMP_IF_NONE', 'POP_JUMP_IF_NOT_NONE') and top.value.rep is Rep.REF and \
                        top.local is None:
                    if name == 'POP_JUMP_IF_NOT_NONE':
                        ways = (fall, taken)
                    if resumable and not isinstance(top.value, (Const, VirtualTuple, VirtualEmptyDict)):
                        cold_way = self._lf.cold_branch_way(last, ways[0], ways[1], by_label, in_inline=True)
                        if cold_way is not None:
                            pre_state = self._lf.frame_state(last)
                    st.stack.pop()
                    if isinstance(top.value, Const):
                        cond = self._lf.emit_at(self._lf.arena.alloc(ConstBool, value=top.value.obj is None))

                    elif isinstance(top.value, (VirtualTuple, VirtualEmptyDict)):
                        cond = self._lf.emit_at(self._lf.arena.alloc(ConstBool, value=False))

                    else:
                        cond = self._lf.emit_at(self._lf.arena.alloc(IsNone, args=[top.value]))

                    if top.owned:
                        if self._lf.type_of(top) in NO_FINALIZER:
                            if cold_way is not None:
                                close_on_hot = top.value
                            else:
                                self._lf.emit_at(self._lf.arena.alloc(Close, args=[top.value]))
                        else:
                            given_up = top.value

                elif resumable:
                    self._lf.cur.term = self._lf.arena.alloc(Leave, state=self._lf.frame_state(last))
                    continue

                else:
                    raise NotInlinedError(name)

                source = self._lf.cur
                if isinstance(cond, ConstBool):
                    way_i = 0 if cond.value else 1
                    chosen = ways[way_i]
                    if given_up is not None and way_i == 1:
                        self._lf.release_at(last, [given_up], then=by_label[chosen].instrs[0])
                    source.term = self._lf.arena.alloc(
                        Jump,
                        target=body_edge(source, chosen, self._lf.state, ctx, two_way=False),
                    )
                else:
                    br_counts = self._lf.profile.read(Branches, last.offset)
                    arm_counts: tuple[int, int] | None = None
                    if br_counts is not None:
                        if name in ('POP_JUMP_IF_TRUE', 'POP_JUMP_IF_FALSE'):
                            arm_counts = (br_counts[2] + br_counts[3], br_counts[1] + br_counts[0])
                        elif name in ('POP_JUMP_IF_NONE', 'POP_JUMP_IF_NOT_NONE'):
                            arm_counts = (br_counts[0], br_counts[1] + br_counts[2] + br_counts[3])

                    targets: list[Block] = []
                    for way_i, label in enumerate(ways):
                        if arm_counts is not None and arm_counts[way_i] > 0:
                            live_blocks.add(label)
                        if way_i == cold_way and pre_state is not None:
                            cold_blk = self._lf.graph.new_block('cold branch')
                            cold_blk.preds = [source]
                            cold_blk.loop = source.loop
                            cold_blk.term = self._lf.arena.alloc(Leave, state=pre_state)
                            targets.append(cold_blk)

                        elif given_up is not None and way_i == 1:
                            edge = self._lf.graph.new_block('edge')
                            edge.preds = [source]
                            edge.loop = source.loop
                            edge_st = st.copy()
                            edge_ctx = copy_ctx(ctx)
                            saved = (self._lf.cur, self._lf.state, self._lf.inline)
                            self._lf.cur, self._lf.state, self._lf.inline = edge, edge_st, edge_ctx
                            try:
                                self._lf.release_at(last, [given_up], then=by_label[label].instrs[0])
                                self._lf.cur.term = self._lf.arena.alloc(
                                    Jump,
                                    target=body_edge(self._lf.cur, label, self._lf.state, edge_ctx, two_way=False),
                                )
                            finally:
                                self._lf.cur, self._lf.state, self._lf.inline = saved

                            targets.append(edge)

                        elif close_on_hot is not None and way_i == 1:
                            edge = self._lf.graph.new_block('edge')
                            edge.preds = [source]
                            edge.loop = source.loop
                            self._lf.emit_at(self._lf.arena.alloc(Close, args=[close_on_hot]), block=edge)
                            edge.term = self._lf.arena.alloc(
                                Jump, target=body_edge(edge, label, st, ctx, two_way=False),
                            )
                            targets.append(edge)

                        else:
                            targets.append(body_edge(source, label, st, ctx, two_way=True))

                    source.term = self._lf.arena.alloc(Branch, cond=cond, then=targets[0], orelse=targets[1])

            else:
                if not resumable:
                    raise NotInlinedError(last.opinfo.name)
                self._lf.cur.term = self._lf.arena.alloc(Leave, state=self._lf.frame_state(last))

        for phi_t, want_cls_t in typed_body_phis.items():
            if not phi_t.incoming or not all(_phi_preserves_type(inc, phi_t, want_cls_t) for inc in phi_t.incoming):
                raise NotInlinedError('body loop stack phi changed type')

        return max_loop_co, any_mono
