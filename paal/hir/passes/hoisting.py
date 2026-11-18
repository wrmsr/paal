"""
Unboxes that are the same every trip round a loop, made once before it (docs/76).

`for x in xs: t += x * k` reads `k`'s float out of its object every trip - a type check and a load - though `k` is
one object for the whole loop: a value defined before it. An exact int or float cannot change its value or its
type, whatever runs, so the number read out of one is the same wherever it is read: the unbox moves to the block
the loop is entered from.

It can leave to the interpreter (the object is not the type the profile had): from where it now stands, that is
the frame as it is on arriving at the loop's first instruction, before any trip - the state the header's own first
instruction has, with each value that goes round the loop replaced by what it is on the way in. A loop that would
never have reached the unbox may then leave where before it would not have: slower, never different.

Only for a loop with one way in, through a block that goes nowhere else, and whose header is passed on every way
to every one of its blocks: a loop that is resumed into (a generator's), or has a handler's entry in it, is left
alone - what was read on the way in would not be there on the other way.
"""
from ..ir.graphs import Block
from ..ir.graphs import Graph
from ..ir.graphs import Jump
from ..ir.graphs import dominators
from ..ir.ops import Op
from ..ir.ops import UnboxFloat
from ..ir.ops import UnboxInt
from ..ir.states import FrameState
from ..ir.values import Value
from .base import Pass


##


def _dominates(idom: dict[Block, Block | None], a: Block, b: Block) -> bool:
    at: Block | None = b
    while at is not None:
        if at is a:
            return True
        at = idom.get(at)
    return False


def _entry_state(graph: Graph, header: Block) -> FrameState | None:
    """The frame on arriving at the header's first instruction: what its first instruction's own state says."""

    label = header.note
    block = next((b for b in graph.decoded.blocks if b.label == label), None)
    if block is None or not block.instrs:
        return None
    first = block.instrs[0].offset
    state: FrameState | None = None
    for op in header.ops:
        if op.state is not None:
            state = op.state
            break
    if state is None:
        state = getattr(header.term, 'state', None)
    if state is None or state.instr.offset != first or state.drops:
        return None
    return state


class HoistUnboxes(Pass):
    @property
    def name(self) -> str:
        return 'hoist-unboxes'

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
        # (outermost first: an unbox goes as far out as it can in one step)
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

            made: dict[tuple[type, Value], Op] = {}
            repl: dict[Value, Value] = {}
            for b in sorted(body, key=lambda b: index[b]):
                kept: list[Op] = []
                for op in b.ops:
                    if (
                            not isinstance(op, (UnboxInt, UnboxFloat)) or
                            op.maybe_null or
                            where.get(op.args[0]) in body or
                            op.args[0] not in where
                    ):
                        kept.append(op)
                        continue
                    key = (type(op), op.args[0])
                    first = made.get(key)
                    if first is None:
                        made[key] = op
                        op.state = entry
                        pre.ops.append(op)
                        where[op] = pre
                    else:
                        repl[op] = first
                    changed = True
                b.ops = kept
            graph.replace(repl)
        return changed
