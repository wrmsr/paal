"""
Loop-invariant immutable checks and unboxes hoisted to loop preheaders (docs/76).

`for x in xs: t += x * k` reads `k`'s float out of its object every trip - a type check and a load - though `k` is
one object for the whole loop: a value defined before it. An exact int or float cannot change its value or its
type, whatever runs; neither can object identity (`GuardIs`), an immutable builtin type (`GuardType` for
`IMMUTABLE_TYPES`), or `IntToFloat` of a loop-invariant machine int. Each moves to the loop's preheader.

A hoisted guard or unbox can leave to the interpreter from the preheader using the header's entry frame state (with
header phis substituted by their entry-edge incoming values). A loop that would never have reached the check may then
leave where before it would not have: slower, never different. `GuardType` dereferences its operand's `ob_type`, so it
is hoisted only when the operand is proven non-null on entry.
"""
import typing as ta

from ..ir.graphs import Block
from ..ir.graphs import Dispatch
from ..ir.graphs import Graph
from ..ir.graphs import Jump
from ..ir.graphs import dominators
from ..ir.ops import AllocInstance
from ..ir.ops import BoxBool
from ..ir.ops import BoxFloat
from ..ir.ops import BoxInt
from ..ir.ops import BuildEmptyDict
from ..ir.ops import BuildList
from ..ir.ops import BuildTuple
from ..ir.ops import Call
from ..ir.ops import CallMapCtor
from ..ir.ops import Chr
from ..ir.ops import Const
from ..ir.ops import DictGet
from ..ir.ops import DictItem
from ..ir.ops import DictPop
from ..ir.ops import Dup
from ..ir.ops import Generic
from ..ir.ops import GetIter
from ..ir.ops import GuardFieldIs
from ..ir.ops import GuardIs
from ..ir.ops import GuardListOrTuple
from ..ir.ops import GuardNonNull
from ..ir.ops import GuardType
from ..ir.ops import IntArithObj
from ..ir.ops import IntToFloat
from ..ir.ops import Item
from ..ir.ops import IterItem
from ..ir.ops import Length
from ..ir.ops import ListRepeat
from ..ir.ops import LoadField
from ..ir.ops import LoadGetSet
from ..ir.ops import LoadLocal
from ..ir.ops import LoadStack
from ..ir.ops import LoadTupleItem
from ..ir.ops import MakeBoundMethod
from ..ir.ops import Op
from ..ir.ops import ReadGlobal
from ..ir.ops import Resumed
from ..ir.ops import SetAdd
from ..ir.ops import SetBinop
from ..ir.ops import SetDiscard
from ..ir.ops import SetIsDisjoint
from ..ir.ops import StoreLocal
from ..ir.ops import StrConcat
from ..ir.ops import StrSlice
from ..ir.ops import SwapLocal
from ..ir.ops import TupleItem
from ..ir.ops import TypeOf
from ..ir.ops import UnboxFloat
from ..ir.ops import UnboxInt
from ..ir.ops import UnboxNumber
from ..ir.ops import UnpackItem
from ..ir.ops import VirtualEnumIter
from ..ir.ops import VirtualRangeIter
from ..ir.ops import VirtualSeqIter
from ..ir.ops import VirtualTupleIter
from ..ir.ops import WeakrefGet
from ..ir.ops import WeakrefNew
from ..ir.states import FrameState
from ..ir.values import Value
from ..lifting.tracking import IMMUTABLE_TYPES
from .base import Pass


##


_NON_NULL_DEFS = (
    AllocInstance,
    BoxBool,
    BoxFloat,
    BoxInt,
    BuildEmptyDict,
    BuildList,
    BuildTuple,
    Call,
    CallMapCtor,
    Chr,
    Const,
    DictGet,
    DictItem,
    DictPop,
    GetIter,
    IntArithObj,
    Item,
    IterItem,
    ListRepeat,
    LoadField,
    LoadGetSet,
    LoadStack,
    LoadTupleItem,
    MakeBoundMethod,
    ReadGlobal,
    Resumed,
    SetBinop,
    StrConcat,
    StrSlice,
    TupleItem,
    TypeOf,
    UnpackItem,
    VirtualEnumIter,
    VirtualRangeIter,
    VirtualSeqIter,
    VirtualTupleIter,
    WeakrefGet,
    WeakrefNew,
)

# Ops whose execution already dereferences args[0] (proving args[0] non-null on dominated paths).
_PROVES_NON_NULL_ARG0 = (
    GuardType,
    GuardFieldIs,
    GuardListOrTuple,
    GuardNonNull,
    IntArithObj,
    ListRepeat,
    LoadField,
    LoadTupleItem,
    SetAdd,
    SetBinop,
    SetDiscard,
    SetIsDisjoint,
    TupleItem,
    TypeOf,
    Item,
    DictItem,
    DictGet,
    DictPop,
    GetIter,
    VirtualSeqIter,
    VirtualEnumIter,
)


def _dominates(idom: dict[Block, Block | None], a: Block, b: Block) -> bool:
    at: Block | None = b
    while at is not None:
        if at is a:
            return True
        at = idom.get(at)
    return False


# Pure, non-raising, non-mutating bytecodes that may precede the first state-bearing op in a loop header
# (e.g. `while i < len(s):` begins with `LOAD_FAST_BORROW i` before `LOAD_GLOBAL len`).
_PURE_HEADER_PREFIX = frozenset({
    'CACHE',
    'LOAD_CONST',
    'LOAD_FAST',
    'LOAD_FAST_BORROW',
    'LOAD_FAST_BORROW_LOAD_FAST_BORROW',
    'LOAD_FAST_LOAD_FAST',
    'LOAD_SMALL_INT',
    'NOP',
    'NOT_TAKEN',
    'PUSH_NULL',
})


def _entry_state(graph: Graph, header: Block) -> FrameState | None:
    """The frame on arriving at the header's first state-bearing instruction (preceded only by pure loads)."""

    label = header.note
    block = next((b for b in graph.decoded.blocks if b.label == label), None)
    if block is None or not block.instrs:
        return None
    state: FrameState | None = None
    for op in header.ops:
        if op.state is not None:
            state = op.state
            break
    if state is None:
        state = getattr(header.term, 'state', None)
    if state is None or state.drops or state.callee is not None:
        return None
    target = state.instr.offset
    for instr in block.instrs:
        if instr.offset == target:
            return state
        if instr.opinfo.name not in _PURE_HEADER_PREFIX:
            return None
    return None


_IMMUTABLE_LEN_KINDS = frozenset({tuple, str, bytes, frozenset})


def _entry_facts(graph: Graph, idom: dict[Block, Block | None], block: Block) -> tuple[set[Value], dict[Value, type]]:
    """Values guaranteed non-null and exact immutable types proven at the end of `block`."""

    chain: list[Block] = []
    cur: Block | None = block
    while cur is not None:
        chain.append(cur)
        cur = idom.get(cur)
    total_args = graph.argcount
    start = graph.entry.term.start if isinstance(graph.entry.term, Dispatch) else graph.entry
    non_null: set[Value] = set()
    imm_types: dict[Value, type] = {}
    for b in reversed(chain):
        for phi in b.phis:
            if phi.type is not None and phi.type in IMMUTABLE_TYPES:
                imm_types[phi] = phi.type
        clobbered: set[int] = set()
        generic_seen = False
        for op in b.ops:
            if op.type is not None and op.type in IMMUTABLE_TYPES:
                imm_types[op] = op.type
            if isinstance(op, _NON_NULL_DEFS):
                non_null.add(op)
            elif (
                b is start
                and not generic_seen
                and isinstance(op, LoadLocal)
                and op.index < total_args
                and op.index not in clobbered
            ):
                non_null.add(op)
            elif isinstance(op, (StoreLocal, SwapLocal)):
                clobbered.add(op.index)
            elif isinstance(op, Generic):
                generic_seen = True
            elif isinstance(op, Dup) and op.args[0] in non_null:
                non_null.add(op)
            elif isinstance(op, GuardType):
                non_null.add(op.args[0])
                if op.cls in IMMUTABLE_TYPES:
                    imm_types[op.args[0]] = op.cls
            elif isinstance(op, _PROVES_NON_NULL_ARG0):
                non_null.add(op.args[0])
            elif isinstance(op, (UnboxInt, UnboxFloat, UnboxNumber)) and not getattr(op, 'maybe_null', False):
                non_null.add(op.args[0])
                imm_types[op.args[0]] = int if isinstance(op, UnboxInt) else float
    return non_null, imm_types


class HoistInvariants(Pass):
    @property
    def name(self) -> str:
        return 'hoist-invariants'

    def run(self, graph: Graph) -> bool:
        order = graph.reachable()
        idom = dominators(order)
        index = {b: i for i, b in enumerate(order)}

        # the natural loops: a header, and the blocks that reach one of its back edges without passing it
        loops: dict[Block, set[Block]] = {}
        for b in order:
            for s in b.successors():
                if s in index and _dominates(idom, s, b):
                    body = loops.setdefault(s, {s})
                    work = [b]
                    while work:
                        at = work.pop()
                        if at in body:
                            continue
                        body.add(at)
                        work.extend(p for p in at.preds if p in index)

        where: dict[Value, Block] = {}
        for b in order:
            for phi in b.phis:
                where[phi] = b
            for op in b.ops:
                where[op] = b

        changed = False
        # (outermost first: an invariant goes as far out as it can in one step)
        for header, body in sorted(loops.items(), key=lambda kv: -len(kv[1])):
            outside = [p for p in header.preds if p in index and p not in body]
            if len(outside) != 1:
                continue
            pre = outside[0]
            if not isinstance(pre.term, Jump) or not all(_dominates(idom, header, b) for b in body):
                continue
            entry = _entry_state(graph, header)
            if entry is None or entry.instr.offset in graph.despecialized:
                continue  # (... or code made before kept leaving at the loop's first instruction)
            way = header.preds.index(pre)
            entry = entry.replaced({phi: phi.incoming[way] for phi in header.phis})
            if any(where.get(v) in body or v not in where for v in entry.values()):
                continue

            non_null, imm_types = _entry_facts(graph, idom, pre)
            made: dict[tuple[ta.Any, ...], Op] = {}
            repl: dict[Value, Value] = {}
            for b in sorted(body, key=lambda b: index[b]):
                kept: list[Op] = []
                for op in b.ops:
                    key: tuple[ta.Any, ...] | None = None
                    needs_state = True
                    if isinstance(op, (UnboxInt, UnboxFloat, UnboxNumber)) and not getattr(op, 'maybe_null', False):
                        arg = op.args[0]
                        if arg in where and where[arg] not in body:
                            key = (type(op), arg)
                    elif isinstance(op, GuardIs):
                        arg = op.args[0]
                        if arg in where and where[arg] not in body:
                            key = (GuardIs, arg, id(op.obj))
                    elif isinstance(op, GuardType) and op.cls in IMMUTABLE_TYPES:
                        arg = op.args[0]
                        if arg in where and where[arg] not in body and arg in non_null:
                            key = (GuardType, arg, id(op.cls), op.version)
                    elif isinstance(op, Length) and op.kind in _IMMUTABLE_LEN_KINDS:
                        arg = op.args[0]
                        if arg in where and where[arg] not in body and imm_types.get(arg) is op.kind:
                            key = (Length, arg, op.kind)
                    elif isinstance(op, IntToFloat):
                        arg = op.args[0]
                        if arg in where and where[arg] not in body:
                            key = (IntToFloat, arg)
                            needs_state = False

                    if key is None:
                        kept.append(op)
                        continue

                    first = made.get(key)
                    if first is None:
                        made[key] = op
                        if needs_state:
                            op.state = entry
                        pre.ops.append(op)
                        where[op] = pre
                        if isinstance(op, GuardType) and op.cls in IMMUTABLE_TYPES:
                            imm_types[op.args[0]] = op.cls
                        elif isinstance(op, (UnboxInt, UnboxFloat, UnboxNumber)):
                            imm_types[op.args[0]] = int if isinstance(op, UnboxInt) else float
                    elif op.rep is not None:
                        repl[op] = first
                    changed = True
                b.ops = kept
            graph.replace(repl)
        return changed


HoistUnboxes = HoistInvariants
