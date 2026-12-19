"""
Reusable effectful block-fusion harness (Species C) for HIR passes.

Factors out the def-use index, `FrameState` cleanliness checks, refcount-kill discovery, and `state.drops` scrubbing
that imperative producer-consumer fusions (`BytesSlice -> BytesToInt`, `Item(str) -> Ord/StrEqual`,
`SetBinop -> SetIorSub/SetAndLen`, etc.) otherwise duplicate. Completely injector-oblivious: fusion rules are
immutable values composed into a `FusionRuleSet` and indexed by exact producer `type(op)` in a `frozendict`.
"""
import abc
import typing as ta

from ...utils import dataclasses as dc
from ...utils.abstract import Abstract
from ..ir.graphs import Block
from ..ir.graphs import Graph
from ..ir.ops import Close
from ..ir.ops import Op
from ..ir.ops import Release
from ..ir.states import FrameState
from ..ir.values import Value


##
# Shared def-use index & FrameState / refcount-kill helpers


@ta.final
class UseIndex:
    """Shared per-pass def-use index across reachable blocks (built once per fusion run)."""

    def __init__(self, order: ta.Sequence[Block]) -> None:
        super().__init__()

        phi_or_term_used: set[Value] = set()
        use_blocks: dict[Value, set[Block]] = {}

        for b in order:
            for phi in b.phis:
                for v in phi.incoming:
                    phi_or_term_used.add(v)
                    use_blocks.setdefault(v, set()).add(b)
            for op in b.ops:
                for v in op.operands():
                    use_blocks.setdefault(v, set()).add(b)
            if b.term is not None:
                for v in b.term.operands():
                    phi_or_term_used.add(v)
                    use_blocks.setdefault(v, set()).add(b)

        self.phi_or_term_used = phi_or_term_used
        self.use_blocks = use_blocks

    def is_block_local(self, v: Value, block: Block) -> bool:
        """True iff `v` is never used by any `Phi`/terminator and all its op uses lie strictly inside `block`."""

        if v in self.phi_or_term_used:
            return False
        blks = self.use_blocks.get(v)
        return blks is not None and len(blks) == 1 and block in blks

    def transfer(self, old: Value, new: Value) -> None:
        blks = self.use_blocks.pop(old, None)
        if blks is not None:
            self.use_blocks[new] = blks
        if old in self.phi_or_term_used:
            self.phi_or_term_used.discard(old)
            self.phi_or_term_used.add(new)

    def drop(self, v: Value) -> None:
        self.use_blocks.pop(v, None)
        self.phi_or_term_used.discard(v)

    def merge_into(self, dst: Value, src: Value, *, extra_block: Block | None = None) -> None:
        merged = set(self.use_blocks.pop(src, ()))
        if extra_block is not None:
            merged.add(extra_block)
        existing = self.use_blocks.get(dst)
        if existing is not None:
            existing.update(merged)
        elif merged:
            self.use_blocks[dst] = merged
        if src in self.phi_or_term_used:
            self.phi_or_term_used.discard(src)
            self.phi_or_term_used.add(dst)


def rewound_state(base: FrameState, extra_drops: ta.Sequence[Value]) -> FrameState:
    """Return `base` with `extra_drops` appended to `base.drops` (or `base` unchanged when empty)."""

    if not extra_drops:
        return base
    return FrameState(
        base.instr,
        base.stack,
        base.pending,
        base.live,
        (*base.drops, *extra_drops),
        base.callee,
    )


def is_single_kill_op(op: Op, val: Value) -> bool:
    """True iff `op` is a pure single-operand `Close(val)` or non-observed `Release(val)` not mentioning `val`."""

    if isinstance(op, Close) and len(op.args) == 1 and op.args[0] is val:
        return True
    if (
            isinstance(op, Release) and
            not op.observed and
            len(op.args) == 1 and
            op.args[0] is val and
            (op.state is None or not any(sv is val for sv in op.state.values()))
    ):
        return True
    return False


def state_mentions_non_drop(st: FrameState | None, val: Value) -> bool:
    """True iff `st` references `val` anywhere outside `st.drops` (stack, pending, live, or callee chain)."""

    if st is None:
        return False
    if any(e.value is val for e in st.stack):
        return True
    if any(v is val for _, v in st.pending):
        return True
    if any(v is val for _, v in st.live):
        return True
    if st.callee is not None and any(v is val for v in st.callee.values()):
        return True
    return False


def find_sole_kill_index(ops: ta.Sequence[Op], start_idx: int, val: Value) -> int:
    """
    Scan `ops[start_idx:]` for the single `Close`/`Release` that kills `val`, verifying that every intermediate
    mention of `val` is solely in `Release.args[1:]` or `FrameState.drops` and no uses appear after the kill.

    Returns the index of the kill op, or `-1` if `val` escapes or is not cleanly killed.
    """

    kill_idx = -1
    for m in range(start_idx, len(ops)):
        mop = ops[m]
        if not any(v is val for v in mop.operands()):
            continue

        if kill_idx >= 0:
            return -1

        if isinstance(mop, Close) and mop.args[0] is val:
            kill_idx = m
            continue

        if (
                isinstance(mop, Release) and
                not mop.observed and
                mop.args[0] is val and
                not any(a is val for a in mop.args[1:]) and
                (mop.state is None or not any(v is val for v in mop.state.values()))
        ):
            kill_idx = m
            continue

        if isinstance(mop, Release) and mop.args[0] is val:
            return -1

        if not isinstance(mop, Release) and any(a is val for a in mop.args):
            return -1

        if state_mentions_non_drop(mop.state, val):
            return -1

    return kill_idx


def scrub_drops_in_range(
        graph: Graph,
        ops: ta.Sequence[Op],
        start_idx: int,
        end_idx: int,
        val: Value,
) -> None:
    """Remove `val` from `Release.args[1:]` and `FrameState.drops` across `ops[start_idx:end_idx]`."""

    for m in range(start_idx, end_idx):
        mop = ops[m]
        if isinstance(mop, Release) and any(a is val for a in mop.args[1:]):
            mop.args = [mop.args[0], *(a for a in mop.args[1:] if a is not val)]
        if mop.state is not None and any(v is val for v in mop.state.drops):
            mop.state = FrameState(
                mop.state.instr,
                mop.state.stack,
                mop.state.pending,
                mop.state.live,
                tuple(v for v in mop.state.drops if v is not val),
                mop.state.callee,
            )


@dc.dataclass(frozen=True, slots=True)
class GraphUseScan:
    consumers: tuple[tuple[Block, Op], ...] = dc.field(metadata=dc.field_options(repr_fn='short').metadata)
    kills: tuple[Op, ...] = dc.field(metadata=dc.field_options(repr_fn='short').metadata)


def scan_graph_uses(
        order: ta.Sequence[Block],
        producer: Op,
        *,
        skip_ops: ta.AbstractSet[Op] = frozenset(),
        match_consumer: ta.Callable[[Op], bool] | None = None,
        allow_consumer_state: ta.Callable[[Op], bool] | None = None,
) -> GraphUseScan | None:
    """
    Scan all reachable blocks for uses of `producer`, partitioning them into matched consumers and clean refcount
    kills (`Close` / non-observed `Release`). Returns `None` if any unmatched op or disallowed `FrameState` uses
    `producer`.
    """

    consumers: list[tuple[Block, Op]] = []
    kills: list[Op] = []

    for ob in order:
        for o in ob.ops:
            if o is producer or o in skip_ops:
                continue

            if any(a is producer for a in o.args):
                if match_consumer is not None and match_consumer(o):
                    consumers.append((ob, o))
                elif is_single_kill_op(o, producer):
                    kills.append(o)
                else:
                    return None

            if o.state is not None and any(sv is producer for sv in o.state.values()):
                if allow_consumer_state is None or not allow_consumer_state(o):
                    return None

    return GraphUseScan(consumers=tuple(consumers), kills=tuple(kills))


def remove_ops_in_order(order: ta.Sequence[Block], kill_set: ta.AbstractSet[Op]) -> None:
    """Remove every op in `kill_set` from all blocks in `order`."""

    if not kill_set:
        return
    for ob in order:
        if any(o in kill_set for o in ob.ops):
            ob.ops = [o for o in ob.ops if o not in kill_set]


# Composable FusionRule & FusionRuleSet


@ta.final
class FusionContext:
    """Mutable context shared by all `FusionRule`s during a single fusion sweep."""

    def __init__(self, graph: Graph, order: list[Block], uses: UseIndex) -> None:
        super().__init__()

        self.graph = graph
        self.order = order
        self.uses = uses
        self.repl: dict[Value, Value] = {}


class FusionRule(Abstract):
    """A single effectful producer-consumer fusion rule triggered by exact producer `Op` class(es)."""

    @property
    @abc.abstractmethod
    def name(self) -> str:
        raise NotImplementedError

    @property
    @abc.abstractmethod
    def producer_types(self) -> tuple[type[Op], ...]:
        raise NotImplementedError

    @abc.abstractmethod
    def try_fuse(self, ctx: FusionContext, block: Block, idx: int, op: Op) -> int | None:
        """
        Attempt to fuse `op` at `block.ops[idx]`.

        Returns the next block index to scan if a fusion was committed, or `None` if no fusion applied.
        """

        raise NotImplementedError


@ta.final
@dc.dataclass(frozen=True, slots=True)
class FusionRuleSet:
    """Immutable, composable collection of `FusionRule`s indexed by exact producer `type(op)` in a `frozendict`."""

    rules: tuple[FusionRule, ...] = dc.field(metadata=dc.field_options(repr_fn='short').metadata)
    by_producer: ta.Mapping[type[Op], tuple[FusionRule, ...]] = (
        dc.field(metadata=dc.field_options(repr_fn='short').metadata)
    )
    name: str = ''

    @classmethod
    def of(cls, *items: FusionRule | FusionRuleSet, name: str = '') -> FusionRuleSet:
        flat: list[FusionRule] = []
        for item in items:
            if isinstance(item, FusionRuleSet):
                flat.extend(item.rules)
            else:
                flat.append(item)
        grouped: dict[type[Op], list[FusionRule]] = {}
        for r in flat:
            for pt in r.producer_types:
                grouped.setdefault(pt, []).append(r)
        return cls(
            rules=tuple(flat),
            by_producer=frozendict({k: tuple(v) for k, v in grouped.items()}),
            name=name,
        )

    def __add__(self, other: FusionRuleSet) -> FusionRuleSet:
        if not isinstance(other, FusionRuleSet):
            return NotImplemented
        return FusionRuleSet.of(self, other, name=f'{self.name}+{other.name}' if (self.name and other.name) else '')


def run_fusions(
        graph: Graph,
        order: list[Block],
        ruleset: FusionRuleSet,
        *,
        apply_repl_at_end: bool = True,
) -> bool:
    """
    Run all `FusionRule`s in `ruleset` over `order` using one shared `UseIndex` and O(1) `frozendict` producer lookup.
    """

    by_prod = ruleset.by_producer
    if not by_prod:
        return False

    uses = UseIndex(order)
    ctx = FusionContext(graph, order, uses)
    changed = False

    for b in order:
        i = 0
        while i < len(b.ops):
            op = b.ops[i]
            cand = by_prod.get(type(op))
            if cand is not None:
                fused_next: int | None = None
                for rule in cand:
                    nxt = rule.try_fuse(ctx, b, i, op)
                    if nxt is not None:
                        fused_next = nxt
                        changed = True
                        break
                if fused_next is not None:
                    i = fused_next
                    continue
            i += 1

    if apply_repl_at_end and ctx.repl:
        graph.replace(ctx.repl)
    return changed
