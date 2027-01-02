"""Unit and end-to-end tests for the Slice 1 core fuzzer machinery."""
import array
import json
import os
import os.path
import random

import pytest

from ....testing import native_backend
from ..cli import main as cli_main
from ..coordinator import FuzzCoordinator
from ..corpus import Corpus
from ..corpus import CoverageTracker
from ..corpus import FindingStore
from ..corpus import compute_fingerprint
from ..corpus import make_finding_from_result
from ..models import CEVAL_MODE
from ..models import HIR_MODE
from ..models import ROTE_MODE
from ..models import CanonicalOutcome
from ..models import CoverageSample
from ..models import EngineResult
from ..models import PhaseRun
from ..models import RunConfig
from ..oracle import canonicalize
from ..oracle import compare_phases
from ..oracle import execute_case
from ..sourcegen import DEFAULT_REGISTRY
from ..sourcegen import ProfileRegistry
from ..sourcegen import SourceProfile
from ..sourcegen import generate_source_case
from ..taps import EngineTap
from ..workers import run_standalone


##


def test_canonicalize_exact_types_floats_cycles_and_frozendict():
    assert canonicalize(True) != canonicalize(1)
    assert canonicalize(1) != canonicalize(1.0)
    assert canonicalize(float('nan')) == canonicalize(float('nan'))
    assert canonicalize(0.0) != canonicalize(-0.0)
    assert canonicalize(float('inf')) != canonicalize(float('-inf'))
    assert canonicalize(10**40) == canonicalize(10**40)
    assert canonicalize(frozendict({'a': 1})) != canonicalize({'a': 1})
    assert canonicalize({3, 1, 2}) == canonicalize({1, 2, 3})
    assert canonicalize(array.array('i', [1, 2, 3])) == ['array', 'i', 3, [['int', 1], ['int', 2], ['int', 3]]]

    cyc: list = []
    cyc.append(cyc)
    c = canonicalize(cyc)
    assert c == ['list', 1, [['cycle', 'list']]]


def test_compare_phases_detects_value_exc_and_refcount_drift():
    ok_a = CanonicalOutcome(status='ok', value=['int', 1])
    ok_b = CanonicalOutcome(status='ok', value=['int', 2])
    base = PhaseRun(typical=(ok_a,), adversarial=(ok_a,), refcount_deltas=(0, 0, 0, 0), weakrefs_alive=0)

    assert compare_phases(base, base, refcount_calls=8) == (None, '')

    kind, detail = compare_phases(PhaseRun(typical=(ok_b,), adversarial=(ok_a,)), base, refcount_calls=8)
    assert kind == 'mismatch'
    assert 'typical[0]' in detail

    leaked = PhaseRun(typical=(ok_a,), adversarial=(ok_a,), refcount_deltas=(8, 0, 0, 0), weakrefs_alive=0)
    kind, detail = compare_phases(leaked, base, refcount_calls=8)
    assert kind == 'refcount_drift'
    assert 'sentinel[0]' in detail

    wr_leak = PhaseRun(typical=(ok_a,), adversarial=(ok_a,), refcount_deltas=(0, 0, 0, 0), weakrefs_alive=1)
    kind, _ = compare_phases(wr_leak, base, refcount_calls=8)
    assert kind == 'refcount_drift'


@pytest.mark.parametrize('profile_name', DEFAULT_REGISTRY.names())
def test_every_source_profile_is_valid_and_deterministic_in_ceval(profile_name):
    tap = EngineTap(CEVAL_MODE)
    for seed in (1, 17):
        case = generate_source_case(seed, profile=profile_name)
        r1 = execute_case(case, tap, refcount_calls=4)
        r2 = execute_case(case, tap, refcount_calls=4)
        assert r1.ok, (profile_name, seed, r1.failure_kind, r1.failure_detail)
        assert r2.ok, (profile_name, seed, r2.failure_kind, r2.failure_detail)
        assert r1.phases == r2.phases, (profile_name, seed)
        assert r1.phases is not None
        assert r1.phases.weakrefs_alive == 0


def test_custom_profile_registry_carveout():
    class _CustomProfile(SourceProfile):
        @property
        def name(self):
            return 'custom_demo'

        def generate(self, rng, seed):
            k = rng.randint(1, 5)
            return (
                f'K = {k}\n'
                'TYPICAL_STEPS = 2\n'
                'ADVERSARIAL_STEPS = 1\n'
                'TARGETS = ("f",)\n'
                'def f(x): return x + K\n'
                'def run_typical(s): return f(s)\n'
                'def run_adversarial(s): return f(s * 10)\n'
            )

    reg = ProfileRegistry()
    reg.register(_CustomProfile(), weight=2.0)
    assert reg.names() == ('custom_demo',)
    case = generate_source_case(99, registry=reg)
    assert case.profile == 'custom_demo'
    res = execute_case(case, EngineTap(CEVAL_MODE), refcount_calls=0)
    assert res.ok


def test_coverage_corpus_and_finding_store(tmp_path):
    cov = CoverageTracker()
    corpus = Corpus(max_entries=2, corpus_dir=str(tmp_path / 'corpus'))
    c1 = generate_source_case(1, profile='arith')
    c2 = generate_source_case(2, profile='oop')
    c3 = generate_source_case(3, profile='calls')

    n1 = cov.observe(CoverageSample(hir_ops=('IntBinary', 'GuardType'), rote_forms=('BINARY_OP_ADD_INT',)))
    assert n1 > 0
    assert corpus.add(c1, novelty_score=n1)
    assert cov.observe(CoverageSample(hir_ops=('IntBinary',))) == 0
    assert corpus.add(c2, novelty_score=5)
    assert corpus.add(c3, novelty_score=10)
    assert len(corpus) == 2
    assert corpus.pick(random.Random(0)) is not None

    store = FindingStore(str(tmp_path))
    er = EngineResult(case_id=c1.case_id, mode='hir', ok=False, failure_kind='mismatch', failure_detail='typical[0]: x')
    f1 = make_finding_from_result(c1, er, confirmed_standalone=True)
    is_new, fdir = store.record(f1)
    assert is_new
    assert os.path.isfile(os.path.join(fdir, 'repro.py'))
    assert os.path.isfile(os.path.join(fdir, 'case.json'))

    is_new_again, _ = store.record(f1)
    assert not is_new_again
    assert store.unique_count == 1
    assert store.total_count == 2
    assert compute_fingerprint('hir', 'mismatch', 'typical[0]: 0x7f123456') == compute_fingerprint(
        'hir', 'mismatch', 'typical[0]: 0x7fabcdef',
    )


def test_standalone_differential_ceval_hir_and_rote():
    if not native_backend():
        pytest.skip('no native backend for this arch')

    case = generate_source_case(7, profile='arith')
    ref, ref_err = run_standalone(case, CEVAL_MODE, refcount_calls=4)
    assert ref.ok and ref.phases is not None, (ref, ref_err)

    for mode in (HIR_MODE, ROTE_MODE):
        got, got_err = run_standalone(case, mode, expected=ref.phases, refcount_calls=4, timeout_s=120.0)
        assert got.ok, (mode.name, got.failure_kind, got.failure_detail, got_err)
        assert got.coverage.compiled_count > 0


def test_coordinator_smoke_and_crash_isolation(tmp_path):
    if not native_backend():
        pytest.skip('no native backend for this arch')

    # 1. Clean multi-engine campaign across ceval, hir, and rote.
    out_clean = str(tmp_path / 'clean')
    cfg = RunConfig(
        out_dir=out_clean,
        modes=('hir', 'rote'),
        profiles=('arith', 'calls'),
        jobs=2,
        max_cases=4,
        seed=11,
        refcount_calls=4,
        forcing_rate=0.0,
        bytecode_rate=0.0,
        mutation_rate=0.0,
        auto_shrink=False,
        case_timeout_s=120.0,
    )
    coord = FuzzCoordinator(cfg, quiet=True)
    stats = coord.run()
    assert stats.cases_executed == 4
    assert stats.cases_ok == 4
    assert stats.unique_findings == 0
    assert coord.coverage.hir_ops
    assert os.path.isfile(os.path.join(out_clean, 'stats.json'))

    # 2. Intentional worker crash (os._exit(139)) in a custom profile: coordinator must survive, isolate, and record.
    class _CrashOnJitProfile(SourceProfile):
        @property
        def name(self):
            return 'crash_on_jit'

        def generate(self, rng, seed):
            return (
                'import os\n'
                'import paal\n'
                'TYPICAL_STEPS = 1\n'
                'TARGETS = ("boom",)\n'
                'def boom(x):\n'
                '    if paal.is_installed():\n'
                '        os._exit(139)\n'
                '    return x + 1\n'
                'def run_typical(s): return boom(s)\n'
            )

    reg = ProfileRegistry()
    reg.register(_CrashOnJitProfile())
    out_crash = str(tmp_path / 'crash')
    cfg_crash = RunConfig(
        out_dir=out_crash,
        modes=('hir',),
        profiles=('crash_on_jit',),
        jobs=1,
        max_cases=2,
        seed=1,
        refcount_calls=0,
        forcing_rate=0.0,
        bytecode_rate=0.0,
        mutation_rate=0.0,
        auto_shrink=False,
        case_timeout_s=120.0,
    )
    coord_crash = FuzzCoordinator(cfg_crash, registry=reg, quiet=True)
    stats_crash = coord_crash.run()
    assert stats_crash.cases_executed == 2
    assert stats_crash.cases_failed == 2
    assert stats_crash.unique_findings == 1
    assert stats_crash.total_findings == 2

    findings = os.listdir(os.path.join(out_crash, 'findings'))
    assert len(findings) == 1
    with open(os.path.join(out_crash, 'findings', findings[0], 'meta.json')) as f:
        meta = json.load(f)
    assert meta['failure_kind'] == 'crash'
    assert meta['confirmed_standalone'] is True


def test_cli_list_show_and_stats(tmp_path, capsys):
    assert cli_main(['list']) == 0
    out = capsys.readouterr().out
    assert 'hir' in out and 'rote' in out and 'kitchen_sink' in out

    assert cli_main(['show', '--seed', '3', '--profile', 'arith']) == 0
    src = capsys.readouterr().out
    assert 'def run_typical' in src

    assert cli_main(['stats', str(tmp_path)]) == 0
