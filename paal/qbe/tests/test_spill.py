"""Spill costs, loop pressure, fixed registers and call-boundary preferences."""
import pytest

from ..analysis import cfg
from ..ir.insbuf import InsBuf
from ..ir.ops import O
from ..ir.types import KL
from ..ir.types import MEM
from ..ir.types import TMP0
from ..ir.types import BSet
from ..ir.types import Fn
from ..ir.types import Ins
from ..ir.types import Mem
from ..ir.types import Target
from ..ir.types import Tmp
from ..regalloc.spill.cost import _aggregate_loops
from ..regalloc.spill.cost import fill_cost
from ..regalloc.spill.spiller import _Spill


@pytest.mark.parametrize('stride', [3, 33, 1024])
def test_loop_sets_include_the_header_and_ignore_cold_pads(stride):
    fn = Fn()
    try:
        # A large outer loop and a small inner loop. Choose both dense and sparse
        # temporary numbering and give the cold block the highest pressure.
        blocks = [cfg.new_blk(fn) for _ in range(80)]
        fn.rpo = blocks
        fn.start = blocks[0]
        fn.nblk = len(blocks)
        for n, b in enumerate(blocks):
            b.id = n
            b.gen.init(TMP0 + stride * len(blocks))
            b.gen.set(TMP0 + n * stride)
            b.nlive0 = n
            if n:
                blocks[n - 1].link = b
                blocks[n - 1].s1 = b
        blocks[17].s2 = blocks[8]
        blocks[17].gen.set(4)
        blocks[12].name = 'helper.cold'
        blocks[12].nlive0 = 999
        blocks[12].gen.set(5)
        blocks[-1].s1 = blocks[1]
        cfg.fill_preds(fn)
        _aggregate_loops(fn)
        for first, last in ((1, 79), (8, 17)):
            want = {TMP0 + n * stride for n in range(first, last + 1) if n != 12}
            assert set(blocks[first].gen) == want | {4}
            assert blocks[first].nlive0 == last
    finally:
        cfg.free_fn(fn)


def test_spill_cost_counts_addresses_and_saturates():
    fn = Fn(tmp=[Tmp(cls=KL) for _ in range(TMP0 + 3)])
    try:
        b = cfg.new_blk(fn)
        fn.start = b
        fn.rpo = [b]
        fn.nblk = 1
        b.loop = 1
        fn.mem.append(Mem(base=TMP0, index=TMP0 + 1, scale=8))
        b.ins = [Ins(O.load, KL, TMP0 + 2, MEM(0))]
        fill_cost(fn)
        assert [t.cost for t in fn.tmp[TMP0:]] == [16, 16, 16]
        b.loop = 100_000_000
        b.ins *= 10
        fill_cost(fn)
        assert [t.cost for t in fn.tmp[TMP0:]] == [0x7fffffff] * 3
    finally:
        cfg.free_fn(fn)


@pytest.mark.parametrize(('costs', 'uses', 'position', 'want'), [
    ((2, 2), {TMP0: 20, TMP0 + 1: 12}, 10, TMP0 + 1),
    ((3, 2), {TMP0: 20, TMP0 + 1: 12}, 10, TMP0),
    ((2, 2), {TMP0: 100, TMP0 + 1: 60}, 10, TMP0),
    ((2, 2), {TMP0: 20, TMP0 + 1: 12}, -1, TMP0),
])
def test_only_equal_costs_and_nearby_uses_break_call_boundary_ties(costs, uses, position, want):
    state = _Spill(InsBuf(), Target(name='test'))
    state._tmp = [Tmp(cls=KL) for _ in range(TMP0 + 2)]
    state._tmp[TMP0].cost, state._tmp[TMP0 + 1].cost = costs
    state._call_position = position
    state._next_use = uses
    live = BSet(TMP0 + 2)
    live.set(TMP0)
    live.set(TMP0 + 1)
    state._limit(live, 1, None)
    assert list(live) == [want]
    assert state._tmp[want].slot == -1


def test_fixed_registers_win_even_when_a_virtual_cost_saturates():
    state = _Spill(InsBuf(), Target(name='test'))
    state._tmp = [Tmp(cls=KL, cost=0xFFFFFFFF) for _ in range(TMP0 + 1)]
    state._call_position = 10
    state._next_use = {TMP0: 11}
    live = BSet(TMP0 + 1)
    live.set(1)
    live.set(TMP0)
    state._limit(live, 1, None)
    assert list(live) == [1]


def test_the_existing_mandatory_use_preference_still_wins():
    state = _Spill(InsBuf(), Target(name='test'))
    state._tmp = [Tmp(cls=KL) for _ in range(TMP0 + 2)]
    state._tmp[TMP0].cost = 100
    state._tmp[TMP0 + 1].cost = 1
    state._call_position = 10
    state._next_use = {TMP0: 11}
    live = BSet(TMP0 + 2)
    live.set(TMP0)
    live.set(TMP0 + 1)
    mandatory = BSet(TMP0 + 2)
    mandatory.set(TMP0 + 1)
    state._limit(live, 1, mandatory)
    assert list(live) == [TMP0 + 1]


def test_cold_only_spill_stores_sink_to_cold_edge():
    import io

    from ..arch.amd64.targ import t_amd64_sysv
    from ..driver import Driver

    # %x is kept in a caller-saved register on the hot path and evicted only by a call in @slow.cold.
    # Its spill store must move off @start onto the @slow.cold path (zero spill stores in @start).
    il = """
export function l $f(l %a, l %b, l %c, l %d, l %e, l %flag) {
@start
    %s1 =l add %a, %b
    %s2 =l add %c, %d
    %s3 =l add %s1, %e
    %s4 =l xor %s2, %e
    %s5 =l sub %s1, %c
    %s6 =l add %s3, %s4
    jnz %flag, @slow.cold, @fast
@fast
    %r1 =l add %s1, %s2
    %r2 =l add %s3, %s4
    %r3 =l add %s5, %s6
    %r4 =l add %r1, %r2
    %r5 =l add %r4, %r3
    ret %r5
@slow.cold
    %k =l call $helper(l %s1)
    %t1 =l add %k, %s2
    %t2 =l add %t1, %s3
    %t3 =l add %t2, %s4
    %t4 =l add %t3, %s5
    %t5 =l add %t4, %s6
    ret %t5
}
"""
    buf = io.StringIO()
    Driver(t_amd64_sysv(), buf).parse(io.StringIO(il), '-')
    asm = buf.getvalue()
    # The hot entry block (before first jump) must have no spill stores to (%rbp)
    entry_lines = []
    for line in asm.splitlines():
        s = line.strip()
        if s.startswith(('j', 'ret')):
            break
        entry_lines.append(s)
    assert not any('(%rbp)' in l and l.startswith('mov') and l.endswith('(%rbp)') for l in entry_lines), asm
