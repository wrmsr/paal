"""
Pure constant/identity folding, trivial phi elimination, dead-branch pruning, and pure DCE.

Runs after lifting (and after inlining) so constant arguments and spliced bodies fold away redundant identity/bool
checks, invariant loop phis (such as `for_iter` iterator phis `v = phi init v`), and statically dead branches
without disturbing the synthetic `Branch(ConstBool(True), spliced, resumed)` edges that keep resumed blocks
reachable for the lowering.
"""
import math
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
from ..ir.ops import ArrayBuf
from ..ir.ops import ArrayLen
from ..ir.ops import BoolNot
from ..ir.ops import BoolOf
from ..ir.ops import BoolToInt
from ..ir.ops import BoxBool
from ..ir.ops import BoxFloat
from ..ir.ops import BoxInt
from ..ir.ops import BuildDict
from ..ir.ops import BuildEmptyDict
from ..ir.ops import BuildEmptySet
from ..ir.ops import BuildList
from ..ir.ops import BuildTuple
from ..ir.ops import ByteArraySlice
from ..ir.ops import BytesConcat
from ..ir.ops import BytesSlice
from ..ir.ops import BytesSliceToInt
from ..ir.ops import BytesToInt
from ..ir.ops import CallRecord
from ..ir.ops import CheckBreaker
from ..ir.ops import Chr
from ..ir.ops import Close
from ..ir.ops import Const
from ..ir.ops import ConstBool
from ..ir.ops import ConstFloat
from ..ir.ops import ConstInt
from ..ir.ops import Contains
from ..ir.ops import ContainsDictInt
from ..ir.ops import ContainsSetInt
from ..ir.ops import DeleteField
from ..ir.ops import DictGet
from ..ir.ops import DictItem
from ..ir.ops import Dup
from ..ir.ops import EnumIdx
from ..ir.ops import FloatAbs
from ..ir.ops import FloatBinary
from ..ir.ops import FloatCompare
from ..ir.ops import FloatToInt
from ..ir.ops import Generic
from ..ir.ops import GuardCFunction
from ..ir.ops import GuardIs
from ..ir.ops import GuardListOrTuple
from ..ir.ops import GuardType
from ..ir.ops import IntAbs
from ..ir.ops import IntBinary
from ..ir.ops import IntBitCount
from ..ir.ops import IntBitLength
from ..ir.ops import IntCompare
from ..ir.ops import IntToFloat
from ..ir.ops import IntToStr
from ..ir.ops import IsNone
from ..ir.ops import IsSame
from ..ir.ops import IsTrue
from ..ir.ops import IsTypeVersion
from ..ir.ops import Item
from ..ir.ops import Length
from ..ir.ops import ListAppend
from ..ir.ops import ListToTuple
from ..ir.ops import LoadField
from ..ir.ops import LoadLocal
from ..ir.ops import MakeBoundMethod
from ..ir.ops import MaterializeLocal
from ..ir.ops import Null
from ..ir.ops import Op
from ..ir.ops import Ord
from ..ir.ops import RangeIdx
from ..ir.ops import Release
from ..ir.ops import SetAdd
from ..ir.ops import SetDiscard
from ..ir.ops import SetFuncAttr
from ..ir.ops import StoreDictItem
from ..ir.ops import StoreListInt
from ..ir.ops import StoreLocal
from ..ir.ops import StrConcat
from ..ir.ops import StrEqual
from ..ir.ops import StrOrdItem
from ..ir.ops import StrRepeat
from ..ir.ops import StrSlice
from ..ir.ops import StructPack
from ..ir.ops import StructUnpackBytes
from ..ir.ops import SwapLocal
from ..ir.ops import Truth
from ..ir.ops import TupleConcat
from ..ir.ops import TupleSlice
from ..ir.ops import TupleSplice
from ..ir.ops import TypeOf
from ..ir.ops import UnboxFloat
from ..ir.ops import UnboxInt
from ..ir.ops import UnboxIntIndex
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
from ..ir.states import CalleeFrame
from ..ir.states import FrameState
from ..ir.states import StackEntry
from ..ir.values import Phi
from ..ir.values import Value
from ..lifting.tracking import IMMUTABLE_TYPES
from .base import Pass
from .guards import is_non_clobbering


##


_COMPACT_LIMIT = 1 << 59
_EXACT_FLOAT_INT = 1 << 53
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
    BuildDict,
    BuildEmptyDict,
    BuildEmptySet,
    AllocInstance,
    MakeBoundMethod,
    IntToStr,
    StrConcat,
    StrRepeat,
    StrSlice,
    BytesConcat,
    BytesSlice,
    StructPack,
    ByteArraySlice,
    ListToTuple,
    TupleConcat,
    TupleSlice,
    TupleSplice,
    VirtualTuple,
    VirtualList,
    VirtualDict,
    VirtualEmptyDict,
    VirtualBoundMethod,
    VirtualRecord,
    VirtualSeqIter,
    VirtualTupleIter,
    VirtualEnumIter,
    VirtualDictIter,
    VirtualSetIter,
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
    BuildDict,
    ListAppend,
    SetFuncAttr,
    StoreListInt,
    StoreDictItem,
    VirtualSeqIter,
    VirtualTupleIter,
    VirtualEnumIter,
    VirtualDictIter,
    VirtualSetIter,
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
    VirtualTuple,
    VirtualList,
    VirtualDict,
    VirtualEmptyDict,
    VirtualBoundMethod,
    VirtualRecord,
    EnumIdx,
    RangeIdx,
    ArrayBuf,
    ArrayLen,
    StructUnpackBytes,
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


_DISJOINT_IMMUTABLE_TYPES = IMMUTABLE_TYPES | frozenset({object})

_FRESH_UNIQUE_ALLOC_OPS: tuple[type[Op], ...] = (
    AllocInstance,
    BuildList,
    BuildDict,
    BuildEmptyDict,
    BuildEmptySet,
    MakeBoundMethod,
)


def _strip_dup(v: Value) -> Value:
    while isinstance(v, Dup):
        v = v.args[0]
    return v


def _state_has_ctor_inst(st: FrameState, v: Value) -> bool:
    cf: CalleeFrame | None = st.callee
    while cf is not None:
        if cf.ctor_inst is v:
            return True
        cf = cf.parent

    return False


def _replace_callee_val(cf: CalleeFrame, old: Value, new: Value) -> CalleeFrame:
    return CalleeFrame(
        cf.func,
        cf.instr,
        tuple(new if v is old else v for v in cf.locals),
        tuple(
            StackEntry(new, False, None, False) if e.value is old else e
            for e in cf.stack
        ),
        cf.resumed,
        cf.done,
        cf.window,
        cf.quiet,
        _replace_callee_val(cf.parent, old, new) if cf.parent is not None else None,
        cf.next_offset,
        cf.push_null,
        cf.ctor_inst,
        cf.discard_result,
    )


def _replace_state_val(st: FrameState, old: Value, new: Value) -> FrameState:
    if not any(v is old for v in st.values()):
        return st

    return FrameState(
        st.instr,
        tuple(
            StackEntry(new, False, None, False) if e.value is old else e
            for e in st.stack
        ),
        st.pending,
        st.live,
        tuple(v for v in st.drops if v is not old),
        _replace_callee_val(st.callee, old, new) if st.callee is not None else None,
    )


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

        if self._fuse_strings_and_bytes(graph):
            changed = True
        if self._dedup_consts(graph):
            changed = True
        if self._dce(graph):
            changed = True
        return changed

    @staticmethod
    def _fuse_strings_and_bytes(graph: Graph) -> bool:
        """
        Wave 2 pure string/bytes fusions (100% FrameState-exact on all leave sites):
        1. `BytesSlice(b, lo, hi, state=s0)` + optional `GuardCFunction` + `BytesToInt(big)` + kill ->
           moved `GuardCFunction(..., state=s0)` + `BytesSliceToInt(b, lo, hi, state=s0)` (zero slice allocation!).
        2. `Item('str', s, i, state=s0)` consumed solely by `Ord` and/or `StrEqual(..., Const(1-char))` + kills ->
           single `StrOrdItem(s, i, state=s0)` + `IntCompare` (zero 1-char string singleton lookup or Close!).
        """

        if graph.observed:
            return False

        order = graph.reachable()
        changed = False
        repl: dict[Value, Value] = {}

        # Count uses of every value outside `Close`/`Release(non-observed)` and check FrameState/Phi/Term mentions.
        phi_or_term_used: set[Value] = set()
        for b in order:
            for phi in b.phis:
                phi_or_term_used.update(phi.incoming)
            if b.term is not None:
                phi_or_term_used.update(b.term.operands())

        for b in order:
            # --- 1. Fuse `BytesSlice` -> `BytesToInt` into `BytesSliceToInt` ---

            i = 0
            while i < len(b.ops):
                op = b.ops[i]
                if not isinstance(op, BytesSlice) or op.state is None or op in phi_or_term_used:
                    i += 1
                    continue

                # Scan forward in `b` for optional pure `GuardCFunction` (args independent of `op`) then `BytesToInt`.
                j = i + 1
                guards_between: list[GuardCFunction] = []
                bti: BytesToInt | None = None
                while j < len(b.ops):
                    nxt = b.ops[j]
                    if isinstance(nxt, GuardCFunction) and nxt.args[0] is not op:
                        guards_between.append(nxt)
                        j += 1
                        continue

                    if isinstance(nxt, BytesToInt) and nxt.args[0] is op:
                        bti = nxt
                        break

                    break

                if bti is None:
                    i += 1
                    continue

                # Verify `op` is used nowhere else in the graph except `bti`, `guards_between` states, and kills.
                allowed = {op, bti, *guards_between}
                kills: list[Op] = []
                bad = False
                for ob in order:
                    for o in ob.ops:
                        if o in allowed:
                            continue

                        if any(a is op for a in o.args):
                            if (
                                (isinstance(o, Close) and len(o.args) == 1) or
                                (
                                    isinstance(o, Release) and not o.observed and len(o.args) == 1 and
                                    (o.state is None or not any(sv is op for sv in o.state.values()))
                                )
                            ):
                                kills.append(o)
                            else:
                                bad = True
                                break

                        if o.state is not None and any(sv is op for sv in o.state.values()):
                            bad = True
                            break

                    if bad:
                        break

                if bad:
                    i += 1
                    continue

                # Commit: move `guards_between` to `op.state`, replace `op`+`bti` with `BytesSliceToInt`,
                # and drop `kills`.
                sl_state = op.state
                for g in guards_between:
                    g.state = sl_state

                fused = ta.cast(Op, graph.add(graph.arena.alloc(
                    BytesSliceToInt,
                    big_endian=bti.big_endian,
                    none_mask=op.none_mask,
                    args=list(op.args),
                    state=sl_state,
                )))
                repl[bti] = fused
                b.ops[i:j + 1] = [*guards_between, fused]
                kill_set = set(kills)
                for ob in order:
                    if any(o in kill_set for o in ob.ops):
                        ob.ops = [o for o in ob.ops if o not in kill_set]

                changed = True
                i += len(guards_between) + 1

            # --- 2. Fuse `Item('str', s, idx)` consumed solely by `Ord` / `StrEqual(1-char)` into `StrOrdItem` ---

            i = 0
            while i < len(b.ops):
                op = b.ops[i]
                if not (isinstance(op, Item) and op.kind is str and op.state is not None) or op in phi_or_term_used:
                    i += 1
                    continue

                consumers: list[tuple[Block, Op]] = []
                kills2: list[Op] = []
                bad2 = False
                for ob in order:
                    for o in ob.ops:
                        if o is op:
                            continue

                        if any(a is op for a in o.args):
                            if isinstance(o, Ord) and o.args[0] is op:
                                consumers.append((ob, o))

                            elif isinstance(o, StrEqual):
                                a0, a1 = o.args[0], o.args[1]
                                other = a1 if a0 is op else a0
                                if (
                                    a0 is not a1 and
                                    isinstance(other, Const) and
                                    type(other.obj) is str and
                                    len(other.obj) == 1
                                ):
                                    consumers.append((ob, o))
                                else:
                                    bad2 = True
                                    break

                            elif (
                                (isinstance(o, Close) and len(o.args) == 1) or
                                (
                                    isinstance(o, Release) and
                                    not o.observed and
                                    len(o.args) == 1 and
                                    (o.state is None or not any(sv is op for sv in o.state.values()))
                                )
                            ):
                                kills2.append(o)

                            else:
                                bad2 = True
                                break

                        if o.state is not None and any(sv is op for sv in o.state.values()):
                            # Only allow `Ord` consumer's own FrameState (which is being deleted!).
                            if not (isinstance(o, Ord) and o.args[0] is op):
                                bad2 = True
                                break

                    if bad2:
                        break

                if bad2 or not consumers:
                    i += 1
                    continue

                ord_op = ta.cast(Op, graph.add(graph.arena.alloc(StrOrdItem, args=list(op.args), state=op.state)))
                b.ops[i] = ord_op
                kill_set2 = set(kills2)
                for ob, cons in consumers:
                    if isinstance(cons, Ord):
                        repl[cons] = ord_op
                        kill_set2.add(cons)

                    elif isinstance(cons, StrEqual):
                        other = cons.args[1] if cons.args[0] is op else cons.args[0]
                        if not isinstance(other, Const) or not isinstance(other.obj, str):
                            continue
                        ci = ta.cast(Op, graph.add(graph.arena.alloc(ConstInt, value=ord(other.obj))))
                        cmp_op = ta.cast(Op, graph.add(graph.arena.alloc(
                            IntCompare,
                            cond='ne' if cons.negate else 'eq',
                            args=[ord_op, ci],
                        )))
                        c_idx = ob.ops.index(cons)
                        ob.ops[c_idx:c_idx + 1] = [ci, cmp_op]
                        repl[cons] = cmp_op

                for ob in order:
                    if any(o in kill_set2 for o in ob.ops):
                        ob.ops = [o for o in ob.ops if o not in kill_set2]

                changed = True
                i += 1

        if repl:
            graph.replace(repl)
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

        # 1b. Infer immutable exact types on REF phis whose incoming values all agree (unlocks `TypeOf` /
        # `IsTypeVersion` / `GuardType` folding and subsequent Phi unboxing in loops like `phicls`).
        phi_types: dict[Phi, type] = {}
        while True:
            t_changed = False
            for b in order:
                for phi in b.phis:
                    if phi.rep is not Rep.REF or phi.type is not None or phi in phi_types or not phi.incoming:
                        continue
                    inferred: type | None = None
                    ok = True
                    for v in phi.incoming:
                        if v is phi:
                            continue
                        sv = _strip_dup(v)
                        vt: type | None
                        if sv.type is not None:
                            vt = sv.type
                        elif isinstance(sv, Const):
                            vt = type(sv.obj)
                        elif isinstance(sv, Phi):
                            vt = phi_types.get(sv)
                        else:
                            vt = None
                        if vt not in IMMUTABLE_TYPES:
                            ok = False
                            break
                        if inferred is None:
                            inferred = vt
                        elif inferred is not vt:
                            ok = False
                            break
                    if ok and inferred is not None:
                        phi_types[phi] = inferred
                        t_changed = True
            if not t_changed:
                break
        if phi_types:
            for phi, pt in phi_types.items():
                phi.type = pt
            changed = True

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
                        folded = graph.add(graph.arena.alloc(ConstBool, value=True))
                        new_ops.append(ta.cast(Op, folded))

                    elif isinstance(a, Const) and isinstance(c, Const):
                        folded = graph.add(graph.arena.alloc(ConstBool, value=a.obj is c.obj))
                        new_ops.append(ta.cast(Op, folded))

                    else:
                        ta_ = type(a.obj) if isinstance(a, Const) else a.type
                        tc_ = type(c.obj) if isinstance(c, Const) else c.type
                        disjoint_types = (
                            ta_ is not None and
                            tc_ is not None and
                            ta_ is not tc_ and
                            (ta_ in _DISJOINT_IMMUTABLE_TYPES or tc_ in _DISJOINT_IMMUTABLE_TYPES)
                        )
                        fresh_vs_const = (
                            (isinstance(a, _FRESH_UNIQUE_ALLOC_OPS) and isinstance(c, Const)) or
                            (isinstance(c, _FRESH_UNIQUE_ALLOC_OPS) and isinstance(a, Const))
                        )
                        if disjoint_types or fresh_vs_const:
                            folded = graph.add(graph.arena.alloc(ConstBool, value=False))
                            new_ops.append(ta.cast(Op, folded))

                elif isinstance(op, IsNone):
                    a = _strip_dup(op.args[0])
                    if isinstance(a, Const):
                        folded = graph.add(graph.arena.alloc(ConstBool, value=a.obj is None))
                        new_ops.append(ta.cast(Op, folded))

                    elif isinstance(a, _NEVER_NONE_OPS) or (a.type is not None and a.type is not type(None)):
                        folded = graph.add(graph.arena.alloc(ConstBool, value=False))
                        new_ops.append(ta.cast(Op, folded))

                    elif a.type is type(None):
                        folded = graph.add(graph.arena.alloc(ConstBool, value=True))
                        new_ops.append(ta.cast(Op, folded))

                elif isinstance(op, StrConcat):
                    stripped = [_strip_dup(a) for a in op.args]
                    if all(isinstance(a, Const) and type(a.obj) is str for a in stripped):
                        parts = [ta.cast(str, ta.cast(Const, a).obj) for a in stripped]
                        if sum(len(p) for p in parts) <= 64:
                            joined = ''.join(parts)
                            graph.pins.append(joined)
                            folded = graph.add(graph.arena.alloc(Const, obj=joined, type=str))
                            new_ops.append(ta.cast(Op, folded))

                elif isinstance(op, BytesConcat):
                    stripped_b = [_strip_dup(a) for a in op.args]
                    if all(isinstance(a, Const) and type(a.obj) is bytes for a in stripped_b):
                        bparts = [ta.cast(bytes, ta.cast(Const, a).obj) for a in stripped_b]
                        if sum(len(p) for p in bparts) <= 64:
                            bjoined = b''.join(bparts)
                            graph.pins.append(bjoined)
                            folded = graph.add(graph.arena.alloc(Const, obj=bjoined, type=bytes))
                            new_ops.append(ta.cast(Op, folded))

                elif isinstance(op, IntToStr):
                    a = _strip_dup(op.args[0])
                    if isinstance(a, ConstInt):
                        s = str(a.value)
                        graph.pins.append(s)
                        folded = graph.add(graph.arena.alloc(Const, obj=s, type=str))
                        new_ops.append(ta.cast(Op, folded))

                    elif isinstance(a, Const) and type(a.obj) is int and abs(a.obj) < (1 << 64):
                        s = str(a.obj)
                        graph.pins.append(s)
                        folded = graph.add(graph.arena.alloc(Const, obj=s, type=str))
                        new_ops.append(ta.cast(Op, folded))

                elif isinstance(op, IsTrue):
                    a = op.args[0]
                    if isinstance(a, BoxBool):
                        folded = a.args[0]

                    elif isinstance(a, Const):
                        folded = graph.add(graph.arena.alloc(ConstBool, value=a.obj is True))
                        new_ops.append(ta.cast(Op, folded))

                elif isinstance(op, IsTypeVersion):
                    a = op.args[0]
                    if isinstance(a, Const) and type(a.obj) in IMMUTABLE_TYPES:
                        folded = graph.add(graph.arena.alloc(ConstBool, value=(type(a.obj) is op.cls)))
                        new_ops.append(ta.cast(Op, folded))

                    elif a.type in IMMUTABLE_TYPES:
                        folded = graph.add(graph.arena.alloc(ConstBool, value=(a.type is op.cls)))
                        new_ops.append(ta.cast(Op, folded))

                elif isinstance(op, TypeOf):
                    a = _strip_dup(op.args[0])
                    t_of = a.type if a.type is not None else (type(a.obj) if isinstance(a, Const) else None)
                    if t_of in IMMUTABLE_TYPES and _is_immortal(t_of):
                        graph.pins.append(t_of)
                        folded = graph.add(graph.arena.alloc(Const, obj=t_of, type=type))
                        new_ops.append(ta.cast(Op, folded))

                elif isinstance(op, BoolOf):
                    a = op.args[0]
                    if isinstance(a, BoxBool):
                        folded = a.args[0]

                    elif isinstance(a, Const) and type(a.obj) is bool:
                        folded = graph.add(graph.arena.alloc(ConstBool, value=a.obj))
                        new_ops.append(ta.cast(Op, folded))

                elif isinstance(op, BoolNot):
                    a = op.args[0]
                    if isinstance(a, ConstBool):
                        folded = graph.add(graph.arena.alloc(ConstBool, value=not a.value))
                        new_ops.append(ta.cast(Op, folded))

                    elif isinstance(a, BoolNot):
                        folded = a.args[0]

                elif isinstance(op, BoolToInt):
                    a = op.args[0]
                    if isinstance(a, ConstBool):
                        folded = graph.add(graph.arena.alloc(ConstInt, value=1 if a.value else 0))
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
                                folded = graph.add(graph.arena.alloc(ConstInt, value=res))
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
                            folded = graph.add(graph.arena.alloc(ConstInt, value=0))
                            new_ops.append(ta.cast(Op, folded))

                    elif op.op == 'mul':
                        if isinstance(c, ConstInt) and c.value == 1:
                            folded = a

                        elif isinstance(a, ConstInt) and a.value == 1:
                            folded = c

                        elif (isinstance(c, ConstInt) and c.value == 0) or (isinstance(a, ConstInt) and a.value == 0):
                            folded = graph.add(graph.arena.alloc(ConstInt, value=0))
                            new_ops.append(ta.cast(Op, folded))

                    elif op.op in ('min', 'max') and a is c:
                        folded = a

                elif isinstance(op, IntAbs):
                    a = op.args[0]
                    if isinstance(a, ConstInt) and -_COMPACT_LIMIT < abs(a.value) < _COMPACT_LIMIT:
                        folded = graph.add(graph.arena.alloc(ConstInt, value=abs(a.value)))
                        new_ops.append(ta.cast(Op, folded))

                elif isinstance(op, FloatAbs):
                    a = op.args[0]
                    if isinstance(a, ConstFloat):
                        folded = graph.add(graph.arena.alloc(ConstFloat, obj=abs(a.obj)))
                        new_ops.append(ta.cast(Op, folded))

                elif isinstance(op, Ord):
                    a = op.args[0]
                    if isinstance(a, Const) and type(a.obj) in (str, bytes) and len(a.obj) == 1:
                        folded = graph.add(graph.arena.alloc(ConstInt, value=ord(a.obj)))
                        new_ops.append(ta.cast(Op, folded))

                elif isinstance(op, IntCompare):
                    a, c = op.args
                    if isinstance(a, ConstInt) and isinstance(c, ConstInt):
                        folded = graph.add(graph.arena.alloc(ConstBool, value=_INT_OPS[op.cond](a.value, c.value)))
                        new_ops.append(ta.cast(Op, folded))

                    elif a is c:
                        folded = graph.add(graph.arena.alloc(ConstBool, value=(op.cond in ('le', 'eq', 'ge'))))
                        new_ops.append(ta.cast(Op, folded))

                elif isinstance(op, FloatCompare):
                    a, c = op.args
                    if isinstance(a, ConstFloat) and isinstance(c, ConstFloat):
                        folded = graph.add(graph.arena.alloc(ConstBool, value=_FLOAT_OPS[op.cond](a.obj, c.obj)))
                        new_ops.append(ta.cast(Op, folded))

                elif isinstance(op, Length):
                    a = op.args[0]
                    if isinstance(a, BuildTuple):
                        folded = graph.add(graph.arena.alloc(ConstInt, value=len(a.args)))
                        new_ops.append(ta.cast(Op, folded))

                    elif isinstance(a, Const) and type(a.obj) in (str, bytes, tuple, frozenset):
                        n = len(a.obj)
                        if n < _COMPACT_LIMIT:
                            folded = graph.add(graph.arena.alloc(ConstInt, value=n))
                            new_ops.append(ta.cast(Op, folded))

                elif isinstance(op, UnboxInt) and not op.maybe_null:
                    a = op.args[0]
                    if isinstance(a, BoxInt):
                        folded = a.args[0]

                    elif isinstance(a, MaterializeLocal) and len(a.args) == 1 and a.args[0].rep is Rep.INT:
                        folded = a.args[0]

                    elif isinstance(a, Const) and type(a.obj) is int and -_COMPACT_LIMIT < a.obj < _COMPACT_LIMIT:
                        folded = graph.add(graph.arena.alloc(ConstInt, value=a.obj))
                        new_ops.append(ta.cast(Op, folded))

                    else:
                        live_unboxes[op] = a

                elif isinstance(op, UnboxIntIndex) and (op.cls is None or op.cls is int):
                    a = op.args[0]
                    if isinstance(a, BoxInt):
                        folded = a.args[0]

                    elif isinstance(a, MaterializeLocal) and len(a.args) == 1 and a.args[0].rep is Rep.INT:
                        folded = a.args[0]

                    elif isinstance(a, Const) and type(a.obj) is int and -_COMPACT_LIMIT < a.obj < _COMPACT_LIMIT:
                        folded = graph.add(graph.arena.alloc(ConstInt, value=a.obj))
                        new_ops.append(ta.cast(Op, folded))

                elif isinstance(op, IntToFloat):
                    a = op.args[0]
                    if isinstance(a, ConstInt) and (not op.exact or abs(a.value) <= _EXACT_FLOAT_INT):
                        # Never let QBE see `sltof <immediate>` (amd64 emits a `.Lfp0` PC32 relocation).
                        fobj = float(a.value)
                        graph.pins.append(fobj)
                        folded = graph.add(graph.arena.alloc(ConstFloat, obj=fobj))
                        new_ops.append(ta.cast(Op, folded))

                elif isinstance(op, FloatToInt):
                    a = op.args[0]
                    if isinstance(a, ConstFloat) and math.isfinite(a.obj) and abs(a.obj) < (1 << 59):
                        folded = graph.add(graph.arena.alloc(ConstInt, value=int(a.obj)))
                        new_ops.append(ta.cast(Op, folded))

                elif isinstance(op, UnboxFloat) and not op.maybe_null:
                    a = op.args[0]
                    if isinstance(a, BoxFloat):
                        folded = a.args[0]
                    elif isinstance(a, MaterializeLocal) and len(a.args) == 1 and a.args[0].rep is Rep.FLOAT:
                        folded = a.args[0]
                    else:
                        live_unboxes[op] = a

                elif isinstance(op, UnboxNumber):
                    a = op.args[0]
                    if isinstance(a, BoxFloat):
                        folded = a.args[0]

                    elif isinstance(a, MaterializeLocal) and len(a.args) == 1 and a.args[0].rep is Rep.FLOAT:
                        folded = a.args[0]

                    elif (
                        isinstance(a, BoxInt) or
                        (
                            isinstance(a, MaterializeLocal) and
                            len(a.args) == 1 and
                            a.args[0].rep is Rep.INT
                        )
                    ):
                        iv = a.args[0]
                        if isinstance(iv, ConstInt):
                            if abs(iv.value) <= _EXACT_FLOAT_INT:
                                fobj = float(iv.value)
                                graph.pins.append(fobj)
                                folded = graph.add(graph.arena.alloc(ConstFloat, obj=fobj))
                                new_ops.append(ta.cast(Op, folded))
                        else:
                            folded = graph.add(graph.arena.alloc(IntToFloat, args=[iv], exact=True, state=op.state))
                            new_ops.append(ta.cast(Op, folded))

                    elif isinstance(a, Const) and type(a.obj) is float:
                        folded = graph.add(graph.arena.alloc(ConstFloat, obj=a.obj))
                        new_ops.append(ta.cast(Op, folded))

                    elif isinstance(a, Const) and type(a.obj) is int and abs(a.obj) <= _EXACT_FLOAT_INT:
                        fobj = float(a.obj)
                        graph.pins.append(fobj)
                        folded = graph.add(graph.arena.alloc(ConstFloat, obj=fobj))
                        new_ops.append(ta.cast(Op, folded))

                elif isinstance(op, BoxInt):
                    a = op.args[0]
                    if isinstance(a, UnboxInt) and a in live_unboxes:
                        folded = graph.add(graph.arena.alloc(Dup, args=[live_unboxes[a]], type=int))
                        new_ops.append(ta.cast(Op, folded))

                elif isinstance(op, BoxFloat):
                    a = op.args[0]
                    if isinstance(a, UnboxFloat) and a in live_unboxes:
                        folded = graph.add(graph.arena.alloc(Dup, args=[live_unboxes[a]], type=float))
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
                        folded = graph.add(graph.arena.alloc(ConstBool, value=bool(a.args)))
                        new_ops.append(ta.cast(Op, folded))

                    elif isinstance(a, BoxInt):
                        ci0 = ta.cast(Op, graph.add(graph.arena.alloc(ConstInt, value=0)))
                        new_ops.append(ci0)
                        folded = graph.add(graph.arena.alloc(IntCompare, cond='ne', args=[a.args[0], ci0]))
                        new_ops.append(ta.cast(Op, folded))

                    elif isinstance(a, BoxFloat):
                        f0 = 0.0
                        graph.pins.append(f0)
                        cf0 = ta.cast(Op, graph.add(graph.arena.alloc(ConstFloat, obj=f0)))
                        new_ops.append(cf0)
                        folded = graph.add(graph.arena.alloc(FloatCompare, cond='ne', args=[a.args[0], cf0]))
                        new_ops.append(ta.cast(Op, folded))

                    elif isinstance(a, Const) and type(a.obj) in (
                            int, float, bool, str, bytes, tuple, frozenset, type(None),
                    ):
                        folded = graph.add(graph.arena.alloc(ConstBool, value=bool(a.obj)))
                        new_ops.append(ta.cast(Op, folded))

                elif isinstance(op, Contains) and op.kind in (set, frozenset):
                    a = _strip_dup(op.args[0])
                    if isinstance(a, BoxInt):
                        folded = graph.add(graph.arena.alloc(
                            ContainsSetInt,
                            frozen=op.kind is frozenset,
                            negate=op.negate,
                            args=[a.args[0], op.args[1]],
                            state=op.state,
                        ))
                        new_ops.append(ta.cast(Op, folded))

                elif isinstance(op, Contains) and op.kind in (dict, frozendict):
                    a = _strip_dup(op.args[0])
                    if isinstance(a, BoxInt):
                        folded = graph.add(graph.arena.alloc(
                            ContainsDictInt,
                            frozen=op.kind is frozendict,
                            negate=op.negate,
                            args=[a.args[0], op.args[1]],
                            state=op.state,
                        ))
                        new_ops.append(ta.cast(Op, folded))

                elif isinstance(op, (SetAdd, SetDiscard, DictItem, DictGet, StoreDictItem)) and \
                        op.args[1].rep is Rep.REF:
                    a = _strip_dup(op.args[1])
                    if isinstance(a, BoxInt):
                        op.args[1] = a.args[0]
                        changed = True

                elif isinstance(op, (IntBitLength, IntBitCount)) and not op.unboxed:
                    a = _strip_dup(op.args[0])
                    if isinstance(a, BoxInt):
                        op.args[0] = a.args[0]
                        op.unboxed = True
                        changed = True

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
                b.term = graph.arena.alloc(Jump, target=live)
                if dead is not live:
                    _remove_pred(dead, b)
                pruned_cfg = True
                changed = True

        if pruned_cfg:
            _prune_dead_preds(graph)
            order = graph.reachable()

        if self._fold_dominated_branches(graph, order, resumed):
            changed = True
            order = graph.reachable()

        if self._thread_bool_phis(graph, order, resumed):
            changed = True
            order = graph.reachable()

        if self._thread_const_is_same_phis(graph, order, resumed):
            changed = True
            order = graph.reachable()

        if not graph.observed and self._unbox_number_phis(graph, order):
            changed = True

        return changed

    @staticmethod
    def _fold_dominated_branches(graph: Graph, order: list[Block], resumed: set[Block]) -> bool:
        """
        Propagate `Branch(cond)` truthiness down exclusively-dominated `then`/`orelse` subtrees so repeated
        branches on the same SSA `Rep.BOOL` condition (e.g. hoisted checks across unrolled/inlined calls) fold to
        unconditional `Jump`s.
        """

        idom = dominators(order)
        children: dict[Block, list[Block]] = {b: [] for b in order}
        for b in order[1:]:
            parent = idom.get(b)
            if parent is not None:
                children[parent].append(b)

        known: dict[Value, bool] = {}
        changed = False
        stack: list[tuple[Block, tuple[Value, bool] | None, Value | None]] = [(order[0], None, None)]
        while stack:
            b, enter_kv, undo_v = stack.pop()
            if undo_v is not None:
                known.pop(undo_v, None)
                continue

            if enter_kv is not None:
                ek, ev = enter_kv
                known[ek] = ev
                stack.append((b, None, ek))

            term = b.term
            if isinstance(term, Branch) and term.cond in known:
                val = known[term.cond]
                live = term.then if val else term.orelse
                dead = term.orelse if val else term.then
                if dead not in resumed:
                    b.term = graph.arena.alloc(Jump, target=live)
                    if dead is not live:
                        _remove_pred(dead, b)
                    changed = True
                    term = b.term

            branch_cond: Value | None = None
            then_blk: Block | None = None
            orelse_blk: Block | None = None
            if (
                    isinstance(term, Branch) and
                    term.then is not term.orelse and
                    not isinstance(term.cond, ConstBool) and
                    term.cond not in known
            ):
                branch_cond = term.cond
                then_blk = term.then
                orelse_blk = term.orelse

            for child in reversed(children[b]):
                edge_kv: tuple[Value, bool] | None = None
                if branch_cond is not None and child.preds == [b]:
                    if child is then_blk:
                        edge_kv = (branch_cond, True)

                    elif child is orelse_blk:
                        edge_kv = (branch_cond, False)

                stack.append((child, edge_kv, None))

        if changed:
            _prune_dead_preds(graph)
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
                        pred.term = graph.arena.alloc(Jump, target=tgt)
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
    def _thread_const_is_same_phis(graph: Graph, order: list[Block], resumed: set[Block]) -> bool:
        """
        Thread `Jump -> phi(Const, ...) -> Branch(IsSame(phi, Const))` dispatch ladders (e.g. polymorphic
        `LOAD_ATTR` method lookup followed by `CALL` PIC) directly from each producer arm to its matching target,
        exposing exact receiver types to `EliminateGuards` and eliminating redundant `IsSame` checks.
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

        def _match_is_same(blk: Block, phi: Phi) -> tuple[IsSame, Const, Block, Block] | None:
            term = blk.term
            if not isinstance(term, Branch):
                return None

            cond = term.cond
            if not isinstance(cond, IsSame) or cond not in blk.ops:
                return None

            if term.then is blk or term.orelse is blk or term.then is term.orelse:
                return None

            if term.then in resumed or term.orelse in resumed:
                return None

            a0, a1 = cond.args
            if a0 is phi and isinstance(a1, Const):
                c_op = a1

            elif a1 is phi and isinstance(a0, Const):
                c_op = a0

            else:
                return None

            for op in blk.ops:
                if op is not cond and not isinstance(op, (Const, Null, LoadLocal)):
                    return None

            return cond, c_op, term.then, term.orelse

        def _clone_pure(op: Op) -> Op:
            if isinstance(op, Const):
                return ta.cast(Op, graph.add(graph.arena.alloc(Const, obj=op.obj, type=op.type)))

            if isinstance(op, Null):
                return ta.cast(Op, graph.add(graph.arena.alloc(Null)))

            return ta.cast(Op, graph.add(graph.arena.alloc(LoadLocal, index=ta.cast(LoadLocal, op).index)))

        idom_cache: dict[Block, Block | None] | None = None

        def _doms(a: Block, x: Block) -> bool:
            nonlocal idom_cache
            if idom_cache is None:
                idom_cache = dominators(order)

            at: Block | None = x
            while at is not None:
                if at is a:
                    return True
                at = idom_cache.get(at)

            return False

        threaded = False
        dead_ladders: set[Block] = set()
        for b in order:
            if b in protected or b in dead_ladders or len(b.phis) != 1:
                continue

            phi = b.phis[0]
            if len(b.preds) != len(phi.incoming) or not b.preds:
                continue

            if not all(
                    isinstance(p.term, Jump) and p.term.target is b and isinstance(inc, Const)
                    for p, inc in zip(b.preds, phi.incoming)
            ):
                continue

            first = _match_is_same(b, phi)
            if first is None:
                continue

            # Walk a 1..N-way `IsSame(phi, Const)` dispatch ladder along `orelse` edges.
            steps: list[tuple[Block, IsSame, object, Block, Block]] = []
            ladder_blks: set[Block] = set()
            ladder_cmps: set[Op] = set()
            cur: Block | None = b
            default_blk = first[3]
            while cur is not None:
                m = _match_is_same(cur, phi)
                if m is None:
                    break

                cmp_op, c_op, t_blk, f_blk = m
                steps.append((cur, cmp_op, c_op.obj, t_blk, f_blk))
                ladder_blks.add(cur)
                ladder_cmps.add(cmp_op)
                default_blk = f_blk

                if (
                        f_blk not in protected and
                        f_blk not in dead_ladders and
                        f_blk not in ladder_blks and
                        not f_blk.phis and
                        len(f_blk.preds) == 1 and
                        f_blk.preds[0] is cur and
                        _match_is_same(f_blk, phi) is not None
                ):
                    cur = f_blk
                else:
                    cur = None

            exit_pairs: list[tuple[Block, Block]] = [(s[0], s[3]) for s in steps]
            exit_pairs.append((steps[-1][0], default_blk))
            exit_blks = [ex for _, ex in exit_pairs]
            if any(ex in ladder_blks or ex in resumed for ex in exit_blks):
                continue

            # Ensure `phi` is used solely by the ladder's `IsSame` ops.
            phi_outside = False
            for ub in order:
                for up in ub.phis:
                    if any(v is phi for v in up.incoming):
                        phi_outside = True
                        break

                if phi_outside:
                    break

                for uop in ub.ops:
                    if uop not in ladder_cmps and any(v is phi for v in uop.operands()):
                        phi_outside = True
                        break

                if phi_outside:
                    break

                if ub.term is not None and any(v is phi for v in ub.term.operands()):
                    phi_outside = True
                    break

            if phi_outside:
                continue

            # Check if any pure op (`Const`, `Null`, `LoadLocal`) defined in the ladder is used outside it; if so,
            # verify every external use is dominated by a single-pred exit block where we can clone the op cleanly.
            ladder_pure = [
                op for lb in ladder_blks for op in lb.ops
                if op not in ladder_cmps
            ]
            pure_uses: dict[Op, set[Block]] = {}
            for op in ladder_pure:
                pure_uses[op] = set()

            if pure_uses:
                for ub in order:
                    if ub in ladder_blks:
                        continue

                    for up in ub.phis:
                        for v in up.incoming:
                            if isinstance(v, Op) and v in pure_uses:
                                pure_uses[v].add(ub)

                    for uop in ub.ops:
                        for v in uop.operands():
                            if isinstance(v, Op) and v in pure_uses:
                                pure_uses[v].add(ub)

                    if ub.term is not None:
                        for v in ub.term.operands():
                            if isinstance(v, Op) and v in pure_uses:
                                pure_uses[v].add(ub)

            ext_pure = {op: ubs for op, ubs in pure_uses.items() if ubs}
            clone_plan: dict[Block, list[Op]] = {}
            pure_ok = True
            for op, ubs in ext_pure.items():
                for ub in ubs:
                    owners = [
                        ex for src_lb, ex in exit_pairs
                        if len(ex.preds) == 1 and ex.preds[0] is src_lb and _doms(ex, ub)
                    ]
                    if len(owners) != 1:
                        pure_ok = False
                        break

                    ex_owner = owners[0]
                    lst = clone_plan.setdefault(ex_owner, [])
                    if op not in lst:
                        lst.append(op)

                if not pure_ok:
                    break

            if not pure_ok:
                continue

            # Check predecessor redirections for duplicate edges before mutating.
            pred_targets: list[tuple[Block, Block, Block]] = []
            redir_ok = True
            seen_edges: set[tuple[Block, Block]] = set()
            for pred, inc in zip(b.preds, phi.incoming):
                c_val = ta.cast(Const, inc).obj
                src_lb, tgt = steps[-1][0], default_blk
                for s_blk, _, s_obj, t_blk, _ in steps:
                    if c_val is s_obj:
                        src_lb, tgt = s_blk, t_blk
                        break

                if pred in tgt.preds or src_lb not in tgt.preds or (pred, tgt) in seen_edges:
                    redir_ok = False
                    break

                seen_edges.add((pred, tgt))
                pred_targets.append((pred, src_lb, tgt))

            if not redir_ok:
                continue

            # Commit: clone externally-used pure ops into their owning exit blocks and replace in dominated regions.
            for ex_owner, ops_to_clone in clone_plan.items():
                ex_repl: dict[Value, Value] = {}
                clones: list[Op] = []
                for op in ops_to_clone:
                    cl = _clone_pure(op)
                    clones.append(cl)
                    ex_repl[op] = cl

                ex_owner.ops = [*clones, *ex_owner.ops]
                for ub in order:
                    if ub in ladder_blks or not _doms(ex_owner, ub):
                        continue

                    for up in ub.phis:
                        up.replace_operands(ex_repl)
                    for uop in ub.ops:
                        uop.replace_operands(ex_repl)
                    if ub.term is not None:
                        ub.term.replace_operands(ex_repl)

            # Redirect every predecessor straight to its matched exit arm.
            for pred, src_lb, tgt in pred_targets:
                bi = tgt.preds.index(src_lb)
                pred.term = graph.arena.alloc(Jump, target=tgt)
                tgt.preds.append(pred)
                for tphi in tgt.phis:
                    tphi.incoming.append(tphi.incoming[bi])

            b.preds = []
            phi.incoming = []
            for s_blk, _, _, t_blk, f_blk in steps:
                _remove_pred(t_blk, s_blk)
                _remove_pred(f_blk, s_blk)

            dead_ladders.update(ladder_blks)
            idom_cache = None
            threaded = True

        if threaded:
            _prune_dead_preds(graph)
        return threaded

    @staticmethod
    def _unbox_number_phis(graph: Graph, order: list[Block]) -> bool:
        """
        Replace `phi(BoxFloat | BoxInt | Const(float|int))` whose only runtime consumers are `UnboxFloat`/`UnboxInt`/
        `UnboxNumber` and `Close`/`Release` with an unboxed `Rep.FLOAT`/`Rep.INT` Phi, eliminating heap boxing on
        polymorphic numeric joins (e.g. `int`/`float` `BINARY_OP` diamonds).
        """

        # Count uses of every value once so we can verify incoming BoxFloat/BoxInt ops have `phi` as their sole use.
        use_counts: dict[Value, int] = {}
        for ub in order:
            for up in ub.phis:
                for v in up.incoming:
                    use_counts[v] = use_counts.get(v, 0) + 1

            for uop in ub.ops:
                for v in uop.operands():
                    use_counts[v] = use_counts.get(v, 0) + 1

            if ub.term is not None:
                for v in ub.term.operands():
                    use_counts[v] = use_counts.get(v, 0) + 1

        changed = False
        for b in order:
            for phi in list(b.phis):
                if phi.rep is not Rep.REF or len(b.preds) != len(phi.incoming) or len(phi.incoming) < 2:
                    continue

                if any(v is phi for v in phi.incoming):
                    continue

                kinds: list[tuple[str, ta.Any]] = []
                inc_ok = True
                for pred, inc in zip(b.preds, phi.incoming):
                    if not (isinstance(pred.term, Jump) and pred.term.target is b):
                        inc_ok = False
                        break

                    if isinstance(inc, BoxFloat) and use_counts.get(inc, 0) == 1:
                        kinds.append(('float', inc.args[0]))

                    elif isinstance(inc, BoxInt) and use_counts.get(inc, 0) == 1:
                        kinds.append(('int', inc.args[0]))

                    elif isinstance(inc, Const) and type(inc.obj) is float and _is_immortal(inc.obj):
                        kinds.append(('cfloat', inc.obj))

                    elif (
                            isinstance(inc, Const) and type(inc.obj) is int and
                            _is_immortal(inc.obj) and -_COMPACT_LIMIT < inc.obj < _COMPACT_LIMIT
                    ):
                        kinds.append(('cint', inc.obj))

                    else:
                        inc_ok = False
                        break

                if not inc_ok:
                    continue

                all_float = all(k in ('float', 'cfloat') for k, _ in kinds)
                all_int = all(k in ('int', 'cint') for k, _ in kinds)
                mixed = not all_float and not all_int

                unbox_ops: list[Op] = []
                kill_ops: set[Op] = set()
                state_ops: list[Op] = []
                state_leaves: list[Leave] = []
                uses_ok = True

                for ub in order:
                    for up in ub.phis:
                        if any(v is phi for v in up.incoming):
                            uses_ok = False
                            break

                    if not uses_ok:
                        break

                    for uop in ub.ops:
                        if any(a is phi for a in uop.args):
                            if (
                                    all_float and
                                    isinstance(uop, (UnboxFloat, UnboxNumber)) and
                                    not getattr(uop, 'maybe_null', False)
                            ):
                                unbox_ops.append(uop)

                            elif (
                                    all_int and
                                    isinstance(uop, UnboxInt) and
                                    not getattr(uop, 'maybe_null', False)
                            ):
                                unbox_ops.append(uop)

                            elif mixed and isinstance(uop, UnboxNumber):
                                unbox_ops.append(uop)

                            elif isinstance(uop, Close) and uop.args[0] is phi:
                                kill_ops.add(uop)

                            elif (
                                    isinstance(uop, Release) and
                                    not uop.observed and
                                    len(uop.args) == 1 and
                                    uop.args[0] is phi and
                                    (uop.state is None or not any(sv is phi for sv in uop.state.values()))
                            ):
                                kill_ops.add(uop)

                            else:
                                uses_ok = False
                                break

                        elif uop.state is not None and any(v is phi for v in uop.state.values()):
                            never_leaves = (
                                isinstance(uop, FloatBinary) and
                                uop.op in ('add', 'sub', 'mul', 'min', 'max')
                            )
                            if (
                                    (mixed and not never_leaves) or
                                    isinstance(uop, Generic) or
                                    (isinstance(uop, Release) and uop.observed) or
                                    not (
                                        is_non_clobbering(uop) or
                                        isinstance(uop, (CheckBreaker, Release)) or
                                        (isinstance(uop, CallRecord) and uop.pure)
                                    ) or
                                    _state_has_ctor_inst(uop.state, phi) or
                                    any(pv is phi for _, pv in uop.state.pending) or
                                    any(lv is phi for _, lv in uop.state.live)
                            ):
                                uses_ok = False
                                break

                            state_ops.append(uop)

                    if not uses_ok:
                        break

                    if ub.term is not None and any(v is phi for v in ub.term.operands()):
                        if (
                                not mixed and
                                isinstance(ub.term, Leave) and
                                ub.term.state is not None and
                                not _state_has_ctor_inst(ub.term.state, phi) and
                                not any(pv is phi for _, pv in ub.term.state.pending) and
                                not any(lv is phi for _, lv in ub.term.state.live)
                        ):
                            state_leaves.append(ub.term)
                        else:
                            uses_ok = False
                            break

                if not uses_ok or not unbox_ops:
                    continue

                if mixed and any(k == 'int' for k, _ in kinds):
                    # A dynamic 59-bit int converted via non-exact `IntToFloat` can round if `|x| > 2**53`; only
                    # allow lossy widening when every consumer of `unbox_ops` already converts `int -> double`
                    # (`FloatBinary` add/sub/mul, never `div`, `FloatCompare`, `FloatToInt`, etc.).
                    unbox_set = set(unbox_ops)
                    lossy_ok = True
                    for ub in order:
                        for up in ub.phis:
                            if any(v in unbox_set for v in up.incoming):
                                lossy_ok = False
                                break
                        if not lossy_ok:
                            break
                        for uop in ub.ops:
                            if (
                                any(a in unbox_set for a in uop.args) and
                                not (
                                    isinstance(uop, FloatBinary) and
                                    uop.op in ('add', 'sub', 'mul')
                                )
                            ):
                                lossy_ok = False
                                break
                        if not lossy_ok:
                            break
                        if ub.term is not None and any(v in unbox_set for v in ub.term.operands()):
                            lossy_ok = False
                            break
                    if not lossy_ok:
                        continue

                # Commit: build unboxed incoming values in predecessors, rewrite phi to Rep.FLOAT or Rep.INT.
                target_rep = Rep.INT if all_int else Rep.FLOAT
                new_inc: list[Value] = []
                dead_box_ops: set[Op] = set()
                for pred, inc, (k, payload) in zip(b.preds, phi.incoming, kinds):
                    if isinstance(inc, (BoxFloat, BoxInt)):
                        dead_box_ops.add(inc)

                    if target_rep is Rep.INT:
                        if k == 'int':
                            new_inc.append(payload)
                        else:
                            ci = ta.cast(Op, graph.add(graph.arena.alloc(ConstInt, value=int(payload))))
                            pred.ops.append(ci)
                            new_inc.append(ci)

                    else:
                        if k == 'float':
                            new_inc.append(payload)

                        elif k == 'int':
                            itf = ta.cast(Op, graph.add(graph.arena.alloc(IntToFloat, args=[payload])))
                            pred.ops.append(itf)
                            new_inc.append(itf)

                        else:
                            fobj = float(payload)
                            graph.pins.append(fobj)
                            cf = ta.cast(Op, graph.add(graph.arena.alloc(ConstFloat, obj=fobj)))
                            pred.ops.append(cf)
                            new_inc.append(cf)

                phi.rep = target_rep
                phi.type = None
                phi.incoming = new_inc

                for sop in state_ops:
                    if sop.state is not None:
                        sop.state = _replace_state_val(sop.state, phi, phi)

                for lv in state_leaves:
                    if lv.state is not None:
                        lv.state = _replace_state_val(lv.state, phi, phi)

                del_ops: set[Op] = set(unbox_ops) | kill_ops | dead_box_ops
                repl: dict[Value, Value] = {u: phi for u in unbox_ops}
                for ub in order:
                    ub.ops = [op for op in ub.ops if op not in del_ops]

                graph.replace(repl)
                changed = True

        return changed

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
                if isinstance(op, (BoxInt, BoxFloat, BytesSlice, BytesConcat, StrConcat))
                and op not in non_close_used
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
                    op
                    for op in b.ops
                    if not (
                        (
                            (isinstance(op, _DEAD_PURE) and not (isinstance(op, ArrayBuf) and op.lock_slot >= 0)) or
                            (isinstance(op, IntToFloat) and not op.exact)
                        ) and
                        op not in used
                    )
                    and op not in dead_boxes
                    and not (isinstance(op, Close) and op.args[0] in dead_boxes)
                ]
                if len(kept) != len(b.ops):
                    b.ops = kept
                    step = True

            if not step:
                break
            changed = True

        return changed
