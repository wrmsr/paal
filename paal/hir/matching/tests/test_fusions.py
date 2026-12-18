# ruff: noqa: S101
"""Unit tests for the reusable effectful block-fusion harness (`paal.hir.matching.fusions`)."""
import typing as ta

from ....bytecode.decoding import DecodedInstr
from ....bytecode.decoding import decode
from ...ir.graphs import Block
from ...ir.graphs import Graph
from ...ir.graphs import Return
from ...ir.ops import BytesSlice
from ...ir.ops import BytesSliceToInt
from ...ir.ops import BytesToInt
from ...ir.ops import Close
from ...ir.ops import Const
from ...ir.ops import ConstInt
from ...ir.ops import Op
from ...ir.ops import Release
from ...ir.states import FrameState
from ...ir.states import StackEntry
from .. import FusionContext
from .. import FusionRule
from .. import FusionRuleSet
from .. import UseIndex
from .. import find_sole_kill_index
from .. import is_single_kill_op
from .. import remove_ops_in_order
from .. import rewound_state
from .. import run_fusions
from .. import scan_graph_uses
from .. import scrub_drops_in_range
from .. import state_mentions_non_drop


##


_DUMMY_INSTR = ta.cast(DecodedInstr, None)


def _new_empty_graph() -> tuple[Graph, Block]:
    def _noop() -> None:
        return None

    b = Block(number=0, note='entry')
    g = Graph(decoded=decode(_noop.__code__), nlocalsplus=0, entry=b, blocks=[b])
    return g, b


def _dummy_state(
        *,
        stack: tuple[StackEntry, ...] = (),
        drops: tuple[Op, ...] = (),
) -> FrameState:
    return FrameState(
        instr=None,  # type: ignore[arg-type]
        stack=stack,
        pending=(),
        live=(),
        drops=drops,
    )


def test_use_index_kill_detection_and_drop_scrubbing() -> None:
    g, b = _new_empty_graph()

    prod: Op = g.arena.alloc(Const, obj=b'abcd', type=bytes)
    other: Op = g.arena.alloc(Const, obj=b'xy', type=bytes)
    g.add(prod)
    g.add(other)

    # Intermediate Release with `prod` in tail args[1:] AND state.drops, followed by sole Close(prod).
    mid_rel: Op = g.arena.alloc(
        Release,
        at=_DUMMY_INSTR,
        args=[other, prod],
        state=_dummy_state(drops=(prod, other)),
    )
    kill: Op = g.arena.alloc(Close, args=[prod])
    g.add(mid_rel)
    g.add(kill)

    b.ops = [prod, other, mid_rel, kill]
    b.term = Return(value=other, owned=True)

    uses = UseIndex([b])
    assert uses.is_block_local(prod, b) is True
    assert uses.is_block_local(other, b) is False  # used in Return terminator

    assert is_single_kill_op(kill, prod) is True
    assert is_single_kill_op(mid_rel, prod) is False
    assert state_mentions_non_drop(mid_rel.state, prod) is False
    assert state_mentions_non_drop(_dummy_state(stack=(StackEntry(prod, True),)), prod) is True

    kill_idx = find_sole_kill_index(b.ops, 1, prod)
    assert kill_idx == 3

    scrub_drops_in_range(g, b.ops, 1, kill_idx, prod)
    assert mid_rel.args == [other]
    assert mid_rel.state is not None
    assert mid_rel.state.drops == (other,)

    # Observed Release must NOT qualify as a clean kill.
    obs_rel: Op = g.arena.alloc(Release, at=_DUMMY_INSTR, args=[prod], observed=True)
    b.ops[3] = obs_rel
    assert find_sole_kill_index(b.ops, 1, prod) == -1

    # Non-drop stack mention rejects kill scan.
    bad_op: Op = g.arena.alloc(ConstInt, value=1, state=_dummy_state(stack=(StackEntry(prod, True),)))
    b.ops = [prod, bad_op, kill]
    assert find_sole_kill_index(b.ops, 1, prod) == -1

    # Use after kill rejects kill scan.
    post_use: Op = g.arena.alloc(Close, args=[prod])
    b.ops = [prod, kill, post_use]
    assert find_sole_kill_index(b.ops, 1, prod) == -1
    g.dispose()


def test_fusion_ruleset_composition_and_run_fusions() -> None:
    g, b = _new_empty_graph()

    buf: Op = g.arena.alloc(Const, obj=b'\x01\x02\x03\x04', type=bytes)
    lo: Op = g.arena.alloc(ConstInt, value=0)
    hi: Op = g.arena.alloc(ConstInt, value=4)
    st = _dummy_state()
    sl: Op = g.arena.alloc(BytesSlice, args=[buf, lo, hi], state=st)
    bti: Op = g.arena.alloc(BytesToInt, big_endian=True, args=[sl], state=st)
    cl: Op = g.arena.alloc(Close, args=[sl])
    for o in (buf, lo, hi, sl, bti, cl):
        g.add(o)
    b.ops = [buf, lo, hi, sl, bti, cl]
    b.term = Return(value=bti, owned=False)

    class _MiniSliceToInt(FusionRule):
        @property
        def name(self) -> str:
            return 'mini-slice-to-int'

        @property
        def producer_types(self) -> tuple[type[Op], ...]:
            return (BytesSlice,)

        def try_fuse(self, ctx: FusionContext, block: Block, idx: int, op: Op) -> int | None:
            if not isinstance(op, BytesSlice) or idx + 1 >= len(block.ops):
                return None
            nxt = block.ops[idx + 1]
            if not isinstance(nxt, BytesToInt) or nxt.args[0] is not op:
                return None
            scan = scan_graph_uses(ctx.order, op, skip_ops=frozenset((op, nxt)))
            if scan is None:
                return None
            fused: Op = ctx.graph.arena.alloc(
                BytesSliceToInt,
                big_endian=nxt.big_endian,
                args=list(op.args),
                state=op.state,
            )
            ctx.graph.add(fused)
            block.ops[idx:idx + 2] = [fused]
            ctx.repl[nxt] = fused
            remove_ops_in_order(ctx.order, set(scan.kills))
            return idx + 1

    rs_empty = FusionRuleSet.of(name='empty')
    rs_one = FusionRuleSet.of(_MiniSliceToInt(), name='mini')
    rs_comb = rs_empty + rs_one
    assert isinstance(rs_comb.by_producer, frozendict)
    assert BytesSlice in rs_comb.by_producer

    assert run_fusions(g, [b], rs_comb) is True
    assert any(isinstance(o, BytesSliceToInt) for o in b.ops)
    assert not any(isinstance(o, BytesSlice) for o in b.ops)
    assert not any(isinstance(o, Close) for o in b.ops)
    assert isinstance(b.term, Return)
    assert isinstance(b.term.value, BytesSliceToInt)

    # Test UseIndex.transfer / merge_into / drop and rewound_state.
    fused_op = b.term.value
    uses = UseIndex([b])
    assert uses.is_block_local(buf, b) is True
    assert uses.is_block_local(fused_op, b) is False
    uses.transfer(fused_op, sl)
    assert sl in uses.phi_or_term_used
    assert fused_op not in uses.phi_or_term_used
    uses.merge_into(lo, sl, extra_block=b)
    assert lo in uses.phi_or_term_used
    assert sl not in uses.use_blocks
    uses.drop(lo)
    assert lo not in uses.use_blocks
    assert lo not in uses.phi_or_term_used

    assert rewound_state(st, ()) is st
    st2 = rewound_state(st, (buf, lo))
    assert st2.drops == (buf, lo)
    g.dispose()
