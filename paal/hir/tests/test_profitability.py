"""Tests for two-stage breakeven profitability gating (#4)."""
import json
import os
import tempfile
import textwrap
import typing as ta

from ... import get_code_state
from ... import get_compile_failure
from ... import get_compiled_metadata
from ... import install
from ... import shutdown
from ...api import force_fresh_next_session
from ...engines import get_engine
from ...testing import wait_jit_idle
from ..runtime.profitconfig import DEFAULT_PROFITABILITY_CONFIG
from ..runtime.profitconfig import ProfitabilityConfig
from ..runtime.profitconfig import check_pre_tier1_profitability
from ..testing import drive
from ..testing import hir_session
from ..vault.tests._phases import Phases


##
# Module-level test targets


def _import_glue(x: int) -> int:
    import math  # noqa: PLC0415

    return math.floor(x)


def _loop_with_import(n: int) -> int:
    import math  # noqa: PLC0415

    s = 0
    for i in range(n):
        s += i * 3 + 1
    return s + math.floor(1.5)


def _opaque_dispatch_wrapper(f: ta.Any, g: ta.Any, x: int) -> int:
    return f(g(x))


def _tiny_clean_math(x: int, y: int) -> int:
    return x * x + y * y


class _DynA:
    def __init__(self, v: int) -> None:
        self.a = v
        self.b = v + 1


class _DynB:
    def __init__(self, v: int) -> None:
        self.a = v * 2
        self.b = v - 1


class _DynC:
    def __init__(self, v: int) -> None:
        self.a = v + 3
        self.b = v * 3


class _DynD:
    def __init__(self, v: int) -> None:
        self.a = v - 2
        self.b = v + 5


class _DynE:
    def __init__(self, v: int) -> None:
        self.a = v + 7
        self.b = v - 3


class _DynF:
    def __init__(self, v: int) -> None:
        self.a = v * 4
        self.b = v + 2


class _DynG:
    def __init__(self, v: int) -> None:
        self.a = v + 11
        self.b = v - 7


def _generic_megamorphic_loop(objs: list[ta.Any]) -> int:
    # 7 distinct types -> megamorphic `LOAD_ATTR` (`Generic`) + `STORE_ATTR` (`Generic`) in loop, non-frameless.
    tot = 0
    for o in objs:
        o.a = o.b
        tot = o.a
    return tot


def _typed_hot_loop(xs: list[int]) -> int:
    total = 0
    for x in xs:
        total += x * 2 + 1
    return total


def _cb1(x: int) -> int:
    return x + 1


def _cb2(x: int) -> int:
    return x * 2


def _cb3(x: int) -> int:
    return x - 3


def _cb4(x: int) -> int:
    return x ^ 5


def _cb5(x: int) -> int:
    return x + 7


##


def test_stage1_pre_tier1_triage() -> None:
    v_imp = check_pre_tier1_profitability(_import_glue.__code__, DEFAULT_PROFITABILITY_CONFIG)
    assert not v_imp.profitable
    assert v_imp.stage == 'pre_tier1'
    assert v_imp.reason == 'unprofitable_glue'

    v_loop = check_pre_tier1_profitability(_loop_with_import.__code__, DEFAULT_PROFITABILITY_CONFIG)
    assert v_loop.profitable
    assert v_loop.has_loop

    v_tiny = check_pre_tier1_profitability(_tiny_clean_math.__code__, DEFAULT_PROFITABILITY_CONFIG)
    assert v_tiny.profitable


def test_stage1_refuses_import_glue_in_session() -> None:
    with hir_session(threshold=2, fresh=True, profitability=True):
        assert _import_glue(3) == 3
        assert _import_glue(4) == 4
        assert wait_jit_idle()
        st = get_code_state(_import_glue)
        fail = get_compile_failure(_import_glue)
        assert st['state'] == 'FAILED', st
        assert not st['has_code'], st
        assert fail is not None and fail.reason == 'unprofitable', fail
        assert _import_glue(5) == 5


def test_stage2_refuses_opaque_wrapper_and_detaches_hir_first() -> None:
    fns = [_cb1, _cb2, _cb3, _cb4, _cb5]
    with hir_session(threshold=2, fresh=True, direct_entries=True, profitability=True):
        # Rotate distinct callees so `_opaque_dispatch_wrapper` stays polymorphic/generic Call (not spliced).
        for i in range(60):
            f = fns[i % len(fns)]
            g = fns[(i + 1) % len(fns)]
            assert _opaque_dispatch_wrapper(f, g, i) == f(g(i))
            if i % 8 == 0:
                wait_jit_idle()
        assert wait_jit_idle()

        st = get_code_state(_opaque_dispatch_wrapper)
        fail = get_compile_failure(_opaque_dispatch_wrapper)
        assert st['state'] == 'FAILED', st
        assert not st['has_code'], st  # `hir_first` was detached, not left attached!
        assert fail is not None and fail.reason == 'unprofitable', fail
        assert _opaque_dispatch_wrapper(_cb1, _cb2, 10) == 21


def test_stage2_protects_clean_frameless_callee_and_typed_loop() -> None:
    with hir_session(threshold=2, fresh=True, direct_entries=True, profitability=True):
        md_tiny = drive(_tiny_clean_math, [(3, 4), (5, 6)])
        assert md_tiny.get('kind') == 'hir'
        assert md_tiny.get('frameless_offset') is not None
        assert _tiny_clean_math(3, 4) == 25

        md_loop = drive(_typed_hot_loop, [([1, 2, 3, 4, 5],)])
        assert md_loop.get('kind') == 'hir'
        assert _typed_hot_loop([1, 2, 3, 4, 5]) == 35


def test_stage2_refuses_generic_megamorphic_loop() -> None:
    objs: list[ta.Any] = [_DynA(1), _DynB(2), _DynC(3), _DynD(4), _DynE(5), _DynF(6), _DynG(7)]
    with hir_session(threshold=2, fresh=True, direct_entries=True, profitability=True):
        for _ in range(40):
            got = _generic_megamorphic_loop(objs)
            assert got == objs[-1].a
            wait_jit_idle()
        assert wait_jit_idle()

        st = get_code_state(_generic_megamorphic_loop)
        fail = get_compile_failure(_generic_megamorphic_loop)
        assert st['state'] == 'FAILED', st
        assert not st['has_code'], st
        assert fail is not None and fail.reason == 'unprofitable', fail


def test_profitability_default_on_in_install_and_off_in_hir_session() -> None:
    # Default OFF in `hir_session()`: `_import_glue` is allowed to compile (no pre-tier1 unprofitable refusal).
    with hir_session(threshold=2, fresh=True):
        eng = get_engine('hir')
        assert not getattr(eng, 'profitability_config').enabled

    # Default ON in direct `install()`.
    force_fresh_next_session()
    install(engine='hir', threshold=2)
    try:
        eng = get_engine('hir')
        assert getattr(eng, 'profitability_config').enabled
        before_ref = eng.refused.get('unprofitable', 0)  # type: ignore[attr-defined]
        assert _import_glue(7) == 7
        assert _import_glue(8) == 8
        assert wait_jit_idle()
        assert get_code_state(_import_glue)['state'] == 'FAILED'
        assert eng.refused.get('unprofitable', 0) > before_ref  # type: ignore[attr-defined]
    finally:
        shutdown()

    # Retired ProfileStore retention on small Tier-2 refused helper.
    cfg = ProfitabilityConfig(enabled=True, pre_tier1=False, post_pass=True, retain_profile_max_bytecode=512)
    fns = [_cb1, _cb2, _cb3, _cb4, _cb5]
    with hir_session(threshold=2, fresh=True, direct_entries=True, profitability=cfg):
        for i in range(60):
            _opaque_dispatch_wrapper(fns[i % 5], fns[(i + 1) % 5], i)
            if i % 8 == 0:
                wait_jit_idle()
        assert wait_jit_idle()
        eng = get_engine('hir')
        assert getattr(eng, '_retired_profiles').get(_opaque_dispatch_wrapper.__code__) is not None
        assert get_compiled_metadata(_opaque_dispatch_wrapper) is None


def test_vault_skips_persisting_unprofitable_functions() -> None:
    mod_src = textwrap.dedent("""
        def import_glue(x):
            import math
            return int(math.floor(x))

        def opaque_wrap(f, g, x):
            return f(g(x))

        def hot_sum(xs):
            s = 0
            for x in xs:
                s += x * 3 + 1
            return s

        def cb1(x): return x + 1
        def cb2(x): return x * 2
        def cb3(x): return x - 3
        def cb4(x): return x ^ 5
        def cb5(x): return x + 7
    """)

    runner = textwrap.dedent("""
        import json, sys
        import paal
        from paal.hir.vault import CacheConfig, register_engine
        from paal.testing import wait_jit_idle

        mod_dir, cache_dir, phase = sys.argv[1], sys.argv[2], sys.argv[3]
        sys.path.insert(0, mod_dir)
        import prof_mod as m

        cfg = CacheConfig(cache_dir=cache_dir, read_only=(phase == 'reload'))
        eng = register_engine(cfg, name='hir-prof-cc')
        paal.install(engine='hir-prof-cc', threshold=2, direct_entries=True)
        try:
            fns = [m.cb1, m.cb2, m.cb3, m.cb4, m.cb5]
            xs = [1, 2, 3, 4, 5, 6]
            for i in range(60):
                assert m.import_glue(3.5) == 3
                f, g = fns[i % 5], fns[(i + 1) % 5]
                assert m.opaque_wrap(f, g, i) == f(g(i))
                assert m.hot_sum(xs) == 69
                if i % 8 == 0:
                    assert wait_jit_idle()
            assert wait_jit_idle()

            md_hot = paal.get_compiled_metadata(m.hot_sum.__code__) or {}
            md_imp = paal.get_compiled_metadata(m.import_glue.__code__) or {}
            md_op = paal.get_compiled_metadata(m.opaque_wrap.__code__) or {}
            fail_imp = paal.get_compile_failure(m.import_glue.__code__)
            fail_op = paal.get_compile_failure(m.opaque_wrap.__code__)
            print('JSON_RESULT:' + json.dumps({
                'hot_tier': md_hot.get('tier'),
                'hot_cached': bool(md_hot.get('from_disk_cache')),
                'imp_cached': bool(md_imp.get('from_disk_cache')),
                'op_cached': bool(md_op.get('from_disk_cache')),
                'imp_reason': fail_imp.reason if fail_imp is not None else None,
                'op_reason': fail_op.reason if fail_op is not None else None,
                'errors': list(eng._cache_errors),
            }))
        finally:
            paal.shutdown()
    """)

    with tempfile.TemporaryDirectory() as d:
        mod_dir = f'{d}/mod'
        cache_dir = f'{d}/cache'
        os.makedirs(mod_dir)
        with open(f'{mod_dir}/prof_mod.py', 'w', encoding='utf-8') as f:
            f.write(mod_src)
        phases = Phases()

        def run(phase: str) -> dict[str, ta.Any]:
            p = phases.run(
                runner,
                mod_dir,
                cache_dir,
                phase,
                env={**os.environ, 'PAAL_HIR_PROFITABILITY': '1'},
                label=phase,
            )
            assert p.returncode == 0, f'[{phase}] rc={p.returncode}\n{p.stdout}\n{p.stderr}'
            for ln in p.stdout.splitlines():
                if ln.startswith('JSON_RESULT:'):
                    return json.loads(ln[len('JSON_RESULT:'):])
            raise AssertionError(p.stdout + p.stderr)

        tr = run('train')
        assert not tr['errors'], tr
        assert tr['hot_tier'] == 'optimizing', tr
        assert tr['imp_reason'] == 'unprofitable', tr
        assert tr['op_reason'] == 'unprofitable', tr

        rl = run('reload')
        assert not rl['errors'], rl
        assert rl['hot_cached'] is True, rl
        assert rl['imp_cached'] is False, rl
        assert rl['op_cached'] is False, rl
