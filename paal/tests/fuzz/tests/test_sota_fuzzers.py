"""Tests for permanent zero-dep SOTA fuzzers: EMI, DUMPLING, OptFuzz pass-path feedback, and stateful shrinker."""
import random

from ..corpus import CoverageTracker
from ..dumpling import DUMPLING_SCENARIOS
from ..dumpling import run_dumpling_campaign
from ..emi import EMI_STRATEGY_NAMES
from ..emi import emi_mutate_source
from ..emi import run_emi_check
from ..models import HIR_MODE
from ..models import CoverageSample
from ..mutators import ALL_MUTATION_ARMS
from ..mutators import mutate_case
from ..sourcegen import generate_source_case
from ..stateful import BUILTIN_STATEFUL_MACHINES
from ..stateful import StateMachine
from ..stateful import StepOp
from ..stateful import run_stateful_machine
from ..stateful import shrink_trace
from ..taps import EngineTap


##


_SAMPLE_SRC = """
def helper(n, flag):
    acc = 0
    for i in range(n):
        if flag:
            acc += i * 3 + 1
        else:
            acc -= i * 5 + 2
    return acc

def run_typical():
    return [helper(6, True), helper(8, True)]
"""


def test_emi_mutations_preserve_semantics_and_match_jit() -> None:
    """All three EMI strategies mutate dead/live regions while preserving `ceval(P) == ceval(EMI(P)) == JIT(EMI(P))`."""

    for idx, strat in enumerate(EMI_STRATEGY_NAMES):
        mut = emi_mutate_source(_SAMPLE_SRC, seed=100 + idx, strategy=strat)
        assert mut is not None, strat
        assert strat in mut.mutations_applied
        assert mut.source != _SAMPLE_SRC
        if strat == 'emi_dead_region_poison':
            assert mut.dead_regions_found >= 1

        chk = run_emi_check(_SAMPLE_SRC, seed=200 + idx, mode=HIR_MODE, strategy=strat)
        assert chk.ok, chk.detail
        assert chk.ceval_orig == chk.ceval_emi == chk.jit_emi

    # EMI arms are registered in the adaptive mutator and dispatch cleanly on generated cases.
    for strat in EMI_STRATEGY_NAMES:
        arm = f'emi:{strat}'
        assert arm in ALL_MUTATION_ARMS
        case = generate_source_case(42, profile='arith')
        mc = mutate_case(case, seed=99, strategy=arm)
        assert mc is not None
        assert mc.mutation_arm == arm


def test_dumpling_mid_flight_deopt_frame_state_oracle() -> None:
    """DUMPLING verifies reconstructed `f_locals`, exact types, `-0.0`, and alias identity at every deopt step."""

    results = run_dumpling_campaign(steps=4, mode='hir')
    assert len(results) == len(DUMPLING_SCENARIOS) * 4
    for r in results:
        assert r.ok, f'{r.scenario}[step={r.trigger_step}]: {r.detail}'
        assert r.ceval_snapshot == r.jit_snapshot
        assert r.ceval_return == r.jit_return


def test_adversarial_pea_and_wideint_stress_profiles_match_ceval() -> None:
    """Zero-dep adversarial stress profiles (Batches 1-5) execute cleanly and match `ceval`."""

    from ..models import CEVAL_MODE
    from ..oracle import execute_case

    for prof in (
        'pea_alias_escape',
        'wideint_range_cliffs',
        'metaclass_hostile_subclasses',
        'py315_exotic_direct_mutations',
        'hoist_pea_nofin_concurrency',
    ):
        case = generate_source_case(1234, profile=prof)
        ref = execute_case(case, EngineTap(CEVAL_MODE))
        assert ref.ok and ref.phases is not None, (prof, ref.failure_detail)
        tap = EngineTap(HIR_MODE)
        tap.install()
        try:
            got = execute_case(case, tap, expected=ref.phases, run_forcing=False)
        finally:
            tap.shutdown()
        assert got.ok, (prof, got.failure_kind, got.failure_detail)


def test_optfuzz_pass_path_coverage_feedback() -> None:
    """OptFuzz pass-path tracking captures changed HIR passes, pass pairs, and pass-chain digests."""

    def hot_fn(n: int) -> int:
        xs = [i + 1 for i in range(n)]
        s = 0
        for x in xs:
            s += x * 2
        return s

    tap = EngineTap(HIR_MODE)
    tap.install()
    try:
        tap.begin_case()
        for _ in range(12):
            tap.set_thread_disabled(False)
            try:
                assert hot_fn(10) == 110
            finally:
                tap.set_thread_disabled(True)
        tap.wait_targets_or_idle([hot_fn], timeout=10.0)
        sample = tap.collect_coverage([hot_fn], set())
    finally:
        tap.shutdown()

    assert sample.pass_chains, 'expected non-empty OptFuzz pass_chains from compiled HIR function'
    assert any(p.startswith('pass:') for p in sample.pass_chains)
    assert any(p.startswith('pchain:') for p in sample.pass_chains)

    # Round-trip JSON serialization and CoverageTracker novelty accounting.
    rt_sample = CoverageSample.from_dict(sample.to_dict())
    assert rt_sample.pass_chains == sample.pass_chains

    tracker = CoverageTracker()
    novelty_first = tracker.observe(rt_sample)
    novelty_second = tracker.observe(rt_sample)
    assert novelty_first > 0
    assert novelty_second == 0
    assert tracker.summary_dict()['pass_chains'] == len(sample.pass_chains)


def test_stateful_engine_ddmin_shrinker_and_builtin_machines() -> None:
    """Verify ddmin shrinks a 20-step failing trace to <=2 steps and all 3 PAAL stateful machines pass."""

    class _TrapMachine(StateMachine):
        name = 'synthetic_trap'

        def __init__(self) -> None:
            super().__init__()
            self.armed = False

        def generate_step(self, rng: random.Random) -> StepOp:
            return StepOp(rng.choice(('noop', 'arm', 'fire')), ())

        def rule_noop(self) -> None:
            pass

        def rule_arm(self) -> None:
            self.armed = True

        def rule_fire(self) -> None:
            if self.armed:
                raise RuntimeError('triggered')

    raw_trace = [StepOp('noop')] * 8 + [StepOp('arm')] + [StepOp('noop')] * 9 + [StepOp('fire')] + [StepOp('noop')]
    shrunk = shrink_trace(_TrapMachine, raw_trace)
    assert shrunk == (StepOp('arm'), StepOp('fire')), shrunk

    for name, factory in BUILTIN_STATEFUL_MACHINES.items():
        summary = run_stateful_machine(factory, examples=3, steps_per_example=12, seed=7)
        assert summary.ok, f'{name} failed: {summary.failures}'
        assert summary.total_steps == 36
