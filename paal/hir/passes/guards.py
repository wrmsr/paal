"""
Redundant guard and unbox elimination across dominators and side-effect-free regions.

Two sound analyses:
1. Immutable facts (dominator-tree preorder):
   - `GuardIs(v, obj)`: object identity never changes.
   - `UnboxInt(v)` / `UnboxFloat(v)` (non-nullable): an exact int or float never changes type or value.
   Any dominated repeat is eliminated / replaced with the dominating value, even across Python calls and loops.
2. Mutable-world guards (single-pass forward RPO dataflow intersection):
   - `GuardType`, `GuardUnshadowed`, `GuardClassVersion`, `GuardNoDict`, `GuardGlobal`, `GuardFunction`,
     `GuardCell`, `GuardEmptyDict`.
   Valid across blocks only along paths with no clobbering op or terminator (using a strict allowlist of
   non-clobbering pure ops). Eliminates repeated guards exposed by wider inlining and CFG splicing.
"""
import typing as ta

from ..ir.graphs import Block
from ..ir.graphs import Branch
from ..ir.graphs import Graph
from ..ir.graphs import Jump
from ..ir.graphs import Leave
from ..ir.graphs import Return
from ..ir.graphs import dominators
from ..ir.ops import AllocInstance
from ..ir.ops import BoolNot
from ..ir.ops import BoolOf
from ..ir.ops import BoxBool
from ..ir.ops import BoxFloat
from ..ir.ops import BoxInt
from ..ir.ops import BuildEmptyDict
from ..ir.ops import BuildList
from ..ir.ops import BuildTuple
from ..ir.ops import BytesItem
from ..ir.ops import CallC
from ..ir.ops import CallRecord
from ..ir.ops import Close
from ..ir.ops import Const
from ..ir.ops import ConstBool
from ..ir.ops import ConstFloat
from ..ir.ops import ConstInt
from ..ir.ops import Contains
from ..ir.ops import CopyFreeVars
from ..ir.ops import DictGet
from ..ir.ops import DictItem
from ..ir.ops import Dup
from ..ir.ops import FloatBinary
from ..ir.ops import FloatCompare
from ..ir.ops import GetIter
from ..ir.ops import GuardCell
from ..ir.ops import GuardClassVersion
from ..ir.ops import GuardEmptyDict
from ..ir.ops import GuardFunction
from ..ir.ops import GuardGlobal
from ..ir.ops import GuardIs
from ..ir.ops import GuardNoDict
from ..ir.ops import GuardNoFrameObject
from ..ir.ops import GuardTupleLen
from ..ir.ops import GuardType
from ..ir.ops import GuardUnshadowed
from ..ir.ops import IntBinary
from ..ir.ops import IntCompare
from ..ir.ops import IntToFloat
from ..ir.ops import IsInstanceKnown
from ..ir.ops import IsNone
from ..ir.ops import IsSame
from ..ir.ops import IsSubclassKnown
from ..ir.ops import IsTrue
from ..ir.ops import IsTypeVersion
from ..ir.ops import Item
from ..ir.ops import IterItem
from ..ir.ops import Length
from ..ir.ops import ListAppend
from ..ir.ops import LoadField
from ..ir.ops import LoadGetSet
from ..ir.ops import LoadLocal
from ..ir.ops import LoadStack
from ..ir.ops import LoadTupleItem
from ..ir.ops import MaterializeLocal
from ..ir.ops import Null
from ..ir.ops import Op
from ..ir.ops import ReadGlobal
from ..ir.ops import Release
from ..ir.ops import ResolveMethod
from ..ir.ops import StoreField
from ..ir.ops import StoreListInt
from ..ir.ops import StoreLocal
from ..ir.ops import StrEqual
from ..ir.ops import SwapLocal
from ..ir.ops import Truth
from ..ir.ops import TupleItem
from ..ir.ops import TypeOf
from ..ir.ops import UnboxFloat
from ..ir.ops import UnboxInt
from ..ir.ops import UnpackItem
from ..ir.ops import UnpackList
from ..ir.ops import VirtualBoundMethod
from ..ir.ops import VirtualEmptyDict
from ..ir.ops import VirtualTuple
from ..ir.ops import WeakrefGet
from ..ir.ops import WeakrefNew
from ..ir.values import Value
from ..lifting.tracking import IMMUTABLE_TYPES
from ..profiling.recording import Record
from .base import Pass


##


# Strict allowlist of ops guaranteed never to run Python or mutate types, dicts, globals, cells, or functions.
_NON_CLOBBERING: frozenset[type[Op]] = frozenset({
    LoadLocal,
    LoadStack,
    Const,
    ConstInt,
    ConstFloat,
    ConstBool,
    Null,
    Dup,
    Close,
    StoreLocal,
    SwapLocal,
    MaterializeLocal,
    UnboxInt,
    UnboxFloat,
    IntToFloat,
    BoxInt,
    BoxFloat,
    BoxBool,
    IntBinary,
    FloatBinary,
    IntCompare,
    FloatCompare,
    IsTrue,
    IsNone,
    IsSame,
    IsTypeVersion,
    BoolOf,
    BoolNot,
    StrEqual,
    TypeOf,
    WeakrefGet,
    WeakrefNew,
    Truth,
    Length,
    Item,
    BytesItem,
    DictItem,
    DictGet,
    Contains,
    GetIter,
    IterItem,
    BuildTuple,
    BuildList,
    BuildEmptyDict,
    AllocInstance,
    VirtualTuple,
    VirtualEmptyDict,
    VirtualBoundMethod,
    ResolveMethod,
    ListAppend,
    StoreListInt,
    GuardTupleLen,
    TupleItem,
    UnpackList,
    UnpackItem,
    CopyFreeVars,
    IsInstanceKnown,
    IsSubclassKnown,
    LoadField,
    LoadGetSet,
    LoadTupleItem,
    ReadGlobal,
    GuardType,
    GuardUnshadowed,
    GuardClassVersion,
    GuardNoDict,
    GuardIs,
    GuardGlobal,
    GuardFunction,
    GuardCell,
    GuardEmptyDict,
    GuardNoFrameObject,
    Record,
})

_NON_CLOBBERING_TERMS = (Jump, Branch, Return, Leave)

_GuardKey: ta.TypeAlias = tuple[ta.Any, ...]


def _mutable_guard_key(op: Op) -> _GuardKey | None:
    if isinstance(op, GuardType):
        return ('type', op.args[0], id(op.cls), op.version)
    if isinstance(op, GuardUnshadowed):
        return ('unshadowed', op.args[0], id(op.cls), op.keys_version, op.valid_offset)
    if isinstance(op, GuardClassVersion):
        return ('clsver', op.args[0], op.version)
    if isinstance(op, GuardNoDict):
        return ('nodict', op.args[0], op.offset)
    if isinstance(op, GuardGlobal):
        return ('global', id(op.globals), id(op.builtins), op.global_name, id(op.obj))
    if isinstance(op, GuardFunction):
        return (
            'func', id(op.func), op.version, id(op.code),
            id(op.defaults) if op.defaults is not None else 0,
            id(op.kwdefaults) if op.kwdefaults is not None else 0,
            op.own,
        )
    if isinstance(op, GuardCell):
        return ('cell', id(op.cell), id(op.obj))
    if isinstance(op, GuardEmptyDict):
        return ('emptydict', op.args[0])
    return None


_NON_ESCAPING_USES = (
    GuardType,
    GuardUnshadowed,
    GuardNoDict,
    GuardIs,
    IsTypeVersion,
    IsSame,
    IsNone,
    TypeOf,
    LoadField,
    Close,
)


def _is_non_clobbering(op: Op) -> bool:
    if type(op) in _NON_CLOBBERING:
        return True
    if isinstance(op, (CallC, CallRecord)) and op.pure:
        return True
    return isinstance(op, StoreField) and op.keeps


class EliminateGuards(Pass):
    @property
    def name(self) -> str:
        return 'eliminate-guards'

    def run(self, graph: Graph) -> bool:
        order = graph.reachable()
        changed = self._eliminate_immutable(graph, order)
        if self._eliminate_mutable(order):
            changed = True
        if self._mark_fresh_stores(graph, order):
            changed = True
        return changed

    @staticmethod
    def _eliminate_immutable(graph: Graph, order: list[Block]) -> bool:
        idom = dominators(order)
        children: dict[Block, list[Block]] = {b: [] for b in order}
        for b in order[1:]:
            parent = idom.get(b)
            if parent is not None:
                children[parent].append(b)

        seen_is: set[tuple[Value, int]] = set()
        seen_imm_type: set[tuple[Value, int, int]] = set()
        seen_unbox: dict[tuple[type, Value], Op] = {}
        repl: dict[Value, Value] = {}
        changed = False

        def walk(b: Block) -> None:
            nonlocal changed
            added_is: list[tuple[Value, int]] = []
            added_imm: list[tuple[Value, int, int]] = []
            added_unbox: list[tuple[type, Value]] = []
            kept: list[Op] = []
            for op in b.ops:
                if isinstance(op, GuardIs):
                    k = (op.args[0], id(op.obj))
                    if k in seen_is:
                        changed = True
                        continue
                    seen_is.add(k)
                    added_is.append(k)
                elif isinstance(op, GuardType) and op.cls in IMMUTABLE_TYPES:
                    if op.args[0].type is op.cls:
                        changed = True
                        continue
                    tk = (op.args[0], id(op.cls), op.version)
                    if tk in seen_imm_type:
                        changed = True
                        continue
                    seen_imm_type.add(tk)
                    added_imm.append(tk)
                elif isinstance(op, (UnboxInt, UnboxFloat)) and not op.maybe_null:
                    uk = (type(op), op.args[0])
                    prev = seen_unbox.get(uk)
                    if prev is not None:
                        repl[op] = prev
                        changed = True
                        continue
                    seen_unbox[uk] = op
                    added_unbox.append(uk)
                kept.append(op)
            b.ops = kept
            for child in children[b]:
                walk(child)
            for k in added_is:
                seen_is.discard(k)
            for tk in added_imm:
                seen_imm_type.discard(tk)
            for uk in added_unbox:
                seen_unbox.pop(uk, None)

        walk(order[0])
        if repl:
            graph.replace(repl)
        return changed

    @staticmethod
    def _eliminate_mutable(order: list[Block]) -> bool:
        in_graph = set(order)
        out_facts: dict[Block, set[_GuardKey]] = {}
        changed = False

        for b in order:
            preds = [p for p in b.preds if p in in_graph]
            if not preds:
                facts: set[_GuardKey] = set()
            elif any(p not in out_facts for p in preds):
                facts = set()
            else:
                facts = set(out_facts[preds[0]])
                for p in preds[1:]:
                    facts.intersection_update(out_facts[p])

            kept: list[Op] = []
            for op in b.ops:
                key = _mutable_guard_key(op)
                if key is not None:
                    if key in facts:
                        changed = True
                        continue
                    facts.add(key)
                    kept.append(op)
                else:
                    if not _is_non_clobbering(op):
                        facts.clear()
                    kept.append(op)
            b.ops = kept
            out_facts[b] = facts if isinstance(b.term, _NON_CLOBBERING_TERMS) else set()

        return changed

    @staticmethod
    def _mark_fresh_stores(graph: Graph, order: list[Block]) -> bool:
        """
        Promote inline-values `StoreField(keeps=True)` on a freshly allocated, unescaped `AllocInstance` whose slot
        has not been written yet to `fresh=True` (lock-free store, no old value, dead `Release(Null)` pruned).
        """

        in_graph = set(order)
        out_fresh: dict[Block, dict[AllocInstance, set[int]]] = {}
        fresh_ops: list[tuple[Block, StoreField]] = []

        for b in order:
            preds = [p for p in b.preds if p in in_graph]
            if not preds or any(p not in out_fresh for p in preds):
                cur: dict[AllocInstance, set[int]] = {}
            else:
                first = out_fresh[preds[0]]
                cur = {}
                for inst, offs in first.items():
                    if all(inst in out_fresh[p] for p in preds[1:]):
                        merged = set(offs)
                        for p in preds[1:]:
                            merged.update(out_fresh[p][inst])
                        cur[inst] = merged

            for op in b.ops:
                if isinstance(op, AllocInstance) and op.version:
                    cur[op] = set()
                elif isinstance(op, StoreField) and op.keeps and not op.slot and not op.fresh:
                    owner, val = op.args[0], op.args[1]
                    if isinstance(val, AllocInstance) and val in cur:
                        cur.pop(val, None)
                    if (
                            isinstance(owner, AllocInstance) and owner in cur and
                            op.version == owner.version and op.offset not in cur[owner]
                    ):
                        cur[owner].add(op.offset)
                        fresh_ops.append((b, op))
                else:
                    if not _is_non_clobbering(op):
                        cur.clear()
                    elif cur:
                        for a in op.args:
                            if isinstance(a, AllocInstance) and a in cur and not isinstance(op, _NON_ESCAPING_USES):
                                cur.pop(a, None)

            out_fresh[b] = cur if isinstance(b.term, _NON_CLOBBERING_TERMS) else {}

        if not fresh_ops:
            return False

        repl: dict[Value, Value] = {}
        by_block: dict[Block, set[StoreField]] = {}
        for b, sf in fresh_ops:
            sf.fresh = True
            sf.rep = None
            by_block.setdefault(b, set()).add(sf)
        for b, sfs in by_block.items():
            new_ops: list[Op] = []
            for op in b.ops:
                new_ops.append(op)
                if isinstance(op, StoreField) and op in sfs:
                    null_v = ta.cast(Op, graph.add(Null()))
                    new_ops.append(null_v)
                    repl[op] = null_v
            b.ops = new_ops

        graph.replace(repl)

        for b in order:
            pruned: list[Op] = []
            for op in b.ops:
                if isinstance(op, Release):
                    if isinstance(op.args[0], Null):
                        continue
                    if any(isinstance(a, Null) for a in op.args[1:]):
                        op.args = [op.args[0], *(a for a in op.args[1:] if not isinstance(a, Null))]
                elif isinstance(op, Close) and isinstance(op.args[0], Null):
                    continue
                pruned.append(op)
            b.ops = pruned
        return True
