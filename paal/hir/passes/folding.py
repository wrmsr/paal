"""
Pure constant/identity folding, trivial phi elimination, dead-branch pruning, and pure DCE.

Runs after lifting (and after inlining) so constant arguments and spliced bodies fold away redundant identity/bool
checks, invariant loop phis (such as `for_iter` iterator phis `v = phi init v`), and statically dead branches
without disturbing the synthetic `Branch(ConstBool(True), spliced, resumed)` edges that keep resumed blocks
reachable for the lowering.
"""
import sys
import typing as ta

from ..ir.graphs import Block
from ..ir.graphs import Branch
from ..ir.graphs import Dispatch
from ..ir.graphs import ForIter
from ..ir.graphs import Graph
from ..ir.graphs import Jump
from ..ir.graphs import Leave
from ..ir.graphs import dominators
from ..ir.ops import AllocInstance
from ..ir.ops import BoolNot
from ..ir.ops import BoolOf
from ..ir.ops import BoolToInt
from ..ir.ops import BoxBool
from ..ir.ops import BoxFloat
from ..ir.ops import BoxInt
from ..ir.ops import BuildEmptyDict
from ..ir.ops import BuildList
from ..ir.ops import BuildTuple
from ..ir.ops import Chr
from ..ir.ops import Close
from ..ir.ops import Const
from ..ir.ops import ConstBool
from ..ir.ops import ConstFloat
from ..ir.ops import ConstInt
from ..ir.ops import DeleteField
from ..ir.ops import DictItem
from ..ir.ops import Dup
from ..ir.ops import EnumIdx
from ..ir.ops import FloatAbs
from ..ir.ops import FloatCompare
from ..ir.ops import GuardIs
from ..ir.ops import GuardListOrTuple
from ..ir.ops import GuardType
from ..ir.ops import IntAbs
from ..ir.ops import IntBinary
from ..ir.ops import IntCompare
from ..ir.ops import IntToFloat
from ..ir.ops import IntToStr
from ..ir.ops import IsNone
from ..ir.ops import IsSame
from ..ir.ops import IsTrue
from ..ir.ops import IsTypeVersion
from ..ir.ops import Length
from ..ir.ops import ListAppend
from ..ir.ops import LoadField
from ..ir.ops import LoadLocal
from ..ir.ops import MakeBoundMethod
from ..ir.ops import Null
from ..ir.ops import Op
from ..ir.ops import Ord
from ..ir.ops import RangeIdx
from ..ir.ops import Release
from ..ir.ops import SetFuncAttr
from ..ir.ops import StoreDictItem
from ..ir.ops import StoreListInt
from ..ir.ops import StoreLocal
from ..ir.ops import StrConcat
from ..ir.ops import StrSlice
from ..ir.ops import SwapLocal
from ..ir.ops import Truth
from ..ir.ops import UnboxFloat
from ..ir.ops import UnboxInt
from ..ir.ops import UnboxNumber
from ..ir.ops import VirtualBoundMethod
from ..ir.ops import VirtualDictIter
from ..ir.ops import VirtualEmptyDict
from ..ir.ops import VirtualEnumIter
from ..ir.ops import VirtualRangeIter
from ..ir.ops import VirtualRecord
from ..ir.ops import VirtualSeqIter
from ..ir.ops import VirtualTuple
from ..ir.ops import VirtualTupleIter
from ..ir.values import Value
from ..lifting.tracking import IMMUTABLE_TYPES
from .base import Pass
from .guards import is_non_clobbering


##


_COMPACT_LIMIT = 1 << 59
_is_immortal: ta.Callable[[ta.Any], bool] = getattr(sys, '_is_immortal', lambda obj: False)

_INT_OPS: ta.Mapping[str, ta.Callable[[int, int], bool]] = {
    'lt': lambda a, b: a < b,
    'le': lambda a, b: a <= b,
    'eq': lambda a, b: a == b,
    'ne': lambda a, b: a != b,
    'gt': lambda a, b: a > b,
    'ge': lambda a, b: a >= b,
}

_FLOAT_OPS: ta.Mapping[str, ta.Callable[[float, float], bool]] = {
    'lt': lambda a, b: a < b,
    'le': lambda a, b: a <= b,
    'eq': lambda a, b: a == b,
    'ne': lambda a, b: a != b,
    'gt': lambda a, b: a > b,
    'ge': lambda a, b: a >= b,
}

_INT_ARITH: ta.Mapping[str, ta.Callable[[int, int], int]] = {
    'add': lambda a, b: a + b,
    'sub': lambda a, b: a - b,
    'mul': lambda a, b: a * b,
    'and': lambda a, b: a & b,
    'or': lambda a, b: a | b,
    'xor': lambda a, b: a ^ b,
    'lshift': lambda a, b: a << b,
    'rshift': lambda a, b: a >> b,
    'floordiv': lambda a, b: a // b,
    'mod': lambda a, b: a % b,
    'min': min,
    'max': max,
}

_NEVER_NONE_OPS = (
    BoxInt,
    BoxFloat,
    BoxBool,
    Chr,
    BuildTuple,
    BuildList,
    BuildEmptyDict,
    AllocInstance,
    MakeBoundMethod,
    IntToStr,
    StrConcat,
    StrSlice,
    VirtualTuple,
    VirtualEmptyDict,
    VirtualBoundMethod,
    VirtualRecord,
    VirtualSeqIter,
    VirtualTupleIter,
    VirtualEnumIter,
    VirtualDictIter,
    VirtualRangeIter,
)

# Ops that can release, steal, or overwrite a local slot in a block (invalidates local-span Box(Unbox(x)) reuse).
_BOX_UNBOX_BARRIER = (
    Close,
    Release,
    StoreLocal,
    SwapLocal,
    BuildTuple,
    BuildList,
    ListAppend,
    SetFuncAttr,
    StoreListInt,
    StoreDictItem,
    VirtualSeqIter,
    VirtualTupleIter,
    VirtualEnumIter,
    VirtualDictIter,
)

# Pure, side-effect-free, non-owning ops that can be removed when they have zero uses.
_DEAD_PURE = (
    Const,
    ConstInt,
    ConstFloat,
    ConstBool,
    Null,
    LoadLocal,
    IsSame,
    IsNone,
    IsTrue,
    IsTypeVersion,
    BoolNot,
    BoolToInt,
    IntCompare,
    FloatCompare,
    IntToFloat,
    VirtualTuple,
    VirtualEmptyDict,
    VirtualBoundMethod,
    VirtualRecord,
    EnumIdx,
    RangeIdx,
)


def _resumed_blocks(order: ta.Sequence[Block]) -> set[Block]:
    kept: set[Block] = set()
    for b in order:
        for op in b.ops:
            if op.state is not None and op.state.callee is not None:
                kept.add(op.state.callee.resumed)

        term = b.term
        if isinstance(term, (Leave, ForIter)) and term.state is not None and term.state.callee is not None:
            kept.add(term.state.callee.resumed)

    return kept


def _remove_pred(target: Block, pred: Block) -> None:
    if pred not in target.preds:
        return
    idx = target.preds.index(pred)
    del target.preds[idx]
    for phi in target.phis:
        if idx < len(phi.incoming):
            del phi.incoming[idx]


def _prune_dead_preds(graph: Graph) -> bool:
    reachable = set(graph.reachable())
    changed = False
    for b in reachable:
        keep_indices = [i for i, p in enumerate(b.preds) if p in reachable and b in p.successors()]
        if len(keep_indices) != len(b.preds):
            b.preds = [b.preds[i] for i in keep_indices]
            for phi in b.phis:
                phi.incoming = [phi.incoming[i] for i in keep_indices]
            changed = True

    return changed


def _strip_dup(v: Value) -> Value:
    while isinstance(v, Dup):
        v = v.args[0]
    return v


class FoldConstants(Pass):
    @property
    def name(self) -> str:
        return 'fold-constants'

    def run(self, graph: Graph) -> bool:
        changed = False
        while True:
            step = self._step(graph)
            if not step:
                break
            changed = True

        if self._dedup_consts(graph):
            changed = True
        if self._dce(graph):
            changed = True
        return changed

    @staticmethod
    def _dedup_consts(graph: Graph) -> bool:
        """Deduplicate identical `Const`, `ConstInt`, `ConstBool`, `ConstFloat`, `Null` in dominator preorder."""

        order = graph.reachable()
        idom = dominators(order)
        children: dict[Block, list[Block]] = {b: [] for b in order}
        for b in order[1:]:
            parent = idom.get(b)
            if parent is not None:
                children[parent].append(b)

        seen: dict[tuple[ta.Any, ...], Op] = {}
        repl: dict[Value, Value] = {}
        changed = False

        stack: list[tuple[Block, list[tuple[ta.Any, ...]] | None]] = [(order[0], None)]
        while stack:
            b, undo = stack.pop()
            if undo is not None:
                for uk in undo:
                    del seen[uk]
                continue

            added: list[tuple[ta.Any, ...]] = []
            kept: list[Op] = []
            for op in b.ops:
                k: tuple[ta.Any, ...] | None
                if isinstance(op, Const):
                    k = (Const, id(op.obj), op.type)

                elif isinstance(op, ConstInt):
                    k = (ConstInt, op.value)

                elif isinstance(op, ConstBool):
                    k = (ConstBool, op.value)

                elif isinstance(op, ConstFloat):
                    k = (ConstFloat, id(op.obj))

                elif isinstance(op, Null):
                    k = (Null,)

                else:
                    k = None

                if k is not None:
                    prev = seen.get(k)
                    if prev is not None:
                        repl[op] = prev
                        changed = True
                        continue

                    seen[k] = op
                    added.append(k)

                kept.append(op)

            b.ops = kept
            if added:
                stack.append((b, added))
            for child in reversed(children[b]):
                stack.append((child, None))

        if repl:
            graph.replace(repl)
        return changed

    def _step(self, graph: Graph) -> bool:
        order = graph.reachable()
        resumed = _resumed_blocks(order)
        repl: dict[Value, Value] = {}
        changed = False

        # 1. Simplify trivial phis: phi(v, v, ..., phi) -> v
        for b in order:
            if not b.phis:
                continue
            kept_phis = []
            for phi in b.phis:
                others = {v for v in phi.incoming if v is not phi}
                if len(others) == 1:
                    repl[phi] = next(iter(others))
                    phi.incoming.clear()
                    changed = True
                else:
                    kept_phis.append(phi)

            b.phis = kept_phis

        if repl:
            graph.replace(repl)
            repl.clear()

        # 2. Fold pure constant/identity ops in place
        for b in order:
            new_ops: list[Op] = []
            # UnboxInt/UnboxFloat values whose source object is still guaranteed alive in this block span
            live_unboxes: dict[Op, Value] = {}
            for op in b.ops:
                folded: Value | None = None
                drop_only = False

                if isinstance(op, IsSame):
                    a, c = _strip_dup(op.args[0]), _strip_dup(op.args[1])
                    if a is c:
                        folded = graph.add(ConstBool(value=True))
                        new_ops.append(ta.cast(Op, folded))

                    elif isinstance(a, Const) and isinstance(c, Const):
                        folded = graph.add(ConstBool(value=a.obj is c.obj))
                        new_ops.append(ta.cast(Op, folded))

                elif isinstance(op, IsNone):
                    a = _strip_dup(op.args[0])
                    if isinstance(a, Const):
                        folded = graph.add(ConstBool(value=a.obj is None))
                        new_ops.append(ta.cast(Op, folded))

                    elif isinstance(a, _NEVER_NONE_OPS) or (a.type is not None and a.type is not type(None)):
                        folded = graph.add(ConstBool(value=False))
                        new_ops.append(ta.cast(Op, folded))

                    elif a.type is type(None):
                        folded = graph.add(ConstBool(value=True))
                        new_ops.append(ta.cast(Op, folded))

                elif isinstance(op, StrConcat):
                    stripped = [_strip_dup(a) for a in op.args]
                    if all(isinstance(a, Const) and type(a.obj) is str for a in stripped):
                        parts = [ta.cast(str, ta.cast(Const, a).obj) for a in stripped]
                        if sum(len(p) for p in parts) <= 64:
                            joined = ''.join(parts)
                            graph.pins.append(joined)
                            folded = graph.add(Const(obj=joined, type=str))
                            new_ops.append(ta.cast(Op, folded))

                elif isinstance(op, IntToStr):
                    a = _strip_dup(op.args[0])
                    if isinstance(a, ConstInt):
                        s = str(a.value)
                        graph.pins.append(s)
                        folded = graph.add(Const(obj=s, type=str))
                        new_ops.append(ta.cast(Op, folded))

                    elif isinstance(a, Const) and type(a.obj) is int and abs(a.obj) < (1 << 64):
                        s = str(a.obj)
                        graph.pins.append(s)
                        folded = graph.add(Const(obj=s, type=str))
                        new_ops.append(ta.cast(Op, folded))

                elif isinstance(op, IsTrue):
                    a = op.args[0]
                    if isinstance(a, BoxBool):
                        folded = a.args[0]

                    elif isinstance(a, Const):
                        folded = graph.add(ConstBool(value=a.obj is True))
                        new_ops.append(ta.cast(Op, folded))

                elif isinstance(op, IsTypeVersion):
                    a = op.args[0]
                    if isinstance(a, Const) and type(a.obj) in IMMUTABLE_TYPES:
                        folded = graph.add(ConstBool(value=(type(a.obj) is op.cls)))
                        new_ops.append(ta.cast(Op, folded))

                    elif a.type in IMMUTABLE_TYPES:
                        folded = graph.add(ConstBool(value=(a.type is op.cls)))
                        new_ops.append(ta.cast(Op, folded))

                elif isinstance(op, BoolOf):
                    a = op.args[0]
                    if isinstance(a, BoxBool):
                        folded = a.args[0]

                    elif isinstance(a, Const) and type(a.obj) is bool:
                        folded = graph.add(ConstBool(value=a.obj))
                        new_ops.append(ta.cast(Op, folded))

                elif isinstance(op, BoolNot):
                    a = op.args[0]
                    if isinstance(a, ConstBool):
                        folded = graph.add(ConstBool(value=not a.value))
                        new_ops.append(ta.cast(Op, folded))

                    elif isinstance(a, BoolNot):
                        folded = a.args[0]

                elif isinstance(op, BoolToInt):
                    a = op.args[0]
                    if isinstance(a, ConstBool):
                        folded = graph.add(ConstInt(value=1 if a.value else 0))
                        new_ops.append(ta.cast(Op, folded))

                elif isinstance(op, IntBinary):
                    a, c = op.args
                    if isinstance(a, ConstInt) and isinstance(c, ConstInt):
                        can_fold = (
                            (op.op != 'lshift' or 0 <= c.value < 59) and
                            (op.op != 'rshift' or 0 <= c.value < 63) and
                            (op.op not in ('floordiv', 'mod') or c.value > 0)
                        )
                        if can_fold:
                            res = _INT_ARITH[op.op](a.value, c.value)
                            if -_COMPACT_LIMIT < res < _COMPACT_LIMIT:
                                folded = graph.add(ConstInt(value=res))
                                new_ops.append(ta.cast(Op, folded))

                    elif op.op == 'add':
                        if isinstance(c, ConstInt) and c.value == 0:
                            folded = a

                        elif isinstance(a, ConstInt) and a.value == 0:
                            folded = c

                    elif op.op == 'sub':
                        if isinstance(c, ConstInt) and c.value == 0:
                            folded = a

                        elif a is c:
                            folded = graph.add(ConstInt(value=0))
                            new_ops.append(ta.cast(Op, folded))

                    elif op.op == 'mul':
                        if isinstance(c, ConstInt) and c.value == 1:
                            folded = a

                        elif isinstance(a, ConstInt) and a.value == 1:
                            folded = c

                        elif (isinstance(c, ConstInt) and c.value == 0) or (isinstance(a, ConstInt) and a.value == 0):
                            folded = graph.add(ConstInt(value=0))
                            new_ops.append(ta.cast(Op, folded))

                    elif op.op in ('min', 'max') and a is c:
                        folded = a

                elif isinstance(op, IntAbs):
                    a = op.args[0]
                    if isinstance(a, ConstInt) and -_COMPACT_LIMIT < abs(a.value) < _COMPACT_LIMIT:
                        folded = graph.add(ConstInt(value=abs(a.value)))
                        new_ops.append(ta.cast(Op, folded))

                elif isinstance(op, FloatAbs):
                    a = op.args[0]
                    if isinstance(a, ConstFloat):
                        folded = graph.add(ConstFloat(obj=abs(a.obj)))
                        new_ops.append(ta.cast(Op, folded))

                elif isinstance(op, Ord):
                    a = op.args[0]
                    if isinstance(a, Const) and type(a.obj) in (str, bytes) and len(a.obj) == 1:
                        folded = graph.add(ConstInt(value=ord(a.obj)))
                        new_ops.append(ta.cast(Op, folded))

                elif isinstance(op, IntCompare):
                    a, c = op.args
                    if isinstance(a, ConstInt) and isinstance(c, ConstInt):
                        folded = graph.add(ConstBool(value=_INT_OPS[op.cond](a.value, c.value)))
                        new_ops.append(ta.cast(Op, folded))

                    elif a is c:
                        folded = graph.add(ConstBool(value=(op.cond in ('le', 'eq', 'ge'))))
                        new_ops.append(ta.cast(Op, folded))

                elif isinstance(op, FloatCompare):
                    a, c = op.args
                    if isinstance(a, ConstFloat) and isinstance(c, ConstFloat):
                        folded = graph.add(ConstBool(value=_FLOAT_OPS[op.cond](a.obj, c.obj)))
                        new_ops.append(ta.cast(Op, folded))

                elif isinstance(op, Length):
                    a = op.args[0]
                    if isinstance(a, BuildTuple):
                        folded = graph.add(ConstInt(value=len(a.args)))
                        new_ops.append(ta.cast(Op, folded))

                    elif isinstance(a, Const) and type(a.obj) in (str, bytes, tuple, frozenset):
                        n = len(a.obj)
                        if n < _COMPACT_LIMIT:
                            folded = graph.add(ConstInt(value=n))
                            new_ops.append(ta.cast(Op, folded))

                elif isinstance(op, UnboxInt) and not op.maybe_null:
                    a = op.args[0]
                    if isinstance(a, BoxInt):
                        folded = a.args[0]

                    elif isinstance(a, Const) and type(a.obj) is int and -_COMPACT_LIMIT < a.obj < _COMPACT_LIMIT:
                        folded = graph.add(ConstInt(value=a.obj))
                        new_ops.append(ta.cast(Op, folded))

                    else:
                        live_unboxes[op] = a

                elif isinstance(op, IntToFloat):
                    a = op.args[0]
                    if isinstance(a, ConstInt):
                        # Never let QBE see `sltof <immediate>` (amd64 emits a `.Lfp0` PC32 relocation).
                        fobj = float(a.value)
                        graph.pins.append(fobj)
                        folded = graph.add(ConstFloat(obj=fobj))
                        new_ops.append(ta.cast(Op, folded))

                elif isinstance(op, UnboxFloat) and not op.maybe_null:
                    a = op.args[0]
                    if isinstance(a, BoxFloat):
                        folded = a.args[0]
                    else:
                        live_unboxes[op] = a

                elif isinstance(op, UnboxNumber):
                    a = op.args[0]
                    if isinstance(a, BoxFloat):
                        folded = a.args[0]

                    elif isinstance(a, BoxInt):
                        iv = a.args[0]
                        if isinstance(iv, ConstInt):
                            fobj = float(iv.value)
                            graph.pins.append(fobj)
                            folded = graph.add(ConstFloat(obj=fobj))
                        else:
                            folded = graph.add(IntToFloat(args=[iv]))

                        new_ops.append(ta.cast(Op, folded))

                    elif isinstance(a, Const) and type(a.obj) is float:
                        folded = graph.add(ConstFloat(obj=a.obj))
                        new_ops.append(ta.cast(Op, folded))

                    elif isinstance(a, Const) and type(a.obj) is int and -_COMPACT_LIMIT < a.obj < _COMPACT_LIMIT:
                        fobj = float(a.obj)
                        graph.pins.append(fobj)
                        folded = graph.add(ConstFloat(obj=fobj))
                        new_ops.append(ta.cast(Op, folded))

                elif isinstance(op, BoxInt):
                    a = op.args[0]
                    if isinstance(a, UnboxInt) and a in live_unboxes:
                        folded = graph.add(Dup(args=[live_unboxes[a]], type=int))
                        new_ops.append(ta.cast(Op, folded))

                elif isinstance(op, BoxFloat):
                    a = op.args[0]
                    if isinstance(a, UnboxFloat) and a in live_unboxes:
                        folded = graph.add(Dup(args=[live_unboxes[a]], type=float))
                        new_ops.append(ta.cast(Op, folded))

                elif isinstance(op, Close):
                    a = op.args[0]
                    if isinstance(a, (Null, BoxBool)) or (isinstance(a, Const) and _is_immortal(a.obj)):
                        drop_only = True

                elif isinstance(op, GuardIs):
                    a = op.args[0]
                    if isinstance(a, Const) and a.obj is op.obj:
                        drop_only = True

                elif isinstance(op, GuardType):
                    a = _strip_dup(op.args[0])
                    if (a.type is op.cls or op.args[0].type is op.cls) and op.cls in IMMUTABLE_TYPES:
                        drop_only = True

                elif isinstance(op, GuardListOrTuple):
                    a = _strip_dup(op.args[0])
                    if a.type in (list, tuple) or op.args[0].type in (list, tuple):
                        drop_only = True

                elif isinstance(op, Truth):
                    a = _strip_dup(op.args[0])
                    if isinstance(a, BuildTuple):
                        folded = graph.add(ConstBool(value=bool(a.args)))
                        new_ops.append(ta.cast(Op, folded))

                    elif isinstance(a, BoxInt):
                        ci0 = ta.cast(Op, graph.add(ConstInt(value=0)))
                        new_ops.append(ci0)
                        folded = graph.add(IntCompare(cond='ne', args=[a.args[0], ci0]))
                        new_ops.append(ta.cast(Op, folded))

                    elif isinstance(a, Const) and type(a.obj) in (int, bool, str, bytes, tuple, frozenset, type(None)):
                        folded = graph.add(ConstBool(value=bool(a.obj)))
                        new_ops.append(ta.cast(Op, folded))

                if folded is not None:
                    repl[op] = folded
                    changed = True

                elif drop_only:
                    changed = True

                else:
                    new_ops.append(op)
                    if isinstance(op, _BOX_UNBOX_BARRIER) or not is_non_clobbering(op):
                        live_unboxes.clear()

            b.ops = new_ops

        if repl:
            graph.replace(repl)
            repl.clear()

        # 3. Prune constant branches and jump-thread empty `phi(ConstBool) -> Branch` joins
        #    (preserving synthetic `resumed` keep-alive edges and Dispatch/Landing entry blocks).
        pruned_cfg = False
        for b in order:
            term = b.term
            if isinstance(term, Branch) and isinstance(term.cond, ConstBool):
                live = term.then if term.cond.value else term.orelse
                dead = term.orelse if term.cond.value else term.then
                if dead in resumed:
                    continue
                b.term = Jump(target=live)
                if dead is not live:
                    _remove_pred(dead, b)
                pruned_cfg = True
                changed = True

        if pruned_cfg:
            _prune_dead_preds(graph)
            order = graph.reachable()

        if self._thread_bool_phis(graph, order, resumed):
            changed = True

        return changed

    @staticmethod
    def _thread_bool_phis(graph: Graph, order: list[Block], resumed: set[Block]) -> bool:
        """
        Thread `Jump -> empty block with single phi(ConstBool, ...) -> Branch(phi)` directly to `then`/`orelse`
        (e.g. polymorphic `TO_BOOL` joins before `if obj:`), exposing dominated `LoadField` / `GuardType` reuse.
        """

        protected: set[Block] = set(resumed)
        protected.add(graph.entry)
        for b in order:
            if isinstance(b.term, Dispatch):
                protected.add(b.term.start)
                protected.update(r.block for r in b.term.resumes)
                protected.update(r.block for r in b.term.handlers)

            for op in b.ops:
                if isinstance(op, (LoadField, DeleteField, DictItem)) and op.landing is not None:
                    protected.add(op.landing.entry)

        # Count uses of every phi across the reachable graph.
        phi_uses: dict[Value, int] = {}
        for b in order:
            for p in b.phis:
                for v in p.incoming:
                    phi_uses[v] = phi_uses.get(v, 0) + 1

            for op in b.ops:
                for v in op.operands():
                    phi_uses[v] = phi_uses.get(v, 0) + 1

            if b.term is not None:
                for v in b.term.operands():
                    phi_uses[v] = phi_uses.get(v, 0) + 1

        threaded = False
        for b in order:
            if b in protected or b.ops or len(b.phis) != 1:
                continue
            term = b.term
            if not isinstance(term, Branch):
                continue
            phi = b.phis[0]
            if term.cond is not phi or phi_uses.get(phi, 0) != 1:
                continue
            if term.then is b or term.orelse is b or term.then is term.orelse:
                continue
            if term.then in resumed or term.orelse in resumed:
                continue
            if len(b.preds) != len(phi.incoming):
                continue
            keep_preds: list[Block] = []
            keep_inc: list[Value] = []
            moved_any = False
            for pred, inc in zip(b.preds, phi.incoming):
                if isinstance(pred.term, Jump) and pred.term.target is b and isinstance(inc, ConstBool):
                    tgt = term.then if inc.value else term.orelse
                    if pred not in tgt.preds and b in tgt.preds:
                        bi = tgt.preds.index(b)
                        pred.term = Jump(target=tgt)
                        tgt.preds.append(pred)
                        for tphi in tgt.phis:
                            tphi.incoming.append(tphi.incoming[bi])
                        moved_any = True
                        continue

                keep_preds.append(pred)
                keep_inc.append(inc)

            if not moved_any:
                continue
            b.preds = keep_preds
            phi.incoming = keep_inc
            if not b.preds:
                _remove_pred(term.then, b)
                _remove_pred(term.orelse, b)

            threaded = True

        if threaded:
            _prune_dead_preds(graph)
        return threaded

    @staticmethod
    def _dce(graph: Graph) -> bool:
        changed = False
        while True:
            order = graph.reachable()
            used: set[Value] = set()
            non_close_used: set[Value] = set()
            for b in order:
                for phi in b.phis:
                    for v in phi.incoming:
                        if v is not phi:
                            used.add(v)
                            non_close_used.add(v)

                for op in b.ops:
                    used.update(op.operands())
                    if not isinstance(op, Close):
                        non_close_used.update(op.operands())

                if b.term is not None:
                    used.update(b.term.operands())
                    non_close_used.update(b.term.operands())

            dead_boxes: set[Value] = {
                op
                for b in order
                for op in b.ops
                if isinstance(op, (BoxInt, BoxFloat)) and op not in non_close_used
            }
            step = False
            for b in order:
                if b.phis:
                    kept_phis = [phi for phi in b.phis if phi in used]
                    if len(kept_phis) != len(b.phis):
                        for phi in b.phis:
                            if phi not in used:
                                phi.incoming.clear()

                        b.phis = kept_phis
                        step = True

                kept = [
                    op for op in b.ops
                    if not (isinstance(op, _DEAD_PURE) and op not in used) and
                    op not in dead_boxes and
                    not (isinstance(op, Close) and op.args[0] in dead_boxes)
                ]
                if len(kept) != len(b.ops):
                    b.ops = kept
                    step = True

            if not step:
                break
            changed = True

        return changed
