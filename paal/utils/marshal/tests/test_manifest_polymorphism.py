import concurrent.futures
import importlib
import json
import os
import os.path
import subprocess
import sys
import threading
import typing as ta

import pytest

from ... import dataclasses as dc
from ... import manifests as mfs
from ... import marshal as msh
from ...abstract import Abstract
from ...manifests.building import build_package_manifests


##


def _write(path: str, text: str) -> None:
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, 'w', encoding='utf-8') as f:
        f.write(text)


def _create_poly_fixture(root: str, pkg_name: str) -> tuple[str, str]:
    pkg = os.path.join(root, pkg_name)
    _write(os.path.join(pkg, '__init__.py'), '')
    _write(
        os.path.join(pkg, 'base.py'),
        'from paal.utils.abstract import Abstract\n'
        'class Thing(Abstract):\n'
        '    pass\n'
        'class Other(Abstract):\n'
        '    pass\n',
    )
    # 1. Module-relative `.base.Thing`
    _write(
        os.path.join(pkg, 'impl1.py'),
        'from paal.utils import dataclasses as dc\n'
        'from .base import Thing\n'
        '# @paal-manifest paal.utils.marshal.SubtypeManifest(base=".base.Thing")\n'
        '@dc.dataclass(frozen=True, slots=True)\n'
        'class AlphaThing(Thing):\n'
        '    x: int\n',
    )
    # 2. Parent-relative `..base.Thing` + explicit tag & alts
    _write(os.path.join(pkg, 'sub', '__init__.py'), '')
    _write(
        os.path.join(pkg, 'sub', 'impl2.py'),
        'from paal.utils import dataclasses as dc\n'
        'from ..base import Thing\n'
        '# @paal-manifest paal.utils.marshal.SubtypeManifest(\n'
        '#     base="..base.Thing",\n'
        '#     tag="beta",\n'
        '#     alts=("b2",),\n'
        '# )\n'
        '@dc.dataclass(frozen=True, slots=True)\n'
        'class BetaThing(Thing):\n'
        '    y: str\n',
    )
    # 3. Root-relative `$.base.Thing`
    _write(
        os.path.join(pkg, 'sub', 'impl3.py'),
        'from paal.utils import dataclasses as dc\n'
        'from ..base import Thing\n'
        '# @paal-manifest paal.utils.marshal.SubtypeManifest(base="$.base.Thing")\n'
        '@dc.dataclass(frozen=True, slots=True)\n'
        'class GammaThing(Thing):\n'
        '    flag: bool = True\n',
    )
    # 4. Separate polymorphic root `$.base.Other`
    _write(
        os.path.join(pkg, 'sub', 'other_impl.py'),
        'from paal.utils import dataclasses as dc\n'
        'from ..base import Other\n'
        '# @paal-manifest paal.utils.marshal.SubtypeManifest(base="$.base.Other")\n'
        '@dc.dataclass(frozen=True, slots=True)\n'
        'class SoloOther(Other):\n'
        '    v: int\n',
    )

    sys.path.insert(0, root)
    try:
        res = build_package_manifests(pkg, write=True)
    finally:
        sys.path.remove(root)
        for k in list(sys.modules):
            if k == pkg_name or k.startswith(f'{pkg_name}.'):
                del sys.modules[k]

    # Verify normalized JSON: all three `base` syntaxes normalized to `$.base.Thing` and null defaults omitted.
    data = json.loads(res.rendered)
    assert len(data) == 4
    thing_entries = [e for e in data if e['value']['base'] == '$.base.Thing']
    assert len(thing_entries) == 3
    alpha_entry = next(e for e in thing_entries if e['value']['attr'] == 'AlphaThing')
    assert 'tag' not in alpha_entry['value']
    assert 'alts' not in alpha_entry['value']

    return (pkg, res.out_path)


def test_manifest_polymorphism_strict_laziness_in_subprocess(tmp_path: ta.Any) -> None:
    root = str(tmp_path)
    pkg_name = 'lazy_poly_pkg'
    _, json_path = _create_poly_fixture(root, pkg_name)

    code = f"""
import sys
sys.path.insert(0, {root!r})

from paal.utils import manifests as mfs
from paal.utils import marshal as msh
from {pkg_name}.base import Thing

loader = mfs.ManifestLoader.from_file({json_path!r}, root_package={pkg_name!r})
msh.set_polymorphic(
    source=msh.ManifestsSubtypeSource(loader),
    naming='snake',
    suffix_stripping='required',
)(Thing)

marshaling = msh.new_marshaling()
rt = marshaling.get_runtime()
mh = rt.make_marshaler(msh.MarshalFactoryContext(runtime=rt), Thing)
uh = rt.make_unmarshaler(msh.UnmarshalFactoryContext(runtime=rt), Thing)

# Building both marshaler and unmarshaler must NOT import ANY subtype module!
for sub in (
    '{pkg_name}.impl1',
    '{pkg_name}.sub.impl2',
    '{pkg_name}.sub.impl3',
    '{pkg_name}.sub.other_impl',
):
    assert sub not in sys.modules, f'eagerly imported {{sub}} during handler construction!'

# Unmarshaling 'alpha' imports ONLY impl1.
a = marshaling.unmarshal({{'alpha': {{'x': 7}}}}, Thing)
assert type(a).__name__ == 'AlphaThing' and a.x == 7
assert '{pkg_name}.impl1' in sys.modules
assert '{pkg_name}.sub.impl2' not in sys.modules
assert '{pkg_name}.sub.impl3' not in sys.modules
assert '{pkg_name}.sub.other_impl' not in sys.modules

# Marshaling AlphaThing through the handler built BEFORE impl1 was imported works via fqcn fallback!
assert marshaling.marshal(a, Thing) == {{'alpha': {{'x': 7}}}}
assert '{pkg_name}.sub.impl2' not in sys.modules
assert '{pkg_name}.sub.impl3' not in sys.modules

# Unmarshaling alt tag 'b2' imports ONLY impl2 (impl3 still untouched!).
b = marshaling.unmarshal({{'b2': {{'y': 'hi'}}}}, Thing)
assert type(b).__name__ == 'BetaThing' and b.y == 'hi'
assert '{pkg_name}.sub.impl2' in sys.modules
assert '{pkg_name}.sub.impl3' not in sys.modules
assert marshaling.marshal(b, Thing) == {{'beta': {{'y': 'hi'}}}}

# Unknown tag raises PolymorphismTagError without importing impl3!
try:
    marshaling.unmarshal({{'nope': {{}}}}, Thing)
except msh.PolymorphismTagError:
    pass
else:
    raise AssertionError('Expected PolymorphismTagError')
assert '{pkg_name}.sub.impl3' not in sys.modules
"""
    proc = subprocess.run([sys.executable, '-c', code], check=False, capture_output=True, text=True)
    assert proc.returncode == 0, proc.stderr


def test_manifest_polymorphism_sources_merge_field_tagging_unions_and_disjoint(tmp_path: ta.Any) -> None:
    root = str(tmp_path)
    pkg_name = 'combo_poly_pkg'
    _, json_path = _create_poly_fixture(root, pkg_name)

    sys.path.insert(0, root)
    try:
        base_mod = importlib.import_module(f'{pkg_name}.base')
        impl1_mod = importlib.import_module(f'{pkg_name}.impl1')
        impl2_mod = importlib.import_module(f'{pkg_name}.sub.impl2')
        thing_cls = base_mod.Thing
        other_cls = base_mod.Other
        alpha_cls = impl1_mod.AlphaThing
        beta_cls = impl2_mod.BetaThing

        # Define an extra local subclass not in manifests; combine `subclasses` + `manifests`!
        @dc.dataclass(frozen=True, slots=True)
        class LocalThing(thing_cls):  # type: ignore[valid-type, misc]
            z: int

        loader = mfs.ManifestLoader.from_file(json_path, root_package=pkg_name)
        src = msh.ManifestsSubtypeSource(loader)
        msh.set_polymorphic(
            sources=('subclasses', src),
            type_tagging=msh.FieldTypeTagging('kind'),
            naming='snake',
            suffix_stripping='required',
        )(thing_cls)
        msh.set_polymorphic(
            source=src,
            type_tagging=msh.FieldTypeTagging('kind'),
            naming='snake',
            suffix_stripping='required',
        )(other_cls)

        m = msh.new_marshaling()

        # impl1 & impl2 are already imported -> deduped cleanly against manifests (preserving explicit tag/alts).
        assert m.marshal(alpha_cls(1), thing_cls) == {'kind': 'alpha', 'x': 1}
        assert m.marshal(beta_cls('s'), thing_cls) == {'kind': 'beta', 'y': 's'}
        assert m.unmarshal({'kind': 'b2', 'y': 'alt'}, thing_cls) == beta_cls('alt')
        assert m.marshal(LocalThing(9), thing_cls) == {'kind': 'local', 'z': 9}
        assert m.unmarshal({'kind': 'local', 'z': 9}, thing_cls) == LocalThing(9)

        # impl3 was NOT imported yet -> resolved lazily on wire tag 'gamma'!
        assert f'{pkg_name}.sub.impl3' not in sys.modules
        g = m.unmarshal({'kind': 'gamma', 'flag': False}, thing_cls)
        assert type(g).__name__ == 'GammaThing' and g.flag is False
        assert f'{pkg_name}.sub.impl3' in sys.modules

        # Union restriction to AlphaThing | BetaThing rejects LocalThing/gamma.
        ab_union = alpha_cls | beta_cls
        assert m.unmarshal({'kind': 'alpha', 'x': 2}, ab_union) == alpha_cls(2)
        with pytest.raises(msh.PolymorphismTagError):
            m.unmarshal({'kind': 'gamma'}, ab_union)

        # Disjoint union across Thing | Other with lazy SoloOther!
        assert f'{pkg_name}.sub.other_impl' not in sys.modules
        to_union = thing_cls | other_cls
        o = m.unmarshal({'kind': 'solo', 'v': 55}, to_union)
        assert type(o).__name__ == 'SoloOther' and o.v == 55
        assert m.marshal(o, to_union) == {'kind': 'solo', 'v': 55}
    finally:
        sys.path.remove(root)
        for k in list(sys.modules):
            if k == pkg_name or k.startswith(f'{pkg_name}.'):
                del sys.modules[k]


def test_manifest_polymorphism_concurrent_free_threaded(tmp_path: ta.Any) -> None:
    root = str(tmp_path)
    pkg_name = 'conc_poly_pkg'
    _, json_path = _create_poly_fixture(root, pkg_name)

    sys.path.insert(0, root)
    try:
        base_mod = importlib.import_module(f'{pkg_name}.base')
        thing_cls = base_mod.Thing

        loader = mfs.ManifestLoader.from_file(json_path, root_package=pkg_name)
        msh.set_polymorphic(
            source=msh.ManifestsSubtypeSource(loader),
            naming='snake',
            suffix_stripping='required',
        )(thing_cls)

        m = msh.new_marshaling()
        barrier = threading.Barrier(8)

        def worker(tid: int) -> bool:
            barrier.wait()
            for i in range(10):
                a = m.unmarshal({'alpha': {'x': tid * 10 + i}}, thing_cls)
                b = m.unmarshal({'b2': {'y': f'{tid}-{i}'}}, thing_cls)
                g = m.unmarshal({'gamma': {'flag': (i % 2) == 0}}, thing_cls)
                if m.marshal(a, thing_cls) != {'alpha': {'x': tid * 10 + i}}:
                    return False
                if m.marshal(b, thing_cls) != {'beta': {'y': f'{tid}-{i}'}}:
                    return False
                if m.marshal(g, thing_cls) != {'gamma': {'flag': (i % 2) == 0}}:
                    return False
            return True

        with concurrent.futures.ThreadPoolExecutor(max_workers=8) as ex:
            assert all(ex.map(worker, range(8)))
    finally:
        sys.path.remove(root)
        for k in list(sys.modules):
            if k == pkg_name or k.startswith(f'{pkg_name}.'):
                del sys.modules[k]


def test_subtype_manifest_conflict_detection() -> None:
    @msh.set_polymorphic(source='manifests', naming='snake', suffix_stripping='required')
    class LocalRoot(Abstract):
        pass

    # Local class has no global fqcn -> resolves 0 manifests -> raises PolymorphismSubtypeError
    m = msh.new_marshaling()
    with pytest.raises(msh.PolymorphismSubtypeError, match='No subtypes resolved'):
        m.unmarshal({'a': {}}, LocalRoot)
