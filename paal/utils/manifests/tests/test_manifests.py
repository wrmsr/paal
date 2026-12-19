import concurrent.futures
import dataclasses as dc
import json
import os
import os.path
import subprocess
import sys
import threading
import typing as ta

import pytest

from ... import dataclasses as pdc
from ... import manifests as mfs
from ..building import build_package_manifests
from ..building import check_package_manifests
from ..cli.main import main as cli_main
from ..paths import from_root_relative
from ..paths import to_root_relative


##


def test_path_resolution() -> None:
    # Root-relative ($.)
    assert mfs.resolve_manifest_path('$.utils.marshal.SubtypeManifest', package='paal.a.b', root_package='paal') == (
        'paal.utils.marshal.SubtypeManifest'
    )
    assert mfs.resolve_manifest_path('$', package='paal.a.b', root_package='paal') == 'paal'

    # Module-relative (regular Python relative import semantics)
    assert mfs.resolve_manifest_path('.types.Base', package='paal.a.b', root_package='paal') == 'paal.a.b.types.Base'
    assert mfs.resolve_manifest_path('..types.Base', package='paal.a.b', root_package='paal') == 'paal.a.types.Base'
    assert mfs.resolve_manifest_path('...top.Base', package='paal.a.b', root_package='paal') == 'paal.top.Base'
    with pytest.raises(ValueError, match='Invalid relative manifest path'):
        mfs.resolve_manifest_path('....too_far.Base', package='paal.a.b', root_package='paal')

    # Absolute
    assert mfs.resolve_manifest_path('paal.x.Y', package='paal.a.b', root_package='paal') == 'paal.x.Y'
    assert mfs.resolve_manifest_path('other.x.Y', package='paal.a.b', root_package='paal') == 'other.x.Y'

    # Root-relative storage conversion
    assert to_root_relative('paal', root_package='paal') == ''
    assert to_root_relative('paal.a.B', root_package='paal') == '.a.B'
    assert to_root_relative('other.a.B', root_package='paal') == 'other.a.B'
    assert from_root_relative('', root_package='paal') == 'paal'
    assert from_root_relative('.a.B', root_package='paal') == 'paal.a.B'
    assert from_root_relative('$.a.B', root_package='paal') == 'paal.a.B'
    assert from_root_relative('other.a.B', root_package='paal') == 'other.a.B'


def test_manifest_base_classes_stdlib_and_paal_dataclasses() -> None:
    @dc.dataclass(frozen=True)
    class StdModManifest(mfs.Manifest):
        label: str
        opt: str | None = None

    @pdc.dataclass(frozen=True, slots=True)
    class PaalAttrManifest(mfs.AttrManifest):
        base: str
        tag: str | None = None

    @pdc.dataclass(frozen=True, kw_only=True)
    class NamedManifest(mfs.NameAliasesManifest, mfs.AttrManifest):
        kind: str

    # Base kw_only fields (`module`, `attr`) reorder cleanly after subclass positional fields.
    sm = StdModManifest('hello', module='paal.a.b')
    assert sm.label == 'hello'
    assert sm.opt is None
    assert sm.module == 'paal.a.b'
    assert sm.resolve_path('.peer.X') == 'paal.a.peer.X'
    assert sm.resolve_path('$.root.X') == 'paal.root.X'

    pm = PaalAttrManifest('$.base.Root', 'custom', module='paal.a.b', attr='Impl')
    assert pm.base == '$.base.Root'
    assert pm.tag == 'custom'
    assert pm.fqcn == 'paal.a.b.Impl'

    nm1 = NamedManifest(name='alpha', aliases=('a', 'alp'), kind='k', module='paal.x', attr='Alpha')
    nm2 = NamedManifest(name='beta', kind='k', module='paal.x', attr='Beta')
    nd = mfs.NameAliasesManifest.build_name_dict([nm1, nm2])
    assert nd == {'alpha': nm1, 'a': nm1, 'alp': nm1, 'beta': nm2}

    with pytest.raises(KeyError):
        mfs.NameAliasesManifest.build_name_dict([
            nm1,
            NamedManifest(name='other', aliases=('a',), kind='k', module='paal.x', attr='Other'),
        ])


def _write(path: str, text: str) -> None:
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, 'w', encoding='utf-8') as f:
        f.write(text)


def test_build_check_cli_roundtrip_and_zero_target_imports(tmp_path: ta.Any) -> None:
    root = str(tmp_path)
    pkg = os.path.join(root, 'demo_mfs')

    _write(os.path.join(pkg, '__init__.py'), '')
    _write(
        os.path.join(pkg, 'defs.py'),
        'import dataclasses as dc\n'
        'import enum\n'
        'import uuid\n'
        'from paal.utils import dataclasses as pdc\n'
        'from paal.utils.manifests.base import AttrManifest\n'
        'from paal.utils.manifests.base import Manifest\n'
        '\n'
        'class Mode(enum.Enum):\n'
        '    FAST = 1\n'
        '    SAFE = 2\n'
        '\n'
        '@dc.dataclass(frozen=True)\n'
        'class ModMan(Manifest):\n'
        '    title: str\n'
        '    note: str | None = None\n'
        '    keep_default: int | None = 5\n'
        '\n'
        '@pdc.dataclass(frozen=True, slots=True)\n'
        'class PaalAttrMan(AttrManifest):\n'
        '    target: str\n'
        '    tags: tuple[str, ...] | None = None\n'
        '\n'
        '@dc.dataclass(frozen=True)\n'
        'class RichMan(AttrManifest):\n'
        '    mode: str\n'
        '    uid: uuid.UUID\n'
        '    enum_mode: Mode\n',
    )

    # Submodule that explodes if imported at gen time, exercising relative, $., absolute, multiline, stacked,
    # non-None-default=None, class/def/assign/type-alias targets, and module-only manifests!
    _write(os.path.join(pkg, 'sub', '__init__.py'), (
        '# @paal-manifest ..defs.ModMan(\n'
        '#     "pkg-init",\n'
        '#     keep_default=None,\n'
        '# )\n'
    ).replace('@paal', '@paal'))
    _write(
        os.path.join(pkg, 'sub', 'work.py'),
        'raise RuntimeError("target module must NOT be imported during manifest generation!")\n'
        '\n'
        '# @paal-manifest $.defs.ModMan("mod-only")\n'
        '\n'
        '# @paal-manifest ..defs.PaalAttrMan(\n'
        '#     "$.sub.Target",\n'
        '#     tags=("a", "b"),\n'
        '# )\n'
        '# @paal-manifest demo_mfs.defs.PaalAttrMan("second-stacked")\n'
        '# regular comment between magic and decorator\n'
        '@deco(\n'
        '    1,\n'
        '    2,\n'
        ')\n'
        'class MyClass:\n'
        '    pass\n'
        '\n'
        '# @paal-manifest $.defs.PaalAttrMan("fn-target")\n'
        'async def my_func():\n'
        '    pass\n'
        '\n'
        '# @paal-manifest $.defs.PaalAttrMan("var-target")\n'
        'MY_VAR: int = 123\n'
        '\n'
        '# @paal-manifest $.defs.PaalAttrMan("alias-target")\n'
        'type MyAlias = list[int]\n'
        '\n'
        '# @paal-manifest $.defs.RichMan(\n'
        '#     mode="x",\n'
        '#     uid="12345678-1234-5678-1234-567812345678",\n'
        '#     enum_mode="FAST",\n'
        '# )\n'
        'class RichTarget:\n'
        '    pass\n',
    )

    # Also drop a file under tests/ which must be skipped by default!
    _write(
        os.path.join(pkg, 'tests', 'ignored.py'),
        '# @paal-manifest $.defs.ModMan("should-be-skipped")\n',
    )

    sys.path.insert(0, root)
    try:
        # Run CLI gen twice (created -> unchanged) + check
        assert cli_main(['gen', pkg]) == 0
        out_json_path = os.path.join(pkg, '.manifests.json')
        assert os.path.isfile(out_json_path)

        os.utime(out_json_path, (1_000_000, 1_000_000))
        res2 = build_package_manifests(pkg)
        assert res2.status == 'unchanged'
        assert int(os.path.getmtime(out_json_path)) == 1_000_000

        assert cli_main(['check', pkg]) == 0
        check_package_manifests(pkg)

        # Verify target module was NEVER imported!
        assert 'demo_mfs.sub.work' not in sys.modules

        # Inspect JSON: null-default fields omitted, non-None default explicitly None preserved, no hardcoded pkg.
        raw_json = json.loads(res2.rendered)
        assert len(raw_json) == 8
        assert all('should-be-skipped' not in json.dumps(e) for e in raw_json)

        mod_init_entry = next(e for e in raw_json if e['module'] == '.sub')
        assert mod_init_entry['cls'] == '.defs.ModMan'
        assert 'note' not in mod_init_entry['value']  # default None -> omitted!
        assert mod_init_entry['value']['keep_default'] is None  # default 5, explicitly None -> preserved!
        assert 'module' not in mod_init_entry['value']

        # Load via ManifestLoader and verify typed values (including RichMan marshal fallback!)
        import importlib
        defs = importlib.import_module('demo_mfs.defs')
        loader = mfs.ManifestLoader.from_file(out_json_path, root_package='demo_mfs')

        mod_vals = loader.load_values(defs.ModMan)
        assert len(mod_vals) == 2
        assert defs.ModMan('pkg-init', note=None, keep_default=None, module='demo_mfs.sub') in mod_vals
        assert defs.ModMan('mod-only', note=None, keep_default=5, module='demo_mfs.sub.work') in mod_vals

        paal_vals = loader.load_values(defs.PaalAttrMan)
        assert {(v.attr, v.target, v.tags) for v in paal_vals} == {
            ('MyClass', '$.sub.Target', ('a', 'b')),
            ('MyClass', 'second-stacked', None),
            ('my_func', 'fn-target', None),
            ('MY_VAR', 'var-target', None),
            ('MyAlias', 'alias-target', None),
        }

        rich_vals = loader.load_values(defs.RichMan)
        assert len(rich_vals) == 1
        assert rich_vals[0].enum_mode is defs.Mode.FAST
        assert str(rich_vals[0].uid) == '12345678-1234-5678-1234-567812345678'

        # Stale check detects drift
        with open(out_json_path, 'w', encoding='utf-8') as f:
            f.write('[]\n')
        assert cli_main(['check', pkg]) == 1
    finally:
        sys.path.remove(root)
        for k in list(sys.modules):
            if k == 'demo_mfs' or k.startswith('demo_mfs.'):
                del sys.modules[k]


def test_build_errors(tmp_path: ta.Any) -> None:
    root = str(tmp_path)
    pkg = os.path.join(root, 'bad_mfs')
    _write(os.path.join(pkg, '__init__.py'), '')
    _write(
        os.path.join(pkg, 'defs.py'),
        'import dataclasses as dc\n'
        'from paal.utils.manifests.base import AttrManifest\n'
        'from paal.utils.manifests.base import Manifest\n'
        '@dc.dataclass(frozen=True)\n'
        'class M(Manifest):\n'
        '    x: int = 1\n'
        '@dc.dataclass(frozen=True)\n'
        'class A(AttrManifest):\n'
        '    x: int = 1\n',
    )

    sys.path.insert(0, root)
    try:
        # 1. Bare directive (inline-only!)
        _write(os.path.join(pkg, 'a.py'), '# @paal-manifest\nX = 1\n')
        with pytest.raises(mfs.ManifestBuildError, match='Bare'):
            build_package_manifests(pkg, write=False)
        os.remove(os.path.join(pkg, 'a.py'))

        # 2. Non-literal arg
        _write(os.path.join(pkg, 'b.py'), '# @paal-manifest $.defs.M(x=SOME_VAR)\n')
        with pytest.raises(mfs.ManifestBuildError, match='static Python literal'):
            build_package_manifests(pkg, write=False)
        os.remove(os.path.join(pkg, 'b.py'))

        # 3. AttrManifest with no following top-level def
        _write(os.path.join(pkg, 'c.py'), '# @paal-manifest $.defs.A\n')
        with pytest.raises(mfs.ManifestBuildError, match='no following top-level definition'):
            build_package_manifests(pkg, write=False)
        os.remove(os.path.join(pkg, 'c.py'))

        # 4. Explicit module= rejected
        _write(os.path.join(pkg, 'd.py'), '# @paal-manifest $.defs.M(module="bad_mfs.d")\n')
        with pytest.raises(mfs.ManifestBuildError, match='Must not specify `module`'):
            build_package_manifests(pkg, write=False)
        os.remove(os.path.join(pkg, 'd.py'))

        # 5. Abstract manifest base rejected
        _write(os.path.join(pkg, 'e.py'), '# @paal-manifest paal.utils.manifests.base.Manifest\n')
        with pytest.raises(mfs.ManifestBuildError, match='concrete'):
            build_package_manifests(pkg, write=False)
        os.remove(os.path.join(pkg, 'e.py'))
    finally:
        sys.path.remove(root)
        for k in list(sys.modules):
            if k == 'bad_mfs' or k.startswith('bad_mfs.'):
                del sys.modules[k]


def test_strict_fine_grained_laziness_in_subprocess(tmp_path: ta.Any) -> None:
    root = str(tmp_path)
    pkg = os.path.join(root, 'lazy_mfs')

    _write(os.path.join(pkg, '__init__.py'), '')
    _write(
        os.path.join(pkg, 'man_a.py'),
        'import dataclasses as dc\n'
        'from paal.utils.manifests.base import AttrManifest\n'
        '@dc.dataclass(frozen=True)\n'
        'class ManA(AttrManifest):\n'
        '    tag: str\n',
    )
    _write(
        os.path.join(pkg, 'man_b.py'),
        'import dataclasses as dc\n'
        'from paal.utils.manifests.base import Manifest\n'
        '@dc.dataclass(frozen=True)\n'
        'class ManB(Manifest):\n'
        '    tag: str\n',
    )
    _write(
        os.path.join(pkg, 'target_a.py'),
        '# @paal-manifest $.man_a.ManA("alpha")\n'
        'class ImplA:\n'
        '    pass\n',
    )
    _write(
        os.path.join(pkg, 'target_b.py'),
        '# @paal-manifest $.man_b.ManB("beta")\n',
    )

    sys.path.insert(0, root)
    try:
        build_package_manifests(pkg, write=True)
    finally:
        sys.path.remove(root)
        for k in list(sys.modules):
            if k == 'lazy_mfs' or k.startswith('lazy_mfs.'):
                del sys.modules[k]

    json_path = os.path.join(pkg, '.manifests.json')

    # Verify in a completely fresh subprocess:
    # 1. `import paal.utils.manifests` loads 0 submodules and zero marshal/reflect/inject/tokens/magic modules.
    # 2. Reading `.manifests.json` + calling `loader.load()` imports NONE of man_a, man_b, target_a, target_b.
    # 3. `loader.load_values(ManA)` imports ONLY man_a (NOT man_b, target_a, target_b, marshal, reflect, building).
    # 4. `val.resolve()` imports ONLY target_a (still NOT man_b or target_b).
    code = f"""
import sys
sys.path.insert(0, {root!r})

import paal.utils.manifests as mfs
assert not [m for m in sys.modules if m.startswith('paal.utils.manifests.')], (
    [m for m in sys.modules if m.startswith('paal.utils.manifests.')]
)
for heavy in (
    'paal.utils.marshal',
    'paal.utils.reflect',
    'paal.utils.inject',
    'paal.utils.tokens',
    'paal.tools.magic',
):
    assert heavy not in sys.modules, f'unexpectedly imported: {{heavy}}'

loader = mfs.ManifestLoader.from_file({json_path!r}, root_package='lazy_mfs')
all_entries = loader.load()
assert len(all_entries) == 2
for mod in (
    'lazy_mfs.man_a',
    'lazy_mfs.man_b',
    'lazy_mfs.target_a',
    'lazy_mfs.target_b',
    'paal.utils.marshal',
    'paal.utils.reflect',
    'paal.utils.manifests.building',
    'paal.utils.tokens',
    'paal.tools.magic',
):
    assert mod not in sys.modules, f'unexpectedly imported after load(): {{mod}}'

from lazy_mfs.man_a import ManA
vals = loader.load_values(ManA)
assert len(vals) == 1
assert vals[0] == ManA('alpha', module='lazy_mfs.target_a', attr='ImplA')
for mod in (
    'lazy_mfs.man_b',
    'lazy_mfs.target_a',
    'lazy_mfs.target_b',
    'paal.utils.marshal',
    'paal.utils.reflect',
    'paal.utils.manifests.building',
):
    assert mod not in sys.modules, f'unexpectedly imported after load_values(ManA): {{mod}}'

resolved = vals[0].resolve()
assert resolved.__name__ == 'ImplA'
assert 'lazy_mfs.target_a' in sys.modules
assert 'lazy_mfs.man_b' not in sys.modules
assert 'lazy_mfs.target_b' not in sys.modules
"""
    proc = subprocess.run([sys.executable, '-c', code], check=False, capture_output=True, text=True)
    assert proc.returncode == 0, proc.stderr


def test_concurrent_free_threaded_loading() -> None:
    @dc.dataclass(frozen=True)
    class ItemMan(mfs.Manifest):
        idx: int
        label: str

    raws = [
        mfs.RawManifest(
            module=f'.mod_{i}',
            line=i + 1,
            cls=f'{ItemMan.__module__}.{ItemMan.__qualname__}',
            value={'idx': i, 'label': f'item-{i}'},
        )
        for i in range(12)
    ]
    loader = mfs.ManifestLoader.from_raw_manifests(raws, root_package='paal')
    barrier = threading.Barrier(8)

    def worker(_tid: int) -> tuple[ItemMan, ...]:
        barrier.wait()
        return loader.load_values(ItemMan)

    with concurrent.futures.ThreadPoolExecutor(max_workers=8) as ex:
        results = list(ex.map(worker, range(8)))

    first = results[0]
    assert len(first) == 12
    assert all(r == first for r in results)
    # Every thread observes the exact same cached manifest objects!
    for r in results[1:]:
        assert all(a is b for a, b in zip(first, r, strict=True))
