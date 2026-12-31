"""Tests for value-ranked inlining budget reservation, loop-depth caps, and post-lift retraction (#5)."""
import math

import pytest

from ...bytecode.decoding import decode
from ..ir.graphs import Block
from ..ir.graphs import Graph
from ..ir.graphs import SplicedSiteRecord
from ..lifting.capabilities.inliningstate import InliningConfig
from ..lifting.inlining.planner import choose_retracted_splices
from ..lifting.inlining.planner import compute_block_depths
from ..testing import drive
from ..testing import graph_of
from ..testing import hir_session


##
# Module-level helpers (avoid `<locals>` for Vault/direct-entry cleanliness)


def _setup_heavy_a(x: int) -> int:
    a = x + 1
    b = a * 3 + 2
    c = b ^ (a + 5)
    d = c + (b * 7)
    e = d - (a * 2)
    f = e + (c * 3)
    g = f ^ (d + 11)
    h = g + (e * 5)
    i = h - (f * 2)
    j = i + (g * 3)
    return j + 1


def _setup_heavy_b(x: int) -> int:
    a = x + 2
    b = a * 5 + 3
    c = b ^ (a + 7)
    d = c + (b * 3)
    e = d - (a * 4)
    f = e + (c * 2)
    g = f ^ (d + 13)
    h = g + (e * 7)
    i = h - (f * 3)
    j = i + (g * 5)
    return j + 2


def _hot_loop_helper(x: int, y: int) -> int:
    a = x + y
    b = a * 3 + 1
    c = b ^ (x + 5)
    d = c + (y * 7)
    e = d - (a * 2)
    f = e + (c * 3)
    g = f ^ (d + 9)
    h = g + (e * 5)
    i = h - (f * 2)
    j = i + (g * 3)
    return j + x


def _preloop_vs_loop_caller(n: int, x: int) -> int:
    # Pre-loop setup calls appear earlier in lexical RPO order than the hot loop.
    acc = _setup_heavy_a(x) + _setup_heavy_b(x + 1)
    for i in range(n):
        acc = (acc + _hot_loop_helper(i, x)) & 0xFFFFFF
    return acc


def _cold_branch_helper(x: int) -> int:
    a = x * 3 + 1
    b = a + 7
    c = b * 5 - 2
    d = c ^ a
    e = d + b * 2
    f = e - c
    g = f * 3 + d
    h = g ^ e
    i = h + f * 2
    return i + 1


def _uncond_loop_helper(x: int) -> int:
    a = x * 5 + 2
    b = a + 11
    c = b * 3 - 4
    d = c ^ a
    e = d + b * 3
    f = e - c
    g = f * 5 + d
    h = g ^ e
    i = h + f * 3
    return i + 2


def _branch_vs_uncond_in_loop(n: int, flag: bool) -> int:
    acc = 0
    for i in range(n):
        if flag:
            acc = (acc + _cold_branch_helper(i)) & 0xFFFFFF
        acc = (acc + _uncond_loop_helper(i)) & 0xFFFFFF
    return acc


class _Body:
    def __init__(self, x: float, y: float, z: float, vx: float, vy: float, vz: float, mass: float) -> None:
        self.x = x
        self.y = y
        self.z = z
        self.vx = vx
        self.vy = vy
        self.vz = vz
        self.mass = mass


def _attract_like(a: _Body, b: _Body, dt: float) -> None:
    dx = a.x - b.x
    dy = a.y - b.y
    dz = a.z - b.z
    d2 = dx * dx + dy * dy + dz * dz
    mag = dt / (d2 * math.sqrt(d2))
    a.vx -= dx * b.mass * mag
    a.vy -= dy * b.mass * mag
    a.vz -= dz * b.mass * mag
    b.vx += dx * a.mass * mag
    b.vy += dy * a.mass * mag
    b.vz += dz * a.mass * mag


def _pure_pair_energy(a: _Body, b: _Body, scale: float) -> float:
    dx = a.x - b.x
    dy = a.y - b.y
    dz = a.z - b.z
    dvx = a.vx - b.vx
    dvy = a.vy - b.vy
    dvz = a.vz - b.vz
    d2 = dx * dx + dy * dy + dz * dz + 1e-6
    v2 = dvx * dvx + dvy * dvy + dvz * dvz
    dot = dx * dvx + dy * dvy + dz * dvz
    inv = scale / math.sqrt(d2)
    return (a.mass * b.mass * inv) + (0.5 * v2 + 0.1 * dot) * (a.mass + b.mass)


def _nested_energy_caller(bodies: list[_Body], scale: float, steps: int) -> float:
    n = len(bodies)
    total = 0.0
    for _ in range(steps):
        for i in range(n):
            a = bodies[i]
            for j in range(i + 1, n):
                total += _pure_pair_energy(a, bodies[j], scale)
    return total


def _nested_nbody_caller(bodies: list[_Body], dt: float, steps: int) -> float:
    n = len(bodies)
    for _ in range(steps):
        for i in range(n):
            a = bodies[i]
            for j in range(i + 1, n):
                _attract_like(a, bodies[j], dt)
    return bodies[0].vx + bodies[1].vx


def _widened_looped_callee(x: int, n: int) -> int:
    s = 0
    for i in range(n):
        a = x + i
        b = a * 3 + 1
        c = b ^ (a + 5)
        d = c + b * 2
        e = d - a
        f = e + c * 3
        g = f ^ (d + 7)
        h = g + e * 2
        k = h - f
        m = k + g * 3
        p = m ^ (h + 9)
        q = p + k * 2
        r = q - m
        s = (s + r + p) & 0xFFFFFF
    return s


def _nested_caller_calling_looped(x: int, m: int) -> int:
    acc = 0
    for i in range(m):
        for j in range(m):
            acc = (acc + _widened_looped_callee(x + i + j, 2)) & 0xFFFFFF
    return acc


def _branchy_leaf(x: int) -> int:
    r = x
    if r & 1:
        r += 3
    else:
        r += 5
    if r & 2:
        r ^= 7
    else:
        r ^= 11
    if r & 4:
        r += 13
    else:
        r += 17
    if r & 8:
        r ^= 19
    else:
        r ^= 23
    return r


def _many_depth0_branchy_caller(x: int, n: int) -> int:
    # 12 depth-0 branchy calls (~120+ blocks if all spliced) + 1 loop call.
    v = _branchy_leaf(x)
    v += _branchy_leaf(v + 1)
    v += _branchy_leaf(v + 2)
    v += _branchy_leaf(v + 3)
    v += _branchy_leaf(v + 4)
    v += _branchy_leaf(v + 5)
    v += _branchy_leaf(v + 6)
    v += _branchy_leaf(v + 7)
    v += _branchy_leaf(v + 8)
    v += _branchy_leaf(v + 9)
    v += _branchy_leaf(v + 10)
    v += _branchy_leaf(v + 11)
    for i in range(n):
        v = (v + _branchy_leaf(i)) & 0xFFFFFF
    return v


##
# Unit tests for block depth calculation and retraction policy


def test_compute_block_depths_tracks_nested_loops_and_branches() -> None:
    dec = decode(_nested_nbody_caller.__code__)
    by_label = {b.label: b for b in dec.blocks}
    ld, _cd = compute_block_depths(dec.blocks, by_label)
    assert max(ld.values()) == 3

    dec2 = decode(_branch_vs_uncond_in_loop.__code__)
    by_label2 = {b.label: b for b in dec2.blocks}
    ld2, cd2 = compute_block_depths(dec2.blocks, by_label2)
    call_depths: list[tuple[int, int]] = []
    for blk in dec2.blocks:
        for ins in blk.instrs:
            if ins.opinfo.name == 'CALL':
                call_depths.append((ld2[blk.label], cd2[blk.label]))
    # One call is inside `if flag:` (higher cond_depth), one is unconditional in the same loop.
    assert any(d == 1 and c > 0 for d, c in call_depths), call_depths
    assert any(d == 1 and c == 0 for d, c in call_depths), call_depths


def test_choose_retracted_splices_ordering_and_rescue() -> None:
    dec = decode(_preloop_vs_loop_caller.__code__)
    b0 = Block(number=0, loop=False)
    b1 = Block(number=1, loop=True)
    g = Graph(decoded=dec, nlocalsplus=4, entry=b0, blocks=[b0, b1])
    cfg = InliningConfig(max_total_spliced_ops_loop=200, retract_overshoot_factor_num=3, retract_overshoot_factor_den=2)

    # 3 sites: depth-0 cold, depth-0 uncond, depth-2 hot loop.
    g.spliced_records = [
        SplicedSiteRecord(
            offset=10,
            loop_depth=0,
            cond_depth=2,
            has_virtual_arg=False,
            pea_saved_ops=0,
            lifted_ops=120,
            lifted_blocks=20,
        ),
        SplicedSiteRecord(
            offset=20,
            loop_depth=0,
            cond_depth=0,
            has_virtual_arg=False,
            pea_saved_ops=0,
            lifted_ops=120,
            lifted_blocks=18,
        ),
        SplicedSiteRecord(
            offset=30,
            loop_depth=2,
            cond_depth=0,
            has_virtual_arg=True,
            pea_saved_ops=10,
            lifted_ops=110,
            lifted_blocks=12,
        ),
    ]

    # Frameless overflow of 25 blocks retracts depth-0 cold (19 saved) + depth-0 uncond (17 saved), keeping depth-2.
    retract_fl = choose_retracted_splices(g, cfg, frameless_overflow_blocks=25)
    assert retract_fl == frozenset({10, 20})

    # Overshoot (350 > 300) retracts depth-0 cold first, then depth-0 uncond to get <= 200, keeping depth-2.
    retract_ops = choose_retracted_splices(g, cfg, frameless_overflow_blocks=0)
    assert retract_ops == frozenset({10, 20})


##
# End-to-end JIT tests


def test_preloop_calls_do_not_starve_hot_loop_splice() -> None:
    tight = InliningConfig(
        max_total_spliced_ops_straight=90,
        max_total_spliced_ops_loop=110,
        enable_value_ranking=True,
    )
    want = _preloop_vs_loop_caller(20, 7)

    with hir_session(threshold=2, fresh=True, direct_entries=True, inlining_config=tight):
        drive(_setup_heavy_a, [(7,)])
        drive(_setup_heavy_b, [(8,)])
        drive(_hot_loop_helper, [(3, 7)])
        md = drive(_preloop_vs_loop_caller, [(20, 7)])
        assert _preloop_vs_loop_caller(20, 7) == want
        gtxt = graph_of(_preloop_vs_loop_caller)
        # Hot loop helper must be spliced (`GuardFunction`), while pre-loop `_setup_heavy_b` stays a `CallKnown`.
        assert 'GuardFunction _hot_loop_helper' in gtxt, gtxt
        assert 'GuardFunction _setup_heavy_b' not in gtxt, gtxt
        assert 'CallKnown' in gtxt, gtxt
        assert md.get('kind') == 'hir'


def test_unconditional_loop_call_outranks_cold_branch_call() -> None:
    tight = InliningConfig(
        max_total_spliced_ops_straight=60,
        max_total_spliced_ops_loop=65,
        enable_value_ranking=True,
    )
    want_t = _branch_vs_uncond_in_loop(10, True)
    want_f = _branch_vs_uncond_in_loop(10, False)

    with hir_session(threshold=2, fresh=True, direct_entries=True, inlining_config=tight):
        drive(_cold_branch_helper, [(3,)])
        drive(_uncond_loop_helper, [(3,)])
        drive(_branch_vs_uncond_in_loop, [(10, True), (10, False)])
        assert _branch_vs_uncond_in_loop(10, True) == want_t
        assert _branch_vs_uncond_in_loop(10, False) == want_f
        gtxt = graph_of(_branch_vs_uncond_in_loop)
        # Unconditional loop helper outranks conditional branch helper under tight budget.
        assert 'GuardFunction _uncond_loop_helper' in gtxt, gtxt
        assert 'GuardFunction _cold_branch_helper' not in gtxt, gtxt
        assert 'CallKnown' in gtxt, gtxt


def test_nested_loop_widened_cap_splices_pure_math_and_rejects_looped_or_mutating() -> None:
    def mk_bodies() -> list[_Body]:
        return [
            _Body(0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 39.5),
            _Body(4.84, -1.16, -0.10, 0.60, 2.81, -0.02, 0.037),
            _Body(8.34, 4.12, -0.40, -1.01, 1.82, 0.008, 0.011),
        ]

    # 1. Pure read-only >84-instr math helper splices into compact nested loop while preserving [FL].
    want_e = _nested_energy_caller(mk_bodies(), 0.01, 5)
    assert len(decode(_pure_pair_energy.__code__).instrs) > 84
    with hir_session(threshold=2, fresh=True, direct_entries=True):
        b = mk_bodies()
        drive(_pure_pair_energy, [(b[0], b[1], 0.01)])
        md_e = drive(_nested_energy_caller, [(b, 0.01, 5)])
        assert _nested_energy_caller(mk_bodies(), 0.01, 5) == pytest.approx(want_e)
        assert md_e.get('frameless_offset') is not None
        gtxt_e = graph_of(_nested_energy_caller)
        assert 'GuardFunction _pure_pair_energy' in gtxt_e, gtxt_e
        assert 'CallKnown' not in gtxt_e, gtxt_e

    # 2. Multi-StoreField >84-instr mutator stays a direct [UB] call (avoids L1i bloat / blocked LICM).
    want = _nested_nbody_caller(mk_bodies(), 0.01, 5)
    with hir_session(threshold=2, fresh=True, direct_entries=True):
        b2 = mk_bodies()
        drive(_attract_like, [(b2[0], b2[1], 0.01)])
        md = drive(_nested_nbody_caller, [lambda: (mk_bodies(), 0.01, 5)])
        assert _nested_nbody_caller(mk_bodies(), 0.01, 5) == pytest.approx(want)
        assert md.get('frameless_offset') is not None
        gtxt = graph_of(_nested_nbody_caller)
        assert 'GuardFunction _attract_like' not in gtxt, gtxt
        assert 'CallKnown' in gtxt, gtxt

    # 3. A >84-instr callee WITH an internal loop must NOT be spliced via the widened nested-loop cap.
    want_l = _nested_caller_calling_looped(3, 3)
    with hir_session(threshold=2, fresh=True, direct_entries=True):
        drive(_widened_looped_callee, [(3, 2)])
        drive(_nested_caller_calling_looped, [(3, 3)])
        assert _nested_caller_calling_looped(3, 3) == want_l
        gtxt_l = graph_of(_nested_caller_calling_looped)
        assert 'GuardFunction _widened_looped_callee' not in gtxt_l, gtxt_l
        assert 'CallKnown' in gtxt_l, gtxt_l


def test_post_lift_retraction_rescues_frameless_entry() -> None:
    want = _many_depth0_branchy_caller(5, 8)
    with hir_session(threshold=2, fresh=True, direct_entries=True):
        drive(_branchy_leaf, [(5,), (6,), (7,), (8,)])
        md = drive(_many_depth0_branchy_caller, [(5, 8)])
        assert _many_depth0_branchy_caller(5, 8) == want
        # Retracting excess depth-0 branchy splices keeps block count <= FRAMELESS_MAX_BLOCKS -> frameless!
        assert md.get('frameless_offset') is not None, md
