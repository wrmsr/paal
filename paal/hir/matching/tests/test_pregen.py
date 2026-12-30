# ruff: noqa: SLF001
"""Tests for pre-compile SHA-256 `ruleset_key`, lazy pregen `PrebuiltLoader`, `define_matcher`, `pregen`, and CLI."""
import os
import os.path
import sys
import types
import typing as ta

import pytest

from ....utils.pygen import UncacheableKeyError
from ...ir.ops import ConstInt
from ...ir.ops import IntBinary
from ...lowering.corerules import default_core_lower_matcher
from ...passes.escape.pea.steprules import default_pea_step_matcher
from ...passes.foldrules import default_fold_matcher
from ...passes.rangerules import default_range_matcher
from .. import ModulePrebuiltLoader
from .. import PrebuiltLoader
from .. import RuleBuilder
from .. import compile_matcher
from .. import op_pat
from .. import ruleset_key
from .. import runtime as matching_runtime
from .. import var
from ..cli.main import main as cli_main
from ..keys import matcher_implementation_key
from ..pregen import generate_matchers


##


def _top_add_zero(ctx: list[str], op: IntBinary, a: ta.Any, b: ta.Annotated[ConstInt, ...]) -> ta.Any:
    del op, b
    ctx.append('add0')
    return a


def _top_const_inc(op: ConstInt) -> int:
    return op.value + 1


def _top_const_dec(op: ConstInt) -> int:
    return op.value - 1


def _top_same(op: IntBinary, x: ta.Any) -> ta.Any:
    del op
    return x


##


def test_ruleset_key_determinism_sensitivity_and_uncacheable() -> None:
    def _build_same_var(name: str = 'demo', priority: int = 0) -> ta.Any:
        rb = RuleBuilder[None, ta.Any](name=name, pass_ctx=False)
        x: ta.Any = var('x')
        rb.match(op_pat(IntBinary, x, x, attrs={'op': 'sub'}), priority=priority)(_top_same)
        return rb.build()

    def _build_diff_var() -> ta.Any:
        rb = RuleBuilder[None, ta.Any](name='demo', pass_ctx=False)
        x: ta.Any = var('x')
        y: ta.Any = var('y')
        rb.match(op_pat(IntBinary, x, y, attrs={'op': 'sub'}))(_top_same)
        return rb.build()

    # Fresh Var instances with identical structure yield identical SHA-256 keys.
    k1 = ruleset_key(_build_same_var())
    k2 = ruleset_key(_build_same_var())
    assert k1 == k2
    assert len(k1) == 64

    # Repeated-Var identity constraint (`sub(x, x)` vs `sub(x, y)`) changes key!
    assert k1 != ruleset_key(_build_diff_var())
    # Metadata changes (`name`, `priority`, `trace`) change key!
    assert k1 != ruleset_key(_build_same_var(name='other'))
    assert k1 != ruleset_key(_build_same_var(priority=5))
    assert k1 != ruleset_key(_build_same_var(), trace=True)

    # Local closure / nested function raises `UncacheableKeyError`.
    rb_loc = RuleBuilder[None, int](name='local_test', pass_ctx=False)

    @rb_loc.on()
    def _nested(op: ConstInt) -> int:
        return op.value

    with pytest.raises(UncacheableKeyError):
        ruleset_key(rb_loc.build())


def test_prebuilt_hit_never_calls_compile_ruleset_or_generate_source(
        monkeypatch: pytest.MonkeyPatch,
) -> None:
    rb = RuleBuilder[None, int](name='lazy_pregen_demo', pass_ctx=False)
    rb.on()(_top_const_inc)
    rs = rb.build()

    rkey = ruleset_key(rs)
    pregen_src = compile_matcher(rs).render_pregen_module()

    mod = types.ModuleType('paal.hir.matching._test_lazy_pregen_mod')
    exec(compile(pregen_src, '<test-lazy-pregen>', 'exec'), mod.__dict__)  # noqa: S102
    assert mod.__dict__['IMPLEMENTATION_KEY'] == matcher_implementation_key()
    assert mod.__dict__['FINGERPRINT'] == rkey

    class _Loader(PrebuiltLoader):
        def try_load(self, name: str, fingerprint: str) -> types.ModuleType | None:
            assert name == 'lazy_pregen_demo'
            assert fingerprint == rkey
            return mod

    # Sabotage BOTH `compile_ruleset` AND `generate_source` to prove neither runs on pregen hit!
    def _boom(*args: ta.Any, **kwargs: ta.Any) -> ta.Any:
        raise AssertionError('compile_ruleset / generate_source MUST NOT run on pregen hit!')

    monkeypatch.setattr(matching_runtime, 'compile_ruleset', _boom)
    monkeypatch.setattr(matching_runtime, 'generate_source', _boom)

    m = compile_matcher(rs, prebuilt=_Loader())
    assert m.prebuilt is True
    assert m._source is None
    assert m.match_stateless(ConstInt(value=41)) == 42

    # Stale IMPLEMENTATION_KEY falls back to JIT cleanly (restore functions first).
    monkeypatch.undo()
    mod.__dict__['IMPLEMENTATION_KEY'] = 'stale-key'
    m_fallback = compile_matcher(rs, prebuilt=_Loader())
    assert m_fallback.prebuilt is False
    assert m_fallback.match_stateless(ConstInt(value=41)) == 42


def test_production_matchers_load_prebuilt_from_sibling_modules() -> None:
    for fn, expected_mod in (
            (default_fold_matcher, 'paal.hir.passes._matchers_foldrules'),
            (default_range_matcher, 'paal.hir.passes._matchers_rangerules'),
            (default_core_lower_matcher, 'paal.hir.lowering._matchers_corerules'),
            (default_pea_step_matcher, 'paal.hir.passes.escape.pea._matchers_steprules'),
    ):
        m = fn()
        assert m.prebuilt is True
        assert m.module.__name__ == expected_mod
        assert getattr(m.module, 'IMPLEMENTATION_KEY') == matcher_implementation_key()
        assert getattr(m.module, 'FINGERPRINT') == m.fingerprint


def test_pregen_cli_courtesy_and_orphan_cleanup(
        tmp_path: ta.Any,
        capsys: pytest.CaptureFixture[str],
) -> None:
    tmp_dir = str(tmp_path)
    pkg = '_paal_matcher_pregen_fixture'
    pkg_dir = os.path.join(tmp_dir, pkg)
    os.makedirs(pkg_dir, exist_ok=True)

    with open(os.path.join(pkg_dir, '__init__.py'), 'w', encoding='utf-8') as f:
        f.write('')

    rules_file = os.path.join(pkg_dir, 'myrules.py')
    with open(rules_file, 'w', encoding='utf-8') as f:
        f.write(
            'from paal.hir.ir.ops import ConstInt\n'
            'from paal.hir.matching import RuleBuilder, define_matcher\n\n'
            'def _inc(op: ConstInt) -> int:\n'
            '    return op.value + 10\n\n'
            'def my_rules():\n'
            '    rb = RuleBuilder[None, int](name="my_rules", pass_ctx=False)\n'
            '    rb.on()(_inc)\n'
            '    return rb.build()\n\n'
            'my_matcher = define_matcher(my_rules, module=__name__)\n',
        )

    orphan_file = os.path.join(pkg_dir, '_matchers_stale_old.py')
    with open(orphan_file, 'w', encoding='utf-8') as f:
        f.write('# @paal-generated\n# stale orphan\n')

    out_file = os.path.join(pkg_dir, '_matchers_myrules.py')
    try:
        # 1. Generate via CLI -> creates `_matchers_myrules.py` and deletes generated orphan!
        rc = cli_main(['gen', pkg_dir])
        assert rc == 0
        cli_out = capsys.readouterr().out
        assert '[created]' in cli_out
        assert '[deleted]' in cli_out
        assert os.path.isfile(out_file)
        assert not os.path.exists(orphan_file)

        # 2. Verify live prebuilt load via `ModulePrebuiltLoader`!
        loader = ModulePrebuiltLoader(f'{pkg}._matchers_myrules')
        mod_rules = sys.modules[f'{pkg}.myrules']
        m = compile_matcher(mod_rules.my_rules(), prebuilt=loader)
        assert m.prebuilt is True
        assert m.match_stateless(ConstInt(value=5)) == 15

        # 3. Second run is 100% unchanged and preserves exact mtime!
        mtime = os.stat(out_file).st_mtime_ns
        res2 = generate_matchers([pkg_dir])
        assert len(res2) == 1
        assert res2[0].status == 'unchanged'
        assert os.stat(out_file).st_mtime_ns == mtime

        # 4. Refuses to overwrite a non-generated `_matchers_*.py` file.
        with open(out_file, 'w', encoding='utf-8') as f:
            f.write('# hand-written file\n')
        with pytest.raises(RuntimeError, match='Refusing to overwrite non-generated file'):
            generate_matchers([pkg_dir])
    finally:
        for k in [k for k in sys.modules if k == pkg or k.startswith(f'{pkg}.')]:
            sys.modules.pop(k, None)
        if tmp_dir in sys.path:
            sys.path.remove(tmp_dir)
