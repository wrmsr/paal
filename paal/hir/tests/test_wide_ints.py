"""Tests for round-trip 2-word (`i128`) wide-int cold paths and wrapping `u64` mask chains (#2)."""
import json
import os
import random
import tempfile
import textwrap

import pytest

from ... import get_code_state
from ..testing import drive
from ..testing import graph_of
from ..testing import hir_session
from ..vault.tests._phases import Phases


##
# Module-level kernels


def _hash_mask_u32(data: list[int], seed: int) -> int:
    h = seed
    for c in data:
        h = (h * 31 + c) & 0xFFFFFFFF
    return h


def _lcg_62bit_const(seed: int, n: int) -> int:
    x = seed
    for _ in range(n):
        x = (x * 6364136223846793005 + 1442695040888963407) & 0x3FFFFFFFFFFFFFF
    return x


def _wrap_multi_mul_shift(a: int, b: int, c: int, d: int) -> int:
    return ((a * b * 17 + (c << 40)) ^ d) & 0x7FFFFFFFFFFFF


def _wrap_dyn_mask(a: int, b: int, mask: int) -> int:
    return (a * b + 12345) & mask


def _wrap_dyn_lshift(a: int, k: int) -> int:
    return ((a << k) + 7) & 0xFFFFFFFFFFFF


def _mul_mod_kernel(a: int, b: int, m: int) -> int:
    return (a * b) % m


def _mul_add_mod_kernel(a: int, b: int, c: int, m: int) -> int:
    return (a * b + c) % m


def _mul_sub_mod_kernel(a: int, b: int, c: int, m: int) -> int:
    return (a * b - c) % m


def _pow_mod_50bit(base: int, exp: int, mod: int) -> int:
    res = 1
    b = base % mod
    e = exp
    while e > 0:
        if e & 1:
            res = (res * b) % mod
        b = (b * b) % mod
        e >>= 1
    return res


def _mul_rshift_kernel(a: int, b: int, k: int) -> int:
    return (a * b) >> k


def _general_xor_mod(a: int, b: int, c: int, d: int, m: int) -> int:
    return ((a * b + c) ^ d) % m


def _general_lshift_or_mod(a: int, b: int, c: int, m: int) -> int:
    return (((a << 45) + b) | c) % m


def _general_rshift_and(a: int, b: int, c: int) -> int:
    return ((a * b + c) >> 30) & 0x3FFFFFFF


def _general_rev_sub_mod(a: int, b: int, c: int, m: int) -> int:
    return (c - (a * b)) % m


def _general_multi_rshift(a: int, b: int, c: int, d: int, k: int) -> int:
    return ((a * b) - c + d) >> k


def _loop_invariant_mul_mod(a: int, b: int, m: int, n: int) -> int:
    s = 0
    for i in range(n):
        s += ((a * b) % m) + i
    return s


##
# Part 2a: wrapping u64 mask chains


def test_wrap_u64_hash_and_62bit_lcg_const() -> None:
    data = [100_000_003, 200_000_007, 300_000_011, -50_000_009] * 4
    want_h = _hash_mask_u32(data, 0x123456789ABCDEF)
    want_lcg = _lcg_62bit_const(42, 50)
    want_multi = _wrap_multi_mul_shift(1 << 40, 1 << 35, 1 << 30, -99999999999)

    with hir_session(threshold=2, fresh=True, direct_entries=True):
        md_h = drive(_hash_mask_u32, [(data, 7)])
        g_h = graph_of(_hash_mask_u32)
        assert 'IntWideChain wrap_u64' in g_h, g_h
        before_d = get_code_state(_hash_mask_u32)['deopts']
        assert _hash_mask_u32(data, 0x123456789ABCDEF) == want_h
        assert get_code_state(_hash_mask_u32)['deopts'] == before_d
        assert md_h.get('frameless_offset') is not None

        # 62-bit LCG constant exceeds s59 -> boxed in Tier-1, collapsed to unboxed `IntWideChain wrap_u64`!
        md_lcg = drive(_lcg_62bit_const, [(42, 50)])
        g_lcg = graph_of(_lcg_62bit_const)
        assert 'IntWideChain wrap_u64' in g_lcg, g_lcg
        assert 'IntArithObj' not in g_lcg, g_lcg
        assert 'IntMask' not in g_lcg, g_lcg
        before_lcg = get_code_state(_lcg_62bit_const)['deopts']
        assert _lcg_62bit_const(42, 50) == want_lcg
        assert get_code_state(_lcg_62bit_const)['deopts'] == before_lcg
        assert md_lcg.get('frameless_offset') is not None

        drive(_wrap_multi_mul_shift, [(3, 4, 5, 6)])
        g_m = graph_of(_wrap_multi_mul_shift)
        assert 'IntWideChain wrap_u64' in g_m, g_m
        before_m = get_code_state(_wrap_multi_mul_shift)['deopts']
        assert _wrap_multi_mul_shift(1 << 40, 1 << 35, 1 << 30, -99999999999) == want_multi
        assert get_code_state(_wrap_multi_mul_shift)['deopts'] == before_m


def test_wrap_u64_dynamic_mask_and_shift_edge_cases() -> None:
    with hir_session(threshold=2, fresh=True, direct_entries=True):
        drive(_wrap_dyn_mask, [(10, 20, 0xFFFF)])
        assert 'IntWideChain wrap_u64' in graph_of(_wrap_dyn_mask)
        before = get_code_state(_wrap_dyn_mask)['deopts']
        assert _wrap_dyn_mask(1 << 50, 1 << 45, 0x3FFFFFFFFF) == (((1 << 50) * (1 << 45) + 12345) & 0x3FFFFFFFFF)
        assert get_code_state(_wrap_dyn_mask)['deopts'] == before
        # Negative mask falls back cleanly to interpreter.
        assert _wrap_dyn_mask(1 << 40, 1 << 30, -7) == (((1 << 40) * (1 << 30) + 12345) & -7)

        drive(_wrap_dyn_lshift, [(13, 5)])
        assert 'IntWideChain wrap_u64' in graph_of(_wrap_dyn_lshift)
        for k in (0, 1, 31, 58, 63, 64, 100):
            assert _wrap_dyn_lshift(-(1 << 50) + 3, k) == ((((-(1 << 50) + 3) << k) + 7) & 0xFFFFFFFFFFFF)
        with pytest.raises(ValueError, match='negative shift count'):
            _wrap_dyn_lshift(5, -1)


##
# Part 2b: cold 2-word i128 round-trip chains


def test_wide_i128_mul_mod_all_signs_and_knuth_divisors() -> None:
    mod_32 = 1_000_000_007
    mod_50 = (1 << 50) + 13
    mod_58 = (1 << 58) - 27
    # Knuth adversarial 58-bit divisor where normalized dn1 == 2**31 and dn0 == 2**32 - 1 (shifted right by 6).
    knuth_adv = ((1 << 63) + (1 << 32) - 1) >> 6

    cases: list[tuple[int, int, int]] = []
    vals = [
        0,
        1,
        -1,
        7,
        -7,
        (1 << 29) - 1,
        1 << 29,
        -(1 << 29),
        (1 << 40) + 1234567,
        -((1 << 40) + 1234567),
        (1 << 58) - 1,
        -((1 << 58) - 1),
        (1 << 59) - 1,
        -(1 << 59),
    ]
    mods = [
        1,
        -1,
        2,
        -2,
        7,
        -7,
        mod_32,
        -mod_32,
        (1 << 32) - 1,
        1 << 32,
        (1 << 32) + 1,
        mod_50,
        -mod_50,
        mod_58,
        -mod_58,
        knuth_adv,
        -knuth_adv,
        1 << 58,
        -(1 << 58),
    ]
    for a in vals:
        for b in vals[:6] + vals[-3:]:
            for m in mods:
                cases.append((a, b, m))

    rng = random.Random(20261231)
    lim = (1 << 59) - 1
    for _ in range(300):
        a = rng.randint(-lim, lim)
        b = rng.randint(-lim, lim)
        m = rng.randint(1, lim)
        if rng.random() < 0.3:
            m = -m
        cases.append((a, b, m))

    with hir_session(threshold=2, fresh=True, direct_entries=True):
        # Train on small values so `always_wide=False` (hot fast path + cold wide path).
        md = drive(_mul_mod_kernel, [(7, 11, mod_32)])
        gtxt = graph_of(_mul_mod_kernel)
        assert 'IntWideChain wide_i128' in gtxt, gtxt
        assert md.get('frameless_offset') is not None

        before = get_code_state(_mul_mod_kernel)['deopts']
        for a, b, m in cases:
            got = _mul_mod_kernel(a, b, m)
            want = (a * b) % m
            assert got == want, f'({a} * {b}) % {m}: got {got}, want {want}'
        # ZERO deopts across all 128-bit overflows and all negative divisors!
        assert get_code_state(_mul_mod_kernel)['deopts'] == before

        with pytest.raises(ZeroDivisionError):
            _mul_mod_kernel(1 << 50, 1 << 50, 0)


def test_wide_i128_mul_add_sub_mod_and_pow_mod() -> None:
    mod_50 = (1 << 50) + 13
    want_pow = pow(123456789012345, 987654321, mod_50)

    with hir_session(threshold=2, fresh=True, direct_entries=True):
        drive(_mul_add_mod_kernel, [(5, 7, 3, 1_000_000_007)])
        assert 'IntWideChain wide_i128' in graph_of(_mul_add_mod_kernel)
        before = get_code_state(_mul_add_mod_kernel)['deopts']
        for a, b, c, m in (
            ((1 << 55) + 3, (1 << 54) + 7, (1 << 58) - 1, (1 << 58) - 27),
            (-(1 << 55), (1 << 54), -(1 << 57), (1 << 50) + 13),
            ((1 << 58) - 1, -(1 << 58) + 1, (1 << 58) - 1, -((1 << 50) + 13)),
            (-(1 << 59), -(1 << 59), -(1 << 59), (1 << 58) - 27),
        ):
            assert _mul_add_mod_kernel(a, b, c, m) == (a * b + c) % m
        assert get_code_state(_mul_add_mod_kernel)['deopts'] == before

        drive(_mul_sub_mod_kernel, [(5, 7, 3, 1_000_000_007)])
        assert 'IntWideChain wide_i128' in graph_of(_mul_sub_mod_kernel)
        before_s = get_code_state(_mul_sub_mod_kernel)['deopts']
        for a, b, c, m in (
            ((1 << 55) + 3, (1 << 54) + 7, (1 << 58) - 1, (1 << 58) - 27),
            (-(1 << 55), (1 << 54), -(1 << 57), -((1 << 50) + 13)),
        ):
            assert _mul_sub_mod_kernel(a, b, c, m) == (a * b - c) % m
        assert get_code_state(_mul_sub_mod_kernel)['deopts'] == before_s

        # 50-bit modular exponentiation: Tier-1 sees BIG_INT every iter -> collapses boxed chain to always_wide i128!
        md_pow = drive(_pow_mod_50bit, [(123456789012345, 987654321, mod_50)])
        g_pow = graph_of(_pow_mod_50bit)
        assert 'IntWideChain wide_i128' in g_pow, g_pow
        assert 'IntArithObj' not in g_pow, g_pow
        assert md_pow.get('frameless_offset') is not None
        before_p = get_code_state(_pow_mod_50bit)['deopts']
        assert _pow_mod_50bit(123456789012345, 987654321, mod_50) == want_pow
        assert get_code_state(_pow_mod_50bit)['deopts'] == before_p


def test_wide_i128_rshift_and_general_multi_op_chains() -> None:
    with hir_session(threshold=2, fresh=True, direct_entries=True):
        drive(_mul_rshift_kernel, [(100, 200, 4)])
        assert 'IntWideChain wide_i128' in graph_of(_mul_rshift_kernel)
        before = get_code_state(_mul_rshift_kernel)['deopts']
        for a, b, k in (
            ((1 << 50) + 3, (1 << 40) + 7, 32),
            (-((1 << 50) + 3), (1 << 40) + 7, 32),
            (-((1 << 55) + 1), -((1 << 55) + 1), 58),
            ((1 << 58) - 1, (1 << 58) - 1, 63),
            ((1 << 20), (1 << 20), 0),
        ):
            assert _mul_rshift_kernel(a, b, k) == ((a * b) >> k)
        assert get_code_state(_mul_rshift_kernel)['deopts'] == before
        # Result still outside s59 falls back cleanly to interpreter.
        assert _mul_rshift_kernel(1 << 58, 1 << 58, 1) == ((1 << 58) * (1 << 58)) >> 1

        drive(_general_xor_mod, [(5, 7, 3, 11, 1_000_000_007)])
        assert 'IntWideChain wide_i128' in graph_of(_general_xor_mod)
        b_x = get_code_state(_general_xor_mod)['deopts']
        for a, b, c, d, m in (
            ((1 << 50) + 5, (1 << 45) + 9, 1234567, -9876543, (1 << 50) + 13),
            (-(1 << 52), (1 << 48), -(1 << 40), (1 << 41), -((1 << 50) + 13)),
        ):
            assert _general_xor_mod(a, b, c, d, m) == (((a * b + c) ^ d) % m)
        assert get_code_state(_general_xor_mod)['deopts'] == b_x

        drive(_general_lshift_or_mod, [(5, 7, 3, 1_000_000_007)])
        assert 'IntWideChain wide_i128' in graph_of(_general_lshift_or_mod)
        b_ls = get_code_state(_general_lshift_or_mod)['deopts']
        for a, b, c, m in (
            ((1 << 40) + 7, 12345, 0xFF, (1 << 50) + 13),
            (-(1 << 40) - 3, -999, -5, (1 << 50) + 13),
        ):
            assert _general_lshift_or_mod(a, b, c, m) == ((((a << 45) + b) | c) % m)
        assert get_code_state(_general_lshift_or_mod)['deopts'] == b_ls

        drive(_general_rshift_and, [(5, 7, 3)])
        assert 'IntWideChain wide_i128' in graph_of(_general_rshift_and)
        b_ra = get_code_state(_general_rshift_and)['deopts']
        for a, b, c in (((1 << 45) + 7, (1 << 42) + 3, -(1 << 35)), (-(1 << 50), (1 << 40), 123456)):
            assert _general_rshift_and(a, b, c) == (((a * b + c) >> 30) & 0x3FFFFFFF)
        assert get_code_state(_general_rshift_and)['deopts'] == b_ra

        drive(_general_rev_sub_mod, [(5, 7, 3, 1_000_000_007)])
        assert 'IntWideChain wide_i128' in graph_of(_general_rev_sub_mod)
        b_rs = get_code_state(_general_rev_sub_mod)['deopts']
        want_rs = (99 - (1 << 50) * (1 << 45)) % ((1 << 50) + 13)
        assert _general_rev_sub_mod(1 << 50, 1 << 45, 99, (1 << 50) + 13) == want_rs
        assert get_code_state(_general_rev_sub_mod)['deopts'] == b_rs

        drive(_general_multi_rshift, [(5, 7, 3, 2, 4)])
        assert 'IntWideChain wide_i128' in graph_of(_general_multi_rshift)
        b_mr = get_code_state(_general_multi_rshift)['deopts']
        want_mr = ((1 << 45) * (1 << 40) - 12345 + 67890) >> 32
        assert _general_multi_rshift(1 << 45, 1 << 40, 12345, 67890, 32) == want_mr
        assert get_code_state(_general_multi_rshift)['deopts'] == b_mr

        # Loop-invariant IntWideChain hoists cleanly.
        drive(_loop_invariant_mul_mod, [(1 << 40, 1 << 40, (1 << 50) + 13, 10)])
        assert _loop_invariant_mul_mod(1 << 40, 1 << 40, (1 << 50) + 13, 10) == sum(
            (((1 << 40) * (1 << 40)) % ((1 << 50) + 13)) + i for i in range(10)
        )


def test_wide_ints_cross_process_vault_reload() -> None:
    mod_src = textwrap.dedent("""
        def lcg_62(seed, n):
            x = seed
            for _ in range(n):
                x = (x * 6364136223846793005 + 1442695040888963407) & 0x3FFFFFFFFFFFFFF
            return x

        def pow_mod(base, exp, mod):
            res = 1
            b = base % mod
            e = exp
            while e > 0:
                if e & 1:
                    res = (res * b) % mod
                b = (b * b) % mod
                e >>= 1
            return res
    """)

    runner = textwrap.dedent("""
        import json, sys
        import paal
        from paal import _rt
        from paal.hir.vault import CacheConfig, register_engine
        from paal.testing import wait_jit_idle

        mod_dir, cache_dir, phase = sys.argv[1], sys.argv[2], sys.argv[3]
        sys.path.insert(0, mod_dir)
        import wide_mod as m

        cfg = CacheConfig(cache_dir=cache_dir, read_only=(phase == 'reload'))
        eng = register_engine(cfg, name='hir-wide-cc')
        paal.install(engine='hir-wide-cc', threshold=2, direct_entries=True)
        try:
            mod50 = (1 << 50) + 13
            for _ in range(25):
                r1 = m.lcg_62(42, 40)
                r2 = m.pow_mod(123456789012345, 987654321, mod50)
                assert wait_jit_idle()
            d1_before = _rt.get_code_state(m.lcg_62.__code__)['deopts']
            d2_before = _rt.get_code_state(m.pow_mod.__code__)['deopts']
            r1 = m.lcg_62(42, 40)
            r2 = m.pow_mod(123456789012345, 987654321, mod50)
            d1 = _rt.get_code_state(m.lcg_62.__code__)['deopts'] - d1_before
            d2 = _rt.get_code_state(m.pow_mod.__code__)['deopts'] - d2_before
            md1 = paal.get_compiled_metadata(m.lcg_62.__code__) or {}
            md2 = paal.get_compiled_metadata(m.pow_mod.__code__) or {}
            print('JSON_RESULT:' + json.dumps({
                'r1': r1,
                'r2': r2,
                'd1': d1,
                'd2': d2,
                'from_cache': [bool(md1.get('from_disk_cache')), bool(md2.get('from_disk_cache'))],
                'tiers': [md1.get('tier'), md2.get('tier')],
                'errors': list(eng._cache_errors),
            }))
        finally:
            paal.shutdown()
    """)

    with tempfile.TemporaryDirectory() as d:
        mod_dir = f'{d}/mod'
        cache_dir = f'{d}/cache'
        os.makedirs(mod_dir)
        with open(f'{mod_dir}/wide_mod.py', 'w', encoding='utf-8') as f:
            f.write(mod_src)
        phases = Phases()

        def run(phase: str) -> dict:
            p = phases.run(runner, mod_dir, cache_dir, phase, label=phase)
            assert p.returncode == 0, f'[{phase}] rc={p.returncode}\n{p.stdout}\n{p.stderr}'
            for ln in p.stdout.splitlines():
                if ln.startswith('JSON_RESULT:'):
                    return json.loads(ln[len('JSON_RESULT:'):])
            raise AssertionError(p.stdout + p.stderr)

        want_lcg = _lcg_62bit_const(42, 40)
        want_pow = pow(123456789012345, 987654321, (1 << 50) + 13)

        tr = run('train')
        assert not tr['errors'], tr
        assert tr['r1'] == want_lcg and tr['r2'] == want_pow, tr
        assert tr['d1'] == 0 and tr['d2'] == 0, tr
        assert tr['tiers'] == ['optimizing', 'optimizing'], tr

        rl = run('reload')
        assert not rl['errors'], rl
        assert rl['r1'] == want_lcg and rl['r2'] == want_pow, rl
        assert rl['d1'] == 0 and rl['d2'] == 0, rl
        assert rl['from_cache'] == [True, True], rl


##
# Regression tests for FuseWideInts IR/CSE soundness


class _WrapCseBox:
    def __init__(self, c: int, d: int) -> None:
        self.c = c
        self.d = d
        self.z = 0


def _wrap_side_op_cse_loop(a: int, b: int, box: _WrapCseBox, other: _WrapCseBox, n: int) -> tuple[int, int]:
    s = 0
    t = 0
    for i in range(n):
        c1 = box.c + 0
        d1 = box.d + 0
        s += (((a + i) * b + (c1 * d1)) & 0xFFFF)
        other.z = i
        c2 = box.c + 0
        d2 = box.d + 0
        t = c2 * d2
    return s, t


def test_wrap_u64_side_op_does_not_cse_into_checked_int_binary() -> None:
    box_small = _WrapCseBox(3, 5)
    other = _WrapCseBox(0, 0)
    box_big = _WrapCseBox((1 << 40) + 3, (1 << 40) + 5)
    want_small = _wrap_side_op_cse_loop(7, 11, box_small, other, 10)
    want_big = _wrap_side_op_cse_loop(7, 11, box_big, other, 5)

    with hir_session(threshold=2, fresh=True, direct_entries=True):
        drive(_wrap_side_op_cse_loop, [(7, 11, box_small, other, 10)])
        g = graph_of(_wrap_side_op_cse_loop)
        assert 'IntWideChain wrap_u64' in g, g
        assert ('mul wrapping' in g or 'mul u32_wrap' in g), g
        assert _wrap_side_op_cse_loop(7, 11, box_small, other, 10) == want_small
        assert _wrap_side_op_cse_loop(7, 11, box_big, other, 5) == want_big


def test_fuse_boxed_chain_preserves_duped_box_and_intermediates() -> None:
    from ...bytecode.decoding import decode
    from ..ir.graphs import Block
    from ..ir.graphs import Graph
    from ..ir.graphs import Return
    from ..ir.ops import BoxInt
    from ..ir.ops import Close
    from ..ir.ops import Const
    from ..ir.ops import ConstInt
    from ..ir.ops import Dup
    from ..ir.ops import IntArithObj
    from ..ir.ops import IntMask
    from ..ir.ops import Op
    from ..ir.states import FrameState
    from ..ir.verifying import verify
    from ..passes.wideints import FuseWideInts

    def _dummy(x: int) -> int:
        return x

    def _emit(g: Graph, blk: Block, op: Op) -> Op:
        g.add(op)
        blk.ops.append(op)
        return op

    dec = decode(_dummy.__code__)
    st = FrameState(instr=dec.instrs[0])

    # Case 1: BoxInt leaf consumed through Dup must not be deleted while Dup remains live.
    b0 = Block(number=0)
    g1 = Graph(decoded=dec, nlocalsplus=1, entry=b0, blocks=[b0])
    ci = _emit(g1, b0, ConstInt(value=7))
    bx = _emit(g1, b0, BoxInt(args=[ci]))
    dp = _emit(g1, b0, Dup(args=[bx]))
    k1 = _emit(g1, b0, Const(obj=6364136223846793005))
    k2 = _emit(g1, b0, Const(obj=1442695040888963407))
    mul = _emit(g1, b0, IntArithObj(op='mul', args=[dp, k1], state=st))
    add = _emit(g1, b0, IntArithObj(op='add', args=[mul, k2], state=st))
    msk = _emit(g1, b0, IntMask(mask=0xFFFF, args=[add], state=st))
    _emit(g1, b0, Close(args=[mul]))
    _emit(g1, b0, Close(args=[add]))
    _emit(g1, b0, Close(args=[dp]))
    _emit(g1, b0, Close(args=[bx]))
    out = _emit(g1, b0, BoxInt(args=[msk]))
    b0.term = Return(value=out, owned=True)
    verify(g1)
    FuseWideInts().run(g1)
    verify(g1)

    # Case 2: Intermediate IntArithObj consumed through Dup must not be deleted while Dup remains live.
    b1 = Block(number=0)
    g2 = Graph(decoded=dec, nlocalsplus=1, entry=b1, blocks=[b1])
    ci2 = _emit(g2, b1, ConstInt(value=7))
    bx2 = _emit(g2, b1, BoxInt(args=[ci2]))
    k1b = _emit(g2, b1, Const(obj=6364136223846793005))
    k2b = _emit(g2, b1, Const(obj=1442695040888963407))
    mul2 = _emit(g2, b1, IntArithObj(op='mul', args=[bx2, k1b], state=st))
    dp_m = _emit(g2, b1, Dup(args=[mul2]))
    add2 = _emit(g2, b1, IntArithObj(op='add', args=[dp_m, k2b], state=st))
    msk2 = _emit(g2, b1, IntMask(mask=0xFFFF, args=[add2], state=st))
    _emit(g2, b1, Close(args=[add2]))
    _emit(g2, b1, Close(args=[dp_m]))
    _emit(g2, b1, Close(args=[mul2]))
    _emit(g2, b1, Close(args=[bx2]))
    out2 = _emit(g2, b1, BoxInt(args=[msk2]))
    b1.term = Return(value=out2, owned=True)
    verify(g2)
    FuseWideInts().run(g2)
    verify(g2)


def test_fuse_boxed_chain_preserves_restated_first_state_and_does_not_hoist_box_across_leave() -> None:
    """
    Regression tests for `FuseWideInts._plan_boxed_chain_cleanup` (BUG-85):
    1. When `can_leave=False` (constant-mask `wrap_u64`) but an intervening checked `IntBinary` is hoisted and
       re-stated to `first_op.state`, any `BoxInt` leaf referenced by `first_op.state` must stay alive (`verify(g)`
       used to fail with a dangling SSA reference).
    2. An intervening owned `BoxInt` must never be hoisted before a leaving `IntWideChain(can_leave=True)` or
       a subsequent restated `IntBinary`, since `first_op.state` does not list the newly hoisted `BoxInt` in
       `drops` and leaving would silently leak the `PyLong` reference.
    """

    from ...bytecode.decoding import decode
    from ..ir.graphs import Block
    from ..ir.graphs import Graph
    from ..ir.graphs import Return
    from ..ir.ops import BoxInt
    from ..ir.ops import Close
    from ..ir.ops import Const
    from ..ir.ops import ConstInt
    from ..ir.ops import IntArithObj
    from ..ir.ops import IntBinary
    from ..ir.ops import IntMask
    from ..ir.ops import IntWideChain
    from ..ir.ops import Op
    from ..ir.ops import UnboxInt
    from ..ir.states import FrameState
    from ..ir.states import StackEntry
    from ..ir.verifying import verify
    from ..passes.wideints import FuseWideInts

    def _dummy(a: int, b: int) -> int:
        return a + b

    def _emit(g: Graph, blk: Block, op: Op) -> Op:
        g.add(op)
        blk.ops.append(op)
        return op

    dec = decode(_dummy.__code__)

    # Case 1: can_leave=False wrap_u64 with intervening checked IntBinary restated to first_state referencing bx_a.
    b0 = Block(number=0)
    g1 = Graph(decoded=dec, nlocalsplus=2, entry=b0, blocks=[b0])
    ua = _emit(g1, b0, ConstInt(value=7))
    ub = _emit(g1, b0, ConstInt(value=11))
    bx_a = _emit(g1, b0, BoxInt(args=[ua]))
    k1 = _emit(g1, b0, Const(obj=6364136223846793005))
    k2 = _emit(g1, b0, Const(obj=1442695040888963407))
    st_first = FrameState(instr=dec.instrs[0], stack=(StackEntry(bx_a, False),))
    st_mid = FrameState(instr=dec.instrs[0], drops=(bx_a,))
    mul = _emit(g1, b0, IntArithObj(op='mul', args=[bx_a, k1], state=st_first))
    mid_bin = _emit(g1, b0, IntBinary(op='add', args=[ua, ub], checked=True, state=st_mid))
    add = _emit(g1, b0, IntArithObj(op='add', args=[mul, k2], state=st_mid))
    msk = _emit(g1, b0, IntMask(mask=0xFFFF, args=[add], state=st_mid))
    _emit(g1, b0, Close(args=[mul]))
    _emit(g1, b0, Close(args=[add]))
    _emit(g1, b0, Close(args=[bx_a]))
    res = _emit(g1, b0, IntBinary(op='add', args=[msk, mid_bin], checked=False))
    out = _emit(g1, b0, BoxInt(args=[res]))
    b0.term = Return(value=out, owned=True)
    verify(g1)
    assert FuseWideInts().run(g1)
    verify(g1)
    assert any(isinstance(o, IntWideChain) for o in b0.ops)
    assert bx_a in b0.ops

    # Case 2: intervening owned BoxInt must NOT be hoisted before can_leave=True IntWideChain (dynamic mod).
    b1 = Block(number=0)
    g2 = Graph(decoded=dec, nlocalsplus=2, entry=b1, blocks=[b1])
    ua2 = _emit(g2, b1, ConstInt(value=10**9))
    um2 = _emit(g2, b1, ConstInt(value=0))
    us2 = _emit(g2, b1, ConstInt(value=10**9 + 7))
    bx_a2 = _emit(g2, b1, BoxInt(args=[ua2]))
    bx_m2 = _emit(g2, b1, BoxInt(args=[um2]))
    k1b = _emit(g2, b1, Const(obj=6364136223846793005))
    st0 = FrameState(instr=dec.instrs[0])
    mul2 = _emit(g2, b1, IntArithObj(op='mul', args=[bx_a2, k1b], state=st0))
    bx_side = _emit(g2, b1, BoxInt(args=[us2]))
    st1 = FrameState(instr=dec.instrs[0], drops=(bx_side,))
    add2 = _emit(g2, b1, IntArithObj(op='add', args=[mul2, k1b], state=st1))
    mod2 = _emit(g2, b1, IntArithObj(op='mod', args=[add2, bx_m2], state=st1))
    ub2 = _emit(g2, b1, UnboxInt(args=[mod2], state=st1))
    _emit(g2, b1, Close(args=[mul2]))
    _emit(g2, b1, Close(args=[add2]))
    _emit(g2, b1, Close(args=[mod2]))
    _emit(g2, b1, Close(args=[bx_a2]))
    _emit(g2, b1, Close(args=[bx_m2]))
    _emit(g2, b1, Close(args=[bx_side]))
    out2 = _emit(g2, b1, BoxInt(args=[ub2]))
    b1.term = Return(value=out2, owned=True)
    verify(g2)
    assert not FuseWideInts().run(g2)
    verify(g2)

    # Case 3: intervening owned BoxInt followed by a checked IntBinary (restated to first_state) must NOT fuse.
    b2 = Block(number=0)
    g3 = Graph(decoded=dec, nlocalsplus=2, entry=b2, blocks=[b2])
    ua3 = _emit(g3, b2, ConstInt(value=7))
    ub3 = _emit(g3, b2, ConstInt(value=11))
    us3 = _emit(g3, b2, ConstInt(value=10**9 + 9))
    bx_a3 = _emit(g3, b2, BoxInt(args=[ua3]))
    k1c = _emit(g3, b2, Const(obj=6364136223846793005))
    k2c = _emit(g3, b2, Const(obj=1442695040888963407))
    mul3 = _emit(g3, b2, IntArithObj(op='mul', args=[bx_a3, k1c], state=st0))
    bx_side3 = _emit(g3, b2, BoxInt(args=[us3]))
    st3 = FrameState(instr=dec.instrs[0], drops=(bx_side3,))
    mid_bin3 = _emit(g3, b2, IntBinary(op='add', args=[ua3, ub3], checked=True, state=st3))
    add3 = _emit(g3, b2, IntArithObj(op='add', args=[mul3, k2c], state=st3))
    msk3 = _emit(g3, b2, IntMask(mask=0xFFFF, args=[add3], state=st3))
    _emit(g3, b2, Close(args=[mul3]))
    _emit(g3, b2, Close(args=[add3]))
    _emit(g3, b2, Close(args=[bx_a3]))
    _emit(g3, b2, Close(args=[bx_side3]))
    res3 = _emit(g3, b2, IntBinary(op='add', args=[msk3, mid_bin3], checked=False))
    out3 = _emit(g3, b2, BoxInt(args=[res3]))
    b2.term = Return(value=out3, owned=True)
    verify(g3)
    assert not FuseWideInts().run(g3)
    verify(g3)
