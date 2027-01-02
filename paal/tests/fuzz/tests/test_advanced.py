"""
Unit and end-to-end tests for advanced fuzzer subsystems:
- Targeted AST transformation library (all 16 transforms)
- PAAL-native JIT introspection & instability scoring
- Decaying-score adaptive mutation learning engine
- Multi-factor intelligent corpus scheduler
- Long-lived shared-process Session Fuzzing with polluters
- New profiles (`bytes_and_bigints`, `packed_dataclasses`, `llpy_containers_stress`) and combo modes
"""
import dataclasses as dc
import random

import pytest

from ....testing import native_backend
from ..adaptive import AdaptiveMutatorEngine
from ..asttransforms import AST_TRANSFORM_NAMES
from ..asttransforms import apply_ast_transform
from ..cli import main as cli_main
from ..corpus import Corpus
from ..corpus import CoverageTracker
from ..corpus import render_repro_script
from ..introspect import IntrospectionSample
from ..introspect import compute_instability_score
from ..models import CEVAL_MODE
from ..models import HIR_HOOKLESS_SELFACCEL_MODE
from ..models import HIR_MODE
from ..models import HIR_SELFACCEL_VAULT_MODE
from ..models import HIR_VAULT_MODE
from ..models import CoverageSample
from ..models import FuzzCase
from ..oracle import execute_case
from ..session import POLLUTER_NAMES
from ..session import SessionConfig
from ..session import SessionFuzzer
from ..session import generate_polluter_case
from ..session import render_session_repro_script
from ..sourcegen import generate_source_case
from ..taps import EngineTap
from ..workers import WorkerHandle
from ..workers import merge_sanitizer_options
from ..workers import run_standalone
from ..workers import run_vault_roundtrip


##


def test_all_ast_transforms_parse_compile_and_match_ceval(tmp_path):
    if not native_backend():
        pytest.skip('no native backend for this arch')

    base = generate_source_case(7, profile='arith')
    rng = random.Random(123)
    for idx, tx_name in enumerate(AST_TRANSFORM_NAMES):
        res = apply_ast_transform(base.source, tx_name, rng)
        assert res is not None, f'transform {tx_name} failed to apply'
        new_src, applied_name = res
        assert applied_name == tx_name
        case = FuzzCase(
            case_id=f'test_tx_{tx_name}_{idx}',
            seed=idx + 1,
            kind='source',
            profile='arith',
            origin=f'test:{tx_name}',
            source=new_src,
            mutation_arm=f'asttx:{tx_name}',
        )
        # Verify deterministic execution under ceval in-process.
        ref = execute_case(case, EngineTap(CEVAL_MODE), refcount_calls=0)
        assert ref.ok and ref.phases is not None, (tx_name, ref.failure_kind, ref.failure_detail)

    # Spot-check differential parity under HIR on several high-stress transforms using persistent workers
    # so the suite pays one compiler/stub warmup instead of 42 cold subprocess startups.
    ceval_w = WorkerHandle(
        CEVAL_MODE,
        work_dir=str(tmp_path / 'ceval_w'),
        worker_id='ceval',
        startup_timeout_s=120.0,
    )
    hir_w = WorkerHandle(
        HIR_MODE,
        work_dir=str(tmp_path / 'hir_w'),
        worker_id='hir',
        startup_timeout_s=120.0,
    )
    try:
        for tx_name in (
            'type_spec_polymorph',
            'big_int_mask_cliff',
            'loop_tuple_unpack_rotate',
            'pic_receiver_thrash',
            'pic_callee_thrash',
            'global_guard_churn',
            'descriptor_override_trap',
            'code_swap_trap',
            'closure_cell_mutation',
            'frame_introspection_probe',
            'traceback_deopt_probe',
            'pea_escape_split',
            'spliced_cold_resumed_range_trap',
            'cross_field_alias_loop',
            'side_arm_class_clobber',
            'three_path_guard_stitch',
            'nested_tuple_walrus_drop',
            'protocol_temp_lifetime_trap',
            'virtual_func_builtins_swap_trap',
            'compensated_float_sum_genexpr_trap',
            'getattr3_lazy_dict_and_super_trap',
            'dense_dispatch_table_trap',
            'post_leaf_frame_and_del_trap',
            'portable_immortal_const_vault_trap',
            'c11_watch_htab_reclaim_storm',
            'wide_int_hoist_cse_and_mod_trap',
            'divmod_and_unicode_viter_trap',
            'object_lock_alias_and_vars_trap',
            'zip_genexpr_pure_splice_trap',
        ):
            res = apply_ast_transform(base.source, tx_name, random.Random(42))
            assert res is not None
            case = FuzzCase(
                case_id=f'diff_tx_{tx_name}',
                seed=42,
                kind='source',
                profile='arith',
                source=res[0],
            )
            ref, ref_err = ceval_w.run_case(case, timeout_s=90.0, refcount_calls=2)
            assert ref.ok and ref.phases is not None, (tx_name, ref, ref_err)
            got, got_err = hir_w.run_case(case, expected=ref.phases, timeout_s=90.0, refcount_calls=2)
            assert got.ok, (tx_name, got.failure_kind, got.failure_detail, got_err)
    finally:
        ceval_w.close()
        hir_w.close()


def test_adaptive_mutator_engine_learns_and_decays():
    arms = ('a', 'b', 'c', 'd')
    eng = AdaptiveMutatorEngine(arms, decay=0.85, explore_c=0.4, greedy_prob=0.5)
    rng = random.Random(99)

    # First 4 selections must explore untried arms before exploiting.
    seen = set()
    for _ in range(4):
        pick = eng.select(rng)
        seen.add(pick)
        eng.record_outcome(pick, novelty=0)
    assert seen == set(arms)

    # Reward arm 'c' strongly, confirm it rises to the top.
    for _ in range(12):
        eng.record_outcome('c', novelty=5, instability_score=4.0)
        eng.record_outcome('a', novelty=0, instability_score=0.0)
    assert eng.top_arms(1)[0]['name'] == 'c'

    # Now stop rewarding 'c' and strongly reward 'b'; decaying scores should shift focus to 'b'.
    for _ in range(25):
        eng.record_outcome('b', novelty=6, instability_score=5.0)
        eng.record_outcome('a', novelty=0, instability_score=0.0)
    assert eng.top_arms(1)[0]['name'] == 'b'


def test_intelligent_corpus_scheduling_prefers_fast_compact_rare_unstable_seeds():
    cov = CoverageTracker()
    # Make 'CommonOp' very frequent and 'RareOp' rare.
    for _ in range(50):
        cov.observe(CoverageSample(hir_ops=('CommonOp',), bytecodes=('LOAD_FAST',)))
    cov.observe(CoverageSample(hir_ops=('RareOp',), bytecodes=('BINARY_SLICE',)))

    corpus = Corpus(max_entries=16)
    slow_bloated = FuzzCase(
        case_id='slow_bloated',
        seed=1,
        kind='source',
        profile='arith',
        source='x = 1\n' * 3000,
    )
    fast_rare = FuzzCase(
        case_id='fast_rare',
        seed=2,
        kind='source',
        profile='arith',
        source='def f(x): return x + 1\n',
    )
    assert corpus.add(
        slow_bloated,
        novelty_score=2,
        elapsed_ms=2000.0,
        instability_score=0.0,
        features=('op:CommonOp',),
        coverage=cov,
    )
    assert corpus.add(
        fast_rare,
        novelty_score=2,
        elapsed_ms=25.0,
        instability_score=6.0,
        features=('op:RareOp',),
        coverage=cov,
    )

    rng = random.Random(7)
    picks = [corpus.pick(rng, coverage=cov) for _ in range(60)]
    fast_hits = sum(1 for p in picks if p is not None and p.case_id == 'fast_rare')
    assert fast_hits > 35, f'expected intelligent scheduler to favor fast_rare, got {fast_hits}/60'


def test_introspection_scoring_and_live_collection():
    if not native_backend():
        pytest.skip('no native backend for this arch')

    low = compute_instability_score(
        total_deopts=0,
        distinct_deopt_sites=0,
        max_site_deopts=0,
        retired_compiles=0,
        despecialized_sites=0,
        reprofilable_sites=0,
        big_int_sites=0,
        observed_count=0,
        held_back_count=0,
        arena_reclaimed_delta=0,
        arena_evictions_delta=0,
    )
    high = compute_instability_score(
        total_deopts=40,
        distinct_deopt_sites=4,
        max_site_deopts=16,
        retired_compiles=3,
        despecialized_sites=2,
        reprofilable_sites=1,
        big_int_sites=1,
        observed_count=1,
        held_back_count=0,
        arena_reclaimed_delta=2,
        arena_evictions_delta=1,
    )
    assert low == 0.0
    assert high > 10.0

    # Verify serialization roundtrip on CoverageSample with IntrospectionSample.
    sample = CoverageSample(
        hir_ops=('IntBinary',),
        introspection=IntrospectionSample(total_deopts=5, retired_compiles=2, instability_score=3.5),
    )
    assert CoverageSample.from_dict(sample.to_dict()) == sample

    # Verify live introspection captures real compiled metadata/retired compiles on HIR.
    case = generate_source_case(11, profile='deopt_vm')
    ref, _ = run_standalone(case, CEVAL_MODE, refcount_calls=2)
    assert ref.ok and ref.phases is not None
    got, err = run_standalone(case, HIR_MODE, expected=ref.phases, refcount_calls=2, timeout_s=120.0)
    assert got.ok, (got, err)
    assert got.coverage.introspection.deopt_bytes > 0 or got.coverage.introspection.retired_compiles >= 1


def test_new_dec20_profiles_and_combo_modes():
    if not native_backend():
        pytest.skip('no native backend for this arch')

    for prof in (
        'bytes_and_bigints',
        'packed_dataclasses',
        'llpy_containers_stress',
        'pep649_and_concurrent_gc',
        'vault_mro_and_descriptors',
        'soa_and_array_cache_stress',
    ):
        case = generate_source_case(31, profile=prof)
        ref, ref_err = run_standalone(case, CEVAL_MODE, refcount_calls=4)
        assert ref.ok and ref.phases is not None, (prof, ref, ref_err)
        got, got_err = run_standalone(case, HIR_MODE, expected=ref.phases, refcount_calls=4, timeout_s=90.0)
        assert got.ok, (prof, got.failure_kind, got.failure_detail, got_err)

    # Test new combo modes: hir-selfaccel-vault (2-proc) and hir-hookless-selfaccel.
    case = generate_source_case(13, profile='bytes_and_bigints')
    ref, _ = run_standalone(case, CEVAL_MODE, refcount_calls=2)
    assert ref.ok and ref.phases is not None

    got_sv, err_sv = run_vault_roundtrip(
        case,
        HIR_SELFACCEL_VAULT_MODE,
        expected=ref.phases,
        refcount_calls=2,
        timeout_s=90.0,
    )
    assert got_sv.ok, (got_sv.failure_kind, got_sv.failure_detail, err_sv)

    got_hs, err_hs = run_standalone(
        case,
        HIR_HOOKLESS_SELFACCEL_MODE,
        expected=ref.phases,
        refcount_calls=2,
        timeout_s=90.0,
    )
    assert got_hs.ok, (got_hs.failure_kind, got_hs.failure_detail, err_hs)


def test_session_fuzzer_with_polluters_and_repro_script(tmp_path):
    if not native_backend():
        pytest.skip('no native backend for this arch')

    # Verify every polluter executes cleanly in ceval.
    polluters = [generate_polluter_case(i + 1, kind=k) for i, k in enumerate(POLLUTER_NAMES)]
    for p in polluters:
        ref = execute_case(p, EngineTap(CEVAL_MODE), refcount_calls=0)
        assert ref.ok and ref.phases is not None, (p.case_id, ref)

    script = render_session_repro_script(polluters[:2], 'hir', summary='demo')
    compile(script, '<session-repro>', 'exec')
    assert 'mode.vault' in script
    assert 'mode.use_vault' not in script

    mt_vault_mode = dc.replace(HIR_VAULT_MODE, threads=True, forcing=True)
    mt_script = render_repro_script(polluters[0], mt_vault_mode.name, summary='mt-demo', mode=mt_vault_mode)
    compile(mt_script, '<repro>', 'exec')
    assert '"threads": true' in mt_script
    assert '"forcing": true' in mt_script
    mt_sess = render_session_repro_script(polluters[:2], mt_vault_mode.name, summary='mt-sess', mode=mt_vault_mode)
    compile(mt_sess, '<session-repro-mt>', 'exec')
    assert '"threads": true' in mt_sess
    assert '"vault": true' in mt_sess

    out_dir = str(tmp_path / 'sess')
    cfg = SessionConfig(
        out_dir=out_dir,
        modes=('hir', 'hir-reclaim'),
        profiles=('arith', 'bytes_and_bigints'),
        jobs=1,
        sessions=1,
        steps_per_session=6,
        polluter_rate=0.5,
        ast_transform_rate=0.5,
        seed=5,
        refcount_calls=2,
    )
    fuzzer = SessionFuzzer(cfg, quiet=True)
    stats = fuzzer.run()
    assert stats.sessions_completed == 1
    assert stats.steps_executed == 6
    assert stats.unique_findings == 0

    # Also verify CLI `session` subcommand works cleanly.
    out_cli = str(tmp_path / 'sess_cli')
    rc = cli_main([
        'session',
        '--out', out_cli,
        '--modes', 'hir',
        '--sessions', '1',
        '--steps', '4',
        '--jobs', '1',
        '--refcount-calls', '2',
        '--quiet',
    ])
    assert rc == 0


def test_merge_sanitizer_options_preserves_parent_flags():
    assert merge_sanitizer_options('', {'log_path': 'logs/san'}) == 'log_path=logs/san'
    assert (
        merge_sanitizer_options(
            'suppressions=rules/s.supp:second_deadlock_stack=1',
            {'log_path': 'logs/san'},
        )
        == 'suppressions=rules/s.supp:second_deadlock_stack=1:log_path=logs/san'
    )
    assert (
        merge_sanitizer_options(
            'log_path=old/path:suppressions=rules/s.supp:halt_on_error=0',
            {'log_path': 'new/path'},
        )
        == 'suppressions=rules/s.supp:halt_on_error=0:log_path=new/path'
    )
    assert (
        merge_sanitizer_options(
            'suppressions=rules/a.supp',
            overrides={'log_path': 'logs/asan'},
            defaults={'detect_leaks': '0'},
        )
        == 'suppressions=rules/a.supp:detect_leaks=0:log_path=logs/asan'
    )
    assert (
        merge_sanitizer_options(
            'detect_leaks=1:suppressions=rules/a.supp',
            overrides={'log_path': 'logs/asan'},
            defaults={'detect_leaks': '0'},
        )
        == 'detect_leaks=1:suppressions=rules/a.supp:log_path=logs/asan'
    )
    assert (
        merge_sanitizer_options(
            'suppressions=rules/u.supp',
            overrides={'log_path': 'logs/san_ubsan'},
            defaults={'print_stacktrace': '1', 'halt_on_error': '1'},
        )
        == 'suppressions=rules/u.supp:print_stacktrace=1:halt_on_error=1:log_path=logs/san_ubsan'
    )


def test_chaos_allows_ceval_expected_recursion_error():
    import types as _types

    from ..chaos import run_module_chaos

    mod = _types.ModuleType('_chaos_rec_test')

    def _boom(_step):
        raise RecursionError('expected by ceval')

    mod.run_typical = _boom  # type: ignore[attr-defined]
    mod.TYPICAL_STEPS = 1  # type: ignore[attr-defined]
    assert run_module_chaos(mod, duration_s=0.05, n_threads=2) is not None
    assert run_module_chaos(
        mod,
        duration_s=0.05,
        n_threads=2,
        expected_exc_names=frozenset({'RecursionError'}),
    ) is None


def test_stress_profiles_differential_parity_and_recursion_limit():
    if not native_backend():
        pytest.skip('no native backend for this arch')

    from ....bytecode.codeattrs import code_bytes
    from ....hir.runtime.engine import DEFAULT_MAX_BYTECODE_BYTES
    from ....testing import recursion_limit

    for prof in ('deep_cfg_ssa', 'local_class_storm', 'hostile_protocols'):
        case = generate_source_case(23, profile=prof)
        if prof == 'deep_cfg_ssa':
            ns: dict = {}
            exec(compile(case.source, '<deep-check>', 'exec'), ns)  # noqa: S102
            for name in ns['TARGETS']:
                assert len(code_bytes(ns[name].__code__)) < DEFAULT_MAX_BYTECODE_BYTES, name
        with recursion_limit(1000):
            ref, ref_err = run_standalone(case, CEVAL_MODE, refcount_calls=4)
            assert ref.ok and ref.phases is not None, (prof, ref, ref_err)
            got, got_err = run_standalone(case, HIR_MODE, expected=ref.phases, refcount_calls=4, timeout_s=90.0)
            assert got.ok, (prof, got.failure_kind, got.failure_detail, got_err)
            assert got.coverage.hir_ops, (prof, got.coverage)


def test_chaos_aggressive_gc_monitoring_callbacks_and_type_mutations():
    if not native_backend():
        pytest.skip('no native backend for this arch')

    import gc as _gc
    import sys as _sys

    orig_thresh = _gc.get_threshold()
    case = generate_source_case(19, profile='hostile_protocols')
    ref, ref_err = run_standalone(case, CEVAL_MODE, refcount_calls=2)
    assert ref.ok and ref.phases is not None, (ref, ref_err)

    mt_mode = dc.replace(HIR_MODE, threads=True)
    got, got_err = run_standalone(case, mt_mode, expected=ref.phases, refcount_calls=2, timeout_s=90.0)
    assert got.ok, (got.failure_kind, got.failure_detail, got_err)
    assert _gc.get_threshold() == orig_thresh
    assert _sys.monitoring.get_tool(4) is None
