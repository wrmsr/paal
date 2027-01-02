"""
Unit and integration tests for expanded fuzzer capabilities:
- Compositional synthesizers (`synth_alias_loops`, `synth_varargs_guards`, `synth_ownership_pea`, `synth_signals_gens`)
- New AST transforms (`cross_field_alias_loop`, `side_arm_class_clobber`, `three_path_guard_stitch`,
  `nested_tuple_walrus_drop`)
- Whole-module strict refcount oracle (catching leaked function/default/closure refs)
- Datastack chunk-boundary depth sweep (`depth_sweep=True`)
- Shared-generator concurrency stress in `chaos.py`
- White-box HIR pass-bisection oracle (`pass_oracle=True`)
- OOM allocation-failure injection harness (`oom.py`)
"""
import dataclasses as dc
import random
import types

import pytest

from ....testing import native_backend
from ..asttransforms import AST_TRANSFORM_NAMES
from ..asttransforms import apply_ast_transform
from ..chaos import run_module_chaos
from ..cli import main as cli_main
from ..models import CEVAL_MODE
from ..models import HIR_MODE
from ..models import HIR_NOPROFIT_MODE
from ..models import HIR_RELAXED_MODE
from ..models import HIR_RELOC_RELAXED_MODE
from ..models import HIR_RELOC_WORKER_MODE
from ..models import CanonicalOutcome
from ..models import FuzzCase
from ..models import PhaseRun
from ..models import resolve_mode
from ..oom import BUILTIN_OOM_SCENARIO_MAP
from ..oom import has_testcapi_oom
from ..oracle import compare_phases
from ..oracle import execute_case
from ..session import POLLUTER_NAMES
from ..session import generate_polluter_case
from ..sourcegen import DEFAULT_REGISTRY
from ..sourcegen import generate_source_case
from ..synthgen import SYNTH_SOURCE_PROFILES
from ..taps import EngineTap
from ..workers import WorkerHandle
from ..workers import run_standalone
from ..workers import run_vault_roundtrip


##


def test_synth_profiles_registered_and_deterministic_in_ceval():
    tap = EngineTap(CEVAL_MODE)
    names = [p.name for p, _ in SYNTH_SOURCE_PROFILES]
    assert set(names) == {
        'synth_alias_loops',
        'synth_varargs_guards',
        'synth_ownership_pea',
        'synth_signals_gens',
        'synth_protocol_lifetimes',
        'synth_virtualfunc_genexpr',
        'synth_super_getattr3_xclose',
        'synth_strict_relaxed_races',
        'synth_jump_tables_and_switches',
        'synth_post_leaf_protocols',
        'synth_gc_unboxed_resurrection',
        'synth_portable_immortals',
        'synth_wide_int_chains',
        'synth_divmod_str_iter_zip_genexpr',
        'synth_object_lock_scalar_fields',
        'synth_ranked_inlining_and_profit',
        'synth_raw_intlist_zip_boxelision',
    }
    for name in names:
        assert name in DEFAULT_REGISTRY.names()
        sources = set()
        for seed in (1, 7, 23):
            case = generate_source_case(seed, profile=name)
            sources.add(case.source)
            r1 = execute_case(case, tap, refcount_calls=4)
            r2 = execute_case(case, tap, refcount_calls=4)
            assert r1.ok, (name, seed, r1.failure_kind, r1.failure_detail)
            assert r2.ok, (name, seed, r2.failure_kind, r2.failure_detail)
            assert r1.phases == r2.phases, (name, seed)
            assert r1.phases is not None
            assert r1.phases.weakrefs_alive == 0
            assert r1.phases.module_rc_deltas == ()
        # Verify genuine seed diversity across synthesized sources.
        assert len(sources) == 3, name


def test_new_ast_transforms_registered_and_valid_in_ceval():
    new_names = (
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
        'raw_intlist_zip_boxelision_trap',
    )
    base = generate_source_case(5, profile='arith')
    tap = EngineTap(CEVAL_MODE)
    for tx_name in new_names:
        assert tx_name in AST_TRANSFORM_NAMES
        res = apply_ast_transform(base.source, tx_name, random.Random(19))
        assert res is not None, tx_name
        case = FuzzCase(
            case_id=f'test_new_tx_{tx_name}',
            seed=19,
            kind='source',
            profile='arith',
            source=res[0],
        )
        out = execute_case(case, tap, refcount_calls=2)
        assert out.ok and out.phases is not None, (tx_name, out.failure_kind, out.failure_detail)


def test_new_synth_profiles_polluters_and_modes_match_ceval_under_hir(tmp_path):
    if not native_backend():
        pytest.skip('no native backend for this arch')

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
        for prof in (
            'synth_protocol_lifetimes',
            'synth_virtualfunc_genexpr',
            'synth_super_getattr3_xclose',
            'synth_strict_relaxed_races',
            'synth_jump_tables_and_switches',
            'synth_post_leaf_protocols',
            'synth_gc_unboxed_resurrection',
            'synth_portable_immortals',
            'synth_wide_int_chains',
            'synth_divmod_str_iter_zip_genexpr',
            'synth_object_lock_scalar_fields',
            'synth_ranked_inlining_and_profit',
            'synth_raw_intlist_zip_boxelision',
        ):
            case = generate_source_case(17, profile=prof)
            ref, ref_err = ceval_w.run_case(case, timeout_s=90.0, refcount_calls=4)
            assert ref.ok and ref.phases is not None, (prof, ref, ref_err)
            got, got_err = hir_w.run_case(case, expected=ref.phases, timeout_s=90.0, refcount_calls=4)
            assert got.ok, (prof, got.failure_kind, got.failure_detail, got_err)

        for polluter_kind in (
            'protocol_getattr_polluter',
            'xclose_coro_func_churn',
            'fork_quiesce_polluter',
            'gc_unboxed_packed_churn',
            'profitability_retire_splice_polluter',
            'object_lock_and_wide_int_churn',
            'raw_intlist_zip_boxelision_churn',
        ):
            assert polluter_kind in POLLUTER_NAMES
            pcase = generate_polluter_case(9, kind=polluter_kind)
            ref, ref_err = ceval_w.run_case(pcase, timeout_s=90.0, refcount_calls=2)
            assert ref.ok and ref.phases is not None, (polluter_kind, ref, ref_err)
            got, got_err = hir_w.run_case(pcase, expected=ref.phases, timeout_s=90.0, refcount_calls=2)
            assert got.ok, (polluter_kind, got.failure_kind, got.failure_detail, got_err)
    finally:
        ceval_w.close()
        hir_w.close()

    # Verify hir-relaxed, hir-reloc-worker, and hir-reloc-relaxed (2-proc Vault + reloc worker + relaxed).
    mm_case = generate_source_case(13, profile='synth_strict_relaxed_races')
    mm_ref, mm_ref_err = run_standalone(mm_case, CEVAL_MODE, refcount_calls=4)
    assert mm_ref.ok and mm_ref.phases is not None, (mm_ref, mm_ref_err)

    got_rel, err_rel = run_standalone(
        mm_case,
        HIR_RELAXED_MODE,
        expected=mm_ref.phases,
        refcount_calls=4,
        timeout_s=90.0,
    )
    assert got_rel.ok, (got_rel.failure_kind, got_rel.failure_detail, err_rel)

    got_rw, err_rw = run_vault_roundtrip(
        mm_case,
        HIR_RELOC_WORKER_MODE,
        expected=mm_ref.phases,
        refcount_calls=4,
        timeout_s=90.0,
    )
    assert got_rw.ok, (got_rw.failure_kind, got_rw.failure_detail, err_rw)

    pi_case = generate_source_case(19, profile='synth_portable_immortals')
    pi_ref, pi_ref_err = run_standalone(pi_case, CEVAL_MODE, refcount_calls=4)
    assert pi_ref.ok and pi_ref.phases is not None, (pi_ref, pi_ref_err)
    got_rr, err_rr = run_vault_roundtrip(
        pi_case,
        HIR_RELOC_RELAXED_MODE,
        expected=pi_ref.phases,
        refcount_calls=4,
        timeout_s=90.0,
    )
    assert got_rr.ok, (got_rr.failure_kind, got_rr.failure_detail, err_rr)

    # Verify hir-noprofit mode (profitability gating disabled, forcing full Tier-2).
    np_case = generate_source_case(21, profile='synth_ranked_inlining_and_profit')
    np_ref, np_ref_err = run_standalone(np_case, CEVAL_MODE, refcount_calls=4)
    assert np_ref.ok and np_ref.phases is not None, (np_ref, np_ref_err)
    got_np, err_np = run_standalone(
        np_case,
        HIR_NOPROFIT_MODE,
        expected=np_ref.phases,
        refcount_calls=4,
        timeout_s=90.0,
    )
    assert got_np.ok, (got_np.failure_kind, got_np.failure_detail, err_np)

    # Verify depth_sweep module refcount settlement on multi-step wide-int callee promotions.
    wi_case = generate_source_case(15006411734, profile='synth_wide_int_chains')
    wi_ref, wi_ref_err = run_standalone(wi_case, CEVAL_MODE, refcount_calls=8, depth_sweep=True)
    assert wi_ref.ok and wi_ref.phases is not None, (wi_ref, wi_ref_err)
    got_wi, err_wi = run_standalone(
        wi_case,
        HIR_MODE,
        expected=wi_ref.phases,
        refcount_calls=8,
        depth_sweep=True,
        timeout_s=90.0,
    )
    assert got_wi.ok, (got_wi.failure_kind, got_wi.failure_detail, err_wi)


def test_whole_module_refcount_oracle_detects_function_and_default_leaks():
    # Clean module has zero module_rc_deltas.
    clean_src = (
        'class Box:\n'
        '    def __init__(self, v): self.v = v\n'
        'DEF = Box(1)\n'
        'def f(x, *, k=DEF): return x + k.v\n'
        'TYPICAL_STEPS = 2\n'
        'TARGETS = ("f",)\n'
        'REFCOUNT_WATCH = ("DEF", "f")\n'
        'def run_typical(s): return f(s)\n'
        'def refcount_probe(sentinels): return f(1)\n'
    )
    tap = EngineTap(CEVAL_MODE)
    clean_case = FuzzCase(case_id='mod_rc_clean', seed=1, kind='source', profile='test', source=clean_src)
    res_clean = execute_case(clean_case, tap, refcount_calls=6)
    assert res_clean.ok and res_clean.phases is not None
    assert res_clean.phases.module_rc_deltas == ()

    # Deliberately leaking module: appends `f` and `DEF` to `_LEAK` on every probe call.
    leak_src = (
        'class Box:\n'
        '    def __init__(self, v): self.v = v\n'
        'DEF = Box(1)\n'
        '_LEAK = []\n'
        'def f(x, *, k=DEF): return x + k.v\n'
        'TYPICAL_STEPS = 2\n'
        'TARGETS = ("f",)\n'
        'REFCOUNT_WATCH = ("DEF", "f")\n'
        'def run_typical(s): return f(s)\n'
        'def refcount_probe(sentinels):\n'
        '    _LEAK.append(f)\n'
        '    _LEAK.append(DEF)\n'
        '    return f(1)\n'
    )
    leak_case = FuzzCase(case_id='mod_rc_leak', seed=2, kind='source', profile='test', source=leak_src)
    res_leak = execute_case(leak_case, tap, refcount_calls=6)
    assert res_leak.ok and res_leak.phases is not None
    leak_map = dict(res_leak.phases.module_rc_deltas)
    assert leak_map.get('watch:f', 0) >= 6
    assert leak_map.get('watch:DEF', 0) >= 6

    fkind, fdetail = compare_phases(res_leak.phases, res_clean.phases, refcount_calls=6)
    assert fkind == 'refcount_drift'
    assert 'watch:' in fdetail


def test_depth_sweep_matches_in_hir_and_detects_synthetic_divergence():
    if not native_backend():
        pytest.skip('no native backend for this arch')

    # Synthetic comparison test for PhaseRun.depth_sweep_diffs serialization + comparison.
    ok_o = CanonicalOutcome(status='ok', value=['int', 1])
    bad_o = CanonicalOutcome(status='raised', exc_type='TypeError', exc_msg='missing kw')
    want = PhaseRun(typical=(ok_o,), depth_sweep_diffs=())
    got = PhaseRun(typical=(ok_o,), depth_sweep_diffs=((116, bad_o),))
    assert PhaseRun.from_dict(got.to_dict()) == got
    fkind, fdetail = compare_phases(got, want, refcount_calls=4)
    assert fkind == 'mismatch'
    assert 'depth_sweep' in fdetail

    # Real HIR vs ceval depth sweep on clean `arith` case.
    case = generate_source_case(3, profile='arith')
    mode = resolve_mode('hir', depth_sweep=True)
    ref, ref_err = run_standalone(case, CEVAL_MODE, refcount_calls=4, depth_sweep=True)
    assert ref.ok and ref.phases is not None, (ref, ref_err)
    got_hir, hir_err = run_standalone(
        case,
        mode,
        expected=ref.phases,
        refcount_calls=4,
        depth_sweep=True,
        timeout_s=120.0,
    )
    assert got_hir.ok, (got_hir.failure_kind, got_hir.failure_detail, hir_err)


def test_shared_generator_chaos_runs_cleanly():
    mod = types.ModuleType('_chaos_shared_gen_test')

    def _gen():
        yield from range(5)

    mod.run_typical = lambda s: s + 1  # type: ignore[attr-defined]
    mod.TYPICAL_STEPS = 2  # type: ignore[attr-defined]
    mod.SHARED_GEN_FACTORIES = (_gen,)  # type: ignore[attr-defined]

    err = run_module_chaos(mod, seed=7, n_threads=3, duration_s=0.08)
    assert err is None


def test_pass_bisect_oracle_runs_cleanly_on_hir():
    if not native_backend():
        pytest.skip('no native backend for this arch')

    case = generate_source_case(9, profile='arith')
    mode = dc.replace(HIR_MODE, pass_oracle=True)
    ref, ref_err = run_standalone(case, CEVAL_MODE, refcount_calls=2)
    assert ref.ok and ref.phases is not None, (ref, ref_err)
    got, got_err = run_standalone(case, mode, expected=ref.phases, refcount_calls=2, timeout_s=120.0)
    assert got.ok, (got.failure_kind, got.failure_detail, got_err)


def test_oom_cli_list_and_graceful_execution(capsys):
    assert 'first_sight_entry' in BUILTIN_OOM_SCENARIO_MAP
    assert 'reclaim_and_sweep_oom' in BUILTIN_OOM_SCENARIO_MAP
    assert 'gc_collect_oom' in BUILTIN_OOM_SCENARIO_MAP
    assert 'profitability_and_watch_oom' in BUILTIN_OOM_SCENARIO_MAP
    assert 'raw_intlist_and_zip_oom' in BUILTIN_OOM_SCENARIO_MAP
    assert cli_main(['list']) == 0
    out = capsys.readouterr().out
    assert 'synth_alias_loops' in out
    assert 'synth_wide_int_chains' in out
    assert 'synth_raw_intlist_zip_boxelision' in out
    assert 'hir-noprofit' in out
    assert 'profitability_and_watch_oom' in out
    assert 'raw_intlist_and_zip_oom' in out
    assert 'synth_jump_tables_and_switches' in out
    assert 'first_sight_entry' in out
    assert 'reclaim_and_sweep_oom' in out

    if not has_testcapi_oom():
        pytest.skip('_testcapi.set_nomemory unavailable')
    # `compile_enqueue` at k=0 hits after code_state is already created and should pass cleanly.
    rc = cli_main(['oom', '--scenarios', 'compile_enqueue', '--max-k', '2', '--jobs', '2', '--quiet'])
    assert rc == 0
