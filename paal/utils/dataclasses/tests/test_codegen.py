"""
Tests for dataclass pregen codegen discovery, subprocess & inproc dumping, cascading subpackages, courtesy, and CLI.
"""
import os
import os.path
import sys
import typing as ta

import pytest

from ..cli.main import main as cli_main
from ..codegen.discovery import find_configured_packages
from ..codegen.runner import CodegenOptions
from ..codegen.runner import run_codegen


##


def _write(path: str, content: str) -> None:
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, 'w', encoding='utf-8') as f:
        f.write(content)


def _build_fixture_tree(tmp_dir: str, prefix: str, *, inproc: bool) -> str:
    """
    Create a temporary multi-package tree:
      <prefix>/
        __init__.py          init_package(codegen=True, codegen_inproc=inproc)
        root_mod.py          imports <prefix>.sub_own.own_mod (cross-package transitive import!)
        sub_inherit/
          __init__.py        (no init_package -> cascades into <prefix>/_dataclasses.py)
          inh_mod.py
        sub_own/
          __init__.py        init_package(codegen=True, codegen_inproc=inproc)
          own_mod.py         (includes inline + SoA dataclass!)
        sub_off/
          __init__.py        init_package(codegen=False, codegen_inproc=inproc)
          off_mod.py
        tests/
          __init__.py
          test_ignored.py    (must be skipped!)
    """

    pkg_dir = os.path.join(tmp_dir, prefix)
    _write(
        os.path.join(pkg_dir, '__init__.py'),
        f'from paal.utils import dataclasses as dc\n'
        f'dc.init_package(globals(), codegen=True, codegen_inproc={inproc!r})\n',
    )
    _write(
        os.path.join(pkg_dir, 'root_mod.py'),
        f'from paal.utils import dataclasses as dc\n'
        f'from .sub_own.own_mod import OwnedRow\n\n'
        f'@dc.dataclass(frozen=True, slots=True)\n'
        f'class RootModel:\n'
        f'    x: int\n'
        f'    ref: OwnedRow | None = None\n',
    )
    _write(os.path.join(pkg_dir, 'sub_inherit', '__init__.py'), '')
    _write(
        os.path.join(pkg_dir, 'sub_inherit', 'inh_mod.py'),
        'from paal.utils import dataclasses as dc\n\n'
        '@dc.dataclass(slots=True)\n'
        '@dc.class_options(gen_replace=True)\n'
        'class CascadedModel:\n'
        '    a: int\n'
        '    b: str = "x"\n',
    )
    _write(
        os.path.join(pkg_dir, 'sub_own', '__init__.py'),
        f'from paal.utils import dataclasses as dc\n'
        f'dc.init_package(globals(), codegen=True, codegen_inproc={inproc!r})\n',
    )
    _write(
        os.path.join(pkg_dir, 'sub_own', 'own_mod.py'),
        'from paal.utils import dataclasses as dc\n\n'
        '@dc.dataclass(frozen=True, slots=True)\n'
        '@dc.class_options(unboxed=True)\n'
        'class Pair:\n'
        '    u: int = dc.field(default=0) | dc.field_options(unboxed="i32")\n'
        '    v: int = dc.field(default=0) | dc.field_options(unboxed="i32")\n\n'
        '@dc.dataclass(slots=True)\n'
        '@dc.class_options(unboxed=True, soa=True)\n'
        'class OwnedRow:\n'
        '    k: int = dc.field(default=0) | dc.field_options(unboxed="i32")\n'
        '    p: Pair = dc.field(default=Pair(0, 0)) | dc.field_options(inline=True)\n',
    )
    _write(
        os.path.join(pkg_dir, 'sub_off', '__init__.py'),
        f'from paal.utils import dataclasses as dc\n'
        f'dc.init_package(globals(), codegen=False, codegen_inproc={inproc!r})\n',
    )
    _write(
        os.path.join(pkg_dir, 'sub_off', 'off_mod.py'),
        'from paal.utils import dataclasses as dc\n\n'
        '@dc.dataclass()\n'
        'class DisabledModel:\n'
        '    z: int\n',
    )
    _write(os.path.join(pkg_dir, 'tests', '__init__.py'), '')
    _write(
        os.path.join(pkg_dir, 'tests', 'test_ignored.py'),
        'from paal.utils import dataclasses as dc\n\n'
        '@dc.dataclass()\n'
        'class IgnoredTestModel:\n'
        '    t: int\n',
    )
    return pkg_dir


##


@pytest.mark.parametrize('inproc', [False, True], ids=['subproc', 'inproc'])
def test_codegen_cascading_cross_pkg_courtesy_and_cleanup(
        tmp_path: ta.Any,
        inproc: bool,
) -> None:
    tmp_dir = str(tmp_path)
    prefix = f'_paal_cg_fixture_{"inproc" if inproc else "subproc"}'
    pkg_dir = _build_fixture_tree(tmp_dir, prefix, inproc=inproc)

    # Plant a stale generated `_dataclasses.py` in `sub_off` to verify courteous deletion!
    stale_off = os.path.join(pkg_dir, 'sub_off', '_dataclasses.py')
    _write(stale_off, '# @paal-generated\n# stale\n')

    # Discovery finds all 3 configured packages (NOT `sub_inherit` and NOT `tests`).
    discovered = find_configured_packages([pkg_dir])
    assert [d.pkg_name for d in discovered] == [prefix, f'{prefix}.sub_off', f'{prefix}.sub_own']

    # Run 1: creates root + sub_own `_dataclasses.py`, deletes stale sub_off `_dataclasses.py`.
    opts = CodegenOptions(extra_sys_paths=(tmp_dir,))
    try:
        res1 = run_codegen([pkg_dir], opts)
        by_pkg1 = {r.pkg_name: r for r in res1}

        assert by_pkg1[prefix].status == 'created'
        assert by_pkg1[prefix].num_classes == 2  # RootModel + CascadedModel (NOT OwnedRow, NOT IgnoredTestModel!)
        assert not by_pkg1[prefix].import_errors

        assert by_pkg1[f'{prefix}.sub_own'].status == 'created'
        assert by_pkg1[f'{prefix}.sub_own'].num_classes == 2  # Pair + OwnedRow
        assert not by_pkg1[f'{prefix}.sub_own'].import_errors

        assert by_pkg1[f'{prefix}.sub_off'].status == 'deleted'
        assert not os.path.exists(stale_off)

        # Verify `sub_inherit` did NOT get its own file; its class lives in root `_dataclasses.py`.
        assert not os.path.exists(os.path.join(pkg_dir, 'sub_inherit', '_dataclasses.py'))
        root_out = by_pkg1[prefix].out_path
        own_out = by_pkg1[f'{prefix}.sub_own'].out_path
        with open(root_out, encoding='utf-8') as f:
            root_src = f.read()
        with open(own_out, encoding='utf-8') as f:
            own_src = f.read()

        assert 'RootModel' in root_src
        assert 'CascadedModel' in root_src
        assert 'OwnedRow' not in root_src
        assert 'IgnoredTestModel' not in root_src
        assert "annotation_fields=(\n                'x',\n                'ref',\n            )," in root_src
        assert 'OwnedRow' in own_src
        assert '_process_dataclass_post' in own_src

        # Run 2: courteous idempotency -> `unchanged` and exact mtime preserved!
        mtime_root = os.stat(root_out).st_mtime_ns
        mtime_own = os.stat(own_out).st_mtime_ns

        res2 = run_codegen([pkg_dir], opts)
        by_pkg2 = {r.pkg_name: r for r in res2}
        assert by_pkg2[prefix].status == 'unchanged'
        assert by_pkg2[f'{prefix}.sub_own'].status == 'unchanged'
        assert by_pkg2[f'{prefix}.sub_off'].status == 'absent'
        assert os.stat(root_out).st_mtime_ns == mtime_root
        assert os.stat(own_out).st_mtime_ns == mtime_own
    finally:
        for m in [k for k in sys.modules if k == prefix or k.startswith(f'{prefix}.')]:
            sys.modules.pop(m, None)
        if tmp_dir in sys.path:
            sys.path.remove(tmp_dir)


def test_codegen_refuses_to_overwrite_or_delete_non_generated_file(tmp_path: ta.Any) -> None:
    tmp_dir = str(tmp_path)
    prefix = '_paal_cg_handwritten'
    pkg_dir = os.path.join(tmp_dir, prefix)
    _write(
        os.path.join(pkg_dir, '__init__.py'),
        'from paal.utils import dataclasses as dc\n'
        'dc.init_package(globals(), codegen=True, codegen_inproc=False)\n',
    )
    _write(
        os.path.join(pkg_dir, 'm.py'),
        'from paal.utils import dataclasses as dc\n\n'
        '@dc.dataclass()\n'
        'class M:\n'
        '    x: int\n',
    )
    hand = os.path.join(pkg_dir, '_dataclasses.py')
    _write(hand, '# hand-written file without marker\nX = 1\n')

    with pytest.raises(RuntimeError, match='Refusing to overwrite non-generated file'):
        run_codegen([pkg_dir], CodegenOptions(extra_sys_paths=(tmp_dir,)))

    # Also refuses deletion when codegen=False.
    _write(
        os.path.join(pkg_dir, '__init__.py'),
        'from paal.utils import dataclasses as dc\n'
        'dc.init_package(globals(), codegen=False)\n',
    )
    with pytest.raises(RuntimeError, match='Refusing to remove non-generated file'):
        run_codegen([pkg_dir], CodegenOptions(extra_sys_paths=(tmp_dir,)))


def test_cli_gen_dry_run_and_subproc(tmp_path: ta.Any, capsys: pytest.CaptureFixture[str]) -> None:
    tmp_dir = str(tmp_path)
    prefix = '_paal_cg_cli_test'
    pkg_dir = os.path.join(tmp_dir, prefix)
    _write(
        os.path.join(pkg_dir, '__init__.py'),
        'from paal.utils import dataclasses as dc\n'
        'dc.init_package(globals(), codegen=True, codegen_inproc=False)\n',
    )
    _write(
        os.path.join(pkg_dir, 'a.py'),
        'from paal.utils import dataclasses as dc\n\n'
        '@dc.dataclass(frozen=True, slots=True)\n'
        'class Item:\n'
        '    v: int\n',
    )

    rc = cli_main(['gen', '--dry-run', '--subproc', pkg_dir])
    assert rc == 0
    out = capsys.readouterr().out
    assert '[created]' in out
    assert not os.path.exists(os.path.join(pkg_dir, '_dataclasses.py'))


def test_dump_packages_inproc_rejects_preloaded_module(tmp_path: ta.Any) -> None:
    from ..codegen.dumping import dump_packages_inproc  # noqa: PLC0415

    tmp_dir = str(tmp_path)
    prefix = '_paal_cg_preloaded_test'
    pkg_dir = os.path.join(tmp_dir, prefix)
    _write(
        os.path.join(pkg_dir, '__init__.py'),
        'from paal.utils import dataclasses as dc\n'
        'dc.init_package(globals(), codegen=True, codegen_inproc=True)\n',
    )
    _write(
        os.path.join(pkg_dir, 'mod.py'),
        'from paal.utils import dataclasses as dc\n\n'
        '@dc.dataclass(frozen=True, slots=True)\n'
        'class Preloaded:\n'
        '    x: int\n',
    )

    sys.path.insert(0, tmp_dir)
    try:
        __import__(f'{prefix}.mod')
        discovered = find_configured_packages([pkg_dir])
        with pytest.raises(RuntimeError, match='already imported before codegen capture started'):
            dump_packages_inproc(discovered, all_configured_pkg_names={prefix})
    finally:
        for m in [k for k in sys.modules if k == prefix or k.startswith(f'{prefix}.')]:
            sys.modules.pop(m, None)
        if tmp_dir in sys.path:
            sys.path.remove(tmp_dir)
