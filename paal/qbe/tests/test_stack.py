"""Stack-slot reuse must respect loops, mixed widths, explicit allocations and escaped addresses."""
import pytest

from .. import cfg
from ..ops import J
from ..ops import O
from ..stack import reuse_slots
from ..types import CON_Z
from ..types import KL
from ..types import KW
from ..types import MEM
from ..types import SLOT
from ..types import TMP
from ..types import Fn
from ..types import Ins
from ..types import Mem
from ..types import R
from ..types import Tmp


@pytest.fixture
def function():
    fn = Fn()
    fn.start = cfg.new_blk(fn)
    fn.start.jmp.type = J.ret0
    try:
        yield fn
    finally:
        cfg.free_fn(fn)


def test_disjoint_values_reuse_aligned_space_after_explicit_allocations(function):
    fn = function
    fn.slot = 10
    fn.tmp = [Tmp(cls=KL, slot=4), Tmp(cls=KL, slot=6), Tmp(cls=KW, slot=8)]
    explicit = Ins(O.addr, KL, TMP(1), [SLOT(0), R])
    incoming = Ins(O.copy, KL, TMP(2), [SLOT(-2), R])
    fn.start.ins = [
        explicit,
        incoming,
        Ins(O.storel, KW, R, [CON_Z, SLOT(4)]),
        Ins(O.copy, KL, TMP(1), [SLOT(4), R]),
        Ins(O.storew, KW, R, [CON_Z, SLOT(8)]),
        Ins(O.copy, KW, TMP(1), [SLOT(8), R]),
        Ins(O.storel, KW, R, [CON_Z, SLOT(6)]),
        Ins(O.copy, KL, TMP(1), [SLOT(6), R]),
    ]
    cfg.fill_cfg(fn)
    assert reuse_slots(fn, 4)
    assert fn.slot == 8  # the spill area retains the spiller's 16-byte alignment
    assert all(t.slot == 4 for t in fn.tmp)
    assert explicit.arg[0] == SLOT(0)
    assert incoming.arg[0] == SLOT(-2)


def test_a_trailing_word_spill_does_not_misalign_eight_byte_slots(function):
    fn = function
    fn.slot = 8
    fn.tmp = [Tmp(cls=KL, slot=0), Tmp(cls=KW, slot=2)]
    fn.start.ins = [
        Ins(O.storel, KW, R, [CON_Z, SLOT(0)]),
        Ins(O.storew, KW, R, [CON_Z, SLOT(2)]),
        Ins(O.copy, KW, TMP(1), [SLOT(2), R]),
        Ins(O.copy, KL, TMP(1), [SLOT(0), R]),
    ]
    cfg.fill_cfg(fn)
    assert reuse_slots(fn, 0)
    assert fn.slot == 4
    assert fn.start.ins[0].arg[1].val % 2 == 0


def test_word_spills_can_fill_the_hole_before_an_aligned_long(function):
    fn = function
    fn.slot = 12
    fn.tmp = [Tmp(cls=KW, slot=4), Tmp(cls=KL, slot=6), Tmp(cls=KW, slot=10)]
    fn.start.ins = [
        Ins(O.storew, KW, R, [CON_Z, SLOT(4)]),
        Ins(O.storel, KW, R, [CON_Z, SLOT(6)]),
        Ins(O.storew, KW, R, [CON_Z, SLOT(10)]),
        Ins(O.copy, KW, TMP(1), [SLOT(4), R]),
        Ins(O.copy, KL, TMP(1), [SLOT(6), R]),
        Ins(O.copy, KW, TMP(1), [SLOT(10), R]),
    ]
    cfg.fill_cfg(fn)
    assert reuse_slots(fn, 4)
    assert fn.slot == 8
    assert [t.slot for t in fn.tmp] == [4, 6, 5]


def test_a_four_byte_explicit_allocation_keeps_its_original_alignment(function):
    fn = function
    fn.slot = 9
    fn.tmp = [Tmp(cls=KL, slot=1), Tmp(cls=KW, slot=3)]
    fn.start.ins = [
        Ins(O.storel, KW, R, [CON_Z, SLOT(1)]),
        Ins(O.storew, KW, R, [CON_Z, SLOT(3)]),
        Ins(O.copy, KL, TMP(1), [SLOT(1), R]),
        Ins(O.copy, KW, TMP(1), [SLOT(3), R]),
    ]
    cfg.fill_cfg(fn)
    assert reuse_slots(fn, 1)
    assert fn.slot == 5  # preserve the prefix's parity, rather than rounding the whole function to an even size
    assert fn.tmp[0].slot == 1


def test_a_value_live_around_a_loop_cannot_share_the_loop_scratch_slot(function):
    fn = function
    fn.slot = 8
    fn.tmp = [Tmp(cls=KL, slot=0), Tmp(cls=KL, slot=2), Tmp(cls=KL, slot=6)]
    start = fn.start
    loop = cfg.new_blk(fn)
    done = cfg.new_blk(fn)
    start.link = start.s1 = loop
    start.jmp.type = J.jmp
    start.ins = [Ins(O.storel, KW, R, [CON_Z, SLOT(0)])]
    loop.link = loop.s2 = done
    loop.s1 = loop
    loop.jmp.type = J.jnz
    loop.jmp.arg = TMP(1)
    loop.ins = [
        Ins(O.storel, KW, R, [CON_Z, SLOT(2)]),
        Ins(O.copy, KL, TMP(1), [SLOT(2), R]),
    ]
    done.jmp.type = J.ret0
    done.ins = [Ins(O.copy, KL, TMP(1), [SLOT(0), R])]
    cfg.fill_cfg(fn)
    assert reuse_slots(fn, 0)
    assert fn.slot == 4
    assert start.ins[0].arg[1] != loop.ins[0].arg[1]
    assert done.ins[0].arg[0] == start.ins[0].arg[1]


@pytest.mark.parametrize('escape', ['address', 'memory', 'wide', 'unknown'])
def test_unfamiliar_or_escaped_spill_locations_keep_the_original_layout(function, escape):
    fn = function
    fn.slot = 6
    fn.tmp = [Tmp(cls=KW, slot=0), Tmp(cls=KW, slot=4)]
    fn.start.ins = [
        Ins(O.storew, KW, R, [CON_Z, SLOT(0)]),
        Ins(O.copy, KW, TMP(1), [SLOT(0), R]),
        Ins(O.storew, KW, R, [CON_Z, SLOT(4)]),
        Ins(O.copy, KW, TMP(1), [SLOT(4), R]),
    ]
    if escape == 'address':
        extra = Ins(O.addr, KL, TMP(1), [SLOT(0), R])
    elif escape == 'memory':
        fn.mem.append(Mem(base=SLOT(0)))
        extra = Ins(O.load, KL, TMP(1), [MEM(0), R])
    elif escape == 'wide':
        extra = Ins(O.copy, KL, TMP(1), [SLOT(0), R])
    else:
        extra = Ins(O.copy, KW, TMP(1), [SLOT(2), R])
    fn.start.ins.append(extra)
    cfg.fill_cfg(fn)
    before = [list(i.arg) for i in fn.start.ins]
    assert not reuse_slots(fn, 0)
    assert fn.slot == 6
    assert [i.arg for i in fn.start.ins] == before


def test_cold_tail_layout_does_not_prevent_interference_slot_reuse(function):
    fn = function
    fn.slot = 8
    fn.tmp = [Tmp(cls=KL, slot=0), Tmp(cls=KL, slot=2)]
    start = fn.start
    hot = cfg.new_blk(fn)
    hot.name = 'hot'
    cold = cfg.new_blk(fn)
    cold.name = 'miss.cold'
    # Place cold at the end of b.link, mirroring driver.py's hot/cold partition.
    start.s1 = hot
    start.s2 = cold
    start.jmp.type = J.jnz
    start.jmp.arg = TMP(1)
    start.ins = [Ins(O.storel, KW, R, [CON_Z, SLOT(0)])]
    hot.jmp.type = J.ret0
    hot.ins = [
        Ins(O.storel, KW, R, [CON_Z, SLOT(2)]),
        Ins(O.copy, KL, TMP(1), [SLOT(2), R]),
    ]
    cold.jmp.type = J.ret0
    cold.ins = [Ins(O.copy, KL, TMP(1), [SLOT(0), R])]
    start.link = hot
    hot.link = cold
    cold.link = None
    cfg.fill_cfg(fn)
    assert reuse_slots(fn, 0)
    assert fn.slot == 4
    # SLOT(0) is only live into cold and SLOT(2) only in hot, so they do not interfere.
    assert fn.tmp[0].slot == fn.tmp[1].slot == 0


def test_prefer_high_places_hotter_spill_closest_to_frame_pointer(function):
    fn = function
    fn.slot = 8
    fn.tmp = [Tmp(cls=KL, slot=0), Tmp(cls=KL, slot=2)]
    fn.start.ins = [
        Ins(O.storel, KW, R, [CON_Z, SLOT(0)]),
        Ins(O.storel, KW, R, [CON_Z, SLOT(2)]),
        Ins(O.copy, KL, TMP(1), [SLOT(2), R]),
        Ins(O.copy, KL, TMP(1), [SLOT(2), R]),
        Ins(O.copy, KL, TMP(1), [SLOT(2), R]),
        Ins(O.copy, KL, TMP(1), [SLOT(0), R]),
    ]
    cfg.fill_cfg(fn)
    assert reuse_slots(fn, 0, prefer_high=True)
    assert fn.slot == 4
    # SLOT(2) is accessed 4x vs SLOT(0) 2x, so SLOT(2) gets the higher offset (closest to %rbp).
    assert fn.tmp[1].slot == 2
    assert fn.tmp[0].slot == 0


def test_reuse_slots_wide_bitsets_with_mixed_widths_and_alignment() -> None:
    """Exercises `_reuse_slots_wide` (`nslot > 58`) with mixed 1-slot/2-slot spills, interference, and reuse."""

    for prefer_high in (False, True):
        fn = Fn()
        start = cfg.new_blk(fn)
        start.name = 'start'
        start.jmp.type = J.ret0
        fn.start = start

        # Build 70 spill slots (> 58 wide threshold):
        # - First 40 sequential non-overlapping 2-slot (KL) spills (all can share slot 0!)
        # - Next 20 sequential non-overlapping 1-slot (KW) spills (all can share slot 0!)
        # - Final 10 simultaneously live mixed spills (5 KL + 5 KW) that all interfere with each other.
        tmps: list[Tmp] = []
        ins: list[Ins] = []
        cur = 0
        seq_kl: list[int] = []
        for _ in range(40):
            if cur & 1:
                cur += 1
            tmps.append(Tmp(cls=KL, slot=cur))
            ins.append(Ins(O.storel, KW, R, [CON_Z, SLOT(cur)]))
            ins.append(Ins(O.copy, KL, TMP(1), [SLOT(cur), R]))
            seq_kl.append(len(tmps) - 1)
            cur += 2

        seq_kw: list[int] = []
        for _ in range(20):
            tmps.append(Tmp(cls=KW, slot=cur))
            ins.append(Ins(O.storew, KW, R, [CON_Z, SLOT(cur)]))
            ins.append(Ins(O.copy, KW, TMP(1), [SLOT(cur), R]))
            seq_kw.append(len(tmps) - 1)
            cur += 1

        live_kl: list[int] = []
        live_kw: list[int] = []
        live_slots: list[tuple[int, int]] = []  # (tmp_idx, width)
        for _k in range(5):
            if cur & 1:
                cur += 1
            tmps.append(Tmp(cls=KL, slot=cur))
            ins.append(Ins(O.storel, KW, R, [CON_Z, SLOT(cur)]))
            live_kl.append(len(tmps) - 1)
            live_slots.append((len(tmps) - 1, 2))
            cur += 2
            tmps.append(Tmp(cls=KW, slot=cur))
            ins.append(Ins(O.storew, KW, R, [CON_Z, SLOT(cur)]))
            live_kw.append(len(tmps) - 1)
            live_slots.append((len(tmps) - 1, 1))
            cur += 1
        # Read all 10 simultaneously live slots after all 10 are written -> full 10-clique interference.
        for tidx, w in live_slots:
            s = tmps[tidx].slot
            ins.append(Ins(O.copy, KL if w == 2 else KW, TMP(1), [SLOT(s), R]))

        try:
            fn.tmp = tmps
            fn.slot = cur
            start.ins = ins
            cfg.fill_cfg(fn)
            orig_slot = fn.slot
            assert reuse_slots(fn, 0, prefer_high=prefer_high)
            # 5*2 + 5*1 = 15 (rounded to 16), dramatically smaller than orig_slot (>115).
            assert fn.slot <= 16 and fn.slot < orig_slot // 5

            # Every KL slot must be 2-slot (even) aligned.
            for tidx in seq_kl + live_kl:
                assert fn.tmp[tidx].slot % 2 == 0

            # The 10 simultaneously live slots must occupy pairwise disjoint slot ranges.
            occupied: set[int] = set()
            for tidx, w in live_slots:
                s = fn.tmp[tidx].slot
                for off in range(w):
                    assert (s + off) not in occupied
                    occupied.add(s + off)
        finally:
            cfg.free_fn(fn)
