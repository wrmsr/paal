import os
import os.path

from ...utils.filecache import TextFileCache
from ...utils.srccaches import AstCache
from ..imports import ImportAnalyzer
from ..imports import SymbolRef


##


def _write_tree(root, files):
    out = {}
    for rel, content in files.items():
        fp = os.path.join(root, rel)
        os.makedirs(os.path.dirname(fp), exist_ok=True)
        with open(fp, 'w') as f:
            f.write(content)
        out[rel] = os.path.realpath(fp)
    return out


def test_basic_and_relative_imports(tmp_path):
    root = str(tmp_path)
    fps = _write_tree(root, {
        'pkg/__init__.py': '',
        'pkg/a.py': 'X = 1\n',
        'pkg/sub/__init__.py': '',
        'pkg/sub/b.py': (
            'import os\n'
            'lazy import os.path as osp\n'
            'from ..a import X\n'
            'lazy from .. import (\n'
            '    a as mod_a,\n'
            ')\n'
        ),
    })

    analyzer = ImportAnalyzer(ImportAnalyzer.Config(search_paths=(root,)))
    assert analyzer.get_file_module(fps['pkg/sub/b.py']) == 'pkg.sub.b'

    imps = analyzer.get_file_imports(fps['pkg/sub/b.py'])
    assert len(imps) == 4

    assert imps[0].kind == 'import'
    assert imps[0].target_module == 'os'
    assert imps[0].bound_name == 'os'
    assert imps[0].root_package == 'os'
    assert not imps[0].is_lazy
    assert imps[0].lineno == 1

    assert imps[1].kind == 'import'
    assert imps[1].target_module == 'os.path'
    assert imps[1].bound_name == 'osp'
    assert imps[1].root_package == 'os'
    assert imps[1].is_lazy
    assert imps[1].lineno == 2

    assert imps[2].kind == 'from'
    assert imps[2].target_module == 'pkg.a'
    assert imps[2].name == 'X'
    assert imps[2].level == 2
    assert imps[2].raw_module == 'a'
    assert imps[2].bound_name == 'X'
    assert imps[2].lineno == 3

    assert imps[3].kind == 'from'
    assert imps[3].target_module == 'pkg'
    assert imps[3].name == 'a'
    assert imps[3].asname == 'mod_a'
    assert imps[3].level == 2
    assert imps[3].raw_module is None
    assert imps[3].is_lazy
    assert imps[3].lineno == 5
    assert imps[3].line == '    a as mod_a,\n'


def test_init_transitive_chain_preserved(tmp_path):
    root = str(tmp_path)
    fps = _write_tree(root, {
        'pkg/__init__.py': 'from .sub import Baz as Qux\n',
        'pkg/sub/__init__.py': 'lazy from .leaf import Bar as Baz\n',
        'pkg/sub/leaf.py': 'class Bar:\n    pass\n',
        'pkg/user.py': (
            'from . import Qux\n'
            'from .sub import Baz\n'
            'from .sub.leaf import Bar\n'
        ),
    })

    analyzer = ImportAnalyzer(ImportAnalyzer.Config(search_paths=(root,)))
    resolved = analyzer.analyze_file(fps['pkg/user.py'])
    assert len(resolved) == 3

    # Multi-hop __init__.py -> __init__.py -> leaf
    r0 = resolved[0]
    assert r0.kind == 'defined'
    assert r0.is_transitive
    assert r0.chain == (
        SymbolRef('pkg', 'Qux', fps['pkg/__init__.py'], is_package=True),
        SymbolRef('pkg.sub', 'Baz', fps['pkg/sub/__init__.py'], is_package=True),
        SymbolRef('pkg.sub.leaf', 'Bar', fps['pkg/sub/leaf.py'], is_package=False),
    )
    assert r0.target == SymbolRef('pkg.sub.leaf', 'Bar', fps['pkg/sub/leaf.py'], is_package=False)
    assert all(h.is_package for h in r0.forwarding_hops)

    # Single-hop __init__.py -> leaf
    r1 = resolved[1]
    assert r1.kind == 'defined'
    assert r1.is_transitive
    assert r1.chain == (
        SymbolRef('pkg.sub', 'Baz', fps['pkg/sub/__init__.py'], is_package=True),
        SymbolRef('pkg.sub.leaf', 'Bar', fps['pkg/sub/leaf.py'], is_package=False),
    )
    assert r1.target == SymbolRef('pkg.sub.leaf', 'Bar', fps['pkg/sub/leaf.py'], is_package=False)

    # Direct import
    r2 = resolved[2]
    assert r2.kind == 'defined'
    assert not r2.is_transitive
    assert r2.chain == (
        SymbolRef('pkg.sub.leaf', 'Bar', fps['pkg/sub/leaf.py'], is_package=False),
    )


def test_non_init_transitive_and_module_reexport(tmp_path):
    root = str(tmp_path)
    fps = _write_tree(root, {
        'pkg/__init__.py': '',
        'pkg/baz.py': 'def bar():\n    return 1\n',
        'pkg/foo.py': (
            'import os\n'
            'from dataclasses import dataclass\n'
            'from . import baz\n'
            'from .baz import bar\n'
        ),
        'pkg/user.py': (
            'from .foo import bar\n'
            'from .foo import baz\n'
            'from .foo import os\n'
            'from .foo import dataclass\n'
        ),
    })

    analyzer = ImportAnalyzer(ImportAnalyzer.Config(search_paths=(root,)))
    resolved = analyzer.analyze_file(fps['pkg/user.py'])
    assert len(resolved) == 4

    assert resolved[0].kind == 'defined'
    assert resolved[0].is_transitive
    assert not resolved[0].chain[0].is_package
    assert resolved[0].target == SymbolRef('pkg.baz', 'bar', fps['pkg/baz.py'], is_package=False)

    assert resolved[1].kind == 'module'
    assert resolved[1].is_transitive
    assert not resolved[1].chain[0].is_package
    assert resolved[1].target == SymbolRef('pkg.baz', None, fps['pkg/baz.py'], is_package=False)

    assert resolved[2].kind == 'external'
    assert resolved[2].is_transitive
    assert not resolved[2].chain[0].is_package
    assert resolved[2].target == SymbolRef('os', None, None, is_package=False)

    assert resolved[3].kind == 'external'
    assert resolved[3].is_transitive
    assert not resolved[3].chain[0].is_package
    assert resolved[3].target == SymbolRef('dataclasses', 'dataclass', None, is_package=False)


def test_type_checking_lazy_exports_and_globals_subterfuge(tmp_path):
    root = str(tmp_path)
    fps = _write_tree(root, {
        'pkg/__init__.py': (
            'import typing as ta\n'
            'from dataclasses import dataclass\n'
            'if ta.TYPE_CHECKING:\n'
            '    from .impl import Thing\n'
            'def __getattr__(name):\n'
            '    raise AttributeError(name)\n'
            "globals()['dataclass'] = lambda x: x\n"
        ),
        'pkg/impl.py': 'class Thing:\n    pass\n',
        'pkg/user.py': (
            'from . import Thing\n'
            'from . import dataclass\n'
        ),
    })

    analyzer = ImportAnalyzer(ImportAnalyzer.Config(search_paths=(root,)))
    resolved = analyzer.analyze_file(fps['pkg/user.py'])
    assert len(resolved) == 2

    assert resolved[0].kind == 'defined'
    assert resolved[0].chain == (
        SymbolRef('pkg', 'Thing', fps['pkg/__init__.py'], is_package=True),
        SymbolRef('pkg.impl', 'Thing', fps['pkg/impl.py'], is_package=False),
    )

    # Believes the static AST (`from dataclasses import dataclass`) and ignores `globals()[...]`
    assert resolved[1].kind == 'external'
    assert resolved[1].chain == (
        SymbolRef('pkg', 'dataclass', fps['pkg/__init__.py'], is_package=True),
        SymbolRef('dataclasses', 'dataclass', None, is_package=False),
    )


def test_submodules_scopes_bindings_and_edge_cases(tmp_path):
    root = str(tmp_path)
    fps = _write_tree(root, {
        'pkg/__init__.py': (
            'from . import mod\n'
            'from . import mod as mod_alias\n'
        ),
        'pkg/mod.py': (
            'A, B = 1, 2\n'
            'type Alias = int\n'
            'X: int\n'
            'from .other import X\n'
            'def fn():\n'
            '    from .other import HIDDEN\n'
            '    return HIDDEN\n'
            "if __name__ == '__main__':\n"
            '    from .other import MAIN_ONLY\n'
        ),
        'pkg/other.py': (
            'X = 10\n'
            'HIDDEN = 20\n'
            'MAIN_ONLY = 30\n'
        ),
        'pkg/cyc_a.py': 'from .cyc_b import Z\n',
        'pkg/cyc_b.py': 'from .cyc_a import Z\n',
        'pkg/user.py': (
            'from . import mod\n'
            'from . import mod_alias\n'
            'from .mod import A\n'
            'from .mod import Alias\n'
            'from .mod import X\n'
            'from .mod import HIDDEN\n'
            'from .mod import MAIN_ONLY\n'
            'from .mod import __name__\n'
            'from .cyc_a import Z\n'
            'from .other import *\n'
        ),
    })

    analyzer = ImportAnalyzer(ImportAnalyzer.Config(search_paths=(root,)))

    mod_imps = analyzer.get_file_imports(fps['pkg/mod.py'])
    assert [(i.name, i.is_top_level) for i in mod_imps] == [
        ('X', True),
        ('HIDDEN', False),
        ('MAIN_ONLY', False),
    ]

    resolved = analyzer.analyze_file(fps['pkg/user.py'])
    by_name = {r.imp.name: r for r in resolved}

    # Submodule directly (even though pkg/__init__.py also does `from . import mod`)
    assert by_name['mod'].kind == 'module'
    assert not by_name['mod'].is_transitive
    assert by_name['mod'].target == SymbolRef('pkg.mod', None, fps['pkg/mod.py'], is_package=False)

    # Aliased submodule through __init__.py
    assert by_name['mod_alias'].kind == 'module'
    assert by_name['mod_alias'].is_transitive
    assert by_name['mod_alias'].chain == (
        SymbolRef('pkg', 'mod_alias', fps['pkg/__init__.py'], is_package=True),
        SymbolRef('pkg.mod', None, fps['pkg/mod.py'], is_package=False),
    )

    # Unpacked tuple assign and PEP 695 TypeAlias
    assert by_name['A'].kind == 'defined'
    assert not by_name['A'].is_transitive
    assert by_name['Alias'].kind == 'defined'
    assert not by_name['Alias'].is_transitive

    # Bare AnnAssign does not hide the subsequent import of X
    assert by_name['X'].kind == 'defined'
    assert by_name['X'].is_transitive
    assert by_name['X'].target == SymbolRef('pkg.other', 'X', fps['pkg/other.py'], is_package=False)

    # Function-local and __main__ imports do not become module exports
    assert by_name['HIDDEN'].kind == 'unresolved'
    assert by_name['MAIN_ONLY'].kind == 'unresolved'

    # Module dunder
    assert by_name['__name__'].kind == 'defined'
    assert not by_name['__name__'].is_transitive

    # Cycle
    assert by_name['Z'].kind == 'cycle'
    assert by_name['Z'].is_transitive

    # Star
    assert by_name['*'].kind == 'star'


def test_classify_module_deps_and_shared_caches(tmp_path):
    root = str(tmp_path)
    fps = _write_tree(root, {
        'script.py': (
            'import os\n'
            'import sys\n'
            'import xml.etree.ElementTree as ET\n'
            'import paal\n'
            'import definitely_not_a_real_pkg_xyz\n'
        ),
    })

    tfc = TextFileCache()
    ac = AstCache(tfc)
    analyzer = ImportAnalyzer(
        ImportAnalyzer.Config(search_paths=(root,)),
        text_file_cache=tfc,
        ast_cache=ac,
    )

    assert analyzer.classify_module('os') == 'builtin'
    assert analyzer.classify_module('paal') == 'dep'
    assert analyzer.classify_module('definitely_not_a_real_pkg_xyz') == 'bad'

    imps = analyzer.get_file_imports(fps['script.py'])
    assert analyzer.get_file_imports(fps['script.py']) is imps

    deps = analyzer.get_import_deps(imps)
    assert deps == {'paal', 'definitely_not_a_real_pkg_xyz'}

    res1 = analyzer.analyze_file(fps['script.py'])
    res2 = analyzer.analyze_file(fps['script.py'])
    assert res1 == res2
