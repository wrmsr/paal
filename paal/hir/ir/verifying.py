"""
What must hold of a graph between passes. A pass that breaks one of these is found here, by name, and not three layers
down as a wrong value (docs/51).
"""
import typing as ta

from ..matching import CompiledMatcher
from .graphs import Block
from .graphs import Branch
from .graphs import ForIter
from .graphs import Graph
from .graphs import Leave
from .graphs import Raise
from .graphs import Return
from .graphs import Send
from .graphs import Term
from .graphs import Yield
from .graphs import dominates
from .graphs import dominators
from .ops import BoolNot
from .ops import BoolOf
from .ops import BoxBool
from .ops import BoxFloat
from .ops import BoxInt
from .ops import BuildIntList
from .ops import Close
from .ops import ConstInt
from .ops import Dup
from .ops import FloatBinary
from .ops import FloatCompare
from .ops import GuardIs
from .ops import GuardType
from .ops import GuardUnshadowed
from .ops import GuardVersionSet
from .ops import IntBinary
from .ops import IntCompare
from .ops import IntListAppend
from .ops import IntListCheckLen
from .ops import IntListItem
from .ops import IntListLen
from .ops import IntListPop
from .ops import IntListReduce
from .ops import IntListStore
from .ops import IntToFloat
from .ops import IntWideChain
from .ops import IsNone
from .ops import IsSame
from .ops import IsTrue
from .ops import LoadField
from .ops import MaterializeLocal
from .ops import Null
from .ops import Op
from .ops import StoreLocal
from .ops import SwapLocal
from .ops import UnboxFloat
from .ops import UnboxInt
from .ops import VirtualDict
from .ops import VirtualDictIter
from .ops import VirtualList
from .ops import VirtualRecord
from .ops import VirtualSeqIter
from .ops import VirtualTuple
from .ops import VirtualZipIter
from .optraits import NEEDS_STATE_OPS
from .optraits import VIRTUAL_COMPOSITE_OPS
from .optraits import VIRTUAL_OP_SET
from .reps import Rep
from .values import Phi
from .values import Value
from .verifyrules import VerifyError
from .verifyrules import _check_exact
from .verifyrules import _what
from .verifyrules import default_verify_op_matcher


##


# what an instruction's arguments must be, by position
_ARG_REPS: ta.Mapping[type, tuple[Rep, ...]] = frozendict({
    Dup: (Rep.REF,),
    Close: (Rep.REF,),
    StoreLocal: (Rep.REF,),
    SwapLocal: (Rep.REF,),
    GuardType: (Rep.REF,),
    GuardIs: (Rep.REF,),
    GuardUnshadowed: (Rep.REF,),
    GuardVersionSet: (Rep.REF,),
    LoadField: (Rep.REF,),
    UnboxInt: (Rep.REF,),
    UnboxFloat: (Rep.REF,),
    IntToFloat: (Rep.INT,),
    BoxInt: (Rep.INT,),
    BoxFloat: (Rep.FLOAT,),
    BoxBool: (Rep.BOOL,),
    IntBinary: (Rep.INT, Rep.INT),
    FloatBinary: (Rep.FLOAT, Rep.FLOAT),
    IntCompare: (Rep.INT, Rep.INT),
    FloatCompare: (Rep.FLOAT, Rep.FLOAT),
    IsTrue: (Rep.REF,),
    IsNone: (Rep.REF,),
    IsSame: (Rep.REF, Rep.REF),
    BoolNot: (Rep.BOOL,),
    BoolOf: (Rep.REF,),
})


def _check_virtual_args(op: Op) -> None:
    for ai, a in enumerate(op.args):
        if type(a) not in VIRTUAL_OP_SET:
            continue
        if (
                type(a) in VIRTUAL_COMPOSITE_OPS and
                (
                    (isinstance(op, VirtualRecord) and ai >= 1) or
                    isinstance(op, (VirtualTuple, VirtualList)) or
                    (isinstance(op, VirtualZipIter) and isinstance(a, VirtualTuple)) or
                    (
                        isinstance(op, VirtualDict) and
                        (ai - (1 if op.nullable else 0)) >= 0 and
                        (ai - (1 if op.nullable else 0)) % 2 == 1
                    ) or
                    (isinstance(op, MaterializeLocal) and ai == 0)
                )
        ):
            continue

        raise VerifyError(f'{_what(op)} takes virtual value {a.name}')


def _verify_term(b: Block, term: Term) -> None:
    if isinstance(term, Branch):
        if term.cond.rep is not Rep.BOOL:
            raise VerifyError(f'{b.name} branches on {term.cond.name}, a {term.cond.rep}')
        return

    if isinstance(term, Return):
        if term.value.rep is None:
            raise VerifyError(f'{b.name} returns nothing')
        if type(term.value) in VIRTUAL_OP_SET:
            raise VerifyError(f'{b.name} returns virtual value {term.value.name}')
        return

    if isinstance(term, ForIter):
        if term.state is None:
            raise VerifyError(f'{b.name}\'s terminator has no frame state')
        if term.viter is not None:
            if not isinstance(term.viter, VirtualDictIter):
                raise VerifyError(f'{b.name}\'s explicit FOR_ITER viter must be VirtualDictIter')
        elif term.state.callee is None:
            _check_exact(term.state, f'{b.name}\'s FOR_ITER', pending=True)
        elif len(term.state.callee.stack) < 2 or term.state.callee.stack[-2].value.rep is not Rep.REF:
            raise VerifyError(f'{b.name}\'s in-body FOR_ITER has no REF iterator')
        return

    if isinstance(term, (Yield, Send, Raise)):
        _check_exact(term.state, f'{b.name}\'s {term.instr.opinfo.name}')
        return

    if isinstance(term, Leave) and term.state is None:
        raise VerifyError(f'{b.name}\'s terminator has no frame state')


def verify(graph: Graph, *, op_matcher: CompiledMatcher[None, None] | None = None) -> None:
    order = graph.reachable()
    in_graph = set(order)
    idom = dominators(order)
    dispatch = (op_matcher if op_matcher is not None else default_verify_op_matcher()).table

    where: dict[Value, tuple[Block, int]] = {}
    for b in order:
        for phi in b.phis:
            if phi in where:
                raise VerifyError(f'{phi.name} defined twice')
            where[phi] = (b, -1)

        for i, op in enumerate(b.ops):
            if op in where:
                raise VerifyError(f'{op.name} defined twice')
            where[op] = (b, i)

    def defined_at(v: Value, block: Block, index: int, what: str) -> None:
        # `v` is defined on every path to position `index` of `block` (len(ops) and beyond: its end)
        if v not in where:
            raise VerifyError(f'{what} uses {v.name}, which no reachable block defines')
        if v.rep is None:
            raise VerifyError(f'{what} uses {v.name}, which defines nothing')
        vb, vi = where[v]
        if vb is block:
            if vi >= index:
                raise VerifyError(f'{what} uses {v.name} before its definition in {block.name}')
        elif not dominates(idom, vb, block):
            raise VerifyError(f'{what} in {block.name} uses {v.name} of {vb.name}, which does not dominate it')

    for b in order:
        if b.term is None:
            raise VerifyError(f'{b.name} has no terminator')

        for s in b.successors():
            if b not in s.preds:
                raise VerifyError(f'{b.name} -> {s.name}, which does not list it as a predecessor')

        for p in b.preds:
            if p in in_graph and b not in p.successors():
                raise VerifyError(f'{b.name} lists {p.name} as a predecessor; it is not one')

        if b.phis and any(len(p.successors()) != 1 for p in b.preds):
            raise VerifyError(f'{b.name} has phis and a predecessor with another way to go (an edge needs a block)')

        for phi in b.phis:
            if len(phi.incoming) != len(b.preds):
                raise VerifyError(f'{phi.name} has {len(phi.incoming)} values for {len(b.preds)} predecessors')

            for p, v in zip(b.preds, phi.incoming):
                if p not in in_graph:
                    continue
                defined_at(v, p, len(p.ops) + 1, f'{phi.name} (from {p.name})')
                if type(v) in VIRTUAL_OP_SET:
                    raise VerifyError(f'{phi.name} takes virtual value {v.name}')
                if v.rep is not phi.rep:
                    raise VerifyError(f'{phi.name} is {phi.rep} and takes {v.name}, a {v.rep}')

        for i, op in enumerate(b.ops):
            op_tp = type(op)
            for v in op.operands():
                if v not in where or v.rep is None or where[v][0] is not b or where[v][1] >= i:
                    defined_at(v, b, i, _what(op))

            _check_virtual_args(op)

            if op_tp in VIRTUAL_COMPOSITE_OPS and any(a.rep is None for a in op.args):
                raise VerifyError(f'{_what(op)} takes a void argument')

            reps = _ARG_REPS.get(op_tp, op_tp.ARG_REPS)
            if reps is not None:
                if len(op.args) != len(reps):
                    raise VerifyError(f'{_what(op)} takes {len(reps)} arguments, has {len(op.args)}')
                for a, rep in zip(op.args, reps):
                    if a.rep is not rep:
                        raise VerifyError(f'{_what(op)} takes a {rep}, has {a.name}, a {a.rep}')

            if (op_tp in NEEDS_STATE_OPS or op.LEAVES) and op.state is None:
                raise VerifyError(f'{_what(op)} can leave and has no frame state')

            check_fn = dispatch.get(op_tp)
            if check_fn is not None:
                check_fn(op)

        term = b.term
        end = len(b.ops) + 1
        for v in term.operands():
            defined_at(v, b, end, f'{b.name}\'s terminator')

        _verify_term(b, term)

    _verify_exact_i64_confinement(order)
    _verify_raw_int_list_confinement(order)


def _verify_raw_int_list_confinement(order: list[Block]) -> None:
    """Enforce that `BuildIntList` handles (and their Phis) never escape into generic REF ops or terminators."""

    raw_kind: dict[Value, bool] = {
        op: op.is_float
        for b in order
        for op in b.ops
        if isinstance(op, BuildIntList)
    }
    if not raw_kind:
        return

    raw_ils: set[Value] = set(raw_kind)
    changed = True
    while changed:
        changed = False
        for b in order:
            for phi in b.phis:
                inc_kinds = {raw_kind[v] for v in phi.incoming if v in raw_kind}
                if len(inc_kinds) > 1:
                    raise VerifyError(f'raw int-list phi {phi.name} mixes int and float BuildIntLists')
                if inc_kinds and phi not in raw_kind:
                    raw_kind[phi] = next(iter(inc_kinds))
                    raw_ils.add(phi)
                    changed = True

    for b in order:
        for phi in b.phis:
            if phi in raw_ils:
                for inc in phi.incoming:
                    if inc not in raw_ils and not isinstance(inc, Null):
                        raise VerifyError(
                            f'raw int-list phi {phi.name} takes non-int-list value {inc.name}',
                        )

        for op in b.ops:
            for ai, a in enumerate(op.args):
                if a not in raw_ils:
                    continue
                if ai == 0 and isinstance(
                    op,
                    (
                        IntListAppend,
                        IntListCheckLen,
                        IntListItem,
                        IntListLen,
                        IntListPop,
                        IntListReduce,
                        IntListStore,
                        MaterializeLocal,
                    ),
                ):
                    continue
                if ai == 0 and isinstance(op, BuildIntList) and op.alt_slot >= 0:
                    continue
                if ai == 0 and isinstance(op, VirtualSeqIter) and not op.sliced:
                    continue
                if isinstance(op, VirtualZipIter):
                    continue
                raise VerifyError(f'raw int-list {a.name} escapes into {_what(op)} arg {ai}')

            if op.state is not None:
                for dv in op.state.drops:
                    if dv in raw_ils:
                        raise VerifyError(f'raw int-list {dv.name} in drops of {_what(op)}')
                for e in op.state.stack:
                    if e.value in raw_ils and e.local is not None:
                        raise VerifyError(f'raw int-list {e.value.name} in invalid stack entry of {_what(op)}')

        term = b.term
        if term is not None:
            tst = getattr(term, 'state', None)
            state_vals: set[Value] = set(tst.values()) if tst is not None else set()
            if tst is not None:
                for dv in tst.drops:
                    if dv in raw_ils:
                        raise VerifyError(f'raw int-list {dv.name} in drops of {b.name}\'s terminator')
            for v in term.operands():
                if v in raw_ils and v not in state_vals:
                    raise VerifyError(f'raw int-list {v.name} escapes into {b.name}\'s terminator')


def _verify_exact_i64_confinement(order: list[Block]) -> None:
    """Enforce that `IntWideChain(mode='exact_i64')` values never escape into s59-only ops or terminators."""

    exact_vals: set[Value] = {
        op
        for b in order
        for op in b.ops
        if isinstance(op, IntWideChain) and op.mode == 'exact_i64'
    }
    if not exact_vals:
        return

    # Transitively taint any Phi carrying an exact_i64 value.
    changed = True
    while changed:
        changed = False
        for b in order:
            for phi in b.phis:
                if phi not in exact_vals and any(v in exact_vals for v in phi.incoming):
                    exact_vals.add(phi)
                    changed = True

    for b in order:
        for op in b.ops:
            for ai, a in enumerate(op.args):
                if a not in exact_vals:
                    continue
                if isinstance(op, BoxInt):
                    continue
                if isinstance(op, MaterializeLocal) and ai == 0:
                    continue
                if isinstance(op, IntWideChain) and op.mode == 'wrap_u64':
                    continue
                if (
                    ai == 0 and
                    isinstance(op, IntBinary) and
                    op.op == 'rshift' and
                    not op.checked and
                    isinstance(op.args[1], ConstInt) and
                    5 <= op.args[1].value < 64
                ):
                    continue
                raise VerifyError(f'exact_i64 value {a.name} escapes into {_what(op)} arg {ai}')

        term = b.term
        if term is not None:
            tst = getattr(term, 'state', None)
            state_vals: set[Value] = set(tst.values()) if tst is not None else set()
            for v in term.operands():
                if v in exact_vals and v not in state_vals:
                    raise VerifyError(f'exact_i64 value {v.name} escapes into {b.name}\'s terminator')


def is_op(v: Value) -> bool:
    return isinstance(v, Op)


def is_phi(v: Value) -> bool:
    return isinstance(v, Phi)
