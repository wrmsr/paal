"""
End-to-end tests for Slice 3: shrinker, chaos/threads, forcing, cross-arch, vault, hookless, self-accel, and full run.
"""
import json
import os
import os.path

import pytest

from ....testing import native_backend
from ..bytecodeasm import AsmFuncSpec
from ..bytecodeasm import AsmInstr
from ..cli import main as cli_main
from ..coordinator import FuzzCoordinator
from ..models import CEVAL_MODE
from ..models import HIR_GC_MODE
from ..models import HIR_HOOKLESS_MODE
from ..models import HIR_MODE
from ..models import HIR_NODIRECT_MODE
from ..models import HIR_RECLAIM_MODE
from ..models import HIR_RECLAIM_VAULT_MODE
from ..models import HIR_SELFACCEL_MODE
from ..models import HIR_SYNC_MODE
from ..models import HIR_VAULT_MODE
from ..models import BytecodeMutationSpec
from ..models import FuzzCase
from ..models import RunConfig
from ..models import resolve_mode
from ..shrinker import shrink_case
from ..sourcegen import generate_source_case
from ..workers import run_standalone
from ..workers import run_vault_roundtrip


##


def test_shrinker_minimizes_source_and_mutated_bytecode_findings():
    if not native_backend():
        pytest.skip('no native backend for this arch')

    # Synthetic JIT-only divergence buried inside extra unused functions and statements.
    bloated_src = (
        'import paal\n'
        'UNUSED_A = 123\n'
        'UNUSED_B = 456\n'
        'def helper_unused_1(x):\n'
        '    a = x + 1\n'
        '    b = a * 2\n'
        '    return b\n'
        'def helper_unused_2(x):\n'
        '    return [x, x + 1, x + 2]\n'
        'def target_bug(x):\n'
        '    y = x + 10\n'
        '    z = y * 3\n'
        '    if paal.is_installed():\n'
        '        return -999\n'
        '    return x + 1\n'
        'TYPICAL_STEPS = 4\n'
        'ADVERSARIAL_STEPS = 2\n'
        'MUTATE_PHASES = 0\n'
        'TARGETS = ("target_bug",)\n'
        'def run_typical(step):\n'
        '    return target_bug(step)\n'
        'def run_adversarial(step):\n'
        '    return target_bug(step + 10)\n'
    )
    case = FuzzCase(
        case_id='shrink_demo',
        seed=1,
        kind='mutated_bytecode',
        profile='demo',
        source=bloated_src,
        bytecode_mutations=(
            BytecodeMutationSpec('target_bug', 'nop_pad', 1),
            BytecodeMutationSpec('target_bug', 'pad_locals', 2),
        ),
    )

    minimized = shrink_case(
        case,
        HIR_MODE,
        target_failure_kind='mismatch',
        timeout_s=180.0,
        case_timeout_s=90.0,
        refcount_calls=0,
    )
    assert minimized is not None
    # Unnecessary bytecode mutations should have been dropped cleanly to plain 'source'.
    assert minimized.kind == 'source'
    assert minimized.bytecode_mutations == ()
    # Unused helpers/globals and extra statements should have been removed.
    assert len(minimized.source) < len(bloated_src)
    assert 'helper_unused_1' not in minimized.source
    assert 'helper_unused_2' not in minimized.source
    assert 'UNUSED_A' not in minimized.source


def test_shrinker_minimizes_bytecode_case():
    if not native_backend():
        pytest.skip('no native backend for this arch')

    # Synthetic bytecode case with redundant EXTENDED_ARG, NOPs, padded locals, and a JIT-only divergence in harness.
    fspec = AsmFuncSpec(
        name='bc_id',
        argnames=('x',),
        varnames=('x', '_p0', '_p1', '_p2', '_p3', '_p4', '_p5', '_p6', '_p7', '_p8'),
        consts=(),
        names=(),
        items=(
            AsmInstr('RESUME', 0),
            AsmInstr('NOP'),
            AsmInstr('LOAD_FAST', 0, ext_prefix=2),
            AsmInstr('NOP'),
            AsmInstr('RETURN_VALUE'),
        ),
    )
    harness = (
        'import paal\n'
        'EXTRA_CONST = 999\n'
        'def unused_fn(v): return v * 2\n'
        'TYPICAL_STEPS = 3\n'
        'TARGETS = ("bc_id",)\n'
        'def run_typical(step):\n'
        '    v = bc_id(step)\n'
        '    return -1 if paal.is_installed() else v\n'
    )
    case = FuzzCase(
        case_id='shrink_bc_demo',
        seed=2,
        kind='bytecode',
        profile='bc_demo',
        bytecode_spec={'funcs': [fspec.to_dict()], 'harness_source': harness},
    )
    minimized = shrink_case(
        case,
        HIR_MODE,
        target_failure_kind='mismatch',
        timeout_s=180.0,
        case_timeout_s=90.0,
        refcount_calls=0,
    )
    assert minimized is not None and minimized.bytecode_spec is not None
    min_spec = AsmFuncSpec.from_dict(minimized.bytecode_spec['funcs'][0])
    assert not any(isinstance(it, AsmInstr) and it.op == 'NOP' for it in min_spec.items)
    assert not any(isinstance(it, AsmInstr) and it.ext_prefix > 0 for it in min_spec.items)
    assert 'unused_fn' not in minimized.bytecode_spec['harness_source']


def test_extended_modes_hookless_nodirect_forcing_crossarch_threads_and_vault():
    if not native_backend():
        pytest.skip('no native backend for this arch')

    case = generate_source_case(4, profile='arith')
    ref, ref_err = run_standalone(case, CEVAL_MODE, refcount_calls=4)
    assert ref.ok and ref.phases is not None, (ref, ref_err)

    # Test forcing + cross_arch + threads chaos together on HIR.
    deep_hir = resolve_mode('hir', forcing=True, cross_arch=True, threads=True)
    got_deep, err_deep = run_standalone(
        case,
        deep_hir,
        expected=ref.phases,
        refcount_calls=4,
        forcing_max_sites=4,
        timeout_s=120.0,
    )
    assert got_deep.ok, (got_deep.failure_kind, got_deep.failure_detail, err_deep)

    # Test hookless, no-direct, and self-accel modes.
    for mode in (HIR_HOOKLESS_MODE, HIR_NODIRECT_MODE, HIR_SELFACCEL_MODE):
        got, err = run_standalone(case, mode, expected=ref.phases, refcount_calls=4, timeout_s=120.0)
        assert got.ok, (mode.name, got.failure_kind, got.failure_detail, err)

    # Test 2-process cross-ASLR Vault roundtrip.
    got_v, err_v = run_vault_roundtrip(case, HIR_VAULT_MODE, expected=ref.phases, refcount_calls=4, timeout_s=120.0)
    assert got_v.ok, (got_v.failure_kind, got_v.failure_detail, err_v)


def test_full_campaign_mixing_source_bytecode_mutations_and_malformed(tmp_path):
    if not native_backend():
        pytest.skip('no native backend for this arch')

    out_dir = str(tmp_path / 'mixed')
    cfg = RunConfig(
        out_dir=out_dir,
        modes=('hir', 'rote'),
        jobs=2,
        max_cases=8,
        seed=23,
        refcount_calls=4,
        mutation_rate=0.4,
        bytecode_rate=0.5,
        forcing_rate=0.25,
        forcing_max_sites=4,
        malformed=True,
        auto_shrink=False,
        case_timeout_s=120.0,
    )
    coord = FuzzCoordinator(cfg, quiet=True)
    stats = coord.run()
    assert stats.cases_executed == 8
    assert stats.ceval_skipped == 0
    assert coord.coverage.hir_ops
    assert coord.coverage.bytecodes

    # Verify CLI replay works on a saved case file.
    cfile = str(tmp_path / 'sample_case.json')
    sample = generate_source_case(2, profile='arith')
    with open(cfile, 'w') as f:
        json.dump(sample.to_dict(), f)
    assert cli_main(['replay', cfile, '--mode', 'hir', '--refcount-calls', '2', '--timeout', '120']) == 0
    assert os.path.isfile(os.path.join(out_dir, 'stats.json'))


def test_extended_modes_reclaim_sync_gc_and_new_profiles():
    if not native_backend():
        pytest.skip('no native backend for this arch')

    # Verify all 6 new source profiles match ceval under HIR and exercise reclaim/sync/gc/reclaim-vault modes.
    for prof_name in ('refcounts_pea', 'deopt_vm', 'py315_containers', 'gc_cycles', 'code_churn', 'py315_modern'):
        case = generate_source_case(17, profile=prof_name)
        ref, ref_err = run_standalone(case, CEVAL_MODE, refcount_calls=4)
        assert ref.ok and ref.phases is not None, (prof_name, ref, ref_err)
        got, got_err = run_standalone(case, HIR_MODE, expected=ref.phases, refcount_calls=4, timeout_s=120.0)
        assert got.ok, (prof_name, got.failure_kind, got.failure_detail, got_err)

    # Exercise hir-reclaim (with threads), hir-sync, hir-gc (with threads), and hir-reclaim-vault.
    churn_case = generate_source_case(19, profile='code_churn')
    churn_ref, _ = run_standalone(churn_case, CEVAL_MODE, refcount_calls=4)
    assert churn_ref.ok and churn_ref.phases is not None

    reclaim_mt = resolve_mode(HIR_RECLAIM_MODE.name, threads=True)
    got_r, err_r = run_standalone(churn_case, reclaim_mt, expected=churn_ref.phases, refcount_calls=4, timeout_s=90.0)
    assert got_r.ok, (got_r.failure_kind, got_r.failure_detail, err_r)

    got_s, err_s = run_standalone(
        churn_case,
        HIR_SYNC_MODE,
        expected=churn_ref.phases,
        refcount_calls=4,
        timeout_s=90.0,
    )
    assert got_s.ok, (got_s.failure_kind, got_s.failure_detail, err_s)

    gc_case = generate_source_case(21, profile='gc_cycles')
    gc_ref, _ = run_standalone(gc_case, CEVAL_MODE, refcount_calls=4)
    assert gc_ref.ok and gc_ref.phases is not None
    gc_mt = resolve_mode(HIR_GC_MODE.name, threads=True)
    got_g, err_g = run_standalone(gc_case, gc_mt, expected=gc_ref.phases, refcount_calls=4, timeout_s=90.0)
    assert got_g.ok, (got_g.failure_kind, got_g.failure_detail, err_g)

    pea_case = generate_source_case(23, profile='refcounts_pea')
    pea_ref, _ = run_standalone(pea_case, CEVAL_MODE, refcount_calls=4)
    assert pea_ref.ok and pea_ref.phases is not None
    got_rv, err_rv = run_vault_roundtrip(
        pea_case,
        HIR_RECLAIM_VAULT_MODE,
        expected=pea_ref.phases,
        refcount_calls=4,
        timeout_s=90.0,
    )
    assert got_rv.ok, (got_rv.failure_kind, got_rv.failure_detail, err_rv)


def test_lifter_handles_unhashable_code_consts():
    """Regression (fuzz Campaign E): `CodeType` with unhashable `co_consts` must not crash `lifter` via `hash(code)`."""

    from ....hir.runtime.compiling import Inputs
    from ....hir.runtime.compiling import build_graph
    from ....hir.runtime.tiers import OPTIMIZING
    from ..taps import check_malformed_code

    def sample(x: int) -> int:
        return x + 1

    bad_code = sample.__code__.replace(co_consts=(*sample.__code__.co_consts, []))
    with pytest.raises(TypeError):
        hash(bad_code)

    graph = build_graph(bad_code, Inputs(tier=OPTIMIZING))
    assert len(graph.blocks) >= 1
    assert check_malformed_code(bad_code) is None
